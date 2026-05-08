import { loadOfficialAmapSdk } from "./officialAmapLoader.js";
import { getDistrictBoundaryFeature } from "./districtBoundaries.js";
import { asError } from "./errors.js";
import {
  appendBoundaryDraftPart,
  buildBoundaryDraftFromBoundary,
  getRenderableBoundaryPolygons,
  getRenderableBoundaryPoints,
  getBoundaryDraftPartCount,
  hasRenderableBoundary,
  translateBoundaryDraftPart,
  updateBoundaryDraftPart
} from "./projectGeometry.js";
import { resolveProjectBuildingPoints } from "./projectBuildingPoints.js";
import {
  createProjectMarkerContent,
  DEFAULT_MAP_LABEL_FIELDS,
  normalizeMapLabelFields
} from "./projectMapLabels.js";
import {
  buildBuildingAreaSummary,
  buildBuildingRoomCounts,
  buildBuildingTopFloorLabel,
  normalizeBuildingDisplayName
} from "./projectBuildingSummary.js";

const CLUSTER_ACTIVATION_THRESHOLD = 24;
const CLUSTER_CLICK_ZOOM_STEP = 2;
const CLUSTER_MAX_EXPAND_ZOOM = 18;
const CONTEXT_MENU_VIEWPORT_MIN_WIDTH = 901;
const CONTEXT_MENU_EDGE_PADDING = 12;
const CONTEXT_MENU_FALLBACK_WIDTH = 140;
const EDITED_POINT_AUTOFOCUS_DISTANCE_METERS = 500;
const MAP_FIT_VIEW_PADDING = [72, 72, 72, 72];
const PROJECT_MARKER_ANCHOR = "top-left";
const PROJECT_MARKER_OFFSET = Object.freeze({
  x: -11,
  y: -11
});
const CLUSTER_MARKER_ANCHOR = "center";
const CLUSTER_MARKER_OFFSET = Object.freeze({
  x: 0,
  y: 0
});
const CLUSTER_CLICK_HANDLER = Symbol("clusterClickHandler");
const DEFAULT_MAP_CENTER = [105, 35];
const POI_SEARCH_PAGE_SIZE = 20;
const DISTRICT_BOUNDARY_Z_INDEX = 9;
const DISTRICT_BOUNDARY_STROKE_WEIGHT = 2;
const DISTRICT_BOUNDARY_STROKE_COLOR = "#0f766e";
const DISTRICT_BOUNDARY_FILL_COLOR = "#14b8a6";
const DISTRICT_BOUNDARY_FILL_OPACITY = 0.08;
const DISTRICT_BOUNDARY_STROKE_OPACITY = 0.95;
const PROJECT_BOUNDARY_Z_INDEX = 10;
const PROJECT_BOUNDARY_STROKE_WEIGHT = 2;
const PROJECT_BOUNDARY_STROKE_COLOR = "#e11d48";
const PROJECT_BOUNDARY_FILL_COLOR = "#ffe4e6";
const PROJECT_BOUNDARY_FILL_OPACITY = 0.07;
const PROJECT_BOUNDARY_STROKE_OPACITY = 0.94;
const SELECTED_PROJECT_BOUNDARY_Z_INDEX = 19;
const SELECTED_PROJECT_BOUNDARY_STROKE_WEIGHT = 3;
const SELECTED_PROJECT_BOUNDARY_STROKE_COLOR = "#f97316";
const SELECTED_PROJECT_BOUNDARY_FILL_COLOR = "#fed7aa";
const SELECTED_PROJECT_BOUNDARY_FILL_OPACITY = 0.16;
const SELECTED_PROJECT_BOUNDARY_STROKE_OPACITY = 0.94;
const SELECTED_PROJECT_BOUNDARY_INACTIVE_STROKE_COLOR = "#f97316";
const SELECTED_PROJECT_BOUNDARY_INACTIVE_FILL_COLOR = "#fed7aa";
const SELECTED_PROJECT_BOUNDARY_INACTIVE_FILL_OPACITY = 0.015;
const SELECTED_PROJECT_BOUNDARY_INACTIVE_STROKE_OPACITY = 0.22;
const EDITOR_BOUNDARY_CANDIDATE_Z_INDEX = 18;
const EDITOR_BOUNDARY_CANDIDATE_STROKE_WEIGHT = 2;
const EDITOR_BOUNDARY_CANDIDATE_STROKE_COLOR = "#0891b2";
const EDITOR_BOUNDARY_CANDIDATE_FILL_COLOR = "#cffafe";
const EDITOR_BOUNDARY_CANDIDATE_FILL_OPACITY = 0.08;
const EDITOR_BOUNDARY_CANDIDATE_STROKE_OPACITY = 0.78;
const EDITOR_BOUNDARY_CANDIDATE_SELECTED_STROKE_COLOR = "#0f766e";
const EDITOR_BOUNDARY_CANDIDATE_SELECTED_FILL_COLOR = "#ccfbf1";
const EDITOR_BOUNDARY_CANDIDATE_SELECTED_FILL_OPACITY = 0.12;
const EDITOR_BOUNDARY_CANDIDATE_SELECTED_STROKE_OPACITY = 0.92;
const EDITOR_MARKER_Z_INDEX = 20;
const EDITOR_DRAFT_MARKER_Z_INDEX = 21;
const PROJECT_CREATE_MARKER_Z_INDEX = 22;
const POI_MARKER_Z_INDEX = 17;
const BUILDING_MARKER_Z_INDEX = 21;
const COPILOT_OVERLAY_ROUTE_Z_INDEX = 23;
const COPILOT_OVERLAY_MARKER_Z_INDEX = 24;
const COPILOT_OVERLAY_ROUTE_COLOR = "#2563eb";
const COPILOT_OVERLAY_ROUTE_WEIGHT = 6;
const BUILDING_MARKER_ANCHOR = "bottom-center";
const HIDDEN_PROJECT_MARKER_CONTENT =
  '<span class="project-marker project-marker--hidden" aria-hidden="true"></span>';

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function getMapCenter(projects) {
  if (!Array.isArray(projects) || projects.length === 0) {
    return [...DEFAULT_MAP_CENTER];
  }

  const longitude =
    projects.reduce((sum, project) => sum + project.longitude_gcj02, 0) /
    projects.length;
  const latitude =
    projects.reduce((sum, project) => sum + project.latitude_gcj02, 0) /
    projects.length;

  return [longitude, latitude];
}

function normalizeMapViewport(viewport) {
  if (!viewport || typeof viewport !== "object") {
    return null;
  }

  const centerLng = Number(viewport.centerLng);
  const centerLat = Number(viewport.centerLat);
  const zoom = Number(viewport.zoom);
  if (
    !Number.isFinite(centerLng) ||
    !Number.isFinite(centerLat) ||
    !Number.isFinite(zoom)
  ) {
    return null;
  }

  return {
    centerLat,
    centerLng,
    zoom
  };
}

function getMapViewport(map) {
  if (!map) {
    return null;
  }

  const center = resolveLngLatTuple(map.getCenter?.());
  const zoom = Number(map.getZoom?.());
  if (!center || !Number.isFinite(zoom)) {
    return null;
  }

  return {
    centerLat: center[1],
    centerLng: center[0],
    zoom
  };
}

function createClusterContent(count) {
  return [
    '<span class="project-cluster-marker">',
    `<strong>${count}</strong>`,
    "<span>项目</span>",
    "</span>"
  ].join("");
}

function createPoiMarkerContent(result, { selected = false } = {}) {
  const name = escapeHtml(result?.name || "地图结果");
  return [
    `<span class="poi-marker${selected ? " poi-marker--selected" : ""}">`,
    '<span class="poi-marker__dot" aria-hidden="true"></span>',
    `<span class="poi-marker__label">${name}</span>`,
    "</span>"
  ].join("");
}

function createCopilotOverlayMarkerContent(point, { index } = {}) {
  const badge = escapeHtml(String((index ?? 0) + 1));
  const label = escapeHtml(point?.label || "");
  return [
    '<span class="copilot-map-marker">',
    `<span class="copilot-map-marker__badge">${badge}</span>`,
    label ? `<span class="copilot-map-marker__label">${label}</span>` : "",
    "</span>"
  ].join("");
}

function createProjectCreateMarkerContent() {
  return createProjectMarkerContent(
    {
      display_name: "待添加小区"
    },
    {
      labelFields: [],
      selected: false
    }
  );
}

function resolveBuildingAvailabilityRatio(building) {
  const normalizedSaleState = String(building?.sale_state || "")
    .trim()
    .toLowerCase();
  const roomCounts = buildBuildingRoomCounts(building);
  const knownRoomCount = roomCounts.available + roomCounts.pending + roomCounts.sold;

  if (knownRoomCount > 0) {
    return Math.min(Math.max(roomCounts.available / knownRoomCount, 0), 1);
  }
  if (normalizedSaleState === "sold_out" || normalizedSaleState === "sold") {
    return 0;
  }
  if (normalizedSaleState === "mixed" || normalizedSaleState === "pending") {
    return 0.35;
  }
  if (normalizedSaleState === "available") {
    return 0.85;
  }
  return null;
}

function buildBuildingMarkerInlineStyle(building) {
  const availabilityRatio = resolveBuildingAvailabilityRatio(building);
  if (availabilityRatio === null) {
    return {
      availabilityPercent: null,
      inlineStyle: "",
      toneClassName: " building-map-marker--unknown"
    };
  }

  const availabilityPercent = Math.round(availabilityRatio * 100);
  const hue = Math.round(availabilityRatio * 120);
  const badgeStart = `hsla(${hue}, 78%, 54%, 0.96)`;
  const badgeEnd = `hsla(${hue}, 82%, 38%, 0.98)`;
  const border = `hsla(${hue}, 90%, 85%, 0.42)`;
  const stemStart = `hsla(${hue}, 78%, 54%, 0.96)`;
  const stemEnd = `hsla(${hue}, 82%, 34%, 0.86)`;

  return {
    availabilityPercent,
    inlineStyle: [
      `--building-marker-badge-start:${badgeStart}`,
      `--building-marker-badge-end:${badgeEnd}`,
      `--building-marker-badge-border:${border}`,
      `--building-marker-stem-start:${stemStart}`,
      `--building-marker-stem-end:${stemEnd}`
    ].join(";"),
    toneClassName: ""
  };
}

function createBuildingMarkerContent(project, building, { editable = false } = {}) {
  const label = escapeHtml(normalizeBuildingDisplayName(project, building));
  const topFloorLabel = escapeHtml(buildBuildingTopFloorLabel(building) || "");
  const areaSummary = escapeHtml(
    buildBuildingAreaSummary(building, {
      includeUnit: false,
      truncateToInteger: true
    }) || ""
  );
  const markerStyle = buildBuildingMarkerInlineStyle(building);
  return [
    `<span class="building-map-marker${markerStyle.toneClassName}${editable ? " building-map-marker--editable" : ""}"${
      markerStyle.inlineStyle ? ` data-availability-percent="${markerStyle.availabilityPercent}" style="${markerStyle.inlineStyle}"` : ""
    }>`,
    '<span class="building-map-marker__badge">',
    '<span class="building-map-marker__header">',
    `<span class="building-map-marker__title">${label}</span>`,
    topFloorLabel ? `<span class="building-map-marker__meta">${topFloorLabel}</span>` : "",
    "</span>",
    areaSummary
      ? `<span class="building-map-marker__meta building-map-marker__meta--secondary">${areaSummary}</span>`
      : "",
    "</span>",
    '<span class="building-map-marker__stem" aria-hidden="true"></span>',
    '<span class="building-map-marker__shadow" aria-hidden="true"></span>',
    "</span>"
  ].join("");
}

function buildPoiAddressText(poi) {
  return [poi?.address, poi?.adname, poi?.cityname]
    .filter((value) => value !== null && value !== undefined && value !== "")
    .join(" ");
}

function normalizePoiResult(query, poi, index) {
  const position = resolveLngLatTuple(poi?.location);
  if (!position) {
    return null;
  }

  return {
    address: buildPoiAddressText(poi),
    cityname: poi?.cityname || null,
    district: poi?.adname || null,
    id: poi?.id || `${query}:${index + 1}`,
    latitude_gcj02: position[1],
    longitude_gcj02: position[0],
    name: poi?.name || `地图结果 ${index + 1}`,
    type: poi?.type || null
  };
}

function createPixel(AMap, offset) {
  return new AMap.Pixel(offset.x, offset.y);
}

function applyProjectMarkerGeometry(AMap, marker) {
  marker.setAnchor?.(PROJECT_MARKER_ANCHOR);
  marker.setOffset?.(createPixel(AMap, PROJECT_MARKER_OFFSET));
}

function applyClusterMarkerGeometry(AMap, marker) {
  marker.setAnchor?.(CLUSTER_MARKER_ANCHOR);
  marker.setOffset?.(createPixel(AMap, CLUSTER_MARKER_OFFSET));
}

function syncMarkerPresentation(
  markerRegistry,
  selectedProjectId,
  labelFields,
  editingProjectId = null
) {
  markerRegistry.forEach(({ marker, project }, projectId) => {
    if (editingProjectId && projectId === editingProjectId) {
      marker.setContent(HIDDEN_PROJECT_MARKER_CONTENT);
      return;
    }

    marker.setContent(
      createProjectMarkerContent(project, {
        labelFields,
        selected: projectId === selectedProjectId
      })
    );
  });
}

function clearMarkerEntries(markerEntries) {
  markerEntries.forEach(({ marker, onClick }) => {
    if (onClick) {
      marker?.off?.("click", onClick);
    }
    marker?.setMap?.(null);
  });
}

function focusProject(map, project) {
  if (!project) {
    return;
  }

  const position = [project.longitude_gcj02, project.latitude_gcj02];

  if (typeof map.panTo === "function") {
    map.panTo(position);
    return;
  }

  map.setCenter?.(position);
}

function focusPoiResult(map, result) {
  if (!result) {
    return;
  }

  const position = [result.longitude_gcj02, result.latitude_gcj02];
  const currentZoom = map.getZoom?.() ?? 11;
  const nextZoom = Math.max(currentZoom, 15);

  if (typeof map.setZoomAndCenter === "function") {
    map.setZoomAndCenter(nextZoom, position);
    return;
  }

  if (typeof map.panTo === "function") {
    map.panTo(position);
  } else {
    map.setCenter?.(position);
  }
  map.setZoom?.(nextZoom);
}

function isDesktopViewport() {
  if (typeof window === "undefined") {
    return true;
  }

  return window.innerWidth >= CONTEXT_MENU_VIEWPORT_MIN_WIDTH;
}

function resolvePixelTuple(value) {
  if (Array.isArray(value) && value.length >= 2) {
    const x = Number(value[0]);
    const y = Number(value[1]);
    if (Number.isFinite(x) && Number.isFinite(y)) {
      return [x, y];
    }
  }

  if (value && typeof value.getX === "function" && typeof value.getY === "function") {
    const x = Number(value.getX());
    const y = Number(value.getY());
    if (Number.isFinite(x) && Number.isFinite(y)) {
      return [x, y];
    }
  }

  if (value && typeof value === "object") {
    const x = Number(value.x);
    const y = Number(value.y);
    if (Number.isFinite(x) && Number.isFinite(y)) {
      return [x, y];
    }
  }

  return null;
}

function resolveContainerPixelFromPosition(map, AMap, position) {
  const normalizedPosition = resolveLngLatTuple(position);
  if (!normalizedPosition) {
    return null;
  }

  const lngLat =
    typeof AMap?.LngLat === "function"
      ? new AMap.LngLat(normalizedPosition[0], normalizedPosition[1])
      : normalizedPosition;
  return resolvePixelTuple(map.lngLatToContainer?.(lngLat));
}

function approximatePointDistanceMeters(left, right) {
  if (!Array.isArray(left) || !Array.isArray(right)) {
    return 0;
  }

  const averageLatitudeRadians = (((left[1] + right[1]) / 2) * Math.PI) / 180;
  const deltaLongitudeMeters = (right[0] - left[0]) * 111320 * Math.cos(averageLatitudeRadians);
  const deltaLatitudeMeters = (right[1] - left[1]) * 110540;
  return Math.sqrt(
    deltaLongitudeMeters * deltaLongitudeMeters +
      deltaLatitudeMeters * deltaLatitudeMeters
  );
}

function focusEditedPoint(map, position) {
  const currentZoom = map.getZoom?.() ?? 11;
  const nextZoom = Math.max(currentZoom, 15);

  if (typeof map.setZoomAndCenter === "function") {
    map.setZoomAndCenter(nextZoom, position);
    return;
  }

  if (typeof map.panTo === "function") {
    map.panTo(position);
  } else {
    map.setCenter?.(position);
  }
  map.setZoom?.(nextZoom);
}

function buildMarkerSelectionHandler(
  map,
  markerRegistry,
  onSelectProject,
  project,
  getCurrentLabelFields,
  getCurrentEditingProjectId,
  setCurrentSelectedProjectId
) {
  return () => {
    focusProject(map, project);
    setCurrentSelectedProjectId(project.project_id);
    syncMarkerPresentation(
      markerRegistry,
      project.project_id,
      getCurrentLabelFields(),
      getCurrentEditingProjectId()
    );
    onSelectProject?.(project);
  };
}

function extractClusterProject(context) {
  return extractClusterProjects(context)[0] ?? null;
}

function extractClusterProjects(context) {
  const rawData = context?.data;
  if (Array.isArray(rawData)) {
    return rawData
      .map((item) => item?.project ?? null)
      .filter(Boolean);
  }
  return rawData?.project ? [rawData.project] : [];
}

function buildClusterBounds(AMap, projects) {
  if (
    projects.length === 0 ||
    typeof AMap?.Bounds !== "function" ||
    typeof AMap?.LngLat !== "function"
  ) {
    return null;
  }

  const longitudes = projects.map((project) => project.longitude_gcj02);
  const latitudes = projects.map((project) => project.latitude_gcj02);
  const southWest = new AMap.LngLat(
    Math.min(...longitudes),
    Math.min(...latitudes)
  );
  const northEast = new AMap.LngLat(
    Math.max(...longitudes),
    Math.max(...latitudes)
  );

  return new AMap.Bounds(southWest, northEast);
}

function expandCluster(map, AMap, context) {
  const projects = extractClusterProjects(context);
  const bounds = buildClusterBounds(AMap, projects);

  if (bounds && typeof map.setBounds === "function" && projects.length > 1) {
    map.setBounds(bounds, false, MAP_FIT_VIEW_PADDING);
    return;
  }

  const clusterCenter = context?.marker?.getPosition?.();
  const currentZoom = map.getZoom?.() ?? 11;
  const nextZoom = Math.min(
    currentZoom + CLUSTER_CLICK_ZOOM_STEP,
    CLUSTER_MAX_EXPAND_ZOOM
  );

  if (
    clusterCenter &&
    typeof map.setZoomAndCenter === "function"
  ) {
    map.setZoomAndCenter(nextZoom, clusterCenter);
    return;
  }

  if (clusterCenter && typeof map.panTo === "function") {
    map.panTo(clusterCenter);
  }
  map.setZoom?.(nextZoom);
}

function bindClusterExpandHandler(map, AMap, context) {
  const marker = context?.marker;
  if (!marker || typeof marker.on !== "function") {
    return;
  }

  const previousHandler = marker[CLUSTER_CLICK_HANDLER];
  if (previousHandler && typeof marker.off === "function") {
    marker.off("click", previousHandler);
  }

  const handleExpand = () => {
    expandCluster(map, AMap, context);
  };

  marker.on("click", handleExpand);
  marker[CLUSTER_CLICK_HANDLER] = handleExpand;
}

function geometryToPolygonPaths(geometry) {
  if (!geometry || !Array.isArray(geometry.coordinates)) {
    return [];
  }

  if (geometry.type === "Polygon") {
    return [geometry.coordinates];
  }

  if (geometry.type === "MultiPolygon") {
    return geometry.coordinates;
  }

  return [];
}

function createDistrictBoundaryPolygons(AMap, feature) {
  const polygonPaths = geometryToPolygonPaths(feature?.geometry);

  return polygonPaths.map(
    (polygonRings) =>
      new AMap.Polygon({
        bubble: false,
        cursor: "default",
        fillColor: DISTRICT_BOUNDARY_FILL_COLOR,
        fillOpacity: DISTRICT_BOUNDARY_FILL_OPACITY,
        path: polygonRings.map((ring) =>
          ring.map(([longitude, latitude]) => [longitude, latitude])
        ),
        strokeColor: DISTRICT_BOUNDARY_STROKE_COLOR,
        strokeOpacity: DISTRICT_BOUNDARY_STROKE_OPACITY,
        strokeWeight: DISTRICT_BOUNDARY_STROKE_WEIGHT,
        zIndex: DISTRICT_BOUNDARY_Z_INDEX
      })
  );
}

function clearDistrictBoundaryPolygons(polygons) {
  polygons.forEach((polygon) => {
    polygon.setMap?.(null);
  });
}

function createBoundaryPolygons(AMap, boundaryLike, styles) {
  const polygons = getRenderableBoundaryPolygons(boundaryLike);
  if (polygons.length === 0) {
    return [];
  }

  return polygons.map(
    (polygonRings) =>
      new AMap.Polygon({
        bubble: false,
        cursor: styles.cursor || "default",
        fillColor: styles.fillColor,
        fillOpacity: styles.fillOpacity,
        path:
          polygonRings.length === 1
            ? polygonRings[0].map((point) => [point.lng, point.lat])
            : polygonRings.map((ring) => ring.map((point) => [point.lng, point.lat])),
        strokeColor: styles.strokeColor,
        strokeOpacity: styles.strokeOpacity,
        strokeWeight: styles.strokeWeight,
        zIndex: styles.zIndex
      })
  );
}

function createBoundaryPolygonEntries(
  AMap,
  boundaryLike,
  resolveStyles,
  onPartClick = null,
  onPartHover = null
) {
  const polygons = getRenderableBoundaryPolygons(boundaryLike);
  if (polygons.length === 0) {
    return [];
  }

  const polygonAreaEntries = polygons.map((polygonRings, partIndex) => {
    const outerRing = Array.isArray(polygonRings[0]) ? polygonRings[0] : [];
    const polygonArea = Math.abs(
      outerRing.reduce((sum, point, index) => {
        const nextPoint = outerRing[(index + 1) % outerRing.length];
        if (!nextPoint) {
          return sum;
        }
        return sum + point.lng * nextPoint.lat - nextPoint.lng * point.lat;
      }, 0)
    ) / 2;

    return {
      partIndex,
      polygonArea,
      polygonRings
    };
  });
  const zIndexOffsetsByPartIndex = new Map(
    [...polygonAreaEntries]
      .sort((left, right) => right.polygonArea - left.polygonArea)
      .map((entry, orderIndex) => [entry.partIndex, orderIndex])
  );

  return polygonAreaEntries.map(({ polygonRings, partIndex }) => {
    const styles =
      typeof resolveStyles === "function" ? resolveStyles(partIndex) : resolveStyles;
    const polygon = new AMap.Polygon({
      bubble: false,
      cursor: styles?.cursor || "default",
      fillColor: styles?.fillColor,
      fillOpacity: styles?.fillOpacity,
      path:
        polygonRings.length === 1
          ? polygonRings[0].map((point) => [point.lng, point.lat])
          : polygonRings.map((ring) => ring.map((point) => [point.lng, point.lat])),
      strokeColor: styles?.strokeColor,
      strokeOpacity: styles?.strokeOpacity,
      strokeWeight: styles?.strokeWeight,
      zIndex: (styles?.zIndex || 0) + (zIndexOffsetsByPartIndex.get(partIndex) || 0)
    });
    const eventBindings = [];

    if (typeof onPartClick === "function") {
      const handleClick = () => {
        onPartClick(partIndex);
      };
      polygon.on?.("click", handleClick);
      eventBindings.push({
        eventName: "click",
        handler: handleClick
      });
    }

    if (typeof onPartHover === "function") {
      const handleMouseOver = () => {
        onPartHover(partIndex);
      };
      polygon.on?.("mouseover", handleMouseOver);
      eventBindings.push({
        eventName: "mouseover",
        handler: handleMouseOver
      });
    }

    return {
      eventBindings,
      partIndex,
      polygon
    };
  });
}

function clearProjectBoundaryPolygons(polygons) {
  polygons.forEach((polygonEntry) => {
    const polygon = polygonEntry?.polygon ?? polygonEntry;
    const eventBindings = Array.isArray(polygonEntry?.eventBindings)
      ? polygonEntry.eventBindings
      : [];

    eventBindings.forEach(({ eventName, handler }) => {
      if (eventName && handler) {
        polygon?.off?.(eventName, handler);
      }
    });
    polygon?.setMap?.(null);
  });
}

function resolvePointPosition(point) {
  const longitude = Number(point?.longitude_gcj02);
  const latitude = Number(point?.latitude_gcj02);

  if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
    return null;
  }

  return [longitude, latitude];
}

function resolveLngLatTuple(value) {
  if (Array.isArray(value) && value.length >= 2) {
    const longitude = Number(value[0]);
    const latitude = Number(value[1]);
    if (Number.isFinite(longitude) && Number.isFinite(latitude)) {
      return [longitude, latitude];
    }
  }

  if (
    value &&
    typeof value.getLng === "function" &&
    typeof value.getLat === "function"
  ) {
    const longitude = Number(value.getLng());
    const latitude = Number(value.getLat());
    if (Number.isFinite(longitude) && Number.isFinite(latitude)) {
      return [longitude, latitude];
    }
  }

  if (value && typeof value === "object") {
    const longitude = Number(value.lng);
    const latitude = Number(value.lat);
    if (Number.isFinite(longitude) && Number.isFinite(latitude)) {
      return [longitude, latitude];
    }
  }

  return null;
}

function pointsMatch(left, right) {
  return (
    Array.isArray(left) &&
    Array.isArray(right) &&
    left.length >= 2 &&
    right.length >= 2 &&
    Math.abs(left[0] - right[0]) < 0.0000001 &&
    Math.abs(left[1] - right[1]) < 0.0000001
  );
}

function ensureClosedRing(ring) {
  if (!Array.isArray(ring) || ring.length < 3) {
    return [];
  }

  const normalizedRing = ring
    .map((point) => resolveLngLatTuple(point))
    .filter(Boolean);
  if (normalizedRing.length < 3) {
    return [];
  }

  const firstPoint = normalizedRing[0];
  const lastPoint = normalizedRing[normalizedRing.length - 1];
  if (pointsMatch(firstPoint, lastPoint)) {
    return normalizedRing;
  }

  return [...normalizedRing, firstPoint];
}

function normalizePolygonPathValue(pathValue) {
  if (!Array.isArray(pathValue) || pathValue.length === 0) {
    return [];
  }

  const firstPoint = resolveLngLatTuple(pathValue[0]);
  if (firstPoint) {
    const ring = ensureClosedRing(pathValue);
    return ring.length >= 4 ? [ring] : [];
  }

  return pathValue
    .map((ring) => ensureClosedRing(ring))
    .filter((ring) => ring.length >= 4);
}

function applyPolygonPath(polygon, polygonPath) {
  if (!polygon || polygonPath.length === 0) {
    return;
  }

  polygon.setPath?.(
    polygonPath.length === 1 ? polygonPath[0] : polygonPath
  );
}

function translatePolygonPath(polygonPath, deltaLng, deltaLat) {
  return polygonPath.map((ring) =>
    ring.map(([longitude, latitude]) => [longitude + deltaLng, latitude + deltaLat])
  );
}

function buildTrackedPolygonOverlaySet({
  boundaryCandidateEntries,
  districtBoundaryPolygons,
  projectBoundaryPolygons,
  selectedEditorBoundaryPolygons
}) {
  return new Set([
    ...districtBoundaryPolygons,
    ...projectBoundaryPolygons.map((entry) => entry?.polygon),
    ...boundaryCandidateEntries.map((entry) => entry?.polygon),
    ...selectedEditorBoundaryPolygons.map((entry) => entry?.polygon)
  ]);
}

function createEditorMarkerElement({
  badge,
  deletable = false,
  meta = "",
  onDeleteClick = null,
  status = "neutral",
  title = ""
}) {
  if (typeof document === "undefined") {
    return [
      `<span class="project-editor-marker project-editor-marker--${escapeHtml(status)}">`,
      `<span class="project-editor-marker__badge">${escapeHtml(badge)}</span>`,
      `<span class="project-editor-marker__body">`,
      `<strong class="project-editor-marker__title">${escapeHtml(title || badge)}</strong>`,
      meta
        ? `<span class="project-editor-marker__meta">${escapeHtml(meta)}</span>`
        : "",
      deletable
        ? '<button class="project-editor-marker__delete" type="button" aria-label="删除候选">×</button>'
        : "",
      "</span>",
      "</span>"
    ].join("");
  }

  const root = document.createElement("span");
  root.className = `project-editor-marker project-editor-marker--${status}`;

  const badgeNode = document.createElement("span");
  badgeNode.className = "project-editor-marker__badge";
  badgeNode.textContent = badge;
  root.appendChild(badgeNode);

  const bodyNode = document.createElement("span");
  bodyNode.className = "project-editor-marker__body";

  const titleNode = document.createElement("strong");
  titleNode.className = "project-editor-marker__title";
  titleNode.textContent = title || badge;
  bodyNode.appendChild(titleNode);

  if (meta) {
    const metaNode = document.createElement("span");
    metaNode.className = "project-editor-marker__meta";
    metaNode.textContent = meta;
    bodyNode.appendChild(metaNode);
  }

  if (deletable) {
    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "project-editor-marker__delete";
    deleteButton.setAttribute("aria-label", `删除${title || badge}`);
    deleteButton.textContent = "×";
    deleteButton.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      onDeleteClick?.(event);
    });
    bodyNode.appendChild(deleteButton);
  }

  root.appendChild(bodyNode);
  return root;
}

function createEditorMarker(
  AMap,
  {
    anchor = "bottom-center",
    badge,
    cursor = "default",
    deletable = false,
    draggable = false,
    meta = "",
    onDeleteClick = null,
    offset = null,
    position,
    status = "neutral",
    title = "",
    zIndex = EDITOR_MARKER_Z_INDEX
  }
) {
  return new AMap.Marker({
    anchor,
    content: createEditorMarkerElement({
      badge,
      deletable,
      meta,
      onDeleteClick,
      status,
      title
    }),
    cursor: draggable ? "grab" : cursor,
    draggable,
    offset: offset ? createPixel(AMap, offset) : undefined,
    position,
    zIndex
  });
}

function createEditableProjectMarker(AMap, project, labelFields, position) {
  return new AMap.Marker({
    anchor: PROJECT_MARKER_ANCHOR,
    content: createProjectMarkerContent(project, {
      labelFields,
      selected: true
    }),
    cursor: "grab",
    draggable: true,
    offset: createPixel(AMap, PROJECT_MARKER_OFFSET),
    position,
    title: project?.display_name || "当前项目",
    zIndex: EDITOR_DRAFT_MARKER_Z_INDEX
  });
}

function createPoiMarker(AMap, result, { selected = false } = {}) {
  return new AMap.Marker({
    anchor: "bottom-center",
    content: createPoiMarkerContent(result, { selected }),
    cursor: "pointer",
    position: [result.longitude_gcj02, result.latitude_gcj02],
    title: result.name,
    zIndex: POI_MARKER_Z_INDEX + (selected ? 1 : 0)
  });
}

function createCopilotOverlayMarker(AMap, point, { index = 0 } = {}) {
  return new AMap.Marker({
    anchor: "bottom-center",
    content: createCopilotOverlayMarkerContent(point, { index }),
    cursor: "default",
    position: [point.lng, point.lat],
    title: point?.label || `途经点 ${index + 1}`,
    zIndex: COPILOT_OVERLAY_MARKER_Z_INDEX
  });
}

function createProjectCreateMarker(AMap, position) {
  return new AMap.Marker({
    anchor: PROJECT_MARKER_ANCHOR,
    content: createProjectCreateMarkerContent(),
    cursor: "pointer",
    offset: createPixel(AMap, PROJECT_MARKER_OFFSET),
    position,
    title: "待添加小区",
    zIndex: PROJECT_CREATE_MARKER_Z_INDEX
  });
}

function createBuildingMarker(AMap, project, building) {
  return new AMap.Marker({
    anchor: BUILDING_MARKER_ANCHOR,
    content: createBuildingMarkerContent(project, building),
    cursor: "pointer",
    position: [building.point_longitude_gcj02, building.point_latitude_gcj02],
    title: `${project?.display_name || "项目"} ${building?.building_name || "楼栋"}`,
    zIndex: BUILDING_MARKER_Z_INDEX
  });
}

function createEditableBuildingMarker(AMap, project, building) {
  return new AMap.Marker({
    anchor: BUILDING_MARKER_ANCHOR,
    content: createBuildingMarkerContent(project, building, { editable: true }),
    cursor: "grab",
    draggable: true,
    position: [building.point_longitude_gcj02, building.point_latitude_gcj02],
    title: `${project?.display_name || "项目"} ${building?.building_name || "楼栋"}`,
    zIndex: EDITOR_DRAFT_MARKER_Z_INDEX
  });
}

function clearEditorMarkers(markerEntries) {
  markerEntries.forEach(({ marker, onClick, onDragEnd }) => {
    if (!marker) {
      return;
    }

    if (onClick) {
      marker.off?.("click", onClick);
    }
    if (onDragEnd) {
      marker.off?.("dragend", onDragEnd);
    }
    marker.setMap?.(null);
  });
}

function getProjectsWithRenderableBoundaries(projects) {
  return projects.filter((project) => {
    return hasRenderableBoundary(project?.boundary_summary);
  });
}

function resolveBoundaryCenter(boundaryLike) {
  const points = getRenderableBoundaryPoints(boundaryLike);
  if (points.length === 0) {
    return null;
  }

  const longitude =
    points.reduce((sum, point) => sum + point.lng, 0) / points.length;
  const latitude =
    points.reduce((sum, point) => sum + point.lat, 0) / points.length;

  if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
    return null;
  }

  return [longitude, latitude];
}

function buildEditorFocusOverlays(markerEntries, selectedBoundaryPolygons) {
  return [
    ...selectedBoundaryPolygons
      .map((entry) => entry?.polygon ?? entry)
      .filter(Boolean),
    ...markerEntries
      .map(({ marker }) => marker)
      .filter(Boolean)
  ];
}

function maybeFocusEditedPointChange(map, previousEditorState, nextEditorState) {
  if (!previousEditorState?.enabled || !nextEditorState?.enabled) {
    return;
  }

  if (previousEditorState.projectId !== nextEditorState.projectId) {
    return;
  }

  const previousPosition =
    resolvePointPosition(previousEditorState.draftPoint) ||
    resolvePointPosition(previousEditorState.currentPoint);
  const nextPosition =
    resolvePointPosition(nextEditorState.draftPoint) ||
    resolvePointPosition(nextEditorState.currentPoint);

  if (!previousPosition || !nextPosition || pointsMatch(previousPosition, nextPosition)) {
    return;
  }

  if (
    approximatePointDistanceMeters(previousPosition, nextPosition) <
    EDITED_POINT_AUTOFOCUS_DISTANCE_METERS
  ) {
    return;
  }

  focusEditedPoint(map, nextPosition);
}

function maybeFocusEditorGeometry(
  map,
  previousEditorState,
  nextEditorState,
  markerEntries,
  selectedBoundaryPolygons
) {
  if (!nextEditorState?.enabled) {
    return;
  }

  const nextFocusKey = nextEditorState?.focusKey ?? null;
  const previousFocusKey = previousEditorState?.focusKey ?? null;
  const focusRequested =
    nextFocusKey !== null && nextFocusKey !== previousFocusKey;

  if (!focusRequested) {
    return;
  }

  focusEditorGeometry(
    map,
    nextEditorState,
    buildEditorFocusOverlays(markerEntries, selectedBoundaryPolygons)
  );
}

function focusEditorGeometry(map, editorState, overlays = []) {
  if (!editorState?.enabled) {
    return;
  }

  const usableOverlays = overlays.filter(Boolean);
  if (usableOverlays.length > 0 && typeof map.setFitView === "function") {
    map.setFitView(usableOverlays, false, MAP_FIT_VIEW_PADDING);
    return;
  }

  const draftPosition = resolvePointPosition(editorState.draftPoint);
  const currentPosition = resolvePointPosition(editorState.currentPoint);
  const position = draftPosition || currentPosition;
  if (!position) {
    return;
  }

  if (typeof map.panTo === "function") {
    map.panTo(position);
    return;
  }

  map.setCenter?.(position);
}

export async function initializeProjectMap({
  activeDistrict = null,
  aggregationThreshold = CLUSTER_ACTIVATION_THRESHOLD,
  container,
  editorState = null,
  initialViewport = null,
  labelFields = DEFAULT_MAP_LABEL_FIELDS,
  loadAmapSdk = loadOfficialAmapSdk,
  onEditDraftPointChange,
  onPoiSearchResultsChange,
  poiSearchCity = null,
  poiSearchCityLimit = false,
  onRequestCreateProject,
  onSelectPoiSearchResult,
  onSelectProjectBuilding,
  onSelectProject,
  onViewportChange,
  projectCreationEnabled = false,
  projects,
  showProjectBuildings = true,
  showProjectBoundaries = false
}) {
  if (!container) {
    throw new Error("地图容器不存在。");
  }

  const AMap = await loadAmapSdk();
  const restoredViewport = normalizeMapViewport(initialViewport);
  const map = new AMap.Map(container, {
    center: restoredViewport
      ? [restoredViewport.centerLng, restoredViewport.centerLat]
      : getMapCenter(projects),
    mapStyle: "amap://styles/normal",
    resizeEnable: true,
    viewMode: "2D",
    zoom: restoredViewport?.zoom ?? 11
  });
  const markerRegistry = new Map();
  let cluster = null;
  let currentLabelFields = normalizeMapLabelFields(labelFields);
  let currentDistrictBoundaryPolygons = [];
  let currentEditorMarkerEntries = [];
  let currentEditorState = editorState;
  let currentBoundaryCandidateEntries = [];
  let currentProjectBoundaryPolygons = [];
  let currentSelectedProjectBuildingMarkerEntries = [];
  let currentSelectedEditorBoundaryPolygons = [];
  let currentSelectedProjectId = null;
  let currentShowProjectBuildings = Boolean(showProjectBuildings);
  let currentShowProjectBoundaries = Boolean(showProjectBoundaries);
  let currentBoundaryMouseTool = null;
  let currentBoundaryMouseToolDrawHandler = null;
  let currentBoundaryPolyEditor = null;
  let currentBoundaryPolyEditorBindings = [];
  let currentBoundaryTranslateCleanup = null;
  let currentPoiMarkerEntries = [];
  let currentPoiSearchState = {
    activeQuery: "",
    error: null,
    loading: false,
    requestKey: 0,
    results: [],
    selectedResultId: null
  };
  let currentPlaceSearch = null;
  let currentProjectCreationEnabled = Boolean(projectCreationEnabled);
  let currentProjectCreateMarkerEntry = null;
  let currentProjectCreateContextMenuPoint = null;
  let currentCopilotOverlayVersion = 0;
  let currentCopilotOverlayMarkerEntries = [];
  let currentCopilotOverlayRoutePolyline = null;
  let currentCopilotOverlayRouteRequestKey = 0;
  let currentCopilotOverlayNoticeTimeoutId = null;
  const projectIndex = new Map(
    projects.map((project) => [project.project_id, { ...project }])
  );
  const getEditingProjectId = () =>
    currentEditorState?.enabled ? currentEditorState.projectId : null;
  const getCurrentProjects = () => Array.from(projectIndex.values());
  const isPoiSearchActive = () => Boolean(currentPoiSearchState?.activeQuery);
  const getSelectedProject = () =>
    currentSelectedProjectId ? projectIndex.get(currentSelectedProjectId) || null : null;
  const publishViewportChange = () => {
    onViewportChange?.(getMapViewport(map));
  };
  const getSelectedBoundaryPolygonEntry = () => {
    if (currentSelectedEditorBoundaryPolygons.length === 0) {
      return null;
    }

    const selectedPartIndex =
      Number.isInteger(currentEditorState?.selectedBoundaryPartIndex) &&
      currentEditorState.selectedBoundaryPartIndex >= 0
        ? currentEditorState.selectedBoundaryPartIndex
        : 0;

    return (
      currentSelectedEditorBoundaryPolygons.find(
        (entry) => entry.partIndex === selectedPartIndex
      ) || currentSelectedEditorBoundaryPolygons[0]
    );
  };
  const contextMenuDocument = container.ownerDocument || document;
  const contextMenuWindow = contextMenuDocument.defaultView || window;
  const projectCreateContextMenu = contextMenuDocument.createElement("div");
  projectCreateContextMenu.className = "map-context-menu";
  projectCreateContextMenu.hidden = true;
  projectCreateContextMenu.setAttribute("aria-hidden", "true");
  const projectCreateActionButton = contextMenuDocument.createElement("button");
  projectCreateActionButton.className = "map-context-menu__action";
  projectCreateActionButton.textContent = "添加小区";
  projectCreateActionButton.type = "button";
  projectCreateContextMenu.appendChild(projectCreateActionButton);
  container.appendChild(projectCreateContextMenu);

  const copilotOverlayNotice = contextMenuDocument.createElement("div");
  copilotOverlayNotice.className = "map-copilot-notice";
  copilotOverlayNotice.hidden = true;
  copilotOverlayNotice.setAttribute("aria-live", "polite");
  copilotOverlayNotice.setAttribute("aria-atomic", "true");
  container.appendChild(copilotOverlayNotice);

  const hideCopilotOverlayNotice = () => {
    if (currentCopilotOverlayNoticeTimeoutId) {
      contextMenuWindow.clearTimeout(currentCopilotOverlayNoticeTimeoutId);
      currentCopilotOverlayNoticeTimeoutId = null;
    }
    copilotOverlayNotice.hidden = true;
    copilotOverlayNotice.textContent = "";
    copilotOverlayNotice.dataset.tone = "";
  };

  const showCopilotOverlayNotice = (message, { tone = "info", autoHideMs = 4500 } = {}) => {
    const text = String(message || "").trim();
    if (!text) {
      return;
    }

    if (currentCopilotOverlayNoticeTimeoutId) {
      contextMenuWindow.clearTimeout(currentCopilotOverlayNoticeTimeoutId);
    }

    copilotOverlayNotice.hidden = false;
    copilotOverlayNotice.textContent = text;
    copilotOverlayNotice.dataset.tone = tone;

    currentCopilotOverlayNoticeTimeoutId = contextMenuWindow.setTimeout(() => {
      hideCopilotOverlayNotice();
    }, autoHideMs);
  };

  const getProjectCreateMarkerPosition = () => {
    return resolveLngLatTuple(
      currentProjectCreateMarkerEntry?.marker?.getPosition?.() ||
        currentProjectCreateContextMenuPoint
    );
  };

  const updateProjectCreateContextMenuPosition = () => {
    if (projectCreateContextMenu.hidden) {
      return;
    }

    const anchorPosition = getProjectCreateMarkerPosition();
    const pixel = resolveContainerPixelFromPosition(map, AMap, anchorPosition);
    if (!anchorPosition || !pixel) {
      hideProjectCreateContextMenu();
      return;
    }

    currentProjectCreateContextMenuPoint = anchorPosition;
    const containerWidth = Math.max(container.clientWidth || 0, CONTEXT_MENU_FALLBACK_WIDTH);
    const menuWidth = projectCreateContextMenu.offsetWidth || CONTEXT_MENU_FALLBACK_WIDTH;
    const maxLeft = Math.max(
      containerWidth - menuWidth - CONTEXT_MENU_EDGE_PADDING,
      CONTEXT_MENU_EDGE_PADDING
    );
    const left = Math.min(Math.max(pixel[0], CONTEXT_MENU_EDGE_PADDING), maxLeft);
    const top = Math.max(pixel[1], CONTEXT_MENU_EDGE_PADDING);
    projectCreateContextMenu.style.left = `${left}px`;
    projectCreateContextMenu.style.top = `${top}px`;
  };

  const hideProjectCreateContextMenu = () => {
    currentProjectCreateContextMenuPoint = null;
    projectCreateContextMenu.hidden = true;
    projectCreateContextMenu.setAttribute("aria-hidden", "true");
  };

  const dismissProjectCreateAffordance = ({ clearMarker = false } = {}) => {
    if (clearMarker) {
      clearProjectCreateMarker();
      return;
    }

    hideProjectCreateContextMenu();
  };

  const clearProjectCreateMarker = () => {
    hideProjectCreateContextMenu();
    const marker = currentProjectCreateMarkerEntry?.marker;
    const onRightClick = currentProjectCreateMarkerEntry?.onRightClick;
    if (marker && onRightClick) {
      marker.off?.("rightclick", onRightClick);
    }
    marker?.setMap?.(null);
    currentProjectCreateMarkerEntry = null;
  };

  const canOpenProjectCreateContextMenu = () => {
    return (
      currentProjectCreationEnabled &&
      !currentEditorState?.enabled &&
      isDesktopViewport() &&
      typeof onRequestCreateProject === "function"
    );
  };

  const canPlaceProjectCreateMarker = () => {
    return canOpenProjectCreateContextMenu();
  };

  const showProjectCreateContextMenu = (eventOrPosition) => {
    if (!canOpenProjectCreateContextMenu()) {
      hideProjectCreateContextMenu();
      return;
    }

    const position =
      resolveLngLatTuple(eventOrPosition?.lnglat) ||
      resolveLngLatTuple(eventOrPosition);
    if (!position) {
      hideProjectCreateContextMenu();
      return;
    }

    currentProjectCreateContextMenuPoint = position;
    projectCreateContextMenu.hidden = false;
    projectCreateContextMenu.setAttribute("aria-hidden", "false");
    updateProjectCreateContextMenuPosition();
  };

  const upsertProjectCreateMarker = (position) => {
    if (!canPlaceProjectCreateMarker()) {
      clearProjectCreateMarker();
      return;
    }

    const nextPosition = resolveLngLatTuple(position);
    if (!nextPosition) {
      return;
    }

    if (!currentProjectCreateMarkerEntry?.marker) {
      const marker = createProjectCreateMarker(AMap, nextPosition);
      const handleMarkerRightClick = (event) => {
        showProjectCreateContextMenu(event?.lnglat || marker.getPosition?.() || nextPosition);
      };
      marker.on?.("rightclick", handleMarkerRightClick);
      map.add?.(marker);
      currentProjectCreateMarkerEntry = {
        marker,
        onRightClick: handleMarkerRightClick,
      };
      return;
    }

    currentProjectCreateMarkerEntry.marker.setPosition?.(nextPosition);
  };

  const handleProjectCreateActionClick = (event) => {
    event.preventDefault();
    event.stopPropagation();
    const anchorPosition = getProjectCreateMarkerPosition();
    if (!anchorPosition) {
      hideProjectCreateContextMenu();
      return;
    }

    const [longitude_gcj02, latitude_gcj02] = anchorPosition;
    hideProjectCreateContextMenu();
    onRequestCreateProject?.({
      longitude_gcj02,
      latitude_gcj02
    });
  };
  projectCreateActionButton.addEventListener("click", handleProjectCreateActionClick);

  const handleDocumentPointerDown = (event) => {
    if (projectCreateContextMenu.hidden) {
      return;
    }
    if (projectCreateContextMenu.contains(event.target)) {
      return;
    }
    hideProjectCreateContextMenu();
  };
  const handleDocumentKeyDown = (event) => {
    if (event.key === "Escape") {
      hideProjectCreateContextMenu();
    }
  };
  contextMenuDocument.addEventListener("pointerdown", handleDocumentPointerDown, true);
  contextMenuDocument.addEventListener("keydown", handleDocumentKeyDown, true);
  contextMenuWindow.addEventListener("keydown", handleDocumentKeyDown, true);

  const clearProjectMarkers = () => {
    clearMarkerEntries(
      Array.from(markerRegistry.values()).map(({ handleSelect, marker }) => ({
        marker,
        onClick: handleSelect
      }))
    );
    markerRegistry.clear();
  };

  const clearPoiMarkers = () => {
    clearMarkerEntries(currentPoiMarkerEntries);
    currentPoiMarkerEntries = [];
  };

  const syncPoiMarkerPresentation = () => {
    currentPoiMarkerEntries.forEach(({ marker, result }) => {
      marker.setContent?.(
        createPoiMarkerContent(result, {
          selected: result.id === currentPoiSearchState.selectedResultId
        })
      );
      marker.setTitle?.(result.name);
      marker.setzIndex?.(
        POI_MARKER_Z_INDEX +
          (result.id === currentPoiSearchState.selectedResultId ? 1 : 0)
      );
    });
  };

  const ensurePlaceSearch = async () => {
    if (currentPlaceSearch) {
      return currentPlaceSearch;
    }

    if (typeof AMap?.PlaceSearch !== "function") {
      throw new Error("当前高德 SDK 没有加载 PlaceSearch 插件。");
    }

    const placeSearchOptions = {
      extensions: "base",
      pageIndex: 1,
      pageSize: POI_SEARCH_PAGE_SIZE
    };
    if (poiSearchCity) {
      placeSearchOptions.city = poiSearchCity;
      placeSearchOptions.citylimit = Boolean(poiSearchCityLimit);
    }

    currentPlaceSearch = new AMap.PlaceSearch(placeSearchOptions);
    return currentPlaceSearch;
  };

  const buildProjectSelectionHandler = (project) =>
    buildMarkerSelectionHandler(
      map,
      markerRegistry,
      onSelectProject,
      project,
      () => currentLabelFields,
      getEditingProjectId,
      (projectId) => {
        currentSelectedProjectId = projectId;
      }
    );

  const buildClusterLayer = ({ fitView = false } = {}) => {
    cluster?.setMap?.(null);
    clearProjectMarkers();

    const points = getCurrentProjects().map((project) => ({
      lnglat: [project.longitude_gcj02, project.latitude_gcj02],
      project
    }));
    if (points.length === 0) {
      cluster = null;
      return;
    }

    cluster = new AMap.MarkerCluster(map, points, {
      averageCenter: true,
      gridSize: 72,
      renderClusterMarker(context) {
        applyClusterMarkerGeometry(AMap, context.marker);
        context.marker.setContent(createClusterContent(context.count));
        context.marker.setTitle?.(`点击展开 ${context.count} 个项目`);
        bindClusterExpandHandler(map, AMap, context);
      },
      renderMarker(context) {
        const project = extractClusterProject(context);
        if (!project) {
          return;
        }

        const marker = context.marker;
        const previous = markerRegistry.get(project.project_id);

        if (previous) {
          previous.marker.off?.("click", previous.handleSelect);
        }

        applyProjectMarkerGeometry(AMap, marker);
        if (getEditingProjectId() && project.project_id === getEditingProjectId()) {
          marker.setContent(HIDDEN_PROJECT_MARKER_CONTENT);
        } else {
          marker.setContent(
            createProjectMarkerContent(project, {
              labelFields: currentLabelFields,
              selected: currentSelectedProjectId === project.project_id
            })
          );
        }
        marker.setTitle?.(project.display_name);

        const handleSelect = buildProjectSelectionHandler(project);

        marker.on?.("click", handleSelect);
        markerRegistry.set(project.project_id, { handleSelect, marker, project });
      }
    });

    if (fitView) {
      map.setFitView(undefined, false, MAP_FIT_VIEW_PADDING);
    }
  };

  const buildStandaloneMarkerLayer = ({ fitView = false } = {}) => {
    cluster?.setMap?.(null);
    cluster = null;
    clearProjectMarkers();

    const markers = getCurrentProjects().map((project) => {
      const marker = new AMap.Marker({
        anchor: PROJECT_MARKER_ANCHOR,
        content:
          getEditingProjectId() && project.project_id === getEditingProjectId()
            ? HIDDEN_PROJECT_MARKER_CONTENT
            : createProjectMarkerContent(project, {
                labelFields: currentLabelFields,
                selected: currentSelectedProjectId === project.project_id
              }),
        cursor: "pointer",
        offset: createPixel(AMap, PROJECT_MARKER_OFFSET),
        position: [project.longitude_gcj02, project.latitude_gcj02],
        title: project.display_name
      });
      const handleSelect = buildProjectSelectionHandler(project);

      marker.on("click", handleSelect);
      markerRegistry.set(project.project_id, { handleSelect, marker, project });

      return marker;
    });

    if (markers.length === 0) {
      return;
    }

    map.add(markers);
    if (fitView) {
      map.setFitView(markers, false, MAP_FIT_VIEW_PADDING);
    }
  };

  const syncProjectMarkerLayer = ({ fitView = false } = {}) => {
    if (isPoiSearchActive()) {
      cluster?.setMap?.(null);
      cluster = null;
      clearProjectMarkers();
      return;
    }

    if (projectIndex.size > aggregationThreshold) {
      buildClusterLayer({ fitView });
      return;
    }

    buildStandaloneMarkerLayer({ fitView });
  };

  const syncPoiMarkers = ({ fitView = false, focusSelection = false } = {}) => {
    clearPoiMarkers();

    if (!isPoiSearchActive()) {
      return;
    }

    const results = Array.isArray(currentPoiSearchState.results)
      ? currentPoiSearchState.results
      : [];
    if (results.length === 0) {
      return;
    }

    const markerEntries = results.map((result) => {
      const marker = createPoiMarker(AMap, result, {
        selected: result.id === currentPoiSearchState.selectedResultId
      });
      const handleSelect = () => {
        currentPoiSearchState = {
          ...currentPoiSearchState,
          selectedResultId: result.id
        };
        syncPoiMarkerPresentation();
        focusPoiResult(map, result);
        onSelectPoiSearchResult?.(result);
      };

      marker.on?.("click", handleSelect);
      return {
        marker,
        onClick: handleSelect,
        result
      };
    });

    currentPoiMarkerEntries = markerEntries;
    map.add(markerEntries.map(({ marker }) => marker));

    const selectedResult = results.find(
      (result) => result.id === currentPoiSearchState.selectedResultId
    );
    if (focusSelection && selectedResult) {
      focusPoiResult(map, selectedResult);
      return;
    }

    if (fitView) {
      map.setFitView(
        markerEntries.map(({ marker }) => marker),
        false,
        MAP_FIT_VIEW_PADDING
      );
    }
  };

  const publishPoiSearchResults = (nextState) => {
    onPoiSearchResultsChange?.(nextState);
  };

  const runPoiSearch = async () => {
    if (!isPoiSearchActive() || !currentPoiSearchState.activeQuery) {
      return;
    }

    const activeQuery = currentPoiSearchState.activeQuery;
    const activeRequestKey = currentPoiSearchState.requestKey;

    try {
      const placeSearch = await ensurePlaceSearch();
      placeSearch.search(activeQuery, (status, result) => {
        if (
          currentPoiSearchState.requestKey !== activeRequestKey ||
          currentPoiSearchState.activeQuery !== activeQuery
        ) {
          return;
        }

        const rawPois = Array.isArray(result?.poiList?.pois)
          ? result.poiList.pois
          : [];
        const normalizedResults = rawPois
          .map((poi, index) => normalizePoiResult(activeQuery, poi, index))
          .filter(Boolean);
        const isSuccess = status === "complete" || status === "no_data";
        const nextError = isSuccess
          ? null
          : new Error(result?.info || "地图 POI 搜索失败。");

        currentPoiSearchState = {
          ...currentPoiSearchState,
          error: nextError,
          loading: false,
          results: normalizedResults,
          selectedResultId:
            normalizedResults.some(
              (item) => item.id === currentPoiSearchState.selectedResultId
            )
              ? currentPoiSearchState.selectedResultId
              : null
        };
        syncPoiMarkers({ fitView: normalizedResults.length > 0 });
        publishPoiSearchResults({
          ...currentPoiSearchState
        });
      });
    } catch (error) {
      const nextError = asError(error);
      currentPoiSearchState = {
        ...currentPoiSearchState,
        error: nextError,
        loading: false,
        results: [],
        selectedResultId: null
      };
      clearPoiMarkers();
      publishPoiSearchResults({
        ...currentPoiSearchState
      });
    }
  };

  const setDistrictBoundary = (districtName) => {
    clearDistrictBoundaryPolygons(currentDistrictBoundaryPolygons);
    currentDistrictBoundaryPolygons = [];

    const boundaryFeature = getDistrictBoundaryFeature(districtName);
    if (!boundaryFeature) {
      return;
    }

    currentDistrictBoundaryPolygons = createDistrictBoundaryPolygons(
      AMap,
      boundaryFeature
    );

    if (currentDistrictBoundaryPolygons.length > 0) {
      map.add(currentDistrictBoundaryPolygons);
    }
  };

  const removeTransientBoundaryOverlay = (overlay) => {
    if (!overlay) {
      return;
    }
    map.remove?.(overlay);
    overlay.setMap?.(null);
  };

  const appendBoundaryDraftPolygonPath = (polygonPath) => {
    if (polygonPath.length === 0) {
      return false;
    }

    const seedDraft =
      currentEditorState?.boundaryDraft ||
      buildBoundaryDraftFromBoundary(currentEditorState?.boundary);
    const nextBoundaryDraft = appendBoundaryDraftPart(seedDraft, polygonPath);
    const nextPartIndex = Math.max(
      getBoundaryDraftPartCount(nextBoundaryDraft) - 1,
      0
    );
    currentEditorState?.onBoundaryDraftChange?.(nextBoundaryDraft, {
      selectedBoundaryPartIndex: nextPartIndex
    });
    return true;
  };

  const findTransientBoundaryDrawOverlay = () => {
    const allPolygonOverlays = map.getAllOverlays?.("polygon");
    if (!Array.isArray(allPolygonOverlays) || allPolygonOverlays.length === 0) {
      return null;
    }

    const trackedPolygons = buildTrackedPolygonOverlaySet({
      boundaryCandidateEntries: currentBoundaryCandidateEntries,
      districtBoundaryPolygons: currentDistrictBoundaryPolygons,
      projectBoundaryPolygons: currentProjectBoundaryPolygons,
      selectedEditorBoundaryPolygons: currentSelectedEditorBoundaryPolygons
    });

    const untrackedPolygons = allPolygonOverlays.filter(
      (overlay) =>
        overlay &&
        typeof overlay.getPath === "function" &&
        !trackedPolygons.has(overlay)
    );
    return untrackedPolygons.length > 0
      ? untrackedPolygons[untrackedPolygons.length - 1]
      : null;
  };

  const commitTransientBoundaryDrawOverlay = () => {
    const transientOverlay = findTransientBoundaryDrawOverlay();
    if (!transientOverlay) {
      return false;
    }

    const polygonPath = normalizePolygonPathValue(
      transientOverlay.getPath?.() || []
    );
    const committed = appendBoundaryDraftPolygonPath(polygonPath);
    removeTransientBoundaryOverlay(transientOverlay);
    return committed;
  };

  const stopBoundaryDrawTool = ({ commitTransientOverlay = true } = {}) => {
    if (!currentBoundaryMouseTool && !currentBoundaryMouseToolDrawHandler) {
      return;
    }

    if (commitTransientOverlay) {
      commitTransientBoundaryDrawOverlay();
    }

    if (currentBoundaryMouseTool && currentBoundaryMouseToolDrawHandler) {
      currentBoundaryMouseTool.off?.("draw", currentBoundaryMouseToolDrawHandler);
    }
    currentBoundaryMouseTool?.close?.();
    currentBoundaryMouseTool = null;
    currentBoundaryMouseToolDrawHandler = null;
  };

  const stopBoundaryVertexEditor = () => {
    currentBoundaryPolyEditorBindings.forEach(({ eventName, handler }) => {
      currentBoundaryPolyEditor?.off?.(eventName, handler);
    });
    currentBoundaryPolyEditorBindings = [];
    currentBoundaryPolyEditor?.close?.();
    currentBoundaryPolyEditor?.setTarget?.(null);
    currentBoundaryPolyEditor = null;
  };

  const stopBoundaryTranslateMode = () => {
    currentBoundaryTranslateCleanup?.();
    currentBoundaryTranslateCleanup = null;
  };

  const clearBoundaryToolRuntime = ({ commitTransientDrawOverlay = true } = {}) => {
    stopBoundaryDrawTool({
      commitTransientOverlay: commitTransientDrawOverlay
    });
    stopBoundaryVertexEditor();
    stopBoundaryTranslateMode();
  };

  const publishSelectedBoundaryDraft = ({
    partIndex = null,
    polygon = null,
    recordHistory = true
  } = {}) => {
    const selectedEntry =
      polygon && Number.isInteger(partIndex)
        ? { partIndex, polygon }
        : getSelectedBoundaryPolygonEntry();
    if (!selectedEntry?.polygon || !Number.isInteger(selectedEntry.partIndex)) {
      return;
    }

    const polygonPath = normalizePolygonPathValue(
      selectedEntry.polygon.getPath?.() || []
    );
    if (polygonPath.length === 0) {
      return;
    }

    const seedDraft =
      currentEditorState?.boundaryDraft ||
      buildBoundaryDraftFromBoundary(currentEditorState?.boundary);
    const nextBoundaryDraft = updateBoundaryDraftPart(
      seedDraft,
      selectedEntry.partIndex,
      polygonPath
    );
    currentEditorState?.onBoundaryDraftChange?.(nextBoundaryDraft, {
      recordHistory,
      selectedBoundaryPartIndex: selectedEntry.partIndex
    });
  };

  const startBoundaryDrawTool = () => {
    if (typeof AMap?.MouseTool !== "function") {
      return;
    }

    stopBoundaryDrawTool();
    currentBoundaryMouseTool = new AMap.MouseTool(map);
    currentBoundaryMouseToolDrawHandler = (event) => {
      const overlay = event?.obj || event?.overlay || event?.target || null;
      const polygonPath = normalizePolygonPathValue(overlay?.getPath?.() || []);
      removeTransientBoundaryOverlay(overlay);
      if (polygonPath.length === 0) {
        currentEditorState?.onBoundaryToolModeChange?.(null);
        return;
      }

      appendBoundaryDraftPolygonPath(polygonPath);
      currentEditorState?.onBoundaryToolModeChange?.(null);
    };
    currentBoundaryMouseTool.on?.("draw", currentBoundaryMouseToolDrawHandler);
    currentBoundaryMouseTool.polygon?.({
      fillColor: SELECTED_PROJECT_BOUNDARY_FILL_COLOR,
      fillOpacity: SELECTED_PROJECT_BOUNDARY_FILL_OPACITY,
      strokeColor: SELECTED_PROJECT_BOUNDARY_STROKE_COLOR,
      strokeOpacity: SELECTED_PROJECT_BOUNDARY_STROKE_OPACITY,
      strokeWeight: SELECTED_PROJECT_BOUNDARY_STROKE_WEIGHT
    });
  };

  const startBoundaryVertexEditor = () => {
    if (typeof AMap?.PolyEditor !== "function") {
      return;
    }

    const selectedEntry = getSelectedBoundaryPolygonEntry();
    if (!selectedEntry?.polygon) {
      return;
    }

    stopBoundaryVertexEditor();
    currentBoundaryPolyEditor = new AMap.PolyEditor(map, selectedEntry.polygon);
    const syncEditedDraft = () => {
      publishSelectedBoundaryDraft({
        partIndex: selectedEntry.partIndex,
        polygon: selectedEntry.polygon
      });
    };

    [
      "addnode",
      "adjust",
      "removenode",
      "end"
    ].forEach((eventName) => {
      currentBoundaryPolyEditor.on?.(eventName, syncEditedDraft);
      currentBoundaryPolyEditorBindings.push({
        eventName,
        handler: syncEditedDraft
      });
    });
    currentBoundaryPolyEditor.open?.();
  };

  const startBoundaryTranslateMode = () => {
    if (currentSelectedEditorBoundaryPolygons.length === 0) {
      return;
    }

    stopBoundaryTranslateMode();
    let dragState = null;
    const handleMouseDown = (entry, event) => {
      if (!entry?.polygon || !Number.isInteger(entry.partIndex)) {
        return;
      }

      const position = resolveLngLatTuple(event?.lnglat);
      if (!position) {
        return;
      }

      const basePolygonPath = normalizePolygonPathValue(
        entry.polygon.getPath?.() || []
      );
      if (basePolygonPath.length === 0) {
        return;
      }

      dragState = {
        basePolygonPath,
        partIndex: entry.partIndex,
        polygon: entry.polygon,
        startPosition: position
      };
    };
    const handleMouseMove = (event) => {
      if (!dragState?.startPosition) {
        return;
      }

      const position = resolveLngLatTuple(event?.lnglat);
      if (!position) {
        return;
      }

      const deltaLng = position[0] - dragState.startPosition[0];
      const deltaLat = position[1] - dragState.startPosition[1];
      applyPolygonPath(
        dragState.polygon,
        translatePolygonPath(dragState.basePolygonPath, deltaLng, deltaLat)
      );
    };
    const handleMouseUp = (event) => {
      if (!dragState?.startPosition) {
        return;
      }

      const { basePolygonPath, partIndex, polygon } = dragState;
      const position =
        resolveLngLatTuple(event?.lnglat) || dragState.startPosition;
      const deltaLng = position[0] - dragState.startPosition[0];
      const deltaLat = position[1] - dragState.startPosition[1];
      dragState = null;

      if (Math.abs(deltaLng) < 0.0000001 && Math.abs(deltaLat) < 0.0000001) {
        applyPolygonPath(polygon, basePolygonPath);
        currentEditorState?.onSelectBoundaryPart?.(partIndex);
        return;
      }

      const seedDraft =
        currentEditorState?.boundaryDraft ||
        buildBoundaryDraftFromBoundary(currentEditorState?.boundary);
      const nextBoundaryDraft = translateBoundaryDraftPart(
        seedDraft,
        partIndex,
        deltaLng,
        deltaLat
      );
      currentEditorState?.onBoundaryDraftChange?.(nextBoundaryDraft, {
        selectedBoundaryPartIndex: partIndex
      });
    };

    const polygonBindings = currentSelectedEditorBoundaryPolygons
      .filter((entry) => entry?.polygon && Number.isInteger(entry.partIndex))
      .map((entry) => {
        const handler = (event) => {
          handleMouseDown(entry, event);
        };
        entry.polygon.on?.("mousedown", handler);
        return {
          handler,
          polygon: entry.polygon
        };
      });
    map.on?.("mousemove", handleMouseMove);
    map.on?.("mouseup", handleMouseUp);
    currentBoundaryTranslateCleanup = () => {
      polygonBindings.forEach(({ handler, polygon: boundPolygon }) => {
        boundPolygon.off?.("mousedown", handler);
      });
      map.off?.("mousemove", handleMouseMove);
      map.off?.("mouseup", handleMouseUp);
    };
  };

  const syncBoundaryToolRuntime = () => {
    clearBoundaryToolRuntime();

    if (!currentEditorState?.enabled) {
      return;
    }

    if (currentEditorState.boundaryToolMode === "draw") {
      startBoundaryDrawTool();
      return;
    }

    if (currentEditorState.boundaryToolMode === "edit_vertices") {
      startBoundaryVertexEditor();
      return;
    }

    if (currentEditorState.boundaryToolMode === "translate") {
      startBoundaryTranslateMode();
    }
  };

  const syncProjectBoundaryPolygons = () => {
    clearProjectBoundaryPolygons(currentProjectBoundaryPolygons);
    currentProjectBoundaryPolygons = [];

    if (currentEditorState?.enabled || isPoiSearchActive()) {
      return;
    }

    const editingProjectId = getEditingProjectId();
    const boundaryProjects = getProjectsWithRenderableBoundaries(
      getCurrentProjects()
    ).filter((project) => project.project_id !== editingProjectId);
    if (!currentShowProjectBoundaries || boundaryProjects.length === 0) {
      return;
    }

    currentProjectBoundaryPolygons = boundaryProjects
      .map((project) => {
        const polygons = createBoundaryPolygons(AMap, project?.boundary_summary, {
          cursor: "pointer",
          fillColor: PROJECT_BOUNDARY_FILL_COLOR,
          fillOpacity: PROJECT_BOUNDARY_FILL_OPACITY,
          strokeColor: PROJECT_BOUNDARY_STROKE_COLOR,
          strokeOpacity: PROJECT_BOUNDARY_STROKE_OPACITY,
          strokeWeight: PROJECT_BOUNDARY_STROKE_WEIGHT,
          zIndex: PROJECT_BOUNDARY_Z_INDEX
        });
        if (polygons.length === 0) {
          return [];
        }

        const onClick = () => {
          focusProject(map, project);
          currentSelectedProjectId = project.project_id;
          syncMarkerPresentation(
            markerRegistry,
            project.project_id,
            currentLabelFields,
            getEditingProjectId()
          );
          onSelectProject?.(project);
        };
        return polygons.map((polygon) => {
          return {
            eventBindings: [
              {
                eventName: "click",
                handler: onClick
              }
            ],
            polygon
          };
        });
      })
      .flat();

    if (currentProjectBoundaryPolygons.length > 0) {
      currentProjectBoundaryPolygons.forEach(({ polygon, eventBindings }) => {
        eventBindings?.forEach(({ eventName, handler }) => {
          polygon.on?.(eventName, handler);
        });
      });
      map.add(currentProjectBoundaryPolygons.map(({ polygon }) => polygon));
    }
  };

  const syncSelectedProjectBuildingMarkers = () => {
    clearMarkerEntries(currentSelectedProjectBuildingMarkerEntries);
    currentSelectedProjectBuildingMarkerEntries = [];

    if (
      !currentShowProjectBuildings ||
      currentEditorState?.enabled ||
      isPoiSearchActive()
    ) {
      return;
    }

    const selectedProject = getSelectedProject();
    if (!selectedProject) {
      return;
    }

    const buildings = resolveProjectBuildingPoints(selectedProject);

    if (buildings.length === 0) {
      return;
    }

    currentSelectedProjectBuildingMarkerEntries = buildings.map((building) => {
      const marker = createBuildingMarker(AMap, selectedProject, building);
      const handleSelect = () => {
        onSelectProjectBuilding?.(building, selectedProject);
      };
      marker.on?.("click", handleSelect);
      return {
        marker,
        onClick: handleSelect
      };
    });
    map.add(currentSelectedProjectBuildingMarkerEntries.map(({ marker }) => marker));
  };

  const syncSelectedEditorBoundaryPolygons = () => {
    clearProjectBoundaryPolygons(currentSelectedEditorBoundaryPolygons);
    currentSelectedEditorBoundaryPolygons = [];

    if (!currentEditorState?.enabled || !hasRenderableBoundary(currentEditorState?.boundary)) {
      return;
    }

    const polygons = createBoundaryPolygonEntries(
      AMap,
      currentEditorState.boundary,
      (partIndex) => {
        const isSelectedPart =
          partIndex === (currentEditorState.selectedBoundaryPartIndex || 0);

        return {
          cursor:
            currentEditorState?.boundaryToolMode === "translate"
              ? "move"
              : "pointer",
          fillColor: isSelectedPart
            ? SELECTED_PROJECT_BOUNDARY_FILL_COLOR
            : SELECTED_PROJECT_BOUNDARY_INACTIVE_FILL_COLOR,
          fillOpacity: isSelectedPart
            ? SELECTED_PROJECT_BOUNDARY_FILL_OPACITY
            : SELECTED_PROJECT_BOUNDARY_INACTIVE_FILL_OPACITY,
          strokeColor: isSelectedPart
            ? SELECTED_PROJECT_BOUNDARY_STROKE_COLOR
            : SELECTED_PROJECT_BOUNDARY_INACTIVE_STROKE_COLOR,
          strokeOpacity: isSelectedPart
            ? SELECTED_PROJECT_BOUNDARY_STROKE_OPACITY
            : SELECTED_PROJECT_BOUNDARY_INACTIVE_STROKE_OPACITY,
          strokeWeight: isSelectedPart
            ? SELECTED_PROJECT_BOUNDARY_STROKE_WEIGHT
            : PROJECT_BOUNDARY_STROKE_WEIGHT,
          zIndex: SELECTED_PROJECT_BOUNDARY_Z_INDEX
        };
      },
      (partIndex) => {
        currentEditorState?.onSelectBoundaryPart?.(partIndex);
      },
      (partIndex) => {
        if (currentEditorState?.boundaryToolMode) {
          return;
        }
        currentEditorState?.onSelectBoundaryPart?.(partIndex);
      }
    );

    if (polygons.length === 0) {
      return;
    }

    currentSelectedEditorBoundaryPolygons = polygons;
    map.add(currentSelectedEditorBoundaryPolygons.map(({ polygon }) => polygon));
  };

  const syncBoundaryCandidatePolygons = () => {
    clearProjectBoundaryPolygons(currentBoundaryCandidateEntries);
    currentBoundaryCandidateEntries = [];

    if (!currentEditorState?.enabled) {
      return;
    }

    const boundaryCandidates = Array.isArray(currentEditorState.boundaryCandidates)
      ? currentEditorState.boundaryCandidates
      : [];
    const selectedBoundaryCandidateId =
      currentEditorState.selectedBoundaryCandidateId || null;
    const hasManualDraft = Boolean(currentEditorState.boundaryDraft);

    currentBoundaryCandidateEntries = boundaryCandidates
      .filter((candidate) => hasRenderableBoundary(candidate))
      .filter(
        (candidate) =>
          hasManualDraft ||
          (candidate.group_id || candidate.candidate_id) !== selectedBoundaryCandidateId
      )
      .map((candidate) => {
        const candidateId = candidate.group_id || candidate.candidate_id;
        return createBoundaryPolygonEntries(
          AMap,
          candidate,
          {
            cursor: "pointer",
            fillColor:
              candidateId === selectedBoundaryCandidateId
                ? EDITOR_BOUNDARY_CANDIDATE_SELECTED_FILL_COLOR
                : EDITOR_BOUNDARY_CANDIDATE_FILL_COLOR,
            fillOpacity:
              candidateId === selectedBoundaryCandidateId
                ? EDITOR_BOUNDARY_CANDIDATE_SELECTED_FILL_OPACITY
                : EDITOR_BOUNDARY_CANDIDATE_FILL_OPACITY,
            strokeColor:
              candidateId === selectedBoundaryCandidateId
                ? EDITOR_BOUNDARY_CANDIDATE_SELECTED_STROKE_COLOR
                : EDITOR_BOUNDARY_CANDIDATE_STROKE_COLOR,
            strokeOpacity:
              candidateId === selectedBoundaryCandidateId
                ? EDITOR_BOUNDARY_CANDIDATE_SELECTED_STROKE_OPACITY
                : EDITOR_BOUNDARY_CANDIDATE_STROKE_OPACITY,
            strokeWeight: EDITOR_BOUNDARY_CANDIDATE_STROKE_WEIGHT,
            zIndex: EDITOR_BOUNDARY_CANDIDATE_Z_INDEX
          },
          () => {
            currentEditorState?.onSelectBoundaryCandidate?.(candidateId);
          }
        );
      })
      .flat();

    if (currentBoundaryCandidateEntries.length > 0) {
      map.add(currentBoundaryCandidateEntries.map(({ polygon }) => polygon));
    }
  };

  const syncEditorMarkers = () => {
    clearEditorMarkers(currentEditorMarkerEntries);
    currentEditorMarkerEntries = [];

    if (!currentEditorState?.enabled) {
      return;
    }

    const markerEntries = [];
    const markerOverlays = [];
    const draftPosition = resolvePointPosition(currentEditorState.draftPoint);

    if (draftPosition) {
      const editableProject = currentEditorState.projectMarkerProject || {
        display_name: "当前项目"
      };
      const marker = createEditableProjectMarker(
        AMap,
        editableProject,
        currentLabelFields,
        draftPosition
      );

      const publishDraftPoint = (event) => {
        const nextPosition =
          resolveLngLatTuple(event?.lnglat) ||
          resolveLngLatTuple(event?.target?.getPosition?.()) ||
          resolveLngLatTuple(draftPosition);
        if (!nextPosition) {
          return;
        }

        onEditDraftPointChange?.({
          latitude_gcj02: nextPosition[1],
          longitude_gcj02: nextPosition[0]
        });
      };

      marker.on?.("dragend", publishDraftPoint);
      markerEntries.push({
        kind: "draft",
        marker,
        onDragEnd: publishDraftPoint
      });
      markerOverlays.push(marker);
    }

    const editableProject = currentEditorState.projectMarkerProject || {
      display_name: "当前项目"
    };
    const editableBuildings = resolveProjectBuildingPoints(editableProject, {
      draftPoints: currentEditorState.buildingPointDrafts
    });

    editableBuildings.forEach((building) => {
      const marker = createEditableBuildingMarker(AMap, editableProject, building);
      const publishDraftPoint = (event) => {
        const nextPosition =
          resolveLngLatTuple(event?.lnglat) ||
          resolveLngLatTuple(event?.target?.getPosition?.()) ||
          [building.point_longitude_gcj02, building.point_latitude_gcj02];
        if (!nextPosition) {
          return;
        }

        currentEditorState?.onEditBuildingPointDraftChange?.({
          building_id: building.building_id,
          latitude_gcj02: nextPosition[1],
          longitude_gcj02: nextPosition[0]
        });
      };

      marker.on?.("dragend", publishDraftPoint);
      markerEntries.push({
        kind: "building",
        marker,
        onDragEnd: publishDraftPoint
      });
      markerOverlays.push(marker);
    });

    currentEditorMarkerEntries = markerEntries;
    if (markerOverlays.length > 0) {
      map.add(markerOverlays);
    }
  };

  const normalizeCopilotOverlayPoint = (value) => {
    const longitude = Number(value?.lng);
    const latitude = Number(value?.lat);

    if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
      return null;
    }

    const label = typeof value?.label === "string" ? value.label.trim() : "";

    return {
      lng: longitude,
      lat: latitude,
      label: label || null
    };
  };

  const clearCopilotOverlayMarkers = () => {
    clearMarkerEntries(currentCopilotOverlayMarkerEntries);
    currentCopilotOverlayMarkerEntries = [];
  };

  const clearCopilotOverlayRoute = () => {
    currentCopilotOverlayRouteRequestKey += 1;
    currentCopilotOverlayRoutePolyline?.setMap?.(null);
    currentCopilotOverlayRoutePolyline = null;
  };

  const clearCopilotOverlays = () => {
    clearCopilotOverlayMarkers();
    clearCopilotOverlayRoute();
    hideCopilotOverlayNotice();
  };

  const extractDrivingRoutePath = (result) => {
    const route = result?.routes?.[0];
    const steps = Array.isArray(route?.steps) ? route.steps : [];

    const path = [];
    for (const step of steps) {
      const stepPath = Array.isArray(step?.path) ? step.path : [];
      for (const node of stepPath) {
        const position = resolveLngLatTuple(node);
        if (position) {
          path.push(position);
        }
      }
    }

    if (path.length > 1) {
      return path;
    }

    const directPath = Array.isArray(route?.path) ? route.path : [];
    const normalizedPath = directPath.map((node) => resolveLngLatTuple(node)).filter(Boolean);
    return normalizedPath.length > 1 ? normalizedPath : null;
  };

  const computeDrivingRoutePath = (routeRequest) => {
    if (typeof AMap.Driving !== "function") {
      return Promise.reject(new Error("Driving plugin unavailable"));
    }

    const origin = normalizeCopilotOverlayPoint(routeRequest?.origin);
    const destination = normalizeCopilotOverlayPoint(routeRequest?.destination);
    const waypoints = Array.isArray(routeRequest?.waypoints)
      ? routeRequest.waypoints.map(normalizeCopilotOverlayPoint).filter(Boolean)
      : [];

    if (!origin || !destination) {
      return Promise.reject(new Error("Invalid route points"));
    }

    const driving = new AMap.Driving({});

    return new Promise((resolve, reject) => {
      const originPosition = [origin.lng, origin.lat];
      const destinationPosition = [destination.lng, destination.lat];
      const waypointPositions = waypoints.map((point) => [point.lng, point.lat]);

      driving.search(
        originPosition,
        destinationPosition,
        waypointPositions.length > 0 ? { waypoints: waypointPositions } : {},
        (status, result) => {
          if (status !== "complete") {
            reject(new Error(result?.info || `Driving failed: ${status}`));
            return;
          }

          const path = extractDrivingRoutePath(result);
          if (!path) {
            reject(new Error("Driving result missing path"));
            return;
          }

          resolve(path);
        }
      );
    });
  };

  const upsertCopilotOverlayRoutePolyline = (path) => {
    if (!Array.isArray(path) || path.length < 2) {
      return;
    }

    currentCopilotOverlayRoutePolyline?.setMap?.(null);

    currentCopilotOverlayRoutePolyline = new AMap.Polyline({
      path,
      strokeColor: COPILOT_OVERLAY_ROUTE_COLOR,
      strokeOpacity: 0.92,
      strokeWeight: COPILOT_OVERLAY_ROUTE_WEIGHT,
      strokeStyle: "solid",
      lineJoin: "round",
      lineCap: "round",
      zIndex: COPILOT_OVERLAY_ROUTE_Z_INDEX
    });
    currentCopilotOverlayRoutePolyline.setMap?.(map);
  };

	  const setCopilotOverlays = async (payload) => {
	    const overlayVersion = Number(payload?.overlay_version);
	    if (Number.isFinite(overlayVersion) && overlayVersion <= currentCopilotOverlayVersion) {
	      return;
	    }

	    currentCopilotOverlayVersion = Number.isFinite(overlayVersion)
	      ? overlayVersion
	      : currentCopilotOverlayVersion + 1;

	    const points = Array.isArray(payload?.points)
	      ? payload.points.map(normalizeCopilotOverlayPoint).filter(Boolean)
	      : [];
	    const routeRequest = payload?.route && typeof payload.route === "object" ? payload.route : null;

	    clearCopilotOverlayMarkers();
	    clearCopilotOverlayRoute();
	    hideCopilotOverlayNotice();
	    const requestKey = currentCopilotOverlayRouteRequestKey;

	    if (points.length === 0 && !routeRequest) {
	      return;
	    }

    currentCopilotOverlayMarkerEntries = points.map((point, index) => ({
      marker: createCopilotOverlayMarker(AMap, point, { index })
    }));
    if (currentCopilotOverlayMarkerEntries.length > 0) {
      map.add(currentCopilotOverlayMarkerEntries.map(({ marker }) => marker));
    }

    if (!routeRequest || routeRequest.mode !== "driving") {
      return;
    }

    const fallbackPath = points.map((point) => [point.lng, point.lat]);

    try {
      const path = await computeDrivingRoutePath(routeRequest);
      if (requestKey !== currentCopilotOverlayRouteRequestKey) {
        return;
      }
      upsertCopilotOverlayRoutePolyline(path);
    } catch (error) {
      if (requestKey !== currentCopilotOverlayRouteRequestKey) {
        return;
      }
      showCopilotOverlayNotice("路线规划失败，已改用直线连接。", { tone: "warn" });
      upsertCopilotOverlayRoutePolyline(fallbackPath);
    }
  };

  const handleMapClick = (event) => {
    hideProjectCreateContextMenu();
    if (canPlaceProjectCreateMarker()) {
      const position = resolveLngLatTuple(event?.lnglat);
      if (position) {
        upsertProjectCreateMarker(position);
      }
    }
  };
  map.on?.("click", handleMapClick);
  map.on?.("mapmove", hideProjectCreateContextMenu);
  map.on?.("zoomchange", hideProjectCreateContextMenu);
  map.on?.("moveend", publishViewportChange);
  map.on?.("zoomend", publishViewportChange);

  setDistrictBoundary(activeDistrict);
  syncProjectMarkerLayer({ fitView: projectIndex.size > 0 && !restoredViewport });
  syncProjectBoundaryPolygons();
  syncSelectedProjectBuildingMarkers();
  syncPoiMarkers();
  syncEditorMarkers();
  syncBoundaryCandidatePolygons();
  syncSelectedEditorBoundaryPolygons();
  syncBoundaryToolRuntime();
  maybeFocusEditorGeometry(
    map,
    null,
    currentEditorState,
    currentEditorMarkerEntries,
    currentSelectedEditorBoundaryPolygons
  );
  publishViewportChange();

  return {
    destroy() {
      clearProjectCreateMarker();
      projectCreateActionButton.removeEventListener("click", handleProjectCreateActionClick);
      contextMenuDocument.removeEventListener(
        "pointerdown",
        handleDocumentPointerDown,
        true
      );
      contextMenuDocument.removeEventListener("keydown", handleDocumentKeyDown, true);
      contextMenuWindow.removeEventListener("keydown", handleDocumentKeyDown, true);
      map.off?.("click", handleMapClick);
      map.off?.("mapmove", hideProjectCreateContextMenu);
      map.off?.("zoomchange", hideProjectCreateContextMenu);
      map.off?.("moveend", publishViewportChange);
      map.off?.("zoomend", publishViewportChange);
      clearBoundaryToolRuntime({
        commitTransientDrawOverlay: false
      });
      cluster?.setMap?.(null);
      clearProjectMarkers();
      clearPoiMarkers();
      clearDistrictBoundaryPolygons(currentDistrictBoundaryPolygons);
      clearEditorMarkers(currentEditorMarkerEntries);
      clearMarkerEntries(currentSelectedProjectBuildingMarkerEntries);
      clearProjectBoundaryPolygons(currentBoundaryCandidateEntries);
      clearProjectBoundaryPolygons(currentProjectBoundaryPolygons);
      clearProjectBoundaryPolygons(currentSelectedEditorBoundaryPolygons);
      clearCopilotOverlays();
      projectCreateContextMenu.remove();
      copilotOverlayNotice.remove();
      map.destroy?.();
    },
    setEditorState(nextEditorState) {
      const previousEditorState = currentEditorState;
      currentEditorState = nextEditorState;
      if (currentEditorState?.enabled) {
        dismissProjectCreateAffordance({ clearMarker: true });
      }
      syncMarkerPresentation(
        markerRegistry,
        currentSelectedProjectId,
        currentLabelFields,
        getEditingProjectId()
      );
      syncProjectBoundaryPolygons();
      syncSelectedProjectBuildingMarkers();
      syncEditorMarkers();
      syncBoundaryCandidatePolygons();
      syncSelectedEditorBoundaryPolygons();
      syncBoundaryToolRuntime();
      maybeFocusEditedPointChange(map, previousEditorState, currentEditorState);
      maybeFocusEditorGeometry(
        map,
        previousEditorState,
        currentEditorState,
        currentEditorMarkerEntries,
        currentSelectedEditorBoundaryPolygons
      );
    },
    setProjectBoundaryVisibility(visible) {
      currentShowProjectBoundaries = Boolean(visible);
      dismissProjectCreateAffordance();
      syncProjectBoundaryPolygons();
    },
    setProjectBuildingVisibility(visible) {
      currentShowProjectBuildings = Boolean(visible);
      dismissProjectCreateAffordance();
      syncSelectedProjectBuildingMarkers();
    },
    setProjects(nextProjects) {
      dismissProjectCreateAffordance();
      const nextProjectIndex = new Map(
        (Array.isArray(nextProjects) ? nextProjects : []).map((project) => [
          project.project_id,
          { ...project }
        ])
      );

      projectIndex.clear();
      nextProjectIndex.forEach((project, projectId) => {
        projectIndex.set(projectId, project);
      });
      if (currentSelectedProjectId && !projectIndex.has(currentSelectedProjectId)) {
        currentSelectedProjectId = null;
      }
      syncProjectMarkerLayer();
      syncProjectBoundaryPolygons();
      syncSelectedProjectBuildingMarkers();
    },
    setProjectCreationEnabled(enabled) {
      currentProjectCreationEnabled = Boolean(enabled);
      if (!currentProjectCreationEnabled) {
        dismissProjectCreateAffordance({ clearMarker: true });
      }
    },
    setDistrictBoundary(nextDistrictBoundary) {
      dismissProjectCreateAffordance();
      setDistrictBoundary(nextDistrictBoundary);
    },
    setSelectedProject(projectId, { focus = true } = {}) {
      currentSelectedProjectId = projectId;
      dismissProjectCreateAffordance({ clearMarker: true });
      if (!projectId) {
        syncMarkerPresentation(
          markerRegistry,
          null,
          currentLabelFields,
          getEditingProjectId()
        );
        syncSelectedProjectBuildingMarkers();
        return;
      }

      if (isPoiSearchActive()) {
        return;
      }

      if (focus) {
        focusProject(map, projectIndex.get(projectId));
      }
      syncMarkerPresentation(
        markerRegistry,
        projectId,
        currentLabelFields,
        getEditingProjectId()
      );
      syncSelectedProjectBuildingMarkers();
    },
    upsertProject(project) {
      if (!project?.project_id) {
        return;
      }

      const existingProject = projectIndex.get(project.project_id);
      if (existingProject) {
        Object.assign(existingProject, project);
      } else {
        projectIndex.set(project.project_id, { ...project });
      }

      const nextProject = projectIndex.get(project.project_id);
      const markerEntry = markerRegistry.get(project.project_id);

      if (cluster) {
        buildClusterLayer();
      } else if (markerEntry) {
        markerEntry.project = nextProject;
        markerEntry.marker.setPosition?.([
          nextProject.longitude_gcj02,
          nextProject.latitude_gcj02
        ]);
        markerEntry.marker.setTitle?.(nextProject.display_name);
      } else {
        syncProjectMarkerLayer();
      }

      syncMarkerPresentation(
        markerRegistry,
        currentSelectedProjectId,
        currentLabelFields,
        getEditingProjectId()
      );
      syncProjectBoundaryPolygons();
      syncSelectedProjectBuildingMarkers();
    },
    setPoiSearchState(nextPoiSearchState) {
      dismissProjectCreateAffordance();
      const previousState = currentPoiSearchState;
      const normalizedState = {
        activeQuery: String(nextPoiSearchState?.activeQuery || "").trim(),
        error: nextPoiSearchState?.error ?? null,
        loading: Boolean(nextPoiSearchState?.loading),
        requestKey: Number.isFinite(nextPoiSearchState?.requestKey)
          ? nextPoiSearchState.requestKey
          : previousState.requestKey,
        results: Array.isArray(nextPoiSearchState?.results)
          ? nextPoiSearchState.results.filter((result) => {
              return (
                result &&
                Number.isFinite(Number(result.longitude_gcj02)) &&
                Number.isFinite(Number(result.latitude_gcj02))
              );
            })
          : [],
        selectedResultId: nextPoiSearchState?.selectedResultId || null
      };
      const queryChanged =
        previousState.activeQuery !== normalizedState.activeQuery;
      const requestChanged =
        previousState.requestKey !== normalizedState.requestKey;
      const selectionChanged =
        previousState.selectedResultId !== normalizedState.selectedResultId;
      const resultsChanged = previousState.results !== normalizedState.results;

      currentPoiSearchState = normalizedState;
      syncProjectMarkerLayer();
      syncProjectBoundaryPolygons();
      syncSelectedProjectBuildingMarkers();

      if (!normalizedState.activeQuery) {
        clearPoiMarkers();
        return;
      }

      if (normalizedState.loading && (queryChanged || requestChanged)) {
        clearPoiMarkers();
        void runPoiSearch();
        return;
      }

      if (queryChanged || resultsChanged) {
        syncPoiMarkers({
          focusSelection: Boolean(normalizedState.selectedResultId),
          fitView: false
        });
        return;
      }

      if (selectionChanged) {
        syncPoiMarkerPresentation();
        const selectedResult = normalizedState.results.find(
          (result) => result.id === normalizedState.selectedResultId
        );
        if (selectedResult) {
          focusPoiResult(map, selectedResult);
        }
      }
    },
    setLabelFields(nextLabelFields) {
      currentLabelFields = normalizeMapLabelFields(nextLabelFields);
      dismissProjectCreateAffordance();
      syncMarkerPresentation(
        markerRegistry,
        currentSelectedProjectId,
        currentLabelFields,
        getEditingProjectId()
      );
    },
    setCopilotOverlays(payload) {
      dismissProjectCreateAffordance();
      return setCopilotOverlays(payload);
    },
    clearCopilotOverlays() {
      dismissProjectCreateAffordance();
      clearCopilotOverlays();
    },
    getViewport() {
      return getMapViewport(map);
    }
  };
}

const DECISION_SCENE_MAP_MARKER_Z_INDEX = 16;
const DECISION_SCENE_MAP_MARKER_OFFSET = Object.freeze({
  x: 0,
  y: 0
});
const DECISION_SCENE_MAP_FOCUS_ZOOM = 14;

function normalizeDecisionSceneProject(project, markerState) {
  const longitude = Number(project?.longitude_gcj02);
  const latitude = Number(project?.latitude_gcj02);
  if (!Number.isFinite(longitude) || !Number.isFinite(latitude)) {
    return null;
  }

  return {
    candidate_count: Number(project?.candidate_count) || null,
    display_name: project?.display_name || project?.project_display_name || project?.project_id,
    district: project?.district || project?.project_district || null,
    finish_date: project?.finish_date || null,
    finish_year: project?.finish_year ?? null,
    latitude_gcj02: latitude,
    longitude_gcj02: longitude,
    marker_state: markerState,
    metro_commute_minutes:
      Number.isFinite(Number(project?.metro_commute_minutes))
        ? Number(project.metro_commute_minutes)
        : null,
    price_total_text: project?.price_total_text || project?.price_total_effective_text || null,
    project_id: project?.project_id || null,
    scene_rank:
      Number.isFinite(Number(project?.scene_rank)) ? Number(project.scene_rank) : null,
    scene_rank_label:
      project?.scene_rank_label !== null && project?.scene_rank_label !== undefined
        ? String(project.scene_rank_label)
        : null,
    top_floorplan_display_name: project?.top_floorplan_display_name || null
  };
}

function buildDecisionSceneMapProjects({
  candidateProjects = [],
  representedProjects = []
} = {}) {
  const mergedProjects = new Map();

  (Array.isArray(candidateProjects) ? candidateProjects : []).forEach((project) => {
    const normalizedProject = normalizeDecisionSceneProject(project, "candidate");
    if (!normalizedProject?.project_id || mergedProjects.has(normalizedProject.project_id)) {
      return;
    }
    mergedProjects.set(normalizedProject.project_id, normalizedProject);
  });

  (Array.isArray(representedProjects) ? representedProjects : []).forEach((project) => {
    const normalizedProject = normalizeDecisionSceneProject(project, "scene-member");
    if (!normalizedProject?.project_id) {
      return;
    }
    mergedProjects.set(normalizedProject.project_id, normalizedProject);
  });

  return Array.from(mergedProjects.values());
}

function createDecisionSceneMarkerContent(project) {
  const markerState =
    project?.marker_state === "scene-member" ? "scene-member" : "candidate";
  const badgeLabel =
    markerState === "scene-member"
      ? escapeHtml(project?.scene_rank_label || String(project?.scene_rank || "在"))
      : "+";
  const title = escapeHtml(project?.display_name || project?.project_id || "项目");
  const metaParts = [];
  if (markerState === "scene-member" && project?.top_floorplan_display_name) {
    metaParts.push(escapeHtml(project.top_floorplan_display_name));
  }
  if (project?.district) {
    metaParts.push(escapeHtml(project.district));
  }
  if (project?.metro_commute_minutes !== null && project?.metro_commute_minutes !== undefined) {
    metaParts.push(`${escapeHtml(String(project.metro_commute_minutes))} min`);
  }
  const meta = metaParts.join(" · ");

  return [
    `<span class="scene-map-marker scene-map-marker--${markerState}">`,
    `<span class="scene-map-marker__badge">${badgeLabel}</span>`,
    '<span class="scene-map-marker__bubble">',
    `<span class="scene-map-marker__title">${title}</span>`,
    meta ? `<span class="scene-map-marker__meta">${meta}</span>` : "",
    "</span>",
    '<span class="scene-map-marker__stem" aria-hidden="true"></span>',
    '<span class="scene-map-marker__shadow" aria-hidden="true"></span>',
    "</span>"
  ].join("");
}

function focusDecisionSceneProjects(map, AMap, projects) {
  const normalizedProjects = (Array.isArray(projects) ? projects : []).filter(Boolean);
  if (normalizedProjects.length === 0) {
    return;
  }

  if (normalizedProjects.length === 1) {
    const [project] = normalizedProjects;
    const position = [project.longitude_gcj02, project.latitude_gcj02];
    if (typeof map.setZoomAndCenter === "function") {
      map.setZoomAndCenter(
        Math.max(map.getZoom?.() ?? 11, DECISION_SCENE_MAP_FOCUS_ZOOM),
        position
      );
      return;
    }

    if (typeof map.panTo === "function") {
      map.panTo(position);
    } else {
      map.setCenter?.(position);
    }
    map.setZoom?.(Math.max(map.getZoom?.() ?? 11, DECISION_SCENE_MAP_FOCUS_ZOOM));
    return;
  }

  const bounds = buildClusterBounds(AMap, normalizedProjects);
  if (bounds && typeof map.setBounds === "function") {
    map.setBounds(bounds, false, MAP_FIT_VIEW_PADDING);
    return;
  }

  map.setFitView?.(undefined, false, MAP_FIT_VIEW_PADDING);
}

export async function initializeDecisionSceneMap({
  candidateProjects = [],
  container,
  initialViewport = null,
  loadAmapSdk = loadOfficialAmapSdk,
  onSelectProject = null,
  onViewportChange = null,
  representedProjects = []
}) {
  if (!container) {
    throw new Error("地图容器不存在。");
  }

  const AMap = await loadAmapSdk();
  const initialProjects = buildDecisionSceneMapProjects({
    candidateProjects,
    representedProjects
  });
  const restoredViewport = normalizeMapViewport(initialViewport);
  const map = new AMap.Map(container, {
    center: restoredViewport
      ? [restoredViewport.centerLng, restoredViewport.centerLat]
      : getMapCenter(initialProjects),
    mapStyle: "amap://styles/normal",
    resizeEnable: true,
    viewMode: "2D",
    zoom: restoredViewport?.zoom ?? 11
  });
  const markerEntries = new Map();
  let currentProjects = initialProjects;

  const publishViewportChange = () => {
    onViewportChange?.(getMapViewport(map));
  };

  const clearDecisionSceneMarkers = () => {
    clearMarkerEntries(Array.from(markerEntries.values()));
    markerEntries.clear();
  };

  const setProjectGroups = (nextProjectGroups = {}) => {
    currentProjects = buildDecisionSceneMapProjects(nextProjectGroups);
    clearDecisionSceneMarkers();

    if (currentProjects.length === 0) {
      return;
    }

    const nextMarkerEntries = currentProjects.map((project) => {
      const marker = new AMap.Marker({
        anchor: "bottom-center",
        content: createDecisionSceneMarkerContent(project),
        cursor: project.marker_state === "candidate" ? "pointer" : "default",
        offset: createPixel(AMap, DECISION_SCENE_MAP_MARKER_OFFSET),
        position: [project.longitude_gcj02, project.latitude_gcj02],
        title: project.display_name,
        zIndex:
          project.marker_state === "scene-member"
            ? DECISION_SCENE_MAP_MARKER_Z_INDEX + 1
            : DECISION_SCENE_MAP_MARKER_Z_INDEX
      });
      const handleClick =
        project.marker_state === "candidate" && typeof onSelectProject === "function"
          ? () => {
              onSelectProject(project);
            }
          : null;
      if (handleClick) {
        marker.on?.("click", handleClick);
      }
      markerEntries.set(project.project_id, {
        marker,
        onClick: handleClick,
        project
      });
      return marker;
    });

    map.add?.(nextMarkerEntries);
  };

  map.on?.("moveend", publishViewportChange);
  map.on?.("zoomend", publishViewportChange);
  setProjectGroups({
    candidateProjects,
    representedProjects
  });
  publishViewportChange();

  return {
    destroy() {
      map.off?.("moveend", publishViewportChange);
      map.off?.("zoomend", publishViewportChange);
      clearDecisionSceneMarkers();
      map.destroy?.();
    },
    fitProjectIds(projectIds = []) {
      const normalizedProjectIds = Array.isArray(projectIds)
        ? projectIds.map((projectId) => String(projectId || "").trim()).filter(Boolean)
        : [];
      if (normalizedProjectIds.length === 0) {
        focusDecisionSceneProjects(map, AMap, currentProjects);
        return;
      }

      const projectsToFocus = normalizedProjectIds
        .map((projectId) => markerEntries.get(projectId)?.project || null)
        .filter(Boolean);
      focusDecisionSceneProjects(map, AMap, projectsToFocus);
    },
    getViewport() {
      return getMapViewport(map);
    },
    setProjectGroups
  };
}
