import { buildProjectFloorplanSalesSummary } from "../../lib/projectBuildingSummary.js";

export function buildFloorplanPriceText(floorplan) {
  return (
    floorplan.price_text ||
    floorplan.price_total_effective_text ||
    floorplan.price_total_text ||
    floorplan.price_reference_text ||
    "总价待补"
  );
}

export function buildFloorplanBuildingText(floorplan) {
  if (floorplan.building_distribution_text) {
    return floorplan.building_distribution_text;
  }
  if (Array.isArray(floorplan.building_distribution) && floorplan.building_distribution.length > 0) {
    return floorplan.building_distribution.join("、");
  }
  return "楼栋待补";
}

export function buildFloorplanSalesHeadline(salesSummary) {
  if (!salesSummary?.hasSalesData || salesSummary.totalCount <= 0) {
    return "余量待补";
  }

  return `余 ${salesSummary.availableCount}/${salesSummary.totalCount} · 成交 ${salesSummary.soldRatePercent}%`;
}

export function buildFloorplanAvailabilityText(floorplan, salesSummary) {
  if (salesSummary?.availabilityText) {
    return salesSummary.availabilityText;
  }

  const fallbackText = buildFloorplanBuildingText(floorplan);
  if (fallbackText === "楼栋待补") {
    return "余量待补";
  }

  return fallbackText.replaceAll("、", ", ");
}

export function buildMediaSource(item) {
  return item.local_media_url || item.media_url || null;
}

export function buildPhotoTitle(photo, index) {
  return photo.title || `图片 ${index + 1}`;
}

export function buildFloorplanImageItems(item) {
  if (!item || typeof item !== "object") {
    return [];
  }

  const output = [];
  const seenSources = new Set();
  const seenLabels = new Set();

  const pushImageItem = (imageItem, fallbackLabel, fallbackKind) => {
    if (!imageItem || typeof imageItem !== "object") {
      return;
    }

    const src =
      imageItem.local_media_url ||
      imageItem.media_url ||
      imageItem.detail_media_url ||
      null;
    const label = String(imageItem.label || fallbackLabel || "图片").trim() || "图片";
    const labelKey = label.toLowerCase();

    if (!src || seenSources.has(src) || seenLabels.has(labelKey)) {
      return;
    }

    seenSources.add(src);
    seenLabels.add(labelKey);
    output.push({
      image_id: imageItem.image_id || null,
      kind: imageItem.kind || fallbackKind || "other",
      label,
      overlay:
        imageItem.overlay && typeof imageItem.overlay === "object"
          ? {
              flip_x: Boolean(imageItem.overlay.flip_x),
              offset_x_norm: Number(imageItem.overlay.offset_x_norm) || 0,
              offset_y_norm: Number(imageItem.overlay.offset_y_norm) || 0,
              scale:
                Number.isFinite(Number(imageItem.overlay.scale)) &&
                Number(imageItem.overlay.scale) > 0
                  ? Number(imageItem.overlay.scale)
                  : 1,
              visible: Boolean(imageItem.overlay.visible)
            }
          : null,
      src
    });
  };

  if (Array.isArray(item.image_items) && item.image_items.length > 0) {
    item.image_items.forEach((imageItem) => {
      pushImageItem(
        imageItem,
        imageItem?.kind === "layout" ? "户型图" : "评测图",
        imageItem?.kind
      );
    });
  }

  if (output.length === 0) {
    pushImageItem(
      {
        kind: "layout",
        label: "户型图",
        local_media_url: item.local_media_url,
        media_url: item.media_url
      },
      "户型图",
      "layout"
    );
    pushImageItem(
      {
        kind: "review",
        label: "评测图",
        local_media_url: item.detail_local_media_url,
        media_url: item.detail_media_url
      },
      "评测图",
      "review"
    );
  }

  return output;
}

export function findPreferredFloorplanImageIndex(imageItems) {
  if (!Array.isArray(imageItems) || imageItems.length === 0) {
    return 0;
  }

  const layoutIndex = imageItems.findIndex((item) => item.kind === "layout");
  if (layoutIndex >= 0) {
    return layoutIndex;
  }

  return 0;
}

export function buildFloorplanTitle(item, index) {
  return item?.layout_name || item?.layout_area_text || `户型 ${index + 1}`;
}

export function getFloorplanLookupKey(item, index) {
  return item?.floorplan_id || item?.source_hxid || `${item?.layout_name || "floorplan"}-${index}`;
}

export function buildFloorplanDraft(item, index) {
  return {
    draftId: getFloorplanLookupKey(item, index),
    floorplan_id: item?.floorplan_id || null,
    isNew: false,
    layout_area_text: item?.layout_area_text || "",
    layout_name: item?.layout_name || "",
    layout_structure: item?.layout_structure || "",
    price_total_effective_text: item?.price_total_effective_text || "",
    building_distribution_text: item?.building_distribution_text || "",
    entry_area_text: item?.entry_area_text || "",
    total_area_text: item?.total_area_text || ""
  };
}

export function buildNewFloorplanDraft() {
  return {
    draftId: `new-floorplan-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    floorplan_id: null,
    isNew: true,
    layout_area_text: "",
    layout_name: "",
    layout_structure: "",
    price_total_effective_text: "",
    building_distribution_text: "",
    entry_area_text: "",
    total_area_text: ""
  };
}

export function buildFloorplanMutationPayload(draft) {
  return {
    layout_area_text: draft?.layout_area_text || "",
    layout_name: draft?.layout_name || "",
    layout_structure: draft?.layout_structure || "",
    price_total_effective_text: draft?.price_total_effective_text || "",
    building_distribution_text: draft?.building_distribution_text || "",
    entry_area_text: draft?.entry_area_text || "",
    total_area_text: draft?.total_area_text || ""
  };
}

export function buildFloorplanNoteDrafts(item) {
  const notes = Array.isArray(item?.notes) ? item.notes : [];
  return notes.map((note, index) => ({
    body: note?.body || "",
    draftId: note?.note_id || `note-${index}`,
    note_id: note?.note_id || null,
    sort_order: Number.isFinite(Number(note?.sort_order)) ? Number(note.sort_order) : index,
    spot_id: note?.spot_id || null
  }));
}

export function buildFloorplanSelection(item, index, activeImageIndex = null) {
  const imageItems = buildFloorplanImageItems(item);
  const preferredImageIndex =
    Number.isInteger(activeImageIndex) && activeImageIndex >= 0
      ? activeImageIndex
      : findPreferredFloorplanImageIndex(imageItems);
  return {
    activeImageIndex: preferredImageIndex,
    item,
    index,
    lookupKey: getFloorplanLookupKey(item, index),
    title: buildFloorplanTitle(item, index)
  };
}

export function buildFloorplanTabLabel(item, index) {
  const areaMatch = String(item?.layout_area_text || "").match(/(\d+(?:\.\d+)?)\s*㎡?/);
  if (areaMatch?.[1]) {
    const value = Number(areaMatch[1]);
    if (Number.isFinite(value)) {
      return `${Math.trunc(value)}`;
    }
  }
  return buildFloorplanTitle(item, index);
}

export function buildFloorplanSpotDrafts(item) {
  const spots = Array.isArray(item?.spots) ? item.spots : [];
  return spots.map((spot, index) => ({
    angle_degrees: Number(spot?.angle_degrees) || 0,
    sort_order: Number.isFinite(Number(spot?.sort_order)) ? Number(spot.sort_order) : index,
    spot_id: spot?.spot_id || `spot-${index}`,
    title: spot?.title || "",
    x_norm: Number.isFinite(Number(spot?.x_norm)) ? Number(spot.x_norm) : 0.5,
    y_norm: Number.isFinite(Number(spot?.y_norm)) ? Number(spot.y_norm) : 0.5
  }));
}

export function buildFloorplanPhotoSpotAssignments(item) {
  const photos = Array.isArray(item?.photos) ? item.photos : [];
  return Object.fromEntries(
    photos
      .filter((photo) => photo?.photo_id)
      .map((photo) => [photo.photo_id, photo?.spot_id || null])
  );
}

export function buildFloorplanImageOverlayDrafts(item) {
  const imageItems = buildFloorplanImageItems(item);
  return Object.fromEntries(
    imageItems
      .filter((imageItem) => imageItem?.image_id)
      .map((imageItem) => [
        imageItem.image_id,
        imageItem.overlay || {
          flip_x: false,
          offset_x_norm: 0,
          offset_y_norm: 0,
          scale: 1,
          visible: imageItem.kind === "layout"
        }
      ])
  );
}

export function createFloorplanSpotDraft(floorplanId, sortOrder = 0) {
  return {
    angle_degrees: 0,
    sort_order: sortOrder,
    spot_id: `${floorplanId || "floorplan"}:spot:draft:${Date.now()}-${Math.random()
      .toString(36)
      .slice(2, 8)}`,
    title: "",
    x_norm: 0.5,
    y_norm: 0.5
  };
}

export function resolveFloorplanSpotTitle(spot, index) {
  const title = String(spot?.title || "").trim();
  return title || `点位 ${index + 1}`;
}

export function buildFloorplanContextSelectionKey(kind, entityId) {
  return `${kind}:${entityId}`;
}

export function findDefaultFloorplanSpotId(spots, photos, notes = []) {
  const spotList = Array.isArray(spots) ? spots : [];
  const photoList = Array.isArray(photos) ? photos : [];
  const noteList = Array.isArray(notes) ? notes : [];
  const spotIdsWithPhotos = new Set(photoList.map((photo) => photo?.spot_id).filter(Boolean));
  const preferredPhotoSpot = spotList.find((spot) => spotIdsWithPhotos.has(spot.spot_id));
  if (preferredPhotoSpot?.spot_id) {
    return preferredPhotoSpot.spot_id;
  }

  const spotIdsWithNotes = new Set(noteList.map((note) => note?.spot_id).filter(Boolean));
  const preferredNoteSpot = spotList.find((spot) => spotIdsWithNotes.has(spot.spot_id));
  if (preferredNoteSpot?.spot_id) {
    return preferredNoteSpot.spot_id;
  }

  const preferredSpot = spotList.find(
    (spot) => spotIdsWithPhotos.has(spot.spot_id) || spotIdsWithNotes.has(spot.spot_id)
  );
  return preferredSpot?.spot_id || spotList[0]?.spot_id || null;
}

export function buildSortedFloorplanPhotos(photos, selectedSpotId) {
  const items = Array.isArray(photos) ? photos : [];
  return items
    .slice()
    .sort((left, right) => {
      const leftCurrent = left?.spot_id && left.spot_id === selectedSpotId ? 0 : 1;
      const rightCurrent = right?.spot_id && right.spot_id === selectedSpotId ? 0 : 1;
      if (leftCurrent !== rightCurrent) {
        return leftCurrent - rightCurrent;
      }
      const leftLinked = left?.spot_id ? 0 : 1;
      const rightLinked = right?.spot_id ? 0 : 1;
      if (leftLinked !== rightLinked) {
        return leftLinked - rightLinked;
      }
      return (Number(left?.sort_order) || 0) - (Number(right?.sort_order) || 0);
    });
}

export function buildFloorplanOverlayEditMode(editing, imageItem) {
  if (!editing || !imageItem) {
    return null;
  }

  return imageItem.kind === "layout" ? "spot-edit" : "image-overlay-edit";
}

export function buildComparableFloorplanPayload(item, index) {
  return buildFloorplanMutationPayload(buildFloorplanDraft(item, index));
}

export function floorplanPayloadsMatch(left, right) {
  return JSON.stringify(left || {}) === JSON.stringify(right || {});
}

export function hasMeaningfulFloorplanPayload(payload) {
  return Object.values(payload || {}).some((value) => String(value || "").trim().length > 0);
}

export function buildFloorplanDerivedState({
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
}) {
  const floorplans = Array.isArray(project?.media?.floorplans) ? project.media.floorplans : [];
  const selectedFloorplanId = selectedFloorplan?.item?.floorplan_id || null;
  const selectedFloorplanNotesBase = Array.isArray(selectedFloorplan?.item?.notes)
    ? selectedFloorplan.item.notes
    : [];
  const selectedFloorplanPhotosBase = Array.isArray(selectedFloorplan?.item?.photos)
    ? selectedFloorplan.item.photos
    : [];
  const selectedFloorplanSpots = floorplanOverlayEditing
    ? overlaySpotDrafts
    : buildFloorplanSpotDrafts(selectedFloorplan?.item);
  const selectedFloorplanPhotos = selectedFloorplanPhotosBase.map((photoItem) => ({
    ...photoItem,
    spot_id:
      floorplanOverlayEditing && photoItem?.photo_id
        ? Object.prototype.hasOwnProperty.call(
            overlayPhotoSpotAssignments,
            photoItem.photo_id
          )
          ? overlayPhotoSpotAssignments[photoItem.photo_id]
          : photoItem?.spot_id || null
        : photoItem?.spot_id || null
  }));
  const selectedFloorplanImages = (selectedFloorplan
    ? buildFloorplanImageItems(selectedFloorplan.item)
    : []
  ).map((imageItem) => ({
    ...imageItem,
    overlay:
      imageItem.image_id && floorplanOverlayEditing
        ? overlayImageDrafts[imageItem.image_id] || imageItem.overlay
        : imageItem.overlay
  }))
    .filter(
      (imageItem) =>
        !floorplanOverlayEditing ||
        !imageItem?.image_id ||
        !deletedOverlayImageIds.includes(imageItem.image_id)
    );
  const selectedFloorplanImage =
    selectedFloorplanImages[selectedFloorplan?.activeImageIndex ?? 0] ||
    selectedFloorplanImages[0] ||
    null;
  const selectedFloorplanImageLabel = selectedFloorplanImage?.label || "未知";
  const selectedFloorplanImageOverlay =
    selectedFloorplanImage?.image_id && floorplanOverlayEditing
      ? overlayImageDrafts[selectedFloorplanImage.image_id] ||
        selectedFloorplanImage.overlay || {
          flip_x: false,
          offset_x_norm: 0,
          offset_y_norm: 0,
          scale: 1,
          visible: false
        }
      : selectedFloorplanImage?.overlay || {
          flip_x: false,
          offset_x_norm: 0,
          offset_y_norm: 0,
          scale: 1,
          visible: false
        };
  const selectedFloorplanImageIsLayout = selectedFloorplanImage?.kind === "layout";
  const floorplanOverlayEditMode = buildFloorplanOverlayEditMode(
    floorplanOverlayEditing,
    selectedFloorplanImage
  );
  const visibleOverlayPhotos = selectedFloorplanPhotos.filter(
    (photoItem) => !deletedOverlayPhotoIds.includes(photoItem?.photo_id)
  );
  const orderedOverlayPhotos = buildSortedFloorplanPhotos(
    visibleOverlayPhotos,
    selectedFloorplanSpotId
  );
  const visibleOverlayNoteDrafts = overlayNoteDrafts.filter(
    (noteDraft) => !deletedOverlayNoteIds.includes(noteDraft?.note_id)
  );
  const selectedFloorplanNotes = floorplanOverlayEditing
    ? visibleOverlayNoteDrafts
    : buildFloorplanNoteDrafts(selectedFloorplan?.item);
  const currentFloorplanSpot =
    selectedFloorplanSpots.find((spotItem) => spotItem.spot_id === selectedFloorplanSpotId) ||
    null;
  const currentFloorplanSpotPhotos = orderedOverlayPhotos.filter(
    (photoItem) => photoItem?.spot_id && photoItem.spot_id === selectedFloorplanSpotId
  );
  const currentFloorplanSpotNotes = selectedFloorplanNotes
    .filter((noteItem) => noteItem?.spot_id && noteItem.spot_id === selectedFloorplanSpotId)
    .sort((left, right) => (Number(left?.sort_order) || 0) - (Number(right?.sort_order) || 0));
  const unlinkedFloorplanPhotos = orderedOverlayPhotos.filter((photoItem) => !photoItem?.spot_id);
  const unlinkedFloorplanNotes = selectedFloorplanNotes
    .filter((noteItem) => !noteItem?.spot_id)
    .sort((left, right) => (Number(left?.sort_order) || 0) - (Number(right?.sort_order) || 0));
  const leadOverlayPhoto =
    currentFloorplanSpotPhotos.find(
      (photoItem) => photoItem?.photo_id === selectedFloorplanLeadPhotoId
    ) ||
    currentFloorplanSpotPhotos[0] ||
    null;
  const overlayDisplayedNotes = currentFloorplanSpotNotes;
  const hasUnlinkedFloorplanContent =
    unlinkedFloorplanPhotos.length > 0 || unlinkedFloorplanNotes.length > 0;
  const selectedFloorplanSpotContextLabel = currentFloorplanSpot
    ? resolveFloorplanSpotTitle(
        currentFloorplanSpot,
        selectedFloorplanSpots.findIndex(
          (spotItem) => spotItem.spot_id === currentFloorplanSpot.spot_id
        )
      )
    : "未选择点位";
  const currentTargetLabel = currentFloorplanSpot
    ? selectedFloorplanSpotContextLabel
    : "未关联";
  const selectedFloorplanSalesSummary = selectedFloorplan
    ? buildProjectFloorplanSalesSummary(project, selectedFloorplan.item)
    : null;
  const floorplanTabs = floorplans.map((floorplan, index) => ({
    floorplan,
    index,
    label: buildFloorplanTabLabel(floorplan, index),
    lookupKey: getFloorplanLookupKey(floorplan, index),
    salesSummary: buildProjectFloorplanSalesSummary(project, floorplan)
  }));

  return {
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
    selectedFloorplanImageLabel,
    selectedFloorplanImageOverlay,
    selectedFloorplanImages,
    selectedFloorplanNotes,
    selectedFloorplanNotesBase,
    selectedFloorplanPhotos,
    selectedFloorplanPhotosBase,
    selectedFloorplanSalesSummary,
    selectedFloorplanSpotContextLabel,
    selectedFloorplanSpots,
    unlinkedFloorplanNotes,
    unlinkedFloorplanPhotos,
    visibleOverlayNoteDrafts,
    visibleOverlayPhotos
  };
}
