from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from .decision_tags import build_project_decision_tag_counts
from .building_sales_editing import (
    build_room_status_color,
    build_room_status_override_id_from_room,
    normalize_room_status_code,
)
from .boundary_geometry import (
    boundary_geometry_bbox,
    boundary_geometry_part_count,
    boundary_geometry_parts,
    boundary_geometry_point_count,
    boundary_geometry_ring_count,
    canonicalize_boundary_geometry,
    first_outer_ring_points,
)
from .floorplan_serialization import serialize_floorplan, serialize_floorplan_media_item
from .metro_commute import resolve_metro_commute_targets
from .models import (
    Project,
    ProjectBoundaryCandidate,
    ProjectBoundaryOverride,
    ProjectBuildingFloorplan,
    ProjectNote as ProjectNoteModel,
)
from .schemas import (
    ProjectBuildingFloorplanSummaryResponse,
    ProjectBuildingResponse,
    ProjectBuildingRoomResponse,
    ProjectBoundaryCandidateGroupMemberResponse,
    ProjectBoundaryCandidateGroupResponse,
    ProjectBoundaryCandidateResponse,
    ProjectBoundaryGeometry,
    ProjectBoundaryOverrideResponse,
    ProjectBoundaryPart,
    ProjectBoundaryPoint,
    ProjectBoundaryResponse,
    ProjectBoundaryRing,
    ProjectBoundarySummaryResponse,
    ProjectDecisionTagCounts,
    ProjectEditableFieldsResponse,
    ProjectEditContextResponse,
    ProjectDetailResponse,
    ProjectListItem,
    ProjectListResponse,
    ProjectMediaResponse,
    MetroCommuteTargetResponse,
    ProjectNoteItem,
    ProjectPhotoMedia,
    ProjectPointResponse,
    RoomStatusLegendItem,
    RoomStatusPreviewCell,
    RoomStatusPreviewResponse,
    RoomStatusPreviewSample,
    RoomStatusPreviewSummary,
)
from .serializer_common import (
    build_local_media_url,
    decode_json_object,
    decode_json_text_list,
    decode_raw_payload,
    float_or_none,
    int_or_none,
    string_int_map,
    string_list,
    string_or_none,
)


def _serialize_project_point(payload: Any) -> ProjectPointResponse:
    return ProjectPointResponse(
        longitude=float_or_none(getattr(payload, "longitude", None)),
        latitude=float_or_none(getattr(payload, "latitude", None)),
        longitude_wgs84=float_or_none(getattr(payload, "longitude_wgs84", None)),
        latitude_wgs84=float_or_none(getattr(payload, "latitude_wgs84", None)),
        longitude_gcj02=float_or_none(getattr(payload, "longitude_gcj02", None)),
        latitude_gcj02=float_or_none(getattr(payload, "latitude_gcj02", None)),
        coordinate_system=string_or_none(getattr(payload, "coordinate_system", None)),
        coordinate_status=string_or_none(getattr(payload, "coordinate_status", None)),
        coordinate_source=string_or_none(getattr(payload, "coordinate_source", None)),
    )


def _serialize_metro_commute_targets(payload: Any) -> list[MetroCommuteTargetResponse]:
    return [
        MetroCommuteTargetResponse(
            target_code=string_or_none(target.get("target_code")),
            target_label=string_or_none(target.get("target_label")) or "",
            commute_minutes=int_or_none(target.get("commute_minutes")) or 0,
        )
        for target in resolve_metro_commute_targets(payload)
    ]


def _serialize_project_decision_tag_counts(payload: Any) -> ProjectDecisionTagCounts:
    return ProjectDecisionTagCounts(
        **build_project_decision_tag_counts(
            getattr(floorplan, "decision_tag_code", None)
            for floorplan in getattr(payload, "floorplans", []) or []
        )
    )


def _serialize_project_edit_fields(payload: Any) -> ProjectEditableFieldsResponse:
    return ProjectEditableFieldsResponse(
        display_name=string_or_none(getattr(payload, "display_name", None)) or "未命名项目",
        fang_alias=string_or_none(getattr(payload, "fang_alias", None)),
        district=string_or_none(getattr(payload, "district", None)),
        address=string_or_none(getattr(payload, "address", None)),
        sale_status=string_or_none(getattr(payload, "sale_status", None)),
        price_unit_text=string_or_none(getattr(payload, "price_unit_text", None)),
        price_total_text=string_or_none(getattr(payload, "price_total_text", None)),
        finish_date=string_or_none(getattr(payload, "finish_date", None)),
        finish_year=int_or_none(getattr(payload, "finish_year", None)),
        house_type_text=string_or_none(getattr(payload, "house_type_text", None)),
        area_range_text=string_or_none(getattr(payload, "area_range_text", None)),
        metro_station_name=string_or_none(getattr(payload, "metro_station_name", None)),
        metro_walking_distance_meters=int_or_none(
            getattr(payload, "metro_walking_distance_meters", None)
        ),
        metro_commute_targets=_serialize_metro_commute_targets(payload),
        metro_commute_hub_code=string_or_none(
            getattr(payload, "metro_commute_hub_code", None)
        ),
        metro_commute_minutes=int_or_none(getattr(payload, "metro_commute_minutes", None)),
        metro_commute_summary_text=string_or_none(
            getattr(payload, "metro_commute_summary_text", None)
        ),
    )


def _serialize_boundary_geometry(raw_geometry: Any) -> ProjectBoundaryGeometry | None:
    geometry = canonicalize_boundary_geometry(raw_geometry)
    if geometry is None:
        return None

    points = [
        ProjectBoundaryPoint(lng=float(raw_point["lng"]), lat=float(raw_point["lat"]))
        for raw_point in first_outer_ring_points(geometry)
    ]
    parts = [
        ProjectBoundaryPart(
            rings=[
                ProjectBoundaryRing(
                    points=[
                        ProjectBoundaryPoint(
                            lng=float(point["lng"]),
                            lat=float(point["lat"]),
                        )
                        for point in raw_ring.get("points", [])
                        if isinstance(point, dict)
                        and isinstance(point.get("lng"), (int, float))
                        and isinstance(point.get("lat"), (int, float))
                    ]
                )
                for raw_ring in raw_part.get("rings", [])
                if isinstance(raw_ring, dict)
            ]
        )
        for raw_part in boundary_geometry_parts(geometry)
        if isinstance(raw_part, dict)
    ]

    return ProjectBoundaryGeometry(
        type=string_or_none(geometry.get("type")),
        coordinate_system=string_or_none(geometry.get("coordinate_system")),
        coordinates=geometry.get("coordinates") if isinstance(geometry.get("coordinates"), list) else [],
        part_count=boundary_geometry_part_count(geometry),
        ring_count=boundary_geometry_ring_count(geometry),
        point_count=boundary_geometry_point_count(geometry),
        closed=bool(points),
        points=points,
        parts=parts,
        bbox=boundary_geometry_bbox(geometry),
    )


def _serialize_project_boundary(boundary: Any) -> ProjectBoundaryResponse | None:
    if boundary is None:
        return None

    return ProjectBoundaryResponse(
        boundary_type=boundary.boundary_type,
        source=boundary.source,
        source_detail=boundary.source_detail,
        confidence=boundary.confidence,
        captured_at=boundary.captured_at,
        source_artifact_path=boundary.source_artifact_path,
        notes=decode_json_text_list(boundary.notes_json),
        geometry_gcj02=_serialize_boundary_geometry(decode_json_object(boundary.geometry_gcj02_json)),
        geometry_wgs84=_serialize_boundary_geometry(decode_json_object(boundary.geometry_wgs84_json)),
        geometry_bd09ll=_serialize_boundary_geometry(
            decode_json_object(boundary.geometry_bd09ll_json)
        ),
        geometry_bd_mercator=_serialize_boundary_geometry(
            decode_json_object(boundary.geometry_bd_mercator_json)
        ),
    )


def _serialize_project_boundary_override(
    boundary_override: ProjectBoundaryOverride | None,
) -> ProjectBoundaryOverrideResponse | None:
    if boundary_override is None:
        return None

    boundary = _serialize_project_boundary(boundary_override)
    if boundary is None:
        return None

    return ProjectBoundaryOverrideResponse(
        **boundary.model_dump(),
        source_type=string_or_none(boundary_override.source_type),
        source_candidate_id=string_or_none(boundary_override.source_candidate_id),
        note=string_or_none(boundary_override.note),
        updated_at=string_or_none(boundary_override.updated_at),
    )


def _serialize_project_boundary_candidate(
    candidate: ProjectBoundaryCandidate,
) -> ProjectBoundaryCandidateResponse:
    boundary = _serialize_project_boundary(candidate)
    return ProjectBoundaryCandidateResponse(
        **(boundary.model_dump() if boundary is not None else {}),
        candidate_id=candidate.candidate_id,
        display_name=string_or_none(candidate.display_name),
        query=string_or_none(candidate.query),
        review_status=string_or_none(candidate.review_status),
        review_note=string_or_none(candidate.review_note),
        last_reviewed_at=string_or_none(candidate.last_reviewed_at),
    )


def _serialize_project_boundary_candidate_group(
    bundle_group: Any,
) -> ProjectBoundaryCandidateGroupResponse:
    representative = _serialize_project_boundary(bundle_group.representative)
    return ProjectBoundaryCandidateGroupResponse(
        **(representative.model_dump() if representative is not None else {}),
        group_id=bundle_group.group_id,
        geometry_hash=string_or_none(bundle_group.geometry_hash),
        member_count=len(bundle_group.members),
        candidate_ids=[member.candidate_id for member in bundle_group.members],
        selected=bool(bundle_group.selected),
        effective=bool(bundle_group.effective),
        source_backed=bool(bundle_group.source_backed),
        members=[
            ProjectBoundaryCandidateGroupMemberResponse(
                candidate_id=member.candidate_id,
                display_name=string_or_none(member.display_name),
                query=string_or_none(member.query),
                source=string_or_none(member.source),
                source_detail=string_or_none(member.source_detail),
                review_status=string_or_none(member.review_status),
                review_note=string_or_none(member.review_note),
                last_reviewed_at=string_or_none(member.last_reviewed_at),
                is_source_boundary_candidate=member.candidate_id == bundle_group.source_candidate_id,
            )
            for member in bundle_group.members
        ],
    )


def _resolve_effective_boundary(project: Project) -> Any:
    if hasattr(project, "effective_boundary"):
        return getattr(project, "effective_boundary")
    return project.boundary


def _serialize_project_boundary_summary(
    boundary: Any,
) -> ProjectBoundarySummaryResponse | None:
    if boundary is None:
        return None

    geometry_gcj02 = _serialize_boundary_geometry(
        decode_json_object(boundary.geometry_gcj02_json)
    )
    if geometry_gcj02 is None:
        return None

    return ProjectBoundarySummaryResponse(
        source=boundary.source,
        confidence=boundary.confidence,
        geometry_gcj02=geometry_gcj02,
    )


def _serialize_project_note(note: ProjectNoteModel) -> ProjectNoteItem:
    return ProjectNoteItem(
        note_id=note.note_id,
        sort_order=int_or_none(note.sort_order),
        body=note.body,
        created_at=string_or_none(note.created_at),
        updated_at=string_or_none(note.updated_at),
    )


def _serialize_photo_media(raw_item: Any) -> ProjectPhotoMedia | None:
    if not isinstance(raw_item, dict):
        return None

    return ProjectPhotoMedia(
        sort_order=int_or_none(raw_item.get("sort_order")),
        category_code=string_or_none(raw_item.get("category_code")),
        category_name=string_or_none(raw_item.get("category_name")),
        title=string_or_none(raw_item.get("title")),
        page_url=string_or_none(raw_item.get("page_url")),
        viewer_url=string_or_none(raw_item.get("viewer_url")),
        detail_page_url=string_or_none(raw_item.get("detail_page_url")),
        media_file_name=string_or_none(raw_item.get("media_file_name")),
        media_relative_path=string_or_none(raw_item.get("media_relative_path")),
        local_media_url=build_local_media_url(raw_item.get("media_relative_path")),
        media_url=string_or_none(raw_item.get("media_url")),
        source_image_url=string_or_none(raw_item.get("source_image_url")),
        thumbnail_url=string_or_none(raw_item.get("thumbnail_url")),
        source_artifact_path=string_or_none(raw_item.get("source_artifact_path")),
    )


def _serialize_media(project: Project, raw_payload: dict[str, Any]) -> ProjectMediaResponse:
    raw_media = raw_payload.get("media")
    floorplans_from_storage = sorted(
        getattr(project, "floorplans", []),
        key=lambda item: (item.sort_order or 0, item.floorplan_id),
    )
    if floorplans_from_storage:
        floorplans = [serialize_floorplan(item) for item in floorplans_from_storage]
    elif isinstance(raw_media, dict):
        floorplans = [
            serialized
            for serialized in (
                serialize_floorplan_media_item(raw_item)
                for raw_item in raw_media.get("floorplans", [])
            )
            if serialized is not None
        ]
    else:
        floorplans = []

    if not isinstance(raw_media, dict):
        return ProjectMediaResponse(
            floorplan_count=len(floorplans),
            photo_count=0,
            floorplans=floorplans,
            photos=[],
        )

    photos = [
        serialized
        for serialized in (
            _serialize_photo_media(raw_item)
            for raw_item in raw_media.get("photos", [])
        )
        if serialized is not None
    ]
    return ProjectMediaResponse(
        floorplan_count=len(floorplans),
        photo_count=len(photos),
        floorplans=floorplans,
        photos=photos,
    )


def _serialize_room_status_preview_summary(
    raw_summary: Any,
) -> RoomStatusPreviewSummary | None:
    if not isinstance(raw_summary, dict):
        return None
    return RoomStatusPreviewSummary(
        sample_dongid=string_or_none(raw_summary.get("sample_dongid")),
        sample_dongid_source=string_or_none(raw_summary.get("sample_dongid_source")),
        preview_status=string_or_none(raw_summary.get("preview_status")),
        preview_current_building_title=string_or_none(
            raw_summary.get("preview_current_building_title")
        ),
        preview_current_building_summary_text=string_or_none(
            raw_summary.get("preview_current_building_summary_text")
        ),
        project_total_rooms=int_or_none(raw_summary.get("project_total_rooms")),
        building_switch_count=int_or_none(raw_summary.get("building_switch_count")),
        preview_unit_count=int_or_none(raw_summary.get("preview_unit_count")),
        preview_household_count=int_or_none(raw_summary.get("preview_household_count")),
        preview_floor_count=int_or_none(raw_summary.get("preview_floor_count")),
        preview_room_count=int_or_none(raw_summary.get("preview_room_count")),
        preview_status_counts=string_int_map(raw_summary.get("preview_status_counts")),
        preview_first_room_number=string_or_none(raw_summary.get("preview_first_room_number")),
        preview_first_room_area_sqm=float_or_none(raw_summary.get("preview_first_room_area_sqm")),
        preview_first_room_unit_price_yuan_per_sqm=float_or_none(
            raw_summary.get("preview_first_room_unit_price_yuan_per_sqm")
        ),
        preview_first_room_status=string_or_none(raw_summary.get("preview_first_room_status")),
        preview_first_room_status_color=string_or_none(
            raw_summary.get("preview_first_room_status_color")
        ),
        preview_first_room_detail_path=string_or_none(
            raw_summary.get("preview_first_room_detail_path")
        ),
    )


def _serialize_room_status_preview_sample(
    raw_sample: Any,
) -> RoomStatusPreviewSample | None:
    if not isinstance(raw_sample, dict):
        return None
    status_legend = [
        RoomStatusLegendItem(
            label=string_or_none(raw_item.get("label")),
            color=string_or_none(raw_item.get("color")),
        )
        for raw_item in raw_sample.get("status_legend", [])
        if isinstance(raw_item, dict)
    ]
    room_cells = [
        RoomStatusPreviewCell(
            floor_label=string_or_none(raw_item.get("floor_label")),
            column_index=int_or_none(raw_item.get("column_index")),
            unit_name=string_or_none(raw_item.get("unit_name")),
            sale_status=string_or_none(raw_item.get("sale_status")),
            status_color=string_or_none(raw_item.get("status_color")),
            room_number=string_or_none(raw_item.get("room_number")),
            area_text=string_or_none(raw_item.get("area_text")),
            area_sqm=float_or_none(raw_item.get("area_sqm")),
            price_text=string_or_none(raw_item.get("price_text")),
            unit_price_yuan_per_sqm=float_or_none(raw_item.get("unit_price_yuan_per_sqm")),
            secondary_price_text=string_or_none(raw_item.get("secondary_price_text")),
            room_detail_path=string_or_none(raw_item.get("room_detail_path")),
            room_detail_url=string_or_none(raw_item.get("room_detail_url")),
        )
        for raw_item in raw_sample.get("room_cells", [])
        if isinstance(raw_item, dict)
    ]
    return RoomStatusPreviewSample(
        current_building_title=string_or_none(raw_sample.get("current_building_title")),
        current_building_dongid=string_or_none(raw_sample.get("current_building_dongid")),
        current_building_summary_text=string_or_none(
            raw_sample.get("current_building_summary_text")
        ),
        current_building_unit_count=int_or_none(raw_sample.get("current_building_unit_count")),
        current_building_household_count=int_or_none(
            raw_sample.get("current_building_household_count")
        ),
        current_building_floor_count=int_or_none(raw_sample.get("current_building_floor_count")),
        project_total_rooms_text=string_or_none(raw_sample.get("project_total_rooms_text")),
        project_total_rooms=int_or_none(raw_sample.get("project_total_rooms")),
        status_legend=status_legend,
        floor_labels=string_list(raw_sample.get("floor_labels")),
        unit_columns=string_list(raw_sample.get("unit_columns")),
        room_count=int_or_none(raw_sample.get("room_count")),
        status_counts=string_int_map(raw_sample.get("status_counts")),
        room_cells=room_cells,
    )


def _serialize_room_status_preview(
    raw_payload: dict[str, Any],
) -> RoomStatusPreviewResponse | None:
    raw_preview = raw_payload.get("room_status_preview")
    if not isinstance(raw_preview, dict):
        fang_data = raw_payload.get("fang_data")
        if isinstance(fang_data, dict):
            raw_preview = fang_data.get("room_preview")
    if not isinstance(raw_preview, dict):
        return None

    summary = _serialize_room_status_preview_summary(raw_preview.get("summary"))
    sample_preview = _serialize_room_status_preview_sample(raw_preview.get("sample_preview"))
    if summary is None and sample_preview is None:
        return None
    return RoomStatusPreviewResponse(summary=summary, sample_preview=sample_preview)


def _serialize_building_floorplan_summary(
    summary: ProjectBuildingFloorplan,
) -> ProjectBuildingFloorplanSummaryResponse:
    floorplan = getattr(summary, "floorplan", None)
    return ProjectBuildingFloorplanSummaryResponse(
        building_floorplan_id=string_or_none(summary.building_floorplan_id),
        sales_run_id=string_or_none(summary.sales_run_id),
        floorplan_id=string_or_none(summary.floorplan_id),
        source_hxid=string_or_none(summary.source_hxid),
        match_method=string_or_none(summary.match_method),
        layout_name=string_or_none(getattr(floorplan, "layout_name", None)),
        layout_structure=string_or_none(getattr(floorplan, "layout_structure", None)),
        layout_area_text=string_or_none(getattr(floorplan, "layout_area_text", None)),
        available_room_count=int_or_none(summary.available_room_count) or 0,
        sold_room_count=int_or_none(summary.sold_room_count) or 0,
        pending_room_count=int_or_none(summary.pending_room_count) or 0,
        unknown_room_count=int_or_none(summary.unknown_room_count) or 0,
        available_floors=decode_json_text_list(summary.available_floors_json),
        price_text=string_or_none(summary.price_text),
        price_source=string_or_none(summary.price_source),
        updated_at=string_or_none(summary.updated_at),
    )


def _serialize_project_building_room(room: Any) -> ProjectBuildingRoomResponse:
    return ProjectBuildingRoomResponse(
        building_room_id=string_or_none(getattr(room, "building_room_id", None)) or "",
        sales_run_id=string_or_none(getattr(room, "sales_run_id", None)),
        unit_no=string_or_none(getattr(room, "unit_no", None)),
        floor_no=string_or_none(getattr(room, "floor_no", None)),
        room_no=string_or_none(getattr(room, "room_no", None)),
        room_label=string_or_none(getattr(room, "room_label", None)),
        status_code=string_or_none(getattr(room, "status_code", None)),
        status_color=string_or_none(getattr(room, "status_color", None)),
        building_area_text=string_or_none(getattr(room, "building_area_text", None)),
        building_area_sqm=float_or_none(getattr(room, "building_area_sqm", None)),
        source_hxid=string_or_none(getattr(room, "source_hxid", None)),
        room_detail_url=string_or_none(getattr(room, "room_detail_url", None)),
        source_html_path=string_or_none(getattr(room, "source_html_path", None)),
    )


def _room_sort_key(room: Any) -> tuple[float, str, str, str]:
    floor_value = float_or_none(getattr(room, "floor_no", None))
    return (
        -(floor_value if floor_value is not None else -1),
        string_or_none(getattr(room, "unit_no", None)) or "",
        string_or_none(getattr(room, "room_no", None)) or "",
        string_or_none(getattr(room, "building_room_id", None)) or "",
    )


def _select_latest_building_rooms(building: Any) -> list[Any]:
    room_snapshots = list(getattr(building, "room_snapshots", []) or [])
    if not room_snapshots:
        return []

    runs: dict[str, dict[str, Any]] = {}
    for room in room_snapshots:
        sales_run = getattr(room, "sales_run", None)
        if sales_run is None:
            continue
        status = string_or_none(getattr(sales_run, "status", None))
        if status not in {"success", "partial"}:
            continue
        run_id = string_or_none(getattr(room, "sales_run_id", None))
        if run_id is None:
            continue
        bucket = runs.setdefault(
            run_id,
            {
                "capture_time": string_or_none(getattr(sales_run, "capture_time", None)) or "",
                "rooms": [],
            },
        )
        bucket["rooms"].append(room)

    if not runs:
        return []

    latest_run_id = max(
        runs,
        key=lambda run_id: (
            runs[run_id]["capture_time"],
            run_id,
        ),
    )
    latest_rooms = sorted(runs[latest_run_id]["rooms"], key=_room_sort_key)
    overrides = {
        string_or_none(getattr(item, "room_status_override_id", None)): item
        for item in list(getattr(building, "room_status_overrides", []) or [])
        if string_or_none(getattr(item, "room_status_override_id", None))
    }
    if not overrides:
        return latest_rooms

    projected: list[Any] = []
    for room in latest_rooms:
        override = overrides.get(build_room_status_override_id_from_room(room))
        if override is None:
            projected.append(room)
            continue
        projected.append(
            SimpleNamespace(
                building_room_id=getattr(room, "building_room_id", None),
                sales_run_id=getattr(room, "sales_run_id", None),
                unit_no=getattr(room, "unit_no", None),
                floor_no=getattr(room, "floor_no", None),
                room_no=getattr(room, "room_no", None),
                room_label=getattr(room, "room_label", None),
                status_code=getattr(override, "status_code", None),
                status_color=getattr(override, "status_color", None)
                or build_room_status_color(getattr(override, "status_code", None)),
                building_area_text=getattr(room, "building_area_text", None),
                building_area_sqm=getattr(room, "building_area_sqm", None),
                source_hxid=getattr(room, "source_hxid", None),
                room_detail_url=getattr(room, "room_detail_url", None),
                source_html_path=getattr(room, "source_html_path", None),
                raw_room=room,
            )
        )
    return projected


def _serialize_project_buildings(
    project: Project,
    *,
    include_rooms: bool = False,
) -> list[ProjectBuildingResponse]:
    buildings = sorted(
        getattr(project, "buildings", []),
        key=lambda item: (item.sort_order or 0, item.building_name or "", item.building_id),
    )
    serialized: list[ProjectBuildingResponse] = []
    for building in buildings:
        summaries = sorted(
            getattr(building, "floorplan_summaries", []),
            key=lambda item: (
                getattr(item, "available_room_count", 0) * -1,
                getattr(getattr(item, "floorplan", None), "sort_order", 0),
                item.building_floorplan_id,
            ),
        )
        serialized.append(
            ProjectBuildingResponse(
                building_id=building.building_id,
                building_name=string_or_none(building.building_name),
                dongid=string_or_none(building.dongid),
                source_type=string_or_none(building.source_type),
                sort_order=int_or_none(building.sort_order),
                point_longitude_gcj02=float_or_none(building.point_longitude_gcj02),
                point_latitude_gcj02=float_or_none(building.point_latitude_gcj02),
                point_source=string_or_none(building.point_source),
                sales_status_url=string_or_none(building.sales_status_url),
                sale_state=string_or_none(building.sale_state),
                status_note=string_or_none(building.status_note),
                source_note=string_or_none(building.source_note),
                floorplans=[
                    _serialize_building_floorplan_summary(summary)
                    for summary in summaries
                ],
                rooms=[
                    _serialize_project_building_room(room)
                    for room in (_select_latest_building_rooms(building) if include_rooms else [])
                ],
            )
        )
    return serialized


def _build_project_sales_summary_fields(
    project: Project,
    *,
    precomputed_fields: dict[str, int | None] | None = None,
) -> dict[str, int | None]:
    if precomputed_fields is not None:
        return {
            "sales_available_room_count": precomputed_fields.get("sales_available_room_count"),
            "sales_pending_room_count": precomputed_fields.get("sales_pending_room_count"),
            "sales_sold_room_count": precomputed_fields.get("sales_sold_room_count"),
            "sales_unknown_room_count": precomputed_fields.get("sales_unknown_room_count"),
            "sales_total_room_count": precomputed_fields.get("sales_total_room_count"),
            "sales_sold_rate_percent": precomputed_fields.get("sales_sold_rate_percent"),
        }

    counts = {
        "available": 0,
        "pending": 0,
        "sold": 0,
        "unknown": 0,
    }
    has_sales_data = False

    for building in getattr(project, "buildings", []) or []:
        latest_rooms = _select_latest_building_rooms(building)
        if latest_rooms:
            has_sales_data = True
            for room in latest_rooms:
                status_code = normalize_room_status_code(
                    status_code=getattr(room, "status_code", None),
                    status_color=getattr(room, "status_color", None),
                )
                if status_code == "available":
                    counts["available"] += 1
                elif status_code == "pending":
                    counts["pending"] += 1
                elif status_code == "sold":
                    counts["sold"] += 1
                else:
                    counts["unknown"] += 1
            continue

        summaries = list(getattr(building, "floorplan_summaries", []) or [])
        if not summaries:
            continue

        building_has_counts = False
        for summary in summaries:
            available_count = int_or_none(getattr(summary, "available_room_count", None)) or 0
            pending_count = int_or_none(getattr(summary, "pending_room_count", None)) or 0
            sold_count = int_or_none(getattr(summary, "sold_room_count", None)) or 0
            unknown_count = int_or_none(getattr(summary, "unknown_room_count", None)) or 0
            if available_count or pending_count or sold_count or unknown_count:
                building_has_counts = True
            counts["available"] += available_count
            counts["pending"] += pending_count
            counts["sold"] += sold_count
            counts["unknown"] += unknown_count

        has_sales_data = has_sales_data or building_has_counts

    total_count = counts["available"] + counts["pending"] + counts["sold"] + counts["unknown"]
    if not has_sales_data or total_count <= 0:
        return {
            "sales_available_room_count": None,
            "sales_pending_room_count": None,
            "sales_sold_room_count": None,
            "sales_unknown_room_count": None,
            "sales_total_room_count": None,
            "sales_sold_rate_percent": None,
        }

    return {
        "sales_available_room_count": counts["available"],
        "sales_pending_room_count": counts["pending"],
        "sales_sold_room_count": counts["sold"],
        "sales_unknown_room_count": counts["unknown"],
        "sales_total_room_count": total_count,
        "sales_sold_rate_percent": round((counts["sold"] / total_count) * 100),
    }


def serialize_project_list_item(
    project: Project,
    *,
    sales_summary_fields: dict[str, int | None] | None = None,
) -> ProjectListItem:
    return ProjectListItem(
        project_id=project.project_id,
        display_name=project.display_name,
        fang_alias=project.fang_alias,
        district=project.district,
        address=project.address,
        sale_status=project.sale_status,
        house_type_text=project.house_type_text,
        metro_station_name=project.metro_station_name,
        metro_walking_distance_meters=project.metro_walking_distance_meters,
        metro_commute_targets=_serialize_metro_commute_targets(project),
        metro_commute_tianjin_minutes=project.metro_commute_tianjin_minutes,
        metro_commute_tianjinxi_minutes=project.metro_commute_tianjinxi_minutes,
        metro_commute_tianjinbei_minutes=project.metro_commute_tianjinbei_minutes,
        metro_commute_hub_code=project.metro_commute_hub_code,
        metro_commute_minutes=project.metro_commute_minutes,
        metro_commute_summary_text=project.metro_commute_summary_text,
        price_unit_yuan_per_sqm=project.price_unit_yuan_per_sqm,
        price_unit_text=project.price_unit_text,
        price_total_text=project.price_total_text,
        **_build_project_sales_summary_fields(project, precomputed_fields=sales_summary_fields),
        finish_date=project.finish_date,
        finish_year=project.finish_year,
        longitude_gcj02=project.longitude_gcj02,
        latitude_gcj02=project.latitude_gcj02,
        longitude_wgs84=project.longitude_wgs84,
        latitude_wgs84=project.latitude_wgs84,
        boundary_summary=_serialize_project_boundary_summary(_resolve_effective_boundary(project)),
        decision_tag_counts=_serialize_project_decision_tag_counts(project),
    )


def serialize_project_list(
    projects: list[Project],
    *,
    sales_summary_by_project_id: dict[str, dict[str, int | None]] | None = None,
) -> ProjectListResponse:
    items = [
        serialize_project_list_item(
            project,
            sales_summary_fields=(
                sales_summary_by_project_id.get(project.project_id)
                if sales_summary_by_project_id is not None
                else None
            ),
        )
        for project in projects
    ]
    return ProjectListResponse(total=len(items), items=items)


def serialize_project_detail(
    project: Project,
    *,
    include_rooms: bool = True,
    sales_summary_fields: dict[str, int | None] | None = None,
    include_notes: bool = True,
    include_boundary: bool = True,
    include_buildings: bool = True,
    include_media: bool = True,
    include_room_status_preview: bool = True,
) -> ProjectDetailResponse:
    raw_payload = decode_raw_payload(project.raw_payload_json)
    notes = []
    if include_notes:
        notes = sorted(
            getattr(project, "notes", []),
            key=lambda item: (item.sort_order or 0, item.note_id),
        )
    return ProjectDetailResponse(
        project_id=project.project_id,
        display_name=project.display_name,
        edit_revision=project.edit_revision,
        development_name=project.development_name,
        marketing_name=project.marketing_name,
        district=project.district,
        address=project.address,
        longitude=project.longitude,
        latitude=project.latitude,
        longitude_wgs84=project.longitude_wgs84,
        latitude_wgs84=project.latitude_wgs84,
        longitude_gcj02=project.longitude_gcj02,
        latitude_gcj02=project.latitude_gcj02,
        coordinate_system=project.coordinate_system,
        coordinate_status=project.coordinate_status,
        coordinate_source=project.coordinate_source,
        source_baidu_longitude=project.source_baidu_longitude,
        source_baidu_latitude=project.source_baidu_latitude,
        official_latest_issue_date=project.official_latest_issue_date,
        official_permit_count=project.official_permit_count,
        official_sale_area_total=project.official_sale_area_total,
        official_developer_names=decode_json_text_list(project.official_developer_names),
        official_project_names=decode_json_text_list(project.official_project_names),
        official_permit_numbers=decode_json_text_list(project.official_permit_numbers),
        official_usage_types=decode_json_text_list(project.official_usage_types),
        official_sample_bjh=project.official_sample_bjh,
        sale_status=project.sale_status,
        property_type_text=project.property_type_text,
        house_type_text=project.house_type_text,
        metro_station_name=project.metro_station_name,
        metro_walking_distance_meters=project.metro_walking_distance_meters,
        metro_commute_targets=_serialize_metro_commute_targets(project),
        metro_commute_tianjin_minutes=project.metro_commute_tianjin_minutes,
        metro_commute_tianjinxi_minutes=project.metro_commute_tianjinxi_minutes,
        metro_commute_tianjinbei_minutes=project.metro_commute_tianjinbei_minutes,
        metro_commute_hub_code=project.metro_commute_hub_code,
        metro_commute_minutes=project.metro_commute_minutes,
        metro_commute_summary_text=project.metro_commute_summary_text,
        area_min_sqm=project.area_min_sqm,
        area_max_sqm=project.area_max_sqm,
        area_range_text=project.area_range_text,
        price_unit_yuan_per_sqm=project.price_unit_yuan_per_sqm,
        price_unit_text=project.price_unit_text,
        price_total_min_wan=project.price_total_min_wan,
        price_total_max_wan=project.price_total_max_wan,
        price_total_text=project.price_total_text,
        **_build_project_sales_summary_fields(project, precomputed_fields=sales_summary_fields),
        finish_date=project.finish_date,
        finish_year=project.finish_year,
        match_confidence=project.match_confidence,
        match_basis=project.match_basis,
        source_main=project.source_main,
        source_aux=project.source_aux,
        fang_url=project.fang_url,
        fang_alias=project.fang_alias,
        notes=[_serialize_project_note(note) for note in notes],
        boundary=_serialize_project_boundary(_resolve_effective_boundary(project)) if include_boundary else None,
        buildings=_serialize_project_buildings(project, include_rooms=include_rooms) if include_buildings else [],
        media=_serialize_media(project, raw_payload) if include_media else ProjectMediaResponse(),
        room_status_preview=_serialize_room_status_preview(raw_payload) if include_room_status_preview else None,
        decision_tag_counts=_serialize_project_decision_tag_counts(project),
    )


def serialize_project_edit_context(
    *,
    bundle: Any,
) -> ProjectEditContextResponse:
    return ProjectEditContextResponse(
        project_id=bundle.project.project_id,
        display_name=bundle.project.display_name,
        edit_revision=bundle.project.edit_revision,
        current_fields=_serialize_project_edit_fields(bundle.project),
        source_fields=_serialize_project_edit_fields(bundle.source_effective_project),
        current_point=_serialize_project_point(bundle.project),
        source_point=_serialize_project_point(bundle.source_project),
        boundary=_serialize_project_boundary(bundle.effective_boundary),
        source_boundary=_serialize_project_boundary(bundle.source_boundary),
        boundary_draft=_serialize_project_boundary(bundle.boundary_draft),
        active_boundary_override=_serialize_project_boundary_override(bundle.boundary_override),
        selected_boundary_group_id=string_or_none(bundle.selected_boundary_group_id),
        selected_boundary_candidate_id=string_or_none(bundle.selected_boundary_candidate_id),
        buildings=_serialize_project_buildings(bundle.project),
        boundary_candidates=[
            _serialize_project_boundary_candidate(candidate)
            for candidate in bundle.boundary_candidates
        ],
        boundary_candidate_groups=[
            _serialize_project_boundary_candidate_group(group)
            for group in bundle.boundary_candidate_groups
        ],
    )
