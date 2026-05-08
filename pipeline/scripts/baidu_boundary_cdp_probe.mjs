import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";

import { chromium } from "playwright";

const PROBE_PAGE_NAME = "__codex_baidu_boundary_probe__";

function parseArgs(argv) {
  const args = {
    queries: [],
    outputDir: "",
    profileDir: "/tmp/baidu-map-poc/profile",
    cdpUrl: "",
    keepOpen: true,
    timeoutMs: 600000,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === "--query") {
      const value = argv[index + 1] ?? "";
      if (value) {
        args.queries.push(value);
      }
      index += 1;
      continue;
    }
    if (current === "--output-dir") {
      args.outputDir = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--cdp-url") {
      args.cdpUrl = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--profile-dir") {
      args.profileDir = argv[index + 1] ?? "";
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

  if (args.queries.length === 0) {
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

function slugifySegment(value) {
  const normalized = String(value ?? "")
    .trim()
    .replace(/\s+/g, "-")
    .replace(/[^\p{L}\p{N}._-]+/gu, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  return normalized || "query";
}

function hasCaptcha(text) {
  return text.includes("百度安全验证") || text.includes("请完成下方验证后继续操作");
}

function normalizeText(value) {
  return String(value ?? "")
    .toLowerCase()
    .replace(/[\s·•．・\-—_()（）\[\]【】,.，、:：/\\]/g, "");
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
    // Ignore screenshot errors during diagnosis snapshots.
  }

  try {
    await saveJson(path.join(outputDir, `stage_${safeLabel}.json`), {
      label,
      title: await page.title(),
      url: page.url(),
      bodyHead: (await page.locator("body").innerText({ timeout: 5000 })).slice(0, 3000),
    });
  } catch {
    // Ignore page snapshot errors during diagnosis snapshots.
  }
}

async function keepBrowserOpen(label, outputDir) {
  console.log(label, outputDir);
  await new Promise(() => {});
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
        // Ignore inaccessible tabs.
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
    cdp,
    captured,
  };
}

async function saveCandidatePageState(page, outputDir) {
  try {
    const payload = await page.evaluate(() => {
      const maxKeys = 30;
      const maxItems = 12;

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
        if (isFiniteNumber(value.x) && isFiniteNumber(value.y)) {
          return {
            x: value.x,
            y: value.y,
          };
        }
        return null;
      };

      const summarizePrimitiveFields = (value) => {
        if (!value || typeof value !== "object") {
          return {};
        }
        const output = {};
        for (const key of Object.keys(value).slice(0, maxKeys)) {
          const child = value[key];
          if (
            child == null
            || typeof child === "string"
            || typeof child === "number"
            || typeof child === "boolean"
          ) {
            output[key] = child;
          }
        }
        return output;
      };

      const summarizePointArray = (value) => {
        if (!Array.isArray(value)) {
          return null;
        }
        const pointItems = value
          .map((item) => normalizePoint(item))
          .filter(Boolean);
        if (pointItems.length < 2) {
          return null;
        }
        const lngValues = pointItems
          .map((item) => item.lng ?? item.x ?? null)
          .filter((item) => isFiniteNumber(item));
        const latValues = pointItems
          .map((item) => item.lat ?? item.y ?? null)
          .filter((item) => isFiniteNumber(item));
        return {
          length: value.length,
          sample: pointItems.slice(0, 8),
          points: pointItems.length <= 200 ? pointItems : undefined,
          bbox: lngValues.length > 0 && latValues.length > 0
            ? {
                minLng: Math.min(...lngValues),
                maxLng: Math.max(...lngValues),
                minLat: Math.min(...latValues),
                maxLat: Math.max(...latValues),
              }
            : null,
        };
      };

      const summarizeCoordinatePairArray = (value) => {
        if (!Array.isArray(value)) {
          return null;
        }
        const usable = value.filter((item) => {
          return Array.isArray(item)
            && item.length >= 2
            && isFiniteNumber(item[0])
            && isFiniteNumber(item[1]);
        });
        if (usable.length < 2) {
          return null;
        }
        const lngValues = usable.map((item) => item[0]);
        const latValues = usable.map((item) => item[1]);
        return {
          length: value.length,
          sample: usable.slice(0, 8),
          points: usable.length <= 200 ? usable : undefined,
          bbox: {
            minLng: Math.min(...lngValues),
            maxLng: Math.max(...lngValues),
            minLat: Math.min(...latValues),
            maxLat: Math.max(...latValues),
          },
        };
      };

      const summarizeInterestingValue = (value) => {
        if (value == null) {
          return null;
        }
        const point = normalizePoint(value);
        if (point) {
          return {
            type: "point",
            value: point,
          };
        }
        const pointArray = summarizePointArray(value);
        if (pointArray) {
          return {
            type: "point-array",
            ...pointArray,
          };
        }
        const pairArray = summarizeCoordinatePairArray(value);
        if (pairArray) {
          return {
            type: "coord-pair-array",
            ...pairArray,
          };
        }
        if (Array.isArray(value)) {
          return {
            type: "array",
            length: value.length,
            sampleTypes: value.slice(0, 8).map((item) => {
              if (Array.isArray(item)) {
                return "array";
              }
              if (item == null) {
                return "null";
              }
              return typeof item;
            }),
          };
        }
        if (typeof value === "object") {
          return {
            type: "object",
            keys: Object.keys(value).slice(0, maxKeys),
          };
        }
        return {
          type: typeof value,
          value,
        };
      };

      const summarizeSpot = (spot) => {
        if (!spot || typeof spot !== "object") {
          return null;
        }
        const geometryFields = [];
        for (const key of Object.keys(spot).slice(0, maxKeys)) {
          const summary = summarizeInterestingValue(spot[key]);
          if (!summary) {
            continue;
          }
          const keyLooksRelevant = /point|poly|spot|coord|bound|path|vertex|inner/i.test(key);
          const summaryLooksRelevant = summary.type !== "object" || keyLooksRelevant;
          if (summaryLooksRelevant) {
            geometryFields.push({
              key,
              ...summary,
            });
          }
        }
        return {
          ownKeys: Object.keys(spot).slice(0, maxKeys),
          primitiveFields: summarizePrimitiveFields(spot),
          geometryFields: geometryFields.slice(0, maxItems),
        };
      };

      const summarizeAreaSpots = (areaSpots) => {
        if (!areaSpots || typeof areaSpots !== "object") {
          return null;
        }
        return Object.entries(areaSpots).slice(0, 20).map(([key, value]) => {
          const spot = value?.spot;
          return {
            key,
            keys: value ? Object.keys(value).slice(0, 20) : [],
            pointCount: Array.isArray(spot) ? spot.length : null,
            firstPoints: Array.isArray(spot) ? spot.slice(0, 5) : null,
            spotSummary: summarizeSpot(value),
          };
        });
      };

      const summarizeSpotsPool = (spotsPool) => {
        if (!spotsPool || typeof spotsPool !== "object") {
          return null;
        }
        return Object.entries(spotsPool).slice(0, 20).map(([key, value]) => {
          const spots = Array.isArray(value?.spots) ? value.spots : [];
          return {
            key,
            keys: value ? Object.keys(value).slice(0, 20) : [],
            primitiveFields: summarizePrimitiveFields(value),
            spotCount: spots.length,
            spotSamples: spots.slice(0, 5).map((spot) => summarizeSpot(spot)),
          };
        });
      };

      const collectGeometryHints = (root, rootLabel) => {
        const hints = [];
        const queue = [{ path: rootLabel, value: root, depth: 0 }];
        const seen = new WeakSet();

        while (queue.length > 0 && hints.length < 80) {
          const current = queue.shift();
          if (!current || !current.value || typeof current.value !== "object") {
            continue;
          }
          if (seen.has(current.value)) {
            continue;
          }
          seen.add(current.value);

          if (Array.isArray(current.value)) {
            const summary = summarizeInterestingValue(current.value);
            if (summary && summary.type !== "array") {
              hints.push({
                path: current.path,
                ...summary,
              });
            }
            if (current.depth >= 2) {
              continue;
            }
            current.value.slice(0, 8).forEach((item, index) => {
              if (item && typeof item === "object") {
                queue.push({
                  path: `${current.path}[${index}]`,
                  value: item,
                  depth: current.depth + 1,
                });
              }
            });
            continue;
          }

          for (const key of Object.keys(current.value).slice(0, maxKeys)) {
            const child = current.value[key];
            const childPath = `${current.path}.${key}`;
            const summary = summarizeInterestingValue(child);
            const keyLooksRelevant = /point|poly|spot|coord|bound|path|vertex|inner/i.test(key);
            const summaryLooksRelevant = summary && summary.type !== "object";
            if (keyLooksRelevant || summaryLooksRelevant) {
              hints.push({
                path: childPath,
                ...(summary ?? { type: typeof child }),
              });
              if (hints.length >= 80) {
                break;
              }
            }
            if (current.depth < 2 && child && typeof child === "object") {
              queue.push({
                path: childPath,
                value: child,
                depth: current.depth + 1,
              });
            }
          }
        }

        return hints;
      };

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
        const areaSpots = summarizeAreaSpots(value.areaSpots);
        const spotsPool = summarizeSpotsPool(value.spotsPool);
        const hasInteresting =
          areaSpots
          || spotsPool
          || key === "MPC_Mgr"
          || key === "BMap"
          || key.toLowerCase().includes("map");
        if (!hasInteresting) {
          continue;
        }
        candidates.push({
          key,
          ownKeys: Object.keys(value).slice(0, 40),
          areaSpots,
          spotsPool,
        });
      }

      const resultCards = Array.from(document.querySelectorAll("li.search-item.base-item"))
        .slice(0, 10)
        .map((node, index) => {
          const titleNode = node.querySelector("a.n-blue");
          const text = String(node.textContent ?? "").replace(/\s+/g, " ").trim();
          return {
            index,
            title: titleNode?.textContent?.trim() ?? null,
            text: text || null,
          };
        });
      const firstResultTitle = resultCards[0]?.title ?? null;
      const mapObject = window.map ?? window.MPC_Mgr?.map ?? null;
      const mpcObject = window.MPC_Mgr ?? null;
      return {
        title: document.title,
        url: window.location.href,
        firstResultTitle,
        resultCards,
        windowInterestingKeys: Object.keys(window).filter((key) => {
          return /map|spot|poly|overlay|poi|uid|mpc/i.test(key);
        }).slice(0, 200),
        directProbes: {
          innerPoints: summarizeInterestingValue(window.innerPoints),
          poiResponse: summarizeInterestingValue(window.poiResponse),
          currentClickPoint: summarizeInterestingValue(mpcObject?.currentClickPoint),
          overSpotPoint: summarizeInterestingValue(mpcObject?.overSpotPoint),
          mpcSpots: summarizeInterestingValue(mpcObject?._spots),
          mpcCacheData: summarizeInterestingValue(mpcObject?.cacheData),
          mapSpotsPool: summarizeSpotsPool(mapObject?.spotsPool),
          mapAreaSpots: summarizeAreaSpots(mapObject?.areaSpots),
          mapBounds: summarizeInterestingValue(mapObject?._bounds),
        },
        geometryHints: {
          map: collectGeometryHints(mapObject, "map"),
          mpcMgr: collectGeometryHints(mpcObject, "MPC_Mgr"),
          window: collectGeometryHints(window, "window"),
        },
        candidates,
      };
    });
    await saveJson(path.join(outputDir, "page_candidates.json"), payload);
    const innerPoints = payload?.directProbes?.innerPoints?.points;
    if (Array.isArray(innerPoints) && innerPoints.length >= 3) {
      await saveJson(path.join(outputDir, "boundary_innerPoints_candidate.json"), {
        source: "window.innerPoints",
        coordinateType: "baidu-mercator",
        title: payload?.title ?? null,
        url: payload?.url ?? null,
        pointCount: innerPoints.length,
        bbox: payload?.directProbes?.innerPoints?.bbox ?? null,
        closed: JSON.stringify(innerPoints[0]) === JSON.stringify(innerPoints[innerPoints.length - 1]),
        points: innerPoints,
      });
    }
  } catch (error) {
    await saveJson(path.join(outputDir, "page_candidates.error.json"), {
      error: String(error?.message ?? error),
    });
  }
}

async function waitForUsablePage(page, label, timeoutMs) {
  const deadline = Date.now() + timeoutMs;
  let notified = false;
  let waitCount = 0;
  let nextNotifyAt = 0;

  while (Date.now() < deadline) {
    let text = "";
    try {
      text = await page.locator("body").innerText({ timeout: 5000 });
    } catch (error) {
      await page.waitForTimeout(1000);
      continue;
    }
    if (hasCaptcha(text)) {
      if (!notified || Date.now() >= nextNotifyAt) {
        waitCount += 1;
        console.log("CAPTCHA_WAIT", label, waitCount);
        notified = true;
        nextNotifyAt = Date.now() + 5000;
      }
      await page.waitForTimeout(1500);
      continue;
    }
    return text;
  }

  throw new Error(`timed out waiting for usable page during ${label}`);
}

function isInterestingUrl(url) {
  return (
    url.includes("qt=getjsmods")
    || url.includes("qt=vtileQuest")
    || url.includes("qt=detailConInfo")
    || url.includes("qt=cen")
    || url.includes("fn=MPC_Mgr.getPoiData")
  );
}

async function submitSearch(page, query) {
  const searchInput = page.locator("#sole-input");
  await searchInput.waitFor({ state: "visible", timeout: 15000 });
  await searchInput.fill(query);

  const searchButton = page.locator("#search-button");
  if (await searchButton.count() > 0) {
    await searchButton.click();
    return;
  }

  await searchInput.press("Enter");
}

async function readResultCards(page) {
  return page.locator("li.search-item.base-item").evaluateAll((nodes) => {
    return nodes.slice(0, 10).map((node, index) => {
      const titleNode = node.querySelector("a.n-blue");
      const text = String(node.textContent ?? "").replace(/\s+/g, " ").trim();
      return {
        index,
        title: titleNode?.textContent?.trim() ?? null,
        text: text || null,
      };
    });
  });
}

async function clearTransientBoundaryState(page) {
  await page.evaluate(() => {
    try {
      delete window.innerPoints;
    } catch {
      window.innerPoints = null;
    }
    try {
      delete window.poiResponse;
    } catch {
      window.poiResponse = null;
    }
  }).catch(() => {});
}

async function ensureBaiduQueryPageReady(page, timeoutMs) {
  const currentUrl = page.url();
  const looksLikeBaiduPage = currentUrl.includes("map.baidu.com");
  if (!looksLikeBaiduPage) {
    await page.goto("https://map.baidu.com", {
      waitUntil: "domcontentloaded",
      timeout: 60000,
    });
    return;
  }

  try {
    await waitForUsablePage(page, "homepage", timeoutMs);
    const searchInput = page.locator("#sole-input");
    if (await searchInput.count() > 0) {
      await searchInput.waitFor({ state: "visible", timeout: 5000 });
      return;
    }
  } catch {
    // Fall through to a full reload when the current page state is not reusable.
  }

  await page.goto("https://map.baidu.com", {
    waitUntil: "domcontentloaded",
    timeout: 60000,
  });
}

async function runSingleQuery(context, page, query, outputDir, timeoutMs) {
  const { cdp, captured } = await attachCollector(context, page, outputDir);
  try {
    await ensureBaiduQueryPageReady(page, timeoutMs);
    await page.evaluate((probePageName) => {
      window.name = probePageName;
    }, PROBE_PAGE_NAME).catch(() => {});
    await waitForUsablePage(page, "homepage", timeoutMs);
    console.log("PAGE_READY", await page.title(), page.url());
    await saveStageSnapshot(page, outputDir, "homepage_ready");

    await clearTransientBoundaryState(page);
    console.log("QUERY_SUBMIT", query);
    await submitSearch(page, query);
    await saveStageSnapshot(page, outputDir, "after_query_submit");

    const deadline = Date.now() + timeoutMs;
    const normalizedQuery = normalizeText(query);
    let bodyText = "";
    let searchPollCount = 0;
    let fallbackTriggered = false;
    while (Date.now() < deadline) {
      searchPollCount += 1;
      bodyText = await waitForUsablePage(page, "search", timeoutMs);
      const pageTitle = await page.title();
      const resultCards = await readResultCards(page);
      const resultCount = resultCards.length;
      const hasMatchingResult = resultCards.some((card) => {
        const titleText = normalizeText(card.title);
        const cardText = normalizeText(card.text);
        return (
          (titleText && (titleText.includes(normalizedQuery) || normalizedQuery.includes(titleText)))
          || (cardText && cardText.includes(normalizedQuery))
        );
      });
      const pageLooksUpdated = (
        normalizeText(pageTitle).includes(normalizedQuery)
        || normalizeText(bodyText).includes(normalizedQuery)
        || decodeURIComponent(page.url()).includes(query)
      );
      if (searchPollCount <= 5 || searchPollCount % 10 === 0) {
        console.log("SEARCH_POLL", searchPollCount, "results=", resultCount, "title=", pageTitle);
      }
      if (hasMatchingResult || pageLooksUpdated) {
        break;
      }
      if (!fallbackTriggered && searchPollCount >= 6) {
        console.log("SEARCH_RETRY_TRIGGER", query);
        await submitSearch(page, query);
        fallbackTriggered = true;
      }
      await page.waitForTimeout(800);
    }

    const resultCards = await readResultCards(page);
    const resultCount = resultCards.length;
    console.log("RESULTS_READY", resultCount);
    await saveStageSnapshot(page, outputDir, "results_ready");

    if (resultCount > 0) {
      console.log("CLICK_MATCHING_RESULT");
      const clickResult = await page.evaluate((normalizedQuery) => {
        const normalize = (value) => {
          return String(value ?? "")
            .toLowerCase()
            .replace(/[\s·•．・\-—_()（）\[\]【】,.，、:：/\\]/g, "");
        };
        const nodes = Array.from(document.querySelectorAll("li.search-item.base-item"));
        let bestMatch = null;
        nodes.forEach((node, index) => {
          const titleNode = node.querySelector("a.n-blue");
          const title = titleNode?.textContent?.trim() ?? null;
          const text = String(node.textContent ?? "").replace(/\s+/g, " ").trim();
          const titleText = normalize(title);
          const cardText = normalize(text);
          let score = 99;
          if (titleText && titleText === normalizedQuery) {
            score = 0;
          } else if (titleText && (titleText.includes(normalizedQuery) || normalizedQuery.includes(titleText))) {
            score = 1;
          } else if (cardText && cardText.includes(normalizedQuery)) {
            score = 2;
          }
          if (score >= 99) {
            return;
          }
          if (!bestMatch || score < bestMatch.score) {
            bestMatch = {
              index,
              node,
              title,
              text: text || null,
              score,
            };
          }
        });
        const target = bestMatch?.node?.querySelector("a.n-blue") ?? bestMatch?.node ?? null;
        if (target && bestMatch) {
          target.dispatchEvent(new MouseEvent("click", {
            bubbles: true,
            cancelable: true,
            view: window,
          }));
          return {
            clicked: true,
            index: bestMatch.index,
            score: bestMatch.score,
            title: bestMatch.title,
            text: bestMatch.text,
          };
        }
        return {
          clicked: false,
          reason: "no-matching-result-card",
        };
      }, normalizedQuery);
      await saveJson(path.join(outputDir, "click_result.json"), clickResult);
      if (clickResult.clicked) {
        await page.waitForTimeout(4000);
        bodyText = await waitForUsablePage(page, "after-click", timeoutMs);
        await saveStageSnapshot(page, outputDir, "after_click");
      }
    }

    await saveCandidatePageState(page, outputDir);

    await saveJson(path.join(outputDir, "page.json"), {
      query,
      title: await page.title(),
      url: page.url(),
      bodyHead: bodyText.slice(0, 4000),
      capturedCount: captured.length,
    });
    await page.screenshot({
      path: path.join(outputDir, "screen.png"),
      fullPage: false,
    });
    console.log("PROBE_DONE", outputDir);
    return {
      ok: true,
      query,
      outputDir,
      resultCount,
      title: await page.title(),
      url: page.url(),
      capturedCount: captured.length,
    };
  } catch (error) {
    await saveJson(path.join(outputDir, "probe.error.json"), {
      query,
      error: String(error?.message ?? error),
      stack: error?.stack ?? null,
    });
    console.error("PROBE_FAILED", error);
    return {
      ok: false,
      query,
      outputDir,
      error: String(error?.message ?? error),
    };
  } finally {
    await cdp.detach().catch(() => {});
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const rootOutputDir = path.resolve(args.outputDir, nowTimestampId());
  await mkdir(rootOutputDir, { recursive: true });
  const session = await createBrowserSession(args);
  const { browser, context, page, attached } = session;

  try {
    const results = [];
    for (let index = 0; index < args.queries.length; index += 1) {
      const query = args.queries[index];
      const outputDir = args.queries.length === 1
        ? rootOutputDir
        : path.join(
          rootOutputDir,
          `${String(index + 1).padStart(2, "0")}_${slugifySegment(query)}`,
        );
      await mkdir(outputDir, { recursive: true });
      console.log("QUERY_START", index + 1, "/", args.queries.length, query);
      const result = await runSingleQuery(context, page, query, outputDir, args.timeoutMs);
      results.push(result);

      if (index < args.queries.length - 1) {
        await new Promise((resolve) => setTimeout(resolve, 1500));
      }
    }

    await saveJson(path.join(rootOutputDir, "batch_summary.json"), {
      queryCount: args.queries.length,
      queries: args.queries,
      results: results.map((result) => ({
        ...result,
        page: undefined,
      })),
    });

    const hasFailure = results.some((result) => !result.ok);
    if (args.keepOpen) {
      await keepBrowserOpen(
        hasFailure ? "BROWSER_STAYS_OPEN_ON_ERROR" : "BROWSER_STAYS_OPEN",
        rootOutputDir,
      );
    } else {
      if (!attached) {
        await context.close();
        await browser.close();
      }
    }

    if (hasFailure) {
      throw new Error("one or more query probes failed");
    }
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
