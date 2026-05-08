from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .models import ProjectFloorplan, ProjectFloorplanImage, ProjectFloorplanMobileSupplement

IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif")


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _sanitize_media_slug(value: Any, *, fallback: str) -> str:
    text = (_normalize_string(value) or fallback).lower()
    normalized = "".join(character if character.isalnum() else "-" for character in text)
    normalized = "-".join(part for part in normalized.split("-") if part)
    return normalized or fallback


def _is_local_edit_media_path(media_relative_path: str | None) -> bool:
    return str(media_relative_path or "").startswith("local-edits/")


def _normalize_media_relative_path(value: Any) -> PurePosixPath | None:
    text = _normalize_string(value)
    if text is None:
        return None
    relative_path = PurePosixPath(text)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        return None
    return relative_path


def _media_disk_path(media_root: Path, media_relative_path: Any) -> Path | None:
    relative_path = _normalize_media_relative_path(media_relative_path)
    if relative_path is None:
        return None
    resolved_root = media_root.resolve()
    resolved_path = (resolved_root / Path(*relative_path.parts)).resolve()
    try:
        resolved_path.relative_to(resolved_root)
    except ValueError:
        return None
    return resolved_path


def _media_reference_exists(media_root: Path, media_relative_path: Any) -> bool:
    media_path = _media_disk_path(media_root, media_relative_path)
    return bool(media_path is not None and media_path.is_file())


def _build_local_media_url(relative_path: PurePosixPath) -> str:
    return f"/media/{relative_path.as_posix()}"


def _find_fang_mobile_candidate(
    *,
    media_root: Path,
    project_id: str,
    floorplan_key: str,
    kind: str,
    sort_order: int | None,
) -> PurePosixPath | None:
    project_slug = _sanitize_media_slug(project_id, fallback="project")
    floorplan_slug = _sanitize_media_slug(floorplan_key, fallback="floorplan")
    kind_slug = _sanitize_media_slug(kind, fallback="image")
    target_dir = media_root / "fang-mobile" / "floorplans" / project_slug
    if not target_dir.is_dir():
        return None

    stems: list[str] = []
    if sort_order is not None:
        stems.append(f"{floorplan_slug}-{kind_slug}-{sort_order:02d}")
    stems.append(f"{floorplan_slug}-{kind_slug}")

    candidates: list[Path] = []
    for stem in dict.fromkeys(stems):
        candidates.extend(target_dir.glob(f"{stem}.*"))
    if sort_order is None:
        candidates.extend(target_dir.glob(f"{floorplan_slug}-{kind_slug}-*.*"))

    for candidate in sorted(candidates):
        if candidate.suffix.lower() not in IMAGE_SUFFIXES or not candidate.is_file():
            continue
        return PurePosixPath(candidate.relative_to(media_root).as_posix())
    return None


def _select_repair_candidate(
    *,
    media_root: Path,
    floorplan: ProjectFloorplan,
    supplement: ProjectFloorplanMobileSupplement | None,
    kind: str | None,
    sort_order: int | None,
) -> PurePosixPath | None:
    normalized_kind = _normalize_string(kind)
    if normalized_kind is None:
        return None
    floorplan_key = (
        _normalize_string(floorplan.source_hxid)
        or _normalize_string(getattr(supplement, "source_hxid", None))
    )
    if floorplan_key is None:
        return None
    return _find_fang_mobile_candidate(
        media_root=media_root,
        project_id=floorplan.project_id,
        floorplan_key=floorplan_key,
        kind=normalized_kind,
        sort_order=sort_order,
    )


def _repair_image_item(
    image_item: dict[str, Any],
    *,
    media_root: Path,
    floorplan: ProjectFloorplan,
    supplement: ProjectFloorplanMobileSupplement | None,
) -> bool:
    kind = _normalize_string(image_item.get("kind"))
    if kind is None:
        return False

    media_relative_path = _normalize_string(image_item.get("media_relative_path"))
    if _is_local_edit_media_path(media_relative_path):
        return False
    if media_relative_path is not None and _media_reference_exists(media_root, media_relative_path):
        return False

    candidate = _select_repair_candidate(
        media_root=media_root,
        floorplan=floorplan,
        supplement=supplement,
        kind=kind,
        sort_order=_normalize_int(image_item.get("sort_order")),
    )
    if candidate is None:
        return False

    image_item["media_relative_path"] = candidate.as_posix()
    image_item["media_file_name"] = candidate.name
    image_item["media_url"] = _build_local_media_url(candidate)
    return True


def _repair_mobile_supplement_images(
    *,
    media_root: Path,
    floorplan: ProjectFloorplan,
    supplement: ProjectFloorplanMobileSupplement,
) -> int:
    try:
        image_items = json.loads(supplement.image_items_json or "[]")
    except json.JSONDecodeError:
        return 0
    if not isinstance(image_items, list):
        return 0

    repair_count = 0
    for image_item in image_items:
        if not isinstance(image_item, dict):
            continue
        if _repair_image_item(
            image_item,
            media_root=media_root,
            floorplan=floorplan,
            supplement=supplement,
        ):
            repair_count += 1

    if repair_count:
        supplement.image_items_json = json.dumps(image_items, ensure_ascii=False)
    return repair_count


def _repair_floorplan_images(
    *,
    session: Session,
    media_root: Path,
    floorplan: ProjectFloorplan,
    supplement: ProjectFloorplanMobileSupplement | None,
) -> int:
    repair_count = 0
    images = list(
        session.scalars(
            select(ProjectFloorplanImage).where(
                ProjectFloorplanImage.floorplan_id == floorplan.floorplan_id
            )
        ).all()
    )
    for image in images:
        media_relative_path = _normalize_string(image.media_relative_path)
        if _is_local_edit_media_path(media_relative_path):
            continue
        if media_relative_path is not None and _media_reference_exists(
            media_root,
            media_relative_path,
        ):
            continue

        candidate = _select_repair_candidate(
            media_root=media_root,
            floorplan=floorplan,
            supplement=supplement,
            kind=image.kind,
            sort_order=_normalize_int(image.sort_order),
        )
        if candidate is None:
            continue

        image.media_relative_path = candidate.as_posix()
        image.media_file_name = candidate.name
        image.media_url = _build_local_media_url(candidate)
        repair_count += 1
    return repair_count


def repair_floorplan_media_references(
    session_factory: sessionmaker[Session],
    *,
    media_root: Path,
) -> int:
    if not media_root.exists():
        return 0

    repair_count = 0
    with session_factory.begin() as session:
        floorplans = list(session.scalars(select(ProjectFloorplan)).all())
        for floorplan in floorplans:
            supplement = session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
            if supplement is not None:
                repair_count += _repair_mobile_supplement_images(
                    media_root=media_root,
                    floorplan=floorplan,
                    supplement=supplement,
                )
            repair_count += _repair_floorplan_images(
                session=session,
                media_root=media_root,
                floorplan=floorplan,
                supplement=supplement,
            )
    return repair_count
