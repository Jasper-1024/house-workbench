from __future__ import annotations

import argparse
import logging
from typing import Any, Literal

import anyio
from sqlalchemy import select

import mcp.types as mcp_types
from mcp.server.lowlevel.server import Server
from mcp.server.stdio import stdio_server

from .config import BackendSettings, load_settings
from .database import (
    create_engine_from_settings,
    create_session_factory,
    get_project_by_id,
    list_projects_for_listing,
    load_project_sales_summary_by_project_id,
)
from .decision_scenes import (
    list_scene_responses,
    read_scene_detail_response,
)
from .mcp_geo import haversine_distance_meters
from .mcp_schema import (
    build_mcp_error,
    validate_json_schema,
)
from .models import (
    Project,
    ProjectBuilding,
    ProjectBuildingRoom,
    ProjectBuildingRoomStatusOverride,
    ProjectBuildingSalesRun,
)
from .project_serialization import (
    serialize_project_detail,
    serialize_project_list_item,
)
from .schemas import (
    DecisionSceneDetailResponse,
    DecisionSceneListResponse,
    ProjectDetailResponse,
    ProjectBuildingResponse,
    ProjectBuildingRoomResponse,
    RoomStatusPreviewResponse,
)
from .building_sales_editing import (
    build_room_status_color,
    build_room_status_override_id_from_room,
)


logger = logging.getLogger(__name__)


McpErrorCode = Literal["INVALID_ARGUMENT", "NOT_FOUND", "CONFLICT", "INTERNAL"]


def _mcp_error(
    *,
    code: McpErrorCode,
    message: str,
    details: dict[str, Any] | None = None,
) -> mcp_types.CallToolResult:
    payload = build_mcp_error(code=code, message=message, details=details)
    return mcp_types.CallToolResult(
        content=[mcp_types.TextContent(type="text", text="")],
        structuredContent=payload,
        isError=True,
    )


def _mcp_ok(payload: dict[str, Any]) -> mcp_types.CallToolResult:
    return mcp_types.CallToolResult(
        content=[mcp_types.TextContent(type="text", text="")],
        structuredContent=payload,
        isError=False,
    )


def _schema_tool(
    *,
    name: str,
    description: str,
    input_schema: dict[str, Any],
    output_schema: dict[str, Any] | None = None,
) -> mcp_types.Tool:
    return mcp_types.Tool(
        name=name,
        description=description,
        inputSchema=input_schema,
        outputSchema=output_schema,
    )


def _normalize_district(value: str) -> str:
    normalized = value.strip()
    if normalized and not normalized.endswith("区"):
        normalized = f"{normalized}区"
    return normalized


def _coerce_string_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    for item in values:
        if isinstance(item, str) and item.strip():
            result.append(item.strip())
    return result


def _effective_project_point(project: Any) -> tuple[float, float] | None:
    lon = getattr(project, "longitude_gcj02", None)
    lat = getattr(project, "latitude_gcj02", None)
    if isinstance(lon, (int, float)) and isinstance(lat, (int, float)):
        return float(lon), float(lat)
    lon = getattr(project, "longitude_wgs84", None)
    lat = getattr(project, "latitude_wgs84", None)
    if isinstance(lon, (int, float)) and isinstance(lat, (int, float)):
        return float(lon), float(lat)
    return None


def _project_matches_keyword(project: Any, keyword: str) -> bool:
    needle = keyword.strip().lower()
    if not needle:
        return True
    for attr in ("display_name", "fang_alias", "address"):
        value = getattr(project, attr, None)
        if isinstance(value, str) and needle in value.lower():
            return True
    return False


def _project_area_overlaps(
    project: Any,
    *,
    min_sqm: float | None,
    max_sqm: float | None,
) -> bool:
    if min_sqm is None and max_sqm is None:
        return True
    project_min = getattr(project, "area_min_sqm", None)
    project_max = getattr(project, "area_max_sqm", None)
    if not isinstance(project_min, (int, float)) or not isinstance(project_max, (int, float)):
        return False
    left = float(project_min)
    right = float(project_max)
    query_left = float(min_sqm) if min_sqm is not None else float("-inf")
    query_right = float(max_sqm) if max_sqm is not None else float("inf")
    return not (right < query_left or left > query_right)


def _project_price_total_maybe_matches(
    project: Any,
    *,
    min_wan: float | None,
    max_wan: float | None,
) -> bool:
    if min_wan is None and max_wan is None:
        return True
    project_min = getattr(project, "price_total_min_wan", None)
    project_max = getattr(project, "price_total_max_wan", None)

    if isinstance(project_min, (int, float)) and isinstance(project_max, (int, float)):
        project_min_value = float(project_min)
        project_max_value = float(project_max)
        query_left = float(min_wan) if min_wan is not None else float("-inf")
        query_right = float(max_wan) if max_wan is not None else float("inf")
        return not (project_max_value < query_left or project_min_value > query_right)

    if isinstance(project_min, (int, float)):
        project_min_value = float(project_min)
        if max_wan is not None:
            return float(max_wan) >= project_min_value
        return True

    return False


def _sort_key_for_relevance(project: Any, keyword: str) -> tuple[int, str, str]:
    needle = keyword.strip().lower()
    if not needle:
        return (2, str(getattr(project, "display_name", "")), str(getattr(project, "project_id", "")))
    display = str(getattr(project, "display_name", "") or "")
    alias = str(getattr(project, "fang_alias", "") or "")
    address = str(getattr(project, "address", "") or "")
    haystacks = [display.lower(), alias.lower(), address.lower()]
    starts = 0
    for hay in haystacks:
        if hay.startswith(needle):
            starts = 0
            break
    else:
        starts = 1 if any(needle in hay for hay in haystacks) else 2
    return (starts, display, str(getattr(project, "project_id", "")))


def _sort_nulls_last(value: Any) -> tuple[int, float]:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return (0, float(value))
    return (1, 0.0)


def _sort_key_projects(
    projects: list[Any],
    *,
    sort_field: str | None,
    sort_order: str | None,
    keyword: str | None,
    distance_by_project_id: dict[str, float | None],
) -> list[Any]:
    field = sort_field or "display_name"
    order = (sort_order or "asc").lower()
    descending = order == "desc"

    if field == "relevance" and keyword:
        return sorted(projects, key=lambda p: _sort_key_for_relevance(p, keyword))

    if field == "distance_meters":
        def key_fn(p: Any) -> tuple[int, float, str, str]:
            distance = distance_by_project_id.get(str(getattr(p, "project_id", "")))
            if isinstance(distance, (int, float)) and not isinstance(distance, bool):
                value = float(distance)
                return (
                    0,
                    -value if descending else value,
                    str(getattr(p, "display_name", "")),
                    str(getattr(p, "project_id", "")),
                )
            return (1, 0.0, str(getattr(p, "display_name", "")), str(getattr(p, "project_id", "")))
        return sorted(projects, key=key_fn)

    if field in {"price_unit_yuan_per_sqm", "sales_sold_rate_percent", "finish_year"}:
        attr = field

        def key_fn(p: Any) -> tuple[int, float, str, str]:
            value = getattr(p, attr, None)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                number = float(value)
                return (
                    0,
                    -number if descending else number,
                    str(getattr(p, "display_name", "")),
                    str(getattr(p, "project_id", "")),
                )
            return (1, 0.0, str(getattr(p, "display_name", "")), str(getattr(p, "project_id", "")))

        return sorted(projects, key=key_fn)

    if descending:
        return sorted(
            projects,
            key=lambda p: (str(getattr(p, "display_name", "")), str(getattr(p, "project_id", ""))),
            reverse=True,
        )
    return sorted(
        projects,
        key=lambda p: (str(getattr(p, "display_name", "")), str(getattr(p, "project_id", ""))),
    )


def _serialize_project_list_item_with_distance(
    project: Any,
    *,
    sales_summary_fields: dict[str, int | None] | None,
    distance_meters: float | None,
) -> dict[str, Any]:
    item = serialize_project_list_item(
        project,
        sales_summary_fields=sales_summary_fields,
    )
    payload: dict[str, Any] = item.model_dump()
    boundary_summary = payload.get("boundary_summary")
    if isinstance(boundary_summary, dict):
        geometry_gcj02 = boundary_summary.get("geometry_gcj02")
        if isinstance(geometry_gcj02, dict):
            geometry_gcj02["coordinates"] = []
    if distance_meters is not None:
        payload["distance_meters"] = int(round(distance_meters))
    return payload


def _project_filter_and_rank(
    *,
    projects: list[Any],
    sales_summary_by_project_id: dict[str, dict[str, int | None]],
    filters: dict[str, Any],
    geo: dict[str, Any] | None,
    sort: dict[str, Any] | None,
    page: dict[str, Any] | None,
) -> dict[str, Any]:
    districts = [_normalize_district(value) for value in _coerce_string_list(filters.get("districts"))]
    sale_statuses = _coerce_string_list(filters.get("sale_statuses"))
    keyword = str(filters.get("keywords") or "").strip()

    price_unit_min = filters.get("price_unit_min")
    price_unit_max = filters.get("price_unit_max")
    price_total_min = filters.get("price_total_min_wan")
    price_total_max = filters.get("price_total_max_wan")
    finish_year_min = filters.get("finish_year_min")
    finish_year_max = filters.get("finish_year_max")
    area_min = filters.get("area_min_sqm")
    area_max = filters.get("area_max_sqm")

    reference_point = (geo or {}).get("reference_point") if isinstance(geo, dict) else None
    radius_meters = (geo or {}).get("radius_meters") if isinstance(geo, dict) else None
    reference_lon = None
    reference_lat = None
    if isinstance(reference_point, dict):
        lon = reference_point.get("lon_gcj02")
        lat = reference_point.get("lat_gcj02")
        if isinstance(lon, (int, float)) and isinstance(lat, (int, float)):
            reference_lon = float(lon)
            reference_lat = float(lat)

    if isinstance(radius_meters, (int, float)) and (reference_lon is None or reference_lat is None):
        raise ValueError("geo.radius_meters requires geo.reference_point")

    distance_by_project_id: dict[str, float | None] = {}
    if reference_lon is not None and reference_lat is not None:
        for project in projects:
            point = _effective_project_point(project)
            if point is None:
                distance_by_project_id[str(getattr(project, "project_id", ""))] = None
                continue
            lon, lat = point
            distance_by_project_id[str(getattr(project, "project_id", ""))] = haversine_distance_meters(
                lon1=reference_lon,
                lat1=reference_lat,
                lon2=lon,
                lat2=lat,
            )

    filtered: list[Any] = []
    for project in projects:
        if districts and str(getattr(project, "district", "") or "") not in districts:
            continue
        if sale_statuses and str(getattr(project, "sale_status", "") or "") not in sale_statuses:
            continue
        if keyword and not _project_matches_keyword(project, keyword):
            continue

        if isinstance(price_unit_min, (int, float)) or isinstance(price_unit_max, (int, float)):
            unit_price = getattr(project, "price_unit_yuan_per_sqm", None)
            if not isinstance(unit_price, (int, float)):
                continue
            unit_price_value = float(unit_price)
            if isinstance(price_unit_min, (int, float)) and unit_price_value < float(price_unit_min):
                continue
            if isinstance(price_unit_max, (int, float)) and unit_price_value > float(price_unit_max):
                continue

        if isinstance(finish_year_min, int) or isinstance(finish_year_max, int):
            finish_year = getattr(project, "finish_year", None)
            if not isinstance(finish_year, int):
                continue
            if isinstance(finish_year_min, int) and finish_year < finish_year_min:
                continue
            if isinstance(finish_year_max, int) and finish_year > finish_year_max:
                continue

        if not _project_area_overlaps(
            project,
            min_sqm=float(area_min) if isinstance(area_min, (int, float)) else None,
            max_sqm=float(area_max) if isinstance(area_max, (int, float)) else None,
        ):
            continue

        if not _project_price_total_maybe_matches(
            project,
            min_wan=float(price_total_min) if isinstance(price_total_min, (int, float)) else None,
            max_wan=float(price_total_max) if isinstance(price_total_max, (int, float)) else None,
        ):
            continue

        if isinstance(radius_meters, (int, float)) and reference_lon is not None and reference_lat is not None:
            distance = distance_by_project_id.get(str(getattr(project, "project_id", "")))
            if not isinstance(distance, (int, float)):
                continue
            if distance > float(radius_meters):
                continue

        filtered.append(project)

    sort_field = (sort or {}).get("field") if isinstance(sort, dict) else None
    sort_order = (sort or {}).get("order") if isinstance(sort, dict) else None
    if sort_field == "distance_meters" and (reference_lon is None or reference_lat is None):
        raise ValueError("distance_meters sort requires geo.reference_point")

    ordered = _sort_key_projects(
        filtered,
        sort_field=str(sort_field) if isinstance(sort_field, str) else None,
        sort_order=str(sort_order) if isinstance(sort_order, str) else None,
        keyword=keyword or None,
        distance_by_project_id=distance_by_project_id,
    )

    limit = int((page or {}).get("limit") or 20)
    offset = int((page or {}).get("offset") or 0)
    paged = ordered[offset : offset + limit]
    items = [
        _serialize_project_list_item_with_distance(
            project,
            sales_summary_fields=sales_summary_by_project_id.get(str(getattr(project, "project_id", ""))),
            distance_meters=distance_by_project_id.get(str(getattr(project, "project_id", "")))
            if reference_lon is not None and reference_lat is not None
            else None,
        )
        for project in paged
    ]
    return {
        "total": len(filtered),
        "items": items,
    }


def _input_schema_query_projects() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "filters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "districts": {"type": "array", "items": {"type": "string"}},
                    "sale_statuses": {"type": "array", "items": {"type": "string"}},
                    "keywords": {"type": "string"},
                    "price_unit_min": {"type": "number"},
                    "price_unit_max": {"type": "number"},
                    "price_total_min_wan": {"type": "number"},
                    "price_total_max_wan": {"type": "number"},
                    "finish_year_min": {"type": "integer"},
                    "finish_year_max": {"type": "integer"},
                    "area_min_sqm": {"type": "number"},
                    "area_max_sqm": {"type": "number"},
                },
            },
            "geo": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "reference_point": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "lon_gcj02": {"type": "number"},
                            "lat_gcj02": {"type": "number"},
                            "label": {"type": "string"},
                        },
                        "required": ["lon_gcj02", "lat_gcj02"],
                    },
                    "radius_meters": {"type": "number"},
                },
            },
            "sort": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "field": {
                        "type": "string",
                        "enum": [
                            "relevance",
                            "distance_meters",
                            "price_unit_yuan_per_sqm",
                            "sales_sold_rate_percent",
                            "finish_year",
                        ],
                    },
                    "order": {"type": "string", "enum": ["asc", "desc"]},
                },
            },
            "page": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                    "offset": {"type": "integer", "minimum": 0},
                },
            },
        },
        "required": [],
    }


def _input_schema_get_project_context() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "project_id": {"type": "string"},
            "include": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": [
                        "basic",
                        "pricing",
                        "transit",
                        "floorplans",
                        "notes",
                        "media",
                        "boundary",
                        "buildings",
                    ],
                },
            },
            "granularity": {"type": "string", "enum": ["summary", "full"]},
            "boundary_granularity": {"type": "string", "enum": ["summary", "geometry"]},
        },
        "required": ["project_id"],
    }


def _input_schema_get_sales_context() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "project_id": {"type": "string"},
            "view": {"type": "string", "enum": ["summary", "preview", "buildings", "rooms"]},
            "building_id": {"type": "string"},
            "building_name": {"type": "string"},
            "dongid": {"type": "string"},
        },
        "required": ["project_id", "view"],
    }


def _input_schema_compare_projects() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "project_ids": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 2,
                "maxItems": 10,
            },
            "dimensions": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": ["basic", "pricing", "transit", "sales", "floorplans"],
                },
            },
            "reference_point": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "lon_gcj02": {"type": "number"},
                    "lat_gcj02": {"type": "number"},
                    "label": {"type": "string"},
                },
                "required": ["lon_gcj02", "lat_gcj02"],
            },
        },
        "required": ["project_ids"],
    }


def _input_schema_list_decision_scenes() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {},
        "required": [],
    }


def _input_schema_get_decision_scene_context() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "scene_id": {"type": "string", "minLength": 1},
            "candidate_project_ids": {
                "type": "array",
                "items": {"type": "string", "minLength": 1},
                "maxItems": 200,
            },
            "granularity": {"type": "string", "enum": ["summary", "matrix"]},
        },
        "required": ["scene_id"],
    }


def _input_schema_ui_map_set_overlays() -> dict[str, Any]:
    point_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "lng": {"type": "number", "minimum": -180, "maximum": 180},
            "lat": {"type": "number", "minimum": -90, "maximum": 90},
            "label": {"type": ["string", "null"]},
        },
        "required": ["lng", "lat"],
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "points": {
                "type": "array",
                "items": point_schema,
                "minItems": 0,
                "maxItems": 32,
            },
            "route": {
                "anyOf": [
                    {"type": "null"},
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "mode": {"type": "string", "enum": ["driving"]},
                            "origin": point_schema,
                            "destination": point_schema,
                            "waypoints": {
                                "type": "array",
                                "items": point_schema,
                                "minItems": 0,
                                "maxItems": 16,
                            },
                        },
                        "required": ["mode", "origin", "destination"],
                    },
                ]
            },
        },
        "required": ["points"],
    }


def _input_schema_ui_workbench_apply_actions() -> dict[str, Any]:
    filter_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "district": {"type": "string"},
            "finishYear": {"type": "string"},
            "saleStatus": {"type": "string"},
            "priceUnitMin": {"type": "string"},
            "priceUnitMax": {"type": "string"},
            "searchQuery": {"type": "string"},
        },
        "minProperties": 1,
    }
    project_draft_field_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "address": {"type": ["string", "null"]},
            "area_range_text": {"type": ["string", "null"]},
            "display_name": {"type": ["string", "null"]},
            "district": {"type": ["string", "null"]},
            "fang_alias": {"type": ["string", "null"]},
            "finish_date": {"type": ["string", "null"]},
            "house_type_text": {"type": ["string", "null"]},
            "metro_commute_hub_code": {"type": ["string", "null"]},
            "metro_commute_minutes": {"type": ["string", "number", "null"]},
            "metro_station_name": {"type": ["string", "null"]},
            "metro_walking_distance_meters": {"type": ["string", "number", "null"]},
            "price_total_text": {"type": ["string", "null"]},
            "price_unit_text": {"type": ["string", "null"]},
            "sale_status": {"type": ["string", "null"]},
        },
        "minProperties": 1,
    }
    scene_note_field_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "scene_note": {"type": ["string", "null"]},
            "my_note": {"type": ["string", "null"]},
            "partner_note": {"type": ["string", "null"]},
            "shared_conclusion": {"type": ["string", "null"]},
        },
        "minProperties": 1,
    }
    scene_weight_item_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "dimension_key": {"type": "string", "minLength": 1},
            "weight_percent": {"type": "number", "minimum": 0, "maximum": 100},
        },
        "required": ["dimension_key", "weight_percent"],
    }
    action_schema = {
        "oneOf": [
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "filters_set"},
                    "mode": {"type": "string", "enum": ["patch", "replace"]},
                    "filters": filter_schema,
                },
                "required": ["type", "filters"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {"type": {"const": "filters_clear"}},
                "required": ["type"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_select"},
                    "project_id": {"type": "string", "minLength": 1},
                },
                "required": ["type", "project_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "building_select"},
                    "project_id": {"type": "string"},
                    "building_id": {"type": "string", "minLength": 1},
                },
                "required": ["type", "building_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "floorplan_open"},
                    "floorplan_id": {"type": "string", "minLength": 1},
                },
                "required": ["type", "floorplan_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "mobile_set_mode"},
                    "mode": {"type": "string", "enum": ["results", "detail"]},
                },
                "required": ["type", "mode"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_edit_enter"},
                    "project_id": {"type": "string", "minLength": 1},
                },
                "required": ["type", "project_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_draft_patch"},
                    "project_id": {"type": "string", "minLength": 1},
                    "fields": project_draft_field_schema,
                },
                "required": ["type", "project_id", "fields"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_draft_point_set"},
                    "project_id": {"type": "string", "minLength": 1},
                    "longitude_gcj02": {"type": "number", "minimum": -180, "maximum": 180},
                    "latitude_gcj02": {"type": "number", "minimum": -90, "maximum": 90},
                },
                "required": [
                    "type",
                    "project_id",
                    "longitude_gcj02",
                    "latitude_gcj02",
                ],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_open"},
                    "scene_id": {"type": "string", "minLength": 1},
                },
                "required": ["type", "scene_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_create"},
                    "name": {"type": "string", "minLength": 1},
                },
                "required": ["type", "name"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_member_add"},
                    "scene_id": {"type": "string"},
                    "floorplan_ids": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "minItems": 1,
                    },
                },
                "required": ["type", "floorplan_ids"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_member_remove"},
                    "scene_id": {"type": "string"},
                    "floorplan_ids": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "minItems": 1,
                    },
                },
                "required": ["type", "floorplan_ids"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_weight_update"},
                    "scene_id": {"type": "string"},
                    "weights": {
                        "type": "array",
                        "items": scene_weight_item_schema,
                        "minItems": 1,
                    },
                },
                "required": ["type", "weights"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_score_update"},
                    "scene_id": {"type": "string"},
                    "floorplan_id": {"type": "string", "minLength": 1},
                    "dimension_key": {"type": "string", "minLength": 1},
                    "score_scope": {"type": "string", "enum": ["global", "scene"]},
                    "final_score": {"type": ["integer", "null"], "minimum": 0, "maximum": 10},
                    "note": {"type": ["string", "null"]},
                },
                "required": ["type", "floorplan_id", "dimension_key", "score_scope", "final_score"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_notes_update"},
                    "scene_id": {"type": "string"},
                    "fields": scene_note_field_schema,
                },
                "required": ["type", "fields"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_export"},
                    "scene_id": {"type": "string"},
                },
                "required": ["type"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "floorplan_decision_tag_update"},
                    "project_id": {"type": "string", "minLength": 1},
                    "floorplan_id": {"type": "string", "minLength": 1},
                    "decision_tag": {
                        "type": ["string", "null"],
                        "enum": ["follow", "important", "sprint", None],
                    },
                },
                "required": ["type", "project_id", "floorplan_id"],
            },
        ]
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "actions": {
                "type": "array",
                "items": action_schema,
                "minItems": 1,
                "maxItems": 32,
            }
        },
        "required": ["actions"],
    }


def _output_schema_query_projects() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "total": {"type": "integer"},
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "project_id": {"type": "string"},
                        "display_name": {"type": "string"},
                        "fang_alias": {"type": ["string", "null"]},
                        "district": {"type": ["string", "null"]},
                        "address": {"type": ["string", "null"]},
                        "sale_status": {"type": ["string", "null"]},
                        "house_type_text": {"type": ["string", "null"]},
                        "metro_station_name": {"type": ["string", "null"]},
                        "metro_walking_distance_meters": {"type": ["integer", "null"]},
                        "metro_commute_targets": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "target_code": {"type": ["string", "null"]},
                                    "target_label": {"type": "string"},
                                    "commute_minutes": {"type": "integer"},
                                },
                                "required": ["target_code", "target_label", "commute_minutes"],
                            },
                        },
                        "metro_commute_tianjin_minutes": {"type": ["integer", "null"]},
                        "metro_commute_tianjinxi_minutes": {"type": ["integer", "null"]},
                        "metro_commute_tianjinbei_minutes": {"type": ["integer", "null"]},
                        "metro_commute_hub_code": {"type": ["string", "null"]},
                        "metro_commute_minutes": {"type": ["integer", "null"]},
                        "metro_commute_summary_text": {"type": ["string", "null"]},
                        "price_unit_yuan_per_sqm": {"type": ["number", "null"]},
                        "price_unit_text": {"type": ["string", "null"]},
                        "price_total_text": {"type": ["string", "null"]},
                        "sales_available_room_count": {"type": ["integer", "null"]},
                        "sales_pending_room_count": {"type": ["integer", "null"]},
                        "sales_sold_room_count": {"type": ["integer", "null"]},
                        "sales_unknown_room_count": {"type": ["integer", "null"]},
                        "sales_total_room_count": {"type": ["integer", "null"]},
                        "sales_sold_rate_percent": {"type": ["integer", "null"]},
                        "finish_date": {"type": ["string", "null"]},
                        "finish_year": {"type": ["integer", "null"]},
                        "longitude_gcj02": {"type": ["number", "null"]},
                        "latitude_gcj02": {"type": ["number", "null"]},
                        "longitude_wgs84": {"type": ["number", "null"]},
                        "latitude_wgs84": {"type": ["number", "null"]},
                        "boundary_summary": {"type": ["object", "null"]},
                        "decision_tag_counts": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "follow": {"type": "integer"},
                                "important": {"type": "integer"},
                                "sprint": {"type": "integer"},
                            },
                            "required": ["follow", "important", "sprint"],
                        },
                        "distance_meters": {"type": "integer"},
                    },
                    "required": ["project_id", "display_name"],
                },
            },
        },
        "required": ["total", "items"],
    }


def _output_schema_get_project_context() -> dict[str, Any]:
    return ProjectDetailResponse.model_json_schema()


def _output_schema_list_decision_scenes() -> dict[str, Any]:
    return DecisionSceneListResponse.model_json_schema()


def _output_schema_get_decision_scene_context() -> dict[str, Any]:
    return DecisionSceneDetailResponse.model_json_schema()


def _output_schema_get_sales_context() -> dict[str, Any]:
    sales_summary_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "sales_available_room_count": {"type": ["integer", "null"]},
            "sales_pending_room_count": {"type": ["integer", "null"]},
            "sales_sold_room_count": {"type": ["integer", "null"]},
            "sales_unknown_room_count": {"type": ["integer", "null"]},
            "sales_total_room_count": {"type": ["integer", "null"]},
            "sales_sold_rate_percent": {"type": ["integer", "null"]},
        },
        "required": [
            "sales_available_room_count",
            "sales_pending_room_count",
            "sales_sold_room_count",
            "sales_unknown_room_count",
            "sales_total_room_count",
            "sales_sold_rate_percent",
        ],
    }

    return {
        "oneOf": [
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "project_id": {"type": "string"},
                    "view": {"const": "summary"},
                    "sales_summary": sales_summary_schema,
                },
                "required": ["project_id", "view", "sales_summary"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "project_id": {"type": "string"},
                    "view": {"const": "preview"},
                    "room_status_preview": {
                        "anyOf": [
                            {"type": "null"},
                            RoomStatusPreviewResponse.model_json_schema(),
                        ]
                    },
                },
                "required": ["project_id", "view", "room_status_preview"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "project_id": {"type": "string"},
                    "view": {"const": "buildings"},
                    "buildings": {
                        "type": "array",
                        "items": ProjectBuildingResponse.model_json_schema(),
                    },
                },
                "required": ["project_id", "view", "buildings"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "project_id": {"type": "string"},
                    "view": {"const": "rooms"},
                    "building": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "building_id": {"type": "string"},
                            "building_name": {"type": ["string", "null"]},
                            "dongid": {"type": ["string", "null"]},
                        },
                        "required": ["building_id", "building_name", "dongid"],
                    },
                    "rooms": {
                        "type": "array",
                        "items": ProjectBuildingRoomResponse.model_json_schema(),
                    },
                },
                "required": ["project_id", "view", "building", "rooms"],
            },
        ]
    }


def _output_schema_compare_projects() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "project_ids": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 2,
                "maxItems": 10,
            },
            "dimensions": {"type": "array", "items": {"type": "string"}},
            "reference_point": {"type": ["object", "null"]},
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "dimension": {"type": "string"},
                        "key": {"type": "string"},
                        "label": {"type": "string"},
                        "values": {"type": "object"},
                    },
                    "required": ["dimension", "key", "label", "values"],
                },
            },
            "warnings": {"type": "array"},
        },
        "required": ["project_ids", "dimensions", "reference_point", "rows", "warnings"],
    }


def _output_schema_ui_map_set_overlays() -> dict[str, Any]:
    point_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "lng": {"type": "number"},
            "lat": {"type": "number"},
            "label": {"type": ["string", "null"]},
        },
        "required": ["lng", "lat", "label"],
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "action": {"const": "ui_map_set_overlays"},
            "points": {"type": "array", "items": point_schema},
            "route": {
                "anyOf": [
                    {"type": "null"},
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "mode": {"type": "string"},
                            "origin": point_schema,
                            "destination": point_schema,
                            "waypoints": {"type": "array", "items": point_schema},
                        },
                        "required": ["mode", "origin", "destination", "waypoints"],
                    },
                ]
            },
        },
        "required": ["action", "points", "route"],
    }


def _output_schema_ui_workbench_apply_actions() -> dict[str, Any]:
    filter_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "district": {"type": "string"},
            "finishYear": {"type": "string"},
            "saleStatus": {"type": "string"},
            "priceUnitMin": {"type": "string"},
            "priceUnitMax": {"type": "string"},
            "searchQuery": {"type": "string"},
        },
        "minProperties": 1,
    }
    project_draft_field_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "address": {"type": "string"},
            "area_range_text": {"type": "string"},
            "display_name": {"type": "string"},
            "district": {"type": "string"},
            "fang_alias": {"type": "string"},
            "finish_date": {"type": "string"},
            "house_type_text": {"type": "string"},
            "metro_commute_hub_code": {"type": "string"},
            "metro_commute_minutes": {"type": "string"},
            "metro_station_name": {"type": "string"},
            "metro_walking_distance_meters": {"type": "string"},
            "price_total_text": {"type": "string"},
            "price_unit_text": {"type": "string"},
            "sale_status": {"type": "string"},
        },
        "minProperties": 1,
    }
    scene_note_field_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "scene_note": {"type": ["string", "null"]},
            "my_note": {"type": ["string", "null"]},
            "partner_note": {"type": ["string", "null"]},
            "shared_conclusion": {"type": ["string", "null"]},
        },
        "minProperties": 1,
    }
    scene_weight_item_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "dimension_key": {"type": "string"},
            "weight_percent": {"type": "number"},
        },
        "required": ["dimension_key", "weight_percent"],
    }
    action_schema = {
        "oneOf": [
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "filters_set"},
                    "mode": {"type": "string", "enum": ["patch", "replace"]},
                    "filters": filter_schema,
                },
                "required": ["type", "mode", "filters"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {"type": {"const": "filters_clear"}},
                "required": ["type"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_select"},
                    "project_id": {"type": "string"},
                },
                "required": ["type", "project_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "building_select"},
                    "project_id": {"type": ["string", "null"]},
                    "building_id": {"type": "string"},
                },
                "required": ["type", "project_id", "building_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "floorplan_open"},
                    "floorplan_id": {"type": "string"},
                },
                "required": ["type", "floorplan_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "mobile_set_mode"},
                    "mode": {"type": "string", "enum": ["results", "detail"]},
                },
                "required": ["type", "mode"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_edit_enter"},
                    "project_id": {"type": "string"},
                },
                "required": ["type", "project_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_draft_patch"},
                    "project_id": {"type": "string"},
                    "fields": project_draft_field_schema,
                },
                "required": ["type", "project_id", "fields"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "project_draft_point_set"},
                    "project_id": {"type": "string"},
                    "longitude_gcj02": {"type": "number"},
                    "latitude_gcj02": {"type": "number"},
                },
                "required": [
                    "type",
                    "project_id",
                    "longitude_gcj02",
                    "latitude_gcj02",
                ],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_open"},
                    "scene_id": {"type": "string"},
                },
                "required": ["type", "scene_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_create"},
                    "name": {"type": "string"},
                },
                "required": ["type", "name"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_member_add"},
                    "scene_id": {"type": ["string", "null"]},
                    "floorplan_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["type", "scene_id", "floorplan_ids"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_member_remove"},
                    "scene_id": {"type": ["string", "null"]},
                    "floorplan_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["type", "scene_id", "floorplan_ids"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_weight_update"},
                    "scene_id": {"type": ["string", "null"]},
                    "weights": {"type": "array", "items": scene_weight_item_schema},
                },
                "required": ["type", "scene_id", "weights"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_score_update"},
                    "scene_id": {"type": ["string", "null"]},
                    "floorplan_id": {"type": "string"},
                    "dimension_key": {"type": "string"},
                    "score_scope": {"type": "string", "enum": ["global", "scene"]},
                    "final_score": {"type": ["integer", "null"]},
                    "note": {"type": ["string", "null"]},
                },
                "required": [
                    "type",
                    "scene_id",
                    "floorplan_id",
                    "dimension_key",
                    "score_scope",
                    "final_score",
                    "note",
                ],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_notes_update"},
                    "scene_id": {"type": ["string", "null"]},
                    "fields": scene_note_field_schema,
                },
                "required": ["type", "scene_id", "fields"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "scene_export"},
                    "scene_id": {"type": ["string", "null"]},
                },
                "required": ["type", "scene_id"],
            },
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"const": "floorplan_decision_tag_update"},
                    "project_id": {"type": "string"},
                    "floorplan_id": {"type": "string"},
                    "decision_tag": {
                        "type": ["string", "null"],
                        "enum": ["follow", "important", "sprint", None],
                    },
                },
                "required": ["type", "project_id", "floorplan_id", "decision_tag"],
            },
        ]
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "action": {"const": "ui_workbench_apply_actions"},
            "actions": {"type": "array", "items": action_schema},
        },
        "required": ["action", "actions"],
    }


def build_local_mcp_server(
    *,
    settings: BackendSettings,
) -> Server[object, object]:
    server = Server(
        name="tj-house-local-mcp",
        version="0.1.0",
        instructions="Local Tianjin workbench MCP (read-only data + controlled UI map overlays).",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    tools = build_local_mcp_tools()

    @server.list_tools()
    async def _list_tools() -> list[mcp_types.Tool]:
        return tools

    @server.call_tool(validate_input=False)
    async def _call_tool(tool_name: str, arguments: dict[str, Any]):
        return _call_local_tool(
            tool_name=tool_name,
            arguments=arguments,
            tools=tools,
            session_factory=session_factory,
        )

    return server


def build_local_mcp_tools() -> list[mcp_types.Tool]:
    return [
        _schema_tool(
            name="query_projects",
            description="Query projects with structured filters, optional geo constraints, and paging.",
            input_schema=_input_schema_query_projects(),
            output_schema=_output_schema_query_projects(),
        ),
        _schema_tool(
            name="get_project_context",
            description="Get a project dossier with include/granularity controls (rooms excluded by default).",
            input_schema=_input_schema_get_project_context(),
            output_schema=_output_schema_get_project_context(),
        ),
        _schema_tool(
            name="get_sales_context",
            description="Get sales facts via view: summary/preview/buildings/rooms.",
            input_schema=_input_schema_get_sales_context(),
            output_schema=_output_schema_get_sales_context(),
        ),
        _schema_tool(
            name="compare_projects",
            description="Compare projects and output stable rows for Markdown tables.",
            input_schema=_input_schema_compare_projects(),
            output_schema=_output_schema_compare_projects(),
        ),
        _schema_tool(
            name="list_decision_scenes",
            description="List decision scenes with member counts and top ranking summaries.",
            input_schema=_input_schema_list_decision_scenes(),
            output_schema=_output_schema_list_decision_scenes(),
        ),
        _schema_tool(
            name="get_decision_scene_context",
            description="Read one decision scene context; use granularity=matrix for member score details.",
            input_schema=_input_schema_get_decision_scene_context(),
            output_schema=_output_schema_get_decision_scene_context(),
        ),
        _schema_tool(
            name="ui_map_set_overlays",
            description="Request the workbench UI to replace the Copilot overlay layer (points and optional driving route).",
            input_schema=_input_schema_ui_map_set_overlays(),
            output_schema=_output_schema_ui_map_set_overlays(),
        ),
        _schema_tool(
            name="ui_workbench_apply_actions",
            description="Request the workbench UI to apply a strictly-validated list of controlled UI actions.",
            input_schema=_input_schema_ui_workbench_apply_actions(),
            output_schema=_output_schema_ui_workbench_apply_actions(),
        ),
    ]


def _call_local_tool(
    *,
    tool_name: str,
    arguments: dict[str, Any],
    tools: list[mcp_types.Tool],
    session_factory,
) -> mcp_types.CallToolResult:
    definition = next((tool for tool in tools if tool.name == tool_name), None)
    if definition is None:
        return _mcp_error(code="NOT_FOUND", message=f"unknown tool: {tool_name}")

    normalized_arguments = arguments
    if tool_name == "ui_map_set_overlays":
        normalized_arguments = _normalize_ui_map_set_overlays_arguments(arguments)

    issues = validate_json_schema(instance=normalized_arguments, schema=definition.inputSchema)
    if issues:
        return _mcp_error(
            code="INVALID_ARGUMENT",
            message=issues[0].message,
            details={"issues": [issue.__dict__ for issue in issues]},
        )

    try:
        if tool_name in {"ui_map_set_overlays", "ui_workbench_apply_actions"}:
            logger.info(
                "local mcp ui tool called tool=%s arguments=%s",
                tool_name,
                normalized_arguments,
            )

        if tool_name == "query_projects":
            payload = _handle_query_projects(session_factory, normalized_arguments)
        elif tool_name == "get_project_context":
            payload = _handle_get_project_context(session_factory, normalized_arguments)
        elif tool_name == "get_sales_context":
            payload = _handle_get_sales_context(session_factory, normalized_arguments)
        elif tool_name == "compare_projects":
            payload = _handle_compare_projects(session_factory, normalized_arguments)
        elif tool_name == "list_decision_scenes":
            payload = _handle_list_decision_scenes(session_factory, normalized_arguments)
        elif tool_name == "get_decision_scene_context":
            payload = _handle_get_decision_scene_context(session_factory, normalized_arguments)
        elif tool_name == "ui_map_set_overlays":
            payload = _handle_ui_map_set_overlays(normalized_arguments)
        elif tool_name == "ui_workbench_apply_actions":
            payload = _handle_ui_workbench_apply_actions(normalized_arguments)
        else:
            return _mcp_error(code="NOT_FOUND", message=f"unhandled tool: {tool_name}")

        if isinstance(definition.outputSchema, dict):
            output_issues = validate_json_schema(instance=payload, schema=definition.outputSchema)
            if output_issues:
                logger.error(
                    "local mcp tool produced invalid output",
                    extra={
                        "tool": tool_name,
                        "validation_message": output_issues[0].message,
                        "issues": [issue.__dict__ for issue in output_issues],
                    },
                )
                return _mcp_error(
                    code="INTERNAL",
                    message=output_issues[0].message,
                    details={"issues": [issue.__dict__ for issue in output_issues]},
                )

        if tool_name in {"ui_map_set_overlays", "ui_workbench_apply_actions"}:
            logger.info("local mcp ui tool succeeded tool=%s output=%s", tool_name, payload)

        return _mcp_ok(payload)
    except LookupError as exc:
        return _mcp_error(code="NOT_FOUND", message=str(exc))
    except ValueError as exc:
        return _mcp_error(code="INVALID_ARGUMENT", message=str(exc))
    except Exception as exc:
        logger.exception("local mcp tool failed", extra={"tool": tool_name})
        return _mcp_error(code="INTERNAL", message=str(exc))


def _handle_query_projects(session_factory, arguments: dict[str, Any]) -> dict[str, Any]:
    filters = arguments.get("filters") if isinstance(arguments.get("filters"), dict) else {}
    geo = arguments.get("geo") if isinstance(arguments.get("geo"), dict) else None
    sort = arguments.get("sort") if isinstance(arguments.get("sort"), dict) else None
    page = arguments.get("page") if isinstance(arguments.get("page"), dict) else None

    with session_factory() as session:
        projects, sales_summary_by_project_id = list_projects_for_listing(session)

        # Attach derived sales summary fields so sort can use them.
        enriched: list[Any] = []
        for project in projects:
            summary = sales_summary_by_project_id.get(project.project_id)
            if summary:
                for key, value in summary.items():
                    setattr(project, key, value)
            enriched.append(project)
        payload = _project_filter_and_rank(
            projects=enriched,
            sales_summary_by_project_id=sales_summary_by_project_id,
            filters=filters,
            geo=geo,
            sort=sort,
            page=page,
        )

    return payload


def _normalize_ui_map_point(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    lng = value.get("lng")
    lat = value.get("lat")
    if not isinstance(lng, (int, float)) or not isinstance(lat, (int, float)):
        return None
    label = value.get("label")
    normalized_label = str(label).strip() if isinstance(label, str) else None
    if normalized_label == "":
        normalized_label = None
    return {"lng": float(lng), "lat": float(lat), "label": normalized_label}


def _hydrate_ui_map_point_defaults(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    payload = dict(value)
    payload.setdefault("label", None)
    return payload


def _normalize_ui_map_set_overlays_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(arguments)
    has_points = "points" in normalized
    has_route = "route" in normalized

    points_value = normalized.get("points")
    if isinstance(points_value, list):
        normalized["points"] = [_hydrate_ui_map_point_defaults(point) for point in points_value]

    route_value = normalized.get("route")
    if isinstance(route_value, dict):
        route_payload = dict(route_value)
        route_payload["origin"] = _hydrate_ui_map_point_defaults(route_payload.get("origin"))
        route_payload["destination"] = _hydrate_ui_map_point_defaults(route_payload.get("destination"))
        waypoints_value = route_payload.get("waypoints")
        if isinstance(waypoints_value, list):
            route_payload["waypoints"] = [
                _hydrate_ui_map_point_defaults(point) for point in waypoints_value
            ]
        else:
            route_payload["waypoints"] = []
        normalized["route"] = route_payload

        if not has_points or not isinstance(normalized.get("points"), list):
            synthesized_points = [
                route_payload["origin"],
                *route_payload["waypoints"],
                route_payload["destination"],
            ]
            normalized["points"] = [
                point for point in synthesized_points if isinstance(point, dict)
            ]
    elif route_value is None and has_route:
        normalized["route"] = None
    elif not has_route and has_points:
        normalized["route"] = None

    return normalized


def _handle_ui_map_set_overlays(arguments: dict[str, Any]) -> dict[str, Any]:
    points = []
    for point in arguments.get("points") if isinstance(arguments.get("points"), list) else []:
        normalized = _normalize_ui_map_point(point)
        if normalized:
            points.append(normalized)

    route_value = arguments.get("route")
    route: dict[str, Any] | None = None
    if isinstance(route_value, dict):
        origin = _normalize_ui_map_point(route_value.get("origin"))
        destination = _normalize_ui_map_point(route_value.get("destination"))
        waypoints: list[dict[str, Any]] = []
        for waypoint in (
            route_value.get("waypoints") if isinstance(route_value.get("waypoints"), list) else []
        ):
            normalized = _normalize_ui_map_point(waypoint)
            if normalized:
                waypoints.append(normalized)

        if origin and destination:
            route = {
                "mode": str(route_value.get("mode") or "driving"),
                "origin": origin,
                "destination": destination,
                "waypoints": waypoints,
            }

    return {
        "action": "ui_map_set_overlays",
        "points": points,
        "route": route,
    }


def _normalize_workbench_filter_value(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized


_WORKBENCH_FILTER_KEYS = {
    "district",
    "finishYear",
    "saleStatus",
    "priceUnitMin",
    "priceUnitMax",
    "searchQuery",
}

_WORKBENCH_FILTER_ALL_SENTINEL_KEYS = {
    "district",
    "finishYear",
    "saleStatus",
}


def _normalize_workbench_filters(filters: Any) -> dict[str, str]:
    if not isinstance(filters, dict):
        raise ValueError("filters must be an object")
    normalized: dict[str, str] = {}
    for key in _WORKBENCH_FILTER_KEYS:
        if key not in filters:
            continue
        value = _normalize_workbench_filter_value(filters.get(key))
        if value is None:
            continue
        if key in _WORKBENCH_FILTER_ALL_SENTINEL_KEYS and value == "":
            value = "all"
        normalized[key] = value
    if not normalized:
        raise ValueError("filters must contain at least one supported key")
    return normalized


def _normalize_action_id(value: Any, *, field_name: str) -> str:
    if value is None:
        raise ValueError(f"missing {field_name}")
    normalized = str(value).strip()
    if not normalized:
        raise ValueError(f"{field_name} cannot be blank")
    return normalized


def _normalize_optional_action_id(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    normalized = value.strip()
    return normalized or None


def _normalize_action_id_list(value: Any, *, field_name: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{field_name} must be a non-empty array")
    return [_normalize_action_id(item, field_name=field_name) for item in value]


def _handle_ui_workbench_apply_actions(arguments: dict[str, Any]) -> dict[str, Any]:
    actions_value = arguments.get("actions")
    if not isinstance(actions_value, list):
        raise ValueError("actions must be an array")

    allowed_project_draft_fields = {
        "address",
        "area_range_text",
        "display_name",
        "district",
        "fang_alias",
        "finish_date",
        "house_type_text",
        "metro_commute_hub_code",
        "metro_commute_minutes",
        "metro_station_name",
        "metro_walking_distance_meters",
        "price_total_text",
        "price_unit_text",
        "sale_status",
    }
    allowed_scene_note_fields = {
        "scene_note",
        "my_note",
        "partner_note",
        "shared_conclusion",
    }
    allowed_decision_tags = {"follow", "important", "sprint"}

    normalized_actions: list[dict[str, Any]] = []
    for action in actions_value:
        if not isinstance(action, dict):
            continue
        action_type = str(action.get("type") or "").strip()
        if action_type == "filters_set":
            mode = str(action.get("mode") or "patch")
            if mode not in {"patch", "replace"}:
                raise ValueError("filters_set.mode must be patch or replace")
            filters = _normalize_workbench_filters(action.get("filters"))
            normalized_actions.append(
                {
                    "type": "filters_set",
                    "mode": mode,
                    "filters": filters,
                }
            )
        elif action_type == "filters_clear":
            normalized_actions.append({"type": "filters_clear"})
        elif action_type == "project_select":
            project_id = _normalize_action_id(action.get("project_id"), field_name="project_id")
            normalized_actions.append({"type": "project_select", "project_id": project_id})
        elif action_type == "building_select":
            building_id = _normalize_action_id(action.get("building_id"), field_name="building_id")
            project_id_value = action.get("project_id")
            project_id = (
                str(project_id_value).strip()
                if isinstance(project_id_value, str) and project_id_value.strip()
                else None
            )
            normalized_actions.append(
                {"type": "building_select", "project_id": project_id, "building_id": building_id}
            )
        elif action_type == "floorplan_open":
            floorplan_id = _normalize_action_id(
                action.get("floorplan_id"), field_name="floorplan_id"
            )
            normalized_actions.append({"type": "floorplan_open", "floorplan_id": floorplan_id})
        elif action_type == "mobile_set_mode":
            mode = str(action.get("mode") or "").strip()
            if mode not in {"results", "detail"}:
                raise ValueError("mobile_set_mode.mode must be results or detail")
            normalized_actions.append({"type": "mobile_set_mode", "mode": mode})
        elif action_type == "project_edit_enter":
            project_id = _normalize_action_id(action.get("project_id"), field_name="project_id")
            normalized_actions.append({"type": "project_edit_enter", "project_id": project_id})
        elif action_type == "project_draft_patch":
            project_id = _normalize_action_id(action.get("project_id"), field_name="project_id")
            raw_fields = action.get("fields")
            if not isinstance(raw_fields, dict) or not raw_fields:
                raise ValueError("project_draft_patch.fields must be a non-empty object")

            normalized_fields: dict[str, str] = {}
            for field_name, value in raw_fields.items():
                if field_name not in allowed_project_draft_fields:
                    raise ValueError(f"unsupported draft field: {field_name}")
                if value is None:
                    normalized_fields[field_name] = ""
                else:
                    normalized_fields[field_name] = str(value)

            if not normalized_fields:
                raise ValueError("project_draft_patch.fields must contain at least one field")

            normalized_actions.append(
                {"type": "project_draft_patch", "project_id": project_id, "fields": normalized_fields}
            )
        elif action_type == "project_draft_point_set":
            project_id = _normalize_action_id(action.get("project_id"), field_name="project_id")
            lon = action.get("longitude_gcj02")
            lat = action.get("latitude_gcj02")
            if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
                raise ValueError("project_draft_point_set requires numeric longitude_gcj02/latitude_gcj02")
            lon_value = float(lon)
            lat_value = float(lat)
            if not (-180 <= lon_value <= 180):
                raise ValueError("project_draft_point_set.longitude_gcj02 must be within -180..180")
            if not (-90 <= lat_value <= 90):
                raise ValueError("project_draft_point_set.latitude_gcj02 must be within -90..90")
            normalized_actions.append(
                {
                    "type": "project_draft_point_set",
                    "project_id": project_id,
                    "longitude_gcj02": lon_value,
                    "latitude_gcj02": lat_value,
                }
            )
        elif action_type == "scene_open":
            scene_id = _normalize_action_id(action.get("scene_id"), field_name="scene_id")
            normalized_actions.append({"type": "scene_open", "scene_id": scene_id})
        elif action_type == "scene_create":
            name = str(action.get("name") or "").strip()
            if not name:
                raise ValueError("scene_create.name must be a non-empty string")
            normalized_actions.append({"type": "scene_create", "name": name})
        elif action_type in {"scene_member_add", "scene_member_remove"}:
            scene_id = _normalize_optional_action_id(action.get("scene_id"))
            floorplan_ids = _normalize_action_id_list(
                action.get("floorplan_ids"),
                field_name="floorplan_ids",
            )
            normalized_actions.append(
                {
                    "type": action_type,
                    "scene_id": scene_id,
                    "floorplan_ids": floorplan_ids,
                }
            )
        elif action_type == "scene_weight_update":
            scene_id = _normalize_optional_action_id(action.get("scene_id"))
            raw_weights = action.get("weights")
            if not isinstance(raw_weights, list) or not raw_weights:
                raise ValueError("scene_weight_update.weights must be a non-empty array")
            normalized_weights: list[dict[str, Any]] = []
            for item in raw_weights:
                if not isinstance(item, dict):
                    raise ValueError("scene_weight_update.weights items must be objects")
                dimension_key = _normalize_action_id(
                    item.get("dimension_key"),
                    field_name="dimension_key",
                )
                weight_percent = item.get("weight_percent")
                if not isinstance(weight_percent, (int, float)):
                    raise ValueError("scene_weight_update.weight_percent must be numeric")
                weight_value = round(float(weight_percent), 2)
                if not (0 <= weight_value <= 100):
                    raise ValueError(
                        "scene_weight_update.weight_percent must be within 0..100"
                    )
                normalized_weights.append(
                    {
                        "dimension_key": dimension_key,
                        "weight_percent": weight_value,
                    }
                )
            normalized_actions.append(
                {
                    "type": "scene_weight_update",
                    "scene_id": scene_id,
                    "weights": normalized_weights,
                }
            )
        elif action_type == "scene_score_update":
            scene_id = _normalize_optional_action_id(action.get("scene_id"))
            floorplan_id = _normalize_action_id(
                action.get("floorplan_id"),
                field_name="floorplan_id",
            )
            dimension_key = _normalize_action_id(
                action.get("dimension_key"),
                field_name="dimension_key",
            )
            score_scope = str(action.get("score_scope") or "").strip()
            if score_scope not in {"global", "scene"}:
                raise ValueError("scene_score_update.score_scope must be global or scene")
            final_score = action.get("final_score")
            if final_score is None:
                normalized_score = None
            elif isinstance(final_score, bool) or not isinstance(final_score, (int, float)):
                raise ValueError("scene_score_update.final_score must be null or an integer 0..10")
            else:
                score_value = float(final_score)
                if not score_value.is_integer() or score_value < 0 or score_value > 10:
                    raise ValueError("scene_score_update.final_score must be null or an integer 0..10")
                normalized_score = int(score_value)
            note_value = action.get("note")
            normalized_note = None if note_value is None else str(note_value)
            normalized_actions.append(
                {
                    "type": "scene_score_update",
                    "scene_id": scene_id,
                    "floorplan_id": floorplan_id,
                    "dimension_key": dimension_key,
                    "score_scope": score_scope,
                    "final_score": normalized_score,
                    "note": normalized_note,
                }
            )
        elif action_type == "scene_notes_update":
            scene_id = _normalize_optional_action_id(action.get("scene_id"))
            raw_fields = action.get("fields")
            if not isinstance(raw_fields, dict) or not raw_fields:
                raise ValueError("scene_notes_update.fields must be a non-empty object")
            normalized_fields: dict[str, str | None] = {}
            for field_name, value in raw_fields.items():
                if field_name not in allowed_scene_note_fields:
                    raise ValueError(f"unsupported scene note field: {field_name}")
                normalized_fields[field_name] = None if value is None else str(value)
            normalized_actions.append(
                {
                    "type": "scene_notes_update",
                    "scene_id": scene_id,
                    "fields": normalized_fields,
                }
            )
        elif action_type == "scene_export":
            scene_id = _normalize_optional_action_id(action.get("scene_id"))
            normalized_actions.append({"type": "scene_export", "scene_id": scene_id})
        elif action_type == "floorplan_decision_tag_update":
            project_id = _normalize_action_id(action.get("project_id"), field_name="project_id")
            floorplan_id = _normalize_action_id(
                action.get("floorplan_id"),
                field_name="floorplan_id",
            )
            decision_tag_value = action.get("decision_tag")
            if decision_tag_value is None:
                decision_tag = None
            else:
                decision_tag = str(decision_tag_value).strip() or None
            if decision_tag is not None and decision_tag not in allowed_decision_tags:
                raise ValueError("decision_tag must be one of: follow, important, sprint")
            normalized_actions.append(
                {
                    "type": "floorplan_decision_tag_update",
                    "project_id": project_id,
                    "floorplan_id": floorplan_id,
                    "decision_tag": decision_tag,
                }
            )

    if not normalized_actions:
        raise ValueError("actions must contain at least one supported action")

    return {
        "action": "ui_workbench_apply_actions",
        "actions": normalized_actions,
    }


def _trim_boundary_geometry_for_summary(geometry: Any) -> Any:
    if not isinstance(geometry, dict):
        return geometry
    trimmed = dict(geometry)
    # Drop raw coordinates arrays to keep payload bounded; keep points/parts/bbox.
    trimmed["coordinates"] = []
    return trimmed


def _handle_get_project_context(session_factory, arguments: dict[str, Any]) -> dict[str, Any]:
    project_id = str(arguments.get("project_id"))
    include = arguments.get("include")
    include_items = _coerce_string_list(include)
    include_set = set(include_items)
    if not include_set:
        include_set = {
            "basic",
            "pricing",
            "transit",
            "floorplans",
            "notes",
            "media",
            "boundary",
            "buildings",
        }

    granularity = str(arguments.get("granularity") or "summary")
    boundary_granularity = str(arguments.get("boundary_granularity") or "summary")

    include_basic = "basic" in include_set
    include_pricing = "pricing" in include_set
    include_transit = "transit" in include_set
    include_boundary = "boundary" in include_set
    include_buildings = "buildings" in include_set or "floorplans" in include_set
    include_media = "media" in include_set
    include_notes = "notes" in include_set
    include_room_preview = False

    with session_factory() as session:
        project = get_project_by_id(
            session,
            project_id,
            include_rooms=False,
            include_notes=include_notes,
            include_media=include_media,
        )
        if project is None:
            raise LookupError("project not found")

        sales_summary = load_project_sales_summary_by_project_id(session).get(project_id)

        detail = serialize_project_detail(
            project,
            include_rooms=False,
            sales_summary_fields=sales_summary,
            include_notes=include_notes,
            include_boundary=include_boundary,
            include_buildings=include_buildings,
            include_media=include_media,
            include_room_status_preview=include_room_preview,
        )
        payload = detail.model_dump()

    if not include_basic:
        for key in (
            "development_name",
            "marketing_name",
            "district",
            "address",
            "sale_status",
            "fang_alias",
            "longitude_gcj02",
            "latitude_gcj02",
            "sales_available_room_count",
            "sales_pending_room_count",
            "sales_sold_room_count",
            "sales_unknown_room_count",
            "sales_total_room_count",
            "sales_sold_rate_percent",
        ):
            payload[key] = None

    if not include_pricing:
        for key in (
            "area_min_sqm",
            "area_max_sqm",
            "area_range_text",
            "price_unit_yuan_per_sqm",
            "price_unit_text",
            "price_total_min_wan",
            "price_total_max_wan",
            "price_total_text",
            "finish_date",
            "finish_year",
        ):
            payload[key] = None

    if not include_transit:
        for key in (
            "metro_station_name",
            "metro_walking_distance_meters",
            "metro_commute_tianjin_minutes",
            "metro_commute_tianjinxi_minutes",
            "metro_commute_tianjinbei_minutes",
            "metro_commute_hub_code",
            "metro_commute_minutes",
            "metro_commute_summary_text",
        ):
            payload[key] = None

    if boundary_granularity == "summary" and isinstance(payload.get("boundary"), dict):
        boundary = payload.get("boundary") or {}
        geometry_gcj02 = boundary.get("geometry_gcj02")
        payload["boundary"] = {
            "boundary_type": boundary.get("boundary_type"),
            "source": boundary.get("source"),
            "source_detail": boundary.get("source_detail"),
            "confidence": boundary.get("confidence"),
            "captured_at": boundary.get("captured_at"),
            "source_artifact_path": boundary.get("source_artifact_path"),
            "notes": boundary.get("notes") if isinstance(boundary.get("notes"), list) else [],
            "geometry_gcj02": _trim_boundary_geometry_for_summary(geometry_gcj02),
            "geometry_wgs84": None,
            "geometry_bd09ll": None,
            "geometry_bd_mercator": None,
        }

    if granularity == "summary":
        # For summary responses, omit heavy media collections.
        if isinstance(payload.get("media"), dict):
            media = payload["media"]
            payload["media"] = {
                "floorplan_count": media.get("floorplan_count", 0),
                "photo_count": media.get("photo_count", 0),
                "floorplans": media.get("floorplans", []),
                "photos": [],
            }
    return payload


def _strip_scene_matrix_scores(payload: dict[str, Any]) -> dict[str, Any]:
    next_payload = dict(payload)
    members = []
    for member in payload.get("members") or []:
        if isinstance(member, dict):
            members.append({**member, "scores": []})
    next_payload["members"] = members
    return next_payload


def _handle_list_decision_scenes(session_factory, arguments: dict[str, Any]) -> dict[str, Any]:
    with session_factory() as session:
        return list_scene_responses(session).model_dump()


def _handle_get_decision_scene_context(session_factory, arguments: dict[str, Any]) -> dict[str, Any]:
    scene_id = str(arguments.get("scene_id") or "").strip()
    candidate_project_ids = _coerce_string_list(arguments.get("candidate_project_ids"))
    granularity = str(arguments.get("granularity") or "summary")

    with session_factory() as session:
        response = read_scene_detail_response(
            session,
            scene_id=scene_id,
            candidate_project_ids=candidate_project_ids,
        )
        if response is None:
            raise LookupError("scene not found")
        payload = response.model_dump()

    if granularity != "matrix":
        payload = _strip_scene_matrix_scores(payload)
    return payload


def _ensure_project_exists(session, *, project_id: str) -> None:
    exists = session.scalar(select(Project.project_id).where(Project.project_id == project_id))
    if exists is None:
        raise LookupError("project not found")


def _resolve_building_for_sales(
    session,
    *,
    project_id: str,
    building_id: Any,
    dongid: Any,
    building_name: Any,
) -> ProjectBuilding | None:
    if isinstance(building_id, str) and building_id.strip():
        return session.scalar(
            select(ProjectBuilding).where(
                ProjectBuilding.project_id == project_id,
                ProjectBuilding.building_id == building_id.strip(),
            )
        )
    if isinstance(dongid, str) and dongid.strip():
        return session.scalar(
            select(ProjectBuilding).where(
                ProjectBuilding.project_id == project_id,
                ProjectBuilding.dongid == dongid.strip(),
            )
        )
    if isinstance(building_name, str) and building_name.strip():
        return session.scalar(
            select(ProjectBuilding)
            .where(
                ProjectBuilding.project_id == project_id,
                ProjectBuilding.building_name == building_name.strip(),
            )
            .order_by(ProjectBuilding.sort_order.asc(), ProjectBuilding.building_id.asc())
        )
    return None


def _room_sort_key(room: ProjectBuildingRoom) -> tuple[float, str, str, str]:
    floor_value: float | None = None
    try:
        floor_value = float(str(room.floor_no or "").strip())
    except ValueError:
        floor_value = None
    return (
        -(floor_value if floor_value is not None else -1.0),
        str(room.unit_no or ""),
        str(room.room_no or ""),
        str(room.building_room_id or ""),
    )


def _serialize_room(room: ProjectBuildingRoom, *, override: ProjectBuildingRoomStatusOverride | None) -> dict[str, Any]:
    status_code = room.status_code
    status_color = room.status_color
    if override is not None:
        status_code = override.status_code
        status_color = override.status_color or build_room_status_color(override.status_code)
    return ProjectBuildingRoomResponse(
        building_room_id=str(room.building_room_id),
        sales_run_id=str(room.sales_run_id) if room.sales_run_id is not None else None,
        unit_no=str(room.unit_no) if room.unit_no is not None else None,
        floor_no=str(room.floor_no) if room.floor_no is not None else None,
        room_no=str(room.room_no) if room.room_no is not None else None,
        room_label=str(room.room_label) if room.room_label is not None else None,
        status_code=str(status_code) if status_code is not None else None,
        status_color=str(status_color) if status_color is not None else None,
        building_area_text=str(room.building_area_text) if room.building_area_text is not None else None,
        building_area_sqm=float(room.building_area_sqm) if room.building_area_sqm is not None else None,
        source_hxid=str(room.source_hxid) if room.source_hxid is not None else None,
        room_detail_url=str(room.room_detail_url) if room.room_detail_url is not None else None,
        source_html_path=str(room.source_html_path) if room.source_html_path is not None else None,
    ).model_dump()


def _handle_get_sales_context(session_factory, arguments: dict[str, Any]) -> dict[str, Any]:
    project_id = str(arguments.get("project_id"))
    view = str(arguments.get("view"))

    with session_factory() as session:
        if view == "summary":
            project = get_project_by_id(
                session,
                project_id,
                include_rooms=False,
                include_notes=False,
                include_media=False,
            )
            if project is None:
                raise LookupError("project not found")
            summary = load_project_sales_summary_by_project_id(session).get(project_id) or {
                "sales_available_room_count": None,
                "sales_pending_room_count": None,
                "sales_sold_room_count": None,
                "sales_unknown_room_count": None,
                "sales_total_room_count": None,
                "sales_sold_rate_percent": None,
            }
            return {
                "project_id": project_id,
                "view": "summary",
                "sales_summary": summary,
            }

        if view == "preview":
            project = get_project_by_id(
                session,
                project_id,
                include_rooms=False,
                include_notes=False,
                include_media=False,
            )
            if project is None:
                raise LookupError("project not found")
            detail = serialize_project_detail(
                project,
                include_rooms=False,
                sales_summary_fields=load_project_sales_summary_by_project_id(session).get(project_id),
                include_notes=False,
                include_boundary=False,
                include_buildings=False,
                include_media=False,
                include_room_status_preview=True,
            )
            return {
                "project_id": project_id,
                "view": "preview",
                "room_status_preview": (
                    detail.room_status_preview.model_dump() if detail.room_status_preview else None
                ),
            }

        if view == "buildings":
            project = get_project_by_id(
                session,
                project_id,
                include_rooms=False,
                include_notes=False,
                include_media=False,
            )
            if project is None:
                raise LookupError("project not found")
            detail = serialize_project_detail(
                project,
                include_rooms=False,
                sales_summary_fields=load_project_sales_summary_by_project_id(session).get(project_id),
                include_notes=False,
                include_boundary=False,
                include_buildings=True,
                include_media=False,
                include_room_status_preview=False,
            )
            return {
                "project_id": project_id,
                "view": "buildings",
                "buildings": [building.model_dump() for building in detail.buildings],
            }

        if view == "rooms":
            _ensure_project_exists(session, project_id=project_id)
            selected = _resolve_building_for_sales(
                session,
                project_id=project_id,
                building_id=arguments.get("building_id"),
                dongid=arguments.get("dongid"),
                building_name=arguments.get("building_name"),
            )
            if selected is None:
                raise ValueError("view=rooms requires a matching building (building_id/dongid/building_name)")

            latest_run = session.scalar(
                select(ProjectBuildingSalesRun)
                .join(ProjectBuildingRoom, ProjectBuildingRoom.sales_run_id == ProjectBuildingSalesRun.sales_run_id)
                .where(ProjectBuildingRoom.project_id == project_id)
                .where(ProjectBuildingRoom.building_id == selected.building_id)
                .where(ProjectBuildingSalesRun.status.in_(("success", "partial")))
                .order_by(ProjectBuildingSalesRun.capture_time.desc(), ProjectBuildingSalesRun.sales_run_id.desc())
                .limit(1)
            )
            if latest_run is None:
                rooms: list[ProjectBuildingRoom] = []
            else:
                rooms = list(
                    session.scalars(
                        select(ProjectBuildingRoom)
                        .where(ProjectBuildingRoom.project_id == project_id)
                        .where(ProjectBuildingRoom.building_id == selected.building_id)
                        .where(ProjectBuildingRoom.sales_run_id == latest_run.sales_run_id)
                    ).all()
                )

            overrides = {
                override.room_status_override_id: override
                for override in session.scalars(
                    select(ProjectBuildingRoomStatusOverride)
                    .where(ProjectBuildingRoomStatusOverride.project_id == project_id)
                    .where(ProjectBuildingRoomStatusOverride.building_id == selected.building_id)
                ).all()
            }
            ordered_rooms = sorted(rooms, key=_room_sort_key)
            room_payloads = [
                _serialize_room(
                    room,
                    override=overrides.get(build_room_status_override_id_from_room(room)),
                )
                for room in ordered_rooms
            ]
            return {
                "project_id": project_id,
                "view": "rooms",
                "building": {
                    "building_id": selected.building_id,
                    "building_name": selected.building_name,
                    "dongid": selected.dongid,
                },
                "rooms": room_payloads,
            }

    raise ValueError(f"unsupported view: {view}")


def _handle_compare_projects(session_factory, arguments: dict[str, Any]) -> dict[str, Any]:
    project_ids = _coerce_string_list(arguments.get("project_ids"))
    if len(project_ids) < 2:
        raise ValueError("project_ids must contain at least 2 ids")
    dimensions = _coerce_string_list(arguments.get("dimensions"))
    if not dimensions:
        dimensions = ["basic", "pricing", "transit", "sales", "floorplans"]

    reference_point = arguments.get("reference_point")
    ref_lon = None
    ref_lat = None
    if isinstance(reference_point, dict):
        lon = reference_point.get("lon_gcj02")
        lat = reference_point.get("lat_gcj02")
        if isinstance(lon, (int, float)) and isinstance(lat, (int, float)):
            ref_lon = float(lon)
            ref_lat = float(lat)

    with session_factory() as session:
        sales_summaries = load_project_sales_summary_by_project_id(session)
        detailed: dict[str, ProjectDetailResponse] = {}
        for project_id in project_ids:
            project = get_project_by_id(
                session,
                project_id,
                include_rooms=False,
                include_notes=False,
                include_media=("floorplans" in dimensions),
            )
            if project is None:
                raise LookupError(f"project not found: {project_id}")
            detailed[project_id] = serialize_project_detail(
                project,
                include_rooms=False,
                sales_summary_fields=sales_summaries.get(project_id),
                include_notes=False,
                include_boundary=False,
                include_buildings=False,
                include_media=("floorplans" in dimensions),
                include_room_status_preview=False,
            )

    distance_by_project_id: dict[str, int | None] = {}
    if ref_lon is not None and ref_lat is not None:
        for project_id, detail in detailed.items():
            lon = detail.longitude_gcj02
            lat = detail.latitude_gcj02
            if isinstance(lon, (int, float)) and isinstance(lat, (int, float)):
                distance_by_project_id[project_id] = int(
                    round(
                        haversine_distance_meters(
                            lon1=ref_lon,
                            lat1=ref_lat,
                            lon2=float(lon),
                            lat2=float(lat),
                        )
                    )
                )
            else:
                distance_by_project_id[project_id] = None

    rows: list[dict[str, Any]] = []

    def add_row(dimension: str, key: str, label: str, values: dict[str, Any]):
        rows.append(
            {
                "dimension": dimension,
                "key": key,
                "label": label,
                "values": values,
            }
        )

    if "basic" in dimensions:
        add_row(
            "basic",
            "display_name",
            "楼盘",
            {pid: detailed[pid].display_name for pid in project_ids},
        )
        add_row(
            "basic",
            "district",
            "区域",
            {pid: detailed[pid].district for pid in project_ids},
        )
        add_row(
            "basic",
            "sale_status",
            "销售状态",
            {pid: detailed[pid].sale_status for pid in project_ids},
        )

    if "pricing" in dimensions:
        add_row(
            "pricing",
            "price_unit_yuan_per_sqm",
            "单价（元/㎡）",
            {pid: detailed[pid].price_unit_yuan_per_sqm for pid in project_ids},
        )
        add_row(
            "pricing",
            "price_unit_text",
            "单价文案",
            {pid: detailed[pid].price_unit_text for pid in project_ids},
        )
        add_row(
            "pricing",
            "finish_year",
            "交房年份",
            {pid: detailed[pid].finish_year for pid in project_ids},
        )

    if "transit" in dimensions:
        add_row(
            "transit",
            "metro_station_name",
            "最近地铁站",
            {pid: detailed[pid].metro_station_name for pid in project_ids},
        )
        add_row(
            "transit",
            "metro_walking_distance_meters",
            "地铁站距离（m）",
            {pid: detailed[pid].metro_walking_distance_meters for pid in project_ids},
        )
        add_row(
            "transit",
            "metro_commute_tianjin_minutes",
            "到天津站（min）",
            {pid: detailed[pid].metro_commute_tianjin_minutes for pid in project_ids},
        )
        add_row(
            "transit",
            "metro_commute_tianjinxi_minutes",
            "到天津西站（min）",
            {pid: detailed[pid].metro_commute_tianjinxi_minutes for pid in project_ids},
        )
        add_row(
            "transit",
            "metro_commute_tianjinbei_minutes",
            "到天津北站（min）",
            {pid: detailed[pid].metro_commute_tianjinbei_minutes for pid in project_ids},
        )
        if ref_lon is not None and ref_lat is not None:
            add_row(
                "transit",
                "distance_to_reference_point_meters",
                "到参照点距离（m）",
                {pid: distance_by_project_id.get(pid) for pid in project_ids},
            )

    if "sales" in dimensions:
        add_row(
            "sales",
            "sales_available_room_count",
            "在售套数",
            {pid: detailed[pid].sales_available_room_count for pid in project_ids},
        )
        add_row(
            "sales",
            "sales_sold_room_count",
            "已售套数",
            {pid: detailed[pid].sales_sold_room_count for pid in project_ids},
        )
        add_row(
            "sales",
            "sales_sold_rate_percent",
            "已售率（%）",
            {pid: detailed[pid].sales_sold_rate_percent for pid in project_ids},
        )

    if "floorplans" in dimensions:
        add_row(
            "floorplans",
            "floorplan_count",
            "户型图数量",
            {pid: detailed[pid].media.floorplan_count if detailed[pid].media else 0 for pid in project_ids},
        )
        add_row(
            "floorplans",
            "photo_count",
            "图片数量",
            {pid: detailed[pid].media.photo_count if detailed[pid].media else 0 for pid in project_ids},
        )

    payload = {
        "project_ids": project_ids,
        "dimensions": dimensions,
        "reference_point": reference_point if isinstance(reference_point, dict) else None,
        "rows": rows,
        "warnings": [],
    }
    return payload


async def run_local_mcp_server(settings: BackendSettings) -> None:
    server = build_local_mcp_server(settings=settings)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the local Tianjin house MCP server (stdio).")
    parser.add_argument("--db-path")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    settings = load_settings()
    if args.db_path:
        settings = settings.with_overrides(database_path=args.db_path)

    logging.basicConfig(level=logging.INFO)
    anyio.run(run_local_mcp_server, settings)
    return 0
