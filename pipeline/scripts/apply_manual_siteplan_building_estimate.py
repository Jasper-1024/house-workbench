#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DEFAULT_DB_PATH = REPO_ROOT / "tj-house-runtime" / "state" / "sqlite" / "visualization.db"
DEFAULT_OUTPUT_ROOT = REPO_ROOT / "pipeline" / "artifacts" / "manual" / "siteplan_estimates"
EARTH_RADIUS_METERS = 6371000.0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Apply manually estimated building points from a site plan / bird's-eye image "
            "to project_building point fields."
        )
    )
    parser.add_argument("--config", required=True)
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--outside-tolerance-meters", type=float, default=12.0)
    parser.add_argument("--overwrite-existing", action="store_true")
    parser.add_argument("--apply", action="store_true")
    return parser.parse_args(argv)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _run_id_now() -> str:
    return _utc_now().strftime("%Y%m%dT%H%M%SZ")


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    size = len(rhs)
    augmented = [row[:] + [rhs[index]] for index, row in enumerate(matrix)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda row_index: abs(augmented[row_index][col]))
        augmented[col], augmented[pivot] = augmented[pivot], augmented[col]
        pivot_value = augmented[col][col]
        if abs(pivot_value) < 1e-12:
            raise ValueError("singular matrix while solving projective transform")
        for cursor in range(col, size + 1):
            augmented[col][cursor] /= pivot_value
        for row_index in range(size):
            if row_index == col:
                continue
            factor = augmented[row_index][col]
            if factor == 0:
                continue
            for cursor in range(col, size + 1):
                augmented[row_index][cursor] -= factor * augmented[col][cursor]
    return [augmented[index][size] for index in range(size)]


def solve_projective_transform(control_points: list[dict[str, Any]]) -> list[float]:
    if len(control_points) != 4:
        raise ValueError("manual siteplan estimate currently requires exactly 4 control points")

    matrix: list[list[float]] = []
    rhs: list[float] = []
    for item in control_points:
        image_x, image_y = item["image"]
        target_lng, target_lat = item["gcj02"]
        matrix.append(
            [
                float(image_x),
                float(image_y),
                1.0,
                0.0,
                0.0,
                0.0,
                -float(target_lng) * float(image_x),
                -float(target_lng) * float(image_y),
            ]
        )
        rhs.append(float(target_lng))
        matrix.append(
            [
                0.0,
                0.0,
                0.0,
                float(image_x),
                float(image_y),
                1.0,
                -float(target_lat) * float(image_x),
                -float(target_lat) * float(image_y),
            ]
        )
        rhs.append(float(target_lat))
    return _solve_linear(matrix, rhs)


def project_image_point(
    transform: list[float],
    image_point: list[float] | tuple[float, float],
) -> tuple[float, float]:
    image_x, image_y = float(image_point[0]), float(image_point[1])
    h11, h12, h13, h21, h22, h23, h31, h32 = transform
    denominator = h31 * image_x + h32 * image_y + 1.0
    if abs(denominator) < 1e-12:
        raise ValueError("projective transform produced near-zero denominator")
    target_lng = (h11 * image_x + h12 * image_y + h13) / denominator
    target_lat = (h21 * image_x + h22 * image_y + h23) / denominator
    return target_lng, target_lat


def point_in_polygon(point: tuple[float, float], polygon: list[list[float]]) -> bool:
    point_x, point_y = point
    inside = False
    if not polygon:
        return False
    vertices = polygon[:-1] if polygon[0] == polygon[-1] else polygon
    for index in range(len(vertices)):
        x1, y1 = vertices[index]
        x2, y2 = vertices[(index + 1) % len(vertices)]
        intersects = ((y1 > point_y) != (y2 > point_y)) and (
            point_x < (x2 - x1) * (point_y - y1) / ((y2 - y1) or 1e-12) + x1
        )
        if intersects:
            inside = not inside
    return inside


def _to_local_xy_meters(
    lng: float,
    lat: float,
    origin_lng: float,
    origin_lat: float,
) -> tuple[float, float]:
    delta_lng = math.radians(lng - origin_lng)
    delta_lat = math.radians(lat - origin_lat)
    origin_lat_rad = math.radians(origin_lat)
    x_value = EARTH_RADIUS_METERS * delta_lng * math.cos(origin_lat_rad)
    y_value = EARTH_RADIUS_METERS * delta_lat
    return x_value, y_value


def _distance_point_to_segment_meters(
    point: tuple[float, float],
    segment_start: tuple[float, float],
    segment_end: tuple[float, float],
    origin_lng: float,
    origin_lat: float,
) -> float:
    point_x, point_y = _to_local_xy_meters(point[0], point[1], origin_lng, origin_lat)
    start_x, start_y = _to_local_xy_meters(segment_start[0], segment_start[1], origin_lng, origin_lat)
    end_x, end_y = _to_local_xy_meters(segment_end[0], segment_end[1], origin_lng, origin_lat)
    segment_dx = end_x - start_x
    segment_dy = end_y - start_y
    segment_length_sq = segment_dx * segment_dx + segment_dy * segment_dy
    if segment_length_sq <= 1e-12:
        return math.hypot(point_x - start_x, point_y - start_y)
    projection = ((point_x - start_x) * segment_dx + (point_y - start_y) * segment_dy) / segment_length_sq
    projection = min(1.0, max(0.0, projection))
    nearest_x = start_x + projection * segment_dx
    nearest_y = start_y + projection * segment_dy
    return math.hypot(point_x - nearest_x, point_y - nearest_y)


def min_distance_to_polygon_meters(point: tuple[float, float], polygon: list[list[float]]) -> float:
    if not polygon:
        return float("inf")
    if point_in_polygon(point, polygon):
        return 0.0
    vertices = polygon[:-1] if polygon[0] == polygon[-1] else polygon
    origin_lng = sum(vertex[0] for vertex in vertices) / len(vertices)
    origin_lat = sum(vertex[1] for vertex in vertices) / len(vertices)
    return min(
        _distance_point_to_segment_meters(
            point,
            tuple(vertices[index]),
            tuple(vertices[(index + 1) % len(vertices)]),
            origin_lng,
            origin_lat,
        )
        for index in range(len(vertices))
    )


def _load_boundary_polygon(connection: sqlite3.Connection, project_id: str) -> list[list[float]]:
    row = connection.execute(
        """
        SELECT geometry_gcj02_json
        FROM project_boundary
        WHERE project_id = ?
        """,
        (project_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"missing project boundary for {project_id}")
    geometry = json.loads(row[0])
    coordinates = geometry.get("coordinates") or []
    if not coordinates:
        raise ValueError(f"boundary geometry has no coordinates for {project_id}")
    return coordinates[0]


def _to_overlay_pixel(
    lng: float,
    lat: float,
    min_lng: float,
    min_lat: float,
    scale: float,
    canvas_height: int,
    pad: int,
) -> tuple[float, float]:
    pixel_x = pad + (lng - min_lng) * scale
    pixel_y = canvas_height - (pad + (lat - min_lat) * scale)
    return pixel_x, pixel_y


def _draw_overlay(
    boundary_polygon: list[list[float]],
    projected_buildings: list[dict[str, Any]],
    destination_path: Path,
    title: str,
) -> None:
    lng_values = [float(point[0]) for point in boundary_polygon]
    lat_values = [float(point[1]) for point in boundary_polygon]
    min_lng, max_lng = min(lng_values), max(lng_values)
    min_lat, max_lat = min(lat_values), max(lat_values)
    canvas_width = 1400
    canvas_height = 920
    pad = 70
    scale = min(
        (canvas_width - 2 * pad) / (max_lng - min_lng),
        (canvas_height - 2 * pad) / (max_lat - min_lat),
    )
    image = Image.new("RGB", (canvas_width, canvas_height), "white")
    draw = ImageDraw.Draw(image)
    polygon_pixels = [
        _to_overlay_pixel(
            float(point[0]),
            float(point[1]),
            min_lng,
            min_lat,
            scale,
            canvas_height,
            pad,
        )
        for point in boundary_polygon
    ]
    draw.polygon(polygon_pixels, outline=(39, 111, 255), fill=(214, 243, 214))
    draw.text((pad, 20), title, fill="black")
    for item in projected_buildings:
        point_lng = float(item["point_longitude_gcj02"])
        point_lat = float(item["point_latitude_gcj02"])
        pixel_x, pixel_y = _to_overlay_pixel(
            point_lng,
            point_lat,
            min_lng,
            min_lat,
            scale,
            canvas_height,
            pad,
        )
        marker_color = (210, 0, 0) if item["outside_distance_meters"] > 0 else (200, 40, 40)
        draw.ellipse((pixel_x - 6, pixel_y - 6, pixel_x + 6, pixel_y + 6), fill=marker_color)
        draw.text((pixel_x + 8, pixel_y - 10), item["building_name_short"], fill="black")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination_path)


def _draw_source_annotation(config: dict[str, Any], destination_path: Path) -> None:
    source_image_path_raw = config.get("source_image_path")
    if not source_image_path_raw:
        return
    source_image_path = Path(source_image_path_raw)
    if not source_image_path.is_absolute():
        source_image_path = REPO_ROOT / source_image_path
    if not source_image_path.exists():
        return
    image = Image.open(source_image_path).convert("RGB")
    draw = ImageDraw.Draw(image)
    for control in config.get("control_points") or []:
        image_x, image_y = control["image"]
        draw.ellipse((image_x - 7, image_y - 7, image_x + 7, image_y + 7), outline="yellow", width=3)
        draw.text((image_x + 8, image_y - 8), str(control.get("name") or "cp"), fill="yellow")
    for item in config.get("buildings") or []:
        image_x, image_y = item["image"]
        building_name = str(item["building_name"])
        short_name = building_name.replace(str(config.get("display_name") or ""), "")
        draw.ellipse((image_x - 5, image_y - 5, image_x + 5, image_y + 5), fill="red")
        draw.text((image_x + 6, image_y - 8), short_name, fill="white")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination_path)


def _project_buildings(
    config: dict[str, Any],
    boundary_polygon: list[list[float]],
) -> tuple[list[float], list[dict[str, Any]]]:
    transform = solve_projective_transform(config["control_points"])
    projected: list[dict[str, Any]] = []
    for item in config["buildings"]:
        point_lng, point_lat = project_image_point(transform, item["image"])
        building_name = str(item["building_name"])
        projected.append(
            {
                "building_name": building_name,
                "building_name_short": building_name.replace(str(config.get("display_name") or ""), ""),
                "image": item["image"],
                "point_longitude_gcj02": round(point_lng, 6),
                "point_latitude_gcj02": round(point_lat, 6),
                "inside_boundary": point_in_polygon((point_lng, point_lat), boundary_polygon),
                "outside_distance_meters": round(
                    min_distance_to_polygon_meters((point_lng, point_lat), boundary_polygon),
                    2,
                ),
            }
        )
    return transform, projected


def _apply_projected_buildings(
    connection: sqlite3.Connection,
    config: dict[str, Any],
    projected_buildings: list[dict[str, Any]],
    overwrite_existing: bool,
) -> list[dict[str, Any]]:
    applied_rows: list[dict[str, Any]] = []
    point_source = str(
        config.get("point_source")
        or f"manual_siteplan_estimate:{config.get('estimate_id') or config['project_id']}"
    )
    for item in projected_buildings:
        row = connection.execute(
            """
            SELECT building_id, point_longitude_gcj02, point_latitude_gcj02, point_source
            FROM project_building
            WHERE project_id = ? AND building_name = ?
            """,
            (config["project_id"], item["building_name"]),
        ).fetchone()
        if row is None:
            raise ValueError(
                f"project_building row not found for {config['project_id']} / {item['building_name']}"
            )
        building_id, existing_lng, existing_lat, existing_source = row
        if not overwrite_existing and existing_lng is not None and existing_lat is not None:
            raise ValueError(
                f"building already has point set: {item['building_name']} "
                f"({existing_lng}, {existing_lat}) source={existing_source}"
            )
        connection.execute(
            """
            UPDATE project_building
            SET
                point_longitude_gcj02 = ?,
                point_latitude_gcj02 = ?,
                point_source = ?
            WHERE building_id = ?
            """,
            (
                item["point_longitude_gcj02"],
                item["point_latitude_gcj02"],
                point_source,
                building_id,
            ),
        )
        applied_rows.append(
            {
                "building_id": building_id,
                "building_name": item["building_name"],
                "point_longitude_gcj02": item["point_longitude_gcj02"],
                "point_latitude_gcj02": item["point_latitude_gcj02"],
                "point_source": point_source,
            }
        )
    connection.commit()
    return applied_rows


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    config_path = Path(args.config).expanduser().resolve()
    config = _load_json(config_path)
    db_path = Path(args.db_path).expanduser().resolve()
    output_dir = Path(args.output_root).expanduser().resolve() / (
        f"{_run_id_now()}_{config['project_id']}"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(db_path))
    try:
        boundary_polygon = _load_boundary_polygon(connection, config["project_id"])
        transform, projected_buildings = _project_buildings(config, boundary_polygon)
        violations = [
            item
            for item in projected_buildings
            if item["outside_distance_meters"] > float(args.outside_tolerance_meters)
        ]
        if violations:
            names = ", ".join(
                f"{item['building_name']}({item['outside_distance_meters']}m)"
                for item in violations
            )
            raise ValueError(
                f"projected points exceed outside tolerance {args.outside_tolerance_meters:g}m: {names}"
            )

        _draw_overlay(
            boundary_polygon,
            projected_buildings,
            output_dir / "boundary_overlay.png",
            title=f"{config.get('display_name') or config['project_id']} manual siteplan estimate",
        )
        _draw_source_annotation(config, output_dir / "source_annotation.png")

        summary: dict[str, Any] = {
            "generated_at": _utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "project_id": config["project_id"],
            "display_name": config.get("display_name"),
            "estimate_id": config.get("estimate_id"),
            "source_url": config.get("source_url"),
            "source_image_path": config.get("source_image_path"),
            "outside_tolerance_meters": args.outside_tolerance_meters,
            "apply": bool(args.apply),
            "overwrite_existing": bool(args.overwrite_existing),
            "transform": transform,
            "projected_buildings": projected_buildings,
        }
        if args.apply:
            summary["applied_rows"] = _apply_projected_buildings(
                connection,
                config,
                projected_buildings,
                overwrite_existing=args.overwrite_existing,
            )
        _write_json(output_dir / "summary.json", summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
