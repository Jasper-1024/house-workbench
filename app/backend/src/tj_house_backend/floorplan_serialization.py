from __future__ import annotations

from typing import Any

from .decision_tags import normalize_decision_tag_code
from .models import (
    ProjectFloorplan,
    ProjectFloorplanImage as ProjectFloorplanImageModel,
    ProjectFloorplanImageOverlay as ProjectFloorplanImageOverlayModel,
    ProjectFloorplanMobileSupplement as ProjectFloorplanMobileSupplementModel,
    ProjectFloorplanMetric as ProjectFloorplanMetricModel,
    ProjectFloorplanNote as ProjectFloorplanNoteModel,
    ProjectFloorplanPhoto as ProjectFloorplanPhotoModel,
    ProjectFloorplanSpot as ProjectFloorplanSpotModel,
)
from .schemas import (
    ProjectFloorplanGalleryGroup,
    ProjectFloorplanHousepriceTarget,
    ProjectFloorplanImage,
    ProjectFloorplanImageOverlaySettings,
    ProjectFloorplanMedia,
    ProjectFloorplanMetricItem,
    ProjectFloorplanMobileSupplement,
    ProjectFloorplanNoteItem,
    ProjectFloorplanPhotoMedia,
    ProjectFloorplanSpotItem,
)
from .serializer_common import (
    build_local_media_url,
    decode_json_array,
    decode_json_text_list,
    float_or_none,
    int_or_none,
    string_list,
    string_or_none,
)


def serialize_floorplan_image_overlay(
    overlay: ProjectFloorplanImageOverlayModel | None,
) -> ProjectFloorplanImageOverlaySettings | None:
    if overlay is None:
        return None

    return ProjectFloorplanImageOverlaySettings(
        offset_x_norm=float_or_none(overlay.offset_x_norm),
        offset_y_norm=float_or_none(overlay.offset_y_norm),
        scale=float_or_none(overlay.scale),
        flip_x=bool(overlay.flip_x),
        visible=bool(overlay.visible),
    )


def serialize_floorplan_image(
    image: ProjectFloorplanImageModel,
) -> ProjectFloorplanImage:
    overlay = image.__dict__.get("overlay_settings")
    return ProjectFloorplanImage(
        image_id=image.image_id,
        kind=string_or_none(image.kind),
        label=string_or_none(image.label),
        sort_order=int_or_none(image.sort_order),
        media_file_name=string_or_none(image.media_file_name),
        media_relative_path=string_or_none(image.media_relative_path),
        local_media_url=build_local_media_url(image.media_relative_path),
        media_url=string_or_none(image.media_url),
        source_image_url=string_or_none(image.source_image_url),
        thumbnail_url=string_or_none(image.thumbnail_url),
        source_artifact_path=string_or_none(image.source_artifact_path),
        overlay=serialize_floorplan_image_overlay(overlay),
    )


def serialize_floorplan_photo(
    photo: ProjectFloorplanPhotoModel,
) -> ProjectFloorplanPhotoMedia:
    return ProjectFloorplanPhotoMedia(
        photo_id=photo.photo_id,
        spot_id=string_or_none(getattr(photo, "spot_id", None)),
        sort_order=int_or_none(photo.sort_order),
        title=string_or_none(photo.title),
        media_file_name=string_or_none(photo.media_file_name),
        media_relative_path=string_or_none(photo.media_relative_path),
        local_media_url=build_local_media_url(photo.media_relative_path),
        media_url=string_or_none(photo.media_url),
        thumbnail_url=string_or_none(photo.thumbnail_url),
    )


def serialize_floorplan_spot(
    spot: ProjectFloorplanSpotModel,
) -> ProjectFloorplanSpotItem:
    return ProjectFloorplanSpotItem(
        spot_id=spot.spot_id,
        sort_order=int_or_none(spot.sort_order),
        title=string_or_none(spot.title),
        x_norm=float_or_none(spot.x_norm),
        y_norm=float_or_none(spot.y_norm),
        angle_degrees=float_or_none(spot.angle_degrees),
    )


def serialize_floorplan_note(
    note: ProjectFloorplanNoteModel,
) -> ProjectFloorplanNoteItem:
    return ProjectFloorplanNoteItem(
        note_id=note.note_id,
        spot_id=string_or_none(getattr(note, "spot_id", None)),
        sort_order=int_or_none(note.sort_order),
        body=note.body,
        created_at=string_or_none(note.created_at),
        updated_at=string_or_none(note.updated_at),
    )


def serialize_floorplan_metric(
    metric: ProjectFloorplanMetricModel,
) -> ProjectFloorplanMetricItem:
    from .serializer_common import decode_json_object

    return ProjectFloorplanMetricItem(
        metric_id=string_or_none(metric.metric_id),
        group_key=string_or_none(metric.group_key),
        metric_key=string_or_none(metric.metric_key),
        label=string_or_none(metric.label),
        value_text=string_or_none(metric.value_text),
        sort_order=int_or_none(metric.sort_order),
        source_artifact_path=string_or_none(metric.source_artifact_path),
        extra=decode_json_object(metric.extra_json),
    )


def serialize_floorplan_image_item(raw_item: Any) -> ProjectFloorplanImage | None:
    if not isinstance(raw_item, dict):
        return None
    overlay_payload = raw_item.get("overlay")
    return ProjectFloorplanImage(
        image_id=string_or_none(raw_item.get("image_id")),
        kind=string_or_none(raw_item.get("kind")),
        label=string_or_none(raw_item.get("label")),
        sort_order=int_or_none(raw_item.get("sort_order")),
        media_file_name=string_or_none(raw_item.get("media_file_name")),
        media_relative_path=string_or_none(raw_item.get("media_relative_path")),
        local_media_url=build_local_media_url(raw_item.get("media_relative_path")),
        media_url=string_or_none(raw_item.get("media_url")),
        source_image_url=string_or_none(raw_item.get("source_image_url")),
        thumbnail_url=string_or_none(raw_item.get("thumbnail_url")),
        source_artifact_path=string_or_none(raw_item.get("source_artifact_path")),
        overlay=(
            ProjectFloorplanImageOverlaySettings(
                offset_x_norm=float_or_none(overlay_payload.get("offset_x_norm")),
                offset_y_norm=float_or_none(overlay_payload.get("offset_y_norm")),
                scale=float_or_none(overlay_payload.get("scale")),
                flip_x=bool(overlay_payload.get("flip_x")),
                visible=bool(overlay_payload.get("visible")),
            )
            if isinstance(overlay_payload, dict)
            else None
        ),
    )


def serialize_floorplan_metric_item(raw_item: Any) -> ProjectFloorplanMetricItem | None:
    if not isinstance(raw_item, dict):
        return None
    return ProjectFloorplanMetricItem(
        metric_id=string_or_none(raw_item.get("metric_id")),
        group_key=string_or_none(raw_item.get("group_key")),
        metric_key=string_or_none(raw_item.get("metric_key")),
        label=string_or_none(raw_item.get("label")),
        value_text=string_or_none(raw_item.get("value_text")),
        sort_order=int_or_none(raw_item.get("sort_order")),
        source_artifact_path=string_or_none(raw_item.get("source_artifact_path")),
        extra=raw_item.get("extra", {}) if isinstance(raw_item.get("extra"), dict) else {},
    )


def serialize_floorplan_houseprice_target(
    raw_item: Any,
) -> ProjectFloorplanHousepriceTarget | None:
    if not isinstance(raw_item, dict):
        return None
    return ProjectFloorplanHousepriceTarget(
        houseprice_url=string_or_none(raw_item.get("houseprice_url")),
        dongid=string_or_none(raw_item.get("dongid")),
        building_name=string_or_none(raw_item.get("building_name")),
        anchor_text=string_or_none(raw_item.get("anchor_text")),
        is_one_price=bool(raw_item.get("is_one_price")),
        sort_order=int_or_none(raw_item.get("sort_order")),
    )


def build_floorplan_gallery_groups(
    image_items: list[ProjectFloorplanImage],
) -> list[ProjectFloorplanGalleryGroup]:
    grouped: dict[str, list[ProjectFloorplanImage]] = {}
    for image_item in image_items:
        kind = string_or_none(image_item.kind)
        if kind is None:
            continue
        grouped.setdefault(kind, []).append(image_item)

    gallery_groups: list[ProjectFloorplanGalleryGroup] = []
    for kind, items in grouped.items():
        sorted_items = sorted(
            items,
            key=lambda item: ((item.sort_order or 0), item.image_id or ""),
        )
        label = next(
            (string_or_none(item.label) for item in sorted_items if string_or_none(item.label)),
            None,
        )
        gallery_groups.append(
            ProjectFloorplanGalleryGroup(
                kind=kind,
                label=label,
                items=sorted_items,
            )
        )

    gallery_groups.sort(key=lambda group: (group.kind not in {"layout", "review"}, group.kind))
    return gallery_groups


def _floorplan_image_identity(image: ProjectFloorplanImage) -> tuple[str | None, ...]:
    return (
        string_or_none(image.kind),
        string_or_none(image.label),
        string_or_none(image.media_relative_path),
        string_or_none(image.media_url),
        string_or_none(image.source_image_url),
        string_or_none(image.thumbnail_url),
    )


def merge_floorplan_images(
    base_images: list[ProjectFloorplanImage],
    supplement_images: list[ProjectFloorplanImage],
) -> list[ProjectFloorplanImage]:
    merged = list(base_images)
    seen_identities = {_floorplan_image_identity(image) for image in merged}
    for image in supplement_images:
        identity = _floorplan_image_identity(image)
        if identity in seen_identities:
            continue
        merged.append(image)
        seen_identities.add(identity)
    return sorted(
        merged,
        key=lambda item: (
            item.kind not in {"layout", "review"},
            item.sort_order or 0,
            item.kind or "",
            item.image_id or "",
        ),
    )


def serialize_floorplan_mobile_supplement(
    supplement: ProjectFloorplanMobileSupplementModel,
) -> ProjectFloorplanMobileSupplement:
    serialized_images = [
        item
        for item in (
            serialize_floorplan_image_item(raw_item)
            for raw_item in decode_json_array(supplement.image_items_json)
        )
        if item is not None
    ]
    serialized_metrics = [
        item
        for item in (
            serialize_floorplan_metric_item(raw_item)
            for raw_item in decode_json_array(supplement.metrics_json)
        )
        if item is not None
    ]
    serialized_houseprice_targets = [
        item
        for item in (
            serialize_floorplan_houseprice_target(raw_item)
            for raw_item in decode_json_array(supplement.houseprice_targets_json)
        )
        if item is not None
    ]
    return ProjectFloorplanMobileSupplement(
        source_hxid=string_or_none(supplement.source_hxid),
        layout_name=string_or_none(supplement.layout_name),
        room_text=string_or_none(supplement.room_text),
        layout_area_text=string_or_none(supplement.layout_area_text),
        entry_area_text=string_or_none(supplement.entry_area_text),
        total_area_text=string_or_none(supplement.total_area_text),
        layout_area_sqm=float_or_none(supplement.layout_area_sqm),
        orientation_text=string_or_none(supplement.orientation_text),
        sale_status=string_or_none(supplement.sale_status),
        mobile_detail_url=string_or_none(supplement.mobile_detail_url),
        mobile_detail_source_artifact_path=string_or_none(
            supplement.mobile_detail_source_artifact_path
        ),
        layout_tags=decode_json_text_list(supplement.layout_tags_json),
        building_distribution_text=string_or_none(supplement.building_distribution_text),
        building_distribution=decode_json_text_list(supplement.building_distribution_json),
        price_reference_text=string_or_none(supplement.price_reference_text),
        price_reference_kind=string_or_none(supplement.price_reference_kind),
        one_price_url=string_or_none(supplement.one_price_url),
        houseprice_url=string_or_none(supplement.houseprice_url),
        houseprice_urls=decode_json_text_list(supplement.houseprice_urls_json),
        houseprice_targets=serialized_houseprice_targets,
        image_items=serialized_images,
        gallery_groups=build_floorplan_gallery_groups(serialized_images),
        metrics=serialized_metrics,
    )


def build_floorplan_media_response(
    *,
    floorplan_id: str | None = None,
    edit_revision: Any = None,
    sort_order: Any = None,
    layout_name: Any = None,
    layout_structure: Any = None,
    room_text: Any = None,
    layout_area_text: Any = None,
    entry_area_text: Any = None,
    total_area_text: Any = None,
    source_hxid: Any = None,
    orientation_text: Any = None,
    mobile_detail_url: Any = None,
    mobile_detail_source_artifact_path: Any = None,
    layout_area_sqm: Any = None,
    layout_tags: Any = None,
    decision_tag: Any = None,
    sale_status: Any = None,
    media_file_name: Any = None,
    media_relative_path: Any = None,
    media_url: Any = None,
    thumbnail_url: Any = None,
    source_artifact_path: Any = None,
    detail_page_url: Any = None,
    detail_fetch_status: Any = None,
    detail_source_artifact_path: Any = None,
    detail_image_url: Any = None,
    detail_media_file_name: Any = None,
    detail_media_relative_path: Any = None,
    detail_media_url: Any = None,
    building_distribution_text: Any = None,
    building_distribution: Any = None,
    price_reference_text: Any = None,
    price_reference_kind: Any = None,
    price_total_text: Any = None,
    price_total_min_wan: Any = None,
    price_total_max_wan: Any = None,
    price_unit_text: Any = None,
    price_total_effective_text: Any = None,
    price_total_effective_min_wan: Any = None,
    price_total_effective_max_wan: Any = None,
    price_total_effective_source: Any = None,
    image_items: list[ProjectFloorplanImage] | None = None,
    gallery_groups: list[ProjectFloorplanGalleryGroup] | None = None,
    metrics: list[ProjectFloorplanMetricItem] | None = None,
    photos: list[ProjectFloorplanPhotoMedia] | None = None,
    spots: list[ProjectFloorplanSpotItem] | None = None,
    notes: list[ProjectFloorplanNoteItem] | None = None,
    mobile_enrichment: ProjectFloorplanMobileSupplement | None = None,
) -> ProjectFloorplanMedia:
    serialized_image_items = image_items or []
    return ProjectFloorplanMedia(
        floorplan_id=string_or_none(floorplan_id),
        edit_revision=int_or_none(edit_revision) or 0,
        sort_order=int_or_none(sort_order),
        layout_name=string_or_none(layout_name),
        layout_structure=string_or_none(layout_structure),
        room_text=string_or_none(room_text),
        layout_area_text=string_or_none(layout_area_text),
        entry_area_text=string_or_none(entry_area_text),
        total_area_text=string_or_none(total_area_text),
        source_hxid=string_or_none(source_hxid),
        orientation_text=string_or_none(orientation_text),
        mobile_detail_url=string_or_none(mobile_detail_url),
        mobile_detail_source_artifact_path=string_or_none(mobile_detail_source_artifact_path),
        layout_area_sqm=float_or_none(layout_area_sqm),
        layout_tags=string_list(layout_tags),
        decision_tag=normalize_decision_tag_code(decision_tag),
        sale_status=string_or_none(sale_status),
        media_file_name=string_or_none(media_file_name),
        media_relative_path=string_or_none(media_relative_path),
        local_media_url=build_local_media_url(media_relative_path),
        media_url=string_or_none(media_url),
        thumbnail_url=string_or_none(thumbnail_url),
        source_artifact_path=string_or_none(source_artifact_path),
        detail_page_url=string_or_none(detail_page_url),
        detail_fetch_status=string_or_none(detail_fetch_status),
        detail_source_artifact_path=string_or_none(detail_source_artifact_path),
        detail_image_url=string_or_none(detail_image_url),
        detail_media_file_name=string_or_none(detail_media_file_name),
        detail_media_relative_path=string_or_none(detail_media_relative_path),
        detail_media_url=string_or_none(detail_media_url),
        building_distribution_text=string_or_none(building_distribution_text),
        building_distribution=string_list(building_distribution),
        price_reference_text=string_or_none(price_reference_text),
        price_reference_kind=string_or_none(price_reference_kind),
        price_total_text=string_or_none(price_total_text),
        price_total_min_wan=float_or_none(price_total_min_wan),
        price_total_max_wan=float_or_none(price_total_max_wan),
        price_unit_text=string_or_none(price_unit_text),
        price_total_effective_text=string_or_none(price_total_effective_text),
        price_total_effective_min_wan=float_or_none(price_total_effective_min_wan),
        price_total_effective_max_wan=float_or_none(price_total_effective_max_wan),
        price_total_effective_source=string_or_none(price_total_effective_source),
        image_items=serialized_image_items,
        gallery_groups=gallery_groups or build_floorplan_gallery_groups(serialized_image_items),
        metrics=metrics or [],
        photos=photos or [],
        spots=spots or [],
        notes=notes or [],
        mobile_enrichment=mobile_enrichment,
    )


def serialize_floorplan_media_item(raw_item: Any) -> ProjectFloorplanMedia | None:
    if not isinstance(raw_item, dict):
        return None

    image_items = [
        serialize_floorplan_image_item(image_item)
        for image_item in raw_item.get("image_items", [])
        if isinstance(image_item, dict)
    ]
    photo_items = [
        ProjectFloorplanPhotoMedia(
            photo_id=string_or_none(photo_item.get("photo_id")),
            spot_id=string_or_none(photo_item.get("spot_id")),
            sort_order=int_or_none(photo_item.get("sort_order")),
            title=string_or_none(photo_item.get("title")),
            media_file_name=string_or_none(photo_item.get("media_file_name")),
            media_relative_path=string_or_none(photo_item.get("media_relative_path")),
            local_media_url=build_local_media_url(photo_item.get("media_relative_path")),
            media_url=string_or_none(photo_item.get("media_url")),
            thumbnail_url=string_or_none(photo_item.get("thumbnail_url")),
        )
        for photo_item in raw_item.get("photos", [])
        if isinstance(photo_item, dict)
    ]
    spot_items = [
        ProjectFloorplanSpotItem(
            spot_id=string_or_none(spot_item.get("spot_id")) or "",
            sort_order=int_or_none(spot_item.get("sort_order")),
            title=string_or_none(spot_item.get("title")),
            x_norm=float_or_none(spot_item.get("x_norm")),
            y_norm=float_or_none(spot_item.get("y_norm")),
            angle_degrees=float_or_none(spot_item.get("angle_degrees")),
        )
        for spot_item in raw_item.get("spots", [])
        if isinstance(spot_item, dict) and string_or_none(spot_item.get("spot_id"))
    ]
    note_items = [
        ProjectFloorplanNoteItem(
            note_id=string_or_none(note_item.get("note_id")) or "",
            spot_id=string_or_none(note_item.get("spot_id")),
            sort_order=int_or_none(note_item.get("sort_order")),
            body=string_or_none(note_item.get("body")) or "",
            created_at=string_or_none(note_item.get("created_at")),
            updated_at=string_or_none(note_item.get("updated_at")),
        )
        for note_item in raw_item.get("notes", [])
        if isinstance(note_item, dict)
    ]

    return build_floorplan_media_response(
        floorplan_id=raw_item.get("floorplan_id"),
        edit_revision=raw_item.get("edit_revision"),
        sort_order=raw_item.get("sort_order"),
        layout_name=raw_item.get("layout_name"),
        layout_structure=raw_item.get("layout_structure"),
        room_text=raw_item.get("room_text"),
        layout_area_text=raw_item.get("layout_area_text"),
        entry_area_text=raw_item.get("entry_area_text"),
        total_area_text=raw_item.get("total_area_text"),
        source_hxid=raw_item.get("source_hxid") or raw_item.get("hxid"),
        orientation_text=raw_item.get("orientation_text"),
        mobile_detail_url=raw_item.get("mobile_detail_url"),
        mobile_detail_source_artifact_path=raw_item.get("mobile_detail_source_artifact_path"),
        layout_area_sqm=raw_item.get("layout_area_sqm"),
        layout_tags=raw_item.get("layout_tags"),
        decision_tag=raw_item.get("decision_tag"),
        sale_status=raw_item.get("sale_status"),
        media_file_name=raw_item.get("media_file_name"),
        media_relative_path=raw_item.get("media_relative_path"),
        media_url=raw_item.get("media_url"),
        thumbnail_url=raw_item.get("thumbnail_url"),
        source_artifact_path=raw_item.get("source_artifact_path"),
        detail_page_url=raw_item.get("detail_page_url"),
        detail_fetch_status=raw_item.get("detail_fetch_status"),
        detail_source_artifact_path=raw_item.get("detail_source_artifact_path"),
        detail_image_url=raw_item.get("detail_image_url"),
        detail_media_file_name=raw_item.get("detail_media_file_name"),
        detail_media_relative_path=raw_item.get("detail_media_relative_path"),
        detail_media_url=raw_item.get("detail_media_url"),
        building_distribution_text=raw_item.get("building_distribution_text"),
        building_distribution=raw_item.get("building_distribution"),
        price_reference_text=raw_item.get("price_reference_text"),
        price_reference_kind=raw_item.get("price_reference_kind"),
        price_total_text=raw_item.get("price_total_text"),
        price_total_min_wan=raw_item.get("price_total_min_wan"),
        price_total_max_wan=raw_item.get("price_total_max_wan"),
        price_unit_text=raw_item.get("price_unit_text"),
        price_total_effective_text=raw_item.get("price_total_effective_text"),
        price_total_effective_min_wan=raw_item.get("price_total_effective_min_wan"),
        price_total_effective_max_wan=raw_item.get("price_total_effective_max_wan"),
        price_total_effective_source=raw_item.get("price_total_effective_source"),
        image_items=[image_item for image_item in image_items if image_item is not None],
        photos=photo_items,
        spots=spot_items,
        notes=[note for note in note_items if note.note_id],
    )


def serialize_floorplan(
    floorplan: ProjectFloorplan,
) -> ProjectFloorplanMedia:
    images = sorted(
        getattr(floorplan, "images", []),
        key=lambda item: (item.sort_order or 0, item.image_id),
    )
    photos = sorted(
        getattr(floorplan, "photos", []),
        key=lambda item: (item.sort_order or 0, item.photo_id),
    )
    spots = sorted(
        getattr(floorplan, "spots", []),
        key=lambda item: (item.sort_order or 0, item.spot_id),
    )
    notes = sorted(
        getattr(floorplan, "notes", []),
        key=lambda item: (item.sort_order or 0, item.note_id),
    )
    metrics = sorted(
        getattr(floorplan, "metrics", []),
        key=lambda item: (item.sort_order or 0, item.metric_id),
    )
    serialized_images = [serialize_floorplan_image(image) for image in images]
    serialized_photos = [serialize_floorplan_photo(photo) for photo in photos]
    serialized_spots = [serialize_floorplan_spot(spot) for spot in spots]
    serialized_notes = [serialize_floorplan_note(note) for note in notes]
    serialized_metrics = [serialize_floorplan_metric(metric) for metric in metrics]
    serialized_mobile_supplement = (
        serialize_floorplan_mobile_supplement(floorplan.mobile_supplement)
        if getattr(floorplan, "mobile_supplement", None) is not None
        else None
    )
    supplement_images = (
        serialized_mobile_supplement.image_items
        if serialized_mobile_supplement is not None
        else []
    )
    effective_images = (
        merge_floorplan_images(serialized_images, supplement_images)
        if supplement_images
        else serialized_images
    )
    effective_metrics = (
        serialized_mobile_supplement.metrics
        if serialized_mobile_supplement is not None and serialized_mobile_supplement.metrics
        else serialized_metrics
    )
    layout_image = next(
        (image for image in supplement_images if image.kind == "layout"),
        None,
    ) or next((image for image in serialized_images if image.kind == "layout"), None)
    review_image = next(
        (image for image in supplement_images if image.kind == "review"),
        None,
    ) or next((image for image in serialized_images if image.kind == "review"), None)

    return build_floorplan_media_response(
        floorplan_id=floorplan.floorplan_id,
        edit_revision=floorplan.edit_revision,
        sort_order=floorplan.sort_order,
        layout_name=(
            serialized_mobile_supplement.layout_name
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.layout_name is not None
            else floorplan.layout_name
        ),
        layout_structure=floorplan.layout_structure,
        room_text=(
            serialized_mobile_supplement.room_text
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.room_text is not None
            else floorplan.room_text
        ),
        layout_area_text=(
            serialized_mobile_supplement.layout_area_text
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.layout_area_text is not None
            else floorplan.layout_area_text
        ),
        entry_area_text=(
            serialized_mobile_supplement.entry_area_text
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.entry_area_text is not None
            else floorplan.entry_area_text
        ),
        total_area_text=(
            serialized_mobile_supplement.total_area_text
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.total_area_text is not None
            else floorplan.total_area_text
        ),
        source_hxid=(
            serialized_mobile_supplement.source_hxid
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.source_hxid is not None
            else floorplan.source_hxid
        ),
        orientation_text=(
            serialized_mobile_supplement.orientation_text
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.orientation_text is not None
            else floorplan.orientation_text
        ),
        mobile_detail_url=(
            serialized_mobile_supplement.mobile_detail_url
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.mobile_detail_url is not None
            else floorplan.mobile_detail_url
        ),
        mobile_detail_source_artifact_path=(
            serialized_mobile_supplement.mobile_detail_source_artifact_path
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.mobile_detail_source_artifact_path is not None
            else floorplan.mobile_detail_source_artifact_path
        ),
        layout_area_sqm=(
            serialized_mobile_supplement.layout_area_sqm
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.layout_area_sqm is not None
            else floorplan.layout_area_sqm
        ),
        layout_tags=(
            serialized_mobile_supplement.layout_tags
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.layout_tags
            else decode_json_text_list(floorplan.layout_tags_json)
        ),
        decision_tag=floorplan.decision_tag_code,
        sale_status=(
            serialized_mobile_supplement.sale_status
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.sale_status is not None
            else floorplan.sale_status
        ),
        media_file_name=layout_image.media_file_name if layout_image else None,
        media_relative_path=layout_image.media_relative_path if layout_image else None,
        media_url=layout_image.media_url if layout_image else None,
        thumbnail_url=layout_image.source_image_url if layout_image else None,
        source_artifact_path=layout_image.source_artifact_path if layout_image else None,
        detail_media_file_name=review_image.media_file_name if review_image else None,
        detail_media_relative_path=review_image.media_relative_path if review_image else None,
        detail_media_url=review_image.media_url if review_image else None,
        detail_image_url=review_image.source_image_url if review_image else None,
        detail_source_artifact_path=review_image.source_artifact_path if review_image else None,
        building_distribution_text=(
            serialized_mobile_supplement.building_distribution_text
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.building_distribution_text is not None
            else floorplan.building_distribution_text
        ),
        building_distribution=(
            serialized_mobile_supplement.building_distribution
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.building_distribution
            else decode_json_text_list(floorplan.building_distribution_json)
        ),
        price_reference_text=(
            serialized_mobile_supplement.price_reference_text
            if serialized_mobile_supplement is not None
            and serialized_mobile_supplement.price_reference_text is not None
            else floorplan.price_reference_text
        ),
        price_reference_kind=serialized_mobile_supplement.price_reference_kind if serialized_mobile_supplement is not None and serialized_mobile_supplement.price_reference_kind is not None else floorplan.price_reference_kind,
        price_total_text=floorplan.price_total_text,
        price_total_min_wan=floorplan.price_total_min_wan,
        price_total_max_wan=floorplan.price_total_max_wan,
        price_unit_text=floorplan.price_unit_text,
        price_total_effective_text=floorplan.price_total_effective_text,
        price_total_effective_min_wan=floorplan.price_total_effective_min_wan,
        price_total_effective_max_wan=floorplan.price_total_effective_max_wan,
        price_total_effective_source=floorplan.price_total_effective_source,
        image_items=effective_images,
        metrics=effective_metrics,
        photos=serialized_photos,
        spots=serialized_spots,
        notes=serialized_notes,
        mobile_enrichment=serialized_mobile_supplement,
    )
