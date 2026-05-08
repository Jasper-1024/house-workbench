import { render } from "@testing-library/react";
import { vi } from "vitest";
import { ProjectMapDemoApp } from "../App.jsx";
import {
  buildDecisionSceneDeleteSummaryFixture,
  buildDecisionSceneDetailFixture,
  buildDecisionSceneExportFixture,
  buildDecisionSceneListFixture,
  buildLeaseFixture,
  buildProjectBuildingsFixture,
  buildProjectDetailFixture,
  buildProjectEditContextFixture,
  projectEditBoundary,
  projectListItems
} from "./workbenchFixtures.js";

export const mapController = {
  destroy: vi.fn(),
  setProjectBuildingVisibility: vi.fn(),
  setDistrictBoundary: vi.fn(),
  setEditorState: vi.fn(),
  setLabelFields: vi.fn(),
  setPoiSearchState: vi.fn(),
  setProjectBoundaryVisibility: vi.fn(),
  setProjectCreationEnabled: vi.fn(),
  setProjects: vi.fn(),
  setSelectedProject: vi.fn(),
  upsertProject: vi.fn()
};

export const sceneMapController = {
  destroy: vi.fn(),
  fitProjectIds: vi.fn(),
  getViewport: vi.fn(),
  setProjectGroups: vi.fn()
};

export const initializeProjectMap = vi.fn(async ({
  onEditDraftPointChange,
  onPoiSearchResultsChange,
  onRequestCreateProject,
  onSelectPoiSearchResult,
  onSelectProjectBuilding,
  onSelectProject,
  onViewportChange
}) => {
  initializeProjectMap.lastOnEditDraftPointChange = onEditDraftPointChange;
  initializeProjectMap.lastOnPoiSearchResultsChange = onPoiSearchResultsChange;
  initializeProjectMap.lastOnRequestCreateProject = onRequestCreateProject;
  initializeProjectMap.lastOnSelectPoiSearchResult = onSelectPoiSearchResult;
  initializeProjectMap.lastOnSelectProjectBuilding = onSelectProjectBuilding;
  initializeProjectMap.lastOnSelectProject = onSelectProject;
  initializeProjectMap.lastOnViewportChange = onViewportChange;
  return mapController;
});

export const initializeDecisionSceneMap = vi.fn(async ({ onSelectProject }) => {
  initializeDecisionSceneMap.lastOnSelectProject = onSelectProject;
  return sceneMapController;
});

export function setViewportWidth(width, height = 844) {
  Object.defineProperty(window, "innerWidth", {
    configurable: true,
    writable: true,
    value: width
  });
  Object.defineProperty(window, "innerHeight", {
    configurable: true,
    writable: true,
    value: height
  });
}

export function resetWorkbenchMapMocks() {
  initializeProjectMap.mockClear();
  initializeProjectMap.lastOnEditDraftPointChange = null;
  initializeProjectMap.lastOnPoiSearchResultsChange = null;
  initializeProjectMap.lastOnRequestCreateProject = null;
  initializeProjectMap.lastOnSelectPoiSearchResult = null;
  initializeProjectMap.lastOnSelectProjectBuilding = null;
  initializeProjectMap.lastOnSelectProject = null;
  initializeProjectMap.lastOnViewportChange = null;
  initializeDecisionSceneMap.mockClear();
  initializeDecisionSceneMap.lastOnSelectProject = null;
  mapController.destroy.mockClear();
  mapController.setProjectBuildingVisibility.mockClear();
  mapController.setDistrictBoundary.mockClear();
  mapController.setEditorState.mockClear();
  mapController.setLabelFields.mockClear();
  mapController.setPoiSearchState.mockClear();
  mapController.setProjectBoundaryVisibility.mockClear();
  mapController.setProjectCreationEnabled.mockClear();
  mapController.setProjects.mockClear();
  mapController.setSelectedProject.mockClear();
  mapController.upsertProject.mockClear();
  sceneMapController.destroy.mockClear();
  sceneMapController.fitProjectIds.mockClear();
  sceneMapController.getViewport.mockClear();
  sceneMapController.setProjectGroups.mockClear();
}

function buildSavedProjectEditContext(projectId, payload) {
  const baseEditContext = buildProjectEditContextFixture(projectId);
  const pointDraft = payload?.point_draft || {
    longitude_gcj02: 117.3,
    latitude_gcj02: 39.2
  };
  const deletedBoundaryCandidateIds = Array.isArray(payload?.deleted_boundary_candidate_ids)
    ? payload.deleted_boundary_candidate_ids
    : [];
  const selectedBoundaryCandidateId = payload?.selected_boundary_candidate_id || "boundary-1";
  const fieldOverrides = payload?.field_overrides || {};
  const buildingPointDrafts = Array.isArray(payload?.building_point_drafts)
    ? payload.building_point_drafts
    : [];
  const hasManualBoundaryDraft = Boolean(payload?.boundary_draft);
  const hasManualBoundaryClear = Boolean(payload?.clear_boundary_draft);
  const manualBoundaryDraft = hasManualBoundaryDraft
    ? {
        source: "local_project_editor",
        source_detail: "manual_boundary_draft",
        confidence: "manual",
        geometry_gcj02: payload.boundary_draft
      }
    : null;
  const effectiveBoundary = hasManualBoundaryClear
    ? null
    : hasManualBoundaryDraft
      ? manualBoundaryDraft
      : {
          ...projectEditBoundary,
          source: "amap_consumer_page"
        };
  const activeBoundaryOverride = hasManualBoundaryClear
    ? {
        source: "local_project_editor",
        source_detail: "manual_boundary_clear",
        source_type: "manual_boundary_clear",
        source_candidate_id: null
      }
    : hasManualBoundaryDraft
      ? {
          ...manualBoundaryDraft,
          source_type: "manual_boundary_draft",
          source_candidate_id: null
        }
      : {
          ...projectEditBoundary,
          source: "amap_consumer_page",
          source_type: "candidate_select",
          source_candidate_id: selectedBoundaryCandidateId
        };

  const baseBuildings = buildProjectBuildingsFixture(projectId);
  const persistedBuildings = baseBuildings.map((building) => {
    const override = buildingPointDrafts.find(
      (item) => item?.building_id === building.building_id
    );
    if (!override) {
      return building;
    }

    return {
      ...building,
      building_name: override.building_name ?? building.building_name,
      point_latitude_gcj02: override.latitude_gcj02,
      point_longitude_gcj02: override.longitude_gcj02,
      point_source: "local_project_editor_manual_drag"
    };
  });
  const createdBuildings = buildingPointDrafts
    .filter((item) => item?.is_new)
    .map((item, index) => ({
      building_id: `${projectId}:manual-building:${index + 1}`,
      building_name: item.building_name || `新楼栋 ${index + 1}`,
      dongid: null,
      point_latitude_gcj02: item.latitude_gcj02,
      point_longitude_gcj02: item.longitude_gcj02,
      point_source: "local_project_editor_manual_drag",
      sales_status_url: null,
      sort_order: baseBuildings.length + index
    }));

  const currentFields = {
    ...baseEditContext.current_fields,
    ...fieldOverrides
  };

  return buildProjectEditContextFixture(projectId, {
    active_boundary_override: activeBoundaryOverride,
    boundary: effectiveBoundary,
    boundary_draft: manualBoundaryDraft,
    boundary_candidates: [
      {
        candidate_id: "boundary-1",
        display_name: `${projectId} 原始范围`,
        query: `${projectId} 原始范围`,
        source: "baidu_consumer_page",
        confidence: "high",
        geometry_gcj02: projectEditBoundary.geometry_gcj02,
        review_status: deletedBoundaryCandidateIds.includes("boundary-1")
          ? "rejected"
          : "pending"
      },
      {
        candidate_id: "boundary-2",
        display_name: `${projectId} 别名范围`,
        query: `${projectId} 别名范围`,
        source: "amap_consumer_page",
        confidence: "medium",
        geometry_gcj02: {
          coordinate_system: "gcj02",
          point_count: 5,
          closed: true,
          points: [
            { lng: 117.296, lat: 39.196 },
            { lng: 117.306, lat: 39.196 },
            { lng: 117.306, lat: 39.206 },
            { lng: 117.296, lat: 39.206 },
            { lng: 117.296, lat: 39.196 }
          ]
        },
        review_status:
          selectedBoundaryCandidateId === "boundary-2" ? "accepted" : "pending"
      }
    ],
    current_fields: currentFields,
    buildings: [...persistedBuildings, ...createdBuildings],
    current_point: {
      longitude_gcj02: pointDraft.longitude_gcj02,
      latitude_gcj02: pointDraft.latitude_gcj02,
      coordinate_status: "manual_override",
      coordinate_source: "local_project_editor_manual_drag"
    },
    display_name: currentFields.display_name || baseEditContext.display_name,
    selected_boundary_candidate_id: hasManualBoundaryClear ? null : selectedBoundaryCandidateId
  });
}

function mergeOverrideGroup(defaults, overrides = {}) {
  const nextGroup = {
    ...defaults
  };

  Object.entries(overrides || {}).forEach(([key, value]) => {
    if (value !== undefined) {
      nextGroup[key] = value;
    }
  });

  return nextGroup;
}

export function createWorkbenchApi({
  buildingSales = {},
  floorplan = {},
  lease = {},
  project = {},
  scene = {}
} = {}) {
  return {
    buildingSales: mergeOverrideGroup(
      {
        saveEditSession: vi.fn(async (projectId) => buildProjectDetailFixture(projectId))
      },
      buildingSales
    ),
    floorplan: mergeOverrideGroup(
      {
        create: vi.fn(async () => ({})),
        createNote: vi.fn(async () => ({})),
        delete: vi.fn(async () => undefined),
        deleteImage: vi.fn(async () => undefined),
        deleteNote: vi.fn(async () => undefined),
        deletePhoto: vi.fn(async () => undefined),
        saveEditSession: vi.fn(async () => ({})),
        update: vi.fn(async () => ({})),
        updateDecisionTag: vi.fn(async (projectId, floorplanId, payload) => ({
          decision_tag: payload?.decision_tag ?? null,
          decision_tag_counts: {
            follow: 0,
            important: 0,
            sprint: 0
          },
          floorplan_id: floorplanId,
          project_id: projectId
        })),
        updateNote: vi.fn(async () => ({})),
        uploadImage: vi.fn(async () => ({})),
        uploadPhoto: vi.fn(async () => ({}))
      },
      floorplan
    ),
    lease: mergeOverrideGroup(
      {
        acquire: vi.fn(async () => buildLeaseFixture()),
        loadStatus: vi.fn(async () => buildLeaseFixture()),
        release: vi.fn(async () => ({
          active: false,
          released: true
        })),
        renew: vi.fn(async () => buildLeaseFixture())
      },
      lease
    ),
    project: mergeOverrideGroup(
      {
        create: vi.fn(async () => ({
          project_id: "project-created"
        })),
        createNote: vi.fn(async () => ({})),
        deleteNote: vi.fn(async () => ({})),
        loadDetail: vi.fn(async (projectId) => buildProjectDetailFixture(projectId)),
        loadEditContext: vi.fn(async (projectId) =>
          buildProjectEditContextFixture(projectId)
        ),
        loadList: vi.fn(async () => projectListItems),
        saveEditSession: vi.fn(async (projectId, payload) =>
          buildSavedProjectEditContext(projectId, payload)
        ),
        updateNote: vi.fn(async () => ({}))
      },
      project
    ),
    scene: mergeOverrideGroup(
      {
        addMembers: vi.fn(async (sceneId) => buildDecisionSceneDetailFixture(sceneId)),
        copy: vi.fn(async () => buildDecisionSceneDetailFixture("decision-scene:copy-1")),
        create: vi.fn(async () => buildDecisionSceneDetailFixture("decision-scene:new-1")),
        delete: vi.fn(async () => undefined),
        export: vi.fn(async (sceneId) => buildDecisionSceneExportFixture(sceneId)),
        loadDeleteSummary: vi.fn(async (sceneId) =>
          buildDecisionSceneDeleteSummaryFixture(sceneId)
        ),
        loadDetail: vi.fn(async (sceneId) => buildDecisionSceneDetailFixture(sceneId)),
        loadList: vi.fn(async () => buildDecisionSceneListFixture([])),
        removeMembers: vi.fn(async (sceneId) => buildDecisionSceneDetailFixture(sceneId)),
        rename: vi.fn(async (sceneId, payload) =>
          buildDecisionSceneDetailFixture(sceneId, {
            name: payload?.name || "已重命名场景"
          })
        ),
        updateNotes: vi.fn(async (sceneId) => buildDecisionSceneDetailFixture(sceneId)),
        updateScore: vi.fn(async (sceneId) => buildDecisionSceneDetailFixture(sceneId)),
        updateWeights: vi.fn(async (sceneId) => buildDecisionSceneDetailFixture(sceneId))
      },
      scene
    )
  };
}

function buildLegacyWorkbenchApiOverrides(options) {
  return {
    buildingSales: {
      saveEditSession: options.saveProjectBuildingSalesEditSessionMutation
    },
    floorplan: {
      create: options.createProjectFloorplanMutation,
      createNote: options.createProjectFloorplanNoteMutation,
      delete: options.deleteProjectFloorplanMutation,
      deleteImage: options.deleteProjectFloorplanImageMutation,
      deleteNote: options.deleteProjectFloorplanNoteMutation,
      deletePhoto: options.deleteProjectFloorplanPhotoMutation,
      saveEditSession: options.saveProjectFloorplanEditSessionMutation,
      update: options.updateProjectFloorplanMutation,
      updateDecisionTag: options.updateProjectFloorplanDecisionTagMutation,
      updateNote: options.updateProjectFloorplanNoteMutation,
      uploadImage: options.uploadProjectFloorplanImageMutation,
      uploadPhoto: options.uploadProjectFloorplanPhotoMutation
    },
    lease: {
      acquire: options.acquireEditLeaseMutation,
      loadStatus: options.loadEditLeaseStatus,
      release: options.releaseEditLeaseMutation,
      renew: options.renewEditLeaseMutation
    },
    project: {
      create: options.createProjectMutation,
      createNote: options.createProjectNoteMutation,
      deleteNote: options.deleteProjectNoteMutation,
      loadDetail: options.loadProjectDetail,
      loadEditContext: options.loadProjectEditContext,
      loadList: options.loadProjectList,
      saveEditSession: options.saveProjectEditSessionMutation,
      updateNote: options.updateProjectNoteMutation
    },
    scene: {
      addMembers: options.addDecisionSceneMembersMutation,
      copy: options.copyDecisionSceneMutation,
      create: options.createDecisionSceneMutation,
      delete: options.deleteDecisionSceneMutation,
      export: options.exportDecisionSceneMutation,
      loadDeleteSummary: options.loadDecisionSceneDeleteSummary,
      loadDetail: options.loadDecisionSceneDetail,
      loadList: options.loadDecisionSceneList,
      removeMembers: options.removeDecisionSceneMembersMutation,
      rename: options.renameDecisionSceneMutation,
      updateNotes: options.updateDecisionSceneNotesMutation,
      updateScore: options.updateDecisionSceneScoreMutation,
      updateWeights: options.updateDecisionSceneWeightsMutation
    }
  };
}

export function buildWorkbenchAppProps({
  api,
  mapControllerFactory = initializeProjectMap,
  sceneMapControllerFactory = initializeDecisionSceneMap,
  sdkEnv
}) {
  return {
    acquireEditLeaseMutation: api.lease.acquire,
    createProjectMutation: api.project.create,
    addDecisionSceneMembersMutation: api.scene.addMembers,
    copyDecisionSceneMutation: api.scene.copy,
    createDecisionSceneMutation: api.scene.create,
    createProjectFloorplanMutation: api.floorplan.create,
    createProjectFloorplanNoteMutation: api.floorplan.createNote,
    createProjectNoteMutation: api.project.createNote,
    deleteDecisionSceneMutation: api.scene.delete,
    exportDecisionSceneMutation: api.scene.export,
    deleteProjectFloorplanImageMutation: api.floorplan.deleteImage,
    deleteProjectFloorplanMutation: api.floorplan.delete,
    deleteProjectFloorplanNoteMutation: api.floorplan.deleteNote,
    deleteProjectFloorplanPhotoMutation: api.floorplan.deletePhoto,
    deleteProjectNoteMutation: api.project.deleteNote,
    loadDecisionSceneDeleteSummary: api.scene.loadDeleteSummary,
    loadDecisionSceneDetail: api.scene.loadDetail,
    loadDecisionSceneList: api.scene.loadList,
    loadEditLeaseStatus: api.lease.loadStatus,
    loadProjectDetail: api.project.loadDetail,
    loadProjectEditContext: api.project.loadEditContext,
    loadProjectList: api.project.loadList,
    mapControllerFactory,
    sceneMapControllerFactory,
    removeDecisionSceneMembersMutation: api.scene.removeMembers,
    releaseEditLeaseMutation: api.lease.release,
    renameDecisionSceneMutation: api.scene.rename,
    renewEditLeaseMutation: api.lease.renew,
    saveProjectBuildingSalesEditSessionMutation: api.buildingSales.saveEditSession,
    saveProjectEditSessionMutation: api.project.saveEditSession,
    saveProjectFloorplanEditSessionMutation: api.floorplan.saveEditSession,
    sdkEnv,
    updateDecisionSceneNotesMutation: api.scene.updateNotes,
    updateDecisionSceneScoreMutation: api.scene.updateScore,
    updateDecisionSceneWeightsMutation: api.scene.updateWeights,
    updateProjectFloorplanDecisionTagMutation: api.floorplan.updateDecisionTag,
    updateProjectFloorplanMutation: api.floorplan.update,
    updateProjectFloorplanNoteMutation: api.floorplan.updateNote,
    updateProjectNoteMutation: api.project.updateNote,
    uploadProjectFloorplanImageMutation: api.floorplan.uploadImage,
    uploadProjectFloorplanPhotoMutation: api.floorplan.uploadPhoto
  };
}

export function renderWorkbenchApp({
  api: apiOverrides,
  mapControllerFactory = initializeProjectMap,
  sceneMapControllerFactory = initializeDecisionSceneMap,
  sdkEnv = {
    VITE_AMAP_KEY: "demo-key",
    VITE_AMAP_SECURITY_JS_CODE: "demo-security",
    VITE_API_BASE_URL: "http://127.0.0.1:8010"
  },
  viewportWidth = 1280,
  viewportHeight = 844,
  ...legacyOptions
} = {}) {
  setViewportWidth(viewportWidth, viewportHeight);
  resetWorkbenchMapMocks();
  const legacyApiOverrides = buildLegacyWorkbenchApiOverrides(legacyOptions);
  const api = createWorkbenchApi({
    ...legacyApiOverrides,
    ...apiOverrides,
    buildingSales: mergeOverrideGroup(
      legacyApiOverrides.buildingSales,
      apiOverrides?.buildingSales
    ),
    floorplan: mergeOverrideGroup(
      legacyApiOverrides.floorplan,
      apiOverrides?.floorplan
    ),
    lease: mergeOverrideGroup(
      legacyApiOverrides.lease,
      apiOverrides?.lease
    ),
    project: mergeOverrideGroup(
      legacyApiOverrides.project,
      apiOverrides?.project
    ),
    scene: mergeOverrideGroup(
      legacyApiOverrides.scene,
      apiOverrides?.scene
    )
  });
  const appProps = buildWorkbenchAppProps({
    api,
    mapControllerFactory,
    sceneMapControllerFactory,
    sdkEnv
  });

  const renderResult = render(
    <ProjectMapDemoApp {...appProps} />
  );

  return {
    ...renderResult,
    api,
    appProps,
    acquireEditLeaseMutation: api.lease.acquire,
    createProjectMutation: api.project.create,
    createProjectFloorplanMutation: api.floorplan.create,
    createProjectFloorplanNoteMutation: api.floorplan.createNote,
    createProjectNoteMutation: api.project.createNote,
    deleteProjectFloorplanImageMutation: api.floorplan.deleteImage,
    deleteProjectFloorplanMutation: api.floorplan.delete,
    deleteProjectFloorplanNoteMutation: api.floorplan.deleteNote,
    deleteProjectFloorplanPhotoMutation: api.floorplan.deletePhoto,
    deleteProjectNoteMutation: api.project.deleteNote,
    addDecisionSceneMembersMutation: api.scene.addMembers,
    copyDecisionSceneMutation: api.scene.copy,
    createDecisionSceneMutation: api.scene.create,
    deleteDecisionSceneMutation: api.scene.delete,
    exportDecisionSceneMutation: api.scene.export,
    loadDecisionSceneDeleteSummary: api.scene.loadDeleteSummary,
    loadDecisionSceneDetail: api.scene.loadDetail,
    loadDecisionSceneList: api.scene.loadList,
    loadEditLeaseStatus: api.lease.loadStatus,
    loadProjectDetail: api.project.loadDetail,
    loadProjectEditContext: api.project.loadEditContext,
    loadProjectList: api.project.loadList,
    removeDecisionSceneMembersMutation: api.scene.removeMembers,
    releaseEditLeaseMutation: api.lease.release,
    renameDecisionSceneMutation: api.scene.rename,
    renewEditLeaseMutation: api.lease.renew,
    saveProjectBuildingSalesEditSessionMutation: api.buildingSales.saveEditSession,
    saveProjectEditSessionMutation: api.project.saveEditSession,
    saveProjectFloorplanEditSessionMutation: api.floorplan.saveEditSession,
    updateDecisionSceneNotesMutation: api.scene.updateNotes,
    updateDecisionSceneScoreMutation: api.scene.updateScore,
    updateDecisionSceneWeightsMutation: api.scene.updateWeights,
    updateProjectFloorplanDecisionTagMutation: api.floorplan.updateDecisionTag,
    updateProjectFloorplanMutation: api.floorplan.update,
    updateProjectFloorplanNoteMutation: api.floorplan.updateNote,
    updateProjectNoteMutation: api.project.updateNote,
    uploadProjectFloorplanImageMutation: api.floorplan.uploadImage,
    uploadProjectFloorplanPhotoMutation: api.floorplan.uploadPhoto
  };
}
