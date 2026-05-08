import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BrowseWorkbenchMain } from "./components/BrowseWorkbenchMain.jsx";
import { CopilotOverlay } from "./components/CopilotOverlay.jsx";
import { DecisionSceneToolbarCard } from "./components/decisionScene/DecisionSceneToolbarCard.jsx";
import { DecisionSceneWorkspace } from "./components/decisionScene/DecisionSceneWorkspace.jsx";
import { MapLabelFieldBar } from "./components/MapLabelFieldBar.jsx";
import { ProjectFilterBar } from "./components/ProjectFilterBar.jsx";
import { StatusBanner } from "./components/StatusBanner.jsx";
import {
  initializeDecisionSceneMap,
  initializeProjectMap
} from "./lib/amapMap.js";
import {
  readAmapPoiSearchConfig,
  readAmapSdkConfig
} from "./lib/amapSdkConfig.js";
import { inferDistrictBoundaryNameByPoint } from "./lib/districtBoundaries.js";
import {
  DEFAULT_MAP_LABEL_FIELDS,
  toggleMapLabelField
} from "./lib/projectMapLabels.js";
import {
  buildMetroCommuteTargetDrafts,
  compactMetroCommuteTargetDrafts
} from "./lib/projectTransitSummary.js";
import { summarizeProjectDataset, validateProjectDataset } from "./lib/projectData.js";
import {
  defaultWorkbenchApi
} from "./lib/workbenchApi.js";
import { readProjectApiConfig } from "./lib/projectApiConfig.js";
import {
  appendBoundaryDraftPart,
  buildBoundaryDraftFromBoundary,
  getBoundaryDraftPartCount,
  removeBoundaryDraftPart,
  translateBoundaryDraftPart,
  updateBoundaryDraftPart
} from "./lib/projectGeometry.js";
import {
  buildProjectBuildingPointDraftSeed,
  buildProjectBuildingPointDrafts
} from "./lib/projectBuildingPoints.js";
import {
  getBuildingStatusMeta,
  getProjectBuildingsWithSales
} from "./lib/projectBuildingSummary.js";
import { useBuildingSalesController } from "./lib/useBuildingSalesController.js";
import { useProjectDetailCache } from "./lib/projectDetailCache.js";
import { asError } from "./lib/errors.js";
import {
  clampMobileSheetHeight,
  readMobileSafeAreaBottom,
  readMobileViewportHeight,
  useMobileSheetController
} from "./lib/mobileSheet.js";
import {
  DEFAULT_PROJECT_FILTERS,
  applyProjectFilters,
  buildActiveFilterChips,
  buildProjectFilterOptions,
  clearProjectFilter
} from "./lib/projectWorkbench.js";
import { promoteAliasToDisplayName } from "./lib/projectAliases.js";
import { useProjectEditSession } from "./lib/useProjectEditSession.js";
import {
  EDIT_SCOPE_BUILDING_SALES,
  EDIT_SCOPE_FLOORPLAN_DETAIL,
  EDIT_SCOPE_FLOORPLAN_SUMMARY,
  EDIT_SCOPE_PROJECT,
  isBuildingSalesEditScope,
  isFloorplanEditScope,
  isProjectEditScope
} from "./lib/workbenchEditScopes.js";
import { useEditLeaseController } from "./lib/useEditLeaseController.js";
import { useWorkbenchSessionRestore } from "./lib/useWorkbenchSessionRestore.js";
import { readWorkbenchSessionState } from "./lib/workbenchSessionState.js";
import { applyCopilotUiActions } from "./lib/copilotUiActions.js";

const MOBILE_VIEWPORT_MAX_WIDTH = 900;
const PROJECT_EDIT_HISTORY_LIMIT = 100;
const BOUNDARY_TOOL_DRAW = "draw";
const BOUNDARY_TOOL_EDIT = "edit_vertices";
const BOUNDARY_TOOL_TRANSLATE = "translate";
const BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR = "manual_boundary_clear";
const LOCAL_BUILDING_DRAFT_ID_PREFIX = "local-building-draft:";
const LOCAL_PROJECT_DRAFT_ID_PREFIX = "local-project-draft:";

function isEnabledFlag(value) {
  if (value === true) {
    return true;
  }
  const raw = String(value ?? "").trim().toLowerCase();
  return raw === "1" || raw === "true" || raw === "yes";
}

function resolvePoiSearchScopeLabel(city) {
  const normalized = String(city || "").trim();
  if (!normalized) {
    return "地图";
  }
  return /[^\d]/.test(normalized) ? normalized : "指定城市";
}

function buildProjectEditorCapabilities({ isMobileViewport }) {
  return {
    aliasPromotion: true,
    boundaryEditing: !isMobileViewport,
    coordinateEntry: true,
    fieldEditing: true,
    focusGeometry: true,
    pointEditing: true
  };
}

function buildFloorplanEditorCapabilities() {
  return {
    detailEditing: true,
    mediaUpload: true,
    noteEditing: true,
    summaryEditing: true
  };
}

function buildIdlePoiSearchState() {
  return {
    activeQuery: "",
    error: null,
    loading: false,
    requestKey: 0,
    results: [],
    selectedResultId: null
  };
}

function buildIdleBuildingSalesEditorState() {
  return {
    draftStatusByRoomId: {},
    enabled: false,
    error: null,
    loading: false
  };
}

function toggleEditableBuildingSalesStatus(statusCode) {
  return statusCode === "sold" ? "available" : "sold";
}

function buildRestoredPoiSearchState(workbenchSessionState) {
  const activeQuery = String(workbenchSessionState?.poiSearch?.activeQuery || "").trim();
  if (!activeQuery) {
    return buildIdlePoiSearchState();
  }

  return {
    activeQuery,
    error: null,
    loading: true,
    requestKey: 1,
    results: [],
    selectedResultId: workbenchSessionState?.poiSearch?.selectedResultId || null
  };
}

function mapViewportsEqual(left, right) {
  if (left === right) {
    return true;
  }

  return (
    Number(left?.centerLng) === Number(right?.centerLng) &&
    Number(left?.centerLat) === Number(right?.centerLat) &&
    Number(left?.zoom) === Number(right?.zoom)
  );
}

function buildProjectLoadResult(projectData) {
  try {
    return {
      error: null,
      projects: validateProjectDataset(projectData)
    };
  } catch (error) {
    return {
      error: asError(error),
      projects: []
    };
  }
}

function buildDraftPoint(point) {
  if (
    typeof point?.longitude_gcj02 !== "number" ||
    !Number.isFinite(point.longitude_gcj02) ||
    typeof point?.latitude_gcj02 !== "number" ||
    !Number.isFinite(point.latitude_gcj02)
  ) {
    return null;
  }

  return {
    longitude_gcj02: point.longitude_gcj02,
    latitude_gcj02: point.latitude_gcj02
  };
}

function createLocalProjectDraftId() {
  return `${LOCAL_PROJECT_DRAFT_ID_PREFIX}${Date.now()}-${Math.random()
    .toString(36)
    .slice(2, 8)}`;
}

function createLocalBuildingDraftId() {
  return `${LOCAL_BUILDING_DRAFT_ID_PREFIX}${Date.now()}-${Math.random()
    .toString(36)
    .slice(2, 8)}`;
}

function normalizeBuildingDraftName(value) {
  if (value === null || value === undefined) {
    return null;
  }

  const trimmed = String(value).trim();
  return trimmed ? trimmed : null;
}

function buildNextBuildingDraftName(buildingPointDrafts) {
  const numericValues = (Array.isArray(buildingPointDrafts) ? buildingPointDrafts : [])
    .map((item) => normalizeBuildingDraftName(item?.building_name))
    .map((name) => {
      const match = name?.match(/^(\d+)\s*#?$/);
      return match ? Number(match[1]) : null;
    })
    .filter((value) => Number.isFinite(value));

  if (numericValues.length === 0) {
    return "新楼栋";
  }

  return `${Math.max(...numericValues) + 1}#`;
}

function buildBuildingPointDraftDirtyState(buildingDraft, overrides = {}) {
  if (!buildingDraft || buildingDraft.isNew) {
    return true;
  }

  const nextBuildingName = normalizeBuildingDraftName(
    overrides.building_name ?? buildingDraft.building_name
  );
  const originalBuildingName = normalizeBuildingDraftName(
    buildingDraft.original_building_name
  );

  return (
    !pointsMatch(
      {
        longitude_gcj02: buildingDraft.original_longitude_gcj02,
        latitude_gcj02: buildingDraft.original_latitude_gcj02
      },
      {
        longitude_gcj02:
          overrides.longitude_gcj02 ?? buildingDraft.longitude_gcj02 ?? null,
        latitude_gcj02:
          overrides.latitude_gcj02 ?? buildingDraft.latitude_gcj02 ?? null
      }
    ) || nextBuildingName !== originalBuildingName
  );
}

function isLocalProjectDraftId(projectId) {
  return (
    typeof projectId === "string" &&
    projectId.startsWith(LOCAL_PROJECT_DRAFT_ID_PREFIX)
  );
}

function buildLocalProjectDraftDetail({ district, draftId, point }) {
  return {
    address: null,
    area_range_text: null,
    boundary: null,
    boundary_summary: null,
    display_name: "待添加小区",
    district: district || "",
    fang_alias: null,
    finish_date: null,
    finish_year: null,
    house_type_text: null,
    metro_station_name: null,
    metro_walking_distance_meters: null,
    metro_commute_targets: [],
    metro_commute_hub_code: null,
    metro_commute_minutes: null,
    metro_commute_summary_text: null,
    latitude_gcj02: point.latitude_gcj02,
    latitude_wgs84: null,
    longitude_gcj02: point.longitude_gcj02,
    longitude_wgs84: null,
    media: {
      floorplan_count: 0,
      floorplans: [],
      photo_count: 0,
      photos: []
    },
    sales_available_room_count: null,
    sales_pending_room_count: null,
    sales_sold_room_count: null,
    sales_total_room_count: null,
    sales_sold_rate_percent: null,
    sales_unknown_room_count: null,
    price_total_text: null,
    price_unit_text: null,
    price_unit_yuan_per_sqm: null,
    project_id: draftId,
    room_status_preview: null,
    sale_status: null
  };
}

function buildLocalProjectDraftEditContext(project) {
  const point = buildDraftPoint(project);
  const sourcePoint = {
    coordinate_source: "local_project_create_draft",
    coordinate_status: "manual_draft",
    coordinate_system: "gcj02",
    latitude_gcj02: point?.latitude_gcj02 ?? null,
    longitude_gcj02: point?.longitude_gcj02 ?? null
  };

  return {
    active_boundary_override: null,
    boundary: null,
    boundary_candidate_groups: [],
    boundary_candidates: [],
    boundary_draft: null,
    current_fields: {
      address: "",
      area_range_text: "",
      display_name: "",
      district: project?.district || "",
      fang_alias: "",
      finish_date: "",
      finish_year: null,
      house_type_text: "",
      metro_commute_targets: [],
      metro_commute_hub_code: "",
      metro_commute_minutes: "",
      metro_station_name: "",
      metro_walking_distance_meters: "",
      price_total_text: "",
      price_unit_text: "",
      sale_status: ""
    },
    current_point: sourcePoint,
    display_name: project?.display_name || "待添加小区",
    project_id: project?.project_id || createLocalProjectDraftId(),
    selected_boundary_candidate_id: null,
    selected_boundary_group_id: null,
    source_boundary: null,
    source_fields: {
      address: "",
      area_range_text: "",
      display_name: "",
      district: project?.district || "",
      fang_alias: "",
      finish_date: "",
      finish_year: null,
      house_type_text: "",
      metro_commute_targets: [],
      metro_commute_hub_code: "",
      metro_commute_minutes: "",
      metro_station_name: "",
      metro_walking_distance_meters: "",
      price_total_text: "",
      price_unit_text: "",
      sale_status: ""
    },
    source_point: sourcePoint
  };
}

function buildDraftFields(editContext) {
  if (!editContext || typeof editContext !== "object") {
    return {};
  }

  const currentFields = editContext.current_fields || {};

  return {
    address: currentFields.address ?? "",
    area_range_text: currentFields.area_range_text ?? "",
    display_name: currentFields.display_name ?? "",
    district: currentFields.district ?? "",
    fang_alias: currentFields.fang_alias ?? "",
    finish_date: currentFields.finish_date ?? "",
    house_type_text: currentFields.house_type_text ?? "",
    metro_commute_targets: buildMetroCommuteTargetDrafts(currentFields),
    metro_commute_hub_code: currentFields.metro_commute_hub_code ?? "",
    metro_commute_minutes:
      currentFields.metro_commute_minutes === null ||
      currentFields.metro_commute_minutes === undefined
        ? ""
        : String(currentFields.metro_commute_minutes),
    metro_station_name: currentFields.metro_station_name ?? "",
    metro_walking_distance_meters:
      currentFields.metro_walking_distance_meters === null ||
      currentFields.metro_walking_distance_meters === undefined
        ? ""
        : String(currentFields.metro_walking_distance_meters),
    price_total_text: currentFields.price_total_text ?? "",
    price_unit_text: currentFields.price_unit_text ?? "",
    sale_status: currentFields.sale_status ?? ""
  };
}

function mergeProjectBuildingEntry(projectBuilding, editContextBuilding) {
  if (!projectBuilding) {
    return editContextBuilding ? { ...editContextBuilding } : null;
  }
  if (!editContextBuilding) {
    return { ...projectBuilding };
  }

  return {
    ...projectBuilding,
    ...editContextBuilding,
    building_name: editContextBuilding.building_name ?? projectBuilding.building_name ?? null,
    dongid: editContextBuilding.dongid ?? projectBuilding.dongid ?? null,
    floorplans:
      Array.isArray(editContextBuilding.floorplans) && editContextBuilding.floorplans.length > 0
        ? editContextBuilding.floorplans
        : Array.isArray(projectBuilding.floorplans)
          ? projectBuilding.floorplans
          : [],
    point_latitude_gcj02:
      editContextBuilding.point_latitude_gcj02 ?? projectBuilding.point_latitude_gcj02 ?? null,
    point_longitude_gcj02:
      editContextBuilding.point_longitude_gcj02 ?? projectBuilding.point_longitude_gcj02 ?? null,
    point_source: editContextBuilding.point_source ?? projectBuilding.point_source ?? null,
    rooms:
      Array.isArray(editContextBuilding.rooms) && editContextBuilding.rooms.length > 0
        ? editContextBuilding.rooms
        : Array.isArray(projectBuilding.rooms)
          ? projectBuilding.rooms
          : [],
    sale_state: editContextBuilding.sale_state ?? projectBuilding.sale_state ?? null,
    sales_status_url:
      editContextBuilding.sales_status_url ?? projectBuilding.sales_status_url ?? null,
    sort_order: editContextBuilding.sort_order ?? projectBuilding.sort_order ?? null,
    source_type: editContextBuilding.source_type ?? projectBuilding.source_type ?? null,
    source_note: editContextBuilding.source_note ?? projectBuilding.source_note ?? null,
    status_note: editContextBuilding.status_note ?? projectBuilding.status_note ?? null
  };
}

function mergeProjectBuildingCollections(projectBuildings, editContextBuildings) {
  const baseBuildings = Array.isArray(projectBuildings) ? projectBuildings.filter(Boolean) : [];
  const overrideBuildings = Array.isArray(editContextBuildings)
    ? editContextBuildings.filter(Boolean)
    : [];

  if (baseBuildings.length === 0) {
    return overrideBuildings;
  }
  if (overrideBuildings.length === 0) {
    return baseBuildings;
  }

  const overrideById = new Map(
    overrideBuildings
      .map((building) => [String(building?.building_id || "").trim(), building])
      .filter(([buildingId]) => buildingId)
  );

  const mergedBuildings = [];
  const seenBuildingIds = new Set();

  baseBuildings.forEach((building) => {
    const buildingId = String(building?.building_id || "").trim();
    if (!buildingId) {
      mergedBuildings.push({ ...building });
      return;
    }

    seenBuildingIds.add(buildingId);
    mergedBuildings.push(
      mergeProjectBuildingEntry(building, overrideById.get(buildingId))
    );
  });

  overrideBuildings.forEach((building) => {
    const buildingId = String(building?.building_id || "").trim();
    if (buildingId && seenBuildingIds.has(buildingId)) {
      return;
    }

    mergedBuildings.push({ ...building });
  });

  return mergedBuildings;
}

function buildProjectEditDraftSource(project, editContext) {
  if (!editContext && !project) {
    return null;
  }

  return {
    ...(project || {}),
    boundary:
      editContext?.boundary ??
      project?.boundary ??
      project?.boundary_summary ??
      null,
    buildings: mergeProjectBuildingCollections(project?.buildings, editContext?.buildings),
    latitude_gcj02:
      editContext?.current_point?.latitude_gcj02 ?? project?.latitude_gcj02 ?? null,
    longitude_gcj02:
      editContext?.current_point?.longitude_gcj02 ?? project?.longitude_gcj02 ?? null
  };
}

function buildProjectEditDraft(editContext, project = null) {
  if (!editContext || typeof editContext !== "object") {
    return null;
  }

  const buildingDraftSource = buildProjectEditDraftSource(project, editContext);

  return {
    boundaryDraft: buildBoundaryDraftFromBoundary(editContext.boundary_draft),
    clearBoundaryDraft: false,
    boundaryToolMode: null,
    buildingPointDrafts: buildProjectBuildingPointDrafts(buildingDraftSource),
    deletedBoundaryCandidateIds: [],
    deletedBoundaryGroupIds: [],
    fields: buildDraftFields(editContext),
    pointDraft: buildDraftPoint(editContext.current_point),
    selectedBoundaryPartIndex: 0,
    selectedBoundaryGroupId: editContext.selected_boundary_group_id || null,
    selectedBoundaryCandidateId: editContext.selected_boundary_candidate_id || null
  };
}

function cloneProjectEditDraft(draft) {
  if (!draft || typeof draft !== "object") {
    return null;
  }

  return {
    boundaryDraft: buildBoundaryDraftFromBoundary(draft.boundaryDraft),
    clearBoundaryDraft: Boolean(draft.clearBoundaryDraft),
    boundaryToolMode: draft.boundaryToolMode || null,
    buildingPointDrafts: Array.isArray(draft.buildingPointDrafts)
      ? draft.buildingPointDrafts.map((item) => ({
          ...item
        }))
      : [],
    deletedBoundaryCandidateIds: [...(draft.deletedBoundaryCandidateIds || [])],
    deletedBoundaryGroupIds: [...(draft.deletedBoundaryGroupIds || [])],
    fields: { ...(draft.fields || {}) },
    pointDraft: draft.pointDraft ? { ...draft.pointDraft } : null,
    selectedBoundaryPartIndex:
      Number.isInteger(draft.selectedBoundaryPartIndex) && draft.selectedBoundaryPartIndex >= 0
        ? draft.selectedBoundaryPartIndex
        : 0,
    selectedBoundaryGroupId: draft.selectedBoundaryGroupId || null,
    selectedBoundaryCandidateId: draft.selectedBoundaryCandidateId || null
  };
}

function buildProjectEditSessionPayload(projectEditDraft) {
  const {
    metro_commute_hub_code: _legacyMetroCommuteHubCode,
    metro_commute_minutes: _legacyMetroCommuteMinutes,
    ...remainingFields
  } = projectEditDraft.fields || {};
  const fieldOverrides = {
    ...remainingFields,
    metro_commute_targets: compactMetroCommuteTargetDrafts(
      projectEditDraft?.fields?.metro_commute_targets
    )
  };
  const payload = {
    building_point_drafts: (Array.isArray(projectEditDraft.buildingPointDrafts)
      ? projectEditDraft.buildingPointDrafts
      : []
    )
      .filter(
        (item) =>
          item?.dirty &&
          typeof item?.building_id === "string" &&
          item.building_id &&
          Number.isFinite(Number(item?.longitude_gcj02)) &&
          Number.isFinite(Number(item?.latitude_gcj02))
      )
      .map((item) => ({
        building_id: item.building_id,
        building_name: normalizeBuildingDraftName(item.building_name),
        is_new: Boolean(item.isNew),
        latitude_gcj02: item.latitude_gcj02,
        longitude_gcj02: item.longitude_gcj02
      })),
    deleted_boundary_candidate_ids: projectEditDraft.deletedBoundaryCandidateIds,
    field_overrides: fieldOverrides,
    point_draft: projectEditDraft.pointDraft,
    selected_boundary_candidate_id: projectEditDraft.selectedBoundaryCandidateId
  };

  if (projectEditDraft.boundaryDraft) {
    payload.boundary_draft = projectEditDraft.boundaryDraft;
  }
  if (projectEditDraft.clearBoundaryDraft) {
    payload.clear_boundary_draft = true;
  }

  if (
    projectEditDraft.selectedBoundaryGroupId ||
    projectEditDraft.deletedBoundaryGroupIds.length > 0
  ) {
    payload.selected_boundary_group_id = projectEditDraft.selectedBoundaryGroupId;
    payload.deleted_boundary_group_ids = projectEditDraft.deletedBoundaryGroupIds;
  }

  return payload;
}

function serializeProjectEditDraft(draft) {
  const normalized = cloneProjectEditDraft(draft);
  return JSON.stringify(normalized);
}

function projectEditDraftsEqual(left, right) {
  if (left === right) {
    return true;
  }

  return serializeProjectEditDraft(left) === serializeProjectEditDraft(right);
}

function isUndoTypingTarget(target) {
  if (!(target instanceof Element)) {
    return false;
  }

  if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) {
    return true;
  }

  return target.closest("[contenteditable='true']") !== null;
}

function resolveBoundarySummary(boundary) {
  if (!boundary || !boundary.geometry_gcj02) {
    return null;
  }

  return {
    confidence: boundary.confidence || null,
    geometry_gcj02: boundary.geometry_gcj02,
    source: boundary.source || null
  };
}

function isBoundaryGroupId(value) {
  return typeof value === "string" && value.includes(":group:");
}

function getBoundaryEditorCandidateId(candidate) {
  if (!candidate || typeof candidate !== "object") {
    return null;
  }

  return candidate.group_id || candidate.candidate_id || null;
}

function buildVisibleEditBoundaryCandidates(editContext, draft) {
  const deletedIds = new Set([
    ...(draft?.deletedBoundaryCandidateIds || []),
    ...(draft?.deletedBoundaryGroupIds || [])
  ]);
  const candidates =
    Array.isArray(editContext?.boundary_candidate_groups) &&
    editContext.boundary_candidate_groups.length > 0
      ? editContext.boundary_candidate_groups
      : Array.isArray(editContext?.boundary_candidates)
        ? editContext.boundary_candidates
        : [];

  return candidates.filter((candidate) => {
    const candidateId = getBoundaryEditorCandidateId(candidate);
    if (!candidateId || deletedIds.has(candidateId)) {
      return false;
    }
    if (candidate.review_status === "rejected") {
      return false;
    }
    return true;
  });
}

function resolveDraftBoundary(editContext, draft) {
  if (draft?.boundaryDraft) {
    return {
      source: "local_project_editor",
      source_detail: "manual_boundary_draft",
      geometry_gcj02: draft.boundaryDraft
    };
  }

  const boundaryCandidates = buildVisibleEditBoundaryCandidates(editContext, draft);
  const selectedBoundaryId =
    draft?.selectedBoundaryGroupId || draft?.selectedBoundaryCandidateId || null;
  const selectedCandidate = boundaryCandidates.find(
    (candidate) => getBoundaryEditorCandidateId(candidate) === selectedBoundaryId
  );

  if (selectedCandidate) {
    return selectedCandidate;
  }

  if (draft?.clearBoundaryDraft) {
    return null;
  }

  if (
    editContext?.active_boundary_override?.source_type ===
    BOUNDARY_OVERRIDE_SOURCE_MANUAL_CLEAR
  ) {
    return null;
  }

  if (editContext?.boundary_draft) {
    return editContext.boundary_draft;
  }

  return editContext?.boundary || editContext?.source_boundary || null;
}

function buildSelectedBoundaryDeleteLabel({
  boundaryDraftPartCount,
  selectedBoundaryCandidateId,
  selectedBoundaryGroupId,
  selectedBoundaryPartIndex,
  visibleBoundaryCandidates
}) {
  const selectedCandidateId =
    selectedBoundaryGroupId || selectedBoundaryCandidateId || null;
  if (selectedCandidateId) {
    const selectedCandidate = (visibleBoundaryCandidates || []).find(
      (candidate) => getBoundaryEditorCandidateId(candidate) === selectedCandidateId
    );
    return selectedCandidate?.display_name || selectedCandidate?.query || "选中候选范围";
  }

  if (boundaryDraftPartCount > 0) {
    return `当前范围块 ${selectedBoundaryPartIndex + 1}/${boundaryDraftPartCount}`;
  }

  return null;
}

function pointsMatch(left, right) {
  if (
    typeof left?.longitude_gcj02 !== "number" ||
    typeof left?.latitude_gcj02 !== "number" ||
    typeof right?.longitude_gcj02 !== "number" ||
    typeof right?.latitude_gcj02 !== "number"
  ) {
    return false;
  }

  return (
    Math.abs(left.longitude_gcj02 - right.longitude_gcj02) < 0.000001 &&
    Math.abs(left.latitude_gcj02 - right.latitude_gcj02) < 0.000001
  );
}

function clampSelectedBoundaryPartIndex(boundaryDraft, selectedBoundaryPartIndex) {
  const partCount = getBoundaryDraftPartCount(boundaryDraft);
  if (partCount <= 0) {
    return 0;
  }

  if (!Number.isInteger(selectedBoundaryPartIndex) || selectedBoundaryPartIndex < 0) {
    return 0;
  }

  return Math.min(selectedBoundaryPartIndex, partCount - 1);
}

function mergePointIntoProject(project, point) {
  if (!project || !point) {
    return project;
  }

  return {
    ...project,
    longitude: point.longitude ?? project.longitude ?? null,
    latitude: point.latitude ?? project.latitude ?? null,
    longitude_wgs84: point.longitude_wgs84 ?? project.longitude_wgs84 ?? null,
    latitude_wgs84: point.latitude_wgs84 ?? project.latitude_wgs84 ?? null,
    longitude_gcj02: point.longitude_gcj02 ?? project.longitude_gcj02 ?? null,
    latitude_gcj02: point.latitude_gcj02 ?? project.latitude_gcj02 ?? null,
    coordinate_source: point.coordinate_source ?? project.coordinate_source ?? null,
    coordinate_status: point.coordinate_status ?? project.coordinate_status ?? null,
    coordinate_system: point.coordinate_system ?? project.coordinate_system ?? null
  };
}

function mergeEditContextIntoProject(project, editContext) {
  if (!project || !editContext || project.project_id !== editContext.project_id) {
    return project;
  }

  const currentFields = editContext.current_fields || {};

  return {
    ...mergePointIntoProject(project, editContext.current_point),
    address: currentFields.address ?? project.address ?? null,
    area_range_text: currentFields.area_range_text ?? project.area_range_text ?? null,
    boundary: editContext.boundary ?? project.boundary ?? null,
    boundary_summary:
      resolveBoundarySummary(editContext.boundary) ?? project.boundary_summary ?? null,
    buildings: mergeProjectBuildingCollections(project.buildings, editContext.buildings),
    display_name: currentFields.display_name ?? project.display_name,
    district: currentFields.district ?? project.district ?? null,
    edit_revision:
      Number.isFinite(Number(editContext.edit_revision))
        ? Number(editContext.edit_revision)
        : Number.isFinite(Number(project.edit_revision))
          ? Number(project.edit_revision)
          : 0,
    fang_alias: currentFields.fang_alias ?? project.fang_alias ?? null,
    finish_date: currentFields.finish_date ?? project.finish_date ?? null,
    finish_year: currentFields.finish_year ?? project.finish_year ?? null,
    house_type_text: currentFields.house_type_text ?? project.house_type_text ?? null,
    metro_station_name: currentFields.metro_station_name ?? project.metro_station_name ?? null,
    metro_walking_distance_meters:
      currentFields.metro_walking_distance_meters ??
      project.metro_walking_distance_meters ??
      null,
    metro_commute_targets:
      currentFields.metro_commute_targets ?? project.metro_commute_targets ?? [],
    metro_commute_hub_code:
      currentFields.metro_commute_hub_code ?? project.metro_commute_hub_code ?? null,
    metro_commute_minutes:
      currentFields.metro_commute_minutes ?? project.metro_commute_minutes ?? null,
    metro_commute_summary_text:
      currentFields.metro_commute_summary_text ?? project.metro_commute_summary_text ?? null,
    price_total_text: currentFields.price_total_text ?? project.price_total_text ?? null,
    price_unit_text: currentFields.price_unit_text ?? project.price_unit_text ?? null,
    sale_status: currentFields.sale_status ?? project.sale_status ?? null,
    sales_available_room_count: project.sales_available_room_count ?? null,
    sales_pending_room_count: project.sales_pending_room_count ?? null,
    sales_sold_room_count: project.sales_sold_room_count ?? null,
    sales_total_room_count: project.sales_total_room_count ?? null,
    sales_sold_rate_percent: project.sales_sold_rate_percent ?? null,
    sales_unknown_room_count: project.sales_unknown_room_count ?? null
  };
}

function mergeProjectSummaryFromDetail(project, detailProject) {
  if (!project || !detailProject || project.project_id !== detailProject.project_id) {
    return project;
  }

  return {
    ...project,
    address: detailProject.address ?? project.address ?? null,
    boundary: detailProject.boundary ?? project.boundary ?? null,
    boundary_summary:
      resolveBoundarySummary(detailProject.boundary) ?? project.boundary_summary ?? null,
    display_name: detailProject.display_name ?? project.display_name,
    district: detailProject.district ?? project.district ?? null,
    fang_alias: detailProject.fang_alias ?? project.fang_alias ?? null,
    finish_date: detailProject.finish_date ?? project.finish_date ?? null,
    finish_year: detailProject.finish_year ?? project.finish_year ?? null,
    latitude_gcj02: detailProject.latitude_gcj02 ?? project.latitude_gcj02 ?? null,
    longitude_gcj02: detailProject.longitude_gcj02 ?? project.longitude_gcj02 ?? null,
    metro_station_name: detailProject.metro_station_name ?? project.metro_station_name ?? null,
    metro_walking_distance_meters:
      detailProject.metro_walking_distance_meters ??
      project.metro_walking_distance_meters ??
      null,
    metro_commute_targets:
      detailProject.metro_commute_targets ?? project.metro_commute_targets ?? [],
    metro_commute_hub_code:
      detailProject.metro_commute_hub_code ?? project.metro_commute_hub_code ?? null,
    metro_commute_minutes:
      detailProject.metro_commute_minutes ?? project.metro_commute_minutes ?? null,
    metro_commute_summary_text:
      detailProject.metro_commute_summary_text ?? project.metro_commute_summary_text ?? null,
    price_total_text: detailProject.price_total_text ?? project.price_total_text ?? null,
    price_unit_text: detailProject.price_unit_text ?? project.price_unit_text ?? null,
    price_unit_yuan_per_sqm:
      detailProject.price_unit_yuan_per_sqm ?? project.price_unit_yuan_per_sqm ?? null,
    sale_status: detailProject.sale_status ?? project.sale_status ?? null,
    sales_available_room_count:
      detailProject.sales_available_room_count ?? project.sales_available_room_count ?? null,
    sales_pending_room_count:
      detailProject.sales_pending_room_count ?? project.sales_pending_room_count ?? null,
    sales_sold_room_count:
      detailProject.sales_sold_room_count ?? project.sales_sold_room_count ?? null,
    sales_total_room_count:
      detailProject.sales_total_room_count ?? project.sales_total_room_count ?? null,
    sales_sold_rate_percent:
      detailProject.sales_sold_rate_percent ?? project.sales_sold_rate_percent ?? null,
    sales_unknown_room_count:
      detailProject.sales_unknown_room_count ?? project.sales_unknown_room_count ?? null,
    decision_tag_counts:
      detailProject.decision_tag_counts ?? project.decision_tag_counts ?? {
        follow: 0,
        important: 0,
        sprint: 0
      }
  };
}

function mergeFloorplanIntoProjectDetail(projectDetail, floorplanPayload) {
  if (
    !projectDetail ||
    !floorplanPayload ||
    typeof floorplanPayload !== "object" ||
    !floorplanPayload.floorplan_id
  ) {
    return null;
  }

  const currentMedia =
    projectDetail.media && typeof projectDetail.media === "object"
      ? projectDetail.media
      : null;
  const currentFloorplans = Array.isArray(currentMedia?.floorplans)
    ? currentMedia.floorplans
    : null;
  if (!currentFloorplans) {
    return null;
  }

  const targetFloorplanId = String(floorplanPayload.floorplan_id).trim();
  if (!targetFloorplanId) {
    return null;
  }

  const nextIndex = currentFloorplans.findIndex(
    (item) => String(item?.floorplan_id || "").trim() === targetFloorplanId
  );
  if (nextIndex < 0) {
    return null;
  }

  const nextFloorplans = [...currentFloorplans];
  nextFloorplans[nextIndex] = floorplanPayload;

  return {
    ...projectDetail,
    media: {
      ...currentMedia,
      floorplan_count: nextFloorplans.length,
      floorplans: nextFloorplans
    }
  };
}

function mergeFloorplanDecisionTagIntoProjectDetail(
  projectDetail,
  floorplanId,
  mutationResult
) {
  if (
    !projectDetail ||
    !floorplanId ||
    !mutationResult ||
    typeof mutationResult !== "object" ||
    !mutationResult.project_id ||
    projectDetail.project_id !== mutationResult.project_id
  ) {
    return null;
  }

  const currentMedia =
    projectDetail.media && typeof projectDetail.media === "object"
      ? projectDetail.media
      : null;
  const currentFloorplans = Array.isArray(currentMedia?.floorplans)
    ? currentMedia.floorplans
    : null;
  if (!currentFloorplans) {
    return null;
  }

  const targetFloorplanId = String(
    mutationResult.floorplan_id || floorplanId || ""
  ).trim();
  if (!targetFloorplanId) {
    return null;
  }

  const nextIndex = currentFloorplans.findIndex(
    (item) => String(item?.floorplan_id || "").trim() === targetFloorplanId
  );
  if (nextIndex < 0) {
    return null;
  }

  const nextFloorplans = [...currentFloorplans];
  nextFloorplans[nextIndex] = {
    ...nextFloorplans[nextIndex],
    decision_tag:
      mutationResult.decision_tag === undefined
        ? nextFloorplans[nextIndex].decision_tag ?? null
        : mutationResult.decision_tag ?? null
  };

  return {
    ...projectDetail,
    decision_tag_counts:
      mutationResult.decision_tag_counts ?? projectDetail.decision_tag_counts ?? null,
    media: {
      ...currentMedia,
      floorplans: nextFloorplans
    }
  };
}

function triggerMarkdownDownload(filename, markdown) {
  const blob = new Blob([markdown], {
    type: "text/markdown;charset=utf-8"
  });
  const downloadUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = downloadUrl;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(downloadUrl);
}

function buildCopilotSceneScoreScope(score) {
  return {
    dimension_id: score.dimension_id,
    dimension_key: score.dimension_key,
    label: score.label,
    dimension_kind: score.dimension_kind,
    score_scope: score.score_scope,
    weight_percent: score.weight_percent,
    raw_value: score.raw_value ?? null,
    raw_value_text: score.raw_value_text ?? null,
    scoring_rule_text: score.scoring_rule_text ?? null,
    suggested_score: score.suggested_score ?? null,
    final_score: score.final_score ?? null,
    final_score_source: score.final_score_source,
    note: score.note ?? null
  };
}

function buildCopilotSceneProjectScope(project) {
  return {
    project_id: project.project_id,
    display_name: project.display_name,
    district: project.district ?? null,
    metro_commute_minutes: project.metro_commute_minutes ?? null,
    finish_date: project.finish_date ?? null,
    finish_year: project.finish_year ?? null,
    price_total_text: project.price_total_text ?? null,
    longitude_gcj02: project.longitude_gcj02 ?? null,
    latitude_gcj02: project.latitude_gcj02 ?? null
  };
}

function buildCopilotSceneScope(scene) {
  if (!scene || typeof scene !== "object") {
    return null;
  }

  const sceneId = String(scene.scene_id || "").trim();
  const sceneName = String(scene.name || "").trim();
  if (!sceneId || !sceneName) {
    return null;
  }

  return {
    scene_id: sceneId,
    name: sceneName,
    member_count: Number(scene.member_count) || 0,
    notes:
      scene.notes && typeof scene.notes === "object"
        ? {
            scene_note:
              scene.notes.scene_note === undefined ? null : scene.notes.scene_note ?? null
          }
        : {},
    dimensions: Array.isArray(scene.dimensions)
      ? scene.dimensions.slice(0, 12).map((dimension) => ({
          dimension_id: dimension.dimension_id,
          dimension_key: dimension.dimension_key,
          label: dimension.label,
          dimension_kind: dimension.dimension_kind,
          score_scope: dimension.score_scope,
          sort_order: dimension.sort_order,
          weight_percent: dimension.weight_percent
        }))
      : [],
    ranking: Array.isArray(scene.ranking)
      ? scene.ranking.slice(0, 8).map((item) => ({
          rank: item.rank,
          floorplan_id: item.floorplan_id,
          project_id: item.project_id,
          project_display_name: item.project_display_name,
          floorplan_display_name: item.floorplan_display_name,
          layout_structure: item.layout_structure,
          weighted_total: item.weighted_total
        }))
      : [],
    members: Array.isArray(scene.members)
      ? scene.members.slice(0, 24).map((member) => ({
          floorplan_id: member.floorplan_id,
          project_id: member.project_id,
          project_display_name: member.project_display_name,
          floorplan_display_name: member.floorplan_display_name,
          layout_structure: member.layout_structure,
          layout_area_sqm: member.layout_area_sqm,
          price_total_effective_text: member.price_total_effective_text,
          decision_tag: member.decision_tag ?? null,
          metro_commute_minutes: member.metro_commute_minutes ?? null,
          rank: member.rank,
          weighted_total: member.weighted_total,
          scores: Array.isArray(member.scores)
            ? member.scores.slice(0, 16).map(buildCopilotSceneScoreScope)
            : []
        }))
      : [],
    candidate_project_ids: Array.isArray(scene.candidate_projects)
      ? scene.candidate_projects
          .slice(0, 200)
          .map((project) => String(project?.project_id || "").trim())
          .filter(Boolean)
      : [],
    candidate_projects: Array.isArray(scene.candidate_projects)
      ? scene.candidate_projects.slice(0, 40).map(buildCopilotSceneProjectScope)
      : []
  };
}

function isMobileViewportWidth() {
  if (typeof window === "undefined") {
    return false;
  }

  return window.innerWidth <= MOBILE_VIEWPORT_MAX_WIDTH;
}

export function ProjectMapDemoApp({
  acquireEditLeaseMutation = defaultWorkbenchApi.acquireEditLease,
  addDecisionSceneMembersMutation = defaultWorkbenchApi.addDecisionSceneMembers,
  copyDecisionSceneMutation = defaultWorkbenchApi.copyDecisionScene,
  createDecisionSceneMutation = defaultWorkbenchApi.createDecisionScene,
  createProjectMutation = defaultWorkbenchApi.createProject,
  createProjectFloorplanMutation = defaultWorkbenchApi.createProjectFloorplan,
  createProjectFloorplanNoteMutation = defaultWorkbenchApi.createProjectFloorplanNote,
  createProjectNoteMutation = defaultWorkbenchApi.createProjectNote,
  deleteDecisionSceneMutation = defaultWorkbenchApi.deleteDecisionScene,
  exportDecisionSceneMutation = defaultWorkbenchApi.exportDecisionScene,
  deleteProjectFloorplanImageMutation = defaultWorkbenchApi.deleteProjectFloorplanImage,
  deleteProjectFloorplanMutation = defaultWorkbenchApi.deleteProjectFloorplan,
  deleteProjectFloorplanNoteMutation = defaultWorkbenchApi.deleteProjectFloorplanNote,
  deleteProjectFloorplanPhotoMutation = defaultWorkbenchApi.deleteProjectFloorplanPhoto,
  deleteProjectNoteMutation = defaultWorkbenchApi.deleteProjectNote,
  loadDecisionSceneDeleteSummary = defaultWorkbenchApi.fetchDecisionSceneDeleteSummary,
  loadDecisionSceneDetail = defaultWorkbenchApi.fetchDecisionSceneDetail,
  loadDecisionSceneList = defaultWorkbenchApi.fetchDecisionSceneList,
  loadEditLeaseStatus = defaultWorkbenchApi.fetchEditLeaseStatus,
  loadProjectDetail = defaultWorkbenchApi.fetchProjectDetail,
  loadProjectEditContext = defaultWorkbenchApi.fetchProjectEditContext,
  loadProjectList = defaultWorkbenchApi.fetchProjectList,
  mapControllerFactory = initializeProjectMap,
  sceneMapControllerFactory = initializeDecisionSceneMap,
  releaseEditLeaseMutation = defaultWorkbenchApi.releaseEditLease,
  removeDecisionSceneMembersMutation = defaultWorkbenchApi.removeDecisionSceneMembers,
  renameDecisionSceneMutation = defaultWorkbenchApi.renameDecisionScene,
  saveProjectBuildingSalesEditSessionMutation =
    defaultWorkbenchApi.saveProjectBuildingSalesEditSession,
  saveProjectEditSessionMutation = defaultWorkbenchApi.saveProjectEditSession,
  saveProjectFloorplanEditSessionMutation =
    defaultWorkbenchApi.saveProjectFloorplanEditSession,
  sdkEnv = import.meta.env,
  renewEditLeaseMutation = defaultWorkbenchApi.renewEditLease,
  updateDecisionSceneNotesMutation = defaultWorkbenchApi.updateDecisionSceneNotes,
  updateDecisionSceneScoreMutation = defaultWorkbenchApi.updateDecisionSceneScore,
  updateDecisionSceneWeightsMutation = defaultWorkbenchApi.updateDecisionSceneWeights,
  updateProjectFloorplanDecisionTagMutation =
    defaultWorkbenchApi.updateProjectFloorplanDecisionTag,
  updateProjectFloorplanMutation = defaultWorkbenchApi.updateProjectFloorplan,
  updateProjectFloorplanNoteMutation = defaultWorkbenchApi.updateProjectFloorplanNote,
  updateProjectNoteMutation = defaultWorkbenchApi.updateProjectNote,
  uploadProjectFloorplanImageMutation = defaultWorkbenchApi.uploadProjectFloorplanImage,
  uploadProjectFloorplanPhotoMutation = defaultWorkbenchApi.uploadProjectFloorplanPhoto
}) {
  const stableSdkEnv = useMemo(
    () => ({
      VITE_AMAP_KEY: sdkEnv?.VITE_AMAP_KEY,
      VITE_AMAP_POI_SEARCH_CITY: sdkEnv?.VITE_AMAP_POI_SEARCH_CITY,
      VITE_AMAP_POI_SEARCH_CITY_LIMIT: sdkEnv?.VITE_AMAP_POI_SEARCH_CITY_LIMIT,
      VITE_AMAP_SECURITY_JS_CODE: sdkEnv?.VITE_AMAP_SECURITY_JS_CODE,
      VITE_API_BASE_URL: sdkEnv?.VITE_API_BASE_URL
    }),
    [
      sdkEnv?.VITE_AMAP_KEY,
      sdkEnv?.VITE_AMAP_POI_SEARCH_CITY,
      sdkEnv?.VITE_AMAP_POI_SEARCH_CITY_LIMIT,
      sdkEnv?.VITE_AMAP_SECURITY_JS_CODE,
      sdkEnv?.VITE_API_BASE_URL
    ]
  );
  const stableCopilotEnv = useMemo(
    () => ({
      ...stableSdkEnv,
      VITE_COPILOT_ENABLED: sdkEnv?.VITE_COPILOT_ENABLED
    }),
    [sdkEnv?.VITE_COPILOT_ENABLED, stableSdkEnv]
  );
  const copilotEnabled = isEnabledFlag(stableCopilotEnv.VITE_COPILOT_ENABLED);
  const poiSearchConfig = useMemo(
    () => readAmapPoiSearchConfig(stableSdkEnv),
    [stableSdkEnv]
  );
  const poiSearchScopeLabel = useMemo(
    () => resolvePoiSearchScopeLabel(poiSearchConfig.city),
    [poiSearchConfig.city]
  );
  const mapControllerRef = useRef(null);
  const handleMapControllerReady = useCallback((controller) => {
    mapControllerRef.current = controller;
  }, []);
  const handleCopilotMapAction = useCallback((payload) => {
    const controller = mapControllerRef.current;
    if (!controller?.setCopilotOverlays || !controller?.clearCopilotOverlays) {
      return;
    }

    const points = Array.isArray(payload?.points) ? payload.points : [];
    const route = payload?.route ?? null;

    if (points.length === 0 && !route) {
      controller.clearCopilotOverlays();
      return;
    }

    void controller.setCopilotOverlays(payload);
  }, []);
  const clearCopilotMapOverlays = useCallback(() => {
    mapControllerRef.current?.clearCopilotOverlays?.();
  }, []);
  const lastCopilotActionVersionRef = useRef(null);
  const initialWorkbenchSessionStateRef = useRef(null);
  if (initialWorkbenchSessionStateRef.current === null) {
    initialWorkbenchSessionStateRef.current = readWorkbenchSessionState();
  }
  const initialWorkbenchSessionState = initialWorkbenchSessionStateRef.current;
  const [activeWorkspace, setActiveWorkspace] = useState(
    () => initialWorkbenchSessionState?.activeWorkspace || "browse"
  );
  const [activeSceneId, setActiveSceneId] = useState(
    () => initialWorkbenchSessionState?.activeSceneId || null
  );
  const [activeDecisionScene, setActiveDecisionScene] = useState(null);
  const [sceneToolbarState, setSceneToolbarState] = useState(null);
  const [copilotSceneSyncState, setCopilotSceneSyncState] = useState(null);
  const [filters, setFilters] = useState(
    () => initialWorkbenchSessionState?.filters || DEFAULT_PROJECT_FILTERS
  );
  const [mapLabelFields, setMapLabelFields] = useState(DEFAULT_MAP_LABEL_FIELDS);
  const [showDistrictBoundary, setShowDistrictBoundary] = useState(true);
  const [showProjectBuildings, setShowProjectBuildings] = useState(
    () => initialWorkbenchSessionState?.showProjectBuildings ?? true
  );
  const [showProjectBoundary, setShowProjectBoundary] = useState(true);
  const [desktopEditMode, setDesktopEditMode] = useState(false);
  const [projectLoadResult, setProjectLoadResult] = useState({
    error: null,
    loading: true,
    projects: []
  });
  const [detailLoadState, setDetailLoadState] = useState({
    error: null,
    loading: false
  });
  const [projectCreateState, setProjectCreateState] = useState({
    error: null,
    loading: false
  });
  const [localProjectDraft, setLocalProjectDraft] = useState(null);
  const [floorplanMutationState, setFloorplanMutationState] = useState({
    error: null,
    loading: false
  });
  const handleLeaseMutationError = useCallback((scope, error) => {
    const nextError = asError(error);
    if (isProjectEditScope(scope)) {
      setProjectEditMutationState({
        error: nextError,
        loading: false
      });
      return;
    }

    if (isBuildingSalesEditScope(scope)) {
      setBuildingSalesEditorState((current) => ({
        ...current,
        error: nextError,
        loading: false
      }));
      return;
    }

    setFloorplanMutationState({
      error: nextError,
      loading: false
    });
  }, []);
  const [mapViewport, setMapViewport] = useState(
    () => initialWorkbenchSessionState?.mapViewport || null
  );
  const [poiSearchState, setPoiSearchState] = useState(() =>
    buildRestoredPoiSearchState(initialWorkbenchSessionState)
  );
  const [projectEditFocusKey, setProjectEditFocusKey] = useState(null);
  const [projectDetailFocusKey, setProjectDetailFocusKey] = useState(null);
  const [selectedProjectId, setSelectedProjectId] = useState(null);
  const [selectedBuildingId, setSelectedBuildingId] = useState(null);
  const [floorplanOpenRequest, setFloorplanOpenRequest] = useState(null);
  const [desktopResultsCollapsed, setDesktopResultsCollapsed] = useState(false);
  const [isMobileViewport, setIsMobileViewport] = useState(isMobileViewportWidth);
  const [mobileViewportHeight, setMobileViewportHeight] = useState(() =>
    readMobileViewportHeight()
  );
  const [mobileSafeAreaBottom, setMobileSafeAreaBottom] = useState(() =>
    readMobileSafeAreaBottom()
  );
  const [mobileSheetMode, setMobileSheetMode] = useState(
    () => initialWorkbenchSessionState?.mobileSheetMode || "results"
  );
  const [mobileSheetHeight, setMobileSheetHeight] = useState(null);
  const [mobileCollapsedMeasuredHeight, setMobileCollapsedMeasuredHeight] = useState(null);
  const [copilotMode, setCopilotMode] = useState("closed");
  const [copilotUiActionError, setCopilotUiActionError] = useState(null);
  const projectEditMode = desktopEditMode;
  const setProjectEditMode = setDesktopEditMode;
  const selectedProjectIdRef = useRef(selectedProjectId);
  const projectEditModeRef = useRef(projectEditMode);
  const [mapError, setMapError] = useState(null);
  const handleLeaseLost = useCallback((scope, error) => {
    handleLeaseMutationError(scope, error);
    if (isProjectEditScope(scope)) {
      setProjectEditMode(false);
      return;
    }
    if (isBuildingSalesEditScope(scope)) {
      setBuildingSalesEditorState({
        draftStatusByRoomId: {},
        enabled: false,
        error,
        loading: false
      });
    }
  }, [handleLeaseMutationError]);

  useEffect(() => {
    selectedProjectIdRef.current = selectedProjectId;
  }, [selectedProjectId]);

  useEffect(() => {
    projectEditModeRef.current = projectEditMode;
  }, [projectEditMode]);

  useEffect(() => {
    if (activeWorkspace === "scene" && activeSceneId) {
      return;
    }
    setActiveDecisionScene(null);
  }, [activeSceneId, activeWorkspace]);

  useEffect(() => {
    if (activeWorkspace === "scene") {
      return;
    }
    setSceneToolbarState(null);
  }, [activeWorkspace]);

  const {
    acquireLeaseForScope,
    activeEditScope,
    activeEditScopeRef,
    editLeaseState,
    editLeaseStateRef,
    releaseActiveLease,
    renewLeaseForScope
  } = useEditLeaseController({
    acquireEditLeaseMutation,
    env: stableSdkEnv,
    onLeaseLost: handleLeaseLost,
    onMutationError: handleLeaseMutationError,
    releaseEditLeaseMutation,
    renewEditLeaseMutation,
    selectedProjectId
  });
  const {
    applyProjectDetailPayload,
    getProjectDetail,
    hasProjectDetail,
    projectDetailsById,
    refreshProjectDetailById,
    removeProjectDetailCacheEntry,
    resolveFloorplanExpectedRevision,
    resolveProjectExpectedRevision,
    updateProjectDetail
  } = useProjectDetailCache({
    env: stableSdkEnv,
    loadProjectDetail
  });
  const mobileSheetCollapsedMeasureRef = useRef(null);

  const handleMapViewportChange = useCallback((nextViewport) => {
    setMapViewport((current) =>
      mapViewportsEqual(current, nextViewport) ? current : nextViewport
    );
  }, []);

  const buildProtectedProjectMutationOptions = useCallback((projectId) => ({
    env: stableSdkEnv,
    expectedRevision: resolveProjectExpectedRevision(projectId),
    leaseToken: editLeaseStateRef.current.leaseToken
  }), [resolveProjectExpectedRevision, stableSdkEnv]);

  const buildProtectedFloorplanMutationOptions = useCallback(
    (projectId, floorplanId) => ({
      env: stableSdkEnv,
      expectedRevision: resolveFloorplanExpectedRevision(projectId, floorplanId),
      leaseToken: editLeaseStateRef.current.leaseToken
    }),
    [resolveFloorplanExpectedRevision, stableSdkEnv]
  );

  const requestProjectEditFocus = useCallback(() => {
    setProjectEditFocusKey((current) =>
      typeof current === "number" ? current + 1 : 1
    );
  }, []);

  const requestProjectDetailFocus = useCallback(() => {
    setProjectDetailFocusKey((current) =>
      typeof current === "number" ? current + 1 : 1
    );
  }, []);

  const clearLocalProjectDraft = useCallback(() => {
    setLocalProjectDraft(null);
  }, []);

  const projects = projectLoadResult.projects;
  const isPoiSearchActive = Boolean(poiSearchState.activeQuery);
  const mergedProjects = useMemo(
    () =>
      projects.map((project) =>
        mergeProjectSummaryFromDetail(project, projectDetailsById[project.project_id])
      ),
    [projectDetailsById, projects]
  );
  const filteredProjects = useMemo(
    () => applyProjectFilters(mergedProjects, filters),
    [filters, mergedProjects]
  );
  const browseCandidateProjectIds = useMemo(
    () => [...new Set(filteredProjects.map((project) => project.project_id))],
    [filteredProjects]
  );
  const filteredResultProjects = filteredProjects;
  const localProjectDraftId = localProjectDraft?.project?.project_id ?? null;
  const selectedProjectIsLocalDraft =
    Boolean(selectedProjectId) && selectedProjectId === localProjectDraftId;
  const selectedProjectSummary =
    mergedProjects.find((project) => project.project_id === selectedProjectId) ?? null;
  const selectedProject =
    selectedProjectIsLocalDraft
      ? localProjectDraft?.project ?? null
      : (selectedProjectId && projectDetailsById[selectedProjectId]) ??
        selectedProjectSummary ??
        null;
  const {
    applyProjectEditContext,
    beginProjectEditDraftSession,
    clearProjectEditMutationError,
    clearProjectEditSessionState,
    handleEnterDesktopEditMode: handleEnterDesktopEditModeFromSession,
    handleUndoProjectEdit,
    persistProjectEditSession,
    projectEditContext,
    projectEditDraft,
    projectEditLoadState,
    projectEditMutationState,
    setProjectEditMutationState,
    updateProjectEditDraft
  } = useProjectEditSession({
    buildDraftPoint,
    buildProjectEditDraft,
    buildProjectEditSessionPayload,
    buildProjectLoadResult,
    clearLocalProjectDraft,
    createProjectMutation,
    createProtectionOptions: (projectId) => buildProtectedProjectMutationOptions(projectId),
    createProjectSaveOptions: () => ({
      env: stableSdkEnv,
      expectedRevision: 0,
      leaseToken: editLeaseStateRef.current.leaseToken
    }),
    getProjectDetail,
    inferDistrictBoundaryNameByPoint,
    isLocalProjectDraftId,
    localProjectDraft,
    loadProjectEditContext,
    loadProjectList,
    mergeEditContextIntoProject,
    projectEditDraftsEqual,
    projectEditMode,
    removeProjectDetailCacheEntry,
    saveProjectEditSessionMutation,
    selectedProject,
    selectedProjectId,
    setProjectEditMode,
    setProjectLoadResult,
    setSelectedProjectId,
    stableSdkEnv,
    updateProjectDetail
  });

  const projectEditDraftRef = useRef(projectEditDraft);
  const projectEditLoadStateRef = useRef(projectEditLoadState);

  useEffect(() => {
    projectEditDraftRef.current = projectEditDraft;
  }, [projectEditDraft]);

  useEffect(() => {
    projectEditLoadStateRef.current = projectEditLoadState;
  }, [projectEditLoadState]);

  const waitForProjectEditDraftReady = useCallback(
    async (projectId, { timeoutMs = 5000 } = {}) => {
      const normalizedProjectId = String(projectId || "").trim();
      if (!normalizedProjectId) {
        throw new Error("缺少 project_id，无法等待草稿加载。");
      }

      const startedAt = Date.now();
      // eslint-disable-next-line no-constant-condition
      while (true) {
        if (
          selectedProjectIdRef.current === normalizedProjectId &&
          projectEditModeRef.current &&
          projectEditDraftRef.current
        ) {
          return projectEditDraftRef.current;
        }

        const loadState = projectEditLoadStateRef.current;
        if (
          selectedProjectIdRef.current === normalizedProjectId &&
          loadState?.error instanceof Error
        ) {
          throw loadState.error;
        }

        if (Date.now() - startedAt > timeoutMs) {
          throw new Error("等待项目编辑草稿加载超时，请稍后重试。");
        }

        await new Promise((resolve) => setTimeout(resolve, 50));
      }
    },
    []
  );
  const selectedProjectEditContext =
    selectedProjectIsLocalDraft
      ? localProjectDraft?.editContext?.project_id === selectedProjectId
        ? localProjectDraft.editContext
        : null
      : projectEditContext?.project_id === selectedProjectId
        ? projectEditContext
        : null;
  const hasLoadedSelectedProjectDetail = Boolean(
    !selectedProjectIsLocalDraft &&
      selectedProjectId &&
      projectDetailsById[selectedProjectId]
  );
  const selectedProjectBuildings = useMemo(
    () => getProjectBuildingsWithSales(selectedProject),
    [selectedProject]
  );
  const syncDecisionSceneWorkspace = useCallback(
    ({ open = false, scene = null, sceneId = null } = {}) => {
      const resolvedSceneId =
        String(scene?.scene_id || sceneId || "").trim() || null;

      if (open) {
        setActiveWorkspace("scene");
        setActiveSceneId(resolvedSceneId);
      }

      if (scene && resolvedSceneId && (open || resolvedSceneId === activeSceneId)) {
        setActiveDecisionScene(scene);
      }

      setCopilotSceneSyncState((current) => ({
        scene,
        sceneId: resolvedSceneId,
        version: (current?.version || 0) + 1
      }));
    },
    [activeSceneId]
  );
  const currentCopilotSceneScope = useMemo(() => {
    if (activeWorkspace !== "scene" || !activeSceneId) {
      return null;
    }
    if (activeDecisionScene?.scene_id !== activeSceneId) {
      return null;
    }
    return buildCopilotSceneScope(activeDecisionScene);
  }, [activeDecisionScene, activeSceneId, activeWorkspace]);
  const currentCopilotScopeLabel = currentCopilotSceneScope
    ? `当前作用域：${currentCopilotSceneScope.name}`
    : null;
  const currentCopilotRunForwardedProps = useMemo(
    () => (currentCopilotSceneScope ? { scene_scope: currentCopilotSceneScope } : {}),
    [currentCopilotSceneScope]
  );
  const selectedProjectBuildingRoomsById = useMemo(() => {
    const index = new Map();
    selectedProjectBuildings.forEach((building) => {
      (Array.isArray(building?.rooms) ? building.rooms : []).forEach((room) => {
        const buildingRoomId = String(room?.building_room_id || "").trim();
        if (buildingRoomId) {
          index.set(buildingRoomId, room);
        }
      });
    });
    return index;
  }, [selectedProjectBuildings]);
  const totalSummary = useMemo(() => summarizeProjectDataset(projects), [projects]);
  const filterOptions = useMemo(
    () => buildProjectFilterOptions(projects),
    [projects]
  );
  const activeFilterChips = useMemo(
    () => buildActiveFilterChips(filters),
    [filters]
  );
  const loadProjectDetailById = useCallback(
    async (projectId) => {
      if (!projectId) {
        return null;
      }

      if (hasProjectDetail(projectId)) {
        return getProjectDetail(projectId);
      }

      return refreshProjectDetailById(projectId);
    },
    [getProjectDetail, hasProjectDetail, refreshProjectDetailById]
  );
  const {
    buildingSalesEditorState,
    clearBuildingSalesEditorError,
    handleEnterBuildingSalesEditMode,
    handleExitBuildingSalesEditMode,
    handleSaveBuildingSalesEditSession,
    handleToggleBuildingSalesRoomStatus,
    resetBuildingSalesEditorState,
    setBuildingSalesEditorState
  } = useBuildingSalesController({
    acquireLeaseForScope,
    activeEditScope,
    activeEditScopeRef,
    applyProjectDetailPayload,
    buildProtectedProjectMutationOptions,
    editLeaseState,
    editLeaseStateRef,
    releaseActiveLease,
    saveProjectBuildingSalesEditSessionMutation,
    selectedBuildingId,
    selectedProjectBuildingRoomsById,
    selectedProjectId
  });
  const activeDistrictBoundary =
    showDistrictBoundary && filters.district !== "all" ? filters.district : null;
  const mobileSheet = useMobileSheetController({
    enabled: isMobileViewport,
    height: mobileSheetHeight,
    measuredCollapsedHeight: mobileCollapsedMeasuredHeight,
    onHeightChange: setMobileSheetHeight,
    safeAreaBottom: mobileSafeAreaBottom,
    viewportHeight: mobileViewportHeight
  });
  const mobileSheetHeights = mobileSheet.heights;
  const mobileSheetCurrentHeight = mobileSheet.currentHeight;
  const mobileSheetSnapState = mobileSheet.snapState;
  const { suppressRestoredSelectionMapFocus } = useWorkbenchSessionRestore({
    activeSceneId,
    activeWorkspace,
    filters,
    hasLoadedSelectedProjectDetail,
    initialWorkbenchSessionState,
    isLocalProjectDraftId,
    isMobileViewport,
    mapViewport,
    mobileSheetHeights,
    mobileSheetMode,
    poiSearchState,
    projectEditMode,
    projectLoadResultLoading: projectLoadResult.loading,
    projects,
    renewLeaseForScope,
    selectedBuildingId,
    selectedProjectBuildings,
    selectedProjectId,
    selectedProjectIsLocalDraft,
    setMobileSheetHeight,
    setMobileSheetMode,
    setProjectEditMode,
    setSelectedBuildingId,
    setSelectedProjectId,
    showProjectBuildings
  });

  const projectEditorCapabilities = useMemo(
    () => buildProjectEditorCapabilities({ isMobileViewport }),
    [isMobileViewport]
  );
  const floorplanEditorCapabilities = useMemo(
    () => buildFloorplanEditorCapabilities(),
    []
  );
  const renderMobileSheetTabs = () => (
    <div
      className="mobile-sheet__tabs"
      role="tablist"
      aria-label="手机工作台模式"
    >
      <button
        aria-selected={mobileSheetMode === "results"}
        className="mobile-sheet__tab"
        onClick={() => {
          setMobileSheetMode("results");
        }}
        role="tab"
        type="button"
      >
        结果
      </button>
      <button
        aria-selected={mobileSheetMode === "detail"}
        className="mobile-sheet__tab"
        disabled={!selectedProject}
        onClick={() => {
          if (selectedProject) {
            setMobileSheetMode("detail");
            setMobileSheetHeight((current) =>
              clampMobileSheetHeight(
                Math.max(current ?? 0, mobileSheetHeights.medium),
                mobileSheetHeights
              )
            );
          }
        }}
        role="tab"
        type="button"
      >
        详情
      </button>
      {copilotEnabled ? (
        <button
          aria-selected={false}
          className="mobile-sheet__tab mobile-sheet__tab--copilot"
          onClick={() => {
            setCopilotMode("full");
          }}
          role="tab"
          type="button"
        >
          Copilot
        </button>
      ) : null}
    </div>
  );
  const renderMobileSearchBar = () => (
    <form
      className="mobile-sheet__search"
      onSubmit={(event) => {
        event.preventDefault();
        handleSearchQuerySubmit();
      }}
    >
      <label className="mobile-sheet__search-field">
        <span className="mobile-sheet__search-icon" aria-hidden="true">
          <svg viewBox="0 0 20 20" fill="none">
            <circle cx="8.5" cy="8.5" r="4.75" stroke="currentColor" strokeWidth="1.6" />
            <path
              d="M12.2 12.2L16 16"
              stroke="currentColor"
              strokeLinecap="round"
              strokeWidth="1.6"
            />
          </svg>
        </span>
        <input
          aria-label="搜索项目或地图"
          name="searchQuery"
          onChange={handleSearchQueryChange}
          placeholder="搜索项目 / 地址 / 开发商，查地图 POI"
          type="search"
          value={filters.searchQuery}
        />
        {String(filters.searchQuery || "").length > 0 ? (
          <button
            aria-label="清空搜索"
            className="mobile-sheet__search-clear"
            onClick={handleClearSearchQuery}
            type="button"
          >
            ×
          </button>
        ) : null}
      </label>
      <button className="mobile-sheet__search-submit" type="submit">
        搜索
      </button>
    </form>
  );
  const renderCollapsedMobileSheetFooter = () => (
    <>
      <MapLabelFieldBar
        labelFields={mapLabelFields}
        onToggleProjectBuilding={() => {
          setShowProjectBuildings((current) => !current);
        }}
        onToggleDistrictBoundary={() => {
          setShowDistrictBoundary((current) => !current);
        }}
        onToggleProjectBoundary={() => {
          setShowProjectBoundary((current) => !current);
        }}
        onToggleField={(fieldKey) => {
          setMapLabelFields((current) => toggleMapLabelField(current, fieldKey));
        }}
        showProjectBuilding={showProjectBuildings}
        showDistrictBoundary={showDistrictBoundary}
        showProjectBoundary={showProjectBoundary}
        variant="compact"
      />
      {renderMobileSheetTabs()}
    </>
  );
  const renderWorkspaceSwitch = (className = "") => (
    <div
      aria-label="工作区切换"
      className={`workspace-switch${className ? ` ${className}` : ""}`}
      role="tablist"
    >
      <button
        aria-selected={activeWorkspace === "browse"}
        className="workspace-switch__button"
        onClick={() => {
          setActiveWorkspace("browse");
        }}
        role="tab"
        type="button"
      >
        项目
      </button>
      <button
        aria-selected={activeWorkspace === "scene"}
        className="workspace-switch__button"
        onClick={() => {
          setActiveWorkspace("scene");
        }}
        role="tab"
        type="button"
      >
        决策
      </button>
    </div>
  );
  const sdkConfigError = useMemo(() => {
    try {
      readAmapSdkConfig(stableSdkEnv);
      return null;
    } catch (error) {
      return asError(error);
    }
  }, [stableSdkEnv]);

  const apiConfigError = useMemo(() => {
    try {
      readProjectApiConfig(stableSdkEnv);
      return null;
    } catch (error) {
      return asError(error);
    }
  }, [stableSdkEnv]);

  const patchFloorplanIntoProjectDetail = useCallback((projectId, floorplanPayload) => {
    if (!projectId) {
      return null;
    }

    const currentDetail = getProjectDetail(projectId);
    const nextDetail = mergeFloorplanIntoProjectDetail(currentDetail, floorplanPayload);
    if (!nextDetail) {
      return null;
    }

    return applyProjectDetailPayload(nextDetail);
  }, [applyProjectDetailPayload, getProjectDetail]);

  const applyReturnedFloorplanMutationResult = useCallback(
    (projectId, mutationResult) => patchFloorplanIntoProjectDetail(projectId, mutationResult),
    [patchFloorplanIntoProjectDetail]
  );
  const applyReturnedFloorplanDecisionTagMutationResult = useCallback(
    (projectId, floorplanId, mutationResult) =>
      updateProjectDetail(projectId, (currentDetail) =>
        mergeFloorplanDecisionTagIntoProjectDetail(
          currentDetail,
          floorplanId,
          mutationResult
        )
      ),
    [updateProjectDetail]
  );

  const runProjectDetailMutation = useCallback(async (operation) => {
    if (!selectedProjectId) {
      return null;
    }

    setProjectEditMutationState({
      error: null,
      loading: true
    });

    try {
      const mutationResult = await operation(selectedProjectId);
      const nextDetail =
        mutationResult?.project_id
          ? applyProjectDetailPayload(mutationResult)
          : await refreshProjectDetailById(selectedProjectId);
      setProjectEditMutationState({
        error: null,
        loading: false
      });
      return nextDetail ?? mutationResult ?? null;
    } catch (error) {
      const nextError = asError(error);
      setProjectEditMutationState({
        error: nextError,
        loading: false
      });
      throw nextError;
    }
  }, [applyProjectDetailPayload, refreshProjectDetailById, selectedProjectId]);

  useEffect(() => {
    let cancelled = false;

    if (apiConfigError) {
      setProjectLoadResult({
        error: apiConfigError,
        loading: false,
        projects: []
      });
      return undefined;
    }

    setProjectLoadResult((current) => ({
      ...current,
      error: null,
      loading: true
    }));

    loadProjectList({ env: stableSdkEnv })
      .then((projectItems) => {
        if (cancelled) {
          return;
        }

        const nextResult = buildProjectLoadResult(projectItems);
        setProjectLoadResult({
          ...nextResult,
          loading: false
        });
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }

        setProjectLoadResult({
          error: asError(error),
          loading: false,
          projects: []
        });
      });

    return () => {
      cancelled = true;
    };
  }, [apiConfigError, loadProjectList, stableSdkEnv]);

  useEffect(() => {
    if (!selectedProjectId || isLocalProjectDraftId(selectedProjectId)) {
      setDetailLoadState({
        error: null,
        loading: false
      });
      return undefined;
    }

    const hasCachedDetail = hasProjectDetail(selectedProjectId);
    let cancelled = false;

    setDetailLoadState({
      error: null,
      loading: !hasCachedDetail
    });

    refreshProjectDetailById(selectedProjectId)
      .then(() => {
        if (cancelled) {
          return;
        }
        setDetailLoadState({
          error: null,
          loading: false
        });
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }

        setDetailLoadState({
          error: hasCachedDetail ? null : asError(error),
          loading: false
        });
      });

    return () => {
      cancelled = true;
    };
  }, [hasProjectDetail, refreshProjectDetailById, selectedProjectId]);

  useEffect(() => {
    const handleResize = () => {
      setIsMobileViewport(isMobileViewportWidth());
      setMobileViewportHeight(readMobileViewportHeight());
      setMobileSafeAreaBottom(readMobileSafeAreaBottom());
    };

    handleResize();
    window.addEventListener("resize", handleResize);
    window.visualViewport?.addEventListener("resize", handleResize);
    window.visualViewport?.addEventListener("scroll", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      window.visualViewport?.removeEventListener("resize", handleResize);
      window.visualViewport?.removeEventListener("scroll", handleResize);
    };
  }, []);

  useEffect(() => {
    if (!isMobileViewport) {
      setMobileSheetMode("results");
      setMobileSheetHeight(null);
      setMobileCollapsedMeasuredHeight(null);
      return;
    }

    setMobileSheetHeight((current) =>
      clampMobileSheetHeight(current ?? mobileSheetHeights.medium, mobileSheetHeights)
    );

    if (!selectedProjectId) {
      setMobileSheetMode("results");
      return;
    }

    if (mobileSheetMode !== "results") {
      setMobileSheetMode("detail");
    }
  }, [isMobileViewport, mobileSheetHeights, mobileSheetMode, selectedProjectId]);

  useEffect(() => {
    if (!isMobileViewport) {
      return undefined;
    }

    const measureNode = mobileSheetCollapsedMeasureRef.current;
    if (!measureNode) {
      return undefined;
    }

    const updateMeasuredHeight = () => {
      const nextHeight = Math.ceil(
        measureNode.getBoundingClientRect?.().height || measureNode.offsetHeight || 0
      );

      setMobileCollapsedMeasuredHeight((current) => {
        if (nextHeight <= 0 || current === nextHeight) {
          return current;
        }

        return nextHeight;
      });
    };

    updateMeasuredHeight();

    let resizeObserver = null;
    if (typeof ResizeObserver === "function") {
      resizeObserver = new ResizeObserver(() => {
        updateMeasuredHeight();
      });
      resizeObserver.observe(measureNode);
    }

    window.addEventListener("resize", updateMeasuredHeight);
    window.visualViewport?.addEventListener("resize", updateMeasuredHeight);

    return () => {
      resizeObserver?.disconnect();
      window.removeEventListener("resize", updateMeasuredHeight);
      window.visualViewport?.removeEventListener("resize", updateMeasuredHeight);
    };
  }, [
    isMobileViewport,
    mapLabelFields.join("|"),
    showDistrictBoundary,
    showProjectBuildings,
    showProjectBoundary
  ]);

  useEffect(() => {
    if (!isMobileViewport) {
      return;
    }

    setDesktopEditMode(false);
    clearProjectEditSessionState();
    setFloorplanMutationState({
      error: null,
      loading: false
    });
  }, [clearProjectEditSessionState, isMobileViewport]);

  useEffect(() => {
    if (
      !selectedProjectId ||
      selectedProjectIsLocalDraft ||
      isPoiSearchActive ||
      String(filters.searchQuery || "").trim()
    ) {
      return;
    }

    const stillVisible = filteredProjects.some(
      (project) => project.project_id === selectedProjectId
    );

    if (!stillVisible) {
      setSelectedProjectId(null);
    }
  }, [
    filteredProjects,
    filters.searchQuery,
    isPoiSearchActive,
    selectedProjectId,
    selectedProjectIsLocalDraft
  ]);

  useEffect(() => {
    if (!selectedProjectId) {
      if (selectedBuildingId !== null) {
        setSelectedBuildingId(null);
      }
      return;
    }

    if (!selectedProjectIsLocalDraft && !hasLoadedSelectedProjectDetail) {
      return;
    }

    if (selectedProjectBuildings.length === 0) {
      if (selectedBuildingId !== null) {
        setSelectedBuildingId(null);
      }
      return;
    }

    if (selectedBuildingId === null) {
      return;
    }

    const buildingStillExists = selectedProjectBuildings.some(
      (building) => building.building_id === selectedBuildingId
    );
    if (!buildingStillExists) {
      setSelectedBuildingId(selectedProjectBuildings[0].building_id);
    }
  }, [
    hasLoadedSelectedProjectDetail,
    selectedBuildingId,
    selectedProjectBuildings,
    selectedProjectId,
    selectedProjectIsLocalDraft
  ]);

  const blockers = [
    projectLoadResult.error && {
      detail: projectLoadResult.error.message,
      tone: "danger",
      title: "项目数据读取失败"
    },
    apiConfigError && {
      detail: apiConfigError.message,
      tone: "warning",
      title: "项目 API 配置无效"
    },
    sdkConfigError && {
      detail: sdkConfigError.message,
      tone: "warning",
      title: "缺少高德官方配置"
    },
    mapError && {
      detail: mapError.message,
      tone: "danger",
      title: "高德官方 SDK 初始化失败"
    },
    copilotUiActionError && {
      detail: copilotUiActionError.detail,
      tone: "warning",
      title: copilotUiActionError.title
    },
    projectCreateState.error && {
      detail: projectCreateState.error.message,
      tone: "warning",
      title: "地图新建小区失败"
    }
  ].filter(Boolean);

  const initializationEnabled =
    projectLoadResult.loading === false &&
    projectLoadResult.error === null &&
    apiConfigError === null &&
    sdkConfigError === null;

  const blockedState = (() => {
    if (projectLoadResult.loading) {
      return {
        detail: "等待 /projects 返回项目点位后再初始化地图。",
        title: "正在加载项目数据"
      };
    }
    if (sdkConfigError) {
      return {
        detail:
          "先补齐 app/frontend/.env.local 中的高德 key 配置，再重新打开页面。",
        title: "等待高德官方配置"
      };
    }
    return {
      detail: "修复上方错误后，地图会在这里初始化。",
      title: "等待数据通过校验"
    };
  })();

  const handlePoiSearchResultsChange = useCallback((nextPoiSearchState) => {
    setPoiSearchState((current) => {
      if (
        current.requestKey !== nextPoiSearchState?.requestKey ||
        current.activeQuery !== nextPoiSearchState?.activeQuery
      ) {
        return current;
      }

      return {
        ...current,
        error: nextPoiSearchState?.error ?? null,
        loading: Boolean(nextPoiSearchState?.loading),
        results: Array.isArray(nextPoiSearchState?.results)
          ? nextPoiSearchState.results
          : [],
        selectedResultId: nextPoiSearchState?.selectedResultId || null
      };
    });
  }, []);

  const handleSelectPoiSearchResult = useCallback((result) => {
    setPoiSearchState((current) => {
      if (!current.activeQuery) {
        return current;
      }

      return {
        ...current,
        selectedResultId: result?.id || null
      };
    });
  }, []);

  const handleSearchQueryChange = useCallback((event) => {
    const nextQuery = event.target.value;
    const nextTrimmedQuery = nextQuery.trim();
    setFilters((current) => ({
      ...current,
      searchQuery: nextQuery
    }));

    setPoiSearchState((current) => {
      if (!current.activeQuery) {
        return current;
      }
      if (!nextTrimmedQuery || nextTrimmedQuery !== current.activeQuery) {
        return buildIdlePoiSearchState();
      }
      return current;
    });
  }, []);

  const handleClearSearchQuery = useCallback(() => {
    setFilters((current) => {
      if (!current.searchQuery) {
        return current;
      }

      return {
        ...current,
        searchQuery: ""
      };
    });
    setPoiSearchState(buildIdlePoiSearchState());
  }, []);

  const handleSearchQuerySubmit = useCallback(() => {
    if (isMobileViewport) {
      setMobileSheetMode("results");
    }

    const submittedQuery = String(filters.searchQuery || "").trim();
    if (!submittedQuery) {
      setPoiSearchState(buildIdlePoiSearchState());
      return;
    }

    setPoiSearchState((current) => ({
      activeQuery: submittedQuery,
      error: null,
      loading: true,
      requestKey: current.requestKey + 1,
      results: [],
      selectedResultId: null
    }));
  }, [filters.searchQuery, isMobileViewport]);

  const handleRequestCreateProject = useCallback(async (payload) => {
    if (isMobileViewport || projectEditMode || projectCreateState.loading) {
      return;
    }

    const longitude_gcj02 = Number(payload?.longitude_gcj02);
    const latitude_gcj02 = Number(payload?.latitude_gcj02);
    if (!Number.isFinite(longitude_gcj02) || !Number.isFinite(latitude_gcj02)) {
      return;
    }

    const districtHint =
      payload?.district ||
      inferDistrictBoundaryNameByPoint({
        longitude_gcj02,
        latitude_gcj02
      });

    const nextDraftId = createLocalProjectDraftId();
    const nextDraftProject = buildLocalProjectDraftDetail({
      district: districtHint,
      draftId: nextDraftId,
      point: {
        longitude_gcj02,
        latitude_gcj02
      }
    });
    const nextDraftEditContext = buildLocalProjectDraftEditContext(nextDraftProject);
    const acquired = await acquireLeaseForScope(EDIT_SCOPE_PROJECT, nextDraftId);
    if (!acquired) {
      return;
    }

    setLocalProjectDraft({
      editContext: nextDraftEditContext,
      project: nextDraftProject
    });
    beginProjectEditDraftSession(nextDraftEditContext);
    setDetailLoadState({
      error: null,
      loading: false
    });
    setProjectCreateState({
      error: null,
      loading: false
    });
    setFloorplanMutationState({
      error: null,
      loading: false
    });
    setSelectedProjectId(nextDraftId);
    setProjectEditMode(true);
  }, [
    acquireLeaseForScope,
    beginProjectEditDraftSession,
    isMobileViewport,
    projectEditMode,
    projectCreateState.loading
  ]);

  const handleSelectProject = (project) => {
    const nextProjectId = project.project_id;
    const switchingProject =
      Boolean(selectedProjectId) && selectedProjectId !== nextProjectId;
    const shouldDiscardPendingDraft =
      Boolean(localProjectDraftId) && localProjectDraftId !== nextProjectId;

    if (switchingProject && editLeaseStateRef.current.active) {
      setProjectEditMode(false);
      clearProjectEditSessionState();
      void releaseActiveLease();
    }

    if (shouldDiscardPendingDraft) {
      clearLocalProjectDraft();
    }

    setFloorplanMutationState({
      error: null,
      loading: false
    });
    resetBuildingSalesEditorState();
    setProjectCreateState((current) =>
      current.error
        ? {
            ...current,
            error: null
          }
        : current
    );

    setSelectedProjectId(nextProjectId);
    if (selectedProjectId !== nextProjectId) {
      setSelectedBuildingId(null);
      setFloorplanOpenRequest(null);
    }
    if (isMobileViewport) {
      setMobileSheetMode("detail");
      setMobileSheetHeight((current) =>
        clampMobileSheetHeight(
          Math.max(current ?? 0, mobileSheetHeights.medium),
          mobileSheetHeights
        )
      );
    }
  };

  const handleCopilotUiAction = useCallback(
    async (payload) =>
      applyCopilotUiActions(payload, {
        acquireLeaseForScope,
        activeSceneId,
        activeWorkspace,
        activeEditScopeRef,
        addDecisionSceneMembersMutation,
        applyReturnedFloorplanDecisionTagMutationResult,
        browseCandidateProjectIds,
        createDecisionSceneMutation,
        downloadMarkdown: triggerMarkdownDownload,
        editLeaseStateRef,
        env: stableSdkEnv,
        exportDecisionSceneMutation,
        handleEditDraftPointChange,
        handleSelectProject,
        isMobileViewport,
        lastCopilotActionVersionRef,
        loadDecisionSceneDetail,
        projectDetailsById,
        projects,
        requestProjectDetailFocus,
        removeDecisionSceneMembersMutation,
        selectedBuildingId,
        selectedProjectId,
        setActiveSceneId,
        setActiveWorkspace,
        setCopilotUiActionError,
        setFilters,
        setFloorplanOpenRequest,
        setMobileSheetMode,
        setPoiSearchState,
        setProjectEditMode,
        setSelectedBuildingId,
        syncSceneWorkspace: syncDecisionSceneWorkspace,
        updateDecisionSceneNotesMutation,
        updateDecisionSceneScoreMutation,
        updateDecisionSceneWeightsMutation,
        updateProjectFloorplanDecisionTagMutation,
        updateProjectEditDraft,
        waitForProjectEditDraftReady
      }),
    [
      acquireLeaseForScope,
      activeSceneId,
      activeWorkspace,
      activeEditScopeRef,
      addDecisionSceneMembersMutation,
      applyReturnedFloorplanDecisionTagMutationResult,
      browseCandidateProjectIds,
      createDecisionSceneMutation,
      editLeaseStateRef,
      exportDecisionSceneMutation,
      handleSelectProject,
      isMobileViewport,
      loadDecisionSceneDetail,
      projectDetailsById,
      projects,
      removeDecisionSceneMembersMutation,
      requestProjectDetailFocus,
      selectedBuildingId,
      selectedProjectId,
      syncDecisionSceneWorkspace,
      updateDecisionSceneNotesMutation,
      updateDecisionSceneScoreMutation,
      updateDecisionSceneWeightsMutation,
      updateProjectFloorplanDecisionTagMutation,
      updateProjectEditDraft,
      waitForProjectEditDraftReady,
      stableSdkEnv
    ]
  );

  const handleCloseProjectDetail = () => {
    setProjectEditMode(false);
    clearProjectEditSessionState();
    clearLocalProjectDraft();
    void releaseActiveLease();
    setFloorplanMutationState({
      error: null,
      loading: false
    });
    setProjectCreateState((current) => ({
      ...current,
      error: null
    }));
    setFloorplanOpenRequest(null);
    setSelectedBuildingId(null);
    setSelectedProjectId(null);
    if (isMobileViewport) {
      setMobileSheetMode("results");
    }
  };

  const handleSelectProjectBuilding = useCallback(
    (building) => {
      const nextBuildingId = building?.building_id || null;
      if (!nextBuildingId) {
        return;
      }

      setSelectedBuildingId(nextBuildingId);
      if (isMobileViewport) {
        setMobileSheetMode("detail");
      }
    },
    [isMobileViewport]
  );


  const handleSelectBuildingRoom = useCallback(
    (room) => {
      if (!selectedProjectId) {
        return;
      }

      setFloorplanOpenRequest({
        projectId: selectedProjectId,
        requestId: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        returnBuildingId: selectedBuildingId,
        room
      });
      if (isMobileViewport) {
        setMobileSheetMode("detail");
      }
    },
    [isMobileViewport, selectedBuildingId, selectedProjectId]
  );

  const handleFloorplanOpenRequestHandled = useCallback((requestId) => {
    if (!requestId) {
      return;
    }

    setFloorplanOpenRequest((current) => {
      if (!current || current.requestId !== requestId) {
        return current;
      }
      return null;
    });
    setSelectedBuildingId((current) => (current ? null : current));
  }, []);

  const handleReturnToBuildingSales = useCallback(
    (buildingId) => {
      if (!buildingId) {
        return;
      }

      setSelectedBuildingId(buildingId);
      if (isMobileViewport) {
        setMobileSheetMode("detail");
      }
    },
    [isMobileViewport]
  );

  const runFloorplanMutation = useCallback(async (operation, { applyResult } = {}) => {
    if (!selectedProjectId) {
      return null;
    }

    setFloorplanMutationState({
      error: null,
      loading: true
    });

    try {
      const mutationResult = await operation(selectedProjectId);
      let nextDetail =
        typeof applyResult === "function"
          ? applyResult(selectedProjectId, mutationResult)
          : null;
      if (!nextDetail) {
        nextDetail = await refreshProjectDetailById(selectedProjectId);
      }
      setFloorplanMutationState({
        error: null,
        loading: false
      });
      return nextDetail ?? mutationResult ?? null;
    } catch (error) {
      const nextError = asError(error);
      setFloorplanMutationState({
        error: nextError,
        loading: false
      });
      throw nextError;
    }
  }, [refreshProjectDetailById, selectedProjectId]);

  const handleEnterDesktopEditMode = useCallback(async () => {
    await handleEnterDesktopEditModeFromSession(
      acquireLeaseForScope,
      EDIT_SCOPE_PROJECT
    );
  }, [acquireLeaseForScope, handleEnterDesktopEditModeFromSession]);

  const handleRestoreFloorplanEditMode = useCallback(
    (mode) =>
      renewLeaseForScope(
        mode === "overlay"
          ? EDIT_SCOPE_FLOORPLAN_DETAIL
          : EDIT_SCOPE_FLOORPLAN_SUMMARY,
        selectedProjectId
      ),
    [renewLeaseForScope, selectedProjectId]
  );

  const handleExitDesktopEditMode = useCallback(async () => {
    if (selectedProjectIsLocalDraft && selectedProject) {
      const initialLocalDraft = buildProjectEditDraft(
        buildLocalProjectDraftEditContext(selectedProject),
        selectedProject
      );
      const currentLocalDraft = projectEditDraft ?? initialLocalDraft;

      if (projectEditDraftsEqual(currentLocalDraft, initialLocalDraft)) {
        handleCloseProjectDetail();
        await releaseActiveLease();
        return;
      }
    }

    setProjectEditMode(false);
    await releaseActiveLease();
  }, [
    handleCloseProjectDetail,
    projectEditDraft,
    releaseActiveLease,
    setProjectEditMode,
    selectedProject,
    selectedProjectIsLocalDraft
  ]);

  const handleProjectFieldDraftChange = useCallback((fieldName, value) => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      return {
        ...current,
        fields: {
          ...current.fields,
          [fieldName]: value
        }
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handlePromoteAliasToDisplayName = useCallback((alias) => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      const nextNameState = promoteAliasToDisplayName(
        {
          displayName: current.fields.display_name ?? "",
          fangAlias: current.fields.fang_alias ?? ""
        },
        alias
      );

      if (
        nextNameState.displayName === (current.fields.display_name ?? "") &&
        nextNameState.fangAlias === (current.fields.fang_alias ?? "")
      ) {
        return current;
      }

      return {
        ...current,
        fields: {
          ...current.fields,
          display_name: nextNameState.displayName,
          fang_alias: nextNameState.fangAlias
        }
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleEditDraftPointChange = useCallback((nextDraftPoint) => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current || pointsMatch(current.pointDraft, nextDraftPoint)) {
        return current;
      }

      return {
        ...current,
        pointDraft: buildDraftPoint(nextDraftPoint)
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleEditBuildingPointDraftChange = useCallback((nextBuildingPointDraft) => {
    const buildingId = String(nextBuildingPointDraft?.building_id || "").trim();
    if (!buildingId) {
      return;
    }

    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current || !Array.isArray(current.buildingPointDrafts)) {
        return current;
      }

      let changed = false;
      const nextBuildingPointDrafts = current.buildingPointDrafts.map((item) => {
        if (item?.building_id !== buildingId) {
          return item;
        }

        const nextLongitude = Number(nextBuildingPointDraft?.longitude_gcj02);
        const nextLatitude = Number(nextBuildingPointDraft?.latitude_gcj02);
        if (!Number.isFinite(nextLongitude) || !Number.isFinite(nextLatitude)) {
          return item;
        }

        const nextDirty = buildBuildingPointDraftDirtyState(item, {
          latitude_gcj02: nextLatitude,
          longitude_gcj02: nextLongitude
        });

        if (
          pointsMatch(
            {
              longitude_gcj02: item.longitude_gcj02,
              latitude_gcj02: item.latitude_gcj02
            },
            {
              longitude_gcj02: nextLongitude,
              latitude_gcj02: nextLatitude
            }
          ) &&
          item.dirty === nextDirty
        ) {
          return item;
        }

        changed = true;
        return {
          ...item,
          dirty: nextDirty,
          latitude_gcj02: nextLatitude,
          longitude_gcj02: nextLongitude
        };
      });

      if (!changed) {
        return current;
      }

      return {
        ...current,
        buildingPointDrafts: nextBuildingPointDrafts
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleAddBuildingPointDraft = useCallback(() => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      const draftSourceProject =
        mergeEditContextIntoProject(selectedProject, selectedProjectEditContext) ||
        selectedProject;
      const nextDraftSeed = buildProjectBuildingPointDraftSeed(draftSourceProject, {
        draftPoints: current.buildingPointDrafts
      });
      if (!nextDraftSeed) {
        return current;
      }

      return {
        ...current,
        buildingPointDrafts: [
          ...(Array.isArray(current.buildingPointDrafts)
            ? current.buildingPointDrafts
            : []),
          {
            building_id: createLocalBuildingDraftId(),
            building_name: buildNextBuildingDraftName(current.buildingPointDrafts),
            dirty: true,
            isNew: true,
            latitude_gcj02: nextDraftSeed.latitude_gcj02,
            longitude_gcj02: nextDraftSeed.longitude_gcj02,
            original_building_name: null,
            original_latitude_gcj02: null,
            original_longitude_gcj02: null,
            uses_fallback: Boolean(nextDraftSeed.uses_fallback)
          }
        ]
      };
    });
  }, [
    clearProjectEditMutationError,
    selectedProject,
    selectedProjectEditContext,
    updateProjectEditDraft
  ]);

  const handleEditBuildingNameDraftChange = useCallback((buildingId, nextBuildingName) => {
    const normalizedBuildingId = String(buildingId || "").trim();
    if (!normalizedBuildingId) {
      return;
    }

    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current || !Array.isArray(current.buildingPointDrafts)) {
        return current;
      }

      let changed = false;
      const nextBuildingPointDrafts = current.buildingPointDrafts.map((item) => {
        if (item?.building_id !== normalizedBuildingId) {
          return item;
        }

        const nextDirty = buildBuildingPointDraftDirtyState(item, {
          building_name: nextBuildingName
        });
        if (item.building_name === nextBuildingName && item.dirty === nextDirty) {
          return item;
        }

        changed = true;
        return {
          ...item,
          building_name: nextBuildingName,
          dirty: nextDirty
        };
      });

      if (!changed) {
        return current;
      }

      return {
        ...current,
        buildingPointDrafts: nextBuildingPointDrafts
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleDeleteBuildingPointDraft = useCallback((buildingId) => {
    const normalizedBuildingId = String(buildingId || "").trim();
    if (!normalizedBuildingId) {
      return;
    }

    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current || !Array.isArray(current.buildingPointDrafts)) {
        return current;
      }

      const nextBuildingPointDrafts = current.buildingPointDrafts.filter((item) => {
        if (item?.building_id !== normalizedBuildingId) {
          return true;
        }
        return !item.isNew;
      });

      if (nextBuildingPointDrafts.length === current.buildingPointDrafts.length) {
        return current;
      }

      return {
        ...current,
        buildingPointDrafts: nextBuildingPointDrafts
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleSelectBoundaryCandidate = useCallback((candidateId) => {
    if (!candidateId) {
      return;
    }

    const selectingBoundaryGroup = isBoundaryGroupId(candidateId);
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      return {
        ...current,
        deletedBoundaryCandidateIds: current.deletedBoundaryCandidateIds.filter(
          (value) => value !== candidateId
        ),
        deletedBoundaryGroupIds: current.deletedBoundaryGroupIds.filter(
          (value) => value !== candidateId
        ),
        selectedBoundaryGroupId: selectingBoundaryGroup ? candidateId : null,
        selectedBoundaryCandidateId: selectingBoundaryGroup ? null : candidateId
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleToggleDeletedBoundaryCandidate = useCallback((candidateId) => {
    if (!candidateId) {
      return;
    }

    const deletingBoundaryGroup = isBoundaryGroupId(candidateId);
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      const deletedBoundaryCandidateIds = current.deletedBoundaryCandidateIds.includes(candidateId)
        ? current.deletedBoundaryCandidateIds.filter((value) => value !== candidateId)
        : [...current.deletedBoundaryCandidateIds, candidateId];
      const deletedBoundaryGroupIds = current.deletedBoundaryGroupIds.includes(candidateId)
        ? current.deletedBoundaryGroupIds.filter((value) => value !== candidateId)
        : [...current.deletedBoundaryGroupIds, candidateId];

      return {
        ...current,
        deletedBoundaryCandidateIds: deletingBoundaryGroup
          ? current.deletedBoundaryCandidateIds
          : deletedBoundaryCandidateIds,
        deletedBoundaryGroupIds: deletingBoundaryGroup
          ? deletedBoundaryGroupIds
          : current.deletedBoundaryGroupIds,
        selectedBoundaryGroupId:
          current.selectedBoundaryGroupId === candidateId
            ? null
            : current.selectedBoundaryGroupId,
        selectedBoundaryCandidateId:
          current.selectedBoundaryCandidateId === candidateId
            ? null
            : current.selectedBoundaryCandidateId
      };
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleSelectBoundaryPart = useCallback((partIndex) => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      return {
        ...current,
        selectedBoundaryCandidateId: current.boundaryDraft
          ? null
          : current.selectedBoundaryCandidateId,
        selectedBoundaryGroupId: current.boundaryDraft
          ? null
          : current.selectedBoundaryGroupId,
        selectedBoundaryPartIndex: clampSelectedBoundaryPartIndex(
          current.boundaryDraft,
          partIndex
        )
      };
    }, { recordHistory: false });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleBoundaryDraftChange = useCallback((nextBoundaryDraft, options = {}) => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      const normalizedDraft = buildBoundaryDraftFromBoundary(nextBoundaryDraft);
      const selectedBoundaryPartIndex = clampSelectedBoundaryPartIndex(
        normalizedDraft,
        options.selectedBoundaryPartIndex ?? current.selectedBoundaryPartIndex
      );

      return {
        ...current,
        boundaryDraft: normalizedDraft,
        clearBoundaryDraft: normalizedDraft ? false : current.clearBoundaryDraft,
        boundaryToolMode: normalizedDraft ? current.boundaryToolMode : null,
        selectedBoundaryCandidateId: null,
        selectedBoundaryGroupId: null,
        selectedBoundaryPartIndex
      };
    }, {
      recordHistory: options.recordHistory ?? true
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleBoundaryToolModeChange = useCallback((nextMode) => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      return {
        ...current,
        boundaryToolMode: nextMode || null
      };
    }, { recordHistory: false });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleStartBoundaryTool = useCallback((toolMode) => {
    if (!toolMode) {
      return;
    }

    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      let boundaryDraft = current.boundaryDraft;
      if (!boundaryDraft) {
        const seedBoundary = resolveDraftBoundary(selectedProjectEditContext, current);
        boundaryDraft = buildBoundaryDraftFromBoundary(seedBoundary);
      }

      return {
        ...current,
        boundaryDraft,
        clearBoundaryDraft: boundaryDraft ? false : current.clearBoundaryDraft,
        boundaryToolMode: toolMode,
        selectedBoundaryCandidateId: boundaryDraft ? null : current.selectedBoundaryCandidateId,
        selectedBoundaryGroupId: boundaryDraft ? null : current.selectedBoundaryGroupId,
        selectedBoundaryPartIndex: clampSelectedBoundaryPartIndex(
          boundaryDraft,
          current.selectedBoundaryPartIndex
        )
      };
    });
  }, [clearProjectEditMutationError, selectedProjectEditContext, updateProjectEditDraft]);

  const handleStopBoundaryTool = useCallback(() => {
    handleBoundaryToolModeChange(null);
  }, [handleBoundaryToolModeChange]);

  useEffect(() => {
    if (
      !projectEditMode ||
      !projectEditorCapabilities.boundaryEditing ||
      !projectEditDraft?.boundaryToolMode
    ) {
      return undefined;
    }

    const handleBoundaryToolEscape = (event) => {
      if (event.defaultPrevented) {
        return;
      }
      if (event.key !== "Escape") {
        return;
      }
      if (isUndoTypingTarget(event.target)) {
        return;
      }

      event.preventDefault();
      handleStopBoundaryTool();
    };

    window.addEventListener("keydown", handleBoundaryToolEscape, true);
    return () => {
      window.removeEventListener("keydown", handleBoundaryToolEscape, true);
    };
  }, [
    handleStopBoundaryTool,
    projectEditMode,
    projectEditorCapabilities.boundaryEditing,
    projectEditDraft?.boundaryToolMode
  ]);

  const handleDeleteSelectedBoundary = useCallback(() => {
    clearProjectEditMutationError();
    updateProjectEditDraft((current) => {
      if (!current) {
        return current;
      }

      const boundaryId =
        current.selectedBoundaryGroupId || current.selectedBoundaryCandidateId || null;
      if (boundaryId) {
        const deletingGroup = isBoundaryGroupId(boundaryId);
        return {
          ...current,
          deletedBoundaryCandidateIds: deletingGroup
            ? current.deletedBoundaryCandidateIds
            : current.deletedBoundaryCandidateIds.includes(boundaryId)
              ? current.deletedBoundaryCandidateIds
              : [...current.deletedBoundaryCandidateIds, boundaryId],
          deletedBoundaryGroupIds: deletingGroup
            ? current.deletedBoundaryGroupIds.includes(boundaryId)
              ? current.deletedBoundaryGroupIds
              : [...current.deletedBoundaryGroupIds, boundaryId]
            : current.deletedBoundaryGroupIds,
          selectedBoundaryGroupId: null,
          selectedBoundaryCandidateId: null
        };
      }

      if (current.boundaryDraft) {
        const nextBoundaryDraft = removeBoundaryDraftPart(
          current.boundaryDraft,
          current.selectedBoundaryPartIndex
        );

        return {
          ...current,
          boundaryDraft: nextBoundaryDraft,
          clearBoundaryDraft: nextBoundaryDraft ? false : true,
          boundaryToolMode: nextBoundaryDraft ? current.boundaryToolMode : null,
          selectedBoundaryPartIndex: clampSelectedBoundaryPartIndex(
            nextBoundaryDraft,
            current.selectedBoundaryPartIndex
          )
        };
      }

      return current;
    });
  }, [clearProjectEditMutationError, updateProjectEditDraft]);

  const handleFocusProjectGeometry = useCallback(() => {
    if (!selectedProjectId) {
      return;
    }

    if (projectEditMode) {
      requestProjectEditFocus();
      return;
    }

    requestProjectDetailFocus();
  }, [
    projectEditMode,
    requestProjectDetailFocus,
    requestProjectEditFocus,
    selectedProjectId
  ]);

  const handleSaveProjectEditSession = useCallback(async (projectNoteMutations = null) => {
    const nextEditContext = await persistProjectEditSession();
    if (!nextEditContext || isLocalProjectDraftId(selectedProjectId)) {
      return nextEditContext;
    }

    let nextDetail = null;
    const operations = Array.isArray(projectNoteMutations) ? projectNoteMutations : [];

    for (const operation of operations) {
      if (!operation || !operation.type) {
        continue;
      }

      if (operation.type === "update" && operation.noteId) {
        nextDetail = await runProjectDetailMutation((projectId) =>
          updateProjectNoteMutation(
            projectId,
            operation.noteId,
            {
              body: operation.body,
              sort_order: operation.sortOrder
            },
            buildProtectedProjectMutationOptions(projectId)
          )
        );
        continue;
      }

      if (operation.type === "delete" && operation.noteId) {
        nextDetail = await runProjectDetailMutation((projectId) =>
          deleteProjectNoteMutation(
            projectId,
            operation.noteId,
            buildProtectedProjectMutationOptions(projectId)
          )
        );
      }
    }

    return nextDetail ?? nextEditContext;
  }, [
    buildProtectedProjectMutationOptions,
    deleteProjectNoteMutation,
    isLocalProjectDraftId,
    persistProjectEditSession,
    runProjectDetailMutation,
    updateProjectNoteMutation,
    selectedProjectId
  ]);

  useEffect(() => {
    if (!projectEditMode || isMobileViewport) {
      return undefined;
    }

    const handleWindowKeyDown = (event) => {
      if (event.defaultPrevented) {
        return;
      }
      if (event.altKey || event.shiftKey || (!event.ctrlKey && !event.metaKey)) {
        return;
      }
      if (String(event.key || "").toLowerCase() !== "z") {
        return;
      }
      if (isUndoTypingTarget(event.target)) {
        return;
      }

      event.preventDefault();
      handleUndoProjectEdit();
    };

    window.addEventListener("keydown", handleWindowKeyDown);
    return () => {
      window.removeEventListener("keydown", handleWindowKeyDown);
    };
  }, [handleUndoProjectEdit, isMobileViewport, projectEditMode]);

  const activeBoundary = resolveDraftBoundary(
    selectedProjectEditContext,
    projectEditDraft
  );
  const activeBoundaryPartCount = getBoundaryDraftPartCount(activeBoundary);
  const localBoundaryDraftPartCount = getBoundaryDraftPartCount(
    projectEditDraft?.boundaryDraft || null
  );
  const selectedBoundaryPartIndex = clampSelectedBoundaryPartIndex(
    activeBoundary,
    projectEditDraft?.selectedBoundaryPartIndex ?? 0
  );
  const draftPoint =
    projectEditDraft?.pointDraft ||
    buildDraftPoint(selectedProjectEditContext?.current_point);
  const selectedDraftBoundaryCandidateId =
    projectEditDraft?.selectedBoundaryGroupId ||
    projectEditDraft?.selectedBoundaryCandidateId ||
    null;
  const visibleBoundaryCandidates = buildVisibleEditBoundaryCandidates(
    selectedProjectEditContext,
    projectEditDraft
  );
  const canEditProjectBoundaries = projectEditorCapabilities.boundaryEditing;
  const canEditProjectPoint = projectEditorCapabilities.pointEditing;
  const activeEditorBoundary = canEditProjectBoundaries ? activeBoundary : null;
  const activeEditorBoundaryDraft = canEditProjectBoundaries
    ? projectEditDraft?.boundaryDraft || null
    : null;
  const activeEditorBoundaryCandidates = canEditProjectBoundaries
    ? visibleBoundaryCandidates
    : [];
  const activeEditorBoundaryToolMode = canEditProjectBoundaries
    ? projectEditDraft?.boundaryToolMode || null
    : null;

  const activeProjectEditor =
    !selectedProject
      ? null
      : {
          capabilities: projectEditorCapabilities,
          draft: projectEditDraft,
          boundaryPartCount: activeBoundaryPartCount,
          boundaryDraftPartCount: localBoundaryDraftPartCount,
          boundaryToolMode: activeEditorBoundaryToolMode,
          canDeleteSelectedBoundary: canEditProjectBoundaries
            ? Boolean(
                projectEditDraft?.selectedBoundaryGroupId ||
                projectEditDraft?.selectedBoundaryCandidateId
              ) || localBoundaryDraftPartCount > 0
            : false,
          deleteSelectedBoundaryLabel: canEditProjectBoundaries
            ? buildSelectedBoundaryDeleteLabel({
                boundaryDraftPartCount: localBoundaryDraftPartCount,
                selectedBoundaryCandidateId:
                  projectEditDraft?.selectedBoundaryCandidateId || null,
                selectedBoundaryGroupId:
                  projectEditDraft?.selectedBoundaryGroupId || null,
                selectedBoundaryPartIndex,
                visibleBoundaryCandidates: activeEditorBoundaryCandidates
              })
            : null,
          editContext: selectedProjectEditContext,
          enabled: projectEditMode,
          error: projectEditMutationState.error || projectEditLoadState.error,
          draftPoint,
          loading: projectEditLoadState.loading,
          onAddBuildingPointDraft: handleAddBuildingPointDraft,
          onChangeField: handleProjectFieldDraftChange,
          onChangeBuildingNameDraft: handleEditBuildingNameDraftChange,
          onChangePointDraft: handleEditDraftPointChange,
          onLocalError: (error) => {
            setProjectEditMutationState({
              error: asError(error),
              loading: false
            });
          },
          onDeleteBuildingPointDraft: handleDeleteBuildingPointDraft,
          onDeleteBoundaryCandidate: canEditProjectBoundaries
            ? handleToggleDeletedBoundaryCandidate
            : null,
          onDeleteSelectedBoundary: canEditProjectBoundaries
            ? handleDeleteSelectedBoundary
            : null,
          onEnterEditMode: handleEnterDesktopEditMode,
          onExitEditMode: handleExitDesktopEditMode,
          onFocusGeometry: projectEditorCapabilities.focusGeometry
            ? handleFocusProjectGeometry
            : null,
          onCreateNote: (payload) =>
            runProjectDetailMutation((projectId) =>
              createProjectNoteMutation(projectId, payload, {
                env: stableSdkEnv
              })
            ),
          onDeleteNote: (noteId) =>
            runProjectDetailMutation((projectId) =>
              deleteProjectNoteMutation(
                projectId,
                noteId,
                buildProtectedProjectMutationOptions(projectId)
              )
            ),
          onPromoteAliasToDisplayName: handlePromoteAliasToDisplayName,
          onSave: handleSaveProjectEditSession,
          onStartBoundaryTool: canEditProjectBoundaries ? handleStartBoundaryTool : null,
          onStopBoundaryTool: canEditProjectBoundaries ? handleStopBoundaryTool : null,
          onSelectBoundaryCandidate: canEditProjectBoundaries
            ? handleSelectBoundaryCandidate
            : null,
          onUpdateNote: (noteId, payload) =>
            runProjectDetailMutation((projectId) =>
              updateProjectNoteMutation(
                projectId,
                noteId,
                payload,
                buildProtectedProjectMutationOptions(projectId)
              )
            ),
          saving: projectEditMutationState.loading,
          selectedBoundaryPartIndex,
          visibleBoundaryCandidates: activeEditorBoundaryCandidates
        };

  const activeBuildingSalesEditor =
    !selectedProject || selectedProjectIsLocalDraft || selectedBuildingId === null
      ? null
      : {
          draftStatusByRoomId: buildingSalesEditorState.draftStatusByRoomId,
          enabled: buildingSalesEditorState.enabled,
          error: buildingSalesEditorState.error,
          loading: buildingSalesEditorState.loading,
          canEnterEditMode:
            !activeEditScope || isBuildingSalesEditScope(activeEditScope),
          onEnterEditMode: handleEnterBuildingSalesEditMode,
          onExitEditMode: handleExitBuildingSalesEditMode,
          onSave: handleSaveBuildingSalesEditSession,
          onToggleRoomStatus: handleToggleBuildingSalesRoomStatus
        };

  const activeFloorplanEditor =
    !selectedProject || selectedProjectIsLocalDraft
      ? null
      : {
          capabilities: floorplanEditorCapabilities,
          error: floorplanMutationState.error,
          leaseActive:
            editLeaseState.active && isFloorplanEditScope(activeEditScope),
          loading: floorplanMutationState.loading,
          onLocalError: (error) => {
            setFloorplanMutationState({
              error: asError(error),
              loading: false
            });
          },
          onEnterDetailEditMode: () =>
            acquireLeaseForScope(EDIT_SCOPE_FLOORPLAN_DETAIL, selectedProjectId),
          onEnterSummaryEditMode: () =>
            acquireLeaseForScope(EDIT_SCOPE_FLOORPLAN_SUMMARY, selectedProjectId),
          onExitEditMode: () => releaseActiveLease(),
          onCreateFloorplan: (payload) =>
            runFloorplanMutation((projectId) =>
              createProjectFloorplanMutation(
                projectId,
                payload,
                buildProtectedProjectMutationOptions(projectId)
              )
            ),
          onCreateNote: (floorplanId, payload) =>
            runFloorplanMutation(
              (projectId) =>
                createProjectFloorplanNoteMutation(projectId, floorplanId, payload, {
                  env: stableSdkEnv
                }),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onDeleteFloorplan: (floorplanId) =>
            runFloorplanMutation((projectId) =>
              deleteProjectFloorplanMutation(
                projectId,
                floorplanId,
                buildProtectedProjectMutationOptions(projectId)
              )
            ),
          onDeleteImage: (floorplanId, imageId) =>
            runFloorplanMutation(
              (projectId) =>
                deleteProjectFloorplanImageMutation(
                  projectId,
                  floorplanId,
                  imageId,
                  buildProtectedFloorplanMutationOptions(projectId, floorplanId)
                ),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onDeleteNote: (floorplanId, noteId) =>
            runFloorplanMutation(
              (projectId) =>
                deleteProjectFloorplanNoteMutation(
                  projectId,
                  floorplanId,
                  noteId,
                  buildProtectedFloorplanMutationOptions(projectId, floorplanId)
                ),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onDeletePhoto: (floorplanId, photoId) =>
            runFloorplanMutation(
              (projectId) =>
                deleteProjectFloorplanPhotoMutation(
                  projectId,
                  floorplanId,
                  photoId,
                  buildProtectedFloorplanMutationOptions(projectId, floorplanId)
                ),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onRestoreEditMode: handleRestoreFloorplanEditMode,
          onUpdateFloorplan: (floorplanId, payload) =>
            runFloorplanMutation(
              (projectId) =>
                updateProjectFloorplanMutation(
                  projectId,
                  floorplanId,
                  payload,
                  buildProtectedFloorplanMutationOptions(projectId, floorplanId)
                ),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onUpdateDecisionTag: (floorplanId, decisionTag) =>
            runFloorplanMutation(
              (projectId) =>
                updateProjectFloorplanDecisionTagMutation(
                  projectId,
                  floorplanId,
                  {
                    decision_tag: decisionTag
                  },
                  {
                    env: stableSdkEnv
                  }
                ),
              {
                applyResult: (projectId, mutationResult) =>
                  applyReturnedFloorplanDecisionTagMutationResult(
                    projectId,
                    floorplanId,
                    mutationResult
                  )
              }
            ),
          onUpdateFloorplanEditSession: (floorplanId, payload) =>
            runFloorplanMutation(
              (projectId) =>
                saveProjectFloorplanEditSessionMutation(
                  projectId,
                  floorplanId,
                  payload,
                  buildProtectedFloorplanMutationOptions(projectId, floorplanId)
                ),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onUpdateNote: (floorplanId, noteId, payload) =>
            runFloorplanMutation(
              (projectId) =>
                updateProjectFloorplanNoteMutation(
                  projectId,
                  floorplanId,
                  noteId,
                  payload,
                  buildProtectedFloorplanMutationOptions(projectId, floorplanId)
                ),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onUploadImage: (floorplanId, payload) =>
            runFloorplanMutation(
              (projectId) =>
                uploadProjectFloorplanImageMutation(projectId, floorplanId, payload, {
                  env: stableSdkEnv
                }),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            ),
          onUploadPhoto: (floorplanId, payload) =>
            runFloorplanMutation(
              (projectId) =>
                uploadProjectFloorplanPhotoMutation(projectId, floorplanId, payload, {
                  env: stableSdkEnv
                }),
              {
                applyResult: applyReturnedFloorplanMutationResult
              }
            )
        };

  const activeEditorState = useMemo(() => {
    if (
      !projectEditMode ||
      !selectedProjectId ||
      !selectedProjectEditContext
    ) {
      return null;
    }

    return {
      boundary: activeEditorBoundary,
      boundaryDraft: activeEditorBoundaryDraft,
      boundaryCandidates: activeEditorBoundaryCandidates,
      boundaryToolMode: activeEditorBoundaryToolMode,
      buildingPointDrafts: projectEditDraft?.buildingPointDrafts || [],
      currentPoint: canEditProjectPoint ? selectedProjectEditContext.current_point : null,
      draftPoint,
      enabled: true,
      focusKey: projectEditFocusKey,
      onBoundaryDraftChange: canEditProjectBoundaries ? handleBoundaryDraftChange : null,
      onEditBuildingPointDraftChange: handleEditBuildingPointDraftChange,
      onBoundaryToolModeChange: canEditProjectBoundaries
        ? handleBoundaryToolModeChange
        : null,
      onDeleteBoundaryCandidate: canEditProjectBoundaries
        ? handleToggleDeletedBoundaryCandidate
        : null,
      onSelectBoundaryPart: canEditProjectBoundaries ? handleSelectBoundaryPart : null,
      onSelectBoundaryCandidate: canEditProjectBoundaries
        ? handleSelectBoundaryCandidate
        : null,
      projectMarkerProject:
        mergeEditContextIntoProject(selectedProject, selectedProjectEditContext) || selectedProject,
      projectId: selectedProjectId,
      selectedBoundaryCandidateId: canEditProjectBoundaries
        ? selectedDraftBoundaryCandidateId ||
          selectedProjectEditContext.selected_boundary_group_id ||
          selectedProjectEditContext.selected_boundary_candidate_id ||
          null
        : null,
      selectedBoundaryPartIndex,
      sourcePoint: canEditProjectPoint ? selectedProjectEditContext.source_point : null
    };
  }, [
    activeEditorBoundary,
    activeEditorBoundaryCandidates,
    activeEditorBoundaryDraft,
    activeEditorBoundaryToolMode,
    activeBoundaryPartCount,
    canEditProjectBoundaries,
    canEditProjectPoint,
    draftPoint,
    handleEditDraftPointChange,
    handleEditBuildingPointDraftChange,
    handleBoundaryDraftChange,
    handleBoundaryToolModeChange,
    handleDeleteSelectedBoundary,
    handleSelectBoundaryPart,
    handleToggleDeletedBoundaryCandidate,
    handleSelectBoundaryCandidate,
    projectEditFocusKey,
    projectEditMode,
    projectEditDraft?.boundaryDraft,
    projectEditDraft?.boundaryToolMode,
    projectEditDraft?.buildingPointDrafts,
    projectEditDraft?.selectedBoundaryCandidateId,
    projectEditDraft?.selectedBoundaryGroupId,
    selectedProject,
    selectedBoundaryPartIndex,
    selectedDraftBoundaryCandidateId,
    selectedProjectEditContext,
    selectedProjectId,
    selectedProjectSummary
  ]);

  const browseProjectCreationEnabled =
    !isMobileViewport && !projectEditMode && !projectCreateState.loading;
  const selectedProjectDataForMap = selectedProjectIsLocalDraft ? null : selectedProject;
  const handleRefreshSelectedProjectDetail = useCallback(
    () =>
      selectedProjectId && !selectedProjectIsLocalDraft
        ? refreshProjectDetailById(selectedProjectId)
        : Promise.resolve(null),
    [refreshProjectDetailById, selectedProjectId, selectedProjectIsLocalDraft]
  );
  const handleCloseBuildingSalesOverlay = useCallback(() => {
    if (buildingSalesEditorState.enabled) {
      void handleExitBuildingSalesEditMode();
    }
    setSelectedBuildingId(null);
  }, [
    buildingSalesEditorState.enabled,
    handleExitBuildingSalesEditMode
  ]);
  const handleToggleDesktopResultsCollapsed = useCallback(() => {
    setDesktopResultsCollapsed((current) => !current);
  }, []);
  const desktopCopilotMode = isMobileViewport ? "closed" : copilotMode;
  const copilotShellClassName = [
    "app-shell",
    isMobileViewport ? "app-shell--mobile" : "app-shell--desktop",
    desktopCopilotMode === "sidebar" ? "app-shell--copilot-sidebar" : "",
    desktopCopilotMode === "full" ? "app-shell--copilot-full" : ""
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={copilotShellClassName}>
      <div className="app-shell__workbench">
        {!isMobileViewport ? (
          <header className="workbench-header workbench-header--desktop">
            <div className="desktop-toolbar" aria-label="桌面工作台工具栏">
              <section className="desktop-toolbar__card desktop-toolbar__card--workspace">
                <div className="desktop-toolbar__workspace">
                  {renderWorkspaceSwitch("workspace-switch--desktop")}
                </div>
              </section>

              {activeWorkspace === "browse" ? (
                <>
                  <section className="desktop-toolbar__card desktop-toolbar__card--filters">
                    <label className="toolbar-search-field">
                      <span>搜索项目 / 回车查地图 POI</span>
                      <input
                        aria-label="搜索项目或地图"
                        name="searchQuery"
                        onChange={handleSearchQueryChange}
                        onKeyDown={(event) => {
                          if (event.key !== "Enter") {
                            return;
                          }

                          event.preventDefault();
                          handleSearchQuerySubmit();
                        }}
                        placeholder="搜索项目 / 地址 / 开发商，回车查地图 POI"
                        type="search"
                        value={filters.searchQuery}
                      />
                    </label>

                    <ProjectFilterBar
                      filterOptions={filterOptions}
                      filters={filters}
                      onChangeFilter={(key, value) => {
                        setFilters((current) => ({
                          ...current,
                          [key]: value
                        }));
                      }}
                      onResetFilters={() => {
                        setFilters(DEFAULT_PROJECT_FILTERS);
                      }}
                      variant="toolbar"
                    />
                  </section>

                  <section className="desktop-toolbar__card desktop-toolbar__card--labels">
                    <MapLabelFieldBar
                      activeFilterCount={activeFilterChips.length}
                      heading="地图显示"
                      labelFields={mapLabelFields}
                      matchedProjectCount={filteredProjects.length}
                      onToggleProjectBuilding={() => {
                        setShowProjectBuildings((current) => !current);
                      }}
                      onToggleDistrictBoundary={() => {
                        setShowDistrictBoundary((current) => !current);
                      }}
                      onToggleProjectBoundary={() => {
                        setShowProjectBoundary((current) => !current);
                      }}
                      onToggleField={(fieldKey) => {
                        setMapLabelFields((current) =>
                          toggleMapLabelField(current, fieldKey)
                        );
                      }}
                      projectCount={totalSummary.projectCount}
                      showProjectBuilding={showProjectBuildings}
                      showDistrictBoundary={showDistrictBoundary}
                      showProjectBoundary={showProjectBoundary}
                      variant="toolbar"
                    />
                  </section>
                </>
              ) : (
                <section className="desktop-toolbar__scene-header">
                  <DecisionSceneToolbarCard
                    {...{
                      active: false,
                      ...(sceneToolbarState || {})
                    }}
                    variant="desktop"
                  />
                </section>
              )}
            </div>
          </header>
        ) : (
          <header className="workbench-header workbench-header--mobile">
            <div className="mobile-workspace-bar">
              {renderWorkspaceSwitch("workspace-switch--mobile")}
            </div>
          </header>
        )}

      {blockers.length > 0 ? (
        <section className="status-stack" aria-label="状态提示">
          {blockers.map((blocker) => (
            <StatusBanner
              key={blocker.title}
              detail={blocker.detail}
              tone={blocker.tone}
              title={blocker.title}
            />
          ))}
        </section>
      ) : null}

        {activeWorkspace === "scene" ? (
          <main className={`workspace workspace--${isMobileViewport ? "mobile" : "desktop"}`}>
            <DecisionSceneWorkspace
              activeSceneId={activeSceneId}
              addSceneMembersMutation={addDecisionSceneMembersMutation}
              browseCandidateProjects={filteredProjects}
              copySceneMutation={copyDecisionSceneMutation}
              createSceneMutation={createDecisionSceneMutation}
              deleteSceneMutation={deleteDecisionSceneMutation}
              env={stableSdkEnv}
              externalSceneSyncState={copilotSceneSyncState}
              exportSceneMutation={exportDecisionSceneMutation}
              isMobileViewport={isMobileViewport}
              loadProjectDetailById={loadProjectDetailById}
              sceneMapControllerFactory={sceneMapControllerFactory}
              loadSceneDeleteSummary={loadDecisionSceneDeleteSummary}
              loadSceneDetail={loadDecisionSceneDetail}
              loadSceneList={loadDecisionSceneList}
              onActiveSceneChange={setActiveSceneId}
              onSceneSnapshotChange={setActiveDecisionScene}
              onSwitchWorkspace={setActiveWorkspace}
              onToolbarStateChange={setSceneToolbarState}
              projectFilterOptions={filterOptions}
              projectFilters={filters}
              removeSceneMembersMutation={removeDecisionSceneMembersMutation}
              renameSceneMutation={renameDecisionSceneMutation}
              updateSceneNotesMutation={updateDecisionSceneNotesMutation}
              updateSceneScoreMutation={updateDecisionSceneScoreMutation}
              updateSceneWeightsMutation={updateDecisionSceneWeightsMutation}
              selectorProjectCandidates={mergedProjects}
            />
          </main>
        ) : (
          <BrowseWorkbenchMain
            activeBuildingSalesEditor={activeBuildingSalesEditor}
            activeDistrict={activeDistrictBoundary}
            activeEditorState={activeEditorState}
            activeFilterChips={activeFilterChips}
            activeFloorplanEditor={activeFloorplanEditor}
            activeProjectEditor={activeProjectEditor}
            blockedDetail={blockedState.detail}
            blockedTitle={blockedState.title}
            detailLoadState={detailLoadState}
            desktopResultsCollapsed={desktopResultsCollapsed}
            filteredProjectCount={filteredProjects.length}
            filteredProjects={filteredProjects}
            filteredResultProjects={filteredResultProjects}
            filterOptions={filterOptions}
            filters={filters}
            floorplanOpenRequest={floorplanOpenRequest}
            initializationEnabled={initializationEnabled}
            isMobileViewport={isMobileViewport}
            isPoiSearchActive={isPoiSearchActive}
            labelFields={mapLabelFields}
            mapControllerFactory={mapControllerFactory}
            mapViewport={mapViewport}
            mobileSheet={mobileSheet}
            mobileSheetCollapsedMeasureRef={mobileSheetCollapsedMeasureRef}
            mobileSheetCurrentHeight={mobileSheetCurrentHeight}
            mobileSheetMode={mobileSheetMode}
            mobileSheetSnapState={mobileSheetSnapState}
            onCloseBuildingSalesOverlay={handleCloseBuildingSalesOverlay}
            onCloseProjectDetail={handleCloseProjectDetail}
            onControllerReady={handleMapControllerReady}
            onEditDraftPointChange={handleEditDraftPointChange}
            onFloorplanOpenRequestHandled={handleFloorplanOpenRequestHandled}
            onMapError={setMapError}
            onPoiSearchResultsChange={handlePoiSearchResultsChange}
            onRefreshSelectedProjectDetail={handleRefreshSelectedProjectDetail}
            onRequestCreateProject={handleRequestCreateProject}
            onReturnToBuildingSales={handleReturnToBuildingSales}
            onSelectBuildingRoom={handleSelectBuildingRoom}
            onSelectPoiSearchResult={handleSelectPoiSearchResult}
            onSelectProject={handleSelectProject}
            onSelectProjectBuilding={handleSelectProjectBuilding}
            onToggleDesktopResultsCollapsed={handleToggleDesktopResultsCollapsed}
            onViewportChange={handleMapViewportChange}
            panelMode={isMobileViewport ? "mobile" : "desktop"}
            poiSearchCity={poiSearchConfig.city}
            poiSearchCityLimit={poiSearchConfig.cityLimit}
            poiSearchScopeLabel={poiSearchScopeLabel}
            poiSearchState={poiSearchState}
            projectCreationEnabled={browseProjectCreationEnabled}
            projectsTotalCount={projects.length}
            renderCollapsedMobileSheetFooter={renderCollapsedMobileSheetFooter}
            renderMobileSearchBar={renderMobileSearchBar}
            renderMobileSheetTabs={renderMobileSheetTabs}
            restoreSelectedProjectWithoutFocus={suppressRestoredSelectionMapFocus}
            selectedBuildingId={selectedBuildingId}
            selectedProject={selectedProject}
            selectedProjectData={selectedProjectDataForMap}
            selectedProjectFocusKey={projectDetailFocusKey}
            selectedProjectId={selectedProjectId}
            selectedProjectIsLocalDraft={selectedProjectIsLocalDraft}
            setFilters={setFilters}
            setMapLabelFields={setMapLabelFields}
            setShowDistrictBoundary={setShowDistrictBoundary}
            setShowProjectBoundary={setShowProjectBoundary}
            setShowProjectBuildings={setShowProjectBuildings}
            showDistrictBoundary={showDistrictBoundary}
            showProjectBoundary={showProjectBoundary}
            showProjectBuildings={showProjectBuildings}
          />
        )}
      </div>

      {!isMobileViewport ? (
        <aside className="app-shell__copilot" aria-label="Copilot 侧栏">
          <CopilotOverlay
            env={stableCopilotEnv}
            mode={desktopCopilotMode}
            open={desktopCopilotMode !== "closed"}
            runForwardedProps={currentCopilotRunForwardedProps}
            scopeLabel={currentCopilotScopeLabel}
            variant="dock"
            onClearMapOverlays={clearCopilotMapOverlays}
            onClose={() => {
              setCopilotMode("closed");
            }}
            onMapAction={handleCopilotMapAction}
            onUiAction={handleCopilotUiAction}
            onRequestMode={(nextMode) => {
              setCopilotMode(nextMode);
            }}
          />
        </aside>
      ) : null}

      {!isMobileViewport && copilotEnabled && desktopCopilotMode === "closed" ? (
        <button
          className="copilot-fab"
          onClick={() => {
            setCopilotMode("sidebar");
          }}
          type="button"
        >
          Copilot
        </button>
      ) : null}

      {isMobileViewport ? (
        <CopilotOverlay
          env={stableCopilotEnv}
          mode={copilotMode}
          open={copilotMode !== "closed"}
          runForwardedProps={currentCopilotRunForwardedProps}
          scopeLabel={currentCopilotScopeLabel}
          variant="overlay"
          onClearMapOverlays={clearCopilotMapOverlays}
          onClose={() => {
            setCopilotMode("closed");
          }}
          onMapAction={handleCopilotMapAction}
          onUiAction={handleCopilotUiAction}
          onRequestMode={(nextMode) => {
            setCopilotMode(nextMode);
          }}
        />
      ) : null}

      {isMobileViewport &&
      activeWorkspace === "scene" &&
      copilotEnabled &&
      copilotMode === "closed" ? (
        <button
          className="copilot-fab"
          onClick={() => {
            setCopilotMode("full");
          }}
          type="button"
        >
          Copilot
        </button>
      ) : null}
    </div>
  );
}

export default function App() {
  return <ProjectMapDemoApp />;
}
