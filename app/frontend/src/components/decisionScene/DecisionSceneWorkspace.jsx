import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { formatProjectFinishDisplay } from "../../lib/projectFinishDisplay.js";
import {
  DEFAULT_PROJECT_FILTERS,
  applyProjectFilters,
  buildProjectFilterOptions
} from "../../lib/projectWorkbench.js";
import { ProjectDetailCard } from "../ProjectDetailCard.jsx";
import { DecisionSceneMapPanel } from "./DecisionSceneMapPanel.jsx";
import { DecisionSceneToolbarCard } from "./DecisionSceneToolbarCard.jsx";

const HISTORY_LIMIT = 50;
const TABLE_ORIENTATION_STORAGE_KEY = "tj-house.sceneTableOrientation.v1";
const DEFAULT_TABLE_ORIENTATION = "members-columns";
const MATRIX_DIMENSION_RAIL_WIDTH = 184;
const MATRIX_MEMBER_RAIL_WIDTH = 248;
const MATRIX_DATA_COL_WIDTH = 232;
const MATRIX_ROW_MEMBER_RAIL_WIDTH = 228;
const MATRIX_ROW_DATA_COL_WIDTH = 148;
const MATRIX_PROJECT_TONE_COUNT = 10;

function asErrorMessage(error, fallback = "操作失败。") {
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
}

function formatSceneTime(value) {
  if (!value) {
    return "刚刚";
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }

  return date.toLocaleString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    month: "numeric",
    day: "numeric"
  });
}

function formatWeightedTotal(value) {
  const numericValue = Number(value);
  if (!Number.isFinite(numericValue)) {
    return "--";
  }
  return numericValue.toFixed(2);
}

function formatScore(value) {
  if (value === null || value === undefined || value === "") {
    return "";
  }
  const numericValue = Number(value);
  return Number.isFinite(numericValue) ? String(numericValue) : "";
}

function normalizeNoteValue(value) {
  if (value === null || value === undefined) {
    return "";
  }
  return String(value);
}

function readStoredTableOrientation() {
  if (typeof window === "undefined" || !window.localStorage) {
    return DEFAULT_TABLE_ORIENTATION;
  }

  try {
    const storedValue = window.localStorage.getItem(TABLE_ORIENTATION_STORAGE_KEY);
    return storedValue === "members-rows" || storedValue === "members-columns"
      ? storedValue
      : DEFAULT_TABLE_ORIENTATION;
  } catch {
    return DEFAULT_TABLE_ORIENTATION;
  }
}

function persistTableOrientation(value) {
  if (typeof window === "undefined" || !window.localStorage) {
    return;
  }

  try {
    window.localStorage.setItem(TABLE_ORIENTATION_STORAGE_KEY, value);
  } catch {
    // Ignore preference persistence failures.
  }
}

function clampWeight(value) {
  if (!Number.isFinite(value)) {
    return 0;
  }
  return Math.max(0, Math.min(100, value));
}

function formatWeightValue(value) {
  return clampWeight(Number(value)).toFixed(2);
}

function buildWeightDrafts(scene) {
  return Object.fromEntries(
    (Array.isArray(scene?.dimensions) ? scene.dimensions : []).map((dimension) => [
      dimension.dimension_id,
      formatWeightValue(dimension.weight_percent)
    ])
  );
}

function buildSceneNoteDrafts(scene) {
  return {
    scene_note: normalizeNoteValue(scene?.notes?.scene_note)
  };
}

function buildWeightPayload(scene, weightDrafts) {
  return {
    weights: (Array.isArray(scene?.dimensions) ? scene.dimensions : []).map((dimension) => ({
      dimension_id: dimension.dimension_id,
      weight_percent: Number(weightDrafts[dimension.dimension_id] ?? dimension.weight_percent)
    }))
  };
}

function computeWeightTotal(scene, weightDrafts) {
  return (Array.isArray(scene?.dimensions) ? scene.dimensions : []).reduce(
    (total, dimension) =>
      total + Number(weightDrafts[dimension.dimension_id] ?? dimension.weight_percent ?? 0),
    0
  );
}

function buildSelectorProjectGroups(projectDetails, memberFloorplanIds) {
  return (Array.isArray(projectDetails) ? projectDetails : [])
    .map((project) => {
      const floorplans = Array.isArray(project?.media?.floorplans)
        ? project.media.floorplans
        : [];

      return {
        district: project?.district || null,
        floorplans: floorplans.map((floorplan) => ({
          decisionTag: floorplan?.decision_tag || null,
          disabled: memberFloorplanIds.has(floorplan?.floorplan_id),
          finishText: formatProjectFinishDisplay(project),
          floorplanDisplayName:
            floorplan?.layout_name || floorplan?.layout_area_text || floorplan?.floorplan_id,
          floorplanId: floorplan?.floorplan_id || "",
          layoutAreaText: floorplan?.layout_area_text || null,
          layoutStructure: floorplan?.layout_structure || null,
          priceText:
            floorplan?.price_total_effective_text ||
            floorplan?.price_total_text ||
            project?.price_total_text ||
            null,
          projectDisplayName: project?.display_name || project?.project_id || "",
          projectId: project?.project_id || "",
          projectMetroMinutes: project?.metro_commute_minutes ?? null
        })),
        projectDisplayName: project?.display_name || project?.project_id || "",
        projectId: project?.project_id || ""
      };
    })
    .filter((project) => project.projectId && project.floorplans.length > 0);
}

function summarizeSceneProject(project) {
  if (!project) {
    return null;
  }

  const projectId = String(project.project_id || "").trim();
  if (!projectId) {
    return null;
  }

  return {
    display_name: project.display_name || project.project_display_name || projectId,
    district: project.district || project.project_district || null,
    finish_date: project.finish_date || null,
    finish_year: project.finish_year ?? null,
    latitude_gcj02:
      Number.isFinite(Number(project.latitude_gcj02)) ? Number(project.latitude_gcj02) : null,
    longitude_gcj02:
      Number.isFinite(Number(project.longitude_gcj02)) ? Number(project.longitude_gcj02) : null,
    metro_commute_minutes:
      Number.isFinite(Number(project.metro_commute_minutes))
        ? Number(project.metro_commute_minutes)
        : null,
    price_total_text:
      project.price_total_text || project.price_total_effective_text || null,
    project_id: projectId
  };
}

function hydrateSceneProjectContext(scene, browseCandidateProjects) {
  if (!scene || typeof scene !== "object") {
    return scene;
  }

  const projectSeedById = new Map();
  const addProjectSeed = (project) => {
    const normalizedProject = summarizeSceneProject(project);
    if (!normalizedProject?.project_id) {
      return;
    }

    const currentProject = projectSeedById.get(normalizedProject.project_id) || {};
    projectSeedById.set(normalizedProject.project_id, {
      ...currentProject,
      ...normalizedProject
    });
  };

  (Array.isArray(scene.represented_projects) ? scene.represented_projects : []).forEach(
    addProjectSeed
  );
  (Array.isArray(scene.candidate_projects) ? scene.candidate_projects : []).forEach(addProjectSeed);
  (Array.isArray(browseCandidateProjects) ? browseCandidateProjects : []).forEach(addProjectSeed);

  const representedProjects = [];
  const representedProjectIds = new Set();
  (Array.isArray(scene.members) ? scene.members : []).forEach((member) => {
    const projectId = String(member?.project_id || "").trim();
    if (!projectId || representedProjectIds.has(projectId)) {
      return;
    }

    representedProjectIds.add(projectId);
    const seed = projectSeedById.get(projectId) || {};
    representedProjects.push({
      ...seed,
      display_name: member?.project_display_name || seed.display_name || projectId,
      district: member?.project_district || seed.district || null,
      finish_date: member?.finish_date || seed.finish_date || null,
      finish_year: member?.finish_year ?? seed.finish_year ?? null,
      metro_commute_minutes: member?.metro_commute_minutes ?? seed.metro_commute_minutes ?? null,
      project_id: projectId
    });
  });

  const candidateProjects = [];
  const candidateProjectIds = new Set();
  const candidateSources =
    Array.isArray(browseCandidateProjects) && browseCandidateProjects.length > 0
      ? browseCandidateProjects
      : scene.candidate_projects;
  (Array.isArray(candidateSources) ? candidateSources : []).forEach((project) => {
    const normalizedProject = summarizeSceneProject(project);
    if (!normalizedProject?.project_id || candidateProjectIds.has(normalizedProject.project_id)) {
      return;
    }

    candidateProjectIds.add(normalizedProject.project_id);
    candidateProjects.push({
      ...(projectSeedById.get(normalizedProject.project_id) || {}),
      ...normalizedProject
    });
  });

  return {
    ...scene,
    candidate_projects: candidateProjects,
    represented_projects: representedProjects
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

function cloneHistoryEntry(entry) {
  return {
    label: entry.label,
    redo: entry.redo,
    undo: entry.undo
  };
}

function sortSceneMembers(members) {
  return [...(Array.isArray(members) ? members : [])].sort((left, right) => {
    const leftRank = Number(left?.rank);
    const rightRank = Number(right?.rank);
    if (Number.isFinite(leftRank) && Number.isFinite(rightRank) && leftRank !== rightRank) {
      return leftRank - rightRank;
    }

    const leftTotal = Number(left?.weighted_total);
    const rightTotal = Number(right?.weighted_total);
    if (Number.isFinite(leftTotal) && Number.isFinite(rightTotal) && leftTotal !== rightTotal) {
      return rightTotal - leftTotal;
    }

    return String(left?.floorplan_id || "").localeCompare(String(right?.floorplan_id || ""));
  });
}

function getMemberProjectKey(member) {
  return String(
    member?.project_id || member?.project_display_name || member?.floorplan_id || ""
  ).trim();
}

function buildMemberProjectToneMap(members) {
  const projectKeys = [];
  const firstIndexByProject = new Map();
  const adjacencyByProject = new Map();

  members.forEach((member, index) => {
    const projectKey = getMemberProjectKey(member);
    if (!projectKey) {
      return;
    }

    if (!firstIndexByProject.has(projectKey)) {
      firstIndexByProject.set(projectKey, index);
      projectKeys.push(projectKey);
      adjacencyByProject.set(projectKey, new Set());
    }
  });

  for (let index = 1; index < members.length; index += 1) {
    const previousProjectKey = getMemberProjectKey(members[index - 1]);
    const currentProjectKey = getMemberProjectKey(members[index]);
    if (!previousProjectKey || !currentProjectKey || previousProjectKey === currentProjectKey) {
      continue;
    }

    adjacencyByProject.get(previousProjectKey)?.add(currentProjectKey);
    adjacencyByProject.get(currentProjectKey)?.add(previousProjectKey);
  }

  const orderedProjectKeys = [...projectKeys].sort((left, right) => {
    const leftDegree = adjacencyByProject.get(left)?.size || 0;
    const rightDegree = adjacencyByProject.get(right)?.size || 0;
    if (leftDegree !== rightDegree) {
      return rightDegree - leftDegree;
    }

    return (firstIndexByProject.get(left) || 0) - (firstIndexByProject.get(right) || 0);
  });
  const toneByProject = new Map();

  orderedProjectKeys.forEach((projectKey) => {
    const blockedTones = new Set(
      [...(adjacencyByProject.get(projectKey) || [])]
        .map((neighborProjectKey) => toneByProject.get(neighborProjectKey))
        .filter((tone) => Number.isInteger(tone))
    );
    const allTones = Array.from({ length: MATRIX_PROJECT_TONE_COUNT }, (_, index) => index);
    const usedTones = new Set(toneByProject.values());
    const nextTone =
      allTones.find((tone) => !usedTones.has(tone) && !blockedTones.has(tone)) ??
      allTones.find((tone) => !usedTones.has(tone)) ??
      allTones.find((tone) => !blockedTones.has(tone)) ??
      0;
    toneByProject.set(projectKey, nextTone);
  });

  return toneByProject;
}

function buildRepresentedProjectsWithRanks(representedProjects, rankedMembers) {
  const projectSeedById = new Map(
    (Array.isArray(representedProjects) ? representedProjects : [])
      .map((project) => {
        const normalizedProject = summarizeSceneProject(project);
        return normalizedProject?.project_id ? [normalizedProject.project_id, normalizedProject] : null;
      })
      .filter(Boolean)
  );

  const rankedProjects = [];
  const visitedProjectIds = new Set();
  rankedMembers.forEach((member) => {
    const projectId = String(member?.project_id || "").trim();
    if (!projectId || visitedProjectIds.has(projectId)) {
      return;
    }

    visitedProjectIds.add(projectId);
    const seed = projectSeedById.get(projectId) || {};
    rankedProjects.push({
      ...seed,
      display_name: member.project_display_name || seed.display_name || projectId,
      district: member.project_district || seed.district || null,
      latitude_gcj02: seed.latitude_gcj02 ?? null,
      longitude_gcj02: seed.longitude_gcj02 ?? null,
      metro_commute_minutes: member.metro_commute_minutes ?? seed.metro_commute_minutes ?? null,
      project_id: projectId,
      scene_rank: Number(member.rank) || rankedProjects.length + 1,
      scene_rank_label: String(Number(member.rank) || rankedProjects.length + 1),
      top_floorplan_display_name: member.floorplan_display_name || null
    });
  });

  (Array.isArray(representedProjects) ? representedProjects : []).forEach((project) => {
    const normalizedProject = summarizeSceneProject(project);
    if (!normalizedProject?.project_id || visitedProjectIds.has(normalizedProject.project_id)) {
      return;
    }

    rankedProjects.push(normalizedProject);
  });

  return rankedProjects;
}

function buildMemberScoreMaps(members) {
  return new Map(
    members.map((member) => [
      member.floorplan_id,
      new Map(
        (Array.isArray(member.scores) ? member.scores : []).map((score) => [score.dimension_id, score])
      )
    ])
  );
}

function projectDetailHasFloorplan(project, floorplanId) {
  const targetFloorplanId = String(floorplanId || "").trim();
  if (!targetFloorplanId) {
    return false;
  }

  return (Array.isArray(project?.media?.floorplans) ? project.media.floorplans : []).some(
    (floorplan) =>
      String(floorplan?.floorplan_id || "").trim() === targetFloorplanId ||
      String(floorplan?.source_hxid || "").trim() === targetFloorplanId
  );
}

function normalizeToolbarState(state) {
  return {
    active: Boolean(state?.active),
    canRedo: Boolean(state?.canRedo),
    canUndo: Boolean(state?.canUndo),
    isBusy: Boolean(state?.isBusy),
    layoutMode: state?.layoutMode || "table",
    mutationError: state?.mutationError || null,
    mutationLabel: state?.mutationLabel || "",
    onAddMember: state?.onAddMember || null,
    onCopyScene: state?.onCopyScene || null,
    onDeleteScene: state?.onDeleteScene || null,
    onExportScene: state?.onExportScene || null,
    onRedo: state?.onRedo || null,
    onSceneNameChange: state?.onSceneNameChange || null,
    onSaveSceneName: state?.onSaveSceneName || null,
    onSetLayoutMode: state?.onSetLayoutMode || null,
    onSetTableOrientation: state?.onSetTableOrientation || null,
    onUndo: state?.onUndo || null,
    sceneMemberCount: state?.sceneMemberCount || 0,
    sceneName: state?.sceneName || "",
    sceneUpdatedAt: state?.sceneUpdatedAt || null,
    tableOrientation: state?.tableOrientation || DEFAULT_TABLE_ORIENTATION
  };
}

export function DecisionSceneWorkspace({
  activeSceneId,
  addSceneMembersMutation,
  browseCandidateProjects,
  copySceneMutation,
  createSceneMutation,
  deleteSceneMutation,
  env,
  externalSceneSyncState = null,
  exportSceneMutation,
  isMobileViewport = false,
  loadProjectDetailById,
  loadSceneDeleteSummary,
  loadSceneDetail,
  loadSceneList,
  onActiveSceneChange,
  onSceneSnapshotChange,
  onToolbarStateChange = null,
  projectFilterOptions = null,
  projectFilters = DEFAULT_PROJECT_FILTERS,
  removeSceneMembersMutation,
  renameSceneMutation,
  sceneMapControllerFactory,
  selectorProjectCandidates = null,
  updateSceneNotesMutation,
  updateSceneScoreMutation,
  updateSceneWeightsMutation
}) {
  const [sceneListState, setSceneListState] = useState({
    error: null,
    items: [],
    loading: true,
    total: 0
  });
  const [sceneDetailState, setSceneDetailState] = useState({
    error: null,
    loading: false,
    scene: null
  });
  const [mutationState, setMutationState] = useState({
    error: null,
    label: "",
    loading: false
  });
  const [createSceneName, setCreateSceneName] = useState("");
  const [sceneNameDraft, setSceneNameDraft] = useState("");
  const [weightDrafts, setWeightDrafts] = useState({});
  const [sceneNoteDrafts, setSceneNoteDrafts] = useState({
    scene_note: ""
  });
  const [floorplanPreviewState, setFloorplanPreviewState] = useState({
    error: null,
    loading: false,
    member: null,
    project: null,
    request: null,
    requestArmed: false
  });
  const floorplanPreviewRequestRef = useRef(0);
  const [historyBySceneId, setHistoryBySceneId] = useState({});
  const [selectorState, setSelectorState] = useState({
    error: null,
    lockedProjectIds: null,
    loading: false,
    open: false,
    projectDetails: [],
    scopeProjectIds: [],
    selectedFloorplanIds: []
  });
  const [selectorFilters, setSelectorFilters] = useState({
    ...DEFAULT_PROJECT_FILTERS,
    ...projectFilters
  });
  const [layoutMode, setLayoutMode] = useState("table");
  const [sceneSidebarCollapsed, setSceneSidebarCollapsed] = useState(false);
  const [showSceneCandidatesOnMap, setShowSceneCandidatesOnMap] = useState(true);
  const [tableOrientation, setTableOrientation] = useState(readStoredTableOrientation);

  const activeScene = sceneDetailState.scene;
  const activeHistory = historyBySceneId[activeSceneId] || {
    future: [],
    past: []
  };
  const rankedMembers = useMemo(() => sortSceneMembers(activeScene?.members), [activeScene?.members]);
  const projectToneByKey = useMemo(
    () => buildMemberProjectToneMap(rankedMembers),
    [rankedMembers]
  );
  const memberFloorplanIds = useMemo(
    () =>
      new Set(
        (Array.isArray(activeScene?.members) ? activeScene.members : []).map((member) => member.floorplan_id)
      ),
    [activeScene]
  );
  const selectorProjectGroups = useMemo(
    () => buildSelectorProjectGroups(selectorState.projectDetails, memberFloorplanIds),
    [memberFloorplanIds, selectorState.projectDetails]
  );
  const selectorPreviewItems = useMemo(() => {
    const candidateByFloorplanId = new Map();

    selectorProjectGroups.forEach((project) => {
      project.floorplans.forEach((floorplan) => {
        candidateByFloorplanId.set(floorplan.floorplanId, floorplan);
      });
    });

    return selectorState.selectedFloorplanIds
      .map((floorplanId) => candidateByFloorplanId.get(floorplanId))
      .filter(Boolean);
  }, [selectorProjectGroups, selectorState.selectedFloorplanIds]);
  const selectorCandidatePool = useMemo(() => {
    const sourceProjects =
      Array.isArray(selectorProjectCandidates) && selectorProjectCandidates.length > 0
        ? selectorProjectCandidates
        : browseCandidateProjects;

    return Array.isArray(sourceProjects) ? sourceProjects : [];
  }, [browseCandidateProjects, selectorProjectCandidates]);
  const selectorAvailableFilterOptions = useMemo(
    () => projectFilterOptions || buildProjectFilterOptions(selectorCandidatePool),
    [projectFilterOptions, selectorCandidatePool]
  );
  const selectorScopedProjects = useMemo(() => {
    const lockedProjectIds = Array.isArray(selectorState.lockedProjectIds)
      ? selectorState.lockedProjectIds
      : null;
    const sourceProjects = lockedProjectIds
      ? selectorCandidatePool.filter((project) => lockedProjectIds.includes(project.project_id))
      : selectorCandidatePool;

    return applyProjectFilters(sourceProjects, selectorFilters);
  }, [selectorCandidatePool, selectorFilters, selectorState.lockedProjectIds]);
  const selectorScopedProjectIds = useMemo(
    () => [...new Set(selectorScopedProjects.map((project) => project.project_id).filter(Boolean))],
    [selectorScopedProjects]
  );
  const weightTotal = useMemo(
    () => computeWeightTotal(activeScene, weightDrafts),
    [activeScene, weightDrafts]
  );
  const orderedDimensions = useMemo(
    () =>
      [...(Array.isArray(activeScene?.dimensions) ? activeScene.dimensions : [])].sort(
        (left, right) => Number(left?.sort_order ?? 0) - Number(right?.sort_order ?? 0)
      ),
    [activeScene?.dimensions]
  );
  const objectiveDimensions = useMemo(
    () => orderedDimensions.filter((dimension) => dimension.dimension_kind === "objective"),
    [orderedDimensions]
  );
  const memberScoreMaps = useMemo(() => buildMemberScoreMaps(rankedMembers), [rankedMembers]);
  const browseCandidateProjectIds = useMemo(
    () => [...new Set(browseCandidateProjects.map((project) => project.project_id))],
    [browseCandidateProjects]
  );
  const sceneCandidateProjects = Array.isArray(activeScene?.candidate_projects)
    ? activeScene.candidate_projects
    : [];
  const visibleSceneCandidateProjects = showSceneCandidatesOnMap ? sceneCandidateProjects : [];
  const sceneRepresentedProjects = useMemo(
    () => buildRepresentedProjectsWithRanks(activeScene?.represented_projects, rankedMembers),
    [activeScene?.represented_projects, rankedMembers]
  );
  const invalidWeightTotal = Math.abs(weightTotal - 100) > 0.01;
  const selectorUsesLockedScope =
    Array.isArray(selectorState.lockedProjectIds) && selectorState.lockedProjectIds.length > 0;

  const refreshSceneList = useCallback(async () => {
    setSceneListState((current) => ({
      ...current,
      error: null,
      loading: true
    }));

    try {
      const payload = await loadSceneList({ env });
      setSceneListState({
        error: null,
        items: Array.isArray(payload?.items) ? payload.items : [],
        loading: false,
        total: Number(payload?.total) || 0
      });
    } catch (error) {
      setSceneListState({
        error: asErrorMessage(error, "读取决策场景列表失败。"),
        items: [],
        loading: false,
        total: 0
      });
    }
  }, [env, loadSceneList]);

  useEffect(() => {
    void refreshSceneList();
  }, [refreshSceneList]);

  useEffect(() => {
    if (!activeSceneId) {
      setSceneDetailState({
        error: null,
        loading: false,
        scene: null
      });
      return;
    }

    let cancelled = false;

    setSceneDetailState((current) => ({
      error: null,
      loading: true,
      scene:
        current.scene?.scene_id === activeSceneId
          ? current.scene
          : current.scene && current.scene.scene_id !== activeSceneId
            ? null
            : current.scene
    }));

    const loadActiveScene = async () => {
      try {
        const scene = await loadSceneDetail(activeSceneId, {
          candidateProjectIds: browseCandidateProjectIds,
          env
        });
        if (cancelled) {
          return;
        }
        setSceneDetailState({
          error: null,
          loading: false,
          scene: hydrateSceneProjectContext(scene, browseCandidateProjects)
        });
      } catch (error) {
        if (cancelled) {
          return;
        }
        if (error instanceof Error && error.status === 404) {
          onActiveSceneChange(null);
          setSceneDetailState({
            error: null,
            loading: false,
            scene: null
          });
          void refreshSceneList();
          return;
        }
        setSceneDetailState({
          error: asErrorMessage(error, "读取决策场景失败。"),
          loading: false,
          scene: null
        });
      }
    };

    void loadActiveScene();

    return () => {
      cancelled = true;
    };
  }, [
    activeSceneId,
    browseCandidateProjectIds,
    browseCandidateProjects,
    env,
    loadSceneDetail,
    onActiveSceneChange,
    refreshSceneList
  ]);

  useEffect(() => {
    setSceneNameDraft(activeScene?.name || "");
    setWeightDrafts(buildWeightDrafts(activeScene));
    setSceneNoteDrafts(buildSceneNoteDrafts(activeScene));
  }, [activeScene]);

  useEffect(() => {
    onSceneSnapshotChange?.(activeScene || null);
  }, [activeScene, onSceneSnapshotChange]);

  useEffect(() => {
    if (!externalSceneSyncState?.version) {
      return;
    }
    if (!activeSceneId || externalSceneSyncState.sceneId !== activeSceneId) {
      return;
    }
    if (!externalSceneSyncState.scene) {
      return;
    }

    setSceneDetailState({
      error: null,
      loading: false,
      scene: hydrateSceneProjectContext(externalSceneSyncState.scene, browseCandidateProjects)
    });
    void refreshSceneList();
  }, [activeSceneId, browseCandidateProjects, externalSceneSyncState, refreshSceneList]);

  const pushHistoryEntry = useCallback((sceneId, entry) => {
    if (!sceneId || !entry) {
      return;
    }

    setHistoryBySceneId((current) => {
      const currentSceneHistory = current[sceneId] || {
        future: [],
        past: []
      };
      const nextPast = [...currentSceneHistory.past, cloneHistoryEntry(entry)];
      if (nextPast.length > HISTORY_LIMIT) {
        nextPast.splice(0, nextPast.length - HISTORY_LIMIT);
      }

      return {
        ...current,
        [sceneId]: {
          future: [],
          past: nextPast
        }
      };
    });
  }, []);

  const applyMutationResult = useCallback(
    ({ historyEntry = null, scene }) => {
      if (!scene?.scene_id) {
        return;
      }

      if (historyEntry) {
        pushHistoryEntry(scene.scene_id, historyEntry);
      }

      setSceneDetailState({
        error: null,
        loading: false,
        scene: hydrateSceneProjectContext(scene, browseCandidateProjects)
      });
      void refreshSceneList();
    },
    [browseCandidateProjects, pushHistoryEntry, refreshSceneList]
  );

  const runHistoryAction = useCallback(
    async (direction) => {
      if (!activeSceneId) {
        return;
      }

      const currentHistory = historyBySceneId[activeSceneId] || {
        future: [],
        past: []
      };
      const sourceStack = direction === "undo" ? currentHistory.past : currentHistory.future;
      const historyEntry = sourceStack[sourceStack.length - 1];
      if (!historyEntry) {
        return;
      }

      setMutationState({
        error: null,
        label: direction === "undo" ? "撤销场景操作" : "重做场景操作",
        loading: true
      });

      try {
        const scene = direction === "undo" ? await historyEntry.undo() : await historyEntry.redo();

        setHistoryBySceneId((current) => {
          const sceneHistory = current[activeSceneId] || {
            future: [],
            past: []
          };

          if (direction === "undo") {
            return {
              ...current,
              [activeSceneId]: {
                future: [...sceneHistory.future, historyEntry],
                past: sceneHistory.past.slice(0, -1)
              }
            };
          }

          return {
            ...current,
            [activeSceneId]: {
              future: sceneHistory.future.slice(0, -1),
              past: [...sceneHistory.past, historyEntry]
            }
          };
        });

        setMutationState({
          error: null,
          label: "",
          loading: false
        });
        setSceneDetailState({
          error: null,
          loading: false,
          scene: hydrateSceneProjectContext(scene, browseCandidateProjects)
        });
        void refreshSceneList();
      } catch (error) {
        setMutationState({
          error: asErrorMessage(error, "恢复场景状态失败。"),
          label: "",
          loading: false
        });
      }
    },
    [activeSceneId, browseCandidateProjects, historyBySceneId, refreshSceneList]
  );

  const handleCreateScene = useCallback(
    async (event) => {
      event.preventDefault();

      setMutationState({
        error: null,
        label: "创建决策场景",
        loading: true
      });

      try {
        const scene = await createSceneMutation(
          {
            name: createSceneName.trim() || null
          },
          { env }
        );
        setCreateSceneName("");
        setMutationState({
          error: null,
          label: "",
          loading: false
        });
        onActiveSceneChange(scene.scene_id);
        setSceneDetailState({
          error: null,
          loading: false,
          scene: hydrateSceneProjectContext(scene, browseCandidateProjects)
        });
        void refreshSceneList();
      } catch (error) {
        setMutationState({
          error: asErrorMessage(error, "创建决策场景失败。"),
          label: "",
          loading: false
        });
      }
    },
    [
      browseCandidateProjects,
      createSceneMutation,
      createSceneName,
      env,
      onActiveSceneChange,
      refreshSceneList
    ]
  );

  const handleSaveSceneName = useCallback(async () => {
    if (!activeSceneId || !activeScene) {
      return;
    }

    const nextName = sceneNameDraft.trim();
    if (!nextName || nextName === activeScene.name) {
      setSceneNameDraft(activeScene.name || "");
      return;
    }

    setMutationState({
      error: null,
      label: "更新场景名称",
      loading: true
    });

    try {
      const scene = await renameSceneMutation(activeSceneId, { name: nextName }, { env });
      setMutationState({
        error: null,
        label: "",
        loading: false
      });
      applyMutationResult({ scene });
    } catch (error) {
      setMutationState({
        error: asErrorMessage(error, "更新场景名称失败。"),
        label: "",
        loading: false
      });
    }
  }, [activeScene, activeSceneId, applyMutationResult, env, renameSceneMutation, sceneNameDraft]);

  const handleCopyScene = useCallback(async () => {
    if (!activeSceneId || !activeScene) {
      return;
    }

    setMutationState({
      error: null,
      label: "复制决策场景",
      loading: true
    });

    try {
      const scene = await copySceneMutation(activeSceneId, { name: `${activeScene.name} 副本` }, { env });
      setMutationState({
        error: null,
        label: "",
        loading: false
      });
      onActiveSceneChange(scene.scene_id);
      setSceneDetailState({
        error: null,
        loading: false,
        scene: hydrateSceneProjectContext(scene, browseCandidateProjects)
      });
      void refreshSceneList();
    } catch (error) {
      setMutationState({
        error: asErrorMessage(error, "复制决策场景失败。"),
        label: "",
        loading: false
      });
    }
  }, [
    activeScene,
    activeSceneId,
    browseCandidateProjects,
    copySceneMutation,
    env,
    onActiveSceneChange,
    refreshSceneList
  ]);

  const handleDeleteScene = useCallback(async () => {
    if (!activeSceneId) {
      return;
    }

    setMutationState({
      error: null,
      label: "读取删除摘要",
      loading: true
    });

    try {
      const summary = await loadSceneDeleteSummary(activeSceneId, { env });
      const topRankedSummary = Array.isArray(summary?.top_ranked_floorplans)
        ? summary.top_ranked_floorplans
            .slice(0, 3)
            .map((item) => item.floorplan_display_name)
            .join("、")
        : "";
      const confirmed = window.confirm(
        [
          `删除场景「${summary.name}」？`,
          `${summary.member_count || 0} 个户型会一起移除。`,
          topRankedSummary ? `当前前排：${topRankedSummary}` : ""
        ]
          .filter(Boolean)
          .join("\n")
      );

      if (!confirmed) {
        setMutationState({
          error: null,
          label: "",
          loading: false
        });
        return;
      }

      await deleteSceneMutation(activeSceneId, { env });
      const payload = await loadSceneList({ env });
      const nextItems = Array.isArray(payload?.items) ? payload.items : [];
      const nextSceneId = nextItems[0]?.scene_id || null;

      setSceneListState({
        error: null,
        items: nextItems,
        loading: false,
        total: Number(payload?.total) || 0
      });
      setMutationState({
        error: null,
        label: "",
        loading: false
      });
      onActiveSceneChange(nextSceneId);
      if (!nextSceneId) {
        setSceneDetailState({
          error: null,
          loading: false,
          scene: null
        });
      }
    } catch (error) {
      setMutationState({
        error: asErrorMessage(error, "删除决策场景失败。"),
        label: "",
        loading: false
      });
    }
  }, [
    activeSceneId,
    deleteSceneMutation,
    env,
    loadSceneDeleteSummary,
    loadSceneList,
    onActiveSceneChange
  ]);

  const handleExportScene = useCallback(async () => {
    if (!activeSceneId) {
      return;
    }

    setMutationState({
      error: null,
      label: "导出决策场景",
      loading: true
    });

    try {
      const payload = await exportSceneMutation(activeSceneId, { env });
      triggerMarkdownDownload(payload.filename, payload.markdown);
      setMutationState({
        error: null,
        label: "",
        loading: false
      });
    } catch (error) {
      setMutationState({
        error: asErrorMessage(error, "导出决策场景失败。"),
        label: "",
        loading: false
      });
    }
  }, [activeSceneId, env, exportSceneMutation]);

  const handleSaveWeights = useCallback(async () => {
    if (!activeSceneId || !activeScene) {
      return;
    }

    const nextPayload = buildWeightPayload(activeScene, weightDrafts);
    const nextTotal = nextPayload.weights.reduce(
      (total, item) => total + Number(item.weight_percent || 0),
      0
    );

    if (Math.abs(nextTotal - 100) > 0.01) {
      setMutationState({
        error: "权重总和必须为 100.00。",
        label: "",
        loading: false
      });
      return;
    }

    const previousPayload = {
      weights: activeScene.dimensions.map((dimension) => ({
        dimension_id: dimension.dimension_id,
        weight_percent: Number(dimension.weight_percent)
      }))
    };

    setMutationState({
      error: null,
      label: "更新场景权重",
      loading: true
    });

    try {
      const scene = await updateSceneWeightsMutation(activeSceneId, nextPayload, { env });
      setMutationState({
        error: null,
        label: "",
        loading: false
      });
      applyMutationResult({
        historyEntry: {
          label: "更新场景权重",
          redo: () => updateSceneWeightsMutation(activeSceneId, nextPayload, { env }),
          undo: () => updateSceneWeightsMutation(activeSceneId, previousPayload, { env })
        },
        scene
      });
    } catch (error) {
      setMutationState({
        error: asErrorMessage(error, "更新场景权重失败。"),
        label: "",
        loading: false
      });
    }
  }, [
    activeScene,
    activeSceneId,
    applyMutationResult,
    env,
    updateSceneWeightsMutation,
    weightDrafts
  ]);

  const handlePersistSceneNote = useCallback(
    async (fieldKey) => {
      if (!activeSceneId || !activeScene) {
        return;
      }

      const previousValue = normalizeNoteValue(activeScene?.notes?.[fieldKey]);
      const nextValue = normalizeNoteValue(sceneNoteDrafts[fieldKey]);
      if (previousValue === nextValue) {
        return;
      }

      const redoPayload = {
        fields: {
          [fieldKey]: nextValue || null
        }
      };
      const undoPayload = {
        fields: {
          [fieldKey]: previousValue || null
        }
      };

      setMutationState({
        error: null,
        label: "更新场景备注",
        loading: true
      });

      try {
        const scene = await updateSceneNotesMutation(activeSceneId, redoPayload, { env });
        setMutationState({
          error: null,
          label: "",
          loading: false
        });
        applyMutationResult({
          historyEntry: {
            label: "更新场景备注",
            redo: () => updateSceneNotesMutation(activeSceneId, redoPayload, { env }),
            undo: () => updateSceneNotesMutation(activeSceneId, undoPayload, { env })
          },
          scene
        });
      } catch (error) {
        setMutationState({
          error: asErrorMessage(error, "更新场景备注失败。"),
          label: "",
          loading: false
        });
      }
    },
    [activeScene, activeSceneId, applyMutationResult, env, sceneNoteDrafts, updateSceneNotesMutation]
  );

  const handleScoreChange = useCallback(
    async (member, score, nextValue) => {
      if (!activeSceneId) {
        return;
      }

      const previousFinalScore = score.final_score;
      const normalizedNextScore =
        nextValue === "" || nextValue === null || nextValue === undefined ? null : Number(nextValue);

      if (previousFinalScore === normalizedNextScore) {
        return;
      }

      const redoPayload = {
        dimension_id: score.dimension_id,
        final_score: normalizedNextScore,
        floorplan_id: member.floorplan_id,
        note: score.note ?? null,
        score_scope: score.score_scope
      };
      const undoPayload = {
        ...redoPayload,
        final_score: previousFinalScore ?? null,
        note: score.note ?? null
      };

      setMutationState({
        error: null,
        label: "更新场景评分",
        loading: true
      });

      try {
        const scene = await updateSceneScoreMutation(activeSceneId, redoPayload, { env });
        setMutationState({
          error: null,
          label: "",
          loading: false
        });
        applyMutationResult({
          historyEntry: {
            label: "更新场景评分",
            redo: () => updateSceneScoreMutation(activeSceneId, redoPayload, { env }),
            undo: () => updateSceneScoreMutation(activeSceneId, undoPayload, { env })
          },
          scene
        });
      } catch (error) {
        setMutationState({
          error: asErrorMessage(error, "更新场景评分失败。"),
          label: "",
          loading: false
        });
      }
    },
    [activeSceneId, applyMutationResult, env, updateSceneScoreMutation]
  );

  const handleRemoveMember = useCallback(
    async (floorplanId) => {
      if (!activeSceneId || !floorplanId) {
        return;
      }

      const payload = {
        floorplan_ids: [floorplanId]
      };

      setMutationState({
        error: null,
        label: "移除户型",
        loading: true
      });

      try {
        const scene = await removeSceneMembersMutation(activeSceneId, payload, { env });
        setMutationState({
          error: null,
          label: "",
          loading: false
        });
        applyMutationResult({
          historyEntry: {
            label: "移除户型",
            redo: () => removeSceneMembersMutation(activeSceneId, payload, { env }),
            undo: () => addSceneMembersMutation(activeSceneId, payload, { env })
          },
          scene
        });
      } catch (error) {
        setMutationState({
          error: asErrorMessage(error, "移除户型失败。"),
          label: "",
          loading: false
        });
      }
    },
    [activeSceneId, addSceneMembersMutation, applyMutationResult, env, removeSceneMembersMutation]
  );

  const handleOpenSelector = useCallback(
    ({ projectIds = null } = {}) => {
      const lockedProjectIds =
        Array.isArray(projectIds) && projectIds.length > 0
          ? [...new Set(projectIds.map((projectId) => String(projectId || "").trim()).filter(Boolean))]
          : null;

      setSelectorFilters({
        ...DEFAULT_PROJECT_FILTERS,
        ...(lockedProjectIds ? {} : projectFilters)
      });

      setSelectorState({
        error: null,
        lockedProjectIds,
        loading: false,
        open: true,
        projectDetails: [],
        scopeProjectIds: [],
        selectedFloorplanIds: []
      });
    },
    [projectFilters]
  );

  useEffect(() => {
    if (!selectorState.open) {
      return undefined;
    }

    let cancelled = false;
    const scopedProjectIds = selectorScopedProjectIds;

    setSelectorState((current) => ({
      ...current,
      error: null,
      loading: scopedProjectIds.length > 0,
      projectDetails: [],
      scopeProjectIds: scopedProjectIds,
      selectedFloorplanIds: []
    }));

    if (scopedProjectIds.length === 0) {
      return () => {
        cancelled = true;
      };
    }

    void Promise.all(scopedProjectIds.map((projectId) => loadProjectDetailById(projectId)))
      .then((projectDetails) => {
        if (cancelled) {
          return;
        }
        setSelectorState((current) => ({
          ...current,
          error: null,
          loading: false,
          projectDetails: projectDetails.filter(Boolean),
          scopeProjectIds: scopedProjectIds
        }));
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }
        setSelectorState((current) => ({
          ...current,
          error: asErrorMessage(error, "加载候选户型失败。"),
          loading: false,
          projectDetails: [],
          scopeProjectIds: scopedProjectIds
        }));
      });

    return () => {
      cancelled = true;
    };
  }, [loadProjectDetailById, selectorScopedProjectIds, selectorState.open]);

  const handleSelectorFilterChange = useCallback((key, value) => {
    setSelectorFilters((current) => ({
      ...current,
      [key]: value
    }));
  }, []);

  const handleResetSelectorFilters = useCallback(() => {
    setSelectorFilters({
      ...DEFAULT_PROJECT_FILTERS,
      ...projectFilters
    });
  }, [projectFilters]);

  const handleOpenSelectorForCandidateProject = useCallback(
    (project) => {
      const projectId = String(project?.project_id || "").trim();
      if (!projectId) {
        return;
      }

      void handleOpenSelector({
        projectIds: [projectId]
      });
    },
    [handleOpenSelector]
  );

  const handleToggleSelectorFloorplan = useCallback((floorplanId) => {
    setSelectorState((current) => {
      const selectedFloorplanIds = current.selectedFloorplanIds.includes(floorplanId)
        ? current.selectedFloorplanIds.filter((item) => item !== floorplanId)
        : [...current.selectedFloorplanIds, floorplanId];

      return {
        ...current,
        selectedFloorplanIds
      };
    });
  }, []);

  const handleConfirmSelector = useCallback(async () => {
    if (!activeSceneId || selectorState.selectedFloorplanIds.length === 0) {
      return;
    }

    const payload = {
      floorplan_ids: selectorState.selectedFloorplanIds
    };

    setMutationState({
      error: null,
      label: "添加户型到场景",
      loading: true
    });

    try {
      const scene = await addSceneMembersMutation(activeSceneId, payload, { env });
      setMutationState({
        error: null,
        label: "",
        loading: false
      });
      setSelectorState((current) => ({
        ...current,
        open: false,
        selectedFloorplanIds: []
      }));
      applyMutationResult({
        historyEntry: {
          label: "添加户型到场景",
          redo: () => addSceneMembersMutation(activeSceneId, payload, { env }),
          undo: () => removeSceneMembersMutation(activeSceneId, payload, { env })
        },
        scene
      });
    } catch (error) {
      setMutationState({
        error: asErrorMessage(error, "添加户型到场景失败。"),
        label: "",
        loading: false
      });
    }
  }, [
    activeSceneId,
    addSceneMembersMutation,
    applyMutationResult,
    env,
    removeSceneMembersMutation,
    selectorState.selectedFloorplanIds
  ]);

  const handleSceneNameDraftChange = useCallback((nextValue) => {
    setSceneNameDraft(nextValue);
  }, []);

  const handleSetLayoutMode = useCallback((nextMode) => {
    setLayoutMode(nextMode === "map" ? "map" : "table");
  }, []);

  const handleSetTableOrientation = useCallback((nextOrientation) => {
    const normalizedOrientation =
      nextOrientation === "members-rows" ? "members-rows" : "members-columns";
    setTableOrientation(normalizedOrientation);
    persistTableOrientation(normalizedOrientation);
  }, []);

  const handleCloseFloorplanPreview = useCallback(() => {
    floorplanPreviewRequestRef.current += 1;
    setFloorplanPreviewState({
      error: null,
      loading: false,
      member: null,
      project: null,
      request: null,
      requestArmed: false
    });
  }, []);

  const handleOpenMemberFloorplan = useCallback(
    async (member) => {
      const previewRequestId = floorplanPreviewRequestRef.current + 1;
      floorplanPreviewRequestRef.current = previewRequestId;
      const projectId = String(member?.project_id || "").trim();
      const floorplanId = String(member?.floorplan_id || "").trim();

      if (!projectId || !floorplanId) {
        setFloorplanPreviewState({
          error: "这个户型缺少项目或户型编号，暂时无法打开详情。",
          loading: false,
          member,
          project: null,
          request: null,
          requestArmed: false
        });
        return;
      }

      const request = {
        projectId,
        requestId: `scene-floorplan:${floorplanId}:${Date.now()}`,
        room: {
          floorplan_id: floorplanId,
          source_hxid: floorplanId
        }
      };

      setFloorplanPreviewState({
        error: null,
        loading: true,
        member,
        project: null,
        request,
        requestArmed: false
      });

      try {
        const project = await loadProjectDetailById(projectId);

        if (floorplanPreviewRequestRef.current !== previewRequestId) {
          return;
        }

        if (!project || !projectDetailHasFloorplan(project, floorplanId)) {
          setFloorplanPreviewState({
            error: "项目详情里没有找到这个户型。",
            loading: false,
            member,
            project: null,
            request: null,
            requestArmed: false
          });
          return;
        }

        setFloorplanPreviewState({
          error: null,
          loading: false,
          member,
          project,
          request,
          requestArmed: false
        });
      } catch (error) {
        if (floorplanPreviewRequestRef.current !== previewRequestId) {
          return;
        }

        setFloorplanPreviewState({
          error: asErrorMessage(error, "读取户型详情失败。"),
          loading: false,
          member,
          project: null,
          request: null,
          requestArmed: false
        });
      }
    },
    [loadProjectDetailById]
  );

  const handleFloorplanPreviewRequestHandled = useCallback(() => {}, []);

  useEffect(() => {
    if (
      !floorplanPreviewState.project ||
      !floorplanPreviewState.request ||
      floorplanPreviewState.requestArmed
    ) {
      return undefined;
    }

    const timeoutId = window.setTimeout(() => {
      setFloorplanPreviewState((current) =>
        current.project && current.request && !current.requestArmed
          ? {
              ...current,
              requestArmed: true
            }
          : current
      );
    }, 0);

    return () => {
      window.clearTimeout(timeoutId);
    };
  }, [
    floorplanPreviewState.project,
    floorplanPreviewState.request,
    floorplanPreviewState.requestArmed
  ]);

  const toolbarState = useMemo(
    () => ({
      active: Boolean(activeScene),
      canRedo: activeHistory.future.length > 0,
      canUndo: activeHistory.past.length > 0,
      isBusy: mutationState.loading,
      layoutMode,
      mutationError: mutationState.error,
      mutationLabel: mutationState.label,
      onAddMember: () => {
        void handleOpenSelector();
      },
      onCopyScene: () => {
        void handleCopyScene();
      },
      onDeleteScene: () => {
        void handleDeleteScene();
      },
      onExportScene: () => {
        void handleExportScene();
      },
      onRedo: () => {
        void runHistoryAction("redo");
      },
      onSceneNameChange: handleSceneNameDraftChange,
      onSaveSceneName: () => {
        void handleSaveSceneName();
      },
      onSetLayoutMode: handleSetLayoutMode,
      onSetTableOrientation: handleSetTableOrientation,
      onUndo: () => {
        void runHistoryAction("undo");
      },
      sceneMemberCount: activeScene?.member_count || 0,
      sceneName: sceneNameDraft,
      sceneUpdatedAt: activeScene?.updated_at || null,
      tableOrientation
    }),
    [
      activeHistory.future.length,
      activeHistory.past.length,
      activeScene,
      handleCopyScene,
      handleDeleteScene,
      handleExportScene,
      handleOpenSelector,
      handleSaveSceneName,
      handleSceneNameDraftChange,
      handleSetLayoutMode,
      handleSetTableOrientation,
      layoutMode,
      mutationState.error,
      mutationState.label,
      mutationState.loading,
      runHistoryAction,
      sceneNameDraft,
      tableOrientation
    ]
  );

  useEffect(() => {
    onToolbarStateChange?.(toolbarState);
  }, [onToolbarStateChange, toolbarState]);

  useEffect(() => {
    if (!onToolbarStateChange) {
      return undefined;
    }

    return () => {
      onToolbarStateChange(null);
    };
  }, [onToolbarStateChange]);

  const getDimensionRuleText = useCallback(
    (dimension) => {
      const sampleScore =
        rankedMembers
          .map((member) => memberScoreMaps.get(member.floorplan_id)?.get(dimension.dimension_id) || null)
          .find(Boolean) || null;

      return sampleScore?.scoring_rule_text || null;
    },
    [memberScoreMaps, rankedMembers]
  );

  const handleWeightDraftChange = useCallback(
    (dimension, rawValue) => {
      if (rawValue === "") {
        setWeightDrafts((current) => ({
          ...current,
          [dimension.dimension_id]: ""
        }));
        return;
      }

      const nextValue = Number(rawValue);
      if (!Number.isFinite(nextValue)) {
        return;
      }

      setWeightDrafts((current) => ({
        ...current,
        [dimension.dimension_id]:
          nextValue < 0 ? "0" : nextValue > 100 ? "100" : rawValue
      }));
    },
    []
  );

  const handleWeightDraftBlur = useCallback(
    (dimension) => {
      setWeightDrafts((current) => {
        const nextValue = Number(current[dimension.dimension_id]);
        return {
          ...current,
          [dimension.dimension_id]: formatWeightValue(
            clampWeight(Number.isFinite(nextValue) ? nextValue : Number(dimension.weight_percent || 0))
          )
        };
      });
    },
    []
  );

  const handleWeightStep = useCallback(
    (dimension, delta) => {
      setWeightDrafts((current) => {
        const currentValue = Number(current[dimension.dimension_id] ?? dimension.weight_percent ?? 0);
        return {
          ...current,
          [dimension.dimension_id]: formatWeightValue(
            clampWeight((Number.isFinite(currentValue) ? currentValue : 0) + delta)
          )
        };
      });
    },
    []
  );

  const renderWeightEditor = useCallback(
    (dimension) => (
      <div className="scene-matrix-table__weight-edit">
        <div className="scene-weight-stepper">
          <button
            aria-label={`${dimension.label} 权重减少 1`}
            className="scene-weight-stepper__button"
            onClick={() => {
              handleWeightStep(dimension, -1);
            }}
            type="button"
          >
            -
          </button>
          <input
            aria-label={`${dimension.label} 权重`}
            className="detail-card__input"
            inputMode="decimal"
            max="100"
            min="0"
            onBlur={() => {
              handleWeightDraftBlur(dimension);
            }}
            onChange={(event) => {
              handleWeightDraftChange(dimension, event.target.value);
            }}
            step="1"
            type="number"
            value={weightDrafts[dimension.dimension_id] ?? ""}
          />
          <button
            aria-label={`${dimension.label} 权重增加 1`}
            className="scene-weight-stepper__button"
            onClick={() => {
              handleWeightStep(dimension, 1);
            }}
            type="button"
          >
            +
          </button>
        </div>
      </div>
    ),
    [handleWeightDraftBlur, handleWeightDraftChange, handleWeightStep, weightDrafts]
  );

  const renderDimensionSummary = useCallback(
    (dimension) => (
      <div className="scene-matrix-table__dimension-meta">
        <div className="scene-matrix-table__dimension-title">
          <strong>{dimension.label}</strong>
          <span
            className={`scene-matrix-table__dimension-kind scene-matrix-table__dimension-kind--${dimension.dimension_kind}`}
          >
            {dimension.dimension_kind === "objective" ? "客观" : "主观"}
          </span>
        </div>
        <div className="scene-matrix-table__dimension-footer">
          {renderWeightEditor(dimension)}
        </div>
      </div>
    ),
    [renderWeightEditor]
  );

  const renderObjectiveRuleList = useCallback(() => {
    if (objectiveDimensions.length === 0) {
      return null;
    }

    return (
      <details className="scene-rule-disclosure">
        <summary>
          <span>客观规则</span>
          <small>{objectiveDimensions.length} 项</small>
        </summary>
        <div className="scene-rule-disclosure__body">
          {objectiveDimensions.map((dimension) => {
            const ruleText = getDimensionRuleText(dimension);

            return (
              <article className="scene-rule-disclosure__item" key={dimension.dimension_id}>
                <strong>{dimension.label}</strong>
                <p>{ruleText || "按当前数据规则计算。"}</p>
              </article>
            );
          })}
        </div>
      </details>
    );
  }, [getDimensionRuleText, objectiveDimensions]);

  const renderScoreCell = useCallback(
    (member, dimension) => {
      const score = memberScoreMaps.get(member.floorplan_id)?.get(dimension.dimension_id) || null;

      if (!score) {
        return <span className="scene-score-cell__placeholder">--</span>;
      }

      if (dimension.dimension_kind === "objective") {
        return (
          <div className="scene-score-cell scene-score-cell--objective">
            <strong className="scene-score-cell__value">{score.raw_value_text || "待补数据"}</strong>
            <span className="scene-score-cell__divider" aria-hidden="true" />
            <div className="scene-score-cell__score-box">
              <strong>{Number.isFinite(Number(score.final_score)) ? Number(score.final_score) : 0}</strong>
            </div>
          </div>
        );
      }

      return (
        <div className="scene-score-cell scene-score-cell--subjective">
          <label className="scene-score-cell__editor">
            <select
              aria-label={`${member.floorplan_display_name} ${dimension.label} 最终分`}
              className="detail-card__select"
              onChange={(event) => {
                void handleScoreChange(member, score, event.target.value);
              }}
              value={formatScore(score.final_score)}
            >
              <option value="">未设</option>
              {Array.from({ length: 11 }, (_, index) => (
                <option key={`${dimension.dimension_id}:${index}`} value={index}>
                  {index}
                </option>
              ))}
            </select>
          </label>
        </div>
      );
    },
    [handleScoreChange, memberScoreMaps]
  );

  const renderMemberSummary = useCallback(
    (member) => {
      const summaryParts = [member.project_display_name || "项目待补充"].filter(Boolean);

      return (
        <div className="scene-member-summary">
          <div className="scene-member-summary__top">
            <button
              aria-label={`查看 ${member.floorplan_display_name} 户型详情`}
              className="scene-member-summary__preview"
              onClick={() => {
                void handleOpenMemberFloorplan(member);
              }}
              type="button"
            >
              <span className="scene-member-summary__title">
                <span className="scene-member-summary__project-swatch" aria-hidden="true" />
                <span className="scene-member-summary__rank">#{member.rank}</span>
                <strong>{member.floorplan_display_name}</strong>
              </span>
              <span className="scene-member-summary__meta">
                <span>{summaryParts.join(" · ")}</span>
                <span className="scene-member-summary__score">
                  {formatWeightedTotal(member.weighted_total)}
                </span>
              </span>
            </button>
            <button
              aria-label={`移除 ${member.floorplan_display_name}`}
              className="detail-card__tool-button detail-card__tool-button--danger"
              onClick={() => {
                void handleRemoveMember(member.floorplan_id);
              }}
              type="button"
            >
              移除
            </button>
          </div>
        </div>
      );
    },
    [handleOpenMemberFloorplan, handleRemoveMember]
  );

  const getMemberProjectToneClassName = useCallback(
    (member) => {
      const projectKey = getMemberProjectKey(member);
      const tone = projectToneByKey.get(projectKey) ?? 0;
      return `scene-matrix-table__project-tone scene-matrix-table__project-tone--${tone}`;
    },
    [projectToneByKey]
  );

  const renderDecisionMatrix = useCallback(() => {
    if (rankedMembers.length === 0) {
      return (
        <div className="results-empty" role="status">
          <strong>场景里还没有户型</strong>
          <p>点“添加户型”后，会沿用当前项目筛选作为候选范围。</p>
        </div>
      );
    }

    if (tableOrientation === "members-rows") {
      const membersRowsTableWidth =
        MATRIX_ROW_MEMBER_RAIL_WIDTH + orderedDimensions.length * MATRIX_ROW_DATA_COL_WIDTH;
      const matrixStyle = {
        "--scene-matrix-content-width": `${membersRowsTableWidth}px`,
        "--scene-matrix-data-col-width": `${MATRIX_ROW_DATA_COL_WIDTH}px`,
        "--scene-matrix-dimension-rail-width": `${MATRIX_ROW_DATA_COL_WIDTH}px`,
        "--scene-matrix-member-rail-width": `${MATRIX_ROW_MEMBER_RAIL_WIDTH}px`
      };

      return (
        <div className="scene-matrix__scroll">
          <table
            aria-label="户型比较矩阵"
            className="scene-matrix-table scene-matrix-table--members-rows"
            style={matrixStyle}
          >
            <colgroup>
              <col className="scene-matrix-table__member-summary-col" />
              {orderedDimensions.map((dimension) => (
                <col className="scene-matrix-table__dimension-data-col" key={dimension.dimension_id} />
              ))}
              <col className="scene-matrix-table__gutter-col" />
            </colgroup>
            <thead>
              <tr>
                <th className="scene-matrix-table__stub" scope="col">
                  户型
                </th>
                {orderedDimensions.map((dimension) => (
                  <th className="scene-matrix-table__dimension-column" key={dimension.dimension_id} scope="col">
                    {renderDimensionSummary(dimension)}
                  </th>
                ))}
                <th className="scene-matrix-table__gutter-cell" aria-hidden="true" scope="col" />
              </tr>
            </thead>
            <tbody>
              {rankedMembers.map((member, index) => {
                const previousMember = rankedMembers[index - 1] || null;
                const startsProjectRun =
                  index === 0 || getMemberProjectKey(previousMember) !== getMemberProjectKey(member);
                const toneClassName = getMemberProjectToneClassName(member);

                return (
                  <tr
                    className={`scene-matrix-table__project-row ${
                      startsProjectRun ? "scene-matrix-table__project-run-start" : ""
                    } ${toneClassName}`}
                    key={member.floorplan_id}
                  >
                    <th className="scene-matrix-table__member-rowhead" scope="row">
                      {renderMemberSummary(member)}
                    </th>
                    {orderedDimensions.map((dimension) => (
                      <td className="scene-matrix-table__cell" key={`${member.floorplan_id}:${dimension.dimension_id}`}>
                        {renderScoreCell(member, dimension)}
                      </td>
                    ))}
                    <td className="scene-matrix-table__gutter-cell" aria-hidden="true" />
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      );
    }

    const membersColumnsTableWidth = MATRIX_DIMENSION_RAIL_WIDTH + rankedMembers.length * MATRIX_DATA_COL_WIDTH;
    const matrixStyle = {
      "--scene-matrix-content-width": `${membersColumnsTableWidth}px`,
      "--scene-matrix-data-col-width": `${MATRIX_DATA_COL_WIDTH}px`,
      "--scene-matrix-dimension-rail-width": `${MATRIX_DIMENSION_RAIL_WIDTH}px`,
      "--scene-matrix-member-rail-width": `${MATRIX_DATA_COL_WIDTH}px`
    };

    return (
      <div className="scene-matrix__scroll">
        <table
          aria-label="户型比较矩阵"
          className="scene-matrix-table scene-matrix-table--members-columns"
          style={matrixStyle}
        >
          <colgroup>
            <col className="scene-matrix-table__dimension-label-col" />
            {rankedMembers.map((member) => (
              <col className="scene-matrix-table__member-data-col" key={member.floorplan_id} />
            ))}
            <col className="scene-matrix-table__gutter-col" />
          </colgroup>
          <thead>
            <tr>
              <th className="scene-matrix-table__stub" scope="col">
                维度
              </th>
              {rankedMembers.map((member) => (
                <th
                  className={`scene-matrix-table__member-column scene-matrix-table__project-column ${getMemberProjectToneClassName(member)}`}
                  key={member.floorplan_id}
                  scope="col"
                >
                  {renderMemberSummary(member)}
                </th>
              ))}
              <th className="scene-matrix-table__gutter-cell" aria-hidden="true" scope="col" />
            </tr>
          </thead>
          <tbody>
            {orderedDimensions.map((dimension) => (
              <tr key={dimension.dimension_id}>
                <th className="scene-matrix-table__dimension-rowhead" scope="row">
                  {renderDimensionSummary(dimension)}
                </th>
                {rankedMembers.map((member) => (
                  <td
                    className={`scene-matrix-table__cell scene-matrix-table__project-cell ${getMemberProjectToneClassName(member)}`}
                    key={`${member.floorplan_id}:${dimension.dimension_id}`}
                  >
                    {renderScoreCell(member, dimension)}
                  </td>
                ))}
                <td className="scene-matrix-table__gutter-cell" aria-hidden="true" />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }, [
    orderedDimensions,
    getMemberProjectToneClassName,
    rankedMembers,
    renderDimensionSummary,
    renderMemberSummary,
    renderScoreCell,
    tableOrientation
  ]);

  const normalizedToolbarState = normalizeToolbarState(toolbarState);
  const useMapStage =
    activeScene &&
    !sceneDetailState.loading &&
    !sceneDetailState.error &&
    !isMobileViewport;

  const renderSceneMatrixContent = ({ includeFooter = true } = {}) => (
    <div className="scene-matrix-card__content">
      <div className="scene-matrix-card__header">
        <div className="scene-matrix-card__title">
          <h3>比较矩阵</h3>
        </div>
        <div className="scene-table-summary">
          <span>{rankedMembers.length} 户型</span>
          <span>{orderedDimensions.length} 维度</span>
          <span>
            权重合计{" "}
            <strong className={invalidWeightTotal ? "is-error" : ""}>
              {weightTotal.toFixed(2)}
            </strong>
          </span>
          <button
            className="detail-card__save"
            disabled={mutationState.loading || invalidWeightTotal}
            onClick={() => {
              void handleSaveWeights();
            }}
            type="button"
          >
            保存权重
          </button>
        </div>
      </div>

      {invalidWeightTotal ? (
        <p className="scene-inline-error" role="status">
          权重合计需要保持 100.00。
        </p>
      ) : null}

      <div className="scene-matrix-card__body">{renderDecisionMatrix()}</div>

      {includeFooter ? (
        <div className="scene-matrix-card__footer">{renderObjectiveRuleList()}</div>
      ) : null}
    </div>
  );

  const renderSceneNotesContent = () => (
    <>
      <div className="scene-section__header">
        <div>
          <h3>场景备注</h3>
          <p className="scene-inline-hint">记录这次比较的结论、保留项和后续要补看的问题。</p>
        </div>
      </div>
      <textarea
        aria-label="场景备注"
        className="detail-card__textarea"
        onBlur={() => {
          void handlePersistSceneNote("scene_note");
        }}
        onChange={(event) => {
          const nextValue = event.target.value;
          setSceneNoteDrafts((current) => ({
            ...current,
            scene_note: nextValue
          }));
        }}
        placeholder="记录这次比较后的结论、保留项、待补看的问题。"
        rows={5}
        value={sceneNoteDrafts.scene_note ?? ""}
      />
    </>
  );

  const renderSceneSidebarPanel = () => (
    <section
      className={`results-panel results-panel--collapsible scene-sidebar-panel${
        sceneSidebarCollapsed ? " results-panel--collapsed" : ""
      }`}
    >
      <button
        aria-label={sceneSidebarCollapsed ? "展开场景列表" : "收起场景列表"}
        className={`results-panel__collapse${sceneSidebarCollapsed ? " is-collapsed" : ""}`}
        onClick={() => {
          setSceneSidebarCollapsed((current) => !current);
        }}
        type="button"
      >
        <span className="results-panel__collapse-icon" aria-hidden="true" />
      </button>

      {sceneSidebarCollapsed ? null : (
        <>
          <div className="scene-nav__header">
            <div>
              <h2>场景</h2>
              <p className="scene-inline-hint">从当前项目筛选里拉户型进来比较。</p>
            </div>
          </div>

          <form className="scene-create-form scene-create-form--stacked" onSubmit={handleCreateScene}>
            <label className="scene-field">
              <span className="scene-field__label">新场景名称</span>
              <input
                aria-label="新建决策场景名称"
                className="detail-card__input"
                onChange={(event) => {
                  setCreateSceneName(event.target.value);
                }}
                placeholder="例如：五月首轮比较"
                type="text"
                value={createSceneName}
              />
            </label>
            <button className="detail-card__save" disabled={mutationState.loading} type="submit">
              新建
            </button>
          </form>

          {sceneListState.error ? (
            <p className="scene-inline-error" role="status">
              {sceneListState.error}
            </p>
          ) : null}

          <div className="scene-list" aria-label="决策场景列表">
            {sceneListState.loading ? (
              <div className="results-empty" role="status">
                <strong>正在读取场景列表</strong>
              </div>
            ) : sceneListState.items.length === 0 ? (
              <div className="results-empty" role="status">
                <strong>还没有决策场景</strong>
                <p>先建一个场景，再开始拉户型进来比较。</p>
              </div>
            ) : (
              sceneListState.items.map((scene) => (
                <button
                  className={`scene-list-item${scene.scene_id === activeSceneId ? " is-selected" : ""}`}
                  key={scene.scene_id}
                  onClick={() => {
                    onActiveSceneChange(scene.scene_id);
                  }}
                  type="button"
                >
                  <div className="scene-list-item__header">
                    <strong>{scene.name}</strong>
                    <span>{scene.member_count} 户型</span>
                  </div>
                  <p className="scene-list-item__meta">更新于 {formatSceneTime(scene.updated_at)}</p>
                  <p className="scene-list-item__empty">
                    {Array.isArray(scene.top_ranked_floorplans) && scene.top_ranked_floorplans.length > 0
                      ? `当前第 1 名：${scene.top_ranked_floorplans[0].floorplan_display_name}`
                      : "还没有比较结果"}
                  </p>
                </button>
              ))
            )}
          </div>
        </>
      )}
    </section>
  );

  const renderSceneMapLegend = () => (
    <div className="scene-map-legend" aria-label="场景地图图例">
      <span className="scene-map-legend__item is-member">
        已入场 {sceneRepresentedProjects.length}
      </span>
      <button
        aria-label={showSceneCandidatesOnMap ? "隐藏候选项目" : "显示候选项目"}
        aria-pressed={showSceneCandidatesOnMap}
        className={`scene-map-legend__item scene-map-legend__button is-candidate${
          showSceneCandidatesOnMap ? "" : " is-muted"
        }`}
        disabled={sceneCandidateProjects.length === 0}
        onClick={() => {
          setShowSceneCandidatesOnMap((current) => !current);
        }}
        type="button"
      >
        候选 {sceneCandidateProjects.length}
      </button>
    </div>
  );

  const sceneMapSummaryText = showSceneCandidatesOnMap
    ? "已入场项目按当前排序编号；点击候选项目可以直接补成员。"
    : "已入场项目按当前排序编号；候选项目已在图例中隐藏。";

  const renderFloorplanPreviewHost = () => {
    const previewMember = floorplanPreviewState.member;
    const previewTitle = previewMember?.floorplan_display_name || "户型详情";
    const previewProjectName = previewMember?.project_display_name || "项目详情";
    const showPreviewStatus = floorplanPreviewState.loading || floorplanPreviewState.error;

    if (!showPreviewStatus && !floorplanPreviewState.project) {
      return null;
    }

    return (
      <>
        {showPreviewStatus ? (
          <div className="scene-floorplan-preview-status" role="presentation">
            <section
              aria-label="户型详情读取状态"
              aria-modal="true"
              className="scene-floorplan-preview-status__card"
              role="dialog"
            >
              <div>
                <strong>{floorplanPreviewState.loading ? "正在读取户型详情" : "户型详情暂不可用"}</strong>
                <p>
                  {floorplanPreviewState.loading
                    ? `${previewProjectName} · ${previewTitle}`
                    : floorplanPreviewState.error}
                </p>
              </div>
              <button
                aria-label="关闭户型详情"
                className="detail-card__close"
                onClick={handleCloseFloorplanPreview}
                type="button"
              >
                ×
              </button>
            </section>
          </div>
        ) : null}

        {floorplanPreviewState.project ? (
          <div className="scene-floorplan-preview-host" aria-hidden="true">
            <ProjectDetailCard
              floorplanOpenRequest={
                floorplanPreviewState.requestArmed ? floorplanPreviewState.request : null
              }
              onFloorplanOverlayClose={handleCloseFloorplanPreview}
              onFloorplanOpenRequestHandled={handleFloorplanPreviewRequestHandled}
              project={floorplanPreviewState.project}
              projectCount={rankedMembers.length}
            />
          </div>
        ) : null}
      </>
    );
  };

  return (
    <section
      aria-label="决策场景工作区"
      className={`scene-shell${isMobileViewport ? " scene-shell--mobile" : ""}${
        sceneSidebarCollapsed && !isMobileViewport ? " scene-shell--sidebar-collapsed" : ""
      }${useMapStage ? " scene-shell--map-stage" : ""}`}
    >
      {!useMapStage ? <aside className="scene-shell__sidebar">{renderSceneSidebarPanel()}</aside> : null}

      <div className="scene-shell__main">
        {isMobileViewport ? (
          <section className="scene-panel scene-panel--toolbar scene-panel--toolbar-plain">
            <DecisionSceneToolbarCard {...normalizedToolbarState} variant="mobile" />
          </section>
        ) : null}

        {useMapStage ? (
          <section className="scene-map-stage" aria-label="决策场景地图">
            <DecisionSceneMapPanel
              candidateProjects={visibleSceneCandidateProjects}
              mapControllerFactory={sceneMapControllerFactory}
              onSelectCandidateProject={handleOpenSelectorForCandidateProject}
              panelMode="stage"
              representedProjects={sceneRepresentedProjects}
              sceneId={activeScene.scene_id}
            />

            <div className="scene-map-stage__overlay">
              <div
                className={`scene-map-stage__panel scene-map-stage__panel--scenes${
                  sceneSidebarCollapsed ? " scene-map-stage__panel--scenes-collapsed" : ""
                }`}
              >
                {renderSceneSidebarPanel()}
              </div>

              {layoutMode === "table" ? (
                <div className="scene-map-stage__panel scene-map-stage__panel--matrix">
                  <section className="detail-card scene-panel scene-map-stage__matrix-card">
                    {renderSceneMatrixContent()}
                  </section>
                </div>
              ) : (
                <div className="scene-map-stage__panel scene-map-stage__panel--summary">
                  <div>
                    <h3>项目地图</h3>
                    <p>{sceneMapSummaryText}</p>
                  </div>
                  {renderSceneMapLegend()}
                </div>
              )}
            </div>
          </section>
        ) : sceneDetailState.loading ? (
          <section className="detail-card scene-panel scene-panel--placeholder" role="status">
            <h2>读取决策场景中</h2>
          </section>
        ) : sceneDetailState.error ? (
          <section className="detail-card scene-panel scene-panel--placeholder" role="status">
            <h2>{sceneDetailState.error}</h2>
          </section>
        ) : !activeScene ? (
          <section className="detail-card scene-panel scene-panel--placeholder">
            <h2>先从左侧打开一个决策场景</h2>
            <p className="detail-card__body">项目筛选会保留在“项目”里，回去以后可以继续调整，再回来补成员。</p>
          </section>
        ) : (
          <>
            <section className="detail-card scene-panel">
              {layoutMode === "table" ? (
                renderSceneMatrixContent()
              ) : (
                <>
                  <div className="scene-section__header scene-section__header--workspace">
                    <div>
                      <h3>项目地图</h3>
                      <p className="scene-inline-hint">{sceneMapSummaryText}</p>
                    </div>
                    {renderSceneMapLegend()}
                  </div>

                  <DecisionSceneMapPanel
                    candidateProjects={visibleSceneCandidateProjects}
                    mapControllerFactory={sceneMapControllerFactory}
                    onSelectCandidateProject={handleOpenSelectorForCandidateProject}
                    panelMode={isMobileViewport ? "mobile" : "workspace"}
                    representedProjects={sceneRepresentedProjects}
                    sceneId={activeScene.scene_id}
                  />
                </>
              )}
            </section>

            <section className="detail-card scene-panel">
              {renderSceneNotesContent()}
            </section>
          </>
        )}
      </div>

      {renderFloorplanPreviewHost()}

      {selectorState.open ? (
        <div className="scene-selector" role="dialog" aria-label="添加决策场景成员">
          <div className="scene-selector__shell">
            <header className="scene-selector__header">
              <div>
                <p className="detail-card__eyebrow">Floorplan Selector</p>
                <h2>添加户型到决策场景</h2>
                <p className="scene-inline-hint">
                  {selectorUsesLockedScope
                    ? "当前候选已收窄到单个项目。已经在场景内的户型会保留显示，但不能重复加入。"
                    : "默认继承“项目”里的筛选；这里改筛选只影响本次添加，不会改动项目页。"}
                </p>
              </div>
              <button
                className="detail-card__tool-button"
                onClick={() => {
                  setSelectorState((current) => ({
                    ...current,
                    open: false
                  }));
                }}
                type="button"
              >
                关闭
              </button>
            </header>

            <section className="scene-selector__filters" aria-label="候选项目筛选">
              <label className="scene-selector__filter-field scene-selector__filter-field--search">
                <span>搜索</span>
                <input
                  aria-label="候选项目搜索"
                  disabled={selectorUsesLockedScope}
                  onChange={(event) => {
                    handleSelectorFilterChange("searchQuery", event.target.value);
                  }}
                  placeholder="项目、别名、地址"
                  type="search"
                  value={selectorFilters.searchQuery}
                />
              </label>

              <label className="scene-selector__filter-field">
                <span>区域</span>
                <select
                  aria-label="候选项目区域"
                  disabled={selectorUsesLockedScope}
                  onChange={(event) => {
                    handleSelectorFilterChange("district", event.target.value);
                  }}
                  value={selectorFilters.district}
                >
                  <option value="all">全部区域</option>
                  {(selectorAvailableFilterOptions.districts || []).map((district) => (
                    <option key={district} value={district}>
                      {district}
                    </option>
                  ))}
                </select>
              </label>

              <label className="scene-selector__filter-field">
                <span>销售状态</span>
                <select
                  aria-label="候选项目销售状态"
                  disabled={selectorUsesLockedScope}
                  onChange={(event) => {
                    handleSelectorFilterChange("saleStatus", event.target.value);
                  }}
                  value={selectorFilters.saleStatus}
                >
                  <option value="all">全部状态</option>
                  {(selectorAvailableFilterOptions.saleStatuses || []).map((saleStatus) => (
                    <option key={saleStatus} value={saleStatus}>
                      {saleStatus}
                    </option>
                  ))}
                </select>
              </label>

              <label className="scene-selector__filter-field">
                <span>户型标记</span>
                <select
                  aria-label="候选项目户型标记"
                  disabled={selectorUsesLockedScope}
                  onChange={(event) => {
                    handleSelectorFilterChange("decisionTag", event.target.value);
                  }}
                  value={selectorFilters.decisionTag}
                >
                  {(selectorAvailableFilterOptions.decisionTags || []).map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>

              <label className="scene-selector__filter-field">
                <span>交付年份</span>
                <select
                  aria-label="候选项目交付年份"
                  disabled={selectorUsesLockedScope}
                  onChange={(event) => {
                    handleSelectorFilterChange("finishYear", event.target.value);
                  }}
                  value={selectorFilters.finishYear}
                >
                  <option value="all">全部年份</option>
                  {(selectorAvailableFilterOptions.finishYears || []).map((finishYear) => (
                    <option key={finishYear} value={String(finishYear)}>
                      {finishYear}
                    </option>
                  ))}
                </select>
              </label>

              <label className="scene-selector__filter-field">
                <span>单价下限</span>
                <input
                  aria-label="候选项目单价下限"
                  disabled={selectorUsesLockedScope}
                  inputMode="numeric"
                  onChange={(event) => {
                    handleSelectorFilterChange("priceUnitMin", event.target.value);
                  }}
                  placeholder="30000"
                  type="number"
                  value={selectorFilters.priceUnitMin}
                />
              </label>

              <label className="scene-selector__filter-field">
                <span>单价上限</span>
                <input
                  aria-label="候选项目单价上限"
                  disabled={selectorUsesLockedScope}
                  inputMode="numeric"
                  onChange={(event) => {
                    handleSelectorFilterChange("priceUnitMax", event.target.value);
                  }}
                  placeholder="45000"
                  type="number"
                  value={selectorFilters.priceUnitMax}
                />
              </label>

              <button
                className="detail-card__tool-button"
                disabled={selectorUsesLockedScope}
                onClick={handleResetSelectorFilters}
                type="button"
              >
                重置为项目筛选
              </button>
              <span className="scene-selector__filter-count">
                {selectorState.scopeProjectIds.length} 项目
              </span>
            </section>

            <div className="scene-selector__body">
              <section className="scene-selector__candidates">
                {selectorState.loading ? (
                  <div className="results-empty" role="status">
                    <strong>正在读取候选户型</strong>
                  </div>
                ) : selectorState.error ? (
                  <div className="results-empty" role="status">
                    <strong>{selectorState.error}</strong>
                  </div>
                ) : selectorProjectGroups.length === 0 ? (
                  <div className="results-empty" role="status">
                    <strong>当前筛选下没有候选户型</strong>
                    <p>可以直接在上方调整搜索和项目筛选条件。</p>
                  </div>
                ) : (
                  selectorProjectGroups.map((project) => (
                    <section className="scene-selector__project" key={project.projectId}>
                      <header className="scene-selector__project-header">
                        <strong>{project.projectDisplayName}</strong>
                        <span>{project.district || "区域待补充"}</span>
                      </header>
                      <div className="scene-selector__floorplan-list">
                        {project.floorplans.map((floorplan) => {
                          const checked = selectorState.selectedFloorplanIds.includes(
                            floorplan.floorplanId
                          );

                          return (
                            <label
                              className={`scene-selector__floorplan${
                                floorplan.disabled ? " is-disabled" : ""
                              }`}
                              key={floorplan.floorplanId}
                            >
                              <input
                                checked={checked}
                                disabled={floorplan.disabled}
                                onChange={() => {
                                  handleToggleSelectorFloorplan(floorplan.floorplanId);
                                }}
                                type="checkbox"
                              />
                              <div>
                                <strong>{floorplan.floorplanDisplayName}</strong>
                                <p>
                                  {floorplan.layoutStructure || "户型结构待补充"} ·{" "}
                                  {floorplan.layoutAreaText || "面积待补充"} ·{" "}
                                  {floorplan.priceText || "总价待补充"}
                                </p>
                                <p>
                                  通勤 {floorplan.projectMetroMinutes ?? "--"} min · 交付{" "}
                                  {floorplan.finishText || "待补充"}
                                  {floorplan.disabled ? " · 已在场景内" : ""}
                                </p>
                              </div>
                            </label>
                          );
                        })}
                      </div>
                    </section>
                  ))
                )}
              </section>

              <aside className="scene-selector__preview">
                <div className="scene-section__header">
                  <div>
                    <p className="detail-card__eyebrow">Preview</p>
                    <h3>待加入户型</h3>
                  </div>
                  <strong>{selectorPreviewItems.length}</strong>
                </div>

                {selectorPreviewItems.length === 0 ? (
                  <div className="results-empty" role="status">
                    <strong>还没有选中户型</strong>
                  </div>
                ) : (
                  <ul className="scene-selector__preview-list">
                    {selectorPreviewItems.map((item) => (
                      <li key={item.floorplanId}>
                        <span>{item.projectDisplayName}</span>
                        <span>{item.floorplanDisplayName}</span>
                        <span>{item.priceText || "总价待补充"}</span>
                      </li>
                    ))}
                  </ul>
                )}

                <div className="scene-selector__preview-actions">
                  <button
                    className="detail-card__save"
                    disabled={selectorPreviewItems.length === 0 || mutationState.loading}
                    onClick={() => {
                      void handleConfirmSelector();
                    }}
                    type="button"
                  >
                    加入场景
                  </button>
                </div>
              </aside>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
