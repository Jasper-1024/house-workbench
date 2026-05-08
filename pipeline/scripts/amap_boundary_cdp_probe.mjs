import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";

import { chromium } from "playwright";

const PROBE_PAGE_NAME = "__codex_amap_boundary_probe__";

function parseArgs(argv) {
  const args = {
    query: "",
    city: "120000",
    cdpUrl: "",
    outputDir: "",
    keepOpen: true,
    timeoutMs: 600000,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === "--query") {
      args.query = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--city") {
      args.city = argv[index + 1] ?? args.city;
      index += 1;
      continue;
    }
    if (current === "--cdp-url") {
      args.cdpUrl = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--output-dir") {
      args.outputDir = argv[index + 1] ?? "";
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
    if (current === "--auto-close") {
      args.keepOpen = false;
    }
  }

  if (!args.query) {
    throw new Error("missing --query <project-name>");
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

async function saveStageSnapshot(page, outputDir, label) {
  const safeLabel = label.replace(/[^0-9A-Za-z_.-]+/g, "_");
  try {
    await page.screenshot({
      path: path.join(outputDir, `stage_${safeLabel}.png`),
      fullPage: false,
    });
  } catch {
    // Ignore screenshot errors during diagnostics.
  }

  try {
    await saveJson(path.join(outputDir, `stage_${safeLabel}.json`), {
      label,
      title: await page.title(),
      url: page.url(),
      bodyHead: (await page.locator("body").innerText({ timeout: 5000 })).slice(0, 4000),
    });
  } catch {
    // Ignore snapshot errors during diagnostics.
  }
}

async function keepBrowserOpen(label, outputDir) {
  console.log(label, outputDir);
  await new Promise(() => {});
}

function isInterestingUrl(url) {
  return (
    url.includes("/service/poiInfo")
    || url.includes("/service/poiTipsSearchlite")
    || url.includes("/service/poiInfo/_____tmd_____")
    || url.includes("/service/poiTipsSearchlite/_____tmd_____")
    || url.includes("/service/cardQuery")
    || url.includes("/service/regeo")
    || url.includes("/service/weather")
    || url.includes("/service/locator")
    || url.includes("/poi_region_road_transit/pbf/")
  );
}

function looksLikePunishUrl(url) {
  return url.includes("/_____tmd_____/punish");
}

async function waitForSearchInput(page, timeoutMs) {
  await page.locator("#searchipt").waitFor({ state: "visible", timeout: timeoutMs });
}

async function waitForAmapUsableState(page, label, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  let notified = false;
  let waitCount = 0;
  let nextNotifyAt = 0;
  while (Date.now() < deadline) {
    const url = page.url();
    let bodyText = "";
    try {
      bodyText = await page.locator("body").innerText({ timeout: 3000 });
    } catch {
      await page.waitForTimeout(1000);
      continue;
    }

    const punishText =
      bodyText.includes("请按住滑块")
      || bodyText.includes("拖动到最右边")
      || bodyText.includes("验证")
      || bodyText.includes("稍后重试");
    if (looksLikePunishUrl(url) || punishText) {
      if (!notified || Date.now() >= nextNotifyAt) {
        waitCount += 1;
        console.log("CAPTCHA_WAIT", label, waitCount, url);
        notified = true;
        nextNotifyAt = Date.now() + 5000;
      }
      await page.waitForTimeout(1500);
      continue;
    }
    return bodyText;
  }
  throw new Error(`timed out waiting for usable AMap page during ${label}`);
}

function buildSearchUrl(query, city) {
  const encodedQuery = encodeURIComponent(query);
  const encodedCity = encodeURIComponent(city);
  return `https://ditu.amap.com/search?query=${encodedQuery}&city=${encodedCity}`;
}

async function createBrowserSession(args) {
  if (args.cdpUrl) {
    const browser = await chromium.connectOverCDP(args.cdpUrl);
    const context = browser.contexts()[0];
    if (!context) {
      throw new Error(`CDP 连接成功但没有可用 context: ${args.cdpUrl}`);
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
        // Ignore inaccessible tabs and keep scanning.
      }
    }

    if (!page) {
      page = await context.newPage();
      await page.addInitScript((probePageName) => {
        window.name = probePageName;
      }, PROBE_PAGE_NAME);
    }

    return {
      browser,
      context,
      page,
      attached: true,
    };
  }

  const browser = await chromium.launch({
    headless: false,
    args: [
      "--no-sandbox",
      "--ozone-platform=wayland",
      "--enable-features=UseOzonePlatform",
    ],
  });
  const context = await browser.newContext({
    viewport: { width: 1600, height: 1000 },
  });
  const page = await context.newPage();
  await page.addInitScript((probePageName) => {
    window.name = probePageName;
  }, PROBE_PAGE_NAME);
  return {
    browser,
    context,
    page,
    attached: false,
  };
}

async function attachCollector(context, page, outputDir) {
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");

  const seen = new Set();
  const captured = [];

  cdp.on("Network.responseReceived", async (event) => {
    const url = event.response.url || "";
    if (!isInterestingUrl(url) || seen.has(url)) {
      return;
    }
    seen.add(url);

    try {
      const body = await cdp.send("Network.getResponseBody", { requestId: event.requestId });
      const text = body.base64Encoded
        ? Buffer.from(body.body, "base64").toString("utf8")
        : body.body;
      const baseName = String(captured.length + 1).padStart(3, "0");
      const meta = {
        url,
        status: event.response.status,
        mimeType: event.response.mimeType,
        resourceType: event.type,
      };
      captured.push(meta);
      await saveJson(path.join(outputDir, `${baseName}.json`), meta);
      await writeFile(path.join(outputDir, `${baseName}.txt`), text, "utf8");
      console.log("CAPTURED", baseName, url.slice(0, 220));
    } catch (error) {
      const failure = {
        url,
        error: String(error?.message ?? error),
      };
      captured.push(failure);
      console.log("CAPTURE_ERR", url.slice(0, 220), failure.error);
    }
  });

  return {
    captured,
  };
}

async function tryClickMatchingResult(page, query, outputDir) {
  const clicked = await page.evaluate((queryText) => {
    const normalize = (value) => String(value ?? "")
      .replace(/\s+/g, " ")
      .trim();
    const normalizeLoose = (value) => normalize(value)
      .toLowerCase()
      .replace(/[\s·•．・\-—_()（）\[\]【】,.，、:：/\\]/g, "");
    const query = normalize(queryText);
    const queryLoose = normalizeLoose(queryText);
    const candidates = Array.from(
      document.querySelectorAll(".autocomplete-suggestion, .poi, a, button, li, div"),
    ).map((node) => {
      const text = normalize(node.textContent);
      const textLoose = normalizeLoose(text);
      const className = typeof node.className === "string" ? node.className : "";
      const rect = node.getBoundingClientRect();
      if (!text || !textLoose.includes(queryLoose) || rect.width <= 20 || rect.height <= 12) {
        return null;
      }

      let score = 99;
      if (className.includes("poi autocomplete-suggestion")) {
        score = 0;
      } else if (className.includes("autocomplete-suggestion")) {
        score = 1;
      } else if (className.includes("poi")) {
        score = 2;
      } else if (className.includes("theonlysug")) {
        score = 8;
      } else {
        score = 5;
      }

      if (textLoose === queryLoose) {
        score -= 1;
      } else if (textLoose.startsWith(queryLoose)) {
        score += 0;
      } else {
        score += 2;
      }

      score += Math.min(4, Math.floor(text.length / 40));
      return {
        node,
        text,
        className: className || null,
        tagName: node.tagName,
        score,
      };
    }).filter(Boolean);

    candidates.sort((left, right) => {
      if (left.score !== right.score) {
        return left.score - right.score;
      }
      return left.text.length - right.text.length;
    });

    const best = candidates[0];
    if (best) {
      best.node.dispatchEvent(new MouseEvent("click", {
        bubbles: true,
        cancelable: true,
        view: window,
      }));
      return {
        clicked: true,
        text: best.text,
        tagName: best.tagName,
        className: best.className,
        score: best.score,
        candidateCount: candidates.length,
      };
    }

    return {
      clicked: false,
      candidateCount: candidates.length,
    };
  }, query);

  await saveJson(path.join(outputDir, "click_debug.json"), clicked);
  return clicked;
}

async function saveCandidatePageState(page, outputDir, query) {
  try {
    const payload = await page.evaluate((queryText) => {
      const maxKeys = 40;
      const query = String(queryText ?? "").replace(/\s+/g, " ").trim();

      const isFiniteNumber = (value) => typeof value === "number" && Number.isFinite(value);

      const normalizePoint = (value) => {
        if (!value || typeof value !== "object") {
          return null;
        }
        if (isFiniteNumber(value.lng) && isFiniteNumber(value.lat)) {
          return {
            lng: value.lng,
            lat: value.lat,
          };
        }
        if (Array.isArray(value) && value.length >= 2 && isFiniteNumber(value[0]) && isFiniteNumber(value[1])) {
          return {
            lng: value[0],
            lat: value[1],
          };
        }
        return null;
      };

      const summarizePointArray = (value) => {
        if (!Array.isArray(value)) {
          return null;
        }
        const points = value.map((item) => normalizePoint(item)).filter(Boolean);
        if (points.length < 2) {
          return null;
        }
        return {
          length: points.length,
          points: points.length <= 300 ? points : undefined,
          sample: points.slice(0, 8),
        };
      };

      const summarizeOverlay = (overlay) => {
        if (!overlay || typeof overlay !== "object") {
          return null;
        }
        const summary = {
          className:
            overlay.CLASS_NAME
            || overlay.className
            || overlay.constructor?.name
            || null,
          ownKeys: Object.keys(overlay).slice(0, maxKeys),
        };

        try {
          if (typeof overlay.getPath === "function") {
            const path = overlay.getPath();
            const points = summarizePointArray(path);
            if (points) {
              summary.path = points;
            }
          }
        } catch {
          // Ignore overlay path read failures.
        }

        try {
          if (typeof overlay.getBounds === "function") {
            const bounds = overlay.getBounds();
            if (bounds) {
              summary.bounds = {
                southWest: normalizePoint(bounds.getSouthWest?.()),
                northEast: normalizePoint(bounds.getNorthEast?.()),
              };
            }
          }
        } catch {
          // Ignore bounds read failures.
        }

        return summary;
      };

      const findMapCandidates = () => {
        const candidates = [];
        for (const key of Object.keys(window)) {
          let value;
          try {
            value = window[key];
          } catch {
            continue;
          }
          if (!value || typeof value !== "object") {
            continue;
          }
          const looksLikeMap =
            typeof value.getAllOverlays === "function"
            || (typeof value.getCenter === "function" && typeof value.getZoom === "function");
          if (!looksLikeMap) {
            continue;
          }
          candidates.push({
            key,
            ownKeys: Object.keys(value).slice(0, maxKeys),
          });
        }
        return candidates;
      };

      const mapCandidates = [];
      for (const key of Object.keys(window)) {
        let value;
        try {
          value = window[key];
        } catch {
          continue;
        }
        if (!value || typeof value !== "object") {
          continue;
        }
        const looksLikeMap =
          typeof value.getAllOverlays === "function"
          || (typeof value.getCenter === "function" && typeof value.getZoom === "function");
        if (!looksLikeMap) {
          continue;
        }

        let overlays = [];
        try {
          if (typeof value.getAllOverlays === "function") {
            overlays = value.getAllOverlays();
          }
        } catch {
          overlays = [];
        }

        const polygonOverlays = overlays
          .map((overlay) => summarizeOverlay(overlay))
          .filter((overlay) => {
            return overlay?.path || /polygon/i.test(overlay?.className ?? "");
          });

        mapCandidates.push({
          key,
          ownKeys: Object.keys(value).slice(0, maxKeys),
          center: normalizePoint(value.getCenter?.()),
          zoom: typeof value.getZoom === "function" ? value.getZoom() : null,
          overlayCount: Array.isArray(overlays) ? overlays.length : null,
          polygonOverlays: polygonOverlays.slice(0, 20),
        });
      }

      const matchingNodes = Array.from(document.querySelectorAll("a, button, div, li"))
        .map((node) => ({
          tagName: node.tagName,
          className: node.className || null,
          text: String(node.textContent ?? "").replace(/\s+/g, " ").trim(),
        }))
        .filter((item) => query && item.text.includes(query))
        .slice(0, 30);

      const resultCards = Array.from(
        document.querySelectorAll(".poibox, .poi-item, li, .item, .result-item"),
      )
        .map((node) => {
          const text = String(node.textContent ?? "").replace(/\s+/g, " ").trim();
          if (!text || (query && !text.includes(query))) {
            return null;
          }
          return {
            className: node.className || null,
            text,
          };
        })
        .filter(Boolean)
        .slice(0, 12);

      return {
        title: document.title,
        url: window.location.href,
        bodyHead: String(document.body?.innerText ?? "").slice(0, 4000),
        windowInterestingKeys: Object.keys(window).filter((key) => {
          return /map|amap|overlay|polygon|poi|district/i.test(key);
        }).slice(0, 200),
        genericMapCandidates: findMapCandidates(),
        mapCandidates,
        matchingNodes,
        resultCards,
      };
    }, query);

    await saveJson(path.join(outputDir, "page_candidates.json"), payload);

    const polygonCandidate = payload.mapCandidates.find((candidate) => {
      return Array.isArray(candidate.polygonOverlays) && candidate.polygonOverlays.length > 0;
    });
    if (polygonCandidate) {
      await saveJson(path.join(outputDir, "boundary_overlay_candidate.json"), {
        source: polygonCandidate.key,
        title: payload.title,
        url: payload.url,
        polygonOverlays: polygonCandidate.polygonOverlays,
      });
    }
  } catch (error) {
    await saveJson(path.join(outputDir, "page_candidates.error.json"), {
      error: String(error?.message ?? error),
    });
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const outputDir = path.resolve(args.outputDir, nowTimestampId());
  await mkdir(outputDir, { recursive: true });
  const session = await createBrowserSession(args);
  const { browser, context, page, attached } = session;

  try {
    const { captured } = await attachCollector(context, page, outputDir);

    const searchUrl = buildSearchUrl(args.query, args.city);
    await page.goto(searchUrl, {
      waitUntil: "domcontentloaded",
      timeout: 60000,
    });
    await page.evaluate((probePageName) => {
      window.name = probePageName;
    }, PROBE_PAGE_NAME).catch(() => {});
    await waitForSearchInput(page, args.timeoutMs);
    console.log("PAGE_READY", await page.title(), page.url());
    await saveStageSnapshot(page, outputDir, "homepage_ready");

    await page.fill("#searchipt", args.query);
    await page.press("#searchipt", "Enter");
    console.log("QUERY_SUBMIT", args.query);
    await saveStageSnapshot(page, outputDir, "after_query_submit");

    let bodyText = await waitForAmapUsableState(page, "search", args.timeoutMs);
    await page.waitForTimeout(4000);

    const clickResult = await tryClickMatchingResult(page, args.query, outputDir);
    await saveJson(path.join(outputDir, "click_result.json"), clickResult);
    if (clickResult.clicked) {
      console.log("CLICK_MATCH", clickResult.text);
      await page.waitForTimeout(5000);
      bodyText = await waitForAmapUsableState(page, "after-click", args.timeoutMs);
    }

    await saveStageSnapshot(page, outputDir, "after_click");
    await saveCandidatePageState(page, outputDir, args.query);
    await saveJson(path.join(outputDir, "page.json"), {
      query: args.query,
      city: args.city,
      cdpUrl: args.cdpUrl || null,
      title: await page.title(),
      url: page.url(),
      bodyHead: bodyText.slice(0, 5000),
      capturedCount: captured.length,
    });
    await page.screenshot({
      path: path.join(outputDir, "screen.png"),
      fullPage: false,
    });
    console.log("PROBE_DONE", outputDir);

    if (args.keepOpen) {
      await keepBrowserOpen("BROWSER_STAYS_OPEN", outputDir);
    }
  } catch (error) {
    await saveJson(path.join(outputDir, "probe.error.json"), {
      error: String(error?.message ?? error),
      stack: error?.stack ?? null,
    });
    console.error("PROBE_FAILED", error);
    if (args.keepOpen) {
      await keepBrowserOpen("BROWSER_STAYS_OPEN_ON_ERROR", outputDir);
    }
    throw error;
  } finally {
    if (!args.keepOpen && !attached) {
      await context.close().catch(() => {});
      await browser.close().catch(() => {});
    }
  }
}

main()
  .then(() => {
    process.exit(0);
  })
  .catch(() => {
    process.exit(1);
  });
