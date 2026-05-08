from __future__ import annotations

import json
from pathlib import Path

from tj_house_backend.config import BackendSettings
from tj_house_backend.database import create_engine_from_settings, create_session_factory
from tj_house_backend.demo_import import import_demo_dataset
from tj_house_backend.models import Project, ProjectPointOverride
from tj_house_backend.project_edit_session_service import save_project_edit_session
from tj_house_backend.project_note_editing import (
    add_project_note,
    delete_project_note,
    update_project_note,
)
from tj_house_backend.project_read_models import (
    read_project_detail_response,
    read_project_edit_context_response,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _line_count(path: Path) -> int:
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for _ in handle)


def _write_demo_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "display_name": "项目一",
                    "district": "河东区",
                    "longitude": 117.200001,
                    "latitude": 39.100001,
                    "longitude_wgs84": 117.200001,
                    "latitude_wgs84": 39.100001,
                    "longitude_gcj02": 117.206401,
                    "latitude_gcj02": 39.101101,
                    "official_developer_names": ["开发商甲"],
                    "official_permit_numbers": ["2026-0001"],
                    "official_project_names": ["项目一1号楼"],
                    "official_usage_types": ["住宅"],
                    "sale_status": "在售",
                    "source_main": "fang",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _seed_session_factory(tmp_path: Path):
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=None,
        database_path=settings.database_path,
    )
    return session_factory


def test_workbench_refactor_guardrails_keep_extracted_boundaries_in_place() -> None:
    repo_root = _repo_root()

    line_caps = {
        repo_root / "app/frontend/src/App.jsx": 4000,
        repo_root / "app/frontend/src/components/ProjectDetailCard.jsx": 4300,
        repo_root / "app/backend/src/tj_house_backend/main.py": 120,
        repo_root / "app/backend/src/tj_house_backend/project_editing.py": 1500,
        repo_root / "app/backend/src/tj_house_backend/project_serialization.py": 900,
        repo_root / "app/backend/src/tj_house_backend/floorplan_serialization.py": 700,
    }

    for path, max_lines in line_caps.items():
        assert _line_count(path) <= max_lines, f"{path} exceeded {max_lines} lines"

    app_source = (
        repo_root / "app/frontend/src/App.jsx"
    ).read_text(encoding="utf-8")
    assert "useProjectDetailCache" in app_source
    assert "useEditLeaseController" in app_source
    assert "useProjectEditSession" in app_source
    assert "useBuildingSalesController" in app_source
    assert "useWorkbenchSessionRestore" in app_source

    detail_source = (
        repo_root / "app/frontend/src/components/ProjectDetailCard.jsx"
    ).read_text(encoding="utf-8")
    assert "ProjectOverviewSection" in detail_source
    assert "ProjectNotesSection" in detail_source
    assert "FloorplanSummarySection" in detail_source
    assert "FloorplanOverlayPanel" in detail_source
    assert "buildFloorplanDerivedState" in detail_source
    assert "useProjectDetailFloorplanState" in detail_source

    main_source = (
        repo_root / "app/backend/src/tj_house_backend/main.py"
    ).read_text(encoding="utf-8")
    assert "create_health_media_router" in main_source
    assert "create_edit_lease_router" in main_source
    assert "create_projects_router" in main_source
    assert "create_building_sales_router" in main_source
    assert "create_floorplans_router" in main_source

    for relative_path in (
        "app/backend/src/tj_house_backend/project_read_models.py",
        "app/backend/src/tj_house_backend/project_note_editing.py",
        "app/backend/src/tj_house_backend/project_edit_session_service.py",
        "app/backend/src/tj_house_backend/project_serialization.py",
        "app/backend/src/tj_house_backend/floorplan_read_models.py",
        "app/backend/src/tj_house_backend/floorplan_serialization.py",
        "app/backend/src/tj_house_backend/serializer_common.py",
        "app/backend/src/tj_house_backend/routers/health_media.py",
        "app/backend/src/tj_house_backend/routers/edit_lease.py",
        "app/backend/src/tj_house_backend/routers/projects.py",
        "app/backend/src/tj_house_backend/routers/building_sales.py",
        "app/backend/src/tj_house_backend/routers/floorplans.py",
        "app/frontend/src/lib/projectDetailCache.js",
        "app/frontend/src/lib/useEditLeaseController.js",
        "app/frontend/src/lib/useProjectEditSession.js",
        "app/frontend/src/lib/useBuildingSalesController.js",
        "app/frontend/src/lib/useWorkbenchSessionRestore.js",
        "app/frontend/src/components/projectDetail/ProjectOverviewSection.jsx",
        "app/frontend/src/components/projectDetail/ProjectNotesSection.jsx",
        "app/frontend/src/components/projectDetail/FloorplanSummarySection.jsx",
        "app/frontend/src/components/projectDetail/FloorplanOverlayPanel.jsx",
    ):
        assert (repo_root / relative_path).is_file(), f"missing extracted module: {relative_path}"


def test_project_read_models_return_expected_detail_and_edit_context(tmp_path: Path) -> None:
    session_factory = _seed_session_factory(tmp_path)

    with session_factory() as session:
        detail = read_project_detail_response(session, project_id="project-1")
        edit_context = read_project_edit_context_response(session, project_id="project-1")

    assert detail is not None
    assert detail.project_id == "project-1"
    assert detail.display_name == "项目一"
    assert detail.longitude_gcj02 == 117.206401
    assert detail.latitude_gcj02 == 39.101101

    assert edit_context is not None
    assert edit_context.project_id == "project-1"
    assert edit_context.current_fields.display_name == "项目一"
    assert edit_context.source_fields.display_name == "项目一"
    assert edit_context.current_point.longitude_gcj02 == 117.206401
    assert edit_context.current_point.latitude_gcj02 == 39.101101


def test_project_note_editing_service_round_trip_updates_detail_and_revision(
    tmp_path: Path,
) -> None:
    session_factory = _seed_session_factory(tmp_path)

    with session_factory.begin() as session:
        note = add_project_note(session, project_id="project-1", body="首条笔记")
        detail_after_add = read_project_detail_response(session, project_id="project-1")
        assert detail_after_add is not None
        assert [item.body for item in detail_after_add.notes] == ["首条笔记"]
        assert session.get(Project, "project-1").edit_revision == 0

        update_project_note(
            session,
            project_id="project-1",
            note_id=note.note_id,
            body="更新后的笔记",
        )
        detail_after_update = read_project_detail_response(session, project_id="project-1")
        assert detail_after_update is not None
        assert [item.body for item in detail_after_update.notes] == ["更新后的笔记"]
        assert session.get(Project, "project-1").edit_revision == 1

        delete_project_note(session, project_id="project-1", note_id=note.note_id)
        detail_after_delete = read_project_detail_response(session, project_id="project-1")
        assert detail_after_delete is not None
        assert detail_after_delete.notes == []
        assert session.get(Project, "project-1").edit_revision == 2


def test_project_edit_session_service_persists_field_point_and_building_changes(
    tmp_path: Path,
) -> None:
    session_factory = _seed_session_factory(tmp_path)

    with session_factory.begin() as session:
        bundle = save_project_edit_session(
            session,
            project_id="project-1",
            field_overrides={
                "display_name": "项目一（修订）",
                "metro_station_name": "顺驰桥",
                "metro_walking_distance_meters": 468,
                "metro_commute_hub_code": "tj",
                "metro_commute_minutes": 17,
            },
            point_draft={
                "longitude_gcj02": 117.306401,
                "latitude_gcj02": 39.201101,
            },
            building_point_drafts=[
                {
                    "building_id": "draft-building-1",
                    "building_name": "测试1#",
                    "is_new": True,
                    "longitude_gcj02": 117.306501,
                    "latitude_gcj02": 39.201201,
                }
            ],
            boundary_draft=None,
            clear_boundary_draft=False,
            selected_boundary_group_id=None,
            deleted_boundary_group_ids=[],
            selected_boundary_candidate_id=None,
            deleted_boundary_candidate_ids=[],
        )
        detail = read_project_detail_response(session, project_id="project-1")
        edit_context = read_project_edit_context_response(session, project_id="project-1")
        point_override = session.get(ProjectPointOverride, "project-1")

    assert bundle.project.display_name == "项目一（修订）"
    assert bundle.project.metro_commute_summary_text == "顺驰桥 468m/天津 23min"
    assert bundle.project.edit_revision == 1
    assert any(building.building_name == "测试1#" for building in bundle.project.buildings)

    assert point_override is not None
    assert point_override.longitude_gcj02 == 117.306401
    assert point_override.latitude_gcj02 == 39.201101

    assert detail is not None
    assert detail.display_name == "项目一（修订）"
    assert detail.metro_commute_summary_text == "顺驰桥 468m/天津 23min"
    assert detail.longitude_gcj02 == 117.306401
    assert detail.latitude_gcj02 == 39.201101

    assert edit_context is not None
    assert edit_context.current_fields.display_name == "项目一（修订）"
    assert edit_context.current_fields.metro_station_name == "顺驰桥"
    assert edit_context.current_fields.metro_walking_distance_meters == 468
    assert [item.model_dump() for item in edit_context.current_fields.metro_commute_targets] == [
        {
            "target_code": "tj",
            "target_label": "天津",
            "commute_minutes": 17,
        }
    ]
    assert edit_context.current_fields.metro_commute_hub_code == "tj"
    assert edit_context.current_fields.metro_commute_minutes == 17
    assert edit_context.current_point.longitude_gcj02 == 117.306401
    assert edit_context.current_point.latitude_gcj02 == 39.201101
    assert any(building.building_name == "测试1#" for building in edit_context.buildings)
