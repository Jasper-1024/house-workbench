from __future__ import annotations

import hashlib
import json
from typing import Any


def _string_or_none(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _float_pair(value: Any) -> tuple[float, float] | None:
    if isinstance(value, dict):
        lng = value.get("lng")
        lat = value.get("lat")
        if isinstance(lng, (int, float)) and isinstance(lat, (int, float)):
            return float(lng), float(lat)
        return None

    if (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    ):
        return float(value[0]), float(value[1])
    return None


def _close_ring(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not points:
        return []
    if points[0] != points[-1]:
        return [*points, points[0]]
    return points


def _normalize_ring(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not points:
        return []

    cleaned: list[tuple[float, float]] = []
    for point in points:
        if cleaned and cleaned[-1] == point:
            continue
        cleaned.append(point)

    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1]:
        cleaned = cleaned[:-1]
    if len(cleaned) < 3:
        return []

    return _close_ring(cleaned)


def _parse_ring(raw_ring: Any) -> list[tuple[float, float]]:
    if not isinstance(raw_ring, list):
        return []

    points = [
        pair
        for pair in (_float_pair(raw_point) for raw_point in raw_ring)
        if pair is not None
    ]
    return _normalize_ring(points)


def _parse_polygon(raw_polygon: Any) -> list[list[tuple[float, float]]]:
    if not isinstance(raw_polygon, list):
        return []

    rings = [ring for ring in (_parse_ring(raw_ring) for raw_ring in raw_polygon) if ring]
    return rings if rings else []


def _coerce_polygon_parts(raw_geometry: Any) -> tuple[str | None, list[list[list[tuple[float, float]]]]]:
    if not isinstance(raw_geometry, dict):
        return None, []

    coordinate_system = _string_or_none(raw_geometry.get("coordinate_system"))
    geometry_type = _string_or_none(raw_geometry.get("type"))
    raw_coordinates = raw_geometry.get("coordinates")

    if geometry_type == "Polygon":
        polygon = _parse_polygon(raw_coordinates)
        return coordinate_system, [polygon] if polygon else []

    if geometry_type == "MultiPolygon" and isinstance(raw_coordinates, list):
        polygons = [
            polygon for polygon in (_parse_polygon(raw_polygon) for raw_polygon in raw_coordinates) if polygon
        ]
        return coordinate_system, polygons

    raw_points = raw_geometry.get("points")
    ring = _parse_ring(raw_points) if isinstance(raw_points, list) else []
    return coordinate_system, [[ring]] if ring else []


def canonicalize_boundary_geometry(raw_geometry: Any) -> dict[str, Any] | None:
    coordinate_system, polygons = _coerce_polygon_parts(raw_geometry)
    if not polygons:
        return None

    if len(polygons) == 1:
        return {
            "type": "Polygon",
            "coordinate_system": coordinate_system,
            "coordinates": [
                [[lng, lat] for lng, lat in ring]
                for ring in polygons[0]
            ],
        }

    return {
        "type": "MultiPolygon",
        "coordinate_system": coordinate_system,
        "coordinates": [
            [
                [[lng, lat] for lng, lat in ring]
                for ring in polygon
            ]
            for polygon in polygons
        ],
    }


def boundary_geometry_bbox(raw_geometry: Any) -> dict[str, float]:
    geometry = canonicalize_boundary_geometry(raw_geometry)
    if geometry is None:
        return {}

    lngs: list[float] = []
    lats: list[float] = []
    for lng, lat in iter_boundary_geometry_points(geometry):
        lngs.append(lng)
        lats.append(lat)
    if not lngs or not lats:
        return {}

    return {
        "min_lng": min(lngs),
        "max_lng": max(lngs),
        "min_lat": min(lats),
        "max_lat": max(lats),
    }


def boundary_geometry_part_count(raw_geometry: Any) -> int:
    geometry = canonicalize_boundary_geometry(raw_geometry)
    if geometry is None:
        return 0
    raw_coordinates = geometry.get("coordinates")
    if geometry.get("type") == "Polygon":
        return 1 if isinstance(raw_coordinates, list) and raw_coordinates else 0
    return len(raw_coordinates) if isinstance(raw_coordinates, list) else 0


def boundary_geometry_ring_count(raw_geometry: Any) -> int:
    geometry = canonicalize_boundary_geometry(raw_geometry)
    if geometry is None:
        return 0

    raw_coordinates = geometry.get("coordinates")
    if not isinstance(raw_coordinates, list):
        return 0
    if geometry.get("type") == "Polygon":
        return len(raw_coordinates)
    return sum(len(polygon) for polygon in raw_coordinates if isinstance(polygon, list))


def boundary_geometry_point_count(raw_geometry: Any) -> int:
    return sum(1 for _ in iter_boundary_geometry_points(raw_geometry))


def iter_boundary_geometry_points(raw_geometry: Any):
    geometry = canonicalize_boundary_geometry(raw_geometry)
    if geometry is None:
        return

    raw_coordinates = geometry.get("coordinates")
    if not isinstance(raw_coordinates, list):
        return

    polygons = [raw_coordinates] if geometry.get("type") == "Polygon" else raw_coordinates
    for polygon in polygons:
        if not isinstance(polygon, list):
            continue
        for ring in polygon:
            if not isinstance(ring, list):
                continue
            for raw_point in ring:
                point = _float_pair(raw_point)
                if point is not None:
                    yield point


def first_outer_ring_points(raw_geometry: Any) -> list[dict[str, float]]:
    geometry = canonicalize_boundary_geometry(raw_geometry)
    if geometry is None:
        return []

    raw_coordinates = geometry.get("coordinates")
    if not isinstance(raw_coordinates, list) or not raw_coordinates:
        return []

    if geometry.get("type") == "Polygon":
        first_polygon = raw_coordinates
    else:
        first_polygon = raw_coordinates[0] if isinstance(raw_coordinates[0], list) else []

    first_ring = first_polygon[0] if isinstance(first_polygon, list) and first_polygon else []
    return [
        {"lng": point[0], "lat": point[1]}
        for point in first_ring
        if isinstance(point, list)
        and len(point) >= 2
        and isinstance(point[0], (int, float))
        and isinstance(point[1], (int, float))
    ]


def boundary_geometry_parts(raw_geometry: Any) -> list[dict[str, Any]]:
    geometry = canonicalize_boundary_geometry(raw_geometry)
    if geometry is None:
        return []

    raw_coordinates = geometry.get("coordinates")
    if not isinstance(raw_coordinates, list):
        return []

    polygons = [raw_coordinates] if geometry.get("type") == "Polygon" else raw_coordinates
    parts: list[dict[str, Any]] = []
    for polygon in polygons:
        if not isinstance(polygon, list):
            continue
        rings: list[dict[str, Any]] = []
        for ring in polygon:
            if not isinstance(ring, list):
                continue
            rings.append(
                {
                    "points": [
                        {"lng": float(point[0]), "lat": float(point[1])}
                        for point in ring
                        if isinstance(point, list)
                        and len(point) >= 2
                        and isinstance(point[0], (int, float))
                        and isinstance(point[1], (int, float))
                    ]
                }
            )
        if rings:
            parts.append({"rings": rings})
    return parts


def _normalized_ring_for_hash(raw_ring: list[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    ring = _normalize_ring(raw_ring)
    if not ring:
        return ()

    open_ring = tuple((round(lng, 6), round(lat, 6)) for lng, lat in ring[:-1])
    if len(open_ring) < 3:
        return ()

    rotations = [
        open_ring[index:] + open_ring[:index]
        for index in range(len(open_ring))
    ]
    reversed_ring = tuple(reversed(open_ring))
    reversed_rotations = [
        reversed_ring[index:] + reversed_ring[:index]
        for index in range(len(reversed_ring))
    ]
    return min([*rotations, *reversed_rotations])


def _normalized_geometry_payload(raw_geometry: Any) -> dict[str, Any] | None:
    coordinate_system, polygons = _coerce_polygon_parts(raw_geometry)
    if not polygons:
        return None

    normalized_polygons: list[tuple[tuple[tuple[float, float], ...], ...]] = []
    for polygon in polygons:
        normalized_rings = [
            normalized_ring
            for normalized_ring in (_normalized_ring_for_hash(ring) for ring in polygon)
            if normalized_ring
        ]
        if not normalized_rings:
            continue
        normalized_polygons.append(tuple(sorted(normalized_rings)))
    if not normalized_polygons:
        return None

    normalized_polygons.sort()
    geometry_type = "Polygon" if len(normalized_polygons) == 1 else "MultiPolygon"
    return {
        "type": geometry_type,
        "coordinate_system": coordinate_system,
        "coordinates": normalized_polygons[0] if geometry_type == "Polygon" else normalized_polygons,
    }


def build_boundary_geometry_hash(raw_geometry: Any) -> str | None:
    payload = _normalized_geometry_payload(raw_geometry)
    if payload is None:
        return None
    digest = hashlib.sha1(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ).hexdigest()
    return digest[:16]


def boundary_geometry_matches(left: Any, right: Any) -> bool:
    left_payload = _normalized_geometry_payload(left)
    right_payload = _normalized_geometry_payload(right)
    return left_payload is not None and left_payload == right_payload
