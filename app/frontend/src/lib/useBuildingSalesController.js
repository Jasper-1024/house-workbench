import { useCallback, useEffect, useState } from "react";
import { asError } from "./errors.js";
import { getBuildingStatusMeta } from "./projectBuildingSummary.js";
import {
  EDIT_SCOPE_BUILDING_SALES,
  isBuildingSalesEditScope
} from "./workbenchEditScopes.js";

function buildIdleBuildingSalesEditorState() {
  return {
    draftStatusByRoomId: {},
    enabled: false,
    error: null,
    loading: false
  };
}

function toggleEditableBuildingSalesStatus(currentStatusCode) {
  switch (currentStatusCode) {
    case "available":
      return "sold";
    case "sold":
      return "pending";
    case "pending":
      return "available";
    default:
      return "available";
  }
}

export function useBuildingSalesController({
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
}) {
  const [buildingSalesEditorState, setBuildingSalesEditorState] = useState(
    buildIdleBuildingSalesEditorState
  );

  const clearBuildingSalesEditorError = useCallback(() => {
    setBuildingSalesEditorState((current) =>
      current.error
        ? {
            ...current,
            error: null
          }
        : current
    );
  }, []);

  const resetBuildingSalesEditorState = useCallback((overrides = {}) => {
    setBuildingSalesEditorState({
      ...buildIdleBuildingSalesEditorState(),
      ...overrides
    });
  }, []);

  useEffect(() => {
    if (selectedProjectId && selectedBuildingId !== null) {
      return;
    }
    resetBuildingSalesEditorState();
  }, [resetBuildingSalesEditorState, selectedBuildingId, selectedProjectId]);

  const handleEnterBuildingSalesEditMode = useCallback(async () => {
    if (!selectedProjectId) {
      return false;
    }

    clearBuildingSalesEditorError();
    if (activeEditScope && !isBuildingSalesEditScope(activeEditScope)) {
      setBuildingSalesEditorState((current) => ({
        ...current,
        error: new Error("请先退出当前编辑模式。")
      }));
      return false;
    }

    const acquired =
      editLeaseState.active && isBuildingSalesEditScope(activeEditScope)
        ? true
        : await acquireLeaseForScope(EDIT_SCOPE_BUILDING_SALES, selectedProjectId);
    if (!acquired) {
      return false;
    }

    setBuildingSalesEditorState((current) => ({
      ...current,
      enabled: true,
      error: null,
      loading: false
    }));
    return true;
  }, [
    acquireLeaseForScope,
    activeEditScope,
    clearBuildingSalesEditorError,
    editLeaseState.active,
    selectedProjectId
  ]);

  const handleExitBuildingSalesEditMode = useCallback(async () => {
    resetBuildingSalesEditorState();
    if (editLeaseStateRef.current.active && isBuildingSalesEditScope(activeEditScopeRef.current)) {
      await releaseActiveLease();
    }
  }, [activeEditScopeRef, editLeaseStateRef, releaseActiveLease, resetBuildingSalesEditorState]);

  const handleToggleBuildingSalesRoomStatus = useCallback(
    (room) => {
      const buildingRoomId = String(room?.building_room_id || "").trim();
      if (!buildingRoomId) {
        return;
      }

      clearBuildingSalesEditorError();
      setBuildingSalesEditorState((current) => {
        const sourceRoom = selectedProjectBuildingRoomsById.get(buildingRoomId) || room;
        const sourceStatusCode = getBuildingStatusMeta(sourceRoom).code;
        const currentStatusCode =
          current.draftStatusByRoomId[buildingRoomId] || sourceStatusCode;
        const nextStatusCode = toggleEditableBuildingSalesStatus(currentStatusCode);
        const nextDraftStatusByRoomId = {
          ...current.draftStatusByRoomId
        };
        if (nextStatusCode === sourceStatusCode) {
          delete nextDraftStatusByRoomId[buildingRoomId];
        } else {
          nextDraftStatusByRoomId[buildingRoomId] = nextStatusCode;
        }
        return {
          ...current,
          draftStatusByRoomId: nextDraftStatusByRoomId,
          error: null
        };
      });
    },
    [clearBuildingSalesEditorError, selectedProjectBuildingRoomsById]
  );

  const handleSaveBuildingSalesEditSession = useCallback(async () => {
    if (!selectedProjectId || buildingSalesEditorState.loading) {
      return;
    }

    const roomUpdates = Object.entries(buildingSalesEditorState.draftStatusByRoomId)
      .map(([buildingRoomId, statusCode]) => {
        const room = selectedProjectBuildingRoomsById.get(buildingRoomId);
        if (!room) {
          return null;
        }
        return {
          building_room_id: buildingRoomId,
          status_code: statusCode
        };
      })
      .filter(Boolean);

    if (roomUpdates.length === 0) {
      setBuildingSalesEditorState((current) => ({
        ...current,
        draftStatusByRoomId: {},
        error: null,
        loading: false
      }));
      return;
    }

    setBuildingSalesEditorState((current) => ({
      ...current,
      error: null,
      loading: true
    }));

    try {
      const nextDetail = await saveProjectBuildingSalesEditSessionMutation(
        selectedProjectId,
        {
          room_updates: roomUpdates
        },
        buildProtectedProjectMutationOptions(selectedProjectId)
      );
      applyProjectDetailPayload(nextDetail);
      setBuildingSalesEditorState((current) => ({
        ...current,
        draftStatusByRoomId: {},
        enabled: true,
        error: null,
        loading: false
      }));
    } catch (error) {
      setBuildingSalesEditorState((current) => ({
        ...current,
        error: asError(error),
        loading: false
      }));
    }
  }, [
    applyProjectDetailPayload,
    buildProtectedProjectMutationOptions,
    buildingSalesEditorState.draftStatusByRoomId,
    buildingSalesEditorState.loading,
    saveProjectBuildingSalesEditSessionMutation,
    selectedProjectBuildingRoomsById,
    selectedProjectId
  ]);

  return {
    buildingSalesEditorState,
    clearBuildingSalesEditorError,
    handleEnterBuildingSalesEditMode,
    handleExitBuildingSalesEditMode,
    handleSaveBuildingSalesEditSession,
    handleToggleBuildingSalesRoomStatus,
    resetBuildingSalesEditorState,
    setBuildingSalesEditorState
  };
}
