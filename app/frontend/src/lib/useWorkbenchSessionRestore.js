import { useEffect, useRef, useState } from "react";
import { EDIT_SCOPE_PROJECT } from "./workbenchEditScopes.js";
import { updateWorkbenchSessionState } from "./workbenchSessionState.js";

export function useWorkbenchSessionRestore({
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
  projectLoadResultLoading,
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
}) {
  const [pendingSelectedBuildingRestoreId, setPendingSelectedBuildingRestoreId] = useState(
    () => initialWorkbenchSessionState?.selectedBuildingId ?? null
  );
  const [pendingWorkbenchSessionRestore, setPendingWorkbenchSessionRestore] = useState(
    () => initialWorkbenchSessionState
  );
  const restoringWorkbenchSessionRef = useRef(false);
  const workbenchRestoreDisposedRef = useRef(false);
  const [suppressRestoredSelectionMapFocus, setSuppressRestoredSelectionMapFocus] =
    useState(
      () =>
        Boolean(
          initialWorkbenchSessionState?.mapViewport &&
            initialWorkbenchSessionState?.selectedProjectId
        )
    );

  useEffect(() => {
    return () => {
      workbenchRestoreDisposedRef.current = true;
    };
  }, []);

  useEffect(() => {
    if (
      !pendingWorkbenchSessionRestore ||
      selectedProjectId ||
      projectLoadResultLoading ||
      restoringWorkbenchSessionRef.current
    ) {
      return;
    }

    const restoreProjectId = pendingWorkbenchSessionRestore.selectedProjectId;
    if (!restoreProjectId || isLocalProjectDraftId(restoreProjectId)) {
      setSuppressRestoredSelectionMapFocus(false);
      updateWorkbenchSessionState((current) =>
        current
          ? {
              ...current,
              floorplan: null,
              projectEditMode: false,
              selectedProjectId: null
            }
          : null
      );
      setPendingWorkbenchSessionRestore(null);
      return;
    }

    const targetProjectExists = projects.some(
      (project) => project.project_id === restoreProjectId
    );
    if (!targetProjectExists) {
      setSuppressRestoredSelectionMapFocus(false);
      updateWorkbenchSessionState((current) =>
        current
          ? {
              ...current,
              floorplan: null,
              projectEditMode: false,
              selectedProjectId: null
            }
          : null
      );
      setPendingWorkbenchSessionRestore(null);
      return;
    }

    restoringWorkbenchSessionRef.current = true;

    const restoreSelection = async () => {
      const shouldRestoreProjectEdit = Boolean(pendingWorkbenchSessionRestore.projectEditMode);
      const canRestoreProjectEdit = shouldRestoreProjectEdit
        ? await renewLeaseForScope(EDIT_SCOPE_PROJECT, restoreProjectId)
        : false;

      if (workbenchRestoreDisposedRef.current) {
        return;
      }

      setSelectedProjectId(restoreProjectId);
      setProjectEditMode(canRestoreProjectEdit);
      if (shouldRestoreProjectEdit && !canRestoreProjectEdit) {
        updateWorkbenchSessionState((current) =>
          current?.selectedProjectId === restoreProjectId
            ? {
                ...current,
                projectEditMode: false
              }
            : current
        );
      }
      if (isMobileViewport) {
        setMobileSheetMode(pendingWorkbenchSessionRestore.mobileSheetMode || "detail");
        setMobileSheetHeight((current) =>
          Math.min(
            Math.max(
              Math.max(current ?? 0, mobileSheetHeights.medium),
              mobileSheetHeights.collapsed
            ),
            mobileSheetHeights.expanded
          )
        );
      }
      setPendingWorkbenchSessionRestore(null);
      restoringWorkbenchSessionRef.current = false;
    };

    restoreSelection();
  }, [
    isLocalProjectDraftId,
    isMobileViewport,
    mobileSheetHeights,
    pendingWorkbenchSessionRestore,
    projectLoadResultLoading,
    projects,
    renewLeaseForScope,
    selectedProjectId,
    setMobileSheetHeight,
    setMobileSheetMode,
    setProjectEditMode,
    setSelectedProjectId
  ]);

  useEffect(() => {
    if (pendingWorkbenchSessionRestore && !selectedProjectId) {
      return;
    }

    updateWorkbenchSessionState((current) => ({
      activeSceneId:
        activeWorkspace === "scene" && activeSceneId ? activeSceneId : null,
      activeWorkspace,
      filters,
      floorplan:
        !selectedProjectId || selectedProjectIsLocalDraft
          ? null
          : current?.floorplan?.projectId === selectedProjectId
          ? current.floorplan
          : null,
      mapViewport,
      mobileSheetMode:
        !selectedProjectId || selectedProjectIsLocalDraft
          ? "results"
          : mobileSheetMode,
      poiSearch: poiSearchState.activeQuery
        ? {
            activeQuery: poiSearchState.activeQuery,
            selectedResultId: poiSearchState.selectedResultId || null
          }
        : null,
      projectEditMode:
        !selectedProjectId || selectedProjectIsLocalDraft
          ? false
          : Boolean(projectEditMode),
      selectedBuildingId:
        !selectedProjectId || selectedProjectIsLocalDraft ? null : selectedBuildingId,
      selectedProjectId:
        !selectedProjectId || selectedProjectIsLocalDraft ? null : selectedProjectId,
      showProjectBuildings
    }));
  }, [
    activeSceneId,
    activeWorkspace,
    filters,
    mapViewport,
    mobileSheetMode,
    pendingWorkbenchSessionRestore,
    poiSearchState.activeQuery,
    poiSearchState.selectedResultId,
    projectEditMode,
    selectedBuildingId,
    selectedProjectId,
    selectedProjectIsLocalDraft,
    showProjectBuildings
  ]);

  useEffect(() => {
    if (!pendingSelectedBuildingRestoreId) {
      return;
    }

    if (!selectedProjectId) {
      if (!pendingWorkbenchSessionRestore) {
        setPendingSelectedBuildingRestoreId(null);
      }
      return;
    }

    if (selectedProjectIsLocalDraft) {
      setPendingSelectedBuildingRestoreId(null);
      return;
    }

    if (!hasLoadedSelectedProjectDetail) {
      return;
    }

    const buildingExists = selectedProjectBuildings.some(
      (building) => building.building_id === pendingSelectedBuildingRestoreId
    );
    setSelectedBuildingId(buildingExists ? pendingSelectedBuildingRestoreId : null);
    setPendingSelectedBuildingRestoreId(null);
  }, [
    hasLoadedSelectedProjectDetail,
    pendingWorkbenchSessionRestore,
    pendingSelectedBuildingRestoreId,
    selectedProjectBuildings,
    selectedProjectId,
    selectedProjectIsLocalDraft,
    setSelectedBuildingId
  ]);

  return {
    pendingSelectedBuildingRestoreId,
    pendingWorkbenchSessionRestore,
    setPendingSelectedBuildingRestoreId,
    setPendingWorkbenchSessionRestore,
    setSuppressRestoredSelectionMapFocus,
    suppressRestoredSelectionMapFocus
  };
}
