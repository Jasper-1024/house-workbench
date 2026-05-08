import fs from "node:fs";
import process from "node:process";

import playwrightPkg from "../node_modules/playwright/index.js";

const { chromium } = playwrightPkg;

const HUBS = [
  {
    code: "tj",
    name: "天津站",
    aliases: ["天津站"],
    label: "天津",
    fieldName: "metro_commute_tianjin_minutes",
  },
  {
    code: "tjx",
    name: "天津西站",
    aliases: ["天津西站", "西站"],
    label: "天津西",
    fieldName: "metro_commute_tianjinxi_minutes",
  },
  {
    code: "tjb",
    name: "天津北站",
    aliases: ["天津北站", "北站"],
    label: "天津北",
    fieldName: "metro_commute_tianjinbei_minutes",
  },
];
const WALKING_METERS_PER_MINUTE = 80;

function estimateWalkingMinutes(distanceMeters) {
  if (typeof distanceMeters !== "number" || Number.isNaN(distanceMeters) || distanceMeters < 0) {
    return null;
  }
  if (distanceMeters === 0) {
    return 0;
  }
  return Math.max(1, Math.ceil(distanceMeters / WALKING_METERS_PER_MINUTE));
}

function listAvailableHubCommutes(commuteOptions) {
  return HUBS
    .map((hub) => ({
      hub,
      commute: commuteOptions?.[hub.code] || null,
    }))
    .filter(({ commute }) => typeof commute?.commute_minutes === "number");
}

function buildBestCommute(commuteOptions) {
  let bestCommute = null;
  for (const { commute } of listAvailableHubCommutes(commuteOptions)) {
    if (!bestCommute || commute.commute_minutes < bestCommute.commute_minutes) {
      bestCommute = commute;
    }
  }
  return bestCommute;
}

function buildCommuteSummaryText(selectedStation, commuteOptions) {
  if (!selectedStation || typeof selectedStation.walking_distance_meters !== "number") {
    return null;
  }
  const walkingMinutes = estimateWalkingMinutes(selectedStation.walking_distance_meters);
  if (walkingMinutes === null) {
    return null;
  }
  const hubSegments = listAvailableHubCommutes(commuteOptions).map(
    ({ hub, commute }) => `${hub.label} ${commute.commute_minutes + walkingMinutes}min`,
  );
  if (!hubSegments.length) {
    return null;
  }
  return `${selectedStation.station_name} ${selectedStation.walking_distance_meters}m/${hubSegments.join(" ")}`;
}

function buildExplicitCommuteFields(commuteOptions) {
  const fields = {};
  for (const hub of HUBS) {
    const commuteMinutes = commuteOptions?.[hub.code]?.commute_minutes;
    fields[hub.fieldName] = typeof commuteMinutes === "number" ? commuteMinutes : null;
  }
  return fields;
}

function parseArgs(argv) {
  const args = {
    key: process.env.VITE_AMAP_KEY || "",
    securityJsCode: process.env.VITE_AMAP_SECURITY_JS_CODE || "",
    city: "120000",
    headless: true,
    inputPath: "",
    stationRadiusMeters: 2500,
    stationLimit: 6,
    maxWalkingCandidates: 4,
    projectDelayMs: 500,
    transferDelayMs: 500,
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
    if (current === "--input-path") {
      args.inputPath = argv[index + 1] ?? "";
      index += 1;
      continue;
    }
    if (current === "--station-radius-meters") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed > 0) {
        args.stationRadiusMeters = parsed;
      }
      index += 1;
      continue;
    }
    if (current === "--station-limit") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed > 0) {
        args.stationLimit = parsed;
      }
      index += 1;
      continue;
    }
    if (current === "--max-walking-candidates") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed > 0) {
        args.maxWalkingCandidates = parsed;
      }
      index += 1;
      continue;
    }
    if (current === "--project-delay-ms") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed >= 0) {
        args.projectDelayMs = parsed;
      }
      index += 1;
      continue;
    }
    if (current === "--transfer-delay-ms") {
      const parsed = Number(argv[index + 1] ?? "");
      if (!Number.isNaN(parsed) && parsed >= 0) {
        args.transferDelayMs = parsed;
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
  if (!args.inputPath) {
    throw new Error("missing --input-path");
  }
  return args;
}

function readProjects(inputPath) {
  const raw = fs.readFileSync(inputPath, "utf-8");
  const payload = JSON.parse(raw);
  if (!Array.isArray(payload)) {
    throw new Error("probe input must be a JSON list");
  }
  return payload;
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
    url: `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(
      key,
    )}&plugin=AMap.PlaceSearch,AMap.Walking,AMap.Transfer`,
  });
  await page.waitForFunction(
    () => !!window.AMap && !!window.AMap.PlaceSearch && !!window.AMap.Walking && !!window.AMap.Transfer,
    null,
    { timeout: 30000 },
  );
}

async function probeProjects(
  page,
  {
    city,
    stationRadiusMeters,
    stationLimit,
    maxWalkingCandidates,
    projectDelayMs,
    transferDelayMs,
    projects,
  },
) {
  return await page.evaluate(
    async ({
      city,
      stationRadiusMeters,
      stationLimit,
      maxWalkingCandidates,
      projectDelayMs,
      projects,
      hubs,
      transferDelayMs,
    }) => {
      const map = new window.AMap.Map("map", {
        zoom: 11,
        center: [117.200983, 39.084158],
        resizeEnable: true,
      });
      const sleep = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));
      const transferCache = new Map();
      const listAvailableHubCommutes = (commuteOptions) =>
        hubs
          .map((hub) => ({
            hub,
            commute: commuteOptions?.[hub.code] || null,
          }))
          .filter(({ commute }) => typeof commute?.commute_minutes === "number");
      const buildBestCommute = (commuteOptions) => {
        let bestCommute = null;
        for (const { commute } of listAvailableHubCommutes(commuteOptions)) {
          if (!bestCommute || commute.commute_minutes < bestCommute.commute_minutes) {
            bestCommute = commute;
          }
        }
        return bestCommute;
      };
      const buildCommuteSummaryText = (selectedStation, commuteOptions) => {
        if (!selectedStation || typeof selectedStation.walking_distance_meters !== "number") {
          return null;
        }
        const estimateWalkingMinutes = (distanceMeters) => {
          if (
            typeof distanceMeters !== "number" ||
            Number.isNaN(distanceMeters) ||
            distanceMeters < 0
          ) {
            return null;
          }
          if (distanceMeters === 0) {
            return 0;
          }
          return Math.max(1, Math.ceil(distanceMeters / 80));
        };
        const walkingMinutes = estimateWalkingMinutes(selectedStation.walking_distance_meters);
        if (walkingMinutes === null) {
          return null;
        }
        const hubSegments = listAvailableHubCommutes(commuteOptions).map(
          ({ hub, commute }) => `${hub.label} ${commute.commute_minutes + walkingMinutes}min`,
        );
        if (!hubSegments.length) {
          return null;
        }
        return `${selectedStation.station_name} ${selectedStation.walking_distance_meters}m/${hubSegments.join(" ")}`;
      };
      const buildExplicitCommuteFields = (commuteOptions) => {
        const fields = {};
        for (const hub of hubs) {
          const commuteMinutes = commuteOptions?.[hub.code]?.commute_minutes;
          fields[hub.fieldName] = typeof commuteMinutes === "number" ? commuteMinutes : null;
        }
        return fields;
      };

      const normalizeStationName = (value) => {
        if (typeof value !== "string") {
          return "";
        }
        return value
          .trim()
          .replace(/[\(（]\s*地铁站\s*[\)）]/g, "")
          .replace(/\s*地铁站\s*/g, "")
          .replace(/\s*[\-－—]?\s*[A-Za-z0-9]+口$/g, "")
          .replace(/[\(（]\s*[A-Za-z0-9]+口\s*[\)）]$/g, "")
          .trim();
      };

      const parseLineNames = (value) => {
        if (typeof value !== "string" || !value.trim()) {
          return [];
        }
        return value
          .split(/[\/、,，\s]+/)
          .map((item) => item.trim())
          .filter(Boolean);
      };

      const isSameStationHub = (stationName, hub) => {
        const normalizedStation = normalizeStationName(stationName);
        if (!normalizedStation) {
          return false;
        }
        const normalizedHubNames = [hub.name, ...(Array.isArray(hub.aliases) ? hub.aliases : [])]
          .map((name) => normalizeStationName(name))
          .filter(Boolean);
        return normalizedHubNames.includes(normalizedStation);
      };

      const searchNearbyStations = (center) =>
        new Promise((resolve) => {
          const placeSearch = new window.AMap.PlaceSearch({
            city,
            citylimit: true,
            pageSize: stationLimit,
            pageIndex: 1,
            extensions: "base",
          });
          placeSearch.searchNearBy("地铁站", center, stationRadiusMeters, (status, result) => {
            resolve({
              status,
              info: result?.info || null,
              pois: Array.isArray(result?.poiList?.pois) ? result.poiList.pois : [],
            });
          });
        });

      const measureWalking = (origin, destination) =>
        new Promise((resolve) => {
          const walking = new window.AMap.Walking({
            hideMarkers: true,
            autoFitView: false,
          });
          walking.search(origin, destination, (status, result) => {
            const route = Array.isArray(result?.routes) ? result.routes[0] : null;
            resolve({
              status,
              info: result?.info || null,
              distance:
                route && typeof route.distance === "number"
                  ? route.distance
                  : null,
              time:
                route && typeof route.time === "number"
                  ? route.time
                  : null,
            });
          });
        });

      const measureTransfer = async (stationName, hub) => {
        const cacheKey = `${stationName}=>${hub.code}`;
        if (transferCache.has(cacheKey)) {
          return transferCache.get(cacheKey);
        }

        const runQuery = (keyword) =>
          new Promise((resolve) => {
            const transfer = new window.AMap.Transfer({
              city: "天津市",
              policy: window.AMap.TransferPolicy.LEAST_TIME,
              nightflag: false,
              hideMarkers: true,
              autoFitView: false,
            });
            transfer.search(
              [
                { keyword, city: "天津市" },
                { keyword: hub.name, city: "天津市" },
              ],
              (status, result) => {
                const firstPlan = Array.isArray(result?.plans) ? result.plans[0] : null;
                resolve({
                  status,
                  info: result?.info || null,
                  commute_minutes:
                    firstPlan && typeof firstPlan.time === "number"
                      ? Math.round(firstPlan.time / 60)
                      : null,
                  raw_time_seconds:
                    firstPlan && typeof firstPlan.time === "number" ? firstPlan.time : null,
                  raw_walking_distance_meters:
                    firstPlan && typeof firstPlan.walking_distance === "number"
                      ? firstPlan.walking_distance
                      : null,
                  plan_count: Array.isArray(result?.plans) ? result.plans.length : 0,
                  query_station_name: keyword,
                });
              },
            );
          });

        const buildAttemptPairs = () => {
          const originCandidates = [];
          const destinationCandidates = [];
          const seenPairs = new Set();
          const normalizedName = normalizeStationName(stationName);

          for (const candidate of [stationName, normalizedName]) {
            if (typeof candidate !== "string" || !candidate.trim()) {
              continue;
            }
            if (!originCandidates.includes(candidate)) {
              originCandidates.push(candidate);
            }
          }

          for (const candidate of [hub.name, ...(Array.isArray(hub.aliases) ? hub.aliases : [])]) {
            if (typeof candidate !== "string" || !candidate.trim()) {
              continue;
            }
            if (!destinationCandidates.includes(candidate)) {
              destinationCandidates.push(candidate);
            }
          }

          const attempts = [];
          for (const origin of originCandidates) {
            for (const destination of destinationCandidates) {
              const pairKey = `${origin}=>${destination}`;
              if (seenPairs.has(pairKey)) {
                continue;
              }
              seenPairs.add(pairKey);
              attempts.push({ origin, destination });
            }
          }
          return attempts;
        };

        let result = null;
        const attempts = buildAttemptPairs();
        for (let attemptIndex = 0; attemptIndex < attempts.length; attemptIndex += 1) {
          const attempt = attempts[attemptIndex];
          result = await new Promise((resolve) => {
            const transfer = new window.AMap.Transfer({
              city: "天津市",
              policy: window.AMap.TransferPolicy.LEAST_TIME,
              nightflag: false,
              hideMarkers: true,
              autoFitView: false,
            });
            transfer.search(
              [
                { keyword: attempt.origin, city: "天津市" },
                { keyword: attempt.destination, city: "天津市" },
              ],
              (status, rawResult) => {
                const firstPlan = Array.isArray(rawResult?.plans) ? rawResult.plans[0] : null;
                resolve({
                  status,
                  info: rawResult?.info || null,
                  commute_minutes:
                    firstPlan && typeof firstPlan.time === "number"
                      ? Math.round(firstPlan.time / 60)
                      : null,
                  raw_time_seconds:
                    firstPlan && typeof firstPlan.time === "number" ? firstPlan.time : null,
                  raw_walking_distance_meters:
                    firstPlan && typeof firstPlan.walking_distance === "number"
                      ? firstPlan.walking_distance
                      : null,
                  plan_count: Array.isArray(rawResult?.plans) ? rawResult.plans.length : 0,
                  query_station_name: attempt.origin,
                  query_hub_name: attempt.destination,
                });
              },
            );
          });
          if (result?.status === "complete" && typeof result?.commute_minutes === "number") {
            break;
          }
          if (transferDelayMs > 0 && attemptIndex + 1 < attempts.length) {
            await sleep(transferDelayMs);
          }
        }
        const normalizedName = normalizeStationName(stationName);
        if (
          (!result || result.status !== "complete" || typeof result.commute_minutes !== "number") &&
          normalizedName &&
          normalizedName !== stationName
        ) {
          result = await runQuery(normalizedName);
        }

        if (
          (!result || result.status !== "complete" || typeof result.commute_minutes !== "number") &&
          isSameStationHub(normalizedName || stationName, hub)
        ) {
          result = {
            status: "complete",
            info: "SAME_STATION_FALLBACK",
            commute_minutes: 0,
            raw_time_seconds: 0,
            raw_walking_distance_meters: 0,
            plan_count: 0,
            query_station_name: normalizedName || stationName,
          };
        }

        const enriched = {
          hub_code: hub.code,
          hub_name: hub.name,
          ...(result || {}),
        };
        transferCache.set(cacheKey, enriched);
        return enriched;
      };

      const results = [];
      const failures = [];

      for (let index = 0; index < projects.length; index += 1) {
        const project = projects[index];
        try {
          const lng = Number(project?.longitude_gcj02);
          const lat = Number(project?.latitude_gcj02);
          if (!Number.isFinite(lng) || !Number.isFinite(lat)) {
            results.push({
              project_id: project?.project_id || null,
              display_name: project?.display_name || null,
              district: project?.district || null,
              probe_status: "missing_project_coordinate",
            });
            continue;
          }

          const center = [lng, lat];
          const nearby = await searchNearbyStations(center);
          const rawCandidates = nearby.pois
            .map((poi) => {
              const poiLng = poi?.location?.lng;
              const poiLat = poi?.location?.lat;
              if (typeof poiLng !== "number" || typeof poiLat !== "number") {
                return null;
              }
              const rawStationName = typeof poi.name === "string" ? poi.name : null;
              const normalizedStationName = normalizeStationName(rawStationName);
              return {
                raw_station_name: rawStationName,
                station_name: normalizedStationName || rawStationName,
                line_names: parseLineNames(poi.address),
                address: typeof poi.address === "string" ? poi.address : null,
                type: typeof poi.type === "string" ? poi.type : null,
                location: `${poiLng},${poiLat}`,
                longitude_gcj02: poiLng,
                latitude_gcj02: poiLat,
                straight_line_distance_meters:
                  typeof poi.distance === "number" ? poi.distance : null,
              };
            })
            .filter(Boolean);

          const walkingCandidates = [];
          for (const candidate of rawCandidates.slice(0, maxWalkingCandidates)) {
            const walking = await measureWalking(center, [
              candidate.longitude_gcj02,
              candidate.latitude_gcj02,
            ]);
            walkingCandidates.push({
              ...candidate,
              walking_status: walking.status,
              walking_info: walking.info,
              walking_distance_meters:
                typeof walking.distance === "number"
                  ? Math.round(walking.distance)
                  : candidate.straight_line_distance_meters,
              walking_duration_minutes:
                typeof walking.time === "number" ? Math.round(walking.time / 60) : null,
              walking_distance_source:
                typeof walking.distance === "number" ? "walking_route" : "place_search_distance",
            });
          }

          walkingCandidates.sort((left, right) => {
            const leftDistance =
              typeof left.walking_distance_meters === "number" ? left.walking_distance_meters : Number.MAX_SAFE_INTEGER;
            const rightDistance =
              typeof right.walking_distance_meters === "number" ? right.walking_distance_meters : Number.MAX_SAFE_INTEGER;
            if (leftDistance !== rightDistance) {
              return leftDistance - rightDistance;
            }
            return (left.station_name || "").localeCompare(right.station_name || "", "zh-Hans-CN");
          });

          const dedupedCandidates = [];
          const seenStationNames = new Set();
          for (const candidate of walkingCandidates) {
            const stationKey = candidate.station_name || candidate.raw_station_name || candidate.location;
            if (seenStationNames.has(stationKey)) {
              continue;
            }
            seenStationNames.add(stationKey);
            dedupedCandidates.push(candidate);
          }

          const selectedStation = dedupedCandidates[0] || null;
          const commuteOptions = {};
          if (selectedStation?.station_name) {
            for (const hub of hubs) {
              const commute = await measureTransfer(
                selectedStation.raw_station_name || selectedStation.station_name,
                hub,
              );
              commuteOptions[hub.code] = commute;
              if (transferDelayMs > 0) {
                await sleep(transferDelayMs);
              }
            }
          }

          const bestCommute = buildBestCommute(commuteOptions);
          const summaryText = buildCommuteSummaryText(selectedStation, commuteOptions);

          results.push({
            project_id: project?.project_id || null,
            display_name: project?.display_name || null,
            district: project?.district || null,
            longitude_gcj02: lng,
            latitude_gcj02: lat,
            source: "amap_jsapi",
            probe_status: summaryText
              ? "complete"
              : selectedStation
                ? "missing_commute"
                : "missing_station",
            nearby_station_count: rawCandidates.length,
            selected_station: selectedStation,
            station_candidates: dedupedCandidates,
            commute_options: commuteOptions,
            metro_station_name: selectedStation?.station_name || null,
            nearest_metro_station_name: selectedStation?.station_name || null,
            ...buildExplicitCommuteFields(commuteOptions),
            metro_walking_distance_meters:
              typeof selectedStation?.walking_distance_meters === "number"
                ? selectedStation.walking_distance_meters
                : null,
            nearest_metro_distance_meters:
              typeof selectedStation?.walking_distance_meters === "number"
                ? selectedStation.walking_distance_meters
                : null,
            metro_commute_hub_code: bestCommute?.hub_code || null,
            metro_commute_minutes:
              typeof bestCommute?.commute_minutes === "number"
                ? bestCommute.commute_minutes
                : null,
            metro_commute_summary_text: summaryText,
            summary_text: summaryText,
          });
        } catch (error) {
          failures.push({
            project_id: project?.project_id || null,
            display_name: project?.display_name || null,
            error: String(error?.stack || error?.message || error),
          });
        }

        if (projectDelayMs > 0 && index + 1 < projects.length) {
          await sleep(projectDelayMs);
        }
      }

      map.destroy();
      return {
        results,
        failures,
      };
    },
    {
      city,
      stationRadiusMeters,
      stationLimit,
      maxWalkingCandidates,
      projectDelayMs,
      transferDelayMs,
      projects,
      hubs: HUBS,
    },
  );
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const projects = readProjects(args.inputPath);
  const browser = await chromium.launch({ headless: args.headless });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });

  try {
    await loadSdk(page, args);
    const payload = await probeProjects(page, {
      city: args.city,
      stationRadiusMeters: args.stationRadiusMeters,
      stationLimit: args.stationLimit,
      maxWalkingCandidates: args.maxWalkingCandidates,
      projectDelayMs: args.projectDelayMs,
      transferDelayMs: args.transferDelayMs,
      projects,
    });
    process.stdout.write(`${JSON.stringify(payload, null, 2)}\n`);
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  process.stderr.write(`${String(error?.stack || error?.message || error)}\n`);
  process.exit(1);
});
