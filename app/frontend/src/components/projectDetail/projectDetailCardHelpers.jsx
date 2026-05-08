import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

const PREVIEW_MIN_SCALE = 1;
const PREVIEW_MAX_SCALE = 4;
const PREVIEW_SCALE_STEP = 0.25;
const FLOORPLAN_OVERLAY_COMPACT_VIEWPORT_MAX_WIDTH = 900;
const FLOORPLAN_OVERLAY_PRIMARY_RATIO = 0.618;
const MOBILE_FLOORPLAN_POINT_EDIT_COLLAPSED_HEIGHT = 84;

function isFloorplanOverlayCompactViewportWidth() {
  if (typeof window === "undefined") {
    return false;
  }

  return window.innerWidth <= FLOORPLAN_OVERLAY_COMPACT_VIEWPORT_MAX_WIDTH;
}

function renderValue(value, fallback = "未提供") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }

  return String(value);
}

function renderEditableTextInput({
  ariaLabel,
  disabled = false,
  onChange,
  value
}) {
  return (
    <input
      aria-label={ariaLabel}
      className="detail-card__input"
      disabled={disabled}
      onChange={(event) => {
        onChange?.(event.target.value);
      }}
      type="text"
      value={value ?? ""}
    />
  );
}

function renderEditableSelectInput({
  ariaLabel,
  disabled = false,
  onChange,
  options = [],
  value
}) {
  return (
    <select
      aria-label={ariaLabel}
      className="detail-card__select"
      disabled={disabled}
      onChange={(event) => {
        onChange?.(event.target.value);
      }}
      value={value ?? ""}
    >
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

function formatCoordinateInputValue(value) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "";
  }

  return String(value);
}

function parseCoordinateInputValue(value, { minimum, maximum }) {
  if (typeof value !== "string") {
    return null;
  }

  const trimmed = value.trim();
  if (!trimmed) {
    return null;
  }

  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed) || parsed < minimum || parsed > maximum) {
    return null;
  }

  return parsed;
}

function buildCoordinateInputStrings(point) {
  return {
    latitude_gcj02: formatCoordinateInputValue(point?.latitude_gcj02),
    longitude_gcj02: formatCoordinateInputValue(point?.longitude_gcj02)
  };
}

function coordinateInputsEqual(left, right) {
  return (
    left?.longitude_gcj02 === right?.longitude_gcj02 &&
    left?.latitude_gcj02 === right?.latitude_gcj02
  );
}

function normalizeProjectEditorCapabilities(projectEditor) {
  return {
    aliasPromotion: Boolean(projectEditor),
    boundaryEditing: Boolean(projectEditor),
    coordinateEntry: Boolean(projectEditor),
    fieldEditing: Boolean(projectEditor),
    focusGeometry: Boolean(projectEditor),
    noteEditing: Boolean(projectEditor),
    pointEditing: Boolean(projectEditor),
    ...(projectEditor?.capabilities || {})
  };
}

function normalizeFloorplanEditorCapabilities(floorplanEditor) {
  return {
    detailEditing: Boolean(floorplanEditor),
    mediaUpload: Boolean(floorplanEditor),
    noteEditing: Boolean(floorplanEditor),
    summaryEditing: Boolean(floorplanEditor),
    ...(floorplanEditor?.capabilities || {})
  };
}

function buildFloorplanPriceText(floorplan) {
  return (
    floorplan.price_text ||
    floorplan.price_total_effective_text ||
    floorplan.price_total_text ||
    floorplan.price_reference_text ||
    "总价待补"
  );
}

function buildFloorplanBuildingText(floorplan) {
  if (floorplan.building_distribution_text) {
    return floorplan.building_distribution_text;
  }
  if (Array.isArray(floorplan.building_distribution) && floorplan.building_distribution.length > 0) {
    return floorplan.building_distribution.join("、");
  }
  return "楼栋待补";
}

function buildFloorplanSalesHeadline(salesSummary) {
  if (!salesSummary?.hasSalesData || salesSummary.totalCount <= 0) {
    return "余量待补";
  }

  return `余 ${salesSummary.availableCount}/${salesSummary.totalCount} · 成交 ${salesSummary.soldRatePercent}%`;
}

function buildFloorplanAvailabilityText(floorplan, salesSummary) {
  if (salesSummary?.availabilityText) {
    return salesSummary.availabilityText;
  }

  const fallbackText = buildFloorplanBuildingText(floorplan);
  if (fallbackText === "楼栋待补") {
    return "余量待补";
  }

  return fallbackText.replaceAll("、", ", ");
}

function buildMediaSource(item) {
  return item.local_media_url || item.media_url || null;
}

function buildPhotoTitle(photo, index) {
  return photo.title || `图片 ${index + 1}`;
}

function buildFloorplanImageItems(item) {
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

function findPreferredFloorplanImageIndex(imageItems) {
  if (!Array.isArray(imageItems) || imageItems.length === 0) {
    return 0;
  }

  const layoutIndex = imageItems.findIndex((imageItem) => imageItem.kind === "layout");
  if (layoutIndex >= 0) {
    return layoutIndex;
  }

  return 0;
}

function buildFloorplanTitle(item, index) {
  return item?.layout_name || item?.layout_area_text || `户型 ${index + 1}`;
}

function getFloorplanLookupKey(item, index) {
  return item?.floorplan_id || item?.source_hxid || `${item?.layout_name || "floorplan"}-${index}`;
}

function buildFloorplanDraft(item, index) {
  return {
    building_distribution_text: item?.building_distribution_text || "",
    draftId: getFloorplanLookupKey(item, index),
    entry_area_text: item?.entry_area_text || "",
    floorplan_id: item?.floorplan_id || null,
    isNew: false,
    layout_area_text: item?.layout_area_text || "",
    layout_name: item?.layout_name || "",
    layout_structure: item?.layout_structure || "",
    price_total_effective_source: item?.price_total_effective_source || "",
    price_total_effective_text: item?.price_total_effective_text || "",
    price_unit_text: item?.price_unit_text || "",
    sale_status: item?.sale_status || "",
    total_area_text: item?.total_area_text || ""
  };
}

function buildNewFloorplanDraft() {
  const token = `new-floorplan-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  return {
    building_distribution_text: "",
    draftId: token,
    entry_area_text: "",
    floorplan_id: null,
    isNew: true,
    layout_area_text: "",
    layout_name: "",
    layout_structure: "",
    price_total_effective_source: "",
    price_total_effective_text: "",
    price_unit_text: "",
    sale_status: "",
    total_area_text: ""
  };
}

function buildFloorplanMutationPayload(draft) {
  return {
    building_distribution_text: draft?.building_distribution_text || "",
    entry_area_text: draft?.entry_area_text || "",
    layout_area_text: draft?.layout_area_text || "",
    layout_name: draft?.layout_name || "",
    layout_structure: draft?.layout_structure || "",
    price_total_effective_source: draft?.price_total_effective_source || "",
    price_total_effective_text: draft?.price_total_effective_text || "",
    price_unit_text: draft?.price_unit_text || "",
    sale_status: draft?.sale_status || "",
    total_area_text: draft?.total_area_text || ""
  };
}

function buildFloorplanNoteDrafts(item) {
  const notes = Array.isArray(item?.notes) ? item.notes : [];
  return notes.map((note, index) => ({
    body: note?.body || "",
    draftId: note?.note_id || `legacy-note-${index}`,
    note_id: note?.note_id || null,
    sort_order: Number.isFinite(Number(note?.sort_order))
      ? Number(note.sort_order)
      : index,
    spot_id: note?.spot_id || null
  }));
}

function buildProjectNoteDrafts(project) {
  const notes = Array.isArray(project?.notes) ? project.notes : [];
  return notes.map((note, index) => ({
    body: note?.body || "",
    draftId: note?.note_id || `project-note-${index}`,
    note_id: note?.note_id || null,
    sort_order: Number.isFinite(Number(note?.sort_order))
      ? Number(note.sort_order)
      : index
  }));
}

function buildFloorplanSelection(item, index, activeImageIndex = null) {
  const imageItems = buildFloorplanImageItems(item);
  const preferredImageIndex =
    Number.isInteger(activeImageIndex) && activeImageIndex >= 0
      ? activeImageIndex
      : findPreferredFloorplanImageIndex(imageItems);

  return {
    activeImageIndex: preferredImageIndex,
    item,
    lookupKey: getFloorplanLookupKey(item, index),
    title: buildFloorplanTitle(item, index)
  };
}

function buildFloorplanTabLabel(item, index) {
  const rawValue = String(item?.layout_area_text || item?.layout_name || "").trim();
  const numericMatch = rawValue.match(/\d+(?:\.\d+)?/);
  if (numericMatch) {
    return String(Math.trunc(Number(numericMatch[0])));
  }

  return buildFloorplanTitle(item, index);
}

function buildFloorplanSpotDrafts(item) {
  const spots = Array.isArray(item?.spots) ? item.spots : [];
  return spots
    .filter((spot) => spot && typeof spot === "object" && spot.spot_id)
    .map((spot, index) => ({
      angle_degrees: Number(spot.angle_degrees) || 0,
      sort_order: Number.isFinite(Number(spot.sort_order))
        ? Number(spot.sort_order)
        : index,
      spot_id: spot.spot_id,
      title: spot.title || "",
      x_norm: clampNumber(Number(spot.x_norm) || 0, 0, 1),
      y_norm: clampNumber(Number(spot.y_norm) || 0, 0, 1)
    }))
    .sort((left, right) => left.sort_order - right.sort_order);
}

function buildFloorplanPhotoSpotAssignments(item) {
  const photos = Array.isArray(item?.photos) ? item.photos : [];
  return Object.fromEntries(
    photos
      .filter((photo) => photo && typeof photo === "object" && photo.photo_id)
      .map((photo) => [photo.photo_id, photo.spot_id || null])
  );
}

function buildFloorplanImageOverlayDrafts(item) {
  const imageItems = buildFloorplanImageItems(item);
  return Object.fromEntries(
    imageItems
      .filter((imageItem) => imageItem?.image_id)
      .map((imageItem) => [
        imageItem.image_id,
        {
          flip_x: Boolean(imageItem.overlay?.flip_x),
          offset_x_norm: Number(imageItem.overlay?.offset_x_norm) || 0,
          offset_y_norm: Number(imageItem.overlay?.offset_y_norm) || 0,
          scale:
            Number.isFinite(Number(imageItem.overlay?.scale)) &&
            Number(imageItem.overlay?.scale) > 0
              ? Number(imageItem.overlay.scale)
              : 1,
          visible: Boolean(imageItem.overlay?.visible)
        }
      ])
  );
}

function createFloorplanSpotDraft(floorplanId, sortOrder = 0) {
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

function resolveFloorplanSpotTitle(spot, index) {
  const title = String(spot?.title || "").trim();
  return title || `点位 ${index + 1}`;
}

function buildFloorplanContextSelectionKey(kind, entityId) {
  return `${kind}:${entityId}`;
}

function findDefaultFloorplanSpotId(spots, photos, notes = []) {
  const spotList = Array.isArray(spots) ? spots : [];
  const photoList = Array.isArray(photos) ? photos : [];
  const noteList = Array.isArray(notes) ? notes : [];
  const spotIdsWithPhotos = new Set(
    photoList.map((photo) => photo?.spot_id).filter(Boolean)
  );
  const preferredPhotoSpot = spotList.find((spot) => spotIdsWithPhotos.has(spot.spot_id));
  if (preferredPhotoSpot?.spot_id) {
    return preferredPhotoSpot.spot_id;
  }

  const spotIdsWithNotes = new Set(
    noteList.map((note) => note?.spot_id).filter(Boolean)
  );
  const preferredNoteSpot = spotList.find((spot) => spotIdsWithNotes.has(spot.spot_id));
  if (preferredNoteSpot?.spot_id) {
    return preferredNoteSpot.spot_id;
  }

  const preferredSpot = spotList.find(
    (spot) => spotIdsWithPhotos.has(spot.spot_id) || spotIdsWithNotes.has(spot.spot_id)
  );
  return preferredSpot?.spot_id || spotList[0]?.spot_id || null;
}

function buildSortedFloorplanPhotos(photos, selectedSpotId) {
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

function buildFloorplanOverlayEditMode(editing, imageItem) {
  if (!editing || !imageItem) {
    return null;
  }

  return imageItem.kind === "layout" ? "spot-edit" : "image-overlay-edit";
}

function buildComparableFloorplanPayload(item, index) {
  return buildFloorplanMutationPayload(buildFloorplanDraft(item, index));
}

function floorplanPayloadsMatch(left, right) {
  return JSON.stringify(left || {}) === JSON.stringify(right || {});
}

function hasMeaningfulFloorplanPayload(payload) {
  return Object.values(payload || {}).some(
    (value) => typeof value === "string" && value.trim().length > 0
  );
}

function toggleEntityId(list, entityId) {
  if (!entityId) {
    return list;
  }

  return list.includes(entityId)
    ? list.filter((item) => item !== entityId)
    : [...list, entityId];
}

function renderStatusCounts(statusCounts) {
  const entries = Object.entries(statusCounts || {});
  if (entries.length === 0) {
    return <p className="detail-inline-note">当前没有可展示的状态统计。</p>;
  }

  return (
    <div className="status-count-list">
      {entries.map(([label, count]) => (
        <div className="status-count-pill" key={label}>
          <span>{label}</span>
          <strong>{count}</strong>
        </div>
      ))}
    </div>
  );
}

function renderOverlay(children) {
  if (typeof document === "undefined") {
    return children;
  }

  return createPortal(children, document.body);
}

function clampNumber(value, min, max) {
  return Math.min(Math.max(value, min), max);
}

function normalizePreviewTransform(transform, viewportElement) {
  const viewportWidth = viewportElement?.clientWidth || 0;
  const viewportHeight = viewportElement?.clientHeight || 0;

  return normalizePreviewTransformWithDimensions(transform, {
    viewportWidth,
    viewportHeight,
    fittedWidth: viewportWidth,
    fittedHeight: viewportHeight,
    visibleBottom: viewportHeight
  });
}

function resolvePreviewTransformBounds(dimensions, scale) {
  const viewportWidth = Number(dimensions?.viewportWidth) || 0;
  const viewportHeight = Number(dimensions?.viewportHeight) || 0;
  const fittedWidth = Number(dimensions?.fittedWidth) || 0;
  const fittedHeight = Number(dimensions?.fittedHeight) || 0;
  const allowLoosePan = Boolean(dimensions?.allowLoosePan);
  const visibleBottom = clampNumber(
    Number.isFinite(Number(dimensions?.visibleBottom))
      ? Number(dimensions?.visibleBottom)
      : viewportHeight,
    0,
    viewportHeight
  );
  const displayedWidth = fittedWidth * scale;
  const displayedHeight = fittedHeight * scale;
  const constrainedMaxX = Math.max(0, (displayedWidth - viewportWidth) / 2);
  const constrainedMaxY = Math.max(0, (displayedHeight - viewportHeight) / 2);
  const maxX = allowLoosePan ? Math.max(constrainedMaxX, displayedWidth / 2) : constrainedMaxX;
  const maxY = allowLoosePan ? Math.max(constrainedMaxY, displayedHeight / 2) : constrainedMaxY;
  let minY = -maxY;

  if (visibleBottom < viewportHeight - 0.5) {
    minY = Math.min(
      minY,
      visibleBottom - viewportHeight / 2 - displayedHeight / 2
    );
  }

  return {
    maxX,
    maxY,
    minX: -maxX,
    minY,
    visibleBottom
  };
}

function normalizePreviewTransformWithDimensions(transform, dimensions) {
  const scale = clampNumber(
    Number(transform?.scale) || PREVIEW_MIN_SCALE,
    PREVIEW_MIN_SCALE,
    PREVIEW_MAX_SCALE
  );

  const viewportWidth = Number(dimensions?.viewportWidth) || 0;
  const viewportHeight = Number(dimensions?.viewportHeight) || 0;
  const fittedWidth = Number(dimensions?.fittedWidth) || 0;
  const fittedHeight = Number(dimensions?.fittedHeight) || 0;

  if (!viewportWidth || !viewportHeight || !fittedWidth || !fittedHeight) {
    return {
      scale,
      x: 0,
      y: 0
    };
  }

  const bounds = resolvePreviewTransformBounds(dimensions, scale);

  return {
    scale,
    x: clampNumber(Number(transform?.x) || 0, bounds.minX, bounds.maxX),
    y: clampNumber(Number(transform?.y) || 0, bounds.minY, bounds.maxY)
  };
}

function calculatePreviewLayout(imageMetrics, viewportMetrics, allowUpscale = false) {
  const naturalWidth = Number(imageMetrics?.naturalWidth) || 0;
  const naturalHeight = Number(imageMetrics?.naturalHeight) || 0;
  const viewportWidth = Number(viewportMetrics?.width) || 0;
  const viewportHeight = Number(viewportMetrics?.height) || 0;
  const visibleBottom = clampNumber(
    Number.isFinite(Number(viewportMetrics?.visibleBottom))
      ? Number(viewportMetrics?.visibleBottom)
      : viewportHeight,
    0,
    viewportHeight
  );

  if (!naturalWidth || !naturalHeight || !viewportWidth || !viewportHeight) {
    return null;
  }

  const fitScale = allowUpscale
    ? Math.min(viewportWidth / naturalWidth, viewportHeight / naturalHeight)
    : Math.min(viewportWidth / naturalWidth, viewportHeight / naturalHeight, 1);

  return {
    allowLoosePan: false,
    fittedWidth: naturalWidth * fitScale,
    fittedHeight: naturalHeight * fitScale,
    visibleBottom,
    viewportWidth,
    viewportHeight
  };
}

function calculatePointerDistance(left, right) {
  if (!left || !right) {
    return 0;
  }

  const deltaX = right.clientX - left.clientX;
  const deltaY = right.clientY - left.clientY;
  return Math.hypot(deltaX, deltaY);
}

function calculatePointerMidpoint(left, right) {
  return {
    clientX: (left.clientX + right.clientX) / 2,
    clientY: (left.clientY + right.clientY) / 2
  };
}

function resolveViewportLocalPoint(viewportPoint, viewportElement) {
  const viewportRect = viewportElement?.getBoundingClientRect?.();
  const clientX = Number(viewportPoint?.clientX) || 0;
  const clientY = Number(viewportPoint?.clientY) || 0;

  if (!viewportRect) {
    return {
      x: clientX,
      y: clientY
    };
  }

  return {
    x: clientX - viewportRect.left,
    y: clientY - viewportRect.top
  };
}

function projectImagePointForViewportPoint(
  transform,
  viewportPoint,
  layout,
  viewportElement
) {
  if (!layout) {
    return {
      imageX: 0,
      imageY: 0
    };
  }

  const localPoint = resolveViewportLocalPoint(viewportPoint, viewportElement);
  const scale = Number(transform?.scale) || PREVIEW_MIN_SCALE;

  return {
    imageX:
      layout.fittedWidth / 2 +
      (localPoint.x - layout.viewportWidth / 2 - (Number(transform?.x) || 0)) / scale,
    imageY:
      layout.fittedHeight / 2 +
      (localPoint.y - layout.viewportHeight / 2 - (Number(transform?.y) || 0)) /
        scale
  };
}

function resolveFloorplanSpotViewportPosition({
  spotItem,
  layout,
  transform,
  overlay,
  secondary = false
}) {
  if (!spotItem || !layout || !transform) {
    return null;
  }

  const rawX = clampNumber(Number(spotItem.x_norm) || 0, 0, 1);
  const rawY = clampNumber(Number(spotItem.y_norm) || 0, 0, 1);
  const overlayScale = Number(overlay?.scale) || 1;
  const normalizedX = secondary
    ? clampNumber(
        (Number(overlay?.offset_x_norm) || 0) +
          (overlay?.flip_x ? 1 - rawX : rawX) * overlayScale,
        0,
        1
      )
    : rawX;
  const normalizedY = secondary
    ? clampNumber(
        (Number(overlay?.offset_y_norm) || 0) + rawY * overlayScale,
        0,
        1
      )
    : rawY;
  const scale = Number(transform.scale) || PREVIEW_MIN_SCALE;
  const offsetX =
    (normalizedX * layout.fittedWidth - layout.fittedWidth / 2) * scale +
    (Number(transform.x) || 0);
  const offsetY =
    (normalizedY * layout.fittedHeight - layout.fittedHeight / 2) * scale +
    (Number(transform.y) || 0);

  return {
    left: layout.viewportWidth / 2 + offsetX,
    top: layout.viewportHeight / 2 + offsetY
  };
}

function resolveFloorplanOverlayViewportRect({
  layout,
  transform,
  overlay,
  spots = []
}) {
  const spotBounds = resolveFloorplanOverlaySpotBounds({
    layout,
    overlay,
    spots,
    transform
  });
  if (spotBounds) {
    return spotBounds.rect;
  }

  if (!layout || !transform || !overlay) {
    return null;
  }

  const scale = Number(transform.scale) || PREVIEW_MIN_SCALE;
  const overlayScale =
    Number.isFinite(Number(overlay.scale)) && Number(overlay.scale) > 0
      ? Number(overlay.scale)
      : 1;
  const offsetXNorm = Number(overlay.offset_x_norm) || 0;
  const offsetYNorm = Number(overlay.offset_y_norm) || 0;

  return {
    height: layout.fittedHeight * overlayScale * scale,
    left:
      layout.viewportWidth / 2 +
      ((offsetXNorm * layout.fittedWidth - layout.fittedWidth / 2) * scale +
        (Number(transform.x) || 0)),
    top:
      layout.viewportHeight / 2 +
      ((offsetYNorm * layout.fittedHeight - layout.fittedHeight / 2) * scale +
        (Number(transform.y) || 0)),
    width: layout.fittedWidth * overlayScale * scale
  };
}

function resolveFloorplanOverlaySpotBounds({
  layout,
  transform,
  overlay,
  spots = []
}) {
  if (!layout || !transform || !overlay) {
    return null;
  }

  const spotList = Array.isArray(spots) ? spots : [];
  if (spotList.length === 0) {
    return null;
  }

  const rawXs = [];
  const rawYs = [];
  for (const spotItem of spotList) {
    if (!spotItem) {
      continue;
    }
    const rawX = clampNumber(Number(spotItem.x_norm) || 0, 0, 1);
    const rawY = clampNumber(Number(spotItem.y_norm) || 0, 0, 1);
    rawXs.push(overlay?.flip_x ? 1 - rawX : rawX);
    rawYs.push(rawY);
  }

  if (rawXs.length === 0 || rawYs.length === 0) {
    return null;
  }

  const minRawX = Math.min(...rawXs);
  const maxRawX = Math.max(...rawXs);
  const minRawY = Math.min(...rawYs);
  const maxRawY = Math.max(...rawYs);
  const overlayScale =
    Number.isFinite(Number(overlay.scale)) && Number(overlay.scale) > 0
      ? Number(overlay.scale)
      : 1;
  const offsetXNorm = Number(overlay.offset_x_norm) || 0;
  const offsetYNorm = Number(overlay.offset_y_norm) || 0;
  const viewportScale = Number(transform.scale) || PREVIEW_MIN_SCALE;
  const horizontalPadding = clampNumber(
    Math.min(layout.viewportWidth, layout.viewportHeight) * 0.04,
    20,
    40
  );
  const topPadding = horizontalPadding + 18;
  const bottomPadding = horizontalPadding;

  const contentLeft =
    layout.viewportWidth / 2 +
    (((offsetXNorm + minRawX * overlayScale) * layout.fittedWidth -
      layout.fittedWidth / 2) *
      viewportScale +
      (Number(transform.x) || 0));
  const contentTop =
    layout.viewportHeight / 2 +
    (((offsetYNorm + minRawY * overlayScale) * layout.fittedHeight -
      layout.fittedHeight / 2) *
      viewportScale +
      (Number(transform.y) || 0));
  const contentWidth =
    (maxRawX - minRawX) * overlayScale * layout.fittedWidth * viewportScale;
  const contentHeight =
    (maxRawY - minRawY) * overlayScale * layout.fittedHeight * viewportScale;
  const unclampedWidth = Math.max(48, contentWidth + horizontalPadding * 2);
  const unclampedHeight = Math.max(48, contentHeight + topPadding + bottomPadding);
  const width = Math.min(unclampedWidth, layout.viewportWidth);
  const height = Math.min(unclampedHeight, layout.viewportHeight);

  return {
    contentHeight,
    contentWidth,
    horizontalPadding,
    maxRawX,
    maxRawY,
    minRawX,
    minRawY,
    rect: {
      height,
      left: clampNumber(
        contentLeft - horizontalPadding,
        0,
        Math.max(0, layout.viewportWidth - width)
      ),
      top: clampNumber(
        contentTop - topPadding,
        0,
        Math.max(0, layout.viewportHeight - height)
      ),
      width
    },
    topPadding
  };
}

function resolveFloorplanSpotNormForViewportPoint(
  viewportPoint,
  layout,
  transform,
  viewportElement
) {
  if (!layout || !viewportElement) {
    return null;
  }

  const imagePoint = projectImagePointForViewportPoint(
    transform,
    viewportPoint,
    layout,
    viewportElement
  );

  return {
    x_norm: clampNumber(imagePoint.imageX / layout.fittedWidth, 0, 1),
    y_norm: clampNumber(imagePoint.imageY / layout.fittedHeight, 0, 1)
  };
}

function buildTransformForViewportPoint(
  imagePoint,
  viewportPoint,
  scale,
  layout,
  viewportElement
) {
  if (!layout) {
    return {
      scale,
      x: 0,
      y: 0
    };
  }

  const localPoint = resolveViewportLocalPoint(viewportPoint, viewportElement);

  return {
    scale,
    x:
      localPoint.x -
      layout.viewportWidth / 2 -
      (imagePoint.imageX - layout.fittedWidth / 2) * scale,
    y:
      localPoint.y -
      layout.viewportHeight / 2 -
      (imagePoint.imageY - layout.fittedHeight / 2) * scale
  };
}

function canPanPreviewTransform(layout, transform) {
  if (!layout) {
    return false;
  }

  const bounds = resolvePreviewTransformBounds(
    layout,
    Number(transform?.scale) || PREVIEW_MIN_SCALE
  );

  return Boolean(
    bounds.maxX - bounds.minX > 0.5 || bounds.maxY - bounds.minY > 0.5
  );
}

function readInteractiveViewportMetrics(viewportElement, options = {}) {
  const width = viewportElement?.clientWidth || 0;
  const height = viewportElement?.clientHeight || 0;
  const fallbackOcclusion = Math.max(Number(options?.bottomOcclusionPx) || 0, 0);
  let visibleBottom = Math.max(height - fallbackOcclusion, 0);
  const viewportRect = viewportElement?.getBoundingClientRect?.();
  const occlusionElement = options?.occlusionElementRef?.current || null;
  const occlusionRect = occlusionElement?.getBoundingClientRect?.();

  if (
    width > 0 &&
    height > 0 &&
    viewportRect &&
    occlusionRect &&
    Number.isFinite(viewportRect.top) &&
    Number.isFinite(viewportRect.bottom) &&
    Number.isFinite(viewportRect.left) &&
    Number.isFinite(viewportRect.right) &&
    Number.isFinite(occlusionRect.top) &&
    Number.isFinite(occlusionRect.bottom) &&
    Number.isFinite(occlusionRect.left) &&
    Number.isFinite(occlusionRect.right)
  ) {
    const horizontalOverlap =
      Math.min(viewportRect.right, occlusionRect.right) -
      Math.max(viewportRect.left, occlusionRect.left);
    const occludesViewport =
      horizontalOverlap > 1 &&
      occlusionRect.bottom > viewportRect.top &&
      occlusionRect.top < viewportRect.bottom;

    if (occludesViewport) {
      visibleBottom = clampNumber(
        occlusionRect.top - viewportRect.top,
        0,
        height
      );
    }
  }

  return {
    height,
    visibleBottom: height > 0 ? visibleBottom : 0,
    width
  };
}

function useInteractiveImageViewer(activeKey, options = {}) {
  const allowLoosePan = Boolean(options?.allowLoosePan);
  const allowUpscale = Boolean(options?.allowUpscale);
  const bottomOcclusionPx = Math.max(Number(options?.bottomOcclusionPx) || 0, 0);
  const occlusionElementRef = options?.occlusionElementRef || null;
  const [transform, setTransform] = useState({
    scale: PREVIEW_MIN_SCALE,
    x: 0,
    y: 0
  });
  const [dragging, setDragging] = useState(false);
  const [imageMetrics, setImageMetrics] = useState({
    naturalWidth: 0,
    naturalHeight: 0
  });
  const [viewportMetrics, setViewportMetrics] = useState({
    width: 0,
    height: 0
  });
  const viewportRef = useRef(null);
  const imageRef = useRef(null);
  const dragRef = useRef(null);
  const touchPointersRef = useRef(new Map());
  const pinchRef = useRef(null);
  const suppressClickRef = useRef(false);
  const latestLayoutRef = useRef(null);
  const latestTransformRef = useRef({
    scale: PREVIEW_MIN_SCALE,
    x: 0,
    y: 0
  });

  const setViewportRef = useCallback((node) => {
    viewportRef.current = node;
    if (!node) {
      return;
    }

    const nextMetrics = readInteractiveViewportMetrics(node, {
      bottomOcclusionPx,
      occlusionElementRef
    });
    setViewportMetrics((current) => {
      if (
        current.width === nextMetrics.width &&
        current.height === nextMetrics.height &&
        current.visibleBottom === nextMetrics.visibleBottom
      ) {
        return current;
      }

      return nextMetrics;
    });
  }, [bottomOcclusionPx, occlusionElementRef]);

  const setImageRef = useCallback((node) => {
    imageRef.current = node;
    if (!node) {
      return;
    }

    const nextMetrics = {
      naturalWidth: node.naturalWidth || 0,
      naturalHeight: node.naturalHeight || 0
    };
    if (!nextMetrics.naturalWidth || !nextMetrics.naturalHeight) {
      return;
    }

    setImageMetrics((current) => {
      if (
        current.naturalWidth === nextMetrics.naturalWidth &&
        current.naturalHeight === nextMetrics.naturalHeight
      ) {
        return current;
      }

      return nextMetrics;
    });
  }, []);

  useLayoutEffect(() => {
    setTransform({
      scale: PREVIEW_MIN_SCALE,
      x: 0,
      y: 0
    });
    setDragging(false);
    setImageMetrics({
      naturalWidth: 0,
      naturalHeight: 0
    });
    setViewportMetrics({
      width: 0,
      height: 0
    });
    dragRef.current = null;
    touchPointersRef.current.clear();
    pinchRef.current = null;
    suppressClickRef.current = false;
  }, [activeKey]);

  useEffect(() => {
    if (!activeKey) {
      return undefined;
    }

    const measureViewport = () => {
      const currentViewportElement = viewportRef.current;
      if (!currentViewportElement) {
        return false;
      }

      const nextMetrics = {
        ...readInteractiveViewportMetrics(currentViewportElement, {
          bottomOcclusionPx,
          occlusionElementRef
        })
      };

      setViewportMetrics((current) => {
        if (
          current.width === nextMetrics.width &&
          current.height === nextMetrics.height &&
          current.visibleBottom === nextMetrics.visibleBottom
        ) {
          return current;
        }
        return nextMetrics;
      });

      return nextMetrics.width > 0 && nextMetrics.height > 0;
    };

    let observedViewportElement = null;
    let resizeObserver = null;
    let frameId = null;
    let cancelled = false;

    const disconnectResizeObserver = () => {
      resizeObserver?.disconnect();
      resizeObserver = null;
      observedViewportElement = null;
    };

    const ensureResizeObserver = () => {
      const currentViewportElement = viewportRef.current;
      if (
        typeof window === "undefined" ||
        typeof window.ResizeObserver !== "function" ||
        !currentViewportElement ||
        currentViewportElement === observedViewportElement
      ) {
        return;
      }

      disconnectResizeObserver();
      observedViewportElement = currentViewportElement;
      resizeObserver = new window.ResizeObserver(() => {
        measureViewport();
      });
      resizeObserver.observe(currentViewportElement);
    };

    const measureViewportUntilReady = () => {
      if (cancelled) {
        return;
      }

      ensureResizeObserver();
      if (measureViewport()) {
        return;
      }

      frameId = window.requestAnimationFrame(measureViewportUntilReady);
    };

    frameId = window.requestAnimationFrame(measureViewportUntilReady);
    window.addEventListener("resize", measureViewport);
    return () => {
      cancelled = true;
      disconnectResizeObserver();
      if (frameId !== null) {
        window.cancelAnimationFrame(frameId);
      }
      window.removeEventListener("resize", measureViewport);
    };
  }, [activeKey, bottomOcclusionPx, occlusionElementRef]);

  useEffect(() => {
    if (!activeKey) {
      return undefined;
    }

    let cancelled = false;
    let frameId = null;

    const syncImageMetrics = () => {
      if (cancelled) {
        return;
      }

      const imageElement = imageRef.current;
      if (!imageElement) {
        frameId = window.requestAnimationFrame(syncImageMetrics);
        return;
      }

      const naturalWidth = imageElement.naturalWidth || 0;
      const naturalHeight = imageElement.naturalHeight || 0;
      if (!naturalWidth || !naturalHeight) {
        frameId = window.requestAnimationFrame(syncImageMetrics);
        return;
      }

      setImageMetrics((current) => {
        if (
          current.naturalWidth === naturalWidth &&
          current.naturalHeight === naturalHeight
        ) {
          return current;
        }

        return {
          naturalWidth,
          naturalHeight
        };
      });
    };

    frameId = window.requestAnimationFrame(syncImageMetrics);
    return () => {
      cancelled = true;
      if (frameId !== null) {
        window.cancelAnimationFrame(frameId);
      }
    };
  }, [activeKey]);

  const layout = useMemo(() => {
    const nextLayout = calculatePreviewLayout(imageMetrics, viewportMetrics, allowUpscale);
    if (!nextLayout) {
      return null;
    }
    return {
      ...nextLayout,
      allowLoosePan
    };
  }, [allowLoosePan, allowUpscale, imageMetrics, viewportMetrics]);
  const normalizedTransform = layout
    ? normalizePreviewTransformWithDimensions(transform, layout)
    : transform;
  latestLayoutRef.current = layout;
  latestTransformRef.current = normalizedTransform;
  const scalePercent = `${Math.round(normalizedTransform.scale * 100)}%`;
  const canPan = canPanPreviewTransform(layout, normalizedTransform);

  const updateTransform = (updater) => {
    setTransform((current) => {
      const nextTransform =
        typeof updater === "function" ? updater(current) : updater;
      if (layout) {
        return normalizePreviewTransformWithDimensions(nextTransform, layout);
      }
      return normalizePreviewTransform(nextTransform, viewportRef.current);
    });
  };

  const handleZoom = (direction) => {
    updateTransform((current) => ({
      ...current,
      scale:
        direction === "in"
          ? current.scale + PREVIEW_SCALE_STEP
          : current.scale - PREVIEW_SCALE_STEP
    }));
  };

  const reset = () => {
    setDragging(false);
    dragRef.current = null;
    pinchRef.current = null;
    touchPointersRef.current.clear();
    suppressClickRef.current = false;
    setTransform({
      scale: PREVIEW_MIN_SCALE,
      x: 0,
      y: 0
    });
  };

  const restoreTransform = (nextTransform) => {
    if (!nextTransform || typeof nextTransform !== "object") {
      return false;
    }

    const nextScale = Number(nextTransform.scale);
    const nextX = Number(nextTransform.x);
    const nextY = Number(nextTransform.y);
    if (
      !Number.isFinite(nextScale) ||
      !Number.isFinite(nextX) ||
      !Number.isFinite(nextY) ||
      nextScale <= 0
    ) {
      return false;
    }

    setDragging(false);
    dragRef.current = null;
    pinchRef.current = null;
    touchPointersRef.current.clear();
    suppressClickRef.current = false;
    updateTransform({
      scale: nextScale,
      x: nextX,
      y: nextY
    });
    return true;
  };

  const handlePointerDown = (event) => {
    if (event.pointerType === "touch") {
      touchPointersRef.current.set(event.pointerId, {
        clientX: event.clientX,
        clientY: event.clientY
      });

      const pointers = Array.from(touchPointersRef.current.entries());
      if (pointers.length >= 2) {
        const [[firstPointerId, firstPointer], [secondPointerId, secondPointer]] =
          pointers;
        const startDistance = calculatePointerDistance(firstPointer, secondPointer);
        const startMidpoint = calculatePointerMidpoint(firstPointer, secondPointer);

        pinchRef.current = {
          firstPointerId,
          secondPointerId,
          imagePoint: projectImagePointForViewportPoint(
            latestTransformRef.current,
            startMidpoint,
            latestLayoutRef.current,
            viewportRef.current
          ),
          startDistance,
          startScale: latestTransformRef.current.scale
        };
        dragRef.current = null;
        suppressClickRef.current = true;
        setDragging(false);
        event.preventDefault();
        event.currentTarget.setPointerCapture?.(event.pointerId);
        return;
      }

      if (!canPanPreviewTransform(latestLayoutRef.current, latestTransformRef.current)) {
        return;
      }

      event.preventDefault();
      dragRef.current = {
        moved: false,
        pointerId: event.pointerId,
        clientX: event.clientX,
        clientY: event.clientY
      };
      setDragging(true);
      event.currentTarget.setPointerCapture?.(event.pointerId);
      return;
    }

    if (!canPanPreviewTransform(latestLayoutRef.current, latestTransformRef.current)) {
      return;
    }

    event.preventDefault();
    dragRef.current = {
      moved: false,
      pointerId: event.pointerId,
      clientX: event.clientX,
      clientY: event.clientY
    };
    setDragging(true);
    event.currentTarget.setPointerCapture?.(event.pointerId);
  };

  const handlePointerMove = (event) => {
    if (
      event.pointerType === "touch" &&
      touchPointersRef.current.has(event.pointerId)
    ) {
      touchPointersRef.current.set(event.pointerId, {
        clientX: event.clientX,
        clientY: event.clientY
      });

      const pinchState = pinchRef.current;
      if (pinchState) {
        const firstPointer = touchPointersRef.current.get(pinchState.firstPointerId);
        const secondPointer = touchPointersRef.current.get(pinchState.secondPointerId);

        if (firstPointer && secondPointer) {
          event.preventDefault();
          const currentDistance = calculatePointerDistance(firstPointer, secondPointer);
          const currentMidpoint = calculatePointerMidpoint(firstPointer, secondPointer);
          const nextScale = clampNumber(
            pinchState.startScale *
              (currentDistance / Math.max(pinchState.startDistance, 1)),
            PREVIEW_MIN_SCALE,
            PREVIEW_MAX_SCALE
          );
          const nextTransform = buildTransformForViewportPoint(
            pinchState.imagePoint,
            currentMidpoint,
            nextScale,
            latestLayoutRef.current,
            viewportRef.current
          );
          suppressClickRef.current = true;
          updateTransform(nextTransform);
          return;
        }
      }
    }

    const dragState = dragRef.current;
    if (!dragState || dragState.pointerId !== event.pointerId) {
      return;
    }

    event.preventDefault();
    const deltaX = event.clientX - dragState.clientX;
    const deltaY = event.clientY - dragState.clientY;

    dragRef.current = {
      ...dragState,
      moved:
        dragState.moved ||
        Math.abs(deltaX) > 2 ||
        Math.abs(deltaY) > 2,
      clientX: event.clientX,
      clientY: event.clientY
    };
    if (dragRef.current.moved) {
      suppressClickRef.current = true;
    }

    updateTransform((current) => ({
      ...current,
      x: current.x + deltaX,
      y: current.y + deltaY
    }));
  };

  const handlePointerEnd = (event) => {
    if (touchPointersRef.current.has(event.pointerId)) {
      touchPointersRef.current.delete(event.pointerId);
    }

    const pinchState = pinchRef.current;
    if (
      pinchState &&
      (pinchState.firstPointerId === event.pointerId ||
        pinchState.secondPointerId === event.pointerId)
    ) {
      pinchRef.current = null;

      const remainingPointers = Array.from(touchPointersRef.current.entries());
      if (
        remainingPointers.length === 1 &&
        canPanPreviewTransform(latestLayoutRef.current, latestTransformRef.current)
      ) {
        const [[pointerId, pointer]] = remainingPointers;
        dragRef.current = {
          moved: true,
          pointerId,
          clientX: pointer.clientX,
          clientY: pointer.clientY
        };
        setDragging(true);
      } else {
        dragRef.current = null;
        setDragging(false);
      }
    }

    const dragState = dragRef.current;
    if (dragState && dragState.pointerId === event.pointerId) {
      event.currentTarget.releasePointerCapture?.(event.pointerId);
      dragRef.current = null;
      setDragging(false);
      return;
    }

    if (!touchPointersRef.current.size) {
      dragRef.current = null;
      setDragging(false);
    }
  };

  const handleWheel = (event) => {
    event.preventDefault();
    handleZoom(event.deltaY < 0 ? "in" : "out");
  };

  const handleImageLoad = (event) => {
    const nextMetrics = {
      naturalWidth: event.currentTarget.naturalWidth || 0,
      naturalHeight: event.currentTarget.naturalHeight || 0
    };
    setImageMetrics(nextMetrics);
    window.requestAnimationFrame(() => {
      const viewportElement = viewportRef.current;
      if (!viewportElement) {
        return;
      }
      setViewportMetrics({
        ...readInteractiveViewportMetrics(viewportElement, {
          bottomOcclusionPx,
          occlusionElementRef
        })
      });
    });
  };

  const consumeInteractionClickSuppression = () => {
    const shouldSuppress = suppressClickRef.current;
    suppressClickRef.current = false;
    return shouldSuppress;
  };

  return {
    canPan,
    consumeInteractionClickSuppression,
    dragging,
    handleImageLoad,
    handlePointerDown,
    handlePointerEnd,
    handlePointerMove,
    handleWheel,
    handleZoom,
    imageRef,
    layout,
    normalizedTransform,
    reset,
    restoreTransform,
    setImageRef,
    setViewportRef,
    scalePercent,
    viewportRef
  };
}


export {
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
  renderEditableSelectInput,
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
};
