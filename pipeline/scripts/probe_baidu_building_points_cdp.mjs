import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";

import { chromium } from "playwright";

import {
  enrichResultItems,
  parseBaiduMapViewport,
} from "./lib/baidu_project_page_capture_utils.mjs";
import { selectBestBuildingResult } from "./lib/baidu_building_point_utils.mjs";

const PROBE_PAGE_NAME = "__codex_baidu_building_point_probe__";

function parseArgs(argv) {
  const args = {
    inputPlan: "",
    outputDir: "",
    cdpUrl: "http://127.0.0.1:9222",
    timeoutMs: 120000,
    queryDelayMs: 1000,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === "--input-plan") {
      args.inputPlan = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--output-dir") {
      args.outputDir = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--cdp-url") {
      args.cdpUrl = argv[index + 1] ?? args.cdpUrl;
      index += 1;
      continue;
    }
    if (current === "--timeout-ms") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed > 0) {
        args.timeoutMs = parsed;
      }
      index += 1;
      continue;
    }
    if (current === "--query-delay-ms") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed >= 0) {
        args.queryDelayMs = parsed;
      }
      index += 1;
    }
  }

  if (!args.inputPlan) {
    throw new Error("missing --input-plan <path>");
  }
  if (!args.outputDir) {
    throw new Error("missing --output-dir <path>");
  }
  return args;
}

function nowTimestampId() {
  const now = new Date();
  const base = now.toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
  const millis = String(now.getMilliseconds()).padStart(3, "0");
  return `${base}-${millis}`;
}

async function saveJson(filePath, payload) {
  await writeFile(filePath, `${JSON.stringify(payload, null, 2)}\n`, "utf8");
}

function hasCaptchaText(bodyText) {
  return bodyText.includes("百度安全验证") || bodyText.includes("请完成下方验证后继续操作");
}

async function waitForUsablePage(page, timeoutMs, label) {
  const deadline = Date.now() + timeoutMs;
  let loggedCaptcha = false;
  while (Date.now() < deadline) {
    const bodyText = await page.locator("body").innerText({ timeout: 5000 }).catch(() => "");
    if (!bodyText) {
      await page.waitForTimeout(1000);
      continue;
    }
    if (hasCaptchaText(bodyText)) {
      if (!loggedCaptcha) {
        console.log("CAPTCHA_WAIT", label);
        loggedCaptcha = true;
      }
      await page.waitForTimeout(1500);
      continue;
    }
    return bodyText;
  }
  throw new Error(`timed out waiting for usable Baidu page during ${label}`);
}

async function createBrowserSession(args) {
  const browser = await chromium.connectOverCDP(args.cdpUrl);
  const context = browser.contexts()[0];
  if (!context) {
    throw new Error(`CDP connected but no browser context available: ${args.cdpUrl}`);
  }

  let page = null;
  for (const candidate of context.pages()) {
    try {
      const pageName = await candidate.evaluate(() => window.name).catch(() => "");
      if (pageName === PROBE_PAGE_NAME) {
        page = candidate;
        break;
      }
    } catch {
      // Ignore inaccessible tabs and continue.
    }
  }

  if (!page) {
    const existingBaiduPage = context.pages().find((candidate) => candidate.url().includes("map.baidu.com"));
    page = existingBaiduPage ?? await context.newPage();
    await page.addInitScript((probePageName) => {
      window.name = probePageName;
    }, PROBE_PAGE_NAME);
  }

  return { browser, context, page, attached: true };
}

async function ensureBaiduQueryPageReady(page, timeoutMs) {
  const currentUrl = page.url();
  const looksLikeBaiduPage = currentUrl.includes("map.baidu.com");
  if (!looksLikeBaiduPage) {
    await page.goto("https://map.baidu.com", {
      waitUntil: "domcontentloaded",
      timeout: 60000,
    });
  }

  await page.evaluate((probePageName) => {
    window.name = probePageName;
  }, PROBE_PAGE_NAME).catch(() => {});

  await waitForUsablePage(page, timeoutMs, "homepage");
  const searchInput = page.locator("#sole-input");
  if (await searchInput.count() > 0) {
    await searchInput.waitFor({ state: "visible", timeout: 5000 });
    return;
  }

  await page.goto("https://map.baidu.com", {
    waitUntil: "domcontentloaded",
    timeout: 60000,
  });
  await waitForUsablePage(page, timeoutMs, "homepage-reload");
  await page.locator("#sole-input").waitFor({ state: "visible", timeout: 10000 });
}

async function submitSearch(page, query) {
  const input = page.locator("#sole-input");
  await input.click();
  await input.fill("");
  await input.fill(query);
  await input.press("Enter");
}

async function collectResultItems(page) {
  const items = await page.locator("li.search-item.base-item").evaluateAll((nodes) => {
    return nodes.slice(0, 12).map((node, index) => {
      const titleAnchor = node.querySelector("a.n-blue");
      const address = node.querySelector(".row.addr .n-grey");
      const amendAnchor = node.querySelector("a.amend[href*='uid=']");
      return {
        index,
        title: titleAnchor?.textContent?.trim() ?? null,
        address: address?.textContent?.trim() ?? null,
        amendHref: amendAnchor?.getAttribute("href") ?? null,
        text: String(node.textContent ?? "").replace(/\s+/g, " ").trim(),
      };
    });
  });
  return enrichResultItems(items);
}

async function waitForSearchResults(page, query, timeoutMs) {
  const encodedQuery = encodeURIComponent(query);
  const deadline = Date.now() + timeoutMs;
  let bodyText = "";
  while (Date.now() < deadline) {
    bodyText = await waitForUsablePage(page, timeoutMs, `search:${query}`);
    const title = await page.title();
    const url = page.url();
    const resultCount = await page.locator("li.search-item.base-item").count();
    if (title.includes(query) || bodyText.includes(query) || url.includes(encodedQuery) || resultCount > 0) {
      return {
        title,
        url,
        bodyText,
        resultCount,
      };
    }
    await page.waitForTimeout(800);
  }
  throw new Error(`timed out waiting for Baidu results: ${query}`);
}

async function clickResultByIndex(page, index) {
  return page.evaluate((targetIndex) => {
    const items = Array.from(document.querySelectorAll("li.search-item.base-item"));
    const node = items[targetIndex] ?? null;
    if (!node) {
      return false;
    }
    node.scrollIntoView({ block: "center" });
    const target = node.querySelector("a.n-blue") ?? node;
    target.dispatchEvent(new MouseEvent("click", {
      bubbles: true,
      cancelable: true,
      view: window,
    }));
    return true;
  }, index);
}

async function probeSingleJob(page, job, args, outputDir) {
  const attempts = [];
  let matched = null;

  const queryVariants = Array.isArray(job.query_variants) ? job.query_variants : [];
  for (let index = 0; index < queryVariants.length; index += 1) {
    const query = queryVariants[index];
    if (!query) {
      continue;
    }

    try {
      await submitSearch(page, query);
      const state = await waitForSearchResults(page, query, args.timeoutMs);
      const resultItems = await collectResultItems(page);
      const selection = selectBestBuildingResult(resultItems, {
        projectAliases: job.project_aliases,
        buildingName: job.building_name,
        buildingNumber: job.building_number,
      });
      const selectedResult = selection.index >= 0 ? resultItems[selection.index] : null;

      const attempt = {
        query,
        title: state.title,
        url: state.url,
        result_count: resultItems.length,
        selection,
        selected_result: selectedResult,
        results: resultItems,
      };
      attempts.push(attempt);
      await saveJson(
        path.join(outputDir, `attempt_${String(index + 1).padStart(2, "0")}.json`),
        attempt,
      );

      if (selectedResult) {
        let chosenPoint = null;
        if (
          typeof selectedResult.baiduLng === "number"
          && typeof selectedResult.baiduLat === "number"
        ) {
          chosenPoint = {
            baidu_mercator_lng: selectedResult.baiduLng,
            baidu_mercator_lat: selectedResult.baiduLat,
            source: "amend_href",
          };
        } else {
          const clicked = await clickResultByIndex(page, selection.index);
          if (clicked) {
            await page.waitForTimeout(2500);
            await waitForUsablePage(page, args.timeoutMs, `after-click:${query}`);
            const viewport = parseBaiduMapViewport(page.url());
            if (
              typeof viewport.centerBaiduLng === "number"
              && typeof viewport.centerBaiduLat === "number"
            ) {
              chosenPoint = {
                baidu_mercator_lng: viewport.centerBaiduLng,
                baidu_mercator_lat: viewport.centerBaiduLat,
                source: "page_viewport",
              };
            }
          }
        }

        matched = {
          status: chosenPoint ? "matched" : "matched_without_point",
          matched_query: query,
          selection,
          selected_result: selectedResult,
          chosen_point: chosenPoint,
        };
        break;
      }
    } catch (error) {
      const attempt = {
        query,
        error: error instanceof Error ? error.message : String(error),
        result_count: 0,
        selection: null,
        selected_result: null,
        results: [],
      };
      attempts.push(attempt);
      await saveJson(
        path.join(outputDir, `attempt_${String(index + 1).padStart(2, "0")}.json`),
        attempt,
      );
      await ensureBaiduQueryPageReady(page, Math.min(args.timeoutMs, 30000)).catch(() => {});
    }

    if (args.queryDelayMs > 0 && index < queryVariants.length - 1) {
      await page.waitForTimeout(args.queryDelayMs);
    }
  }

  const summary = {
    project_id: job.project_id,
    project_display_name: job.project_display_name,
    building_name: job.building_name,
    building_number: job.building_number,
    dongid: job.dongid,
    building_ids: job.building_ids,
    query_attempt_count: attempts.length,
    attempts: attempts.map((attempt) => ({
      query: attempt.query,
      result_count: attempt.result_count,
      selection: attempt.selection,
      selected_result: attempt.selected_result,
    })),
    ...(
      matched
        ?? {
          status: "unmatched",
        }
    ),
  };
  await saveJson(path.join(outputDir, "summary.json"), summary);
  return summary;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const rawPlan = JSON.parse(await readFile(path.resolve(args.inputPlan), "utf8"));
  const jobs = Array.isArray(rawPlan) ? rawPlan : rawPlan.jobs;
  if (!Array.isArray(jobs) || jobs.length === 0) {
    throw new Error("input plan does not contain any jobs");
  }

  const runOutputDir = path.resolve(args.outputDir, nowTimestampId());
  await mkdir(runOutputDir, { recursive: true });
  const { page } = await createBrowserSession(args);

  await ensureBaiduQueryPageReady(page, args.timeoutMs);
  console.log("PAGE_READY", await page.title(), page.url());

  const results = [];
  for (let index = 0; index < jobs.length; index += 1) {
    const job = jobs[index];
    const jobDir = path.join(runOutputDir, `${String(index + 1).padStart(3, "0")}_${job.project_id}_${job.building_number ?? "unknown"}`);
    await mkdir(jobDir, { recursive: true });
    console.log(
      "BUILDING_START",
      `${index + 1}/${jobs.length}`,
      job.project_display_name,
      job.building_name,
    );
    let summary;
    try {
      summary = await probeSingleJob(page, job, args, jobDir);
    } catch (error) {
      summary = {
        project_id: job.project_id,
        project_display_name: job.project_display_name,
        building_name: job.building_name,
        building_number: job.building_number,
        dongid: job.dongid,
        building_ids: job.building_ids,
        query_attempt_count: 0,
        attempts: [],
        status: "unmatched",
        error: error instanceof Error ? error.message : String(error),
      };
      await saveJson(path.join(jobDir, "summary.json"), summary);
      await ensureBaiduQueryPageReady(page, Math.min(args.timeoutMs, 30000)).catch(() => {});
    }
    results.push(summary);
    console.log(
      "BUILDING_DONE",
      summary.status,
      job.project_display_name,
      job.building_name,
    );
    if (args.queryDelayMs > 0 && index < jobs.length - 1) {
      await page.waitForTimeout(args.queryDelayMs);
    }
  }

  const batchSummary = {
    generated_at: new Date().toISOString(),
    job_count: jobs.length,
    matched_count: results.filter((item) => item.status === "matched").length,
    matched_without_point_count: results.filter((item) => item.status === "matched_without_point").length,
    unmatched_count: results.filter((item) => item.status === "unmatched").length,
    results,
  };
  await saveJson(path.join(runOutputDir, "batch_summary.json"), batchSummary);
  console.log("PROBE_DONE", runOutputDir);
}

main()
  .then(() => {
    process.exit(0);
  })
  .catch((error) => {
    console.error("FATAL", error);
    process.exit(1);
  });
