import { useCallback, useEffect, useRef, useState } from "react";
import { asError } from "./errors.js";

export function useProjectEditSession({
  buildProjectEditDraft,
  buildProjectEditSessionPayload,
  buildProjectLoadResult,
  buildDraftPoint,
  buildLocalProjectDraftEditContext,
  clearLocalProjectDraft,
  createProjectMutation,
  createProtectionOptions,
  createProjectSaveOptions,
  getProjectDetail,
  inferDistrictBoundaryNameByPoint,
  isLocalProjectDraftId,
  localProjectDraft,
  loadProjectEditContext,
  loadProjectList,
  mergeEditContextIntoProject,
  projectEditMode,
  projectEditDraftsEqual,
  removeProjectDetailCacheEntry,
  saveProjectEditSessionMutation,
  selectedProject,
  selectedProjectId,
  setProjectEditMode,
  setProjectLoadResult,
  setSelectedProjectId,
  stableSdkEnv,
  updateProjectDetail
}) {
  const localDraftEditContext =
    localProjectDraft?.editContext?.project_id === selectedProjectId
      ? localProjectDraft.editContext
      : null;
  const selectedProjectIsLocalDraft =
    Boolean(selectedProjectId) &&
    selectedProjectId === (localProjectDraft?.project?.project_id ?? null);
  const [projectEditContext, setProjectEditContext] = useState(null);
  const [projectEditDraft, setProjectEditDraft] = useState(null);
  const [projectEditLoadState, setProjectEditLoadState] = useState({
    error: null,
    loading: false
  });
  const [projectEditMutationState, setProjectEditMutationState] = useState({
    error: null,
    loading: false
  });
  const projectEditHistoryRef = useRef([]);

  const resetProjectEditHistory = useCallback(() => {
    projectEditHistoryRef.current = [];
  }, []);

  const clearProjectEditLoadState = useCallback(() => {
    setProjectEditLoadState((current) => {
      if (!current.loading && !current.error) {
        return current;
      }

      return {
        error: null,
        loading: false
      };
    });
  }, []);

  const clearProjectEditMutationState = useCallback(({ preserveLoading = false } = {}) => {
    setProjectEditMutationState((current) => {
      if (preserveLoading && current.loading) {
        return current;
      }
      if (!current.loading && !current.error) {
        return current;
      }

      return {
        error: null,
        loading: false
      };
    });
  }, []);

  const clearProjectEditMutationError = useCallback(() => {
    clearProjectEditMutationState();
  }, [clearProjectEditMutationState]);

  const clearProjectEditSessionState = useCallback(({ preserveMutationLoading = false } = {}) => {
    setProjectEditContext(null);
    setProjectEditDraft(null);
    resetProjectEditHistory();
    clearProjectEditLoadState();
    clearProjectEditMutationState({
      preserveLoading: preserveMutationLoading
    });
  }, [
    clearProjectEditLoadState,
    clearProjectEditMutationState,
    resetProjectEditHistory
  ]);

  const beginProjectEditDraftSession = useCallback((editContext, project = null) => {
    setProjectEditContext(null);
    setProjectEditDraft(buildProjectEditDraft(editContext, project));
    resetProjectEditHistory();
    setProjectEditLoadState({
      error: null,
      loading: false
    });
    setProjectEditMutationState({
      error: null,
      loading: false
    });
  }, [buildProjectEditDraft, resetProjectEditHistory]);

  const updateProjectEditDraft = useCallback((updater, { recordHistory = true } = {}) => {
    setProjectEditDraft((current) => {
      const nextDraft =
        typeof updater === "function" ? updater(current) : updater;

      if (projectEditDraftsEqual(current, nextDraft)) {
        return current;
      }

      if (recordHistory && current) {
        projectEditHistoryRef.current.push(structuredClone(current));
        if (projectEditHistoryRef.current.length > 100) {
          projectEditHistoryRef.current.shift();
        }
      }

      return structuredClone(nextDraft);
    });
  }, [projectEditDraftsEqual]);

  const handleUndoProjectEdit = useCallback(() => {
    clearProjectEditMutationError();
    setProjectEditDraft((current) => {
      if (!current || projectEditHistoryRef.current.length === 0) {
        return current;
      }

      const previousDraft = projectEditHistoryRef.current.pop();
      return structuredClone(previousDraft);
    });
  }, [clearProjectEditMutationError]);

  const applyProjectEditContext = useCallback((editContext) => {
    const existingProjectDetail = getProjectDetail(editContext.project_id);
    const nextProject =
      mergeEditContextIntoProject(existingProjectDetail, editContext) ||
      existingProjectDetail ||
      null;
    setProjectEditContext(editContext);
    setProjectEditDraft(buildProjectEditDraft(editContext, nextProject));
    resetProjectEditHistory();
    setProjectEditLoadState({
      error: null,
      loading: false
    });
    setProjectEditMutationState({
      error: null,
      loading: false
    });
    updateProjectDetail(editContext.project_id, (existing) =>
      mergeEditContextIntoProject(existing, editContext)
    );
  }, [
    buildProjectEditDraft,
    getProjectDetail,
    mergeEditContextIntoProject,
    resetProjectEditHistory,
    updateProjectDetail
  ]);

  useEffect(() => {
    if (!selectedProjectId || !projectEditMode) {
      clearProjectEditSessionState({
        preserveMutationLoading: true
      });
      return undefined;
    }

    if (isLocalProjectDraftId(selectedProjectId)) {
      setProjectEditContext(null);
      clearProjectEditLoadState();
      clearProjectEditMutationState({
        preserveLoading: true
      });
      return undefined;
    }

    if (projectEditContext?.project_id === selectedProjectId && projectEditDraft) {
      clearProjectEditLoadState();
      return undefined;
    }

    let cancelled = false;
    setProjectEditLoadState({
      error: null,
      loading: true
    });
    setProjectEditMutationState({
      error: null,
      loading: false
    });

    loadProjectEditContext(selectedProjectId, { env: stableSdkEnv })
      .then((editContext) => {
        if (cancelled) {
          return;
        }

        const currentProjectDetail = getProjectDetail(selectedProjectId);
        const mergedProjectDetail =
          mergeEditContextIntoProject(currentProjectDetail, editContext) ||
          currentProjectDetail ||
          null;
        if (mergedProjectDetail) {
          updateProjectDetail(selectedProjectId, () => mergedProjectDetail);
        }
        setProjectEditContext(editContext);
        setProjectEditDraft(buildProjectEditDraft(editContext, mergedProjectDetail));
        resetProjectEditHistory();
        setProjectEditLoadState({
          error: null,
          loading: false
        });
      })
      .catch((error) => {
        if (cancelled) {
          return;
        }

        setProjectEditLoadState({
          error: asError(error),
          loading: false
        });
      });

    return () => {
      cancelled = true;
    };
  }, [
    buildProjectEditDraft,
    clearProjectEditLoadState,
    clearProjectEditMutationState,
    clearProjectEditSessionState,
    getProjectDetail,
    isLocalProjectDraftId,
    loadProjectEditContext,
    mergeEditContextIntoProject,
    projectEditContext?.project_id,
    projectEditDraft,
    projectEditMode,
    selectedProjectId,
    stableSdkEnv,
    resetProjectEditHistory,
    updateProjectDetail
  ]);

  const handleEnterDesktopEditMode = useCallback(async (acquireLeaseForScope, editScopeProject) => {
    clearProjectEditMutationError();
    const acquired = await acquireLeaseForScope(editScopeProject, selectedProjectId);
    if (!acquired) {
      return;
    }

    if (selectedProjectIsLocalDraft && localDraftEditContext) {
      beginProjectEditDraftSession(localDraftEditContext, selectedProject);
    }

    setProjectEditMode(true);
  }, [
    beginProjectEditDraftSession,
    clearProjectEditMutationError,
    localDraftEditContext,
    selectedProject,
    selectedProjectId,
    selectedProjectIsLocalDraft,
    setProjectEditMode
  ]);

  const persistProjectEditSession = useCallback(async () => {
    if (
      !selectedProjectId ||
      !projectEditDraft ||
      projectEditLoadState.loading ||
      projectEditMutationState.loading
    ) {
      return;
    }

    if (isLocalProjectDraftId(selectedProjectId)) {
      const projectPointDraft =
        projectEditDraft.pointDraft ||
        buildDraftPoint(localDraftEditContext?.current_point) ||
        buildDraftPoint(selectedProject);
      if (!projectPointDraft) {
        setProjectEditMutationState({
          error: new Error("缺少主点坐标，无法创建小区。"),
          loading: false
        });
        return;
      }

      const normalizedDistrict = String(projectEditDraft.fields.district || "").trim();
      const draftDistrict =
        normalizedDistrict ||
        inferDistrictBoundaryNameByPoint(projectPointDraft) ||
        null;
      const payload = buildProjectEditSessionPayload(projectEditDraft);

      setProjectEditMutationState({
        error: null,
        loading: true
      });

      try {
        const createdProject = await createProjectMutation(
          {
            district: draftDistrict,
            latitude_gcj02: projectPointDraft.latitude_gcj02,
            longitude_gcj02: projectPointDraft.longitude_gcj02
          },
          createProtectionOptions()
        );
        if (!createdProject?.project_id) {
          throw new Error("创建小区返回缺少 project_id。");
        }

        const nextEditContext = await saveProjectEditSessionMutation(
          createdProject.project_id,
          payload,
          createProjectSaveOptions()
        );
        const nextProjectItems = await loadProjectList({ env: stableSdkEnv });
        const nextResult = buildProjectLoadResult(nextProjectItems);
        if (nextResult.error) {
          throw nextResult.error;
        }

        setProjectLoadResult({
          error: null,
          loading: false,
          projects: nextResult.projects
        });
        removeProjectDetailCacheEntry(createdProject.project_id);
        clearLocalProjectDraft();
        setSelectedProjectId(createdProject.project_id);
        setProjectEditMode(true);
        applyProjectEditContext(nextEditContext);
        return;
      } catch (error) {
        setProjectEditMutationState({
          error: asError(error),
          loading: false
        });
        return;
      }
    }

    setProjectEditMutationState({
      error: null,
      loading: true
    });

    try {
      const nextEditContext = await saveProjectEditSessionMutation(
        selectedProjectId,
        buildProjectEditSessionPayload(projectEditDraft),
        createProtectionOptions(selectedProjectId)
      );
      applyProjectEditContext(nextEditContext);

      setProjectEditMutationState({
        error: null,
        loading: false
      });
      return nextEditContext;
    } catch (error) {
      setProjectEditMutationState({
        error: asError(error),
        loading: false
      });
      return null;
    }
  }, [
    applyProjectEditContext,
    buildDraftPoint,
    buildProjectEditSessionPayload,
    buildProjectLoadResult,
    clearLocalProjectDraft,
    createProjectMutation,
    createProtectionOptions,
    createProjectSaveOptions,
    inferDistrictBoundaryNameByPoint,
    isLocalProjectDraftId,
    localDraftEditContext,
    localProjectDraft,
    loadProjectList,
    projectEditDraft,
    projectEditLoadState.loading,
    projectEditMutationState.loading,
    removeProjectDetailCacheEntry,
    saveProjectEditSessionMutation,
    selectedProject,
    selectedProjectId,
    setProjectEditMode,
    setProjectLoadResult,
    setSelectedProjectId,
    stableSdkEnv,
  ]);

  return {
    applyProjectEditContext,
    beginProjectEditDraftSession,
    clearProjectEditLoadState,
    clearProjectEditMutationError,
    clearProjectEditMutationState,
    clearProjectEditSessionState,
    handleEnterDesktopEditMode,
    handleUndoProjectEdit,
    persistProjectEditSession,
    projectEditContext,
    projectEditDraft,
    projectEditLoadState,
    projectEditMutationState,
    resetProjectEditHistory,
    setProjectEditMutationState,
    updateProjectEditDraft
  };
}
