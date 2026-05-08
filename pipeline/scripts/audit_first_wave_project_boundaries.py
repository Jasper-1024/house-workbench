#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECTS_PATH = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "tianjin-first-wave-fang-projects.json"
)
DEFAULT_BOUNDARIES_PATH = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "tianjin-first-wave-fang-project-boundaries.json"
)
DEFAULT_DISTRICT_BOUNDARIES_PATH = (
    REPO_ROOT / "app" / "frontend" / "src" / "data" / "tianjinUrbanDistrictBoundaries.json"
)
DEFAULT_OUTPUT_DIR = REPO_ROOT / "pipeline" / "artifacts" / "project_boundary_quality"
EARTH_RADIUS_M = 6371000.0


@dataclass(frozen=True)
class AuditThresholds:
    warn_distance_m: float = 50.0
    error_distance_m: float = 100.0
    city_bbox_padding_deg: float = 0.02


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def timestamp_id() -> str:
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n", encoding="utf-8")


def build_bbox_from_points(points: list[dict[str, float]]) -> dict[str, float]:
    lng_values = [point["lng"] for point in points]
    lat_values = [point["lat"] for point in points]
    return {
        "min_lng": min(lng_values),
        "max_lng": max(lng_values),
        "min_lat": min(lat_values),
        "max_lat": max(lat_values),
    }


def parse_point_list(raw_points: Any) -> list[dict[str, float]]:
    if not isinstance(raw_points, list):
        return []
    points: list[dict[str, float]] = []
    for raw_point in raw_points:
        if (
            isinstance(raw_point, dict)
            and isinstance(raw_point.get("lng"), (int, float))
            and isinstance(raw_point.get("lat"), (int, float))
        ):
            points.append({"lng": float(raw_point["lng"]), "lat": float(raw_point["lat"])})
    return points


def project_lookup_by_id(projects_path: Path) -> dict[str, dict[str, Any]]:
    payload = load_json(projects_path)
    if not isinstance(payload, list):
        raise ValueError("projects file must contain a JSON list")
    by_id: dict[str, dict[str, Any]] = {}
    for item in payload:
        if isinstance(item, dict) and isinstance(item.get("project_id"), str):
            by_id[item["project_id"]] = item
    return by_id


def iter_geojson_rings(geometry: dict[str, Any]) -> list[list[dict[str, float]]]:
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    rings: list[list[dict[str, float]]] = []
    if geometry_type == "Polygon" and isinstance(coordinates, list):
        polygons = [coordinates]
    elif geometry_type == "MultiPolygon" and isinstance(coordinates, list):
        polygons = coordinates
    else:
        return rings

    for polygon in polygons:
        if not isinstance(polygon, list):
            continue
        for ring in polygon:
            if not isinstance(ring, list):
                continue
            parsed_ring: list[dict[str, float]] = []
            for coordinate in ring:
                if (
                    isinstance(coordinate, list)
                    and len(coordinate) >= 2
                    and isinstance(coordinate[0], (int, float))
                    and isinstance(coordinate[1], (int, float))
                ):
                    parsed_ring.append({"lng": float(coordinate[0]), "lat": float(coordinate[1])})
            if parsed_ring:
                rings.append(parsed_ring)
    return rings


def load_tianjin_bbox(district_boundaries_path: Path) -> dict[str, float]:
    payload = load_json(district_boundaries_path)
    features = payload.get("features")
    if not isinstance(features, list):
        raise ValueError("district boundary file must contain GeoJSON features")
    points: list[dict[str, float]] = []
    for feature in features:
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            continue
        for ring in iter_geojson_rings(geometry):
            points.extend(ring)
    if not points:
        raise ValueError("district boundary file does not contain usable coordinates")
    return build_bbox_from_points(points)


def expand_bbox(bbox: dict[str, float], padding_deg: float) -> dict[str, float]:
    return {
        "min_lng": bbox["min_lng"] - padding_deg,
        "max_lng": bbox["max_lng"] + padding_deg,
        "min_lat": bbox["min_lat"] - padding_deg,
        "max_lat": bbox["max_lat"] + padding_deg,
    }


def bbox_within_bbox(inner: dict[str, float], outer: dict[str, float]) -> bool:
    return (
        inner["min_lng"] >= outer["min_lng"]
        and inner["max_lng"] <= outer["max_lng"]
        and inner["min_lat"] >= outer["min_lat"]
        and inner["max_lat"] <= outer["max_lat"]
    )


def lnglat_to_local_xy(lng: float, lat: float, *, origin_lng: float, origin_lat: float) -> tuple[float, float]:
    scale_x = math.cos(math.radians(origin_lat)) * 111320.0
    scale_y = 110540.0
    return ((lng - origin_lng) * scale_x, (lat - origin_lat) * scale_y)


def point_in_ring(point_lng: float, point_lat: float, ring: list[dict[str, float]]) -> bool:
    inside = False
    point_count = len(ring)
    if point_count < 3:
        return False
    for index in range(point_count):
        current = ring[index]
        previous = ring[index - 1]
        xi = current["lng"]
        yi = current["lat"]
        xj = previous["lng"]
        yj = previous["lat"]
        intersects = ((yi > point_lat) != (yj > point_lat)) and (
            point_lng < (xj - xi) * (point_lat - yi) / ((yj - yi) or 1e-12) + xi
        )
        if intersects:
            inside = not inside
    return inside


def point_in_polygon(point_lng: float, point_lat: float, ring: list[dict[str, float]]) -> bool:
    return point_in_ring(point_lng, point_lat, ring)


def distance_point_to_segment_m(
    point_lng: float,
    point_lat: float,
    start_lng: float,
    start_lat: float,
    end_lng: float,
    end_lat: float,
) -> float:
    px, py = lnglat_to_local_xy(point_lng, point_lat, origin_lng=point_lng, origin_lat=point_lat)
    ax, ay = lnglat_to_local_xy(start_lng, start_lat, origin_lng=point_lng, origin_lat=point_lat)
    bx, by = lnglat_to_local_xy(end_lng, end_lat, origin_lng=point_lng, origin_lat=point_lat)
    abx = bx - ax
    aby = by - ay
    ab_len_sq = abx * abx + aby * aby
    if ab_len_sq <= 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / ab_len_sq))
    closest_x = ax + t * abx
    closest_y = ay + t * aby
    return math.hypot(px - closest_x, py - closest_y)


def distance_point_to_ring_m(point_lng: float, point_lat: float, ring: list[dict[str, float]]) -> float:
    if len(ring) < 2:
        return math.inf
    min_distance = math.inf
    for index, start in enumerate(ring):
        end = ring[(index + 1) % len(ring)]
        min_distance = min(
            min_distance,
            distance_point_to_segment_m(
                point_lng,
                point_lat,
                start["lng"],
                start["lat"],
                end["lng"],
                end["lat"],
            ),
        )
    return min_distance


def classify_point_distance(
    point_lng: float,
    point_lat: float,
    ring: list[dict[str, float]],
    thresholds: AuditThresholds,
) -> tuple[str, float, bool]:
    if point_in_polygon(point_lng, point_lat, ring):
        return "inside", 0.0, True
    distance_m = distance_point_to_ring_m(point_lng, point_lat, ring)
    if distance_m <= thresholds.warn_distance_m:
        return "near", distance_m, False
    if distance_m <= thresholds.error_distance_m:
        return "warn", distance_m, False
    return "error", distance_m, False


def build_record_audit(
    record: dict[str, Any],
    project: dict[str, Any] | None,
    tianjin_bbox: dict[str, float],
    thresholds: AuditThresholds,
) -> dict[str, Any]:
    geometry_gcj02 = record.get("geometry_gcj02")
    points = parse_point_list(geometry_gcj02.get("points") if isinstance(geometry_gcj02, dict) else None)
    record_bbox = (
        geometry_gcj02.get("bbox") if isinstance(geometry_gcj02, dict) and isinstance(geometry_gcj02.get("bbox"), dict)
        else build_bbox_from_points(points)
    )
    in_tianjin_bbox = bbox_within_bbox(record_bbox, tianjin_bbox)

    point_lng = project.get("longitude_gcj02") if isinstance(project, dict) else None
    point_lat = project.get("latitude_gcj02") if isinstance(project, dict) else None

    point_status = "missing_project_point"
    point_distance_m: float | None = None
    point_in_polygon_value: bool | None = None
    if isinstance(point_lng, (int, float)) and isinstance(point_lat, (int, float)) and points:
        point_status, point_distance_m, point_in_polygon_value = classify_point_distance(
            float(point_lng),
            float(point_lat),
            points,
            thresholds,
        )

    return {
        "project_id": record.get("project_id"),
        "display_name": record.get("display_name"),
        "district": record.get("district"),
        "source": record.get("source"),
        "source_detail": record.get("source_detail"),
        "record_bbox_gcj02": record_bbox,
        "in_tianjin_bbox": in_tianjin_bbox,
        "project_point_gcj02": (
            {"lng": float(point_lng), "lat": float(point_lat)}
            if isinstance(point_lng, (int, float)) and isinstance(point_lat, (int, float))
            else None
        ),
        "point_in_polygon": point_in_polygon_value,
        "point_distance_to_boundary_m": (
            None if point_distance_m is None else round(point_distance_m, 3)
        ),
        "point_status": point_status,
        "source_artifact_path": record.get("source_artifact_path"),
    }


def summarize_audit(records: list[dict[str, Any]]) -> dict[str, Any]:
    point_status_counts: dict[str, int] = {}
    for item in records:
        key = str(item.get("point_status"))
        point_status_counts[key] = point_status_counts.get(key, 0) + 1

    city_box_failures = [item for item in records if not item.get("in_tianjin_bbox")]
    point_warn = [item for item in records if item.get("point_status") == "warn"]
    point_error = [item for item in records if item.get("point_status") == "error"]

    return {
        "record_count": len(records),
        "city_bbox_failure_count": len(city_box_failures),
        "point_status_counts": point_status_counts,
        "point_warn_count": len(point_warn),
        "point_error_count": len(point_error),
        "city_bbox_failures": city_box_failures,
        "point_warn_records": point_warn,
        "point_error_records": point_error,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit project boundary records against Tianjin bbox and project-point proximity."
    )
    parser.add_argument("--projects-path", default=str(DEFAULT_PROJECTS_PATH))
    parser.add_argument("--boundaries-path", default=str(DEFAULT_BOUNDARIES_PATH))
    parser.add_argument("--district-boundaries-path", default=str(DEFAULT_DISTRICT_BOUNDARIES_PATH))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--warn-distance-m", type=float, default=50.0)
    parser.add_argument("--error-distance-m", type=float, default=100.0)
    parser.add_argument("--city-bbox-padding-deg", type=float, default=0.02)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    projects_path = Path(args.projects_path).expanduser().resolve()
    boundaries_path = Path(args.boundaries_path).expanduser().resolve()
    district_boundaries_path = Path(args.district_boundaries_path).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    thresholds = AuditThresholds(
        warn_distance_m=float(args.warn_distance_m),
        error_distance_m=float(args.error_distance_m),
        city_bbox_padding_deg=float(args.city_bbox_padding_deg),
    )

    projects_by_id = project_lookup_by_id(projects_path)
    boundary_records = load_json(boundaries_path)
    if not isinstance(boundary_records, list):
        raise ValueError("boundary dataset must contain a JSON list")

    base_tianjin_bbox = load_tianjin_bbox(district_boundaries_path)
    tianjin_bbox = expand_bbox(base_tianjin_bbox, thresholds.city_bbox_padding_deg)
    audited_records = [
        build_record_audit(
            record=item,
            project=projects_by_id.get(item.get("project_id")) if isinstance(item, dict) else None,
            tianjin_bbox=tianjin_bbox,
            thresholds=thresholds,
        )
        for item in boundary_records
        if isinstance(item, dict)
    ]
    summary = summarize_audit(audited_records)
    report = {
        "generated_at": utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "projects_path": str(projects_path),
        "boundaries_path": str(boundaries_path),
        "district_boundaries_path": str(district_boundaries_path),
        "tianjin_bbox_gcj02_base": base_tianjin_bbox,
        "tianjin_bbox_gcj02": tianjin_bbox,
        "thresholds": {
            "warn_distance_m": thresholds.warn_distance_m,
            "error_distance_m": thresholds.error_distance_m,
            "city_bbox_padding_deg": thresholds.city_bbox_padding_deg,
        },
        "summary": summary,
        "records": audited_records,
    }

    output_path = output_dir / f"{timestamp_id()}-first-wave-boundary-audit.json"
    write_json(output_path, report)
    print(
        json.dumps(
            {
                "output_path": str(output_path),
                "tianjin_bbox_gcj02": tianjin_bbox,
                "summary": {
                    "record_count": summary["record_count"],
                    "city_bbox_failure_count": summary["city_bbox_failure_count"],
                    "point_warn_count": summary["point_warn_count"],
                    "point_error_count": summary["point_error_count"],
                    "point_status_counts": summary["point_status_counts"],
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
