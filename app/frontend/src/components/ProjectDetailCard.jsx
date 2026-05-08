import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  readMobileSafeAreaBottom,
  readMobileViewportHeight,
  useMobileSheetController
} from "../lib/mobileSheet.js";
import { updateWorkbenchSessionState } from "../lib/workbenchSessionState.js";
import { parseProjectAliases } from "../lib/projectAliases.js";
import {
  buildProjectMetroSummary,
  createEmptyMetroCommuteTargetDraft
} from "../lib/projectTransitSummary.js";
import {
  buildProjectSalesHeadline,
  buildProjectSalesSummary,
  buildProjectFloorplanSalesSummary,
  findProjectFloorplanMatch
} from "../lib/projectBuildingSummary.js";
import { FloorplanOverlayPanel } from "./projectDetail/FloorplanOverlayPanel.jsx";
import { FloorplanSummarySection } from "./projectDetail/FloorplanSummarySection.jsx";
import { ProjectNotesSection } from "./projectDetail/ProjectNotesSection.jsx";
import { ProjectOverviewSection } from "./projectDetail/ProjectOverviewSection.jsx";
import {
  buildFloorplanDerivedState,
  buildFloorplanNoteDrafts as buildDomainFloorplanNoteDrafts
} from "./projectDetail/floorplanDomain.js";
import { useProjectDetailFloorplanState } from "./projectDetail/useProjectDetailFloorplanState.js";

import {
  FLOORPLAN_OVERLAY_PRIMARY_RATIO,
  MOBILE_FLOORPLAN_POINT_EDIT_COLLAPSED_HEIGHT,
  PREVIEW_MAX_SCALE,
  PREVIEW_MIN_SCALE,
  buildComparableFloorplanPayload,
  buildCoordinateInputStrings,
  buildFloorplanContextSelectionKey,
  buildFloorplanDraft,
  buildFloorplanImageItems,
  buildFloorplanImageOverlayDrafts,
  buildFloorplanMutationPayload,
  buildFloorplanNoteDrafts,
  buildFloorplanPhotoSpotAssignments,
  buildFloorplanSelection,
  buildFloorplanSpotDrafts,
  buildFloorplanTitle,
  buildMediaSource,
  buildNewFloorplanDraft,
  buildPhotoTitle,
  buildProjectNoteDrafts,
  clampNumber,
  coordinateInputsEqual,
  createFloorplanSpotDraft,
  findDefaultFloorplanSpotId,
  findPreferredFloorplanImageIndex,
  floorplanPayloadsMatch,
  getFloorplanLookupKey,
  hasMeaningfulFloorplanPayload,
  normalizeFloorplanEditorCapabilities,
  normalizeProjectEditorCapabilities,
  parseCoordinateInputValue,
  renderEditableTextInput,
  renderOverlay,
  renderValue,
  resolveFloorplanOverlaySpotBounds,
  resolveFloorplanOverlayViewportRect,
  resolveFloorplanSpotNormForViewportPoint,
  resolveFloorplanSpotTitle,
  resolveFloorplanSpotViewportPosition,
  toggleEntityId,
  useInteractiveImageViewer,
} from "./projectDetail/projectDetailCardHelpers.jsx";

export function ProjectDetailCard({
  detailError = null,
  detailLoading = false,
  floorplanEditor = null,
  floorplanOpenRequest = null,
  onClose = null,
  onFloorplanOverlayClose = null,
  onFloorplanOpenRequestHandled = null,
  onRefreshProjectDetail = null,
  onReturnToBuildingSales = null,
  project,
  projectCount,
  projectEditor = null
}) {
  const [selectedAliasDraft, setSelectedAliasDraft] = useState(null);
  const [newProjectNoteBody, setNewProjectNoteBody] = useState("");
  const [projectNoteDrafts, setProjectNoteDrafts] = useState([]);
  const [deletedProjectNoteIds, setDeletedProjectNoteIds] = useState([]);
  const [mobileFloorplanViewportHeight, setMobileFloorplanViewportHeight] = useState(() =>
    readMobileViewportHeight()
  );
  const [mobileFloorplanSafeAreaBottom, setMobileFloorplanSafeAreaBottom] = useState(() =>
    readMobileSafeAreaBottom()
  );
  const [mobileFloorplanSheetHeight, setMobileFloorplanSheetHeight] = useState(null);
  const [mobileFloorplanCreateMenu, setMobileFloorplanCreateMenu] = useState(null);
  const pendingFloorplanSpotCreationRef = useRef(null);
  const mobileFloorplanLongPressRef = useRef(null);
  const {
    deletedFloorplanIds,
    deletedOverlayImageIds,
    deletedOverlayNoteIds,
    deletedOverlayPhotoIds,
    floorplanImageOverlayDragRef,
    floorplanImageOverlayScaleRef,
    floorplanOverlayCompactViewport,
    floorplanOverlayDraft,
    floorplanOverlayEditing,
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
    photoCameraInputRef,
    photoUploadInputRef,
    preserveUnlinkedFloorplanContentRef,
    previewMedia,
    restoredFloorplanViewState,
    reviewUploadInputRef,
    selectedFloorplan,
    selectedFloorplanContextItems,
    selectedFloorplanLeadPhotoId,
    selectedFloorplanReturnBuildingId,
    selectedFloorplanSpotId,
    setDeletedFloorplanIds,
    setDeletedOverlayImageIds,
    setDeletedOverlayNoteIds,
    setDeletedOverlayPhotoIds,
    setFloorplanOverlayDraft,
    setFloorplanOverlayEditing,
    setFloorplanSummaryDrafts,
    setFloorplanSummaryEditing,
    setMobileFloorplanPanelTab,
    setMobileFloorplanPointEditMode,
    setNewFloorplanNoteBody,
    setOverlayImageDrafts,
    setOverlayNoteDrafts,
    setOverlayPhotoSpotAssignments,
    setOverlaySpotDrafts,
    setPreviewMedia,
    setRestoredFloorplanViewState,
    setSelectedFloorplan,
    setSelectedFloorplanContextItems,
    setSelectedFloorplanLeadPhotoId,
    setSelectedFloorplanReturnBuildingId,
    setSelectedFloorplanSpotId,
    setShowUnlinkedFloorplanContent,
    showUnlinkedFloorplanContent
  } = useProjectDetailFloorplanState({
    detailError,
    detailLoading,
    floorplanEditor,
    project
  });

  const closeFloorplanOverlay = useCallback(() => {
    setSelectedFloorplan(null);
    onFloorplanOverlayClose?.();
  }, [onFloorplanOverlayClose, setSelectedFloorplan]);

  useEffect(() => {
    setSelectedAliasDraft(null);
  }, [project?.project_id, projectEditor?.enabled]);

  useEffect(() => {
    setNewProjectNoteBody("");
    if (!projectEditor?.enabled) {
      setProjectNoteDrafts([]);
      setDeletedProjectNoteIds([]);
      return;
    }

    setProjectNoteDrafts(buildProjectNoteDrafts(project));
    setDeletedProjectNoteIds([]);
  }, [project?.project_id, projectEditor?.enabled]);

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
        closeFloorplanOverlay();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [closeFloorplanOverlay, previewMedia, selectedFloorplan]);

  const media = project?.media || { floorplans: [] };
  const floorplans = Array.isArray(media.floorplans) ? media.floorplans : [];
  const projectEditorCapabilities = normalizeProjectEditorCapabilities(projectEditor);
  const floorplanEditorCapabilities = normalizeFloorplanEditorCapabilities(
    floorplanEditor
  );
  const isEditing = Boolean(projectEditor?.enabled);
  const canFocusGeometry = projectEditorCapabilities.focusGeometry;
  const canEditProjectBoundaries = projectEditorCapabilities.boundaryEditing;
  const canEditProjectCoordinates = projectEditorCapabilities.coordinateEntry;
  const canEditProjectNotes = projectEditorCapabilities.noteEditing;
  const canEditFloorplanSummary = floorplanEditorCapabilities.summaryEditing;
  const canEditFloorplanDetail = floorplanEditorCapabilities.detailEditing;
  const canUploadFloorplanMedia = floorplanEditorCapabilities.mediaUpload;
  const canEditFloorplanNotes = floorplanEditorCapabilities.noteEditing;
  const canEditFloorplanDecisionTag = Boolean(floorplanEditor?.onUpdateDecisionTag);
  const editInputsDisabled = Boolean(
    projectEditor?.loading || projectEditor?.saving || !projectEditor?.draft
  );
  const projectNoteInputsDisabled = Boolean(projectEditor?.loading || projectEditor?.saving);
  const boundaryPartCount = Math.max(Number(projectEditor?.boundaryPartCount) || 0, 0);
  const boundaryDraftPartCount = Math.max(
    Number(projectEditor?.boundaryDraftPartCount) || 0,
    0
  );
  const selectedBoundaryPartIndex =
    Number.isInteger(projectEditor?.selectedBoundaryPartIndex) &&
    projectEditor.selectedBoundaryPartIndex >= 0
      ? projectEditor.selectedBoundaryPartIndex
      : 0;
  const activeBoundaryToolMode = projectEditor?.boundaryToolMode || null;
  const editDraftFields =
    projectEditor && typeof projectEditor.draft?.fields === "object"
      ? projectEditor.draft.fields
      : {};
  const buildingPointDrafts = Array.isArray(projectEditor?.draft?.buildingPointDrafts)
    ? projectEditor.draft.buildingPointDrafts
    : [];
  const editDraftPoint = projectEditor?.draftPoint || projectEditor?.draft?.pointDraft || null;
  const onChangePointDraft = projectEditor?.onChangePointDraft;
  const aliasList = parseProjectAliases(
    isEditing ? editDraftFields.fang_alias : project?.fang_alias
  );
  const projectSalesSummary = buildProjectSalesSummary(project);
  const projectSalesHeadline = buildProjectSalesHeadline(projectSalesSummary);
  const metroTargetDrafts = Array.isArray(editDraftFields.metro_commute_targets)
    ? editDraftFields.metro_commute_targets
    : [];
  const projectMetroSummary = buildProjectMetroSummary(
    isEditing
      ? {
          ...project,
          metro_commute_targets: metroTargetDrafts,
          metro_station_name: editDraftFields.metro_station_name ?? "",
          metro_walking_distance_meters:
            editDraftFields.metro_walking_distance_meters ?? "",
          metro_commute_summary_text: ""
        }
      : project
  );
  const coordinateInputsRef = useRef(buildCoordinateInputStrings(editDraftPoint || project));
  const [coordinateInputs, setCoordinateInputs] = useState(() =>
    coordinateInputsRef.current
  );

  const openFloorplanCard = (
    floorplan,
    index,
    preferredImageIndex,
    { returnBuildingId = null } = {}
  ) => {
    setSelectedFloorplan(buildFloorplanSelection(floorplan, index, preferredImageIndex));
    setSelectedFloorplanReturnBuildingId(returnBuildingId);
  };

  useEffect(() => {
    if (!selectedFloorplan) {
      setSelectedFloorplanReturnBuildingId(null);
    }
  }, [selectedFloorplan]);

  useLayoutEffect(() => {
    const requestId = floorplanOpenRequest?.requestId || null;
    if (!requestId) {
      return;
    }

    if (
      floorplanOpenRequest?.projectId &&
      project?.project_id &&
      floorplanOpenRequest.projectId !== project.project_id
    ) {
      return;
    }

    const availableFloorplans = Array.isArray(project?.media?.floorplans)
      ? project.media.floorplans
      : [];
    if (availableFloorplans.length === 0) {
      return;
    }

    if (handledFloorplanOpenRequestRef.current === requestId) {
      return;
    }

    handledFloorplanOpenRequestRef.current = requestId;
    const matchedFloorplan = findProjectFloorplanMatch(
      project,
      floorplanOpenRequest?.room || null
    );
    if (!matchedFloorplan) {
      return;
    }

    const preferredImageIndex = findPreferredFloorplanImageIndex(
      buildFloorplanImageItems(matchedFloorplan.floorplan)
    );
    void openFloorplanCard(
      matchedFloorplan.floorplan,
      matchedFloorplan.index,
      preferredImageIndex,
      {
        returnBuildingId: floorplanOpenRequest?.returnBuildingId || null
      }
    );
    onFloorplanOpenRequestHandled?.(requestId);
  }, [
    floorplanOpenRequest,
    floorplanOpenRequest?.projectId,
    floorplanOpenRequest?.requestId,
    floorplanOpenRequest?.room,
    onFloorplanOpenRequestHandled,
    project,
    project?.media?.floorplans,
    project?.project_id
  ]);

  const handleReturnToBuildingSales = () => {
    const returnBuildingId = selectedFloorplanReturnBuildingId;
    if (!returnBuildingId) {
      return;
    }

    closeFloorplanOverlay();
    onReturnToBuildingSales?.(returnBuildingId);
  };

  useEffect(() => {
    if (!selectedAliasDraft) {
      return;
    }
    if (!aliasList.includes(selectedAliasDraft)) {
      setSelectedAliasDraft(null);
    }
  }, [aliasList, selectedAliasDraft]);

  useEffect(() => {
    const nextInputs = buildCoordinateInputStrings(editDraftPoint || project);
    coordinateInputsRef.current = nextInputs;
    if (!isEditing) {
      return;
    }

    setCoordinateInputs((current) =>
      coordinateInputsEqual(current, nextInputs) ? current : nextInputs
    );
  }, [
    editDraftPoint?.latitude_gcj02,
    editDraftPoint?.longitude_gcj02,
    isEditing,
    project?.latitude_gcj02,
    project?.longitude_gcj02,
    project?.project_id
  ]);

  const renderProjectField = (
    fieldName,
    ariaLabel,
    fallbackValue = project?.[fieldName],
    {
      editable = true,
      emptyFallback = "未提供"
    } = {}
  ) => {
    const resolvedValue = editDraftFields[fieldName] ?? fallbackValue ?? "";

    if (!isEditing || !editable) {
      return renderValue(resolvedValue, emptyFallback);
    }

    return renderEditableTextInput({
      ariaLabel,
      disabled: editInputsDisabled,
      onChange: (value) => {
        projectEditor?.onChangeField?.(fieldName, value);
      },
      value: resolvedValue
    });
  };
  const updateMetroTargetDrafts = (nextTargets) => {
    projectEditor?.onChangeField?.("metro_commute_targets", nextTargets);
  };
  const handleChangeMetroTargetDraft = (index, fieldName, value) => {
    updateMetroTargetDrafts(
      metroTargetDrafts.map((item, itemIndex) =>
        itemIndex === index
          ? {
              ...item,
              [fieldName]: value
            }
          : item
      )
    );
  };
  const renderMetroEditor = () => (
    <div className="detail-card__metro-editor">
      <div className="detail-card__metro-editor-grid">
        <label className="detail-card__metro-editor-field">
          <span className="detail-card__metro-editor-label">站点</span>
          {renderEditableTextInput({
            ariaLabel: "编辑最近地铁站",
            disabled: editInputsDisabled,
            onChange: (value) => {
              projectEditor?.onChangeField?.("metro_station_name", value);
            },
            value: editDraftFields.metro_station_name ?? ""
          })}
        </label>
        <label className="detail-card__metro-editor-field">
          <span className="detail-card__metro-editor-label">步行 m</span>
          {renderEditableTextInput({
            ariaLabel: "编辑步行距离（米）",
            disabled: editInputsDisabled,
            onChange: (value) => {
              projectEditor?.onChangeField?.("metro_walking_distance_meters", value);
            },
            value: editDraftFields.metro_walking_distance_meters ?? ""
          })}
        </label>
      </div>
      <div className="detail-card__metro-targets">
        {metroTargetDrafts.length === 0 ? (
          <p className="detail-card__metro-editor-preview">
            暂无通勤目标，点“新增目标”添加一行。
          </p>
        ) : null}
        {metroTargetDrafts.map((target, index) => (
          <div className="detail-card__metro-target-row" key={`metro-target-${index}`}>
            <label className="detail-card__metro-editor-field">
              <span className="detail-card__metro-editor-label">目标名称</span>
              {renderEditableTextInput({
                ariaLabel: `编辑通勤目标名称 ${index + 1}`,
                disabled: editInputsDisabled,
                onChange: (value) => {
                  handleChangeMetroTargetDraft(index, "target_label", value);
                },
                value: target?.target_label ?? ""
              })}
            </label>
            <label className="detail-card__metro-editor-field">
              <span className="detail-card__metro-editor-label">通勤 min</span>
              {renderEditableTextInput({
                ariaLabel: `编辑通勤目标分钟 ${index + 1}`,
                disabled: editInputsDisabled,
                onChange: (value) => {
                  handleChangeMetroTargetDraft(index, "commute_minutes", value);
                },
                value: target?.commute_minutes ?? ""
              })}
            </label>
            <button
              className="detail-card__tool-button"
              disabled={editInputsDisabled}
              onClick={() => {
                updateMetroTargetDrafts(
                  metroTargetDrafts.filter((_, itemIndex) => itemIndex !== index)
                );
              }}
              type="button"
            >
              删除目标
            </button>
          </div>
        ))}
      </div>
      <div className="detail-card__metro-editor-actions">
        <button
          className="detail-card__tool-button"
          disabled={editInputsDisabled}
          onClick={() => {
            updateMetroTargetDrafts([
              ...metroTargetDrafts,
              createEmptyMetroCommuteTargetDraft()
            ]);
          }}
          type="button"
        >
          新增目标
        </button>
      </div>
      <p className="detail-card__metro-editor-preview">
        {projectMetroSummary || "摘要预览为空"}
      </p>
    </div>
  );
  const toggleBoundaryTool = (toolMode) => {
    if (!toolMode || !canEditProjectBoundaries) {
      return;
    }

    if (activeBoundaryToolMode === toolMode) {
      projectEditor?.onStopBoundaryTool?.();
      return;
    }

    projectEditor?.onStartBoundaryTool?.(toolMode);
  };
  const deleteSelectedBoundaryLabel = projectEditor?.deleteSelectedBoundaryLabel || null;
  const handleCoordinateInputChange = (fieldName, nextValue) => {
    const nextInputs = {
      ...coordinateInputsRef.current,
      [fieldName]: nextValue
    };
    coordinateInputsRef.current = nextInputs;
    setCoordinateInputs(nextInputs);

    if (!isEditing || editInputsDisabled || typeof onChangePointDraft !== "function") {
      return;
    }

    const longitude_gcj02 = parseCoordinateInputValue(nextInputs.longitude_gcj02, {
      minimum: -180,
      maximum: 180
    });
    const latitude_gcj02 = parseCoordinateInputValue(nextInputs.latitude_gcj02, {
      minimum: -90,
      maximum: 90
    });

    if (longitude_gcj02 === null || latitude_gcj02 === null) {
      return;
    }
    if (
      editDraftPoint &&
      editDraftPoint.longitude_gcj02 === longitude_gcj02 &&
      editDraftPoint.latitude_gcj02 === latitude_gcj02
    ) {
      return;
    }

    onChangePointDraft({
      longitude_gcj02,
      latitude_gcj02
    });
  };
  const {
    currentFloorplanSpot,
    currentFloorplanSpotNotes,
    currentFloorplanSpotPhotos,
    currentTargetLabel,
    floorplanOverlayEditMode,
    floorplanTabs,
    hasUnlinkedFloorplanContent,
    leadOverlayPhoto,
    orderedOverlayPhotos,
    overlayDisplayedNotes,
    selectedFloorplanId,
    selectedFloorplanImage,
    selectedFloorplanImageIsLayout,
    selectedFloorplanImageOverlay,
    selectedFloorplanImages,
    selectedFloorplanNotes,
    selectedFloorplanNotesBase,
    selectedFloorplanSalesSummary,
    selectedFloorplanSpotContextLabel,
    selectedFloorplanSpots,
    unlinkedFloorplanNotes,
    unlinkedFloorplanPhotos,
    visibleOverlayNoteDrafts,
    visibleOverlayPhotos
  } = useMemo(
    () =>
      buildFloorplanDerivedState({
        deletedOverlayImageIds,
        deletedOverlayNoteIds,
        deletedOverlayPhotoIds,
        floorplanOverlayEditing,
        overlayImageDrafts,
        overlayNoteDrafts,
        overlayPhotoSpotAssignments,
        overlaySpotDrafts,
        project,
        selectedFloorplan,
        selectedFloorplanLeadPhotoId,
        selectedFloorplanSpotId
      }),
    [
      deletedOverlayImageIds,
      deletedOverlayNoteIds,
      deletedOverlayPhotoIds,
      floorplanOverlayEditing,
      overlayImageDrafts,
      overlayNoteDrafts,
      overlayPhotoSpotAssignments,
      overlaySpotDrafts,
      project,
      selectedFloorplan,
      selectedFloorplanLeadPhotoId,
      selectedFloorplanSpotId
    ]
  );
  const selectedContextItemKeySet = useMemo(
    () => new Set(selectedFloorplanContextItems),
    [selectedFloorplanContextItems]
  );
  const persistedFloorplanSpotIds = useMemo(
    () =>
      new Set(
        (Array.isArray(selectedFloorplan?.item?.spots) ? selectedFloorplan.item.spots : [])
          .map((spotItem) => spotItem?.spot_id)
          .filter(Boolean)
      ),
    [selectedFloorplan?.item?.spots]
  );
  const selectedContextCount = selectedFloorplanContextItems.length;
  const projectNotes = Array.isArray(project?.notes) ? project.notes : [];
  const visibleProjectNoteDrafts = useMemo(
    () =>
      projectNoteDrafts.filter(
        (noteDraft) => !deletedProjectNoteIds.includes(noteDraft?.note_id)
      ),
    [deletedProjectNoteIds, projectNoteDrafts]
  );
  const displayedProjectNotes = useMemo(
    () => (isEditing ? visibleProjectNoteDrafts : projectNotes),
    [isEditing, projectNotes, visibleProjectNoteDrafts]
  );
  const floorplanSummaryItems = useMemo(
    () =>
      floorplans.map((floorplan, index) => {
        const imageItems = buildFloorplanImageItems(floorplan);
        return {
          floorplan,
          index,
          lookupKey: getFloorplanLookupKey(floorplan, index),
          preferredImageIndex: findPreferredFloorplanImageIndex(imageItems),
          salesSummary: buildProjectFloorplanSalesSummary(project, floorplan),
          title: buildFloorplanTitle(floorplan, index)
        };
      }),
    [floorplans, project]
  );
  const previewItems = Array.isArray(previewMedia?.items) ? previewMedia.items : [];
  const selectedPreviewItem =
    previewItems[previewMedia?.activeIndex ?? 0] || previewItems[0] || null;
  const previewCompactViewport = floorplanOverlayCompactViewport;

  const previewViewer = useInteractiveImageViewer(selectedPreviewItem?.src || null);
  const mobileFloorplanSheet = useMobileSheetController({
    enabled:
      floorplanOverlayCompactViewport &&
      Boolean(selectedFloorplan) &&
      !mobileFloorplanPointEditMode,
    height: mobileFloorplanSheetHeight,
    onHeightChange: setMobileFloorplanSheetHeight,
    safeAreaBottom: mobileFloorplanSafeAreaBottom,
    viewportHeight: mobileFloorplanViewportHeight
  });
  const mobileFloorplanSheetCurrentHeight = mobileFloorplanSheet.currentHeight;
  const mobileFloorplanSheetSnapState = mobileFloorplanSheet.snapState;
  const mobileFloorplanForcedCollapsedHeight =
    MOBILE_FLOORPLAN_POINT_EDIT_COLLAPSED_HEIGHT +
    Math.max(mobileFloorplanSafeAreaBottom || 0, 0);
  const mobileFloorplanSheetDisplayHeight =
    floorplanOverlayCompactViewport && mobileFloorplanPointEditMode
      ? mobileFloorplanForcedCollapsedHeight
      : mobileFloorplanSheetCurrentHeight;
  const mobileFloorplanSheetDisplaySnapState =
    floorplanOverlayCompactViewport && mobileFloorplanPointEditMode
      ? "collapsed"
      : mobileFloorplanSheetSnapState;
  const mobileFloorplanSheetStyle = mobileFloorplanPointEditMode
    ? {
        height: "auto",
        gap: "4px",
        gridTemplateRows: "auto auto auto",
        minHeight: "0",
        paddingTop: "8px"
      }
    : {
        height: `${mobileFloorplanSheetDisplayHeight}px`
      };
  const mobileFloorplanFooterStyle = mobileFloorplanPointEditMode
    ? {
        marginTop: 0,
        position: "static"
      }
    : undefined;
  const mobileFloorplanLockedGestureProps = mobileFloorplanPointEditMode
    ? {
        onPointerCancel: (event) => {
          event.preventDefault();
          event.stopPropagation();
        },
        onPointerDown: (event) => {
          event.preventDefault();
          event.stopPropagation();
        },
        onPointerMove: (event) => {
          event.preventDefault();
          event.stopPropagation();
        },
        onPointerUp: (event) => {
          event.preventDefault();
          event.stopPropagation();
        },
        onTouchCancel: (event) => {
          event.preventDefault();
          event.stopPropagation();
        },
        onTouchEnd: (event) => {
          event.preventDefault();
          event.stopPropagation();
        },
        onTouchMove: (event) => {
          event.preventDefault();
          event.stopPropagation();
        },
        onTouchStart: (event) => {
          event.preventDefault();
          event.stopPropagation();
        }
      }
    : mobileFloorplanSheet.dragZoneProps;
  const shouldUseMobileFloorplanPointEditMode = Boolean(
    floorplanOverlayCompactViewport &&
      floorplanOverlayEditing &&
      mobileFloorplanPanelTab === "spot" &&
      selectedFloorplanImageIsLayout &&
      mobileFloorplanSheetSnapState === "collapsed"
  );
  const floorplanViewer = useInteractiveImageViewer(
    selectedFloorplanImage?.src || null,
    floorplanOverlayCompactViewport
      ? {
          allowLoosePan: true,
          allowUpscale: true
        }
      : undefined
  );
  const ensureMobileFloorplanSheetMedium = useCallback(() => {
    mobileFloorplanSheet.ensureMinimumHeight(mobileFloorplanSheet.heights.medium);
  }, [mobileFloorplanSheet.ensureMinimumHeight, mobileFloorplanSheet.heights.medium]);
  const floorplanStageStyle = floorplanViewer.layout
    ? {
        height: `${floorplanViewer.layout.fittedHeight}px`,
        transform: `translate3d(${floorplanViewer.normalizedTransform.x}px, ${floorplanViewer.normalizedTransform.y}px, 0) scale(${floorplanViewer.normalizedTransform.scale})`,
        width: `${floorplanViewer.layout.fittedWidth}px`
      }
    : undefined;
  const floorplanImageOverlayRect =
    !selectedFloorplanImageIsLayout &&
    selectedFloorplanImageOverlay.visible &&
    floorplanViewer.layout
      ? resolveFloorplanOverlayViewportRect({
          layout: floorplanViewer.layout,
          overlay: selectedFloorplanImageOverlay,
          spots: selectedFloorplanSpots,
          transform: floorplanViewer.normalizedTransform
        })
      : null;
  const floorplanOverlayContentStyle =
    selectedFloorplan && floorplanOverlayCompactViewport
      ? {
          "--floorplan-mobile-image-height": `clamp(280px, ${
            FLOORPLAN_OVERLAY_PRIMARY_RATIO * 100
          }dvh, 480px)`,
          "--floorplan-mobile-sheet-height": `${mobileFloorplanSheetDisplayHeight}px`
        }
      : undefined;
  const hasPendingFloorplanViewRestore = Boolean(
    restoredFloorplanViewState &&
      selectedFloorplan &&
      restoredFloorplanViewState.projectId === project?.project_id &&
      ((restoredFloorplanViewState.selectedFloorplanId &&
        restoredFloorplanViewState.selectedFloorplanId === selectedFloorplanId) ||
        (restoredFloorplanViewState.selectedFloorplanLookupKey &&
          restoredFloorplanViewState.selectedFloorplanLookupKey ===
            selectedFloorplan.lookupKey))
  );
  const floorplanSpotEditMode =
    floorplanOverlayCompactViewport ? mobileFloorplanPointEditMode : floorplanOverlayEditing;
  const buildCurrentFloorplanSessionSnapshot = useCallback(
    (existingFloorplanState = null) => {
      if (!project?.project_id || (!selectedFloorplan && !floorplanSummaryEditing)) {
        return null;
      }

      const matchesExistingSelection = Boolean(
        existingFloorplanState?.projectId === project.project_id &&
          ((selectedFloorplan &&
            ((existingFloorplanState.selectedFloorplanId &&
              existingFloorplanState.selectedFloorplanId === selectedFloorplanId) ||
              (existingFloorplanState.selectedFloorplanLookupKey &&
                existingFloorplanState.selectedFloorplanLookupKey ===
                  selectedFloorplan.lookupKey))) ||
            (!selectedFloorplan &&
              floorplanSummaryEditing &&
              existingFloorplanState.summaryEditing))
      );
      const baseFloorplanState = matchesExistingSelection ? existingFloorplanState : null;

      if (!selectedFloorplan) {
        return {
          ...(baseFloorplanState || {}),
          overlayEditing: false,
          projectId: project.project_id,
          selectedFloorplanId: null,
          selectedFloorplanLookupKey: null,
          summaryEditing: true
        };
      }

      return {
        ...(baseFloorplanState || {}),
        activeImageIndex:
          Number.isInteger(selectedFloorplan.activeImageIndex) &&
          selectedFloorplan.activeImageIndex >= 0
            ? selectedFloorplan.activeImageIndex
            : 0,
        mobilePanelTab: mobileFloorplanPanelTab === "spot" ? "spot" : "info",
        mobileSheetHeight: floorplanOverlayCompactViewport ? mobileFloorplanSheetHeight : null,
        overlayEditing: Boolean(floorplanOverlayEditing),
        projectId: project.project_id,
        returnBuildingId: selectedFloorplanReturnBuildingId || null,
        selectedImageId: selectedFloorplanImage?.image_id || null,
        selectedImageSrc: selectedFloorplanImage?.src || null,
        selectedFloorplanId,
        selectedFloorplanLookupKey: selectedFloorplan.lookupKey,
        selectedLeadPhotoId: selectedFloorplanLeadPhotoId || null,
        selectedSpotId: selectedFloorplanSpotId || null,
        showUnlinkedContent: Boolean(showUnlinkedFloorplanContent),
        summaryEditing: false,
        viewerImageId: selectedFloorplanImage?.image_id || null,
        viewerImageSrc: selectedFloorplanImage?.src || null,
        viewerTransform: {
          scale: Number(floorplanViewer.normalizedTransform.scale) || 1,
          x: Number(floorplanViewer.normalizedTransform.x) || 0,
          y: Number(floorplanViewer.normalizedTransform.y) || 0
        }
      };
    },
    [
      floorplanOverlayCompactViewport,
      floorplanOverlayEditing,
      floorplanSummaryEditing,
      floorplanViewer.normalizedTransform.scale,
      floorplanViewer.normalizedTransform.x,
      floorplanViewer.normalizedTransform.y,
      mobileFloorplanPanelTab,
      mobileFloorplanSheetHeight,
      project?.project_id,
      selectedFloorplan,
      selectedFloorplanId,
      selectedFloorplanImage?.image_id,
      selectedFloorplanImage?.src,
      selectedFloorplanLeadPhotoId,
      selectedFloorplanReturnBuildingId,
      selectedFloorplanSpotId,
      showUnlinkedFloorplanContent
    ]
  );
  useEffect(() => {
    setMobileFloorplanPointEditMode((current) =>
      current === shouldUseMobileFloorplanPointEditMode
        ? current
        : shouldUseMobileFloorplanPointEditMode
    );
  }, [setMobileFloorplanPointEditMode, shouldUseMobileFloorplanPointEditMode]);
  useEffect(() => {
    if (!restoredFloorplanViewState || !selectedFloorplan || !project?.project_id) {
      return;
    }

    const matchesRestoredSelection = Boolean(
      restoredFloorplanViewState.projectId === project.project_id &&
        ((restoredFloorplanViewState.selectedFloorplanId &&
          restoredFloorplanViewState.selectedFloorplanId === selectedFloorplanId) ||
          (restoredFloorplanViewState.selectedFloorplanLookupKey &&
            restoredFloorplanViewState.selectedFloorplanLookupKey ===
              selectedFloorplan.lookupKey))
    );
    if (!matchesRestoredSelection) {
      setRestoredFloorplanViewState(null);
      return;
    }

    if (
      floorplanOverlayCompactViewport &&
      !mobileFloorplanPointEditMode &&
      Number.isFinite(Number(restoredFloorplanViewState.mobileSheetHeight))
    ) {
      setMobileFloorplanSheetHeight(
        mobileFloorplanSheet.clampHeight(restoredFloorplanViewState.mobileSheetHeight)
      );
    }

    const hasViewerRestore = Boolean(restoredFloorplanViewState.viewerTransform);
    const viewerMatchesSelectedImage =
      !hasViewerRestore ||
      ((!restoredFloorplanViewState.viewerImageId ||
        restoredFloorplanViewState.viewerImageId === selectedFloorplanImage?.image_id) &&
        (!restoredFloorplanViewState.viewerImageSrc ||
          restoredFloorplanViewState.viewerImageSrc === selectedFloorplanImage?.src));
    if (hasViewerRestore && !selectedFloorplanImage) {
      return;
    }
    if (hasViewerRestore && viewerMatchesSelectedImage && !floorplanViewer.layout) {
      return;
    }
    if (hasViewerRestore && viewerMatchesSelectedImage) {
      floorplanViewer.restoreTransform(restoredFloorplanViewState.viewerTransform);
    }

    setRestoredFloorplanViewState(null);
  }, [
    floorplanOverlayCompactViewport,
    floorplanViewer,
    mobileFloorplanPointEditMode,
    mobileFloorplanSheet.clampHeight,
    project?.project_id,
    restoredFloorplanViewState,
    selectedFloorplan,
    selectedFloorplan?.lookupKey,
    selectedFloorplanId,
    selectedFloorplanImage,
    selectedFloorplanImage?.image_id,
    selectedFloorplanImage?.src,
    setRestoredFloorplanViewState
  ]);
  useEffect(() => {
    if (!project?.project_id || (!selectedFloorplan && !floorplanSummaryEditing)) {
      return;
    }

    const timeoutId = window.setTimeout(() => {
      updateWorkbenchSessionState((current) => {
        const selectedProjectId = current?.selectedProjectId || project.project_id;
        if (selectedProjectId !== project.project_id) {
          return current;
        }

        return {
          ...(current || {}),
          floorplan: buildCurrentFloorplanSessionSnapshot(current?.floorplan),
          mobileSheetMode:
            current?.mobileSheetMode === "results" && selectedFloorplan
              ? "detail"
              : current?.mobileSheetMode,
          projectEditMode: Boolean(current?.projectEditMode),
          selectedProjectId
        };
      });
    }, 96);

    return () => {
      window.clearTimeout(timeoutId);
    };
  }, [
    buildCurrentFloorplanSessionSnapshot,
    floorplanSummaryEditing,
    project?.project_id,
    selectedFloorplan,
    selectedFloorplan?.activeImageIndex
  ]);
  const resolveFloorplanCreateTargetSpotId = () => {
    if (!floorplanOverlayCompactViewport) {
      return selectedFloorplanSpotId || null;
    }

    if (mobileFloorplanPanelTab === "spot" && currentFloorplanSpot?.spot_id) {
      return currentFloorplanSpot.spot_id;
    }

    return null;
  };

  const resolveFloorplanCreateTargetContext = () => {
    const desiredSpotId = resolveFloorplanCreateTargetSpotId();
    const deferSpotAssignment = Boolean(
      floorplanOverlayEditing &&
        desiredSpotId &&
        !persistedFloorplanSpotIds.has(desiredSpotId)
    );

    return {
      deferSpotAssignment,
      desiredSpotId: desiredSpotId || null,
      requestSpotId: deferSpotAssignment ? null : desiredSpotId || null
    };
  };

  const resolveReturnedFloorplanItem = (detailPayload) => {
    const returnedFloorplans = Array.isArray(detailPayload?.media?.floorplans)
      ? detailPayload.media.floorplans
      : [];
    return (
      returnedFloorplans.find((floorplanItem) => floorplanItem?.floorplan_id === selectedFloorplanId) ||
      null
    );
  };

  const syncCreatedFloorplanNotesIntoOverlayDrafts = ({
    deferSpotAssignment,
    desiredSpotId,
    nextDetail,
    previousNoteIds
  }) => {
    if (!floorplanOverlayEditing) {
      return;
    }

    const returnedFloorplan = resolveReturnedFloorplanItem(nextDetail);
    if (!returnedFloorplan) {
      return;
    }

    const createdNoteDrafts = buildDomainFloorplanNoteDrafts(returnedFloorplan)
      .filter((noteDraft) => noteDraft?.note_id && !previousNoteIds.has(noteDraft.note_id))
      .map((noteDraft) =>
        deferSpotAssignment && desiredSpotId
          ? {
              ...noteDraft,
              spot_id: desiredSpotId
            }
          : noteDraft
      );
    if (createdNoteDrafts.length === 0) {
      return;
    }

    setOverlayNoteDrafts((current) => {
      const createdById = new Map(
        createdNoteDrafts.map((noteDraft) => [noteDraft.note_id, noteDraft])
      );
      const nextDrafts = current.map((noteDraft) => {
        const noteId = noteDraft?.note_id;
        if (!noteId || !createdById.has(noteId)) {
          return noteDraft;
        }
        return createdById.get(noteId);
      });
      const existingIds = new Set(
        nextDrafts.map((noteDraft) => noteDraft?.note_id).filter(Boolean)
      );

      createdNoteDrafts.forEach((noteDraft) => {
        if (!existingIds.has(noteDraft.note_id)) {
          nextDrafts.push(noteDraft);
        }
      });

      return nextDrafts;
    });
  };

  useEffect(() => {
    const handleResize = () => {
      setMobileFloorplanViewportHeight(readMobileViewportHeight());
      setMobileFloorplanSafeAreaBottom(readMobileSafeAreaBottom());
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
    if (!selectedFloorplan || !floorplanOverlayCompactViewport) {
      setMobileFloorplanSheetHeight(null);
      return;
    }

    setMobileFloorplanSheetHeight((current) =>
      mobileFloorplanSheet.clampHeight(current ?? mobileFloorplanSheet.heights.medium)
    );
  }, [
    floorplanOverlayCompactViewport,
    mobileFloorplanSheet.clampHeight,
    mobileFloorplanSheet.heights.medium,
    selectedFloorplan?.lookupKey
  ]);

  useEffect(() => {
    if (!floorplanOverlayCompactViewport || !selectedFloorplan || !mobileFloorplanPointEditMode) {
      return;
    }

    setMobileFloorplanSheetHeight(mobileFloorplanSheet.heights.collapsed);
  }, [
    floorplanOverlayCompactViewport,
    mobileFloorplanPointEditMode,
    mobileFloorplanSheet.heights.collapsed,
    selectedFloorplan?.lookupKey
  ]);

  useEffect(() => {
    if (!floorplanOverlayCompactViewport || !selectedFloorplan) {
      return;
    }

    window.requestAnimationFrame(() => {
      const bodyElement =
        mobileFloorplanSheet.sheetRef.current?.querySelector?.(".mobile-sheet__body");
      if (bodyElement) {
        bodyElement.scrollTop = 0;
      }
    });
  }, [
    floorplanOverlayCompactViewport,
    mobileFloorplanPanelTab,
    mobileFloorplanSheet.sheetRef,
    selectedFloorplan?.lookupKey
  ]);

  useEffect(() => {
    if (!mobileFloorplanCreateMenu) {
      return;
    }

    if (
      !floorplanOverlayCompactViewport ||
      !selectedFloorplanImageIsLayout ||
      mobileFloorplanPointEditMode
    ) {
      setMobileFloorplanCreateMenu(null);
    }
  }, [
    floorplanOverlayCompactViewport,
    mobileFloorplanCreateMenu,
    mobileFloorplanPointEditMode,
    selectedFloorplanImageIsLayout
  ]);

  useEffect(() => {
    if (
      !pendingFloorplanSpotCreationRef.current ||
      !floorplanOverlayEditing ||
      !selectedFloorplanId
    ) {
      return;
    }

    const pendingCreation = pendingFloorplanSpotCreationRef.current;
    pendingFloorplanSpotCreationRef.current = null;
    preserveUnlinkedFloorplanContentRef.current = showUnlinkedFloorplanContent;

    const nextSpot = createFloorplanSpotDraft(selectedFloorplanId, overlaySpotDrafts.length);
    if (pendingCreation?.x_norm !== undefined) {
      nextSpot.x_norm = clampNumber(Number(pendingCreation.x_norm) || 0.5, 0, 1);
    }
    if (pendingCreation?.y_norm !== undefined) {
      nextSpot.y_norm = clampNumber(Number(pendingCreation.y_norm) || 0.5, 0, 1);
    }
    setOverlaySpotDrafts((current) => [...current, nextSpot]);
    setSelectedFloorplanSpotId(nextSpot.spot_id);
    setMobileFloorplanPanelTab("spot");
    setMobileFloorplanPointEditMode(false);
    if (floorplanOverlayCompactViewport) {
      ensureMobileFloorplanSheetMedium();
    }
  }, [
    floorplanOverlayCompactViewport,
    floorplanOverlayEditing,
    overlaySpotDrafts.length,
    preserveUnlinkedFloorplanContentRef,
    selectedFloorplanId,
    setMobileFloorplanPanelTab,
    setMobileFloorplanPointEditMode,
    setOverlaySpotDrafts,
    setSelectedFloorplanSpotId,
    showUnlinkedFloorplanContent,
    ensureMobileFloorplanSheetMedium
  ]);

  useEffect(() => {
    if (!selectedFloorplan) {
      mobileFloorplanLongPressRef.current = null;
      setMobileFloorplanCreateMenu(null);
    }
  }, [selectedFloorplan]);

  useEffect(() => {
    if (!selectedFloorplanImageIsLayout) {
      mobileFloorplanLongPressRef.current = null;
      setMobileFloorplanCreateMenu(null);
    }
  }, [selectedFloorplanImageIsLayout]);

  useEffect(() => {
    return () => {
      if (mobileFloorplanLongPressRef.current?.timerId) {
        window.clearTimeout(mobileFloorplanLongPressRef.current.timerId);
      }
    };
  }, []);

  useEffect(() => {
    if (hasPendingFloorplanViewRestore) {
      return;
    }

    if (!selectedFloorplan) {
      if (!floorplanOverlayEditing && selectedFloorplanSpotId !== null) {
        setSelectedFloorplanSpotId(null);
      }
      return;
    }

    const nextDefaultSpotId = findDefaultFloorplanSpotId(
      selectedFloorplanSpots,
      visibleOverlayPhotos,
      selectedFloorplanNotes
    );
    const spotStillExists =
      selectedFloorplanSpotId &&
      selectedFloorplanSpots.some((spotItem) => spotItem.spot_id === selectedFloorplanSpotId);

    if (!spotStillExists && selectedFloorplanSpotId !== nextDefaultSpotId) {
      setSelectedFloorplanSpotId(nextDefaultSpotId);
    }
  }, [
    hasPendingFloorplanViewRestore,
    floorplanOverlayEditing,
    selectedFloorplan,
    selectedFloorplanNotes,
    selectedFloorplanSpotId,
    selectedFloorplanSpots,
    visibleOverlayPhotos
  ]);

  useEffect(() => {
    if (hasPendingFloorplanViewRestore) {
      return;
    }

    if (!selectedFloorplan) {
      if (selectedFloorplanLeadPhotoId !== null) {
        setSelectedFloorplanLeadPhotoId(null);
      }
      return;
    }

    const nextLeadPhotoId = currentFloorplanSpotPhotos[0]?.photo_id || null;
    const leadPhotoStillExists =
      selectedFloorplanLeadPhotoId &&
      currentFloorplanSpotPhotos.some(
        (photoItem) => photoItem.photo_id === selectedFloorplanLeadPhotoId
      );
    if (!leadPhotoStillExists && selectedFloorplanLeadPhotoId !== nextLeadPhotoId) {
      setSelectedFloorplanLeadPhotoId(nextLeadPhotoId);
    }
  }, [
    currentFloorplanSpotPhotos,
    hasPendingFloorplanViewRestore,
    selectedFloorplan,
    selectedFloorplanLeadPhotoId
  ]);

  useEffect(() => {
    const validSelectionKeys = new Set([
      ...visibleOverlayPhotos
        .filter((photoItem) => photoItem?.photo_id)
        .map((photoItem) => buildFloorplanContextSelectionKey("photo", photoItem.photo_id)),
      ...selectedFloorplanNotes
        .filter((noteItem) => noteItem?.note_id)
        .map((noteItem) => buildFloorplanContextSelectionKey("note", noteItem.note_id))
    ]);

    setSelectedFloorplanContextItems((current) => {
      const nextSelection = current.filter((selectionKey) =>
        validSelectionKeys.has(selectionKey)
      );
      if (
        nextSelection.length === current.length &&
        nextSelection.every((selectionKey, index) => selectionKey === current[index])
      ) {
        return current;
      }
      return nextSelection;
    });
  }, [selectedFloorplanNotes, visibleOverlayPhotos]);

  useEffect(() => {
    if (hasPendingFloorplanViewRestore) {
      return;
    }

    if (!hasUnlinkedFloorplanContent && showUnlinkedFloorplanContent) {
      setShowUnlinkedFloorplanContent(false);
      return;
    }

    if (
      hasUnlinkedFloorplanContent &&
      !selectedFloorplanSpotId &&
      !showUnlinkedFloorplanContent
    ) {
      setShowUnlinkedFloorplanContent(true);
    }
  }, [
    hasPendingFloorplanViewRestore,
    hasUnlinkedFloorplanContent,
    selectedFloorplanSpotId,
    showUnlinkedFloorplanContent
  ]);

  useEffect(() => {
    if (!preserveUnlinkedFloorplanContentRef.current) {
      return;
    }

    preserveUnlinkedFloorplanContentRef.current = false;
    if (hasUnlinkedFloorplanContent && !showUnlinkedFloorplanContent) {
      setShowUnlinkedFloorplanContent(true);
    }
  }, [hasUnlinkedFloorplanContent, selectedFloorplanSpotId, showUnlinkedFloorplanContent]);

  const renderFloorplanSpotMarker = (spotItem, index, { secondary = false } = {}) => {
    if (!spotItem) {
      return null;
    }

    const position = resolveFloorplanSpotViewportPosition({
      spotItem,
      layout: floorplanViewer.layout,
      overlay: selectedFloorplanImageOverlay,
      secondary,
      transform: floorplanViewer.normalizedTransform
    });
    if (!position) {
      return null;
    }
    const spotTitle = resolveFloorplanSpotTitle(spotItem, index);
    const draggable = floorplanSpotEditMode && selectedFloorplanImageIsLayout && !secondary;
    const spotArrowOffset = floorplanOverlayCompactViewport ? -20 : -16;

    return (
      <div
        className={`floorplan-overlay__spot-marker${
          spotItem.spot_id === selectedFloorplanSpotId ? " is-selected" : ""
        }${secondary ? " is-secondary" : ""}${draggable ? " is-editable" : ""}`}
        key={spotItem.spot_id}
        style={{
          left: `${position.left}px`,
          top: `${position.top}px`
        }}
      >
        <button
          aria-label={`选择点位 ${spotTitle}`}
          aria-pressed={spotItem.spot_id === selectedFloorplanSpotId}
          className="floorplan-overlay__spot-marker-button"
          onClick={(event) => {
            event.stopPropagation();
            handleSelectFloorplanSpot(spotItem.spot_id);
          }}
          onPointerCancel={(event) => {
            if (draggable) {
              handleEndFloorplanSpotDrag(event);
            }
          }}
          onPointerDown={(event) => {
            if (draggable) {
              handleStartFloorplanSpotDrag(spotItem.spot_id, event);
              return;
            }
            event.stopPropagation();
          }}
          onPointerMove={(event) => {
            if (draggable) {
              handleMoveFloorplanSpotDrag(event);
            }
          }}
          onPointerUp={(event) => {
            if (draggable) {
              handleEndFloorplanSpotDrag(event);
            }
          }}
          type="button"
        >
          <span className="floorplan-overlay__spot-marker-index">{index + 1}</span>
        </button>
        {draggable ? (
          <button
            aria-label={`调整点位 ${spotTitle} 朝向`}
            className="floorplan-overlay__spot-marker-rotation"
            onClick={(event) => {
              event.preventDefault();
              event.stopPropagation();
            }}
            onPointerCancel={handleEndFloorplanSpotRotate}
            onPointerDown={(event) => {
              handleStartFloorplanSpotRotate(spotItem.spot_id, event);
            }}
            onPointerMove={handleMoveFloorplanSpotRotate}
            onPointerUp={handleEndFloorplanSpotRotate}
            style={{
              transform: `translate(-50%, -50%) rotate(${
                Number(spotItem.angle_degrees) || 0
              }deg) translateY(${spotArrowOffset}px)`
            }}
            tabIndex={-1}
            type="button"
          >
            <span aria-hidden="true" className="floorplan-overlay__spot-marker-arrow" />
          </button>
        ) : (
          <span
            aria-hidden="true"
            className="floorplan-overlay__spot-marker-rotation"
            style={{
              transform: `translate(-50%, -50%) rotate(${
                Number(spotItem.angle_degrees) || 0
              }deg) translateY(${spotArrowOffset}px)`
            }}
          >
            <span className="floorplan-overlay__spot-marker-arrow" />
          </span>
        )}
      </div>
    );
  };

  if (!project) {
    return (
      <section className="detail-card detail-card--placeholder">
        <p className="detail-card__eyebrow">等待选择</p>
        <h2>从左侧结果栏或地图里选一个项目</h2>
        <p className="detail-card__body">
          当前结果集共 {projectCount} 个项目。选中后，这里会展开项目概览、
          户型摘要和房号预览。
        </p>
      </section>
    );
  }

  const setSelectedFloorplanImageIndex = (nextIndex) => {
    setSelectedFloorplan((current) =>
      current
        ? {
            ...current,
            activeImageIndex: nextIndex
          }
        : current
    );
  };

  const cycleSelectedFloorplanImage = (direction) => {
    if (selectedFloorplanImages.length <= 1) {
      return;
    }

    const currentIndex = selectedFloorplan?.activeImageIndex ?? 0;
    const delta = direction === "prev" ? -1 : 1;
    const nextIndex =
      (currentIndex + delta + selectedFloorplanImages.length) %
      selectedFloorplanImages.length;
    setSelectedFloorplanImageIndex(nextIndex);
  };

  const setPreviewMediaIndex = (nextIndex) => {
    setPreviewMedia((current) =>
      current
        ? {
            ...current,
            activeIndex: nextIndex
          }
        : current
    );
  };

  const cyclePreviewMedia = (direction) => {
    if (previewItems.length <= 1) {
      return;
    }

    const currentIndex = previewMedia?.activeIndex ?? 0;
    const delta = direction === "prev" ? -1 : 1;
    const nextIndex = (currentIndex + delta + previewItems.length) % previewItems.length;
    setPreviewMediaIndex(nextIndex);
  };

  const openCurrentFloorplanImagePreview = () => {
    if (!selectedFloorplanImage || !selectedFloorplan) {
      return;
    }

    setPreviewMedia({
      albumTitle: selectedFloorplanImage.label,
      contextLabel: "户型图片",
      items: [
        {
          src: selectedFloorplanImage.src,
          title: `${selectedFloorplan.title} · ${selectedFloorplanImage.label}`
        }
      ],
      activeIndex: 0
    });
  };

  const floorplanEditorBusy = Boolean(floorplanEditor?.loading);
  const reportFloorplanLocalError = (error) => {
    floorplanEditor?.onLocalError?.(error);
  };
  const reportProjectLocalError = (error) => {
    projectEditor?.onLocalError?.(error);
  };
  const floorplanSummaryVisibleDrafts = floorplanSummaryDrafts.filter((draft) => {
    if (!draft) {
      return false;
    }

    return !deletedFloorplanIds.includes(draft.draftId);
  });
  const floorplanViewerToolbar = (
    <div className="floorplan-overlay__viewer-toolbar">
      <div className="floorplan-overlay__viewer-toolbar-main">
        {!floorplanOverlayCompactViewport ? (
          <p className="floorplan-overlay__viewer-hint">
            {selectedFloorplanImage
              ? floorplanViewer.canPan
                ? "已放大，可直接拖动对照细节。"
                : "可在当前卡片里直接缩放、拖拽查看。"
              : "当前户型暂无主图，可直接在这里补上传户型图或评测图。"}
          </p>
        ) : null}
        {!floorplanOverlayCompactViewport && canUploadFloorplanMedia ? (
          <div className="floorplan-overlay__viewer-upload-actions">
            <button
              aria-label="选择户型图上传"
              className="detail-card__tool-button"
              disabled={floorplanEditorBusy || !selectedFloorplanId}
              onClick={() => {
                layoutUploadInputRef.current?.click();
              }}
              type="button"
            >
              上传户型图
            </button>
            <button
              aria-label="选择评测图上传"
              className="detail-card__tool-button"
              disabled={floorplanEditorBusy || !selectedFloorplanId}
              onClick={() => {
                reviewUploadInputRef.current?.click();
              }}
              type="button"
            >
              上传评测图
            </button>
            {floorplanOverlayEditing &&
            canEditFloorplanDetail &&
            selectedFloorplanImage?.image_id ? (
              <button
                aria-label={`删除当前${selectedFloorplanImage.label}`}
                className="detail-card__tool-button detail-card__tool-button--danger"
                disabled={floorplanEditorBusy}
                onClick={() => {
                  handleToggleOverlayImageDelete(selectedFloorplanImage.image_id);
                }}
                type="button"
              >
                删除当前图
              </button>
            ) : null}
          </div>
        ) : null}
      </div>
      <div className="floorplan-overlay__viewer-controls">
        {selectedFloorplanImage && !floorplanOverlayCompactViewport ? (
          <>
            <output
              aria-label="卡片图片缩放百分比"
              className="floorplan-overlay__viewer-scale"
            >
              {floorplanViewer.scalePercent}
            </output>
            <button
              aria-label="缩小卡片图片"
              className="floorplan-overlay__viewer-control"
              disabled={
                floorplanViewer.normalizedTransform.scale <= PREVIEW_MIN_SCALE
              }
              onClick={() => {
                floorplanViewer.handleZoom("out");
              }}
              type="button"
            >
              缩小
            </button>
            <button
              aria-label="放大卡片图片"
              className="floorplan-overlay__viewer-control"
              disabled={
                floorplanViewer.normalizedTransform.scale >= PREVIEW_MAX_SCALE
              }
              onClick={() => {
                floorplanViewer.handleZoom("in");
              }}
              type="button"
            >
              放大
            </button>
            <button
              aria-label="重置卡片图片视图"
              className="floorplan-overlay__viewer-control"
              onClick={() => {
                floorplanViewer.reset();
              }}
              type="button"
            >
              重置
            </button>
            <button
              aria-label={`放大查看${selectedFloorplanImage.label} ${selectedFloorplan.title}`}
              className="floorplan-overlay__viewer-control"
              onClick={openCurrentFloorplanImagePreview}
              type="button"
            >
              全屏
            </button>
          </>
        ) : null}
        {floorplanOverlayCompactViewport ? (
          <>
            {selectedFloorplanReturnBuildingId ? (
              <button
                aria-label="返回楼栋销售"
                className="floorplan-overlay__viewer-control"
                onClick={handleReturnToBuildingSales}
                type="button"
              >
                返回
              </button>
            ) : null}
            {!selectedFloorplanImage ? (
              <button
                aria-label="关闭户型卡片"
                className="floorplan-overlay__viewer-control floorplan-overlay__viewer-close"
                onClick={() => {
                  closeFloorplanOverlay();
                }}
                type="button"
              >
                ×
              </button>
            ) : null}
          </>
        ) : null}
      </div>
    </div>
  );

  const floorplanHiddenMediaInputs = (
    <>
      <input
        accept="image/*"
        aria-label="上传户型图文件"
        onChange={(event) => {
          const file = event.target.files?.[0] || null;
          if (file) {
            void handleFloorplanImageUpload("layout", file);
          }
          event.target.value = "";
        }}
        ref={layoutUploadInputRef}
        style={{ display: "none" }}
        type="file"
      />
      <input
        accept="image/*"
        aria-label="上传评测图文件"
        onChange={(event) => {
          const file = event.target.files?.[0] || null;
          if (file) {
            void handleFloorplanImageUpload("review", file);
          }
          event.target.value = "";
        }}
        ref={reviewUploadInputRef}
        style={{ display: "none" }}
        type="file"
      />
    </>
  );

  const floorplanMediaStage = ({ mobileShell = false } = {}) => (
    <div
      className={`floorplan-overlay__media${
        mobileShell ? " floorplan-overlay__media--mobile-shell" : ""
      }`}
    >
      {floorplanHiddenMediaInputs}
      {!floorplanOverlayCompactViewport ? floorplanViewerToolbar : null}
      {selectedFloorplanImage ? (
        <>
          {mobileShell ? (
            <div className="floorplan-overlay__mobile-stage-row">
              <div
                aria-label="户型图片切换"
                className="floorplan-overlay__switcher floorplan-overlay__switcher--mobile-shell"
              >
                {selectedFloorplanImages.map((imageItem, imageIndex) => (
                  <button
                    aria-pressed={imageIndex === (selectedFloorplan.activeImageIndex ?? 0)}
                    className="floorplan-overlay__switcher-button"
                    key={`${imageItem.label}-${imageIndex}`}
                    onClick={() => {
                      setSelectedFloorplanImageIndex(imageIndex);
                    }}
                    type="button"
                  >
                    {imageItem.label}
                  </button>
                ))}
              </div>
              <div className="floorplan-overlay__switcher-actions">
                {selectedFloorplanReturnBuildingId ? (
                  <button
                    aria-label="返回楼栋销售"
                    className="floorplan-overlay__viewer-control"
                    onClick={handleReturnToBuildingSales}
                    type="button"
                  >
                    返回
                  </button>
                ) : null}
                <button
                  aria-label="关闭户型卡片"
                  className="floorplan-overlay__viewer-control floorplan-overlay__viewer-close"
                  onClick={() => {
                    closeFloorplanOverlay();
                  }}
                  type="button"
                >
                  ×
                </button>
              </div>
            </div>
          ) : null}
          <div className="floorplan-overlay__viewport-shell">
            {selectedFloorplanImages.length > 1 ? (
              <button
                aria-label="上一张户型图片"
                className="floorplan-overlay__nav floorplan-overlay__nav--prev"
                onClick={() => {
                  cycleSelectedFloorplanImage("prev");
                }}
                type="button"
              >
                ‹
              </button>
            ) : null}
            <div
              aria-label="卡片图片查看器"
              className={`floorplan-overlay__viewport${
                floorplanViewer.canPan ? " is-pannable" : ""
              }${
                floorplanViewer.dragging ? " is-dragging" : ""
              }`}
              onClick={() => {
                if (!selectedFloorplanImage) {
                  return;
                }
                if (floorplanOverlayCompactViewport) {
                  if (mobileFloorplanLongPressRef.current?.suppressClick) {
                    clearMobileFloorplanLongPress();
                  }
                  floorplanViewer.consumeInteractionClickSuppression();
                  return;
                }
                if (floorplanViewer.consumeInteractionClickSuppression()) {
                  return;
                }
                openCurrentFloorplanImagePreview();
              }}
              onContextMenu={handleSuppressMobileFloorplanNativeMenu}
              onPointerCancel={floorplanViewer.handlePointerEnd}
              onPointerDown={floorplanViewer.handlePointerDown}
              onPointerMove={floorplanViewer.handlePointerMove}
              onPointerUp={floorplanViewer.handlePointerEnd}
              onWheel={floorplanOverlayCompactViewport ? undefined : floorplanViewer.handleWheel}
              ref={floorplanViewer.setViewportRef}
            >
              {!floorplanOverlayCompactViewport &&
              floorplanOverlayEditMode === "image-overlay-edit" &&
              floorplanImageOverlayRect ? (
                <div className="floorplan-overlay__overlay-frame-layer">
                  <div
                    aria-label="拖动点位层位置"
                    className="floorplan-overlay__overlay-frame"
                    onPointerCancel={handleEndFloorplanImageOverlayDrag}
                    onPointerDown={handleStartFloorplanImageOverlayDrag}
                    onPointerMove={handleMoveFloorplanImageOverlayDrag}
                    onPointerUp={handleEndFloorplanImageOverlayDrag}
                    style={{
                      height: `${floorplanImageOverlayRect.height}px`,
                      left: `${floorplanImageOverlayRect.left}px`,
                      top: `${floorplanImageOverlayRect.top}px`,
                      width: `${floorplanImageOverlayRect.width}px`
                    }}
                  >
                    <span className="floorplan-overlay__overlay-frame-label">
                      点位层
                    </span>
                    <button
                      aria-label="缩放点位层范围"
                      className="floorplan-overlay__overlay-scale-handle"
                      onPointerCancel={handleEndFloorplanImageOverlayScale}
                      onPointerDown={handleStartFloorplanImageOverlayScale}
                      onPointerMove={handleMoveFloorplanImageOverlayScale}
                      onPointerUp={handleEndFloorplanImageOverlayScale}
                      type="button"
                    />
                  </div>
                </div>
              ) : null}
              {selectedFloorplanImageIsLayout ? (
                <div className="floorplan-overlay__spot-layer">
                  {selectedFloorplanSpots.map((spotItem, index) =>
                    renderFloorplanSpotMarker(spotItem, index)
                  )}
                </div>
              ) : null}
              {!selectedFloorplanImageIsLayout && selectedFloorplanImageOverlay.visible ? (
                <div className="floorplan-overlay__spot-layer floorplan-overlay__spot-layer--secondary">
                  {selectedFloorplanSpots.map((spotItem, index) =>
                    renderFloorplanSpotMarker(spotItem, index, {
                      secondary: true
                    })
                  )}
                </div>
              ) : null}
              {floorplanOverlayCompactViewport &&
              selectedFloorplanImageIsLayout &&
              mobileFloorplanCreateMenu ? (
                <div
                  className="floorplan-overlay__mobile-create-menu"
                  style={{
                    left: `${mobileFloorplanCreateMenu.left}px`,
                    top: `${mobileFloorplanCreateMenu.top}px`
                  }}
                >
                  <button
                    aria-label="在此新建点位"
                    className="detail-card__tool-button"
                    onClick={(event) => {
                      event.preventDefault();
                      event.stopPropagation();
                      void handleConfirmMobileFloorplanCreateSpot();
                    }}
                    type="button"
                  >
                    新建点位
                  </button>
                  <button
                    aria-label="取消新建点位"
                    className="floorplan-overlay__mobile-create-menu-dismiss"
                    onClick={(event) => {
                      event.preventDefault();
                      event.stopPropagation();
                      handleDismissMobileFloorplanCreateSpot();
                    }}
                    type="button"
                  >
                    取消
                  </button>
                </div>
              ) : null}
              <div
                className="floorplan-overlay__image-stage"
                key={selectedFloorplanImage.image_id || selectedFloorplanImage.src}
                onClick={(event) => {
                  if (
                    floorplanOverlayEditing &&
                    selectedFloorplanImageIsLayout
                  ) {
                    if (floorplanOverlayCompactViewport) {
                      return;
                    }
                    event.stopPropagation();
                    handleMoveCurrentSpotToViewportPoint(event);
                  }
                }}
                onContextMenu={handleSuppressMobileFloorplanNativeMenu}
                onPointerCancel={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImagePointerEnd
                    : undefined
                }
                onPointerDown={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImagePointerDown
                    : undefined
                }
                onPointerMove={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImagePointerMove
                    : undefined
                }
                onPointerUp={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImagePointerEnd
                    : undefined
                }
                onPointerLeave={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImagePointerEnd
                    : undefined
                }
                onTouchStart={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImageTouchStart
                    : undefined
                }
                onTouchMove={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImageTouchMove
                    : undefined
                }
                onTouchEnd={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImageTouchEnd
                    : undefined
                }
                onTouchCancel={
                  floorplanOverlayCompactViewport
                    ? handleMobileFloorplanImageTouchEnd
                    : undefined
                }
                style={floorplanStageStyle}
              >
                <img
                  alt={`${project.display_name} ${selectedFloorplan.title} ${selectedFloorplanImage.label}`}
                  className="floorplan-overlay__image"
                  draggable="false"
                  onContextMenu={handleSuppressMobileFloorplanNativeMenu}
                  onLoad={floorplanViewer.handleImageLoad}
                  ref={floorplanViewer.setImageRef}
                  src={selectedFloorplanImage.src}
                />
              </div>
            </div>
            {selectedFloorplanImages.length > 1 ? (
              <button
                aria-label="下一张户型图片"
                className="floorplan-overlay__nav floorplan-overlay__nav--next"
                onClick={() => {
                  cycleSelectedFloorplanImage("next");
                }}
                type="button"
              >
                ›
              </button>
            ) : null}
          </div>
          {!mobileShell ? (
            <div aria-label="户型图片切换" className="floorplan-overlay__switcher">
              {selectedFloorplanImages.map((imageItem, imageIndex) => (
                <button
                  aria-pressed={imageIndex === (selectedFloorplan.activeImageIndex ?? 0)}
                  className="floorplan-overlay__switcher-button"
                  key={`${imageItem.label}-${imageIndex}`}
                  onClick={() => {
                    setSelectedFloorplanImageIndex(imageIndex);
                  }}
                  type="button"
                >
                  {imageItem.label}
                </button>
              ))}
            </div>
          ) : null}
        </>
      ) : (
        <div className="floorplan-overlay__image floorplan-overlay__image--empty">
          <strong>未知</strong>
          <span>当前户型暂无主图，可直接在左上角补上传户型图或评测图。</span>
        </div>
      )}
    </div>
  );

  const handleEnterFloorplanSummaryEditMode = async () => {
    if (!floorplanEditor || !canEditFloorplanSummary) {
      return;
    }
    const acquired = await floorplanEditor.onEnterSummaryEditMode?.();
    if (acquired === false) {
      return;
    }

    setFloorplanSummaryDrafts(
      floorplans.map((floorplan, index) => buildFloorplanDraft(floorplan, index))
    );
    setDeletedFloorplanIds([]);
    setFloorplanSummaryEditing(true);
  };

  const handleExitFloorplanSummaryEditMode = async () => {
    setFloorplanSummaryEditing(false);
    setFloorplanSummaryDrafts([]);
    setDeletedFloorplanIds([]);
    await floorplanEditor?.onExitEditMode?.();
  };

  const handleFloorplanSummaryDraftChange = (draftId, fieldName, value) => {
    setFloorplanSummaryDrafts((current) =>
      current.map((draft) =>
        draft?.draftId === draftId
          ? {
              ...draft,
              [fieldName]: value
            }
          : draft
      )
    );
  };

  const handleAddFloorplanSummaryDraft = () => {
    setFloorplanSummaryDrafts((current) => [...current, buildNewFloorplanDraft()]);
  };

  const handleDeleteFloorplanSummaryDraft = (draft) => {
    if (!draft) {
      return;
    }

    if (draft.isNew || !draft.floorplan_id) {
      setFloorplanSummaryDrafts((current) =>
        current.filter((item) => item?.draftId !== draft.draftId)
      );
      return;
    }

    setDeletedFloorplanIds((current) => toggleEntityId(current, draft.draftId));
  };

  const handleSaveFloorplanSummary = async () => {
    if (!floorplanEditor) {
      return;
    }

    try {
      for (const floorplanId of deletedFloorplanIds) {
        if (floorplanId) {
          await floorplanEditor.onDeleteFloorplan?.(floorplanId);
        }
      }

      for (const draft of floorplanSummaryVisibleDrafts) {
        const payload = buildFloorplanMutationPayload(draft);

        if (draft.isNew || !draft.floorplan_id) {
          if (hasMeaningfulFloorplanPayload(payload)) {
            await floorplanEditor.onCreateFloorplan?.(payload);
          }
          continue;
        }

        const sourceIndex = floorplans.findIndex(
          (floorplan, index) => getFloorplanLookupKey(floorplan, index) === draft.draftId
        );
        const sourceFloorplan = sourceIndex >= 0 ? floorplans[sourceIndex] : null;
        const sourcePayload = sourceFloorplan
          ? buildComparableFloorplanPayload(sourceFloorplan, sourceIndex)
          : null;

        if (!floorplanPayloadsMatch(sourcePayload, payload)) {
          await floorplanEditor.onUpdateFloorplan?.(draft.floorplan_id, payload);
        }
      }

      await handleExitFloorplanSummaryEditMode();
    } catch (error) {
      reportFloorplanLocalError(error);
    }
  };

  const focusFloorplanLayoutImage = () => {
    if (!selectedFloorplan || selectedFloorplanImages.length === 0) {
      return;
    }

    const layoutImageIndex = findPreferredFloorplanImageIndex(selectedFloorplanImages);
    if ((selectedFloorplan.activeImageIndex ?? 0) !== layoutImageIndex) {
      setSelectedFloorplanImageIndex(layoutImageIndex);
    }
  };

  const initializeFloorplanOverlayEditDrafts = ({
    nextSelectedSpotId,
    nextSpotDrafts
  } = {}) => {
    if (!selectedFloorplan) {
      return;
    }

    const sourceSpots = Array.isArray(nextSpotDrafts)
      ? nextSpotDrafts
      : buildFloorplanSpotDrafts(selectedFloorplan.item);
    const resolvedSelectedSpotId =
      nextSelectedSpotId !== undefined
        ? nextSelectedSpotId
        : selectedFloorplanSpotId ||
          findDefaultFloorplanSpotId(
            sourceSpots,
            selectedFloorplan.item?.photos,
            selectedFloorplan.item?.notes
          );

    setFloorplanOverlayDraft(buildFloorplanDraft(selectedFloorplan.item, 0));
    setDeletedOverlayImageIds([]);
    setDeletedOverlayPhotoIds([]);
    setDeletedOverlayNoteIds([]);
    setOverlayImageDrafts(buildFloorplanImageOverlayDrafts(selectedFloorplan.item));
    setOverlayNoteDrafts(buildFloorplanNoteDrafts(selectedFloorplan.item));
    setOverlayPhotoSpotAssignments(
      buildFloorplanPhotoSpotAssignments(selectedFloorplan.item)
    );
    setOverlaySpotDrafts(sourceSpots);
    setSelectedFloorplanContextItems([]);
    setSelectedFloorplanSpotId(resolvedSelectedSpotId || null);
    setFloorplanOverlayEditing(true);
  };

  const handleEnterFloorplanOverlayEditMode = async () => {
    if (!floorplanEditor || !canEditFloorplanDetail || !selectedFloorplan) {
      return;
    }
    const acquired = await floorplanEditor.onEnterDetailEditMode?.();
    if (acquired === false) {
      return;
    }

    focusFloorplanLayoutImage();
    initializeFloorplanOverlayEditDrafts();
  };

  const handleExitFloorplanOverlayEditMode = async () => {
    setFloorplanOverlayEditing(false);
    setMobileFloorplanPointEditMode(false);
    setFloorplanOverlayDraft(null);
    setDeletedOverlayImageIds([]);
    setDeletedOverlayPhotoIds([]);
    setDeletedOverlayNoteIds([]);
    setOverlayImageDrafts({});
    setOverlayNoteDrafts([]);
    setOverlayPhotoSpotAssignments({});
    setOverlaySpotDrafts([]);
    setSelectedFloorplanContextItems([]);
    await floorplanEditor?.onExitEditMode?.();
  };

  const handleFloorplanOverlayDraftChange = (fieldName, value) => {
    setFloorplanOverlayDraft((current) =>
      current
        ? {
            ...current,
            [fieldName]: value
          }
        : current
    );
  };

  const handleOverlayNoteDraftChange = (draftId, fieldName, value) => {
    setOverlayNoteDrafts((current) =>
      current.map((draft) =>
        draft?.draftId === draftId
          ? {
              ...draft,
              [fieldName]: value
            }
          : draft
      )
    );
  };

  const handleToggleOverlayImageDelete = (imageId) => {
    setDeletedOverlayImageIds((current) => toggleEntityId(current, imageId));
  };

  const handleToggleOverlayPhotoDelete = (photoId) => {
    setDeletedOverlayPhotoIds((current) => toggleEntityId(current, photoId));
  };

  const handleToggleOverlayNoteDelete = (noteId) => {
    setDeletedOverlayNoteIds((current) => toggleEntityId(current, noteId));
  };

  const handleSelectFloorplanTab = (floorplan, index) => {
    if (floorplanOverlayEditing) {
      return;
    }

    const nextImageItems = buildFloorplanImageItems(floorplan);
    void openFloorplanCard(
      floorplan,
      index,
      findPreferredFloorplanImageIndex(nextImageItems),
      {
        returnBuildingId: selectedFloorplanReturnBuildingId
      }
    );
  };

  const handleSelectMobileFloorplanPanelTab = (tab) => {
    const nextTab = tab === "spot" ? "spot" : "info";
    setMobileFloorplanPanelTab(nextTab);
    if (floorplanOverlayCompactViewport && nextTab === "spot") {
      ensureMobileFloorplanSheetMedium();
    }
  };

  const handleSelectFloorplanSpot = (spotId) => {
    setSelectedFloorplanSpotId(spotId);
    setShowUnlinkedFloorplanContent(false);
    if (floorplanOverlayCompactViewport && spotId) {
      setMobileFloorplanPanelTab("spot");
      if (!mobileFloorplanPointEditMode) {
        ensureMobileFloorplanSheetMedium();
      }
    }
    const linkedPhoto = orderedOverlayPhotos.find((photoItem) => photoItem?.spot_id === spotId);
    if (linkedPhoto?.photo_id) {
      setSelectedFloorplanLeadPhotoId(linkedPhoto.photo_id);
    }
  };

  const handleAddFloorplanSpot = async (norm = null) => {
    if (!selectedFloorplanId || !selectedFloorplan) {
      return;
    }

    focusFloorplanLayoutImage();
    if (!floorplanOverlayEditing) {
      pendingFloorplanSpotCreationRef.current =
        norm && typeof norm === "object"
          ? {
              x_norm: clampNumber(Number(norm.x_norm) || 0.5, 0, 1),
              y_norm: clampNumber(Number(norm.y_norm) || 0.5, 0, 1)
            }
          : {};
      await handleEnterFloorplanOverlayEditMode();
      return;
    }

    const nextSpot = createFloorplanSpotDraft(
      selectedFloorplanId,
      overlaySpotDrafts.length
    );
    if (norm && typeof norm === "object") {
      nextSpot.x_norm = clampNumber(Number(norm.x_norm) || 0.5, 0, 1);
      nextSpot.y_norm = clampNumber(Number(norm.y_norm) || 0.5, 0, 1);
    }
    preserveUnlinkedFloorplanContentRef.current = showUnlinkedFloorplanContent;
    setOverlaySpotDrafts((current) => [...current, nextSpot]);
    setSelectedFloorplanSpotId(nextSpot.spot_id);
    setMobileFloorplanPanelTab("spot");
    setMobileFloorplanPointEditMode(false);
    if (floorplanOverlayCompactViewport) {
      ensureMobileFloorplanSheetMedium();
    }
  };

  const handleEnterMobileFloorplanPointEditMode = async () => {
    if (!selectedFloorplanImageIsLayout) {
      return;
    }

    if (!floorplanOverlayEditing) {
      await handleEnterFloorplanOverlayEditMode();
    }

    setMobileFloorplanPointEditMode(true);
    setMobileFloorplanPanelTab("spot");
    setMobileFloorplanSheetHeight(mobileFloorplanSheet.heights.collapsed);
  };

  const handleExitMobileFloorplanPointEditMode = () => {
    setMobileFloorplanPointEditMode(false);
    ensureMobileFloorplanSheetMedium();
  };

  const handleDeleteFloorplanSpot = (spotId) => {
    setOverlaySpotDrafts((current) =>
      current.filter((spotItem) => spotItem.spot_id !== spotId)
    );
    setOverlayPhotoSpotAssignments((current) => {
      const nextAssignments = { ...current };
      Object.entries(nextAssignments).forEach(([photoId, linkedSpotId]) => {
        if (linkedSpotId === spotId) {
          nextAssignments[photoId] = null;
        }
      });
      return nextAssignments;
    });
    setOverlayNoteDrafts((current) =>
      current.map((noteDraft) =>
        noteDraft?.spot_id === spotId
          ? {
              ...noteDraft,
              spot_id: null
            }
          : noteDraft
      )
    );
  };

  const handleFloorplanSpotDraftChange = (spotId, fieldName, value) => {
    setOverlaySpotDrafts((current) =>
      current.map((spotItem) => {
        if (spotItem.spot_id !== spotId) {
          return spotItem;
        }

        if (fieldName === "x_norm" || fieldName === "y_norm") {
          return {
            ...spotItem,
            [fieldName]: clampNumber(Number(value) || 0, 0, 1)
          };
        }

        if (fieldName === "angle_degrees") {
          return {
            ...spotItem,
            angle_degrees: Number(value) || 0
          };
        }

        return {
          ...spotItem,
          [fieldName]: value
        };
      })
    );
  };

  const moveFloorplanSpotToViewportPoint = (spotId, viewportPoint) => {
    if (
      !floorplanOverlayEditing ||
      !selectedFloorplanImageIsLayout ||
      !spotId ||
      !floorplanViewer.viewportRef.current
    ) {
      return;
    }

    const nextNorm = resolveFloorplanSpotNormForViewportPoint(
      viewportPoint,
      floorplanViewer.layout,
      floorplanViewer.normalizedTransform,
      floorplanViewer.viewportRef.current
    );
    if (!nextNorm) {
      return;
    }

    handleFloorplanSpotDraftChange(spotId, "x_norm", nextNorm.x_norm);
    handleFloorplanSpotDraftChange(spotId, "y_norm", nextNorm.y_norm);
  };

  const rotateFloorplanSpotToViewportPoint = (spotId, viewportPoint) => {
    if (
      !floorplanOverlayEditing ||
      !selectedFloorplanImageIsLayout ||
      !spotId ||
      !floorplanViewer.viewportRef.current
    ) {
      return;
    }

    const sourceSpot = overlaySpotDrafts.find((spotItem) => spotItem.spot_id === spotId);
    if (!sourceSpot) {
      return;
    }

    const position = resolveFloorplanSpotViewportPosition({
      spotItem: sourceSpot,
      layout: floorplanViewer.layout,
      overlay: selectedFloorplanImageOverlay,
      transform: floorplanViewer.normalizedTransform
    });
    if (!position) {
      return;
    }

    const viewportRect = floorplanViewer.viewportRef.current.getBoundingClientRect();
    const centerX = viewportRect.left + position.left;
    const centerY = viewportRect.top + position.top;
    const dx = viewportPoint.clientX - centerX;
    const dy = viewportPoint.clientY - centerY;
    if (Math.hypot(dx, dy) < 4) {
      return;
    }

    const angleDegrees = (Math.atan2(dx, -dy) * 180) / Math.PI;
    handleFloorplanSpotDraftChange(
      spotId,
      "angle_degrees",
      Math.round((angleDegrees + 360) % 360)
    );
  };

  const handleStartFloorplanSpotDrag = (spotId, event) => {
    if (
      !floorplanOverlayEditing ||
      !selectedFloorplanImageIsLayout ||
      !spotId
    ) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    handleSelectFloorplanSpot(spotId);
    floorplanSpotDragRef.current = {
      moved: false,
      pointerId: event.pointerId,
      spotId
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
    moveFloorplanSpotToViewportPoint(spotId, event);
  };

  const handleMoveFloorplanSpotDrag = (event) => {
    const dragState = floorplanSpotDragRef.current;
    if (!dragState || dragState.pointerId !== event.pointerId) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    dragState.moved = true;
    moveFloorplanSpotToViewportPoint(dragState.spotId, event);
  };

  const handleEndFloorplanSpotDrag = (event) => {
    const dragState = floorplanSpotDragRef.current;
    if (!dragState || dragState.pointerId !== event.pointerId) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.releasePointerCapture?.(event.pointerId);
    floorplanSpotDragRef.current = null;
  };

  const handleStartFloorplanSpotRotate = (spotId, event) => {
    if (
      !floorplanOverlayEditing ||
      !selectedFloorplanImageIsLayout ||
      !spotId
    ) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    handleSelectFloorplanSpot(spotId);
    floorplanSpotRotateRef.current = {
      pointerId: event.pointerId,
      spotId
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
    rotateFloorplanSpotToViewportPoint(spotId, event);
  };

  const handleMoveFloorplanSpotRotate = (event) => {
    const rotateState = floorplanSpotRotateRef.current;
    if (!rotateState || rotateState.pointerId !== event.pointerId) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    rotateFloorplanSpotToViewportPoint(rotateState.spotId, event);
  };

  const handleEndFloorplanSpotRotate = (event) => {
    const rotateState = floorplanSpotRotateRef.current;
    if (!rotateState || rotateState.pointerId !== event.pointerId) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.releasePointerCapture?.(event.pointerId);
    floorplanSpotRotateRef.current = null;
  };

  const handleMoveCurrentSpotToViewportPoint = (event) => {
    if (
      !floorplanOverlayEditing ||
      !selectedFloorplanImageIsLayout ||
      !selectedFloorplanSpotId
    ) {
      return;
    }

    if (floorplanViewer.consumeInteractionClickSuppression()) {
      return;
    }

    moveFloorplanSpotToViewportPoint(selectedFloorplanSpotId, event);
  };

  const clearMobileFloorplanLongPress = ({ preserveSuppression = false } = {}) => {
    const currentState = mobileFloorplanLongPressRef.current;
    if (currentState?.timerId) {
      window.clearTimeout(currentState.timerId);
    }
    mobileFloorplanLongPressRef.current = preserveSuppression
      ? {
          suppressClick: Boolean(currentState?.suppressClick)
        }
      : null;
  };

  const handleConfirmMobileFloorplanCreateSpot = async () => {
    const pendingMenu = mobileFloorplanCreateMenu;
    setMobileFloorplanCreateMenu(null);
    if (!pendingMenu?.norm) {
      return;
    }
    await handleAddFloorplanSpot(pendingMenu.norm);
  };

  const handleDismissMobileFloorplanCreateSpot = () => {
    setMobileFloorplanCreateMenu(null);
  };

  const handleSuppressMobileFloorplanNativeMenu = (event) => {
    if (!floorplanOverlayCompactViewport) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
  };

  const scheduleMobileFloorplanCreateMenu = ({
    clientX,
    clientY,
    identifier,
    source
  }) => {
    if (
      !floorplanOverlayCompactViewport ||
      !selectedFloorplanImageIsLayout ||
      !selectedFloorplanId ||
      mobileFloorplanPointEditMode
    ) {
      clearMobileFloorplanLongPress();
      return;
    }

    const currentState = mobileFloorplanLongPressRef.current;
    if (
      currentState &&
      (currentState.identifier !== identifier || currentState.source !== source)
    ) {
      clearMobileFloorplanLongPress();
    }

    const timerId = window.setTimeout(() => {
      const viewportRect = floorplanViewer.viewportRef.current?.getBoundingClientRect?.();
      const nextNorm = resolveFloorplanSpotNormForViewportPoint(
        {
          clientX,
          clientY
        },
        floorplanViewer.layout,
        floorplanViewer.normalizedTransform,
        floorplanViewer.viewportRef.current
      );
      mobileFloorplanLongPressRef.current = {
        identifier,
        source,
        suppressClick: true,
        timerId: null,
        triggered: true
      };
      if (!nextNorm || !viewportRect) {
        return;
      }
      const relativeLeft = clampNumber(clientX - viewportRect.left, 56, viewportRect.width - 56);
      const relativeTop = clampNumber(clientY - viewportRect.top, 48, viewportRect.height - 24);
      setMobileFloorplanCreateMenu({
        left: relativeLeft,
        norm: nextNorm,
        top: relativeTop
      });
    }, 420);

    mobileFloorplanLongPressRef.current = {
      identifier,
      originClientX: clientX,
      originClientY: clientY,
      source,
      suppressClick: false,
      timerId,
      triggered: false
    };
  };

  const maybeCancelMobileFloorplanLongPress = ({
    clientX,
    clientY,
    identifier,
    source
  }) => {
    const currentState = mobileFloorplanLongPressRef.current;
    if (
      !currentState ||
      currentState.identifier !== identifier ||
      currentState.source !== source
    ) {
      return;
    }

    if (currentState.triggered) {
      return;
    }

    const deltaX = clientX - (currentState.originClientX || 0);
    const deltaY = clientY - (currentState.originClientY || 0);
    if (Math.hypot(deltaX, deltaY) > 22) {
      clearMobileFloorplanLongPress();
    }
  };

  const finalizeMobileFloorplanLongPress = ({ identifier, source }) => {
    const currentState = mobileFloorplanLongPressRef.current;
    if (
      !currentState ||
      currentState.identifier !== identifier ||
      currentState.source !== source
    ) {
      return;
    }

    const suppressClick = Boolean(currentState.suppressClick || currentState.triggered);
    clearMobileFloorplanLongPress({ preserveSuppression: suppressClick });
  };

  const isMobileFloorplanLongPressPointer = (event) => {
    if (!floorplanOverlayCompactViewport || !event) {
      return false;
    }

    if (event.pointerType === "mouse" || event.pointerType === "pen") {
      return event.button === 0;
    }

    return false;
  };

  const handleMobileFloorplanImagePointerDown = (event) => {
    if (
      !floorplanOverlayCompactViewport ||
      !selectedFloorplanImageIsLayout ||
      !selectedFloorplanId ||
      mobileFloorplanPointEditMode
    ) {
      clearMobileFloorplanLongPress();
      return;
    }

    if (event.pointerType === "touch") {
      return;
    }

    if (!isMobileFloorplanLongPressPointer(event)) {
      clearMobileFloorplanLongPress();
      return;
    }

    scheduleMobileFloorplanCreateMenu({
      clientX: event.clientX,
      clientY: event.clientY,
      identifier: event.pointerId,
      source: "pointer"
    });
  };

  const handleMobileFloorplanImagePointerMove = (event) => {
    if (event.pointerType === "touch") {
      return;
    }

    maybeCancelMobileFloorplanLongPress({
      clientX: event.clientX,
      clientY: event.clientY,
      identifier: event.pointerId,
      source: "pointer"
    });
  };

  const handleMobileFloorplanImagePointerEnd = (event) => {
    if (event.pointerType === "touch") {
      return;
    }

    finalizeMobileFloorplanLongPress({
      identifier: event.pointerId,
      source: "pointer"
    });
  };

  const handleMobileFloorplanImageTouchStart = (event) => {
    const primaryTouch = event.touches?.[0] || null;
    if (!primaryTouch || event.touches.length !== 1) {
      clearMobileFloorplanLongPress();
      return;
    }

    scheduleMobileFloorplanCreateMenu({
      clientX: primaryTouch.clientX,
      clientY: primaryTouch.clientY,
      identifier: primaryTouch.identifier,
      source: "touch"
    });
  };

  const handleMobileFloorplanImageTouchMove = (event) => {
    const primaryTouch = event.touches?.[0] || null;
    if (!primaryTouch || event.touches.length !== 1) {
      clearMobileFloorplanLongPress();
      return;
    }

    maybeCancelMobileFloorplanLongPress({
      clientX: primaryTouch.clientX,
      clientY: primaryTouch.clientY,
      identifier: primaryTouch.identifier,
      source: "touch"
    });
  };

  const handleMobileFloorplanImageTouchEnd = (event) => {
    const touchPoint = event.changedTouches?.[0] || null;
    if (!touchPoint) {
      clearMobileFloorplanLongPress();
      return;
    }

    finalizeMobileFloorplanLongPress({
      identifier: touchPoint.identifier,
      source: "touch"
    });
  };

  const handleSelectLeadOverlayPhoto = (photoItem) => {
    if (!photoItem?.photo_id) {
      return;
    }

    setSelectedFloorplanLeadPhotoId(photoItem.photo_id);
    if (photoItem.spot_id) {
      setSelectedFloorplanSpotId(photoItem.spot_id);
    }
  };

  const handleToggleFloorplanContextSelection = (kind, entityId) => {
    const selectionKey = buildFloorplanContextSelectionKey(kind, entityId);
    setSelectedFloorplanContextItems((current) =>
      current.includes(selectionKey)
        ? current.filter((itemKey) => itemKey !== selectionKey)
        : [...current, selectionKey]
    );
  };

  const handleClearFloorplanContextSelection = () => {
    setSelectedFloorplanContextItems([]);
  };

  const handleReassignFloorplanPhoto = (photoId, spotId) => {
    if (!photoId) {
      return;
    }

    setOverlayPhotoSpotAssignments((current) => ({
      ...current,
      [photoId]: spotId || null
    }));
  };

  const handleReassignFloorplanNote = (noteId, spotId) => {
    if (!noteId) {
      return;
    }

    setOverlayNoteDrafts((current) =>
      current.map((noteDraft) =>
        noteDraft?.note_id === noteId
          ? {
              ...noteDraft,
              spot_id: spotId || null
            }
          : noteDraft
      )
    );
  };

  const handleReassignSelectedFloorplanContext = (spotId) => {
    if (!floorplanOverlayEditing) {
      return;
    }

    const nextSpotId = spotId || null;
    if (selectedFloorplanContextItems.length === 0) {
      return;
    }

    const selectedItemSet = new Set(selectedFloorplanContextItems);
    setOverlayPhotoSpotAssignments((current) => {
      const nextAssignments = { ...current };
      visibleOverlayPhotos.forEach((photoItem) => {
        if (
          photoItem?.photo_id &&
          selectedItemSet.has(buildFloorplanContextSelectionKey("photo", photoItem.photo_id))
        ) {
          nextAssignments[photoItem.photo_id] = nextSpotId;
        }
      });
      return nextAssignments;
    });
    setOverlayNoteDrafts((current) =>
      current.map((noteDraft) => {
        if (
          noteDraft?.note_id &&
          selectedItemSet.has(buildFloorplanContextSelectionKey("note", noteDraft.note_id))
        ) {
          return {
            ...noteDraft,
            spot_id: nextSpotId
          };
        }
        return noteDraft;
      })
    );
  };

  const handleImageOverlayDraftChange = (imageId, fieldName, value) => {
    if (!imageId) {
      return;
    }

    setOverlayImageDrafts((current) => {
      const currentDraft = current[imageId] || {
        flip_x: false,
        offset_x_norm: 0,
        offset_y_norm: 0,
        scale: 1,
        visible: false
      };

      let nextValue = value;
      if (fieldName === "offset_x_norm" || fieldName === "offset_y_norm") {
        nextValue = clampNumber(Number(value) || 0, -1, 1);
      } else if (fieldName === "scale") {
        nextValue = clampNumber(Number(value) || 1, 0.25, 3);
      } else if (fieldName === "flip_x" || fieldName === "visible") {
        nextValue = Boolean(value);
      }

      return {
        ...current,
        [imageId]: {
          ...currentDraft,
          [fieldName]: nextValue
        }
      };
    });
  };

  const handleStartFloorplanImageOverlayDrag = (event) => {
    if (
      !floorplanOverlayEditing ||
      floorplanOverlayEditMode !== "image-overlay-edit" ||
      !selectedFloorplanImage?.image_id ||
      !floorplanViewer.layout
    ) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    floorplanImageOverlayDragRef.current = {
      originOffsetXNorm: Number(selectedFloorplanImageOverlay?.offset_x_norm) || 0,
      originOffsetYNorm: Number(selectedFloorplanImageOverlay?.offset_y_norm) || 0,
      pointerId: event.pointerId,
      startClientX: event.clientX,
      startClientY: event.clientY
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  };

  const handleMoveFloorplanImageOverlayDrag = (event) => {
    const dragState = floorplanImageOverlayDragRef.current;
    if (
      !dragState ||
      dragState.pointerId !== event.pointerId ||
      !selectedFloorplanImage?.image_id ||
      !floorplanViewer.layout
    ) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    const viewportScale = Number(floorplanViewer.normalizedTransform.scale) || PREVIEW_MIN_SCALE;
    const deltaXNorm =
      (event.clientX - dragState.startClientX) /
      (floorplanViewer.layout.fittedWidth * viewportScale);
    const deltaYNorm =
      (event.clientY - dragState.startClientY) /
      (floorplanViewer.layout.fittedHeight * viewportScale);
    handleImageOverlayDraftChange(
      selectedFloorplanImage.image_id,
      "offset_x_norm",
      dragState.originOffsetXNorm + deltaXNorm
    );
    handleImageOverlayDraftChange(
      selectedFloorplanImage.image_id,
      "offset_y_norm",
      dragState.originOffsetYNorm + deltaYNorm
    );
  };

  const handleEndFloorplanImageOverlayDrag = (event) => {
    const dragState = floorplanImageOverlayDragRef.current;
    if (!dragState || dragState.pointerId !== event.pointerId) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.releasePointerCapture?.(event.pointerId);
    floorplanImageOverlayDragRef.current = null;
  };

  const handleStartFloorplanImageOverlayScale = (event) => {
    if (
      !floorplanOverlayEditing ||
      floorplanOverlayEditMode !== "image-overlay-edit" ||
      !selectedFloorplanImage?.image_id ||
      !floorplanViewer.layout
    ) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    const spotBounds = resolveFloorplanOverlaySpotBounds({
      layout: floorplanViewer.layout,
      overlay: selectedFloorplanImageOverlay,
      spots: selectedFloorplanSpots,
      transform: floorplanViewer.normalizedTransform
    });
    floorplanImageOverlayScaleRef.current = {
      originOffsetXNorm: Number(selectedFloorplanImageOverlay?.offset_x_norm) || 0,
      originOffsetYNorm: Number(selectedFloorplanImageOverlay?.offset_y_norm) || 0,
      originScale:
        Number.isFinite(Number(selectedFloorplanImageOverlay?.scale)) &&
        Number(selectedFloorplanImageOverlay.scale) > 0
          ? Number(selectedFloorplanImageOverlay.scale)
          : 1,
      pointerId: event.pointerId,
      spotBounds,
      startClientX: event.clientX,
      startClientY: event.clientY
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  };

  const handleMoveFloorplanImageOverlayScale = (event) => {
    const scaleState = floorplanImageOverlayScaleRef.current;
    if (
      !scaleState ||
      scaleState.pointerId !== event.pointerId ||
      !selectedFloorplanImage?.image_id ||
      !floorplanViewer.layout
    ) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    const viewportScale = Number(floorplanViewer.normalizedTransform.scale) || PREVIEW_MIN_SCALE;
    const deltaWidth = event.clientX - scaleState.startClientX;
    const deltaHeight = event.clientY - scaleState.startClientY;
    if (scaleState.spotBounds) {
      const { minRawX, minRawY, maxRawX, maxRawY, contentWidth, contentHeight } =
        scaleState.spotBounds;
      const rawSpanX = Math.max(0, maxRawX - minRawX);
      const rawSpanY = Math.max(0, maxRawY - minRawY);
      const widthDenominator = rawSpanX * floorplanViewer.layout.fittedWidth * viewportScale;
      const heightDenominator = rawSpanY * floorplanViewer.layout.fittedHeight * viewportScale;
      const nextContentWidth = Math.max(8, contentWidth + deltaWidth);
      const nextContentHeight = Math.max(8, contentHeight + deltaHeight);
      const scaleByWidth =
        widthDenominator > 0 ? nextContentWidth / widthDenominator : scaleState.originScale;
      const scaleByHeight =
        heightDenominator > 0 ? nextContentHeight / heightDenominator : scaleState.originScale;
      const nextScale = clampNumber(
        Math.max(scaleByWidth, scaleByHeight),
        0.25,
        3
      );
      const anchorLeftNorm =
        scaleState.originOffsetXNorm + minRawX * scaleState.originScale;
      const anchorTopNorm =
        scaleState.originOffsetYNorm + minRawY * scaleState.originScale;
      handleImageOverlayDraftChange(
        selectedFloorplanImage.image_id,
        "scale",
        nextScale
      );
      handleImageOverlayDraftChange(
        selectedFloorplanImage.image_id,
        "offset_x_norm",
        anchorLeftNorm - minRawX * nextScale
      );
      handleImageOverlayDraftChange(
        selectedFloorplanImage.image_id,
        "offset_y_norm",
        anchorTopNorm - minRawY * nextScale
      );
      return;
    }

    const deltaXNorm =
      deltaWidth / (floorplanViewer.layout.fittedWidth * viewportScale);
    const deltaYNorm =
      deltaHeight / (floorplanViewer.layout.fittedHeight * viewportScale);
    handleImageOverlayDraftChange(
      selectedFloorplanImage.image_id,
      "scale",
      scaleState.originScale + Math.max(deltaXNorm, deltaYNorm)
    );
  };

  const handleEndFloorplanImageOverlayScale = (event) => {
    const scaleState = floorplanImageOverlayScaleRef.current;
    if (!scaleState || scaleState.pointerId !== event.pointerId) {
      return;
    }

    event.preventDefault();
    event.stopPropagation();
    event.currentTarget.releasePointerCapture?.(event.pointerId);
    floorplanImageOverlayScaleRef.current = null;
  };

  const handleSaveFloorplanOverlay = async () => {
    if (!floorplanEditor || !selectedFloorplanId || !floorplanOverlayDraft) {
      return;
    }

    try {
      const draftPayload = buildFloorplanMutationPayload(floorplanOverlayDraft);
      const notesById = new Map(
        selectedFloorplanNotesBase
          .filter((note) => note?.note_id)
          .map((note) => [note.note_id, note])
      );
      const noteUpdates = [];

      for (const noteDraft of visibleOverlayNoteDrafts) {
        if (!noteDraft?.note_id) {
          continue;
        }

        const sourceNote = notesById.get(noteDraft.note_id);
        const sourceBody = sourceNote?.body || "";
        const sourceSpotId = sourceNote?.spot_id || null;
        const sourceSortOrder = Number.isFinite(Number(sourceNote?.sort_order))
          ? Number(sourceNote.sort_order)
          : 0;
        const draftSortOrder = Number.isFinite(Number(noteDraft?.sort_order))
          ? Number(noteDraft.sort_order)
          : 0;
        if (
          sourceBody !== noteDraft.body ||
          sourceSpotId !== (noteDraft?.spot_id || null) ||
          sourceSortOrder !== draftSortOrder
        ) {
          noteUpdates.push({
            body: noteDraft.body,
            note_id: noteDraft.note_id,
            sort_order: draftSortOrder,
            spot_id: noteDraft?.spot_id || null
          });
        }
      }

      const photoSpotUpdates = visibleOverlayPhotos
        .filter((photoItem) => photoItem?.photo_id)
        .map((photoItem) => ({
          photo_id: photoItem.photo_id,
          spot_id:
            floorplanOverlayEditing && photoItem.photo_id
              ? overlayPhotoSpotAssignments[photoItem.photo_id] ?? null
              : photoItem.spot_id || null
        }))
        .filter((photoItem) => photoItem.photo_id);

      const imageOverlayUpdates = selectedFloorplanImages
        .filter((imageItem) => imageItem?.image_id && imageItem.kind !== "layout")
        .map((imageItem) => ({
          image_id: imageItem.image_id,
          ...(overlayImageDrafts[imageItem.image_id] || {
            flip_x: false,
            offset_x_norm: 0,
            offset_y_norm: 0,
            scale: 1,
            visible: false
          })
        }));
      await floorplanEditor.onUpdateFloorplanEditSession?.(selectedFloorplanId, {
        deleted_image_ids: deletedOverlayImageIds.filter(Boolean),
        deleted_note_ids: deletedOverlayNoteIds.filter(Boolean),
        deleted_photo_ids: deletedOverlayPhotoIds.filter(Boolean),
        floorplan: draftPayload,
        image_overlay_updates: imageOverlayUpdates,
        note_updates: noteUpdates,
        photo_spot_updates: photoSpotUpdates,
        spots: overlaySpotDrafts.map((spotItem, index) => ({
          angle_degrees: Number(spotItem.angle_degrees) || 0,
          sort_order: Number.isFinite(Number(spotItem.sort_order))
            ? Number(spotItem.sort_order)
            : index,
          spot_id: spotItem.spot_id,
          title: spotItem.title || "",
          x_norm: clampNumber(Number(spotItem.x_norm) || 0, 0, 1),
          y_norm: clampNumber(Number(spotItem.y_norm) || 0, 0, 1)
        }))
      });
    } catch (error) {
      reportFloorplanLocalError(error);
    }
  };

  const captureFloorplanOverlayEditingContext = () => {
    if (!floorplanOverlayEditing) {
      return null;
    }

    return {
      mobilePanelTab: mobileFloorplanPanelTab,
      pointEditMode: mobileFloorplanPointEditMode,
      selectedSpotId: selectedFloorplanSpotId || null,
      showUnlinkedContent: showUnlinkedFloorplanContent,
      spotDrafts: overlaySpotDrafts
    };
  };

  const restoreFloorplanOverlayEditingContext = (context) => {
    if (!context || !floorplanOverlayEditing) {
      return;
    }

    setOverlaySpotDrafts(context.spotDrafts);
    if (context.selectedSpotId) {
      setSelectedFloorplanSpotId(context.selectedSpotId);
    }
    if (context.mobilePanelTab) {
      setMobileFloorplanPanelTab(context.mobilePanelTab);
    }
    setMobileFloorplanPointEditMode(Boolean(context.pointEditMode));
    if (context.showUnlinkedContent) {
      setShowUnlinkedFloorplanContent(true);
    }
  };

  const handleFloorplanImageUpload = async (kind, file) => {
    if (
      !floorplanEditor ||
      !canUploadFloorplanMedia ||
      !selectedFloorplanId ||
      !(file instanceof Blob)
    ) {
      return;
    }

    try {
      await floorplanEditor.onUploadImage?.(selectedFloorplanId, {
        file,
        kind,
        label: kind === "review" ? "评测图" : "户型图"
      });
    } catch (error) {
      reportFloorplanLocalError(error);
    }
  };

  const handleFloorplanPhotoUpload = async (file, title = "") => {
    if (
      !floorplanEditor ||
      !canUploadFloorplanMedia ||
      !selectedFloorplanId ||
      !(file instanceof Blob)
    ) {
      return;
    }

    const preservedEditingContext = captureFloorplanOverlayEditingContext();
    const { deferSpotAssignment, desiredSpotId, requestSpotId } =
      resolveFloorplanCreateTargetContext();
    const previousPhotoIds = new Set(
      (Array.isArray(selectedFloorplan?.item?.photos) ? selectedFloorplan.item.photos : [])
        .map((photoItem) => photoItem?.photo_id)
        .filter(Boolean)
    );
    try {
      const nextDetail = await floorplanEditor.onUploadPhoto?.(selectedFloorplanId, {
        file,
        spot_id: requestSpotId,
        title
      });
      restoreFloorplanOverlayEditingContext(preservedEditingContext);
      if (deferSpotAssignment && desiredSpotId) {
        const returnedFloorplan = resolveReturnedFloorplanItem(nextDetail);
        const createdPhoto = (Array.isArray(returnedFloorplan?.photos) ? returnedFloorplan.photos : [])
          .find(
            (photoItem) =>
              photoItem?.photo_id && !previousPhotoIds.has(photoItem.photo_id)
          );
        if (createdPhoto?.photo_id) {
          setOverlayPhotoSpotAssignments((current) => ({
            ...current,
            [createdPhoto.photo_id]: desiredSpotId
          }));
          setSelectedFloorplanSpotId(desiredSpotId);
          setMobileFloorplanPanelTab("spot");
          setSelectedFloorplanLeadPhotoId(createdPhoto.photo_id);
        }
      }
    } catch (error) {
      reportFloorplanLocalError(error);
    }
  };

  const handleClipboardFloorplanPhotoUpload = async () => {
    if (
      !canUploadFloorplanMedia ||
      !selectedFloorplanId ||
      typeof navigator === "undefined" ||
      typeof navigator.clipboard?.read !== "function"
    ) {
      reportFloorplanLocalError(new Error("当前环境不支持从剪贴板读取图片。"));
      return;
    }

    try {
      const clipboardItems = await navigator.clipboard.read();
      for (const clipboardItem of clipboardItems) {
        const imageType = Array.isArray(clipboardItem.types)
          ? clipboardItem.types.find((itemType) => String(itemType).startsWith("image/"))
          : null;
        if (!imageType || typeof clipboardItem.getType !== "function") {
          continue;
        }

        const imageBlob = await clipboardItem.getType(imageType);
        const extension = imageType.includes("/") ? imageType.split("/")[1] : "png";
        const file =
          imageBlob instanceof File
            ? imageBlob
            : new File([imageBlob], `clipboard-${Date.now()}.${extension}`, {
                type: imageType
              });
        await handleFloorplanPhotoUpload(file);
        return;
      }

      throw new Error("剪贴板里没有可用图片。");
    } catch (error) {
      reportFloorplanLocalError(error);
    }
  };

  const handleRequestCameraPhotoUpload = () => {
    if (project?.project_id && selectedFloorplan) {
      updateWorkbenchSessionState((current) => ({
        ...(current || {}),
        floorplan: buildCurrentFloorplanSessionSnapshot(current?.floorplan),
        mobileSheetMode: "detail",
        projectEditMode: Boolean(current?.projectEditMode),
        selectedProjectId: current?.selectedProjectId || project.project_id
      }));
    }

    photoCameraInputRef.current?.click();
  };

  const handleCreateFloorplanNote = async () => {
    if (!floorplanEditor || !canEditFloorplanNotes || !selectedFloorplanId) {
      return;
    }

    const body = newFloorplanNoteBody.trim();
    if (!body) {
      return;
    }

    const preservedEditingContext = captureFloorplanOverlayEditingContext();
    const { deferSpotAssignment, desiredSpotId, requestSpotId } =
      resolveFloorplanCreateTargetContext();
    const previousNoteIds = new Set(
      (Array.isArray(selectedFloorplan?.item?.notes) ? selectedFloorplan.item.notes : [])
        .map((noteItem) => noteItem?.note_id)
        .filter(Boolean)
    );
    try {
      const nextDetail = await floorplanEditor.onCreateNote?.(selectedFloorplanId, {
        body,
        spot_id: requestSpotId
      });
      setNewFloorplanNoteBody("");
      restoreFloorplanOverlayEditingContext(preservedEditingContext);
      syncCreatedFloorplanNotesIntoOverlayDrafts({
        deferSpotAssignment,
        desiredSpotId,
        nextDetail,
        previousNoteIds
      });
      if (deferSpotAssignment && desiredSpotId) {
        const returnedFloorplan = resolveReturnedFloorplanItem(nextDetail);
        const createdNoteDraft = buildDomainFloorplanNoteDrafts(returnedFloorplan).find(
          (noteDraft) => noteDraft?.note_id && !previousNoteIds.has(noteDraft.note_id)
        );
        if (createdNoteDraft?.note_id) {
          setOverlayNoteDrafts((current) => {
            const noteAlreadyExists = current.some(
              (noteDraft) => noteDraft?.note_id === createdNoteDraft.note_id
            );
            if (noteAlreadyExists) {
              return current.map((noteDraft) =>
                noteDraft?.note_id === createdNoteDraft.note_id
                  ? {
                      ...noteDraft,
                      spot_id: desiredSpotId
                    }
                  : noteDraft
              );
            }

            return [
              ...current,
              {
                ...createdNoteDraft,
                spot_id: desiredSpotId
              }
            ];
          });
          setSelectedFloorplanSpotId(desiredSpotId);
          setMobileFloorplanPanelTab("spot");
        }
      }
    } catch (error) {
      reportFloorplanLocalError(error);
    }
  };

  const handleProjectNoteDraftChange = (draftId, fieldName, value) => {
    setProjectNoteDrafts((current) =>
      current.map((draft) =>
        draft?.draftId === draftId
          ? {
              ...draft,
              [fieldName]: value
            }
          : draft
      )
    );
  };

  const buildPendingProjectNoteMutations = () => {
    const updates = visibleProjectNoteDrafts
      .filter((noteDraft) => noteDraft?.note_id)
      .filter((noteDraft) => {
        const baseNote = projectNotes.find((item) => item?.note_id === noteDraft.note_id);
        if (!baseNote) {
          return true;
        }
        return (
          (baseNote.body || "") !== (noteDraft.body || "") ||
          (Number(baseNote.sort_order) || 0) !== (Number(noteDraft.sort_order) || 0)
        );
      })
      .map((noteDraft) => ({
        body: noteDraft.body || "",
        noteId: noteDraft.note_id,
        sortOrder: Number.isFinite(Number(noteDraft.sort_order))
          ? Number(noteDraft.sort_order)
          : 0,
        type: "update"
      }));
    const deletions = deletedProjectNoteIds.map((noteId) => ({
      noteId,
      type: "delete"
    }));
    return [...updates, ...deletions];
  };

  const handleCreateProjectNote = async () => {
    if (!projectEditor || !canEditProjectNotes || !project?.project_id) {
      return;
    }

    const body = newProjectNoteBody.trim();
    if (!body) {
      return;
    }

    try {
      const nextDetail = await projectEditor.onCreateNote?.({
        body
      });
      setNewProjectNoteBody("");
      if (isEditing && nextDetail) {
        setProjectNoteDrafts(buildProjectNoteDrafts(nextDetail));
        setDeletedProjectNoteIds([]);
      }
    } catch (error) {
      reportProjectLocalError(error);
    }
  };

  const openFloorplanPhotoPreview = (photoItems, activePhotoId, contextLabel) => {
    const items = (Array.isArray(photoItems) ? photoItems : [])
      .map((item, index) => {
        const src = buildMediaSource(item);
        if (!src) {
          return null;
        }
        return {
          src,
          title: buildPhotoTitle(item, index)
        };
      })
      .filter(Boolean);
    if (items.length === 0) {
      return;
    }

    const activeIndex = Math.max(
      0,
      (Array.isArray(photoItems) ? photoItems : []).findIndex(
        (item) => item?.photo_id === activePhotoId
      )
    );
    setPreviewMedia({
      albumTitle: "户型实拍图",
      contextLabel,
      items,
      activeIndex
    });
  };

  const resolveSpotContextLabel = (spotId) => {
    if (!spotId) {
      return "未关联";
    }

    const spotIndex = selectedFloorplanSpots.findIndex(
      (spotItem) => spotItem.spot_id === spotId
    );
    return resolveFloorplanSpotTitle(selectedFloorplanSpots[spotIndex], spotIndex);
  };

  const floorplanOverlayPanel = selectedFloorplan ? (
    <FloorplanOverlayPanel
      canEditFloorplanDetail={canEditFloorplanDetail}
      canEditFloorplanNotes={canEditFloorplanNotes}
      canUploadFloorplanMedia={canUploadFloorplanMedia}
      currentFloorplanSpot={currentFloorplanSpot}
      currentFloorplanSpotNotes={currentFloorplanSpotNotes}
      currentFloorplanSpotPhotos={currentFloorplanSpotPhotos}
      currentTargetLabel={currentTargetLabel}
      floorplanEditor={floorplanEditor}
      floorplanEditorBusy={floorplanEditorBusy}
      floorplanOverlayCompactViewport={floorplanOverlayCompactViewport}
      floorplanOverlayDraft={floorplanOverlayDraft}
      floorplanOverlayEditing={floorplanOverlayEditing}
      floorplanOverlayEditMode={floorplanOverlayEditMode}
      floorplanSpotEditMode={floorplanSpotEditMode}
      floorplanTabs={floorplanTabs}
      hasUnlinkedFloorplanContent={hasUnlinkedFloorplanContent}
      leadOverlayPhoto={leadOverlayPhoto}
      mobileFloorplanPanelTab={mobileFloorplanPanelTab}
      newFloorplanNoteBody={newFloorplanNoteBody}
      onAddFloorplanSpot={handleAddFloorplanSpot}
      onClearFloorplanContextSelection={handleClearFloorplanContextSelection}
      onClose={closeFloorplanOverlay}
      onCreateFloorplanNote={handleCreateFloorplanNote}
      onDeleteFloorplanSpot={handleDeleteFloorplanSpot}
      onEnterFloorplanOverlayEditMode={handleEnterFloorplanOverlayEditMode}
      onEnterFloorplanPointEditMode={handleEnterMobileFloorplanPointEditMode}
      onExitFloorplanOverlayEditMode={handleExitFloorplanOverlayEditMode}
      onExitFloorplanPointEditMode={handleExitMobileFloorplanPointEditMode}
      onFloorplanOverlayDraftChange={handleFloorplanOverlayDraftChange}
      onFloorplanSpotDraftChange={handleFloorplanSpotDraftChange}
      onHandleCameraPhotoUpload={handleRequestCameraPhotoUpload}
      onHandleClipboardPhotoUpload={handleClipboardFloorplanPhotoUpload}
      onHandlePhotoUpload={handleFloorplanPhotoUpload}
      onImageOverlayDraftChange={handleImageOverlayDraftChange}
      onNewFloorplanNoteBodyChange={setNewFloorplanNoteBody}
      onOpenFloorplanPhotoPreview={openFloorplanPhotoPreview}
      onOverlayNoteDraftChange={handleOverlayNoteDraftChange}
      onReassignFloorplanNote={handleReassignFloorplanNote}
      onReassignFloorplanPhoto={handleReassignFloorplanPhoto}
      onReassignSelectedFloorplanContext={handleReassignSelectedFloorplanContext}
      onReturnToBuildingSales={handleReturnToBuildingSales}
      onSaveFloorplanOverlay={handleSaveFloorplanOverlay}
      onSelectFloorplanSpot={handleSelectFloorplanSpot}
      onSelectFloorplanTab={handleSelectFloorplanTab}
      onSelectLeadOverlayPhoto={handleSelectLeadOverlayPhoto}
      onToggleFloorplanContextSelection={handleToggleFloorplanContextSelection}
      onToggleOverlayNoteDelete={handleToggleOverlayNoteDelete}
      onToggleOverlayPhotoDelete={handleToggleOverlayPhotoDelete}
      onToggleUnlinkedFloorplanContent={() => {
        setShowUnlinkedFloorplanContent((current) => !current);
      }}
      overlayDisplayedNotes={overlayDisplayedNotes}
      photoCameraInputRef={photoCameraInputRef}
      photoUploadInputRef={photoUploadInputRef}
      project={project}
      renderEditableTextInput={renderEditableTextInput}
      renderValue={renderValue}
      selectedContextCount={selectedContextCount}
      selectedContextItemKeySet={selectedContextItemKeySet}
      selectedFloorplan={selectedFloorplan}
      selectedFloorplanId={selectedFloorplanId}
      selectedFloorplanImage={selectedFloorplanImage}
      selectedFloorplanImageOverlay={selectedFloorplanImageOverlay}
      selectedFloorplanReturnBuildingId={selectedFloorplanReturnBuildingId}
      selectedFloorplanSalesSummary={selectedFloorplanSalesSummary}
      selectedFloorplanSpotContextLabel={selectedFloorplanSpotContextLabel}
      selectedFloorplanSpotId={selectedFloorplanSpotId}
      selectedFloorplanSpots={selectedFloorplanSpots}
      showUnlinkedFloorplanContent={showUnlinkedFloorplanContent}
      unlinkedFloorplanNotes={unlinkedFloorplanNotes}
      unlinkedFloorplanPhotos={unlinkedFloorplanPhotos}
      canEditFloorplanDecisionTag={canEditFloorplanDecisionTag}
      onUpdateFloorplanDecisionTag={floorplanEditor?.onUpdateDecisionTag}
    />
  ) : null;

  const projectStatusField = isEditing
    ? renderEditableTextInput({
        ariaLabel: "编辑销售状态",
        disabled: editInputsDisabled,
        onChange: (value) => {
          projectEditor?.onChangeField?.("sale_status", value);
        },
        value: editDraftFields.sale_status ?? project.sale_status ?? ""
      })
    : renderValue(project.sale_status);

  const detailCardActions = (
    <div className="detail-card__actions">
      <div className="detail-card__action-row">
        <div className="detail-card__action-group detail-card__action-group--primary">
          {canFocusGeometry && projectEditor?.onFocusGeometry ? (
            <button
              className="detail-card__map-focus"
              disabled={projectEditor.loading || projectEditor.saving}
              onClick={() => {
                projectEditor.onFocusGeometry?.();
              }}
              type="button"
            >
              定位地图
            </button>
          ) : null}
        </div>
        <div className="detail-card__action-group detail-card__action-group--secondary">
          {projectEditor && isEditing ? (
            <button
              className="detail-card__save"
              data-testid="project-edit-save"
              disabled={
                projectEditor.loading ||
                projectEditor.saving ||
                !projectEditor.draft
              }
              onClick={() => {
                if (canEditProjectBoundaries) {
                  projectEditor.onStopBoundaryTool?.();
                }
                projectEditor.onSave?.(buildPendingProjectNoteMutations());
              }}
              type="button"
            >
              {projectEditor.saving ? "保存中…" : "保存"}
            </button>
          ) : projectEditor ? (
            <span
              aria-hidden="true"
              className="detail-card__action-placeholder detail-card__action-placeholder--save"
            >
              保存
            </span>
          ) : null}
          {projectEditor ? (
            <button
              className={`detail-card__edit-toggle${isEditing ? " is-active" : ""}`}
              data-testid="project-edit-toggle"
              disabled={projectEditor.loading || projectEditor.saving}
              onClick={() => {
                if (isEditing) {
                  projectEditor.onExitEditMode?.();
                  return;
                }
                projectEditor.onEnterEditMode?.();
              }}
              type="button"
            >
              {isEditing ? "退出编辑" : "编辑"}
            </button>
          ) : null}
          {typeof onClose === "function" ? (
            <button
              aria-label="关闭项目详情"
              className="detail-card__close"
              disabled={projectEditor?.saving}
              onClick={onClose}
              type="button"
            >
              ×
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );

  return (
    <section className="detail-card" aria-label="项目详情">
      <div className={`detail-card__header${isEditing ? " is-editing" : ""}`}>
        <div className="detail-card__headline">
          <div className="detail-card__headline-top">
            <p className="detail-card__eyebrow">
              {renderProjectField("district", "编辑区域", project.district, {
                editable: false
              })}
            </p>
            {detailCardActions}
          </div>
          <div className="detail-card__headline-main">
            <h2>{renderProjectField("display_name", "编辑项目名称", project.display_name)}</h2>
          </div>
          {aliasList.length > 0 || project.sale_status ? (
            <div
              className={`detail-card__meta-row${isEditing ? " is-editing" : ""}${
                aliasList.length === 0 ? " is-status-only" : ""
              }`}
            >
              {aliasList.length > 0 ? (
                <div className={`detail-card__aliases${isEditing ? " is-editing" : ""}`}>
                  {isEditing ? (
                    <>
                      <div className="detail-card__alias-toolbar">
                        <span className="detail-card__alias-label">别名</span>
                        <button
                          aria-label={
                            selectedAliasDraft
                              ? `将“${selectedAliasDraft}”设为主名`
                              : "设为主名"
                          }
                          className="detail-card__alias-promote"
                          disabled={
                            editInputsDisabled ||
                            !projectEditorCapabilities.aliasPromotion ||
                            !selectedAliasDraft
                          }
                          onClick={() => {
                            if (!selectedAliasDraft) {
                              return;
                            }
                            projectEditor?.onPromoteAliasToDisplayName?.(selectedAliasDraft);
                          }}
                          type="button"
                        >
                          设为主名
                        </button>
                      </div>
                      <div
                        aria-label="选择别名"
                        className="detail-card__alias-list detail-card__alias-list--editable"
                        role="listbox"
                      >
                        {aliasList.map((alias) => (
                          <button
                            aria-label={`选择别名“${alias}”`}
                            aria-pressed={selectedAliasDraft === alias}
                            className={`detail-card__alias-option${
                              selectedAliasDraft === alias ? " is-selected" : ""
                            }`}
                            disabled={editInputsDisabled}
                            key={alias}
                            onClick={() => {
                              setSelectedAliasDraft((current) =>
                                current === alias ? null : alias
                              );
                            }}
                            type="button"
                          >
                            {alias}
                          </button>
                        ))}
                      </div>
                    </>
                  ) : (
                    <>
                      <span className="detail-card__alias-label">别名</span>
                      <div className="detail-card__alias-list">
                        {aliasList.map((alias) => (
                          <span className="detail-card__alias-chip" key={alias}>
                            <span className="detail-card__alias-text">{alias}</span>
                          </span>
                        ))}
                      </div>
                    </>
                  )}
                </div>
              ) : (
                <div aria-hidden="true" className="detail-card__meta-spacer" />
              )}
              <span className="detail-card__status">{projectStatusField}</span>
            </div>
          ) : null}
          <p className="detail-card__body">
            {renderProjectField("address", "编辑项目地址", project.address)}
          </p>
        </div>
      </div>

      <ProjectOverviewSection
        activeBoundaryToolMode={activeBoundaryToolMode}
        boundaryDraftPartCount={boundaryDraftPartCount}
        boundaryPartCount={boundaryPartCount}
        buildingPointDrafts={buildingPointDrafts}
        canEditProjectBoundaries={canEditProjectBoundaries}
        canEditProjectCoordinates={canEditProjectCoordinates}
        coordinateInputs={coordinateInputs}
        deleteSelectedBoundaryLabel={deleteSelectedBoundaryLabel}
        detailError={detailError}
        detailLoading={detailLoading}
        editInputsDisabled={editInputsDisabled}
        handleCoordinateInputChange={handleCoordinateInputChange}
        isEditing={isEditing}
        project={project}
        projectEditor={projectEditor}
        projectMetroSummary={projectMetroSummary}
        projectSalesHeadline={projectSalesHeadline}
        renderMetroEditor={renderMetroEditor}
        renderProjectField={renderProjectField}
        renderValue={renderValue}
        selectedBoundaryPartIndex={selectedBoundaryPartIndex}
        toggleBoundaryTool={toggleBoundaryTool}
      />

      <FloorplanSummarySection
        canEditFloorplanDecisionTag={canEditFloorplanDecisionTag}
        canEditFloorplanSummary={canEditFloorplanSummary}
        floorplanEditor={floorplanEditor}
        floorplanEditorBusy={floorplanEditorBusy}
        floorplanSummaryEditing={floorplanSummaryEditing}
        floorplanSummaryItems={floorplanSummaryItems}
        floorplanSummaryVisibleDrafts={floorplanSummaryVisibleDrafts}
        floorplans={floorplans}
        onAddFloorplanSummaryDraft={handleAddFloorplanSummaryDraft}
        onDeleteFloorplanSummaryDraft={handleDeleteFloorplanSummaryDraft}
        onEnterFloorplanSummaryEditMode={handleEnterFloorplanSummaryEditMode}
        onExitFloorplanSummaryEditMode={handleExitFloorplanSummaryEditMode}
        onFloorplanSummaryDraftChange={handleFloorplanSummaryDraftChange}
        onOpenFloorplanCard={openFloorplanCard}
        onSaveFloorplanSummary={handleSaveFloorplanSummary}
        onUpdateFloorplanDecisionTag={floorplanEditor?.onUpdateDecisionTag}
        renderEditableTextInput={renderEditableTextInput}
      />

      <ProjectNotesSection
        canEditProjectNotes={canEditProjectNotes}
        displayedProjectNotes={displayedProjectNotes}
        isEditing={isEditing}
        newProjectNoteBody={newProjectNoteBody}
        onCreateProjectNote={handleCreateProjectNote}
        onNewProjectNoteBodyChange={setNewProjectNoteBody}
        onProjectNoteDraftChange={handleProjectNoteDraftChange}
        onToggleDeletedProjectNote={(noteId) => {
          setDeletedProjectNoteIds((current) => toggleEntityId(current, noteId));
        }}
        project={project}
        projectNoteInputsDisabled={projectNoteInputsDisabled}
        renderValue={renderValue}
      />

      <div className="detail-links">
        {project.fang_url ? (
          <a href={project.fang_url} rel="noreferrer" target="_blank">
            房天下来源
          </a>
        ) : null}
      </div>

      {selectedFloorplan
        ? floorplanOverlayCompactViewport
          ? renderOverlay(
              <div
                aria-label="户型详情卡片"
                aria-modal="true"
                className="floorplan-overlay floorplan-overlay--mobile-shell"
                role="dialog"
                style={floorplanOverlayContentStyle}
              >
                {floorplanMediaStage({ mobileShell: true })}
                <div
                  aria-label="户型详情底部工作台"
                  className={`mobile-sheet mobile-sheet--floorplan mobile-sheet--${mobileFloorplanSheetDisplaySnapState}${
                    mobileFloorplanPointEditMode ? " mobile-sheet--point-edit" : ""
                  }${mobileFloorplanSheet.dragging ? " is-dragging" : ""}`}
                  ref={mobileFloorplanSheet.sheetRef}
                  style={mobileFloorplanSheetStyle}
                >
                  <div
                    aria-label="拖动户型详情底部工作台"
                    className="mobile-sheet__drag-zone"
                    {...mobileFloorplanLockedGestureProps}
                  >
                    <div className="mobile-sheet__handle" aria-hidden="true" />
                    <div
                      aria-hidden="true"
                      className="mobile-sheet__header floorplan-overlay__mobile-sheet-header--minimal"
                    />
                  </div>
                  <div className="mobile-sheet__body" {...mobileFloorplanSheet.bodyProps}>
                    {floorplanOverlayPanel}
                  </div>
                  <div
                    aria-label="户型详情底部栏"
                    className={`mobile-sheet__footer floorplan-overlay__mobile-footer${
                      mobileFloorplanPointEditMode
                        ? " floorplan-overlay__mobile-footer--point-edit"
                        : ""
                    }`}
                    {...(mobileFloorplanPointEditMode ? undefined : mobileFloorplanSheet.footerProps)}
                    style={mobileFloorplanFooterStyle}
                  >
                    {mobileFloorplanPointEditMode ? (
                      <div
                        className="mobile-sheet__tabs floorplan-overlay__mobile-footer-actions floorplan-overlay__mobile-footer-actions--point-edit"
                        aria-label="点位编辑操作"
                      >
                        <button
                          className="mobile-sheet__tab"
                          data-testid="floorplan-overlay-save"
                          disabled={floorplanEditorBusy}
                          onClick={() => {
                            void handleSaveFloorplanOverlay();
                          }}
                          type="button"
                        >
                          {floorplanEditorBusy ? "保存中…" : "保存"}
                        </button>
                        <button
                          className="mobile-sheet__tab"
                          onClick={() => {
                            handleExitMobileFloorplanPointEditMode();
                          }}
                          type="button"
                        >
                          退出编辑
                        </button>
                      </div>
                    ) : (
                      <div className="mobile-sheet__tabs" role="tablist" aria-label="户型详情模式">
                        <button
                          aria-selected={mobileFloorplanPanelTab !== "spot"}
                          className="mobile-sheet__tab"
                          onClick={() => {
                            handleSelectMobileFloorplanPanelTab("info");
                          }}
                          role="tab"
                          type="button"
                        >
                          信息
                        </button>
                        <button
                          aria-selected={mobileFloorplanPanelTab === "spot"}
                          className="mobile-sheet__tab"
                          onClick={() => {
                            handleSelectMobileFloorplanPanelTab("spot");
                          }}
                          role="tab"
                          type="button"
                        >
                          点位
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )
          : renderOverlay(
              <div
                aria-label="户型详情卡片"
                aria-modal="true"
                className="floorplan-overlay"
                onClick={() => {
                  closeFloorplanOverlay();
                }}
                role="dialog"
              >
                <div
                  className="floorplan-overlay__content"
                  onClick={(event) => {
                    event.stopPropagation();
                  }}
                >
                  {floorplanMediaStage()}
                  {floorplanOverlayPanel}
                </div>
              </div>
            )
        : null}

      {previewMedia
        ? renderOverlay(
            <div
              aria-label="图片预览"
              aria-modal="true"
              className="media-lightbox"
              onClick={() => {
                setPreviewMedia(null);
              }}
              role="dialog"
            >
              <div
                className={`media-lightbox__content${
                  previewCompactViewport ? " media-lightbox__content--compact" : ""
                }`}
                onClick={(event) => {
                  event.stopPropagation();
                }}
              >
                <div className="media-lightbox__header">
                  <div>
                    <strong>{selectedPreviewItem?.title || previewMedia.albumTitle}</strong>
                    {!previewCompactViewport ? (
                      <p>
                        {[
                          project.display_name,
                          previewMedia.contextLabel || previewMedia.albumTitle,
                          previewItems.length > 1
                            ? `${(previewMedia.activeIndex ?? 0) + 1}/${previewItems.length}`
                            : null
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    ) : null}
                  </div>
                  <button
                    aria-label="关闭图片预览"
                    className="media-lightbox__close"
                    onClick={() => {
                      setPreviewMedia(null);
                    }}
                    type="button"
                  >
                    关闭
                  </button>
                </div>
                {!previewCompactViewport ? (
                  <div className="media-lightbox__toolbar">
                    <p className="media-lightbox__hint">
                      {previewViewer.canPan
                        ? "已放大，可直接拖动查看细节。"
                        : "可用滚轮或按钮缩放。"}
                    </p>
                    <div className="media-lightbox__controls">
                      <output
                        aria-label="图片缩放百分比"
                        className="media-lightbox__scale"
                      >
                        {previewViewer.scalePercent}
                      </output>
                      <button
                        aria-label="缩小图片"
                        className="media-lightbox__control"
                        disabled={
                          previewViewer.normalizedTransform.scale <= PREVIEW_MIN_SCALE
                        }
                        onClick={() => {
                          previewViewer.handleZoom("out");
                        }}
                        type="button"
                      >
                        缩小
                      </button>
                      <button
                        aria-label="放大图片"
                        className="media-lightbox__control"
                        disabled={
                          previewViewer.normalizedTransform.scale >= PREVIEW_MAX_SCALE
                        }
                        onClick={() => {
                          previewViewer.handleZoom("in");
                        }}
                        type="button"
                      >
                        放大
                      </button>
                      <button
                        aria-label="重置图片视图"
                        className="media-lightbox__control"
                        onClick={previewViewer.reset}
                        type="button"
                      >
                        重置
                      </button>
                    </div>
                  </div>
                ) : null}
                <div className="media-lightbox__viewport-shell">
                  {previewItems.length > 1 ? (
                    <button
                      aria-label="上一张相册图片"
                      className="media-lightbox__nav media-lightbox__nav--prev"
                      onClick={() => {
                        cyclePreviewMedia("prev");
                      }}
                      type="button"
                    >
                      ‹
                    </button>
                  ) : null}
                  <div
                    aria-label="图片查看器"
                    className={`media-lightbox__viewport${previewViewer.canPan ? " is-pannable" : ""}${previewViewer.dragging ? " is-dragging" : ""}`}
                    onPointerCancel={previewViewer.handlePointerEnd}
                    onPointerDown={previewViewer.handlePointerDown}
                    onPointerMove={previewViewer.handlePointerMove}
                    onPointerUp={previewViewer.handlePointerEnd}
                    onWheel={previewViewer.handleWheel}
                    ref={previewViewer.setViewportRef}
                  >
                    <img
                      alt={`${project.display_name} ${selectedPreviewItem?.title || previewMedia.albumTitle} 大图预览`}
                      className="media-lightbox__image"
                      draggable="false"
                      onLoad={previewViewer.handleImageLoad}
                      ref={previewViewer.setImageRef}
                      src={selectedPreviewItem?.src}
                      style={{
                        width: previewViewer.layout
                          ? `${previewViewer.layout.fittedWidth}px`
                          : undefined,
                        height: previewViewer.layout
                          ? `${previewViewer.layout.fittedHeight}px`
                          : undefined,
                        transform: `translate3d(${previewViewer.normalizedTransform.x}px, ${previewViewer.normalizedTransform.y}px, 0) scale(${previewViewer.normalizedTransform.scale})`
                      }}
                    />
                  </div>
                  {previewItems.length > 1 ? (
                    <button
                      aria-label="下一张相册图片"
                      className="media-lightbox__nav media-lightbox__nav--next"
                      onClick={() => {
                        cyclePreviewMedia("next");
                      }}
                      type="button"
                    >
                      ›
                    </button>
                  ) : null}
                </div>
              </div>
            </div>
          )
        : null}
    </section>
  );
}
