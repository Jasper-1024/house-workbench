import { useEffect, useRef, useState } from "react";
import {
  readWorkbenchSessionState,
  updateWorkbenchSessionState
} from "../../lib/workbenchSessionState.js";
import {
  buildFloorplanDraft,
  buildFloorplanImageItems,
  buildFloorplanImageOverlayDrafts,
  buildFloorplanNoteDrafts,
  buildFloorplanPhotoSpotAssignments,
  buildFloorplanSelection,
  buildFloorplanSpotDrafts,
  buildFloorplanTitle,
  getFloorplanLookupKey
} from "./floorplanDomain.js";

function isFloorplanOverlayCompactViewportWidth() {
  if (typeof window === "undefined") {
    return false;
  }

  return window.innerWidth <= 900;
}

function resolveRestoredFloorplanImageIndex(floorplanItem, floorplanSessionState) {
  const imageItems = buildFloorplanImageItems(floorplanItem);
  if (imageItems.length === 0) {
    return null;
  }

  const selectedImageId =
    typeof floorplanSessionState?.selectedImageId === "string"
      ? floorplanSessionState.selectedImageId
      : null;
  const selectedImageSrc =
    typeof floorplanSessionState?.selectedImageSrc === "string"
      ? floorplanSessionState.selectedImageSrc
      : null;
  if (selectedImageId || selectedImageSrc) {
    const restoredImageIndex = imageItems.findIndex(
      (imageItem) =>
        (selectedImageId && imageItem?.image_id === selectedImageId) ||
        (selectedImageSrc && imageItem?.src === selectedImageSrc)
    );
    if (restoredImageIndex >= 0) {
      return restoredImageIndex;
    }
  }

  return Number.isInteger(floorplanSessionState?.activeImageIndex) &&
    floorplanSessionState.activeImageIndex >= 0
    ? floorplanSessionState.activeImageIndex
    : null;
}

export function useProjectDetailFloorplanState({
  detailError,
  detailLoading,
  floorplanEditor,
  project
}) {
  const [previewMedia, setPreviewMedia] = useState(null);
  const [selectedFloorplan, setSelectedFloorplan] = useState(null);
  const [floorplanSummaryEditing, setFloorplanSummaryEditing] = useState(false);
  const [floorplanSummaryDrafts, setFloorplanSummaryDrafts] = useState([]);
  const [deletedFloorplanIds, setDeletedFloorplanIds] = useState([]);
  const [floorplanOverlayEditing, setFloorplanOverlayEditing] = useState(false);
  const [floorplanOverlayDraft, setFloorplanOverlayDraft] = useState(null);
  const [deletedOverlayImageIds, setDeletedOverlayImageIds] = useState([]);
  const [deletedOverlayPhotoIds, setDeletedOverlayPhotoIds] = useState([]);
  const [deletedOverlayNoteIds, setDeletedOverlayNoteIds] = useState([]);
  const [overlayImageDrafts, setOverlayImageDrafts] = useState({});
  const [overlayNoteDrafts, setOverlayNoteDrafts] = useState([]);
  const [overlayPhotoSpotAssignments, setOverlayPhotoSpotAssignments] = useState({});
  const [overlaySpotDrafts, setOverlaySpotDrafts] = useState([]);
  const [newFloorplanNoteBody, setNewFloorplanNoteBody] = useState("");
  const [selectedFloorplanContextItems, setSelectedFloorplanContextItems] = useState([]);
  const [selectedFloorplanLeadPhotoId, setSelectedFloorplanLeadPhotoId] = useState(null);
  const [selectedFloorplanReturnBuildingId, setSelectedFloorplanReturnBuildingId] =
    useState(null);
  const [selectedFloorplanSpotId, setSelectedFloorplanSpotId] = useState(null);
  const [mobileFloorplanPanelTab, setMobileFloorplanPanelTab] = useState("info");
  const [mobileFloorplanPointEditMode, setMobileFloorplanPointEditMode] =
    useState(false);
  const [showUnlinkedFloorplanContent, setShowUnlinkedFloorplanContent] = useState(false);
  const [floorplanOverlayCompactViewport, setFloorplanOverlayCompactViewport] =
    useState(isFloorplanOverlayCompactViewportWidth);
  const [restoredFloorplanViewState, setRestoredFloorplanViewState] = useState(null);
  const floorplanImageOverlayDragRef = useRef(null);
  const floorplanImageOverlayScaleRef = useRef(null);
  const preserveUnlinkedFloorplanContentRef = useRef(false);
  const floorplanSpotDragRef = useRef(null);
  const floorplanSpotRotateRef = useRef(null);
  const layoutUploadInputRef = useRef(null);
  const reviewUploadInputRef = useRef(null);
  const photoUploadInputRef = useRef(null);
  const photoCameraInputRef = useRef(null);
  const handledFloorplanOpenRequestRef = useRef(null);
  const overlayEditSeedRef = useRef(null);
  const pendingFloorplanViewRestoreRef = useRef(null);
  const [pendingFloorplanSessionRestore, setPendingFloorplanSessionRestore] =
    useState(null);
  const [floorplanSessionHydrated, setFloorplanSessionHydrated] = useState(false);
  const projectHasResolvedMedia = Boolean(
    project &&
      typeof project === "object" &&
      Object.prototype.hasOwnProperty.call(project, "media")
  );

  useEffect(() => {
    setPreviewMedia(null);
    setSelectedFloorplan(null);
    setFloorplanSummaryEditing(false);
    setFloorplanSummaryDrafts([]);
    setDeletedFloorplanIds([]);
    setFloorplanOverlayEditing(false);
    setFloorplanOverlayDraft(null);
    setDeletedOverlayImageIds([]);
    setDeletedOverlayPhotoIds([]);
    setDeletedOverlayNoteIds([]);
    setOverlayImageDrafts({});
    setOverlayNoteDrafts([]);
    setOverlayPhotoSpotAssignments({});
    setOverlaySpotDrafts([]);
    setNewFloorplanNoteBody("");
    setSelectedFloorplanContextItems([]);
    setSelectedFloorplanLeadPhotoId(null);
    setSelectedFloorplanReturnBuildingId(null);
    setSelectedFloorplanSpotId(null);
    setMobileFloorplanPanelTab("info");
    setMobileFloorplanPointEditMode(false);
    setShowUnlinkedFloorplanContent(false);
    setRestoredFloorplanViewState(null);
    setFloorplanSessionHydrated(false);
    pendingFloorplanViewRestoreRef.current = null;
  }, [project?.project_id]);

  useEffect(() => {
    if (!selectedFloorplan) {
      setMobileFloorplanPanelTab("info");
      setMobileFloorplanPointEditMode(false);
      pendingFloorplanViewRestoreRef.current = null;
      return;
    }

    const pendingViewRestore = pendingFloorplanViewRestoreRef.current;
    const matchesPendingViewRestore = Boolean(
      pendingViewRestore &&
        ((pendingViewRestore.selectedFloorplanId &&
          selectedFloorplan.item?.floorplan_id === pendingViewRestore.selectedFloorplanId) ||
          (pendingViewRestore.selectedFloorplanLookupKey &&
            selectedFloorplan.lookupKey === pendingViewRestore.selectedFloorplanLookupKey))
    );

    if (matchesPendingViewRestore) {
      setMobileFloorplanPanelTab(
        pendingViewRestore.mobilePanelTab === "spot" ? "spot" : "info"
      );
      setSelectedFloorplanSpotId(pendingViewRestore.selectedSpotId || null);
      setSelectedFloorplanLeadPhotoId(pendingViewRestore.selectedLeadPhotoId || null);
      setSelectedFloorplanReturnBuildingId(pendingViewRestore.returnBuildingId || null);
      setShowUnlinkedFloorplanContent(Boolean(pendingViewRestore.showUnlinkedContent));
      pendingFloorplanViewRestoreRef.current = null;
    } else {
      setMobileFloorplanPanelTab("info");
    }

    setMobileFloorplanPointEditMode(false);
  }, [selectedFloorplan?.lookupKey]);

  useEffect(() => {
    const handleResize = () => {
      setFloorplanOverlayCompactViewport(isFloorplanOverlayCompactViewportWidth());
    };

    window.addEventListener("resize", handleResize);
    return () => {
      window.removeEventListener("resize", handleResize);
    };
  }, []);

  useEffect(() => {
    if (!selectedFloorplan || !Array.isArray(project?.media?.floorplans)) {
      return;
    }

    const nextIndex = project.media.floorplans.findIndex(
      (item, index) => getFloorplanLookupKey(item, index) === selectedFloorplan.lookupKey
    );

    if (nextIndex < 0) {
      setSelectedFloorplan(null);
      return;
    }

    const nextItem = project.media.floorplans[nextIndex];
    const nextLookupKey = getFloorplanLookupKey(nextItem, nextIndex);
    const nextTitle = buildFloorplanTitle(nextItem, nextIndex);
    setSelectedFloorplan((current) => {
      if (!current) {
        return current;
      }

      if (
        current.lookupKey === nextLookupKey &&
        current.item === nextItem &&
        current.title === nextTitle
      ) {
        return current;
      }

      return {
        ...current,
        item: nextItem,
        lookupKey: nextLookupKey,
        title: nextTitle
      };
    });
  }, [project?.media?.floorplans, selectedFloorplan?.lookupKey]);

  useEffect(() => {
    if (!project?.project_id) {
      setPendingFloorplanSessionRestore(null);
      setFloorplanSessionHydrated(true);
      return;
    }

    const pendingSessionState = readWorkbenchSessionState();
    if (pendingSessionState?.selectedProjectId !== project.project_id) {
      setPendingFloorplanSessionRestore(null);
      setFloorplanSessionHydrated(true);
      return;
    }

    setPendingFloorplanSessionRestore(pendingSessionState.floorplan || null);
    setFloorplanSessionHydrated(true);
  }, [project?.project_id]);

  useEffect(() => {
    if (!pendingFloorplanSessionRestore || !project?.project_id) {
      return;
    }

    let cancelled = false;
    const restoreEditMode = floorplanEditor?.onRestoreEditMode;

    const restoreFloorplanSession = async () => {
      const hasFloorplanSelection =
        pendingFloorplanSessionRestore.selectedFloorplanId ||
        pendingFloorplanSessionRestore.selectedFloorplanLookupKey;
      if (!hasFloorplanSelection) {
        const shouldRestoreSummary = Boolean(pendingFloorplanSessionRestore.summaryEditing);
        const canRestoreSummary = shouldRestoreSummary
          ? (await restoreEditMode?.("summary")) === true
          : false;
        if (cancelled) {
          return;
        }
        setFloorplanSummaryEditing(canRestoreSummary);
        setFloorplanOverlayEditing(false);
        setMobileFloorplanPointEditMode(false);
        setPendingFloorplanSessionRestore(null);
        return;
      }

      if (!Array.isArray(project?.media?.floorplans)) {
        if (detailLoading || (!projectHasResolvedMedia && !detailError)) {
          return;
        }
        updateWorkbenchSessionState((current) =>
          current?.selectedProjectId === project.project_id
            ? {
                ...current,
                floorplan: null
              }
            : current
        );
        setPendingFloorplanSessionRestore(null);
        return;
      }

      if (project.media.floorplans.length === 0) {
        updateWorkbenchSessionState((current) =>
          current?.selectedProjectId === project.project_id
            ? {
                ...current,
                floorplan: null
              }
            : current
        );
        setPendingFloorplanSessionRestore(null);
        return;
      }

      const restoreIndex = project.media.floorplans.findIndex((item, index) => {
        if (
          pendingFloorplanSessionRestore.selectedFloorplanId &&
          item?.floorplan_id === pendingFloorplanSessionRestore.selectedFloorplanId
        ) {
          return true;
        }

        return (
          pendingFloorplanSessionRestore.selectedFloorplanLookupKey &&
          getFloorplanLookupKey(item, index) ===
            pendingFloorplanSessionRestore.selectedFloorplanLookupKey
        );
      });
      if (restoreIndex < 0) {
        updateWorkbenchSessionState((current) =>
          current?.selectedProjectId === project.project_id
            ? {
                ...current,
                floorplan: null
              }
            : current
        );
        setPendingFloorplanSessionRestore(null);
        return;
      }

      const shouldRestoreOverlay = Boolean(pendingFloorplanSessionRestore.overlayEditing);
      const canRestoreOverlay = shouldRestoreOverlay
        ? (await restoreEditMode?.("overlay")) === true
        : false;
      if (cancelled) {
        return;
      }

      const restoredFloorplanItem = project.media.floorplans[restoreIndex];
      const restoredImageIndex = resolveRestoredFloorplanImageIndex(
        restoredFloorplanItem,
        pendingFloorplanSessionRestore
      );
      const nextRestoredViewState = {
        ...pendingFloorplanSessionRestore,
        activeImageIndex: restoredImageIndex
      };

      setFloorplanSummaryEditing(false);
      pendingFloorplanViewRestoreRef.current = nextRestoredViewState;
      setRestoredFloorplanViewState(nextRestoredViewState);
      setSelectedFloorplan(
        buildFloorplanSelection(
          restoredFloorplanItem,
          restoreIndex,
          restoredImageIndex
        )
      );
      setFloorplanOverlayEditing(canRestoreOverlay);
      setPendingFloorplanSessionRestore(null);
    };

    restoreFloorplanSession();
    return () => {
      cancelled = true;
    };
  }, [
    detailError,
    detailLoading,
    floorplanEditor?.onRestoreEditMode,
    pendingFloorplanSessionRestore,
    projectHasResolvedMedia,
    project?.media?.floorplans,
    project?.project_id
  ]);

  useEffect(() => {
    if (!project?.project_id) {
      return;
    }

    updateWorkbenchSessionState((current) => {
      const selectedProjectId = current?.selectedProjectId || project.project_id;
      if (selectedProjectId !== project.project_id) {
        return current;
      }

      if (
        !floorplanSessionHydrated &&
        !selectedFloorplan &&
        !floorplanSummaryEditing
      ) {
        return current;
      }

      if (
        pendingFloorplanSessionRestore &&
        !selectedFloorplan &&
        !floorplanSummaryEditing
      ) {
        return current;
      }

      const nextFloorplanState =
        selectedFloorplan || floorplanSummaryEditing
          ? {
              ...((current?.floorplan?.projectId === project.project_id &&
              ((selectedFloorplan &&
                ((current.floorplan.selectedFloorplanId &&
                  current.floorplan.selectedFloorplanId ===
                    selectedFloorplan?.item?.floorplan_id) ||
                  (current.floorplan.selectedFloorplanLookupKey &&
                    current.floorplan.selectedFloorplanLookupKey ===
                      selectedFloorplan?.lookupKey))) ||
                (!selectedFloorplan &&
                  floorplanSummaryEditing &&
                  current.floorplan.summaryEditing)))
                ? current.floorplan
                : null),
              overlayEditing: Boolean(selectedFloorplan && floorplanOverlayEditing),
              projectId: project.project_id,
              selectedFloorplanId: selectedFloorplan?.item?.floorplan_id || null,
              selectedFloorplanLookupKey: selectedFloorplan?.lookupKey || null,
              summaryEditing: Boolean(!selectedFloorplan && floorplanSummaryEditing)
            }
          : null;

      return {
        ...(current || {}),
        floorplan: nextFloorplanState,
        mobileSheetMode:
          current?.mobileSheetMode === "results" && nextFloorplanState
            ? "detail"
            : current?.mobileSheetMode,
        projectEditMode: Boolean(current?.projectEditMode),
        selectedProjectId
      };
    });
  }, [
    floorplanSessionHydrated,
    floorplanOverlayEditing,
    floorplanSummaryEditing,
    pendingFloorplanSessionRestore,
    project?.project_id,
    selectedFloorplan?.item?.floorplan_id,
    selectedFloorplan?.lookupKey
  ]);

  useEffect(() => {
    if (!selectedFloorplan || !floorplanOverlayEditing) {
      overlayEditSeedRef.current = null;
      setFloorplanOverlayDraft(null);
      setDeletedOverlayImageIds([]);
      setDeletedOverlayPhotoIds([]);
      setDeletedOverlayNoteIds([]);
      setOverlayImageDrafts({});
      setOverlayNoteDrafts([]);
      setOverlayPhotoSpotAssignments({});
      setOverlaySpotDrafts([]);
      setSelectedFloorplanContextItems([]);
      setShowUnlinkedFloorplanContent(false);
      return;
    }

    const seed = selectedFloorplan.lookupKey || null;
    if (seed && overlayEditSeedRef.current === seed) {
      return;
    }

    if (seed) {
      overlayEditSeedRef.current = seed;
    }

    setFloorplanOverlayDraft(buildFloorplanDraft(selectedFloorplan.item, 0));
    setDeletedOverlayImageIds([]);
    setDeletedOverlayPhotoIds([]);
    setDeletedOverlayNoteIds([]);
    setOverlayImageDrafts(buildFloorplanImageOverlayDrafts(selectedFloorplan.item));
    setOverlayNoteDrafts(buildFloorplanNoteDrafts(selectedFloorplan.item));
    setOverlayPhotoSpotAssignments(
      buildFloorplanPhotoSpotAssignments(selectedFloorplan.item)
    );
    setOverlaySpotDrafts(buildFloorplanSpotDrafts(selectedFloorplan.item));
    setSelectedFloorplanContextItems([]);
    setShowUnlinkedFloorplanContent(false);
  }, [
    floorplanOverlayEditing,
    selectedFloorplan?.lookupKey
  ]);

  useEffect(() => {
    if (floorplanEditor?.leaseActive !== false) {
      return;
    }

    setFloorplanSummaryEditing(false);
    setFloorplanOverlayEditing(false);
    setFloorplanSummaryDrafts([]);
    setFloorplanOverlayDraft(null);
    setDeletedFloorplanIds([]);
    setDeletedOverlayImageIds([]);
    setDeletedOverlayPhotoIds([]);
    setDeletedOverlayNoteIds([]);
    setOverlayImageDrafts({});
    setOverlayNoteDrafts([]);
    setOverlayPhotoSpotAssignments({});
    setOverlaySpotDrafts([]);
    setSelectedFloorplanContextItems([]);
    setSelectedFloorplanReturnBuildingId(null);
    setShowUnlinkedFloorplanContent(false);
    setMobileFloorplanPointEditMode(false);
  }, [floorplanEditor?.leaseActive]);

  useEffect(() => {
    if (!previewMedia && !selectedFloorplan) {
      return undefined;
    }

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        if (previewMedia) {
          setPreviewMedia(null);
          return;
        }
        setSelectedFloorplan(null);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [previewMedia, selectedFloorplan]);

  return {
    deletedFloorplanIds,
    deletedOverlayImageIds,
    deletedOverlayNoteIds,
    deletedOverlayPhotoIds,
    floorplanImageOverlayDragRef,
    floorplanImageOverlayScaleRef,
    floorplanOverlayCompactViewport,
    floorplanOverlayDraft,
    floorplanOverlayEditing,
    floorplanSessionHydrated,
    floorplanSpotDragRef,
    floorplanSpotRotateRef,
    floorplanSummaryDrafts,
    floorplanSummaryEditing,
    handledFloorplanOpenRequestRef,
    layoutUploadInputRef,
    mobileFloorplanPanelTab,
    mobileFloorplanPointEditMode,
    newFloorplanNoteBody,
    overlayImageDrafts,
    overlayNoteDrafts,
    overlayPhotoSpotAssignments,
    overlaySpotDrafts,
    pendingFloorplanSessionRestore,
    photoCameraInputRef,
    photoUploadInputRef,
    preserveUnlinkedFloorplanContentRef,
    previewMedia,
    projectHasResolvedMedia,
    reviewUploadInputRef,
    restoredFloorplanViewState,
    selectedFloorplan,
    selectedFloorplanContextItems,
    selectedFloorplanLeadPhotoId,
    selectedFloorplanReturnBuildingId,
    selectedFloorplanSpotId,
    setDeletedFloorplanIds,
    setDeletedOverlayImageIds,
    setDeletedOverlayNoteIds,
    setDeletedOverlayPhotoIds,
    setFloorplanOverlayCompactViewport,
    setFloorplanOverlayDraft,
    setFloorplanOverlayEditing,
    setFloorplanSessionHydrated,
    setFloorplanSummaryDrafts,
    setFloorplanSummaryEditing,
    setMobileFloorplanPanelTab,
    setMobileFloorplanPointEditMode,
    setNewFloorplanNoteBody,
    setOverlayImageDrafts,
    setOverlayNoteDrafts,
    setOverlayPhotoSpotAssignments,
    setOverlaySpotDrafts,
    setPendingFloorplanSessionRestore,
    setPreviewMedia,
    setRestoredFloorplanViewState,
    setSelectedFloorplan,
    setSelectedFloorplanContextItems,
    setSelectedFloorplanLeadPhotoId,
    setSelectedFloorplanReturnBuildingId,
    setSelectedFloorplanSpotId,
    setShowUnlinkedFloorplanContent,
    showUnlinkedFloorplanContent
  };
}
