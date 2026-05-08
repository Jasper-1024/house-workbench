import process from "node:process";

import playwrightPkg from "../node_modules/playwright/index.js";

const { chromium } = playwrightPkg;

function parseArgs(argv) {
  const args = {
    key: process.env.VITE_AMAP_KEY || "",
    securityJsCode: process.env.VITE_AMAP_SECURITY_JS_CODE || "",
    city: "120000",
    pageSize: 5,
    headless: true,
    queries: [],
  };

  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === "--key") {
      args.key = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--security-js-code") {
      args.securityJsCode = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--city") {
      args.city = argv[index + 1] ?? args.city;
      index += 1;
      continue;
    }
    if (current === "--page-size") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed > 0) {
        args.pageSize = parsed;
      }
      index += 1;
      continue;
    }
    if (current === "--query") {
      const query = argv[index + 1] ?? "";
      if (query.trim()) {
        args.queries.push(query.trim());
      }
      index += 1;
      continue;
    }
    if (current === "--headed") {
      args.headless = false;
    }
  }

  if (!args.key) {
    throw new Error("missing --key or VITE_AMAP_KEY");
  }
  if (!args.securityJsCode) {
    throw new Error("missing --security-js-code or VITE_AMAP_SECURITY_JS_CODE");
  }
  if (args.queries.length === 0) {
    throw new Error("missing --query");
  }
  return args;
}

async function loadSdk(page, { key, securityJsCode }) {
  await page.addInitScript((code) => {
    window._AMapSecurityConfig = { securityJsCode: code };
  }, securityJsCode);

  await page.goto(
    "data:text/html,<html><body><div id=\"map\" style=\"width:960px;height:640px\"></div></body></html>",
    { waitUntil: "load" },
  );
  await page.addScriptTag({
    url: `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(key)}&plugin=AMap.PlaceSearch,AMap.DistrictSearch,AMap.AutoComplete`,
  });
  await page.waitForFunction(() => !!window.AMap && !!window.AMap.PlaceSearch, null, {
    timeout: 30000,
  });
}

async function probeQueries(page, { city, pageSize, queries }) {
  return await page.evaluate(async ({ city, pageSize, queries }) => {
    const map = new window.AMap.Map("map", {
      zoom: 11,
      center: [117.200983, 39.084158],
      resizeEnable: true,
    });

    const runQuery = (query) =>
      new Promise((resolve) => {
        const placeSearch = new window.AMap.PlaceSearch({
          city,
          citylimit: true,
          pageSize,
          pageIndex: 1,
          extensions: "base",
        });
        placeSearch.search(query, (status, result) => {
          const pois = result?.poiList?.pois || [];
          resolve({
            query,
            status,
            info: result?.info || null,
            count: pois.length,
            pois: pois.map((poi) => ({
              id: poi.id || null,
              name: poi.name || null,
              type: poi.type || null,
              typecode: poi.typecode || null,
              address: poi.address || null,
              location:
                poi.location && typeof poi.location.lng === "number" && typeof poi.location.lat === "number"
                  ? `${poi.location.lng},${poi.location.lat}`
                  : null,
              pname: poi.pname || null,
              cityname: poi.cityname || null,
              adname: poi.adname || null,
            })),
          });
        });
      });

    const results = [];
    for (const query of queries) {
      results.push(await runQuery(query));
    }
    map.destroy();
    return results;
  }, { city, pageSize, queries });
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const browser = await chromium.launch({ headless: args.headless });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });

  try {
    await loadSdk(page, args);
    const results = await probeQueries(page, args);
    process.stdout.write(`${JSON.stringify(results, null, 2)}\n`);
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  process.stderr.write(`${String(error?.stack || error?.message || error)}\n`);
  process.exit(1);
});
