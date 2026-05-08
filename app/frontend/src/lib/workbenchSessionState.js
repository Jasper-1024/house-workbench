import { DEFAULT_PROJECT_FILTERS } from "./projectWorkbench.js";

const WORKBENCH_SESSION_STATE_STORAGE_KEY = "tj-house.workbenchSessionState.v1";
const WORKBENCH_SESSION_STATE_MAX_AGE_MS = 12 * 60 * 60 * 1000;

function resolveSessionStorage(storageOverride) {
  if (storageOverride) {
    return storageOverride;
  }

  if (typeof window === "undefined" || !window.sessionStorage) {
    return null;
  }

  return window.sessionStorage;
}

function isNonEmptyString(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function sanitizeOptionalIndex(value) {
  if (!Number.isInteger(value) || value < 0) {
    return null;
  }

  return value;
}

function sanitizeFiniteNumber(value) {
  const numericValue = Number(value);
  return Number.isFinite(numericValue) ? numericValue : null;
}

function sanitizePositiveFiniteNumber(value) {
  const numericValue = Number(value);
  return Number.isFinite(numericValue) && numericValue > 0 ? numericValue : null;
}

function sanitizeFloorplanViewerTransform(viewerTransform) {
  if (!viewerTransform || typeof viewerTransform !== "object") {
    return null;
  }

  const scale = sanitizePositiveFiniteNumber(viewerTransform.scale);
  const x = sanitizeFiniteNumber(viewerTransform.x);
  const y = sanitizeFiniteNumber(viewerTransform.y);
  if (scale === null || x === null || y === null) {
    return null;
  }

  return {
    scale,
    x,
    y
  };
}

function sanitizeFloorplanPanelTab(value) {
  return value === "spot" ? "spot" : "info";
}

function sanitizeFloorplanSessionState(floorplanState, selectedProjectId) {
  if (!floorplanState || typeof floorplanState !== "object") {
    return null;
  }

  const projectId = isNonEmptyString(floorplanState.projectId)
    ? floorplanState.projectId
    : null;
  if (!projectId || projectId !== selectedProjectId) {
    return null;
  }

  const selectedFloorplanId = isNonEmptyString(floorplanState.selectedFloorplanId)
    ? floorplanState.selectedFloorplanId
    : null;
  const selectedFloorplanLookupKey = isNonEmptyString(
    floorplanState.selectedFloorplanLookupKey
  )
    ? floorplanState.selectedFloorplanLookupKey
    : null;
  const summaryEditing = Boolean(floorplanState.summaryEditing);
  const overlayEditing =
    Boolean(floorplanState.overlayEditing) &&
    Boolean(selectedFloorplanId || selectedFloorplanLookupKey);

  if (!selectedFloorplanId && !selectedFloorplanLookupKey && !summaryEditing) {
    return null;
  }

  const activeImageIndex = sanitizeOptionalIndex(floorplanState.activeImageIndex);
  const selectedImageId = isNonEmptyString(floorplanState.selectedImageId)
    ? floorplanState.selectedImageId
    : null;
  const selectedImageSrc = isNonEmptyString(floorplanState.selectedImageSrc)
    ? floorplanState.selectedImageSrc
    : null;
  const selectedSpotId = isNonEmptyString(floorplanState.selectedSpotId)
    ? floorplanState.selectedSpotId
    : null;
  const selectedLeadPhotoId = isNonEmptyString(floorplanState.selectedLeadPhotoId)
    ? floorplanState.selectedLeadPhotoId
    : null;
  const returnBuildingId = isNonEmptyString(floorplanState.returnBuildingId)
    ? floorplanState.returnBuildingId
    : null;
  const mobilePanelTab = sanitizeFloorplanPanelTab(floorplanState.mobilePanelTab);
  const showUnlinkedContent = Boolean(floorplanState.showUnlinkedContent);
  const mobileSheetHeight = sanitizePositiveFiniteNumber(floorplanState.mobileSheetHeight);
  const viewerImageId = isNonEmptyString(floorplanState.viewerImageId)
    ? floorplanState.viewerImageId
    : null;
  const viewerImageSrc = isNonEmptyString(floorplanState.viewerImageSrc)
    ? floorplanState.viewerImageSrc
    : null;
  const viewerTransform = sanitizeFloorplanViewerTransform(floorplanState.viewerTransform);

  return {
    activeImageIndex,
    mobilePanelTab,
    mobileSheetHeight,
    overlayEditing,
    projectId,
    returnBuildingId,
    selectedImageId,
    selectedImageSrc,
    selectedFloorplanId,
    selectedFloorplanLookupKey,
    selectedLeadPhotoId,
    selectedSpotId,
    showUnlinkedContent,
    summaryEditing,
    viewerImageId,
    viewerImageSrc,
    viewerTransform
  };
}

function sanitizeFilterValue(value, fallback) {
  if (value === null || value === undefined) {
    return fallback;
  }

  return String(value);
}

function sanitizeWorkbenchFilters(filters) {
  if (!filters || typeof filters !== "object") {
    return { ...DEFAULT_PROJECT_FILTERS };
  }

  return {
    decisionTag: sanitizeFilterValue(
      filters.decisionTag,
      DEFAULT_PROJECT_FILTERS.decisionTag
    ),
    district: sanitizeFilterValue(filters.district, DEFAULT_PROJECT_FILTERS.district),
    finishYear: sanitizeFilterValue(filters.finishYear, DEFAULT_PROJECT_FILTERS.finishYear),
    priceUnitMax: sanitizeFilterValue(
      filters.priceUnitMax,
      DEFAULT_PROJECT_FILTERS.priceUnitMax
    ),
    priceUnitMin: sanitizeFilterValue(
      filters.priceUnitMin,
      DEFAULT_PROJECT_FILTERS.priceUnitMin
    ),
    searchQuery: sanitizeFilterValue(
      filters.searchQuery,
      DEFAULT_PROJECT_FILTERS.searchQuery
    ),
    saleStatus: sanitizeFilterValue(
      filters.saleStatus,
      DEFAULT_PROJECT_FILTERS.saleStatus
    )
  };
}

function hasNonDefaultWorkbenchFilters(filters) {
  return Object.keys(DEFAULT_PROJECT_FILTERS).some(
    (key) => filters[key] !== DEFAULT_PROJECT_FILTERS[key]
  );
}

function sanitizeMobileSheetMode(mode, hasSelection) {
  if (!hasSelection) {
    return "results";
  }

  return mode === "results" ? "results" : "detail";
}

function sanitizeActiveWorkspace(value) {
  return value === "scene" ? "scene" : "browse";
}

function sanitizeMapViewport(mapViewport) {
  if (!mapViewport || typeof mapViewport !== "object") {
    return null;
  }

  const centerLng = Number(mapViewport.centerLng);
  const centerLat = Number(mapViewport.centerLat);
  const zoom = Number(mapViewport.zoom);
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

function sanitizePoiSearchSessionState(poiSearch, filters) {
  if (!poiSearch || typeof poiSearch !== "object") {
    return null;
  }

  const activeQuery = isNonEmptyString(poiSearch.activeQuery)
    ? poiSearch.activeQuery.trim()
    : "";
  if (!activeQuery) {
    return null;
  }

  const draftQuery = sanitizeFilterValue(
    filters?.searchQuery,
    DEFAULT_PROJECT_FILTERS.searchQuery
  ).trim();
  if (draftQuery !== activeQuery) {
    return null;
  }

  return {
    activeQuery,
    selectedResultId: isNonEmptyString(poiSearch.selectedResultId)
      ? poiSearch.selectedResultId
      : null
  };
}

function sanitizeBooleanSetting(value, fallback = true) {
  if (value === null || value === undefined) {
    return fallback;
  }

  return Boolean(value);
}

function sanitizeWorkbenchSessionState(snapshot, now = Date.now()) {
  if (!snapshot || typeof snapshot !== "object") {
    return null;
  }

  const activeWorkspace = sanitizeActiveWorkspace(snapshot.activeWorkspace);
  const activeSceneId = isNonEmptyString(snapshot.activeSceneId)
    ? snapshot.activeSceneId
    : null;
  const selectedProjectId = isNonEmptyString(snapshot.selectedProjectId)
    ? snapshot.selectedProjectId
    : null;
  const filters = sanitizeWorkbenchFilters(snapshot.filters);
  const hasSelection = Boolean(selectedProjectId);
  const projectEditMode = hasSelection ? Boolean(snapshot.projectEditMode) : false;
  const floorplan = hasSelection
    ? sanitizeFloorplanSessionState(snapshot.floorplan, selectedProjectId)
    : null;
  const mapViewport = sanitizeMapViewport(snapshot.mapViewport);
  const mobileSheetMode = sanitizeMobileSheetMode(snapshot.mobileSheetMode, hasSelection);
  const poiSearch = sanitizePoiSearchSessionState(snapshot.poiSearch, filters);
  const showProjectBuildings = sanitizeBooleanSetting(snapshot.showProjectBuildings, true);
  const selectedBuildingId =
    hasSelection && isNonEmptyString(snapshot.selectedBuildingId)
      ? snapshot.selectedBuildingId
      : null;

  if (
    activeWorkspace === "browse" &&
    !activeSceneId &&
    !hasSelection &&
    !hasNonDefaultWorkbenchFilters(filters) &&
    !mapViewport &&
    !poiSearch &&
    showProjectBuildings
  ) {
    return null;
  }

  return {
    activeSceneId,
    activeWorkspace,
    filters,
    floorplan,
    mapViewport,
    mobileSheetMode,
    poiSearch,
    projectEditMode,
    savedAt: now,
    selectedBuildingId,
    selectedProjectId,
    showProjectBuildings
  };
}

export function readWorkbenchSessionState({
  now = Date.now(),
  storage
} = {}) {
  const sessionStorage = resolveSessionStorage(storage);
  if (!sessionStorage) {
    return null;
  }

  const rawValue = sessionStorage.getItem(WORKBENCH_SESSION_STATE_STORAGE_KEY);
  if (!rawValue) {
    return null;
  }

  try {
    const parsedValue = JSON.parse(rawValue);
    const savedAt = Number(parsedValue?.savedAt);
    if (!Number.isFinite(savedAt) || now - savedAt > WORKBENCH_SESSION_STATE_MAX_AGE_MS) {
      sessionStorage.removeItem(WORKBENCH_SESSION_STATE_STORAGE_KEY);
      return null;
    }

    return sanitizeWorkbenchSessionState(parsedValue, savedAt);
  } catch {
    sessionStorage.removeItem(WORKBENCH_SESSION_STATE_STORAGE_KEY);
    return null;
  }
}

export function clearWorkbenchSessionState({ storage } = {}) {
  resolveSessionStorage(storage)?.removeItem(WORKBENCH_SESSION_STATE_STORAGE_KEY);
}

export function updateWorkbenchSessionState(
  updater,
  { now = Date.now(), storage } = {}
) {
  const sessionStorage = resolveSessionStorage(storage);
  if (!sessionStorage) {
    return null;
  }

  const currentState = readWorkbenchSessionState({ now, storage: sessionStorage });
  const nextCandidate =
    typeof updater === "function"
      ? updater(currentState)
      : {
          ...(currentState || {}),
          ...(updater || {})
        };
  const nextState = sanitizeWorkbenchSessionState(nextCandidate, now);

  if (!nextState) {
    sessionStorage.removeItem(WORKBENCH_SESSION_STATE_STORAGE_KEY);
    return null;
  }

  sessionStorage.setItem(
    WORKBENCH_SESSION_STATE_STORAGE_KEY,
    JSON.stringify(nextState)
  );
  return nextState;
}
