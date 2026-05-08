#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import build_project_boundary_reference as boundary_ref  # noqa: E402
import audit_first_wave_project_boundaries as boundary_audit  # noqa: E402


DEFAULT_PROJECTS_PATH = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "tianjin-first-wave-fang-projects.json"
)
DEFAULT_BOUNDARY_JSON_PATH = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "tianjin-first-wave-fang-project-boundaries.json"
)
DEFAULT_OUTPUT_ROOT = REPO_ROOT / "pipeline" / "artifacts" / "project_boundary_collection"
DEFAULT_CDP_URL = "http://127.0.0.1:9222"
DEFAULT_DISTRICT_BOUNDARIES_PATH = (
    REPO_ROOT / "visualization" / "frontend" / "src" / "data" / "tianjinUrbanDistrictBoundaries.json"
)
DEFAULT_CITY_BBOX_PADDING_DEG = 0.02
BENIGN_SUFFIX_PATTERNS = (
    r"[\(（]建设中[\)）]$",
    r"建设中$",
)
SALES_CENTER_SUFFIX_PATTERNS = (
    r"营销体验中心$",
    r"营销中心$",
    r"接待中心$",
    r"售楼处$",
    r"展示中心$",
    r"城市展厅$",
    r"展厅$",
)
QUERY_MODE_STANDARD = "standard"
QUERY_MODE_ALIAS_FIRST = "alias-first"
QUERY_MODE_ALIAS_ONLY = "alias-only"
VALID_QUERY_MODES = {
    QUERY_MODE_STANDARD,
    QUERY_MODE_ALIAS_FIRST,
    QUERY_MODE_ALIAS_ONLY,
}
HAN_VARIANT_TRANSLATION = str.maketrans({
    "蘭": "兰",
    "雲": "云",
    "峯": "峰",
    "錦": "锦",
    "龍": "龙",
    "悅": "悦",
    "華": "华",
    "璽": "玺",
    "國": "国",
    "潤": "润",
    "灣": "湾",
    "滙": "汇",
    "臺": "台",
    "園": "园",
    "廣": "广",
    "萬": "万",
    "東": "东",
    "號": "号",
    "門": "门",
    "鈺": "钰",
})
MANUAL_QUERY_ALIAS_OVERRIDES: dict[str, list[str]] = {
    "fang-1110122241": ["育杰北苑(崇德园三期)"],
}
MAX_PROJECT_BOUNDARY_DISTANCE_METERS = 3000.0


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_id_now() -> str:
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def slugify(value: str) -> str:
    text = re.sub(r"\s+", "-", value.strip())
    text = re.sub(r"[^\w\-\u4e00-\u9fff]+", "-", text, flags=re.UNICODE)
    text = re.sub(r"-+", "-", text).strip("-")
    return text or "project"


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    lowered = value.translate(HAN_VARIANT_TRANSLATION).casefold()
    return re.sub(r"[\s·•．・\-—_()（）\[\]【】,.，、:：/\\\\]", "", lowered)


def clean_poi_name(value: str | None) -> str:
    if not value:
        return ""
    cleaned = value.strip()
    for pattern in BENIGN_SUFFIX_PATTERNS:
        cleaned = re.sub(pattern, "", cleaned)
    return cleaned.strip()


def clean_project_core_name(value: str | None) -> str:
    cleaned = clean_poi_name(value)
    for pattern in SALES_CENTER_SUFFIX_PATTERNS:
        cleaned = re.sub(pattern, "", cleaned)
    return cleaned.strip()


def is_primary_amap_poi_info_url(url: str | None) -> bool:
    return isinstance(url, str) and "/service/poiInfo?" in url


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def to_repo_relative_or_absolute(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def build_query_candidates(project: dict[str, Any]) -> list[str]:
    return build_query_candidates_with_mode(project, QUERY_MODE_STANDARD)


def build_primary_query_candidates(project: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()
    for key in ("display_name", "marketing_name"):
        raw_value = project.get(key)
        if not isinstance(raw_value, str):
            continue
        value = raw_value.strip()
        if not value:
            continue
        normalized = normalize_text(value)
        if normalized in seen:
            continue
        seen.add(normalized)
        candidates.append(value)
    return candidates


def build_alias_query_candidates(project: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()
    raw_aliases = project.get("fang_alias")
    if isinstance(raw_aliases, str):
        for raw_alias in re.split(r"[,，;；\n]+", raw_aliases):
            value = raw_alias.strip()
            if not value:
                continue
            normalized = normalize_text(value)
            if normalized in seen:
                continue
            seen.add(normalized)
            candidates.append(value)
    project_id = project.get("project_id")
    if isinstance(project_id, str):
        for raw_alias in MANUAL_QUERY_ALIAS_OVERRIDES.get(project_id, []):
            value = raw_alias.strip()
            if not value:
                continue
            normalized = normalize_text(value)
            if normalized in seen:
                continue
            seen.add(normalized)
            candidates.append(value)
    return candidates


def build_query_candidates_with_mode(project: dict[str, Any], query_mode: str) -> list[str]:
    if query_mode not in VALID_QUERY_MODES:
        raise ValueError(f"unsupported query mode: {query_mode}")

    candidates: list[str] = []
    seen: set[str] = set()

    source_lists: list[list[str]]
    primary_candidates = build_primary_query_candidates(project)
    alias_candidates = build_alias_query_candidates(project)
    if query_mode == QUERY_MODE_STANDARD:
        source_lists = [primary_candidates, alias_candidates]
    elif query_mode == QUERY_MODE_ALIAS_FIRST:
        source_lists = [alias_candidates, primary_candidates]
    else:
        source_lists = [alias_candidates]

    for source_list in source_lists:
        for value in source_list:
            normalized = normalize_text(value)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            candidates.append(value)
    return candidates


def merge_query_candidates(
    project: dict[str, Any],
    manifest_item: dict[str, Any],
    *,
    query_mode: str = QUERY_MODE_STANDARD,
) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    legacy_blocked_values = {
        project.get("address"),
        project.get("development_name"),
    }

    for source_list in (
        build_query_candidates_with_mode(project, query_mode),
        manifest_item.get("query_candidates") if isinstance(manifest_item.get("query_candidates"), list) else [],
    ):
        for raw_value in source_list:
            if not isinstance(raw_value, str):
                continue
            value = raw_value.strip()
            if not value:
                continue
            if value in legacy_blocked_values:
                continue
            normalized = normalize_text(value)
            if normalized in seen:
                continue
            seen.add(normalized)
            merged.append(value)
    return merged


def can_retry_with_next_query(attempt: dict[str, Any]) -> bool:
    if attempt.get("classification") != "ambiguous":
        return False
    if attempt.get("boundary_present"):
        return False
    note = attempt.get("note")
    return note in {
        "baidu-results-present-without-confident-match",
        "amap-results-present-without-confident-match",
        "amap-result-close-but-not-exact",
    }


def is_land_parcel_project(project: dict[str, Any]) -> bool:
    return project.get("sale_status") == "地块"


def _project_gcj02_coordinate(project: dict[str, Any]) -> tuple[float, float] | None:
    lng = project.get("longitude_gcj02")
    lat = project.get("latitude_gcj02")
    if not isinstance(lng, (int, float)) or not isinstance(lat, (int, float)):
        return None
    return float(lng), float(lat)


def _haversine_distance_m(
    lng1: float,
    lat1: float,
    lng2: float,
    lat2: float,
) -> float:
    radius_m = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lng = math.radians(lng2 - lng1)
    haversine = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lng / 2.0) ** 2
    )
    return 2.0 * radius_m * math.asin(math.sqrt(haversine))


def distance_project_coordinate_to_record_bbox(
    project: dict[str, Any],
    record: dict[str, Any],
) -> float | None:
    project_coordinate = _project_gcj02_coordinate(project)
    if project_coordinate is None:
        return None

    bbox = record.get("geometry_gcj02", {}).get("bbox", {})
    if not isinstance(bbox, dict):
        return None
    min_lng = bbox.get("min_lng")
    max_lng = bbox.get("max_lng")
    min_lat = bbox.get("min_lat")
    max_lat = bbox.get("max_lat")
    if not all(isinstance(value, (int, float)) for value in (min_lng, max_lng, min_lat, max_lat)):
        return None

    project_lng, project_lat = project_coordinate
    clamped_lng = min(max(project_lng, float(min_lng)), float(max_lng))
    clamped_lat = min(max(project_lat, float(min_lat)), float(max_lat))
    return _haversine_distance_m(project_lng, project_lat, clamped_lng, clamped_lat)


def validate_boundary_record_spatial_consistency(
    project: dict[str, Any],
    record: dict[str, Any],
) -> tuple[bool, float | None]:
    distance_m = distance_project_coordinate_to_record_bbox(project, record)
    if distance_m is None:
        return True, None
    return distance_m <= MAX_PROJECT_BOUNDARY_DISTANCE_METERS, distance_m


def validate_boundary_record_in_tianjin_bbox(
    record: dict[str, Any],
    tianjin_bbox: dict[str, float],
) -> bool:
    geometry_gcj02 = record.get("geometry_gcj02")
    if not isinstance(geometry_gcj02, dict):
        return False
    bbox = geometry_gcj02.get("bbox")
    if not isinstance(bbox, dict):
        points = boundary_audit.parse_point_list(geometry_gcj02.get("points"))
        if not points:
            return False
        bbox = boundary_audit.build_bbox_from_points(points)
    required_keys = ("min_lng", "max_lng", "min_lat", "max_lat")
    if not all(isinstance(bbox.get(key), (int, float)) for key in required_keys):
        return False
    return boundary_audit.bbox_within_bbox(bbox, tianjin_bbox)


def note_spatial_mismatch(attempt: dict[str, Any], distance_m: float | None) -> None:
    attempt["classification"] = "ambiguous"
    attempt["note"] = "rejected-spatial-mismatch"
    if distance_m is not None:
        attempt["spatial_mismatch_distance_m"] = round(distance_m, 1)


def note_tianjin_bbox_mismatch(attempt: dict[str, Any]) -> None:
    attempt["classification"] = "ambiguous"
    attempt["note"] = "rejected-outside-tianjin-bbox"


def note_boundary_build_failure(attempt: dict[str, Any], error: Exception) -> None:
    attempt["classification"] = "ambiguous"
    attempt["note"] = "rejected-boundary-build-failed"
    attempt["boundary_build_error"] = str(error)


def try_accept_ambiguous_boundary_via_project_coordinate(
    *,
    project: dict[str, Any],
    source: str,
    query: str,
    attempt: dict[str, Any],
    tianjin_bbox: dict[str, float],
) -> dict[str, Any] | None:
    if attempt.get("classification") != "ambiguous":
        return None
    if not attempt.get("boundary_present"):
        return None
    matched_name = attempt.get("matched_name")
    if not isinstance(matched_name, str) or not matched_name.strip():
        return None

    project_variants = build_query_candidates(project)
    core_status, _ = classify_match(clean_project_core_name(matched_name), project_variants)
    if core_status != "exact":
        return None

    artifact_dir_value = attempt.get("artifact_dir")
    if not isinstance(artifact_dir_value, str) or not artifact_dir_value:
        return None
    artifact_dir = Path(artifact_dir_value)
    if not artifact_dir.is_absolute():
        artifact_dir = REPO_ROOT / artifact_dir
    if not artifact_dir.exists():
        return None

    lng = project.get("longitude_gcj02")
    lat = project.get("latitude_gcj02")
    if not isinstance(lng, (int, float)) or not isinstance(lat, (int, float)):
        return None

    record, error = try_build_boundary_record(project, source, query, artifact_dir)
    if record is None:
        return None
    if not validate_boundary_record_in_tianjin_bbox(record, tianjin_bbox):
        return None
    bbox = record.get("geometry_gcj02", {}).get("bbox", {})
    if not isinstance(bbox, dict):
        return None
    min_lng = bbox.get("min_lng")
    max_lng = bbox.get("max_lng")
    min_lat = bbox.get("min_lat")
    max_lat = bbox.get("max_lat")
    if not all(isinstance(value, (int, float)) for value in (min_lng, max_lng, min_lat, max_lat)):
        return None
    if not (min_lng <= float(lng) <= max_lng and min_lat <= float(lat) <= max_lat):
        return None

    notes = record.setdefault("notes", [])
    if isinstance(notes, list):
        notes.append("accepted-via-project-coordinate-bbox")
    record["confidence"] = "medium"
    return record


def mark_manual_review(
    item: dict[str, Any],
    *,
    reason: str,
) -> tuple[str, None]:
    item["selected_source"] = None
    item["boundary_record_merged"] = False
    item["manual_review_reason"] = reason
    return "manual_review", None


def load_projects(projects_path: Path) -> list[dict[str, Any]]:
    payload = load_json(projects_path)
    if not isinstance(payload, list):
        raise ValueError("projects input must be a JSON list")
    return [item for item in payload if isinstance(item, dict)]


def load_existing_boundary_ids(boundary_json_path: Path) -> set[str]:
    if not boundary_json_path.exists():
        return set()
    payload = load_json(boundary_json_path)
    if not isinstance(payload, list):
        raise ValueError("boundary companion dataset must be a JSON list")
    result: set[str] = set()
    for item in payload:
        if not isinstance(item, dict):
            continue
        project_id = item.get("project_id")
        if isinstance(project_id, str) and project_id:
            result.add(project_id)
    return result


def classify_match(
    matched_name: str | None,
    project_variants: list[str],
) -> tuple[str, str | None]:
    if not matched_name:
        return "none", None

    normalized_name = normalize_text(clean_poi_name(matched_name))
    if not normalized_name:
        return "none", None

    normalized_variants = [normalize_text(value) for value in project_variants if value]
    for variant in normalized_variants:
        if normalized_name == variant:
            return "exact", matched_name
    for variant in normalized_variants:
        if normalized_name in variant or variant in normalized_name:
            return "close", matched_name
    return "none", matched_name


def parse_amap_poi_best_name(project_variants: list[str], artifact_dir: Path) -> str | None:
    normalized_variants = [normalize_text(value) for value in project_variants if value]
    best_name: str | None = None
    best_score = 99

    for meta_path in sorted(artifact_dir.glob("[0-9][0-9][0-9].json")):
        metadata = load_json(meta_path)
        if not isinstance(metadata, dict):
            continue
        url = metadata.get("url")
        if not is_primary_amap_poi_info_url(url):
            continue
        body_path = meta_path.with_suffix(".txt")
        if not body_path.exists():
            continue
        try:
            body = load_json(body_path)
        except json.JSONDecodeError:
            continue
        poi_list = body.get("data", {}).get("poi_list", [])
        if not isinstance(poi_list, list):
            continue

        for poi in poi_list:
            if not isinstance(poi, dict):
                continue
            name = poi.get("name") or poi.get("disp_name")
            if not isinstance(name, str) or not name.strip():
                continue
            normalized_name = normalize_text(clean_poi_name(name))
            if not normalized_name:
                continue

            score = 4
            for variant in normalized_variants:
                if normalized_name == variant:
                    score = 0
                    break
                if normalized_name in variant or variant in normalized_name:
                    score = min(score, 1)

            domain_list = poi.get("domain_list")
            has_aoi = False
            if isinstance(domain_list, list):
                for domain_item in domain_list:
                    if (
                        isinstance(domain_item, dict)
                        and domain_item.get("name") == "aoi"
                        and isinstance(domain_item.get("value"), str)
                        and domain_item.get("value")
                    ):
                        has_aoi = True
                        break
            if has_aoi:
                score = max(0, score - 1)

            if score < best_score:
                best_score = score
                best_name = name

    return best_name


def has_baidu_boundary(artifact_dir: Path) -> bool:
    candidate_path = artifact_dir / "boundary_innerPoints_candidate.json"
    return candidate_path.exists()


def has_amap_boundary(artifact_dir: Path) -> bool:
    if (artifact_dir / "boundary_overlay_candidate.json").exists():
        return True
    for meta_path in sorted(artifact_dir.glob("[0-9][0-9][0-9].json")):
        metadata = load_json(meta_path)
        if not isinstance(metadata, dict):
            continue
        url = metadata.get("url")
        if not is_primary_amap_poi_info_url(url):
            continue
        body_path = meta_path.with_suffix(".txt")
        if not body_path.exists():
            continue
        try:
            body = load_json(body_path)
        except json.JSONDecodeError:
            continue
        for poi in body.get("data", {}).get("poi_list", []):
            if not isinstance(poi, dict):
                continue
            for domain_item in poi.get("domain_list", []):
                if (
                    isinstance(domain_item, dict)
                    and domain_item.get("name") == "aoi"
                    and isinstance(domain_item.get("value"), str)
                    and domain_item.get("value")
                ):
                    return True
    return False


def read_probe_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    payload = load_json(path)
    return payload if isinstance(payload, dict) else {}


def run_probe_command(command: list[str], log_path: Path) -> tuple[int, bool]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    captcha_blocked = False
    captcha_wait_count = 0
    with log_path.open("w", encoding="utf-8") as log_handle:
        process = subprocess.Popen(
            command,
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="")
            log_handle.write(line)
            log_handle.flush()
            if "CAPTCHA_WAIT" in line:
                captcha_wait_count += 1
                if captcha_wait_count >= 3:
                    captcha_blocked = True
                    process.terminate()
                    break
        if captcha_blocked:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        else:
            process.wait()
    return process.returncode or 0, captcha_blocked


def classify_baidu_attempt(project: dict[str, Any], query: str, artifact_dir: Path) -> dict[str, Any]:
    page = read_probe_json(artifact_dir / "page.json")
    page_candidates = read_probe_json(artifact_dir / "page_candidates.json")
    click_result = read_probe_json(artifact_dir / "click_result.json")
    project_variants = build_query_candidates(project)
    matched_name = (
        click_result.get("title")
        or page_candidates.get("firstResultTitle")
        or page.get("title")
    )
    match_status, matched_name = classify_match(
        matched_name if isinstance(matched_name, str) else None,
        project_variants,
    )
    boundary_present = has_baidu_boundary(artifact_dir)
    result_cards = page_candidates.get("resultCards")
    result_count = page.get("resultCount")

    classification = "missing"
    note = None
    if match_status == "exact":
        classification = "success" if boundary_present else "missing"
    elif match_status == "close":
        classification = "ambiguous"
        note = "baidu-result-close-but-not-exact"
    elif boundary_present:
        classification = "ambiguous"
        note = "baidu-boundary-found-without-confident-match"
    elif result_cards or (isinstance(result_count, int) and result_count > 0):
        classification = "ambiguous"
        note = "baidu-results-present-without-confident-match"

    return {
        "source": "baidu",
        "query": query,
        "classification": classification,
        "matched_name": matched_name,
        "match_status": match_status,
        "boundary_present": boundary_present,
        "note": note,
    }


def classify_amap_attempt(project: dict[str, Any], query: str, artifact_dir: Path) -> dict[str, Any]:
    click_result = read_probe_json(artifact_dir / "click_result.json")
    page_candidates = read_probe_json(artifact_dir / "page_candidates.json")
    project_variants = build_query_candidates(project)
    matched_name = parse_amap_poi_best_name(project_variants, artifact_dir)
    if not matched_name:
        matched_name = click_result.get("text") if isinstance(click_result.get("text"), str) else None

    match_status, matched_name = classify_match(
        matched_name if isinstance(matched_name, str) else None,
        project_variants,
    )
    boundary_present = has_amap_boundary(artifact_dir)
    result_cards = page_candidates.get("resultCards")
    click_text = click_result.get("text")

    classification = "missing"
    note = None
    if match_status == "exact":
        classification = "success" if boundary_present else "missing"
    elif match_status == "close":
        classification = "ambiguous"
        note = "amap-result-close-but-not-exact"
    elif boundary_present:
        classification = "ambiguous"
        note = "amap-boundary-found-without-confident-match"
    elif result_cards or click_text:
        classification = "ambiguous"
        note = "amap-results-present-without-confident-match"

    return {
        "source": "amap",
        "query": query,
        "classification": classification,
        "matched_name": matched_name,
        "match_status": match_status,
        "boundary_present": boundary_present,
        "note": note,
    }


def merge_boundary_record(boundary_json_path: Path, record: dict[str, Any]) -> None:
    records = []
    if boundary_json_path.exists():
        payload = load_json(boundary_json_path)
        if isinstance(payload, list):
            records = [item for item in payload if isinstance(item, dict)]

    updated = []
    replaced = False
    for item in records:
        if item.get("project_id") == record.get("project_id"):
            updated.append(record)
            replaced = True
        else:
            updated.append(item)
    if not replaced:
        updated.append(record)
    updated.sort(key=lambda item: ((item.get("district") or ""), (item.get("display_name") or "")))
    write_json(boundary_json_path, updated)


def save_manifest(path: Path, manifest: dict[str, Any]) -> None:
    write_json(path, manifest)


def create_run_manifest(
    *,
    run_id: str,
    projects: list[dict[str, Any]],
    boundary_ids: set[str],
    boundary_json_path: Path,
    projects_path: Path,
    output_root: Path,
    cdp_url: str,
    sleep_between_seconds: int,
    cooldown_every: int,
    cooldown_seconds: int,
    query_mode: str,
    accepted_records_json_path: Path,
    ignore_existing_boundaries: bool,
    district_boundaries_path: Path,
    city_bbox_padding_deg: float,
) -> dict[str, Any]:
    items = []
    for project in projects:
        project_id = project.get("project_id")
        if not isinstance(project_id, str):
            continue
        query_candidates = build_query_candidates_with_mode(project, query_mode)
        if is_land_parcel_project(project):
            status = "skipped_land_parcel"
        elif query_mode == QUERY_MODE_ALIAS_ONLY and not query_candidates:
            status = "skipped_no_alias_query"
        else:
            status = "skipped_existing" if project_id in boundary_ids else "pending"
        items.append(
            {
                "project_id": project_id,
                "display_name": project.get("display_name"),
                "district": project.get("district"),
                "query_candidates": query_candidates,
                "status": status,
                "attempts": [],
                "selected_source": None,
                "boundary_record_merged": status == "skipped_existing",
            }
        )

    return {
        "run_id": run_id,
        "started_at": iso_now(),
        "stopped_at": None,
        "stop_reason": None,
        "projects_path": str(projects_path),
        "boundary_json_path": str(boundary_json_path),
        "accepted_records_json_path": str(accepted_records_json_path),
        "output_root": str(output_root),
        "cdp_url": cdp_url,
        "settings": {
            "sleep_between_seconds": sleep_between_seconds,
            "cooldown_every": cooldown_every,
            "cooldown_seconds": cooldown_seconds,
            "query_mode": query_mode,
            "ignore_existing_boundaries": ignore_existing_boundaries,
            "writes_formal_boundary_dataset": accepted_records_json_path == boundary_json_path,
            "district_boundaries_path": str(district_boundaries_path),
            "city_bbox_padding_deg": city_bbox_padding_deg,
        },
        "items": items,
    }


def select_pending_items(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item
        for item in manifest.get("items", [])
        if item.get("status") in {"pending", "probe_error", "captcha_blocked"}
    ]


def build_boundary_record(project: dict[str, Any], source: str, query: str, artifact_dir: Path) -> dict[str, Any]:
    captured_at = datetime.now(timezone.utc).date().isoformat()
    if source == "baidu":
        return boundary_ref._build_record_from_baidu(project, query, artifact_dir, captured_at)
    if source == "amap":
        return boundary_ref._build_record_from_amap(project, query, artifact_dir, captured_at)
    raise ValueError(f"unsupported boundary source: {source}")


def try_build_boundary_record(
    project: dict[str, Any],
    source: str,
    query: str,
    artifact_dir: Path,
) -> tuple[dict[str, Any] | None, Exception | None]:
    try:
        return build_boundary_record(project, source, query, artifact_dir), None
    except Exception as error:
        return None, error


def recover_success_from_existing_artifacts(
    *,
    project: dict[str, Any],
    item: dict[str, Any],
    project_output_dir: Path,
    accepted_records_json_path: Path,
    tianjin_bbox: dict[str, float],
) -> tuple[str | None, dict[str, Any] | None]:
    query_candidates = item.get("query_candidates") or build_query_candidates(project)
    for source in ("baidu", "amap"):
        source_output_root = project_output_dir / source
        if not source_output_root.exists():
            continue
        artifact_dirs = sorted(
            (child for child in source_output_root.iterdir() if child.is_dir()),
            reverse=True,
        )
        for artifact_dir in artifact_dirs:
            for query in query_candidates:
                if source == "baidu":
                    attempt = classify_baidu_attempt(project, query, artifact_dir)
                else:
                    attempt = classify_amap_attempt(project, query, artifact_dir)

                if attempt["classification"] != "success":
                    continue

                record, error = try_build_boundary_record(project, source, query, artifact_dir)
                if record is None:
                    continue
                if not validate_boundary_record_in_tianjin_bbox(record, tianjin_bbox):
                    continue
                is_valid, distance_m = validate_boundary_record_spatial_consistency(project, record)
                if not is_valid:
                    continue
                merge_boundary_record(accepted_records_json_path, record)
                item.setdefault("attempts", []).append(
                    {
                        "source": source,
                        "query": query,
                        "started_at": iso_now(),
                        "finished_at": iso_now(),
                        "exit_code": 0,
                        "captcha_detected": False,
                        "artifact_dir": to_repo_relative_or_absolute(artifact_dir),
                        "classification": "success",
                        "matched_name": attempt.get("matched_name"),
                        "match_status": attempt.get("match_status"),
                        "boundary_present": attempt.get("boundary_present"),
                        "note": "recovered-from-existing-artifact"
                        if distance_m is None
                        else f"recovered-from-existing-artifact distance={round(distance_m, 1)}m",
                    }
                )
                item["selected_source"] = source
                item["boundary_record_merged"] = True
                print(
                    "PROJECT_RECOVERED",
                    project.get("project_id"),
                    source,
                    to_repo_relative_or_absolute(artifact_dir),
                    flush=True,
                )
                return "success", record

    return None, None


def sleep_with_log(seconds: int, reason: str) -> None:
    if seconds <= 0:
        return
    print(f"THROTTLE_SLEEP {seconds}s {reason}", flush=True)
    time.sleep(seconds)


def run_single_source_attempt(
    *,
    project: dict[str, Any],
    query: str,
    source: str,
    project_output_dir: Path,
    cdp_url: str,
) -> dict[str, Any]:
    source_output_root = project_output_dir / source
    if source == "baidu":
        command = [
            "node",
            "pipeline/scripts/baidu_boundary_cdp_probe.mjs",
            "--query",
            query,
            "--output-dir",
            str(source_output_root),
            "--cdp-url",
            cdp_url,
            "--auto-close",
        ]
    elif source == "amap":
        command = [
            "node",
            "pipeline/scripts/amap_boundary_cdp_probe.mjs",
            "--query",
            query,
            "--output-dir",
            str(source_output_root),
            "--cdp-url",
            cdp_url,
            "--auto-close",
        ]
    else:
        raise ValueError(f"unsupported source: {source}")

    log_path = project_output_dir / f"{source}.stdout.log"
    exit_code, captcha_detected = run_probe_command(command, log_path)

    artifact_dir = None
    if source_output_root.exists():
        children = sorted(child for child in source_output_root.iterdir() if child.is_dir())
        if children:
            artifact_dir = children[-1]

    result: dict[str, Any] = {
        "source": source,
        "query": query,
        "started_at": iso_now(),
        "finished_at": iso_now(),
        "exit_code": exit_code,
        "captcha_detected": captcha_detected,
        "artifact_dir": (
            to_repo_relative_or_absolute(artifact_dir)
            if artifact_dir is not None and artifact_dir.exists()
            else None
        ),
    }

    if captcha_detected:
        result["classification"] = "captcha_blocked"
        result["note"] = f"{source}-captcha-detected"
        return result

    if artifact_dir is None or not artifact_dir.exists():
        result["classification"] = "probe_error"
        result["note"] = f"{source}-artifact-dir-missing"
        return result

    if exit_code != 0 and not (artifact_dir / "page.json").exists():
        result["classification"] = "probe_error"
        result["note"] = f"{source}-probe-exit-{exit_code}"
        return result

    if source == "baidu":
        result.update(classify_baidu_attempt(project, query, artifact_dir))
    else:
        result.update(classify_amap_attempt(project, query, artifact_dir))
    return result


def process_project(
    *,
    project: dict[str, Any],
    item: dict[str, Any],
    project_output_dir: Path,
    cdp_url: str,
    accepted_records_json_path: Path,
    tianjin_bbox: dict[str, float],
    query_mode: str = QUERY_MODE_STANDARD,
) -> tuple[str, dict[str, Any] | None]:
    if is_land_parcel_project(project):
        item["selected_source"] = None
        item["boundary_record_merged"] = False
        item["skip_reason"] = "land-parcel-not-in-scope"
        return "skipped_land_parcel", None

    query_candidates = merge_query_candidates(project, item, query_mode=query_mode)
    item["query_candidates"] = query_candidates
    if query_mode == QUERY_MODE_ALIAS_ONLY and not query_candidates:
        item["selected_source"] = None
        item["boundary_record_merged"] = False
        item["skip_reason"] = "no-alias-query-candidate"
        return "skipped_no_alias_query", None
    recovered_status, recovered_record = recover_success_from_existing_artifacts(
        project=project,
        item=item,
        project_output_dir=project_output_dir,
        accepted_records_json_path=accepted_records_json_path,
        tianjin_bbox=tianjin_bbox,
    )
    if recovered_status is not None:
        return recovered_status, recovered_record

    last_retryable_ambiguous: str | None = None
    for query_index, query in enumerate(query_candidates):
        has_more_queries = query_index < len(query_candidates) - 1
        baidu_retryable = False
        spatial_mismatch_seen = False
        baidu_attempt = run_single_source_attempt(
            project=project,
            query=query,
            source="baidu",
            project_output_dir=project_output_dir,
            cdp_url=cdp_url,
        )
        item.setdefault("attempts", []).append(baidu_attempt)
        if baidu_attempt["classification"] == "success":
            artifact_dir = REPO_ROOT / baidu_attempt["artifact_dir"]
            record, error = try_build_boundary_record(project, "baidu", query, artifact_dir)
            if record is None:
                note_boundary_build_failure(baidu_attempt, error or RuntimeError("unknown boundary build failure"))
                spatial_mismatch_seen = True
            elif not validate_boundary_record_in_tianjin_bbox(record, tianjin_bbox):
                note_tianjin_bbox_mismatch(baidu_attempt)
                spatial_mismatch_seen = True
            else:
                is_valid, distance_m = validate_boundary_record_spatial_consistency(project, record)
                if is_valid:
                    merge_boundary_record(accepted_records_json_path, record)
                    item["selected_source"] = "baidu"
                    item["boundary_record_merged"] = True
                    return "success", record
                note_spatial_mismatch(baidu_attempt, distance_m)
                spatial_mismatch_seen = True
        if baidu_attempt["classification"] in {"captcha_blocked", "probe_error"}:
            return baidu_attempt["classification"], None
        if baidu_attempt["classification"] == "ambiguous":
            accepted_record = try_accept_ambiguous_boundary_via_project_coordinate(
                project=project,
                source="baidu",
                query=query,
                attempt=baidu_attempt,
                tianjin_bbox=tianjin_bbox,
            )
            if accepted_record is not None:
                merge_boundary_record(accepted_records_json_path, accepted_record)
                item["selected_source"] = "baidu"
                item["boundary_record_merged"] = True
                baidu_attempt["classification"] = "success"
                baidu_attempt["note"] = "accepted-via-project-coordinate-bbox"
                return "success", accepted_record
            baidu_retryable = can_retry_with_next_query(baidu_attempt)
            if baidu_retryable:
                last_retryable_ambiguous = "ambiguous"

        amap_attempt = run_single_source_attempt(
            project=project,
            query=query,
            source="amap",
            project_output_dir=project_output_dir,
            cdp_url=cdp_url,
        )
        item.setdefault("attempts", []).append(amap_attempt)
        if amap_attempt["classification"] == "success":
            artifact_dir = REPO_ROOT / amap_attempt["artifact_dir"]
            record, error = try_build_boundary_record(project, "amap", query, artifact_dir)
            if record is None:
                note_boundary_build_failure(amap_attempt, error or RuntimeError("unknown boundary build failure"))
                spatial_mismatch_seen = True
            elif not validate_boundary_record_in_tianjin_bbox(record, tianjin_bbox):
                note_tianjin_bbox_mismatch(amap_attempt)
                spatial_mismatch_seen = True
            else:
                is_valid, distance_m = validate_boundary_record_spatial_consistency(project, record)
                if is_valid:
                    merge_boundary_record(accepted_records_json_path, record)
                    item["selected_source"] = "amap"
                    item["boundary_record_merged"] = True
                    return "success", record
                note_spatial_mismatch(amap_attempt, distance_m)
                spatial_mismatch_seen = True
        if amap_attempt["classification"] in {"captcha_blocked", "probe_error"}:
            return amap_attempt["classification"], None
        if amap_attempt["classification"] == "ambiguous":
            accepted_record = try_accept_ambiguous_boundary_via_project_coordinate(
                project=project,
                source="amap",
                query=query,
                attempt=amap_attempt,
                tianjin_bbox=tianjin_bbox,
            )
            if accepted_record is not None:
                merge_boundary_record(accepted_records_json_path, accepted_record)
                item["selected_source"] = "amap"
                item["boundary_record_merged"] = True
                amap_attempt["classification"] = "success"
                amap_attempt["note"] = "accepted-via-project-coordinate-bbox"
                return "success", accepted_record
            if can_retry_with_next_query(amap_attempt) and has_more_queries:
                last_retryable_ambiguous = "ambiguous"
                continue
            if baidu_retryable and has_more_queries:
                continue
            if spatial_mismatch_seen and has_more_queries:
                continue
            if spatial_mismatch_seen:
                return mark_manual_review(
                    item,
                    reason=f"queries-exhausted-after-spatial-mismatch:{query}",
                )
            return mark_manual_review(
                item,
                reason=f"unresolved-amap-ambiguity:{query}",
            )
        if baidu_attempt["classification"] == "ambiguous":
            if baidu_retryable and has_more_queries:
                continue
            if spatial_mismatch_seen and has_more_queries:
                continue
            if spatial_mismatch_seen:
                return mark_manual_review(
                    item,
                    reason=f"queries-exhausted-after-spatial-mismatch:{query}",
                )
            return mark_manual_review(
                item,
                reason=f"unresolved-baidu-ambiguity:{query}",
            )

    if last_retryable_ambiguous is not None:
        return mark_manual_review(
            item,
            reason="queries-exhausted-after-retryable-ambiguity",
        )
    return "missing", None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect first-wave project boundaries serially with low-frequency throttling."
    )
    parser.add_argument("--projects-path", default=str(DEFAULT_PROJECTS_PATH))
    parser.add_argument("--boundary-json-path", default=str(DEFAULT_BOUNDARY_JSON_PATH))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    parser.add_argument("--district-boundaries-path", default=str(DEFAULT_DISTRICT_BOUNDARIES_PATH))
    parser.add_argument("--city-bbox-padding-deg", type=float, default=DEFAULT_CITY_BBOX_PADDING_DEG)
    parser.add_argument("--sleep-between-seconds", type=int, default=15)
    parser.add_argument("--cooldown-every", type=int, default=5)
    parser.add_argument("--cooldown-seconds", type=int, default=30)
    parser.add_argument(
        "--query-mode",
        choices=sorted(VALID_QUERY_MODES),
        default=QUERY_MODE_STANDARD,
    )
    parser.add_argument("--accepted-records-json-path")
    parser.add_argument("--no-merge-boundary-json", action="store_true")
    parser.add_argument("--ignore-existing-boundaries", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--resume-manifest")
    parser.add_argument("--retry-ambiguous", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    projects_path = Path(args.projects_path).expanduser().resolve()
    boundary_json_path = Path(args.boundary_json_path).expanduser().resolve()
    output_root = Path(args.output_root).expanduser().resolve()
    district_boundaries_path = Path(args.district_boundaries_path).expanduser().resolve()

    if args.resume_manifest:
        manifest_path = Path(args.resume_manifest).expanduser().resolve()
        manifest = load_json(manifest_path)
        if not isinstance(manifest, dict):
            raise ValueError("resume manifest must be a JSON object")
        run_dir = manifest_path.parent
        settings = manifest.get("settings", {}) if isinstance(manifest.get("settings"), dict) else {}
        district_boundaries_path = Path(
            settings.get("district_boundaries_path", str(district_boundaries_path))
        ).expanduser().resolve()
        city_bbox_padding_deg = float(settings.get("city_bbox_padding_deg", args.city_bbox_padding_deg))
    else:
        projects = load_projects(projects_path)
        run_id = run_id_now()
        run_dir = output_root / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        city_bbox_padding_deg = float(args.city_bbox_padding_deg)
        accepted_records_json_path = (
            Path(args.accepted_records_json_path).expanduser().resolve()
            if args.accepted_records_json_path
            else (
                run_dir / "accepted_boundary_records.json"
                if args.no_merge_boundary_json
                else boundary_json_path
            )
        )
        existing_boundary_ids = (
            set()
            if args.ignore_existing_boundaries
            else load_existing_boundary_ids(boundary_json_path)
        )
        manifest = create_run_manifest(
            run_id=run_id,
            projects=projects,
            boundary_ids=existing_boundary_ids,
            boundary_json_path=boundary_json_path,
            projects_path=projects_path,
            output_root=run_dir,
            cdp_url=args.cdp_url,
            sleep_between_seconds=args.sleep_between_seconds,
            cooldown_every=args.cooldown_every,
            cooldown_seconds=args.cooldown_seconds,
            query_mode=args.query_mode,
            accepted_records_json_path=accepted_records_json_path,
            ignore_existing_boundaries=args.ignore_existing_boundaries,
            district_boundaries_path=district_boundaries_path,
            city_bbox_padding_deg=city_bbox_padding_deg,
        )
        manifest_path = run_dir / "run_manifest.json"
        save_manifest(manifest_path, manifest)

    tianjin_bbox = boundary_audit.expand_bbox(
        boundary_audit.load_tianjin_bbox(district_boundaries_path),
        city_bbox_padding_deg,
    )

    projects_by_id = {
        project["project_id"]: project
        for project in load_projects(Path(manifest["projects_path"]))
        if isinstance(project.get("project_id"), str)
    }

    pending_items = []
    for item in manifest.get("items", []):
        status = item.get("status")
        if status == "pending" or status == "probe_error" or status == "captcha_blocked":
            pending_items.append(item)
        elif args.retry_ambiguous and status == "ambiguous":
            pending_items.append(item)

    if args.limit and args.limit > 0:
        pending_items = pending_items[: args.limit]

    processed_in_session = 0
    for item in pending_items:
        project_id = item["project_id"]
        project = projects_by_id[project_id]
        display_name = item.get("display_name") or project.get("display_name") or project_id
        print(f"PROJECT_START {project_id} {display_name}", flush=True)
        project_output_dir = run_dir / "projects" / f"{project_id}_{slugify(str(display_name))}"
        project_output_dir.mkdir(parents=True, exist_ok=True)

        item["last_started_at"] = iso_now()
        status, _ = process_project(
            project=project,
            item=item,
            project_output_dir=project_output_dir,
            cdp_url=manifest.get("cdp_url") or args.cdp_url,
            accepted_records_json_path=Path(
                manifest.get("accepted_records_json_path") or manifest["boundary_json_path"]
            ),
            tianjin_bbox=tianjin_bbox,
            query_mode=manifest.get("settings", {}).get("query_mode", QUERY_MODE_STANDARD),
        )
        item["status"] = status
        item["last_finished_at"] = iso_now()
        save_manifest(manifest_path, manifest)
        print(f"PROJECT_DONE {project_id} status={status}", flush=True)

        if status in {"captcha_blocked", "ambiguous", "probe_error"}:
            manifest["stopped_at"] = iso_now()
            manifest["stop_reason"] = f"{status}:{project_id}"
            save_manifest(manifest_path, manifest)
            print(f"BATCH_STOP {manifest['stop_reason']}", flush=True)
            return 2

        processed_in_session += 1
        if status in {"success", "missing", "skipped_no_alias_query"} and processed_in_session < len(pending_items):
            if args.cooldown_every > 0 and processed_in_session % args.cooldown_every == 0:
                sleep_with_log(args.cooldown_seconds, "cooldown")
            else:
                sleep_with_log(args.sleep_between_seconds, "between-projects")

    manifest["stopped_at"] = iso_now()
    manifest["stop_reason"] = "completed"
    save_manifest(manifest_path, manifest)
    print("BATCH_COMPLETE", manifest_path, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
