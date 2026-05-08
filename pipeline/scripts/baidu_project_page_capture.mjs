import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";

import { chromium } from "playwright";

import {
  enrichResultItems,
  parseBaiduMapViewport,
  selectBestResultIndex,
} from "./lib/baidu_project_page_capture_utils.mjs";

function parseArgs(argv) {
  const args = {
    queries: [],
    queryFile: "",
    outputDir: "",
    profileDir: "/tmp/baidu-map-poc/profile",
    timeoutMs: 240000,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === "--query") {
      const query = argv[index + 1] ?? "";
      if (query) {
        args.queries.push(query);
      }
      index += 1;
      continue;
    }
    if (current === "--query-file") {
      args.queryFile = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--output-dir") {
      args.outputDir = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--profile-dir") {
      args.profileDir = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--timeout-ms") {
      const value = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(value) && value > 0) {
        args.timeoutMs = value;
      }
      index += 1;
    }
  }

  if (args.queries.length === 0 && !args.queryFile) {
    throw new Error("missing --query <project-name> or --query-file <path>");
  }
  if (!args.outputDir) {
    throw new Error("missing --output-dir <path>");
  }
  return args;
}

function nowTimestampId() {
  return new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
}

function containsCaptchaText(bodyText) {
  return bodyText.includes("百度安全验证") || bodyText.includes("请完成下方验证后继续操作");
}

async function waitForUsablePage(page, timeoutMs, stageLabel) {
  const deadline = Date.now() + timeoutMs;
  let loggedCaptcha = false;

  while (Date.now() < deadline) {
    const bodyText = await page.locator("body").innerText({ timeout: 5000 });
    if (containsCaptchaText(bodyText)) {
      if (!loggedCaptcha) {
        console.log(`CAPTCHA_WAIT ${stageLabel}`);
        loggedCaptcha = true;
      }
      await page.waitForTimeout(1500);
      continue;
    }
    return bodyText;
  }

  throw new Error(`timed out waiting for usable page during ${stageLabel}`);
}

async function collectResultItems(page) {
  const items = await page.locator("li.search-item.base-item").evaluateAll((nodes) => {
    return nodes.map((node) => {
      const titleAnchor = node.querySelector("a.n-blue");
      const address = node.querySelector(".row.addr .n-grey");
      const amendAnchor = node.querySelector("a.amend[href*='uid=']");
      const thumbnail = node.querySelector("img");
      return {
        title: titleAnchor?.textContent?.trim() ?? null,
        address: address?.textContent?.trim() ?? null,
        amendHref: amendAnchor?.getAttribute("href") ?? null,
        thumbnailSrc: thumbnail?.getAttribute("src") ?? null,
        dataset: Object.assign({}, node.dataset),
        outerHTML: node.outerHTML,
      };
    });
  });

  return enrichResultItems(items);
}

async function saveJson(outputDir, fileName, payload) {
  await writeFile(
    path.join(outputDir, fileName),
    `${JSON.stringify(payload, null, 2,)}\n`,
    "utf8",
  );
}

async function resolveQueries(args) {
  const queries = [...args.queries];
  if (!args.queryFile) {
    return queries;
  }

  const content = await readFile(path.resolve(args.queryFile), "utf8");
  for (const line of content.split(/\r?\n/)) {
    const query = line.trim();
    if (query) {
      queries.push(query);
    }
  }
  return queries;
}

async function captureSingleQuery(page, query, outputDir, timeoutMs) {
  await mkdir(outputDir, { recursive: true });
  await waitForUsablePage(page, timeoutMs, `pre-search:${query}`);

  const searchInput = page.locator("#sole-input");
  await searchInput.fill(query);
  await searchInput.press("Enter");

  let bodyText = "";
  const encodedQuery = encodeURIComponent(query);
  const deadline = Date.now() + timeoutMs;

  while (Date.now() < deadline) {
    bodyText = await waitForUsablePage(page, timeoutMs, `search:${query}`);
    const title = await page.title();
    const url = page.url();
    const resultCount = await page.locator("li.search-item.base-item").count();
    if (
      title.includes(query)
      || bodyText.includes(query)
      || url.includes(encodedQuery)
      || resultCount > 0
    ) {
      break;
    }
    await page.waitForTimeout(800);
  }

  const resultItems = await collectResultItems(page);
  const bestIndex = selectBestResultIndex(resultItems, query);
  const selectedResult = bestIndex >= 0 ? resultItems[bestIndex] : null;

  if (bestIndex >= 0) {
    const clicked = await page.evaluate((targetTitle, fallbackIndex) => {
      const items = Array.from(document.querySelectorAll("li.search-item.base-item"));
      const node = items.find((entry) => {
        const title = entry.querySelector("a.n-blue")?.textContent?.trim() ?? "";
        return title === targetTitle;
      }) ?? items[fallbackIndex] ?? null;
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
    }, selectedResult?.title ?? null, bestIndex);
    if (!clicked) {
      throw new Error(`could not dispatch click for result: ${query}`);
    }
    await page.waitForTimeout(2500);
    bodyText = await waitForUsablePage(page, timeoutMs, `after-click:${query}`);
  }

  const resources = await page.evaluate(() => {
    return performance.getEntriesByType("resource")
      .map((entry) => entry.name)
      .filter((url) => {
        return (url.includes("map.baidu.com") || url.includes("bdimg.com") || url.includes("bdstatic.com"))
          && (url.includes("qt=") || url.includes("uid="));
      })
      .slice(-200);
  });

  const pageState = {
    query,
    title: await page.title(),
    url: page.url(),
    viewport: parseBaiduMapViewport(page.url()),
    bodyHead: bodyText.slice(0, 4000),
    selectedResult,
    resultCount: resultItems.length,
  };

  await page.screenshot({
    path: path.join(outputDir, "post-click.png"),
    fullPage: false,
  });
  await saveJson(outputDir, "results.json", resultItems);
  await saveJson(outputDir, "page_state.json", pageState);
  await saveJson(outputDir, "resource_urls.json", resources);

  return {
    query,
    outputDir,
    resultCount: resultItems.length,
    selectedResultTitle: selectedResult?.title ?? null,
    selectedResultUid: selectedResult?.uid ?? null,
  };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const queries = await resolveQueries(args);
  const runOutputDir = path.resolve(args.outputDir, nowTimestampId());
  await mkdir(runOutputDir, { recursive: true });

  const context = await chromium.launchPersistentContext(args.profileDir, {
    headless: false,
    viewport: { width: 1600, height: 1000 },
    args: [
      "--no-sandbox",
      "--ozone-platform=wayland",
      "--enable-features=UseOzonePlatform",
    ],
  });

  try {
    const page = context.pages()[0] ?? await context.newPage();
    await page.goto("https://map.baidu.com", {
      waitUntil: "domcontentloaded",
      timeout: 60000,
    });

    await waitForUsablePage(page, args.timeoutMs, "homepage");
    console.log("PAGE_READY", await page.title(), page.url());

    const summaries = [];
    for (let index = 0; index < queries.length; index += 1) {
      const query = queries[index];
      const queryOutputDir = path.join(runOutputDir, String(index + 1).padStart(3, "0"));
      console.log("QUERY_START", query);
      try {
        const summary = await captureSingleQuery(page, query, queryOutputDir, args.timeoutMs);
        summaries.push({
          status: "success",
          ...summary,
        });
        console.log("QUERY_DONE", JSON.stringify(summary));
      } catch (error) {
        const failedSummary = {
          query,
          outputDir: queryOutputDir,
          status: "failed",
          error: String(error?.message ?? error),
        };
        summaries.push(failedSummary);
        await saveJson(queryOutputDir, "error.json", failedSummary);
        console.log("QUERY_FAILED", JSON.stringify(failedSummary));
      }
    }

    await saveJson(runOutputDir, "run_summary.json", {
      queryCount: queries.length,
      queries,
      captures: summaries,
    });
    console.log("CAPTURE_DONE", runOutputDir);
  } finally {
    await context.close();
  }
}

main().catch((error) => {
  console.error("CAPTURE_FAILED", error);
  process.exitCode = 1;
});
