from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .decision_tags import normalize_decision_tag_code
from .models import (
    Project,
    ProjectFloorplan,
    ProjectFloorplanImage,
    ProjectFloorplanImageOverlay,
    ProjectFloorplanNote,
    ProjectFloorplanPhoto,
    ProjectFloorplanSpot,
)

FLOORPLAN_EDITABLE_FIELDS = (
    "layout_name",
    "layout_structure",
    "room_text",
    "layout_area_text",
    "entry_area_text",
    "total_area_text",
    "layout_area_sqm",
    "sale_status",
    "building_distribution_text",
    "price_reference_text",
    "price_reference_kind",
    "price_total_text",
    "price_total_min_wan",
    "price_total_max_wan",
    "price_unit_text",
    "price_total_effective_text",
    "price_total_effective_min_wan",
    "price_total_effective_max_wan",
    "price_total_effective_source",
)

ALLOWED_IMAGE_SUFFIXES = {
    ".gif",
    ".heic",
    ".heif",
    ".jpeg",
    ".jpg",
    ".png",
    ".webp",
}

_UNSET = object()
UNSET = _UNSET


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    stripped = value.strip()
    return stripped or None


def _normalize_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _normalize_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _normalize_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(value, (int, float)):
        return bool(value)
    return False


def _normalize_unit_float(value: Any) -> float | None:
    normalized = _normalize_float(value)
    if normalized is None:
        return None
    return max(0.0, min(1.0, normalized))


def _normalize_signed_unit_float(value: Any) -> float | None:
    normalized = _normalize_float(value)
    if normalized is None:
        return None
    return max(-1.0, min(1.0, normalized))


def _normalize_positive_float(value: Any) -> float | None:
    normalized = _normalize_float(value)
    if normalized is None:
        return None
    return normalized if normalized > 0 else None


def _decode_raw_payload(raw_value: str | None) -> dict[str, Any]:
    if not raw_value:
        return {}
    try:
        payload = json.loads(raw_value)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _serialize_json_text(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def parse_building_distribution_text(value: Any) -> list[str]:
    text = _normalize_string(value)
    if text is None:
        return []
    return [token for token in re.split(r"[、，,\s]+", text) if token]


def _build_seed_floorplan_id(project_id: str, raw_item: dict[str, Any], index: int) -> str:
    fingerprint = "|".join(
        [
            project_id,
            str(raw_item.get("sort_order", index)),
            str(raw_item.get("layout_name") or ""),
            str(raw_item.get("layout_structure") or ""),
            str(raw_item.get("layout_area_text") or ""),
        ]
    )
    return f"{project_id}:floorplan:{hashlib.sha1(fingerprint.encode('utf-8')).hexdigest()[:16]}"


def _build_seed_child_id(prefix: str, parent_id: str, fingerprint: str) -> str:
    digest = hashlib.sha1(fingerprint.encode("utf-8")).hexdigest()[:16]
    return f"{parent_id}:{prefix}:{digest}"


def _normalize_uploaded_suffix(filename: str | None, content_type: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix in ALLOWED_IMAGE_SUFFIXES:
        return suffix

    if content_type in {"image/jpeg", "image/jpg"}:
        return ".jpg"
    if content_type == "image/png":
        return ".png"
    if content_type == "image/webp":
        return ".webp"
    if content_type == "image/gif":
        return ".gif"
    if content_type == "image/heic":
        return ".heic"
    if content_type == "image/heif":
        return ".heif"
    raise ValueError("only image uploads are supported")


def _extract_seed_images(
    floorplan_id: str,
    raw_item: dict[str, Any],
) -> list[dict[str, Any]]:
    images: list[dict[str, Any]] = []
    seen_relative_paths: set[str] = set()

    raw_image_items = raw_item.get("image_items")
    if isinstance(raw_image_items, list) and raw_image_items:
        for index, raw_image in enumerate(raw_image_items):
            if not isinstance(raw_image, dict):
                continue
            relative_path = _normalize_string(raw_image.get("media_relative_path"))
            if relative_path and relative_path in seen_relative_paths:
                continue
            if relative_path:
                seen_relative_paths.add(relative_path)
            images.append(
                {
                    "image_id": _build_seed_child_id(
                        "image",
                        floorplan_id,
                        "|".join(
                            [
                                str(raw_image.get("kind") or ""),
                                str(raw_image.get("label") or ""),
                                str(relative_path or raw_image.get("media_url") or index),
                            ]
                        ),
                    ),
                    "kind": _normalize_string(raw_image.get("kind")) or "other",
                    "label": _normalize_string(raw_image.get("label")) or "图片",
                    "sort_order": int(raw_image.get("sort_order", index) or index),
                    "media_file_name": _normalize_string(raw_image.get("media_file_name")),
                    "media_relative_path": relative_path,
                    "media_url": _normalize_string(raw_image.get("media_url")),
                    "source_image_url": _normalize_string(raw_image.get("source_image_url")),
                    "thumbnail_url": _normalize_string(raw_image.get("thumbnail_url")),
                    "source_artifact_path": _normalize_string(raw_image.get("source_artifact_path")),
                }
            )

    if images:
        return images

    layout_relative_path = _normalize_string(raw_item.get("media_relative_path"))
    if layout_relative_path:
        images.append(
            {
                "image_id": _build_seed_child_id("image", floorplan_id, f"layout|{layout_relative_path}"),
                "kind": "layout",
                "label": "户型图",
                "sort_order": 0,
                "media_file_name": _normalize_string(raw_item.get("media_file_name")),
                "media_relative_path": layout_relative_path,
                "media_url": _normalize_string(raw_item.get("media_url")),
                "source_image_url": _normalize_string(raw_item.get("source_image_url")),
                "thumbnail_url": _normalize_string(raw_item.get("thumbnail_url")),
                "source_artifact_path": _normalize_string(raw_item.get("source_artifact_path")),
            }
        )

    review_relative_path = _normalize_string(raw_item.get("detail_media_relative_path"))
    if review_relative_path:
        images.append(
            {
                "image_id": _build_seed_child_id("image", floorplan_id, f"review|{review_relative_path}"),
                "kind": "review",
                "label": "评测图",
                "sort_order": 1,
                "media_file_name": _normalize_string(raw_item.get("detail_media_file_name")),
                "media_relative_path": review_relative_path,
                "media_url": _normalize_string(raw_item.get("detail_media_url")),
                "source_image_url": _normalize_string(raw_item.get("detail_image_url")),
                "thumbnail_url": _normalize_string(raw_item.get("thumbnail_url")),
                "source_artifact_path": _normalize_string(
                    raw_item.get("detail_source_artifact_path")
                    or raw_item.get("source_artifact_path")
                ),
            }
        )

    return images


def _build_seed_floorplan(
    project_id: str,
    raw_item: dict[str, Any],
    index: int,
) -> tuple[ProjectFloorplan, list[ProjectFloorplanImage]]:
    floorplan_id = _build_seed_floorplan_id(project_id, raw_item, index)
    building_distribution = _string_list(raw_item.get("building_distribution"))
    if not building_distribution:
        building_distribution = parse_building_distribution_text(raw_item.get("building_distribution_text"))
    floorplan = ProjectFloorplan(
        floorplan_id=floorplan_id,
        project_id=project_id,
        source_type="imported",
        sort_order=int(raw_item.get("sort_order", index) or index),
        layout_name=_normalize_string(raw_item.get("layout_name")),
        layout_structure=_normalize_string(raw_item.get("layout_structure")),
        room_text=_normalize_string(raw_item.get("room_text")),
        layout_area_text=_normalize_string(raw_item.get("layout_area_text")),
        entry_area_text=_normalize_string(raw_item.get("entry_area_text")),
        total_area_text=_normalize_string(raw_item.get("total_area_text")),
        source_hxid=_normalize_string(raw_item.get("source_hxid") or raw_item.get("hxid")),
        orientation_text=_normalize_string(raw_item.get("orientation_text")),
        mobile_detail_url=_normalize_string(raw_item.get("mobile_detail_url")),
        mobile_detail_source_artifact_path=_normalize_string(
            raw_item.get("mobile_detail_source_artifact_path")
        ),
        layout_area_sqm=_normalize_float(raw_item.get("layout_area_sqm")),
        layout_tags_json=_serialize_json_text(_string_list(raw_item.get("layout_tags"))),
        sale_status=_normalize_string(raw_item.get("sale_status")),
        building_distribution_text=_normalize_string(raw_item.get("building_distribution_text")),
        building_distribution_json=_serialize_json_text(building_distribution),
        price_reference_text=_normalize_string(raw_item.get("price_reference_text")),
        price_reference_kind=_normalize_string(raw_item.get("price_reference_kind")),
        price_total_text=_normalize_string(raw_item.get("price_total_text")),
        price_total_min_wan=_normalize_float(raw_item.get("price_total_min_wan")),
        price_total_max_wan=_normalize_float(raw_item.get("price_total_max_wan")),
        price_unit_text=_normalize_string(raw_item.get("price_unit_text")),
        price_total_effective_text=_normalize_string(raw_item.get("price_total_effective_text")),
        price_total_effective_min_wan=_normalize_float(raw_item.get("price_total_effective_min_wan")),
        price_total_effective_max_wan=_normalize_float(raw_item.get("price_total_effective_max_wan")),
        price_total_effective_source=_normalize_string(
            raw_item.get("price_total_effective_source")
        ),
    )
    images = [
        ProjectFloorplanImage(
            floorplan_id=floorplan_id,
            **seed_image,
        )
        for seed_image in _extract_seed_images(floorplan_id, raw_item)
    ]
    return floorplan, images


def _apply_seed_floorplan_model(
    target: ProjectFloorplan,
    seed_floorplan: ProjectFloorplan,
) -> None:
    for field_name in (
        "source_type",
        "sort_order",
        "layout_name",
        "layout_structure",
        "room_text",
        "layout_area_text",
        "entry_area_text",
        "total_area_text",
        "source_hxid",
        "orientation_text",
        "mobile_detail_url",
        "mobile_detail_source_artifact_path",
        "layout_area_sqm",
        "layout_tags_json",
        "sale_status",
        "building_distribution_text",
        "building_distribution_json",
        "price_reference_text",
        "price_reference_kind",
        "price_total_text",
        "price_total_min_wan",
        "price_total_max_wan",
        "price_unit_text",
        "price_total_effective_text",
        "price_total_effective_min_wan",
        "price_total_effective_max_wan",
        "price_total_effective_source",
    ):
        setattr(target, field_name, getattr(seed_floorplan, field_name))


def _is_local_edit_media_path(media_relative_path: str | None) -> bool:
    return str(media_relative_path or "").startswith("local-edits/")


def _sync_seed_floorplan_images(
    session: Session,
    floorplan_id: str,
    seed_images: list[ProjectFloorplanImage],
) -> None:
    existing_images = list(
        session.scalars(
            select(ProjectFloorplanImage).where(ProjectFloorplanImage.floorplan_id == floorplan_id)
        ).all()
    )
    existing_by_id = {image.image_id: image for image in existing_images}
    desired_ids = {image.image_id for image in seed_images}

    for seed_image in seed_images:
        current = existing_by_id.get(seed_image.image_id)
        if current is None:
            session.add(seed_image)
            continue

        for field_name in (
            "kind",
            "label",
            "sort_order",
            "media_file_name",
            "media_relative_path",
            "media_url",
            "source_image_url",
            "thumbnail_url",
            "source_artifact_path",
        ):
            setattr(current, field_name, getattr(seed_image, field_name))

    for existing_image in existing_images:
        if existing_image.image_id in desired_ids:
            continue
        if _is_local_edit_media_path(existing_image.media_relative_path):
            continue
        session.delete(existing_image)


def seed_project_floorplans_from_source(
    session: Session,
    *,
    project_id: str | None = None,
    refresh_existing_imported: bool = False,
) -> int:
    statement = select(Project)
    if project_id is not None:
        statement = statement.where(Project.project_id == project_id)

    projects = list(session.scalars(statement).all())
    synced_count = 0
    for project in projects:
        raw_payload = _decode_raw_payload(project.raw_payload_json)
        raw_media = raw_payload.get("media")
        raw_floorplans = raw_media.get("floorplans") if isinstance(raw_media, dict) else None
        if not isinstance(raw_floorplans, list):
            continue

        for index, raw_item in enumerate(raw_floorplans):
            if not isinstance(raw_item, dict):
                continue
            seed_floorplan, seed_images = _build_seed_floorplan(project.project_id, raw_item, index)
            current_floorplan = session.get(ProjectFloorplan, seed_floorplan.floorplan_id)
            if current_floorplan is None and seed_floorplan.source_hxid:
                current_floorplan = session.scalar(
                    select(ProjectFloorplan).where(
                        ProjectFloorplan.project_id == project.project_id,
                        ProjectFloorplan.source_hxid == seed_floorplan.source_hxid,
                        ProjectFloorplan.source_type == "imported",
                    )
                )
            if current_floorplan is None:
                session.add(seed_floorplan)
                for image in seed_images:
                    session.add(image)
                synced_count += 1
                continue

            if not refresh_existing_imported:
                continue
            if current_floorplan.source_type != "imported":
                continue
            if int(current_floorplan.edit_revision or 0) > 0:
                continue

            _apply_seed_floorplan_model(current_floorplan, seed_floorplan)
            _sync_seed_floorplan_images(session, current_floorplan.floorplan_id, seed_images)
            synced_count += 1
    return synced_count


def _get_floorplan_or_raise(session: Session, project_id: str, floorplan_id: str) -> ProjectFloorplan:
    floorplan = session.get(ProjectFloorplan, floorplan_id)
    if floorplan is None or floorplan.project_id != project_id:
        raise LookupError("floorplan not found")
    return floorplan


def _next_project_floorplan_sort_order(session: Session, project_id: str) -> int:
    current_max = session.scalar(
        select(func.max(ProjectFloorplan.sort_order)).where(ProjectFloorplan.project_id == project_id)
    )
    return int(current_max or -1) + 1


def _next_child_sort_order(session: Session, model: Any, floorplan_id: str) -> int:
    current_max = session.scalar(
        select(func.max(model.sort_order)).where(model.floorplan_id == floorplan_id)
    )
    return int(current_max or -1) + 1


def _build_spot_id(floorplan_id: str) -> str:
    return f"{floorplan_id}:spot:{uuid4().hex[:16]}"


def _normalize_floorplan_spot_id(
    session: Session,
    *,
    floorplan_id: str,
    raw_spot_id: Any,
    allow_unset: bool = False,
) -> str | None | object:
    if allow_unset and raw_spot_id is _UNSET:
        return _UNSET

    spot_id = _normalize_string(raw_spot_id)
    if spot_id is None:
        return None

    spot_exists = session.get(ProjectFloorplanSpot, spot_id)
    if spot_exists is None or spot_exists.floorplan_id != floorplan_id:
        raise ValueError("floorplan spot not found")
    return spot_id


def _bump_floorplan_edit_revision(floorplan: ProjectFloorplan) -> int:
    floorplan.edit_revision = int(floorplan.edit_revision or 0) + 1
    return floorplan.edit_revision


def _apply_floorplan_payload(
    floorplan: ProjectFloorplan,
    payload: dict[str, Any],
    *,
    is_new: bool = False,
) -> None:
    for field_name in FLOORPLAN_EDITABLE_FIELDS:
        if field_name not in payload:
            continue
        raw_value = payload.get(field_name)
        if field_name.endswith("_sqm") or field_name.endswith("_wan"):
            setattr(floorplan, field_name, _normalize_float(raw_value))
            continue
        setattr(floorplan, field_name, _normalize_string(raw_value))

    if "layout_tags" in payload:
        floorplan.layout_tags_json = _serialize_json_text(_string_list(payload.get("layout_tags")))
    elif is_new:
        floorplan.layout_tags_json = _serialize_json_text([])

    if "building_distribution" in payload:
        building_distribution = _string_list(payload.get("building_distribution"))
        if building_distribution:
            floorplan.building_distribution_json = _serialize_json_text(building_distribution)
        elif "building_distribution_text" in payload:
            floorplan.building_distribution_json = _serialize_json_text(
                parse_building_distribution_text(payload.get("building_distribution_text"))
            )
        else:
            floorplan.building_distribution_json = _serialize_json_text([])
    elif "building_distribution_text" in payload:
        floorplan.building_distribution_json = _serialize_json_text(
            parse_building_distribution_text(payload.get("building_distribution_text"))
        )
    elif is_new:
        floorplan.building_distribution_json = _serialize_json_text([])


def _sync_floorplan_spots(
    session: Session,
    *,
    floorplan_id: str,
    spot_payloads: list[dict[str, Any]],
) -> set[str]:
    existing_spots = list(
        session.scalars(
            select(ProjectFloorplanSpot).where(ProjectFloorplanSpot.floorplan_id == floorplan_id)
        ).all()
    )
    existing_by_id = {spot.spot_id: spot for spot in existing_spots}
    desired_spot_ids: list[str] = []

    for index, raw_payload in enumerate(spot_payloads):
        if not isinstance(raw_payload, dict):
            continue
        spot_id = _normalize_string(raw_payload.get("spot_id")) or _build_spot_id(floorplan_id)
        if spot_id in desired_spot_ids:
            continue
        desired_spot_ids.append(spot_id)
        spot = existing_by_id.get(spot_id)
        if spot is None:
            spot = ProjectFloorplanSpot(
                spot_id=spot_id,
                floorplan_id=floorplan_id,
            )
            session.add(spot)

        spot.sort_order = _normalize_int(raw_payload.get("sort_order")) or index
        spot.title = _normalize_string(raw_payload.get("title"))
        spot.x_norm = _normalize_unit_float(raw_payload.get("x_norm"))
        spot.y_norm = _normalize_unit_float(raw_payload.get("y_norm"))
        spot.angle_degrees = _normalize_float(raw_payload.get("angle_degrees"))

    desired_id_set = set(desired_spot_ids)
    removed_spot_ids = [
        spot.spot_id for spot in existing_spots if spot.spot_id not in desired_id_set
    ]
    if removed_spot_ids:
        for photo in session.scalars(
            select(ProjectFloorplanPhoto).where(
                ProjectFloorplanPhoto.floorplan_id == floorplan_id,
                ProjectFloorplanPhoto.spot_id.in_(removed_spot_ids),
            )
        ).all():
            photo.spot_id = None
        for note in session.scalars(
            select(ProjectFloorplanNote).where(
                ProjectFloorplanNote.floorplan_id == floorplan_id,
                ProjectFloorplanNote.spot_id.in_(removed_spot_ids),
            )
        ).all():
            note.spot_id = None
        for spot in existing_spots:
            if spot.spot_id not in desired_id_set:
                session.delete(spot)

    session.flush()
    return desired_id_set


def _apply_floorplan_photo_spot_updates(
    session: Session,
    *,
    floorplan_id: str,
    valid_spot_ids: set[str],
    photo_spot_updates: list[dict[str, Any]],
) -> None:
    floorplan_photos = list(
        session.scalars(
            select(ProjectFloorplanPhoto).where(ProjectFloorplanPhoto.floorplan_id == floorplan_id)
        ).all()
    )
    photo_by_id = {photo.photo_id: photo for photo in floorplan_photos}

    for photo in floorplan_photos:
        if photo.spot_id and photo.spot_id not in valid_spot_ids:
            photo.spot_id = None

    for raw_update in photo_spot_updates:
        if not isinstance(raw_update, dict):
            continue
        photo_id = _normalize_string(raw_update.get("photo_id"))
        if photo_id is None:
            raise ValueError("photo spot update requires photo_id")
        photo = photo_by_id.get(photo_id)
        if photo is None:
            raise ValueError("floorplan photo not found")
        next_spot_id = _normalize_string(raw_update.get("spot_id"))
        if next_spot_id is not None and next_spot_id not in valid_spot_ids:
            raise ValueError("floorplan photo spot not found")
        photo.spot_id = next_spot_id


def _has_meaningful_overlay_payload(raw_payload: dict[str, Any]) -> bool:
    return any(
        value is not None
        for value in (
            _normalize_signed_unit_float(raw_payload.get("offset_x_norm")),
            _normalize_signed_unit_float(raw_payload.get("offset_y_norm")),
            _normalize_positive_float(raw_payload.get("scale")),
        )
    ) or _normalize_bool(raw_payload.get("flip_x")) or _normalize_bool(raw_payload.get("visible"))


def _sync_floorplan_image_overlays(
    session: Session,
    *,
    floorplan_id: str,
    image_overlay_updates: list[dict[str, Any]],
) -> None:
    floorplan_images = list(
        session.scalars(
            select(ProjectFloorplanImage).where(ProjectFloorplanImage.floorplan_id == floorplan_id)
        ).all()
    )
    valid_image_ids = {image.image_id for image in floorplan_images}
    existing_overlays = {
        overlay.image_id: overlay
        for overlay in session.scalars(
            select(ProjectFloorplanImageOverlay).where(
                ProjectFloorplanImageOverlay.image_id.in_(valid_image_ids)
            )
        ).all()
    } if valid_image_ids else {}
    desired_image_ids: set[str] = set()

    for raw_update in image_overlay_updates:
        if not isinstance(raw_update, dict):
            continue
        image_id = _normalize_string(raw_update.get("image_id"))
        if image_id is None:
            raise ValueError("image overlay update requires image_id")
        if image_id not in valid_image_ids:
            raise ValueError("floorplan image not found")
        desired_image_ids.add(image_id)
        overlay = existing_overlays.get(image_id)
        if not _has_meaningful_overlay_payload(raw_update):
            if overlay is not None:
                session.delete(overlay)
            continue
        if overlay is None:
            overlay = ProjectFloorplanImageOverlay(image_id=image_id)
            session.add(overlay)
        overlay.offset_x_norm = _normalize_signed_unit_float(raw_update.get("offset_x_norm"))
        overlay.offset_y_norm = _normalize_signed_unit_float(raw_update.get("offset_y_norm"))
        overlay.scale = _normalize_positive_float(raw_update.get("scale"))
        overlay.flip_x = _normalize_bool(raw_update.get("flip_x"))
        overlay.visible = _normalize_bool(raw_update.get("visible"))

    for image_id, overlay in existing_overlays.items():
        if image_id not in desired_image_ids:
            session.delete(overlay)


def create_floorplan(session: Session, project_id: str, payload: dict[str, Any]) -> ProjectFloorplan:
    project = session.get(Project, project_id)
    if project is None:
        raise LookupError("project not found")

    floorplan = ProjectFloorplan(
        floorplan_id=f"{project_id}:manual:{uuid4().hex[:16]}",
        project_id=project_id,
        source_type="manual",
        sort_order=_next_project_floorplan_sort_order(session, project_id),
    )
    _apply_floorplan_payload(floorplan, payload, is_new=True)
    session.add(floorplan)
    session.flush()
    return floorplan


def update_floorplan(
    session: Session,
    project_id: str,
    floorplan_id: str,
    payload: dict[str, Any],
    *,
    bump_revision: bool = True,
) -> ProjectFloorplan:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    _apply_floorplan_payload(floorplan, payload)
    if bump_revision:
        _bump_floorplan_edit_revision(floorplan)
    session.flush()
    return floorplan


def update_floorplan_decision_tag(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    decision_tag: Any,
) -> ProjectFloorplan:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    floorplan.decision_tag_code = normalize_decision_tag_code(decision_tag, strict=True)
    session.flush()
    return floorplan


def delete_floorplan(session: Session, project_id: str, floorplan_id: str) -> list[str]:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    media_relative_paths = _collect_floorplan_media_relative_paths(floorplan)
    session.delete(floorplan)
    session.flush()
    return media_relative_paths


def save_uploaded_media(
    *,
    media_root: Path,
    project_id: str,
    floorplan_id: str,
    category: str,
    original_filename: str | None,
    content_type: str | None,
    data: bytes,
) -> tuple[str, str]:
    if not data:
        raise ValueError("uploaded file is empty")
    if not _is_safe_media_path_component(project_id):
        raise ValueError("invalid media path")
    if not _is_safe_media_path_component(floorplan_id):
        raise ValueError("invalid media path")
    if not _is_safe_media_path_component(category):
        raise ValueError("invalid media path")
    suffix = _normalize_uploaded_suffix(original_filename, content_type)
    generated_file_name = f"{uuid4().hex[:16]}{suffix}"
    relative_path = Path("local-edits") / "floorplans" / project_id / floorplan_id / category / generated_file_name
    resolved_root = media_root.resolve()
    output_path = (resolved_root / relative_path).resolve()
    try:
        output_path.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError("invalid media path") from error
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    return generated_file_name, relative_path.as_posix()


def _is_safe_media_path_component(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    trimmed = value.strip()
    if not trimmed:
        return False
    if "\\" in trimmed:
        return False
    parts = PurePosixPath(trimmed).parts
    if len(parts) != 1:
        return False
    return parts[0] not in {".", ".."}


def _build_media_content_hash(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def _resolve_media_disk_path(media_root: Path, media_relative_path: str | None) -> Path | None:
    relative_path = _normalize_string(media_relative_path)
    if relative_path is None:
        return None

    resolved_root = media_root.resolve()
    candidate_path = (resolved_root / relative_path).resolve()
    try:
        candidate_path.relative_to(resolved_root)
    except ValueError:
        return None

    if not candidate_path.is_file():
        return None
    return candidate_path


def _prune_empty_media_directories(media_root: Path, file_path: Path) -> None:
    resolved_root = media_root.resolve()
    current_directory = file_path.parent
    while current_directory != resolved_root:
        try:
            current_directory.rmdir()
        except OSError:
            return
        current_directory = current_directory.parent


def delete_local_media_file(*, media_root: Path, media_relative_path: str | None) -> bool:
    media_path = _resolve_media_disk_path(media_root, media_relative_path)
    if media_path is None:
        return False

    try:
        media_path.unlink()
    except OSError:
        return False

    _prune_empty_media_directories(media_root, media_path)
    return True


def _collect_floorplan_media_relative_paths(floorplan: ProjectFloorplan) -> list[str]:
    paths: list[str] = []
    seen_paths: set[str] = set()

    for media_item in [*floorplan.images, *floorplan.photos]:
        relative_path = _normalize_string(media_item.media_relative_path)
        if relative_path is None or relative_path in seen_paths:
            continue
        seen_paths.add(relative_path)
        paths.append(relative_path)

    return paths


def _build_media_file_hash(file_path: Path) -> str | None:
    try:
        digest = hashlib.sha1()
        with file_path.open("rb") as input_file:
            while True:
                chunk = input_file.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def find_duplicate_floorplan_image(
    session: Session,
    *,
    media_root: Path,
    project_id: str,
    floorplan_id: str,
    kind: str,
    label: str | None,
    data: bytes,
) -> ProjectFloorplanImage | None:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    target_hash = _build_media_content_hash(data)
    normalized_kind = _normalize_string(kind) or "other"
    normalized_label = _normalize_string(label)

    existing_images = list(
        session.scalars(
            select(ProjectFloorplanImage).where(
                ProjectFloorplanImage.floorplan_id == floorplan.floorplan_id,
                ProjectFloorplanImage.kind == normalized_kind,
            )
        ).all()
    )

    for image in existing_images:
        media_path = _resolve_media_disk_path(media_root, image.media_relative_path)
        if media_path is None:
            continue
        if _build_media_file_hash(media_path) != target_hash:
            continue
        if normalized_label and not _normalize_string(image.label):
            image.label = normalized_label
            session.flush()
        return image

    return None


def find_duplicate_floorplan_photo(
    session: Session,
    *,
    media_root: Path,
    project_id: str,
    floorplan_id: str,
    title: str | None,
    data: bytes,
) -> ProjectFloorplanPhoto | None:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    target_hash = _build_media_content_hash(data)
    normalized_title = _normalize_string(title)

    existing_photos = list(
        session.scalars(
            select(ProjectFloorplanPhoto).where(
                ProjectFloorplanPhoto.floorplan_id == floorplan.floorplan_id
            )
        ).all()
    )

    for photo in existing_photos:
        media_path = _resolve_media_disk_path(media_root, photo.media_relative_path)
        if media_path is None:
            continue
        if _build_media_file_hash(media_path) != target_hash:
            continue
        if normalized_title and not _normalize_string(photo.title):
            photo.title = normalized_title
            session.flush()
        return photo

    return None


def add_floorplan_image(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    kind: str,
    label: str | None,
    media_file_name: str,
    media_relative_path: str,
) -> ProjectFloorplanImage:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    image = ProjectFloorplanImage(
        image_id=f"{floorplan_id}:image:{uuid4().hex[:16]}",
        floorplan_id=floorplan.floorplan_id,
        kind=_normalize_string(kind) or "other",
        label=_normalize_string(label) or ("户型图" if kind == "layout" else "图片"),
        sort_order=_next_child_sort_order(session, ProjectFloorplanImage, floorplan.floorplan_id),
        media_file_name=media_file_name,
        media_relative_path=media_relative_path,
    )
    session.add(image)
    session.flush()
    return image


def delete_floorplan_image(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    image_id: str,
    bump_revision: bool = True,
) -> str | None:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    image = session.get(ProjectFloorplanImage, image_id)
    if image is None or image.floorplan_id != floorplan.floorplan_id:
        raise LookupError("floorplan image not found")
    media_relative_path = image.media_relative_path
    session.delete(image)
    if bump_revision:
        _bump_floorplan_edit_revision(floorplan)
    session.flush()
    return media_relative_path


def add_floorplan_photo(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    spot_id: str | None = None,
    title: str | None,
    media_file_name: str,
    media_relative_path: str,
) -> ProjectFloorplanPhoto:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    photo = ProjectFloorplanPhoto(
        photo_id=f"{floorplan_id}:photo:{uuid4().hex[:16]}",
        floorplan_id=floorplan.floorplan_id,
        spot_id=_normalize_floorplan_spot_id(
            session,
            floorplan_id=floorplan.floorplan_id,
            raw_spot_id=spot_id,
        ),
        sort_order=_next_child_sort_order(session, ProjectFloorplanPhoto, floorplan.floorplan_id),
        title=_normalize_string(title),
        media_file_name=media_file_name,
        media_relative_path=media_relative_path,
    )
    session.add(photo)
    session.flush()
    return photo


def delete_floorplan_photo(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    photo_id: str,
    bump_revision: bool = True,
) -> str | None:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    photo = session.get(ProjectFloorplanPhoto, photo_id)
    if photo is None or photo.floorplan_id != floorplan.floorplan_id:
        raise LookupError("floorplan photo not found")
    media_relative_path = photo.media_relative_path
    session.delete(photo)
    if bump_revision:
        _bump_floorplan_edit_revision(floorplan)
    session.flush()
    return media_relative_path


def add_floorplan_note(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    body: str,
    sort_order: int | None = None,
    spot_id: str | None = None,
) -> ProjectFloorplanNote:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    note_body = _normalize_string(body)
    if note_body is None:
        raise ValueError("note body is required")
    timestamp = _utc_now_iso()
    note = ProjectFloorplanNote(
        note_id=f"{floorplan_id}:note:{uuid4().hex[:16]}",
        floorplan_id=floorplan.floorplan_id,
        spot_id=_normalize_floorplan_spot_id(
            session,
            floorplan_id=floorplan.floorplan_id,
            raw_spot_id=spot_id,
        ),
        sort_order=(
            sort_order
            if sort_order is not None
            else _next_child_sort_order(session, ProjectFloorplanNote, floorplan.floorplan_id)
        ),
        body=note_body,
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(note)
    session.flush()
    return note


def update_floorplan_note(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    note_id: str,
    body: str,
    sort_order: int | None | object = _UNSET,
    spot_id: str | None | object = _UNSET,
    bump_revision: bool = True,
) -> ProjectFloorplanNote:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    note = session.get(ProjectFloorplanNote, note_id)
    if note is None or note.floorplan_id != floorplan.floorplan_id:
        raise LookupError("floorplan note not found")
    note_body = _normalize_string(body)
    if note_body is None:
        raise ValueError("note body is required")
    note.body = note_body
    next_spot_id = _normalize_floorplan_spot_id(
        session,
        floorplan_id=floorplan.floorplan_id,
        raw_spot_id=spot_id,
        allow_unset=True,
    )
    if next_spot_id is not _UNSET:
        note.spot_id = next_spot_id
    if sort_order is not _UNSET:
        note.sort_order = _normalize_int(sort_order) or 0
    note.updated_at = _utc_now_iso()
    if bump_revision:
        _bump_floorplan_edit_revision(floorplan)
    session.flush()
    return note


def delete_floorplan_note(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    note_id: str,
    bump_revision: bool = True,
) -> None:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)
    note = session.get(ProjectFloorplanNote, note_id)
    if note is None or note.floorplan_id != floorplan.floorplan_id:
        raise LookupError("floorplan note not found")
    session.delete(note)
    if bump_revision:
        _bump_floorplan_edit_revision(floorplan)
    session.flush()


def save_floorplan_edit_session(
    session: Session,
    *,
    project_id: str,
    floorplan_id: str,
    payload: dict[str, Any],
    spots: list[dict[str, Any]],
    photo_spot_updates: list[dict[str, Any]],
    image_overlay_updates: list[dict[str, Any]],
    note_updates: list[dict[str, Any]],
    deleted_image_ids: list[str],
    deleted_photo_ids: list[str],
    deleted_note_ids: list[str],
) -> ProjectFloorplan:
    floorplan = _get_floorplan_or_raise(session, project_id, floorplan_id)

    if payload:
        _apply_floorplan_payload(floorplan, payload)

    valid_spot_ids = _sync_floorplan_spots(
        session,
        floorplan_id=floorplan_id,
        spot_payloads=spots,
    )
    _apply_floorplan_photo_spot_updates(
        session,
        floorplan_id=floorplan_id,
        valid_spot_ids=valid_spot_ids,
        photo_spot_updates=photo_spot_updates,
    )
    _sync_floorplan_image_overlays(
        session,
        floorplan_id=floorplan_id,
        image_overlay_updates=image_overlay_updates,
    )

    for note_update in note_updates:
        note_id = _normalize_string(note_update.get("note_id"))
        note_body = note_update.get("body")
        if note_id is None:
            raise ValueError("floorplan note update requires note_id")
        update_floorplan_note(
            session,
            project_id=project_id,
            floorplan_id=floorplan_id,
            note_id=note_id,
            body=str(note_body) if note_body is not None else "",
            spot_id=note_update.get("spot_id", _UNSET),
            sort_order=note_update.get("sort_order", _UNSET),
            bump_revision=False,
        )

    for image_id in dict.fromkeys(deleted_image_ids):
        if not image_id:
            continue
        delete_floorplan_image(
            session,
            project_id=project_id,
            floorplan_id=floorplan_id,
            image_id=image_id,
            bump_revision=False,
        )

    for photo_id in dict.fromkeys(deleted_photo_ids):
        if not photo_id:
            continue
        delete_floorplan_photo(
            session,
            project_id=project_id,
            floorplan_id=floorplan_id,
            photo_id=photo_id,
            bump_revision=False,
        )

    for note_id in dict.fromkeys(deleted_note_ids):
        if not note_id:
            continue
        delete_floorplan_note(
            session,
            project_id=project_id,
            floorplan_id=floorplan_id,
            note_id=note_id,
            bump_revision=False,
        )

    _bump_floorplan_edit_revision(floorplan)
    session.flush()
    return floorplan
