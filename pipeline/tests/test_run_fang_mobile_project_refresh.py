from __future__ import annotations

import argparse
from pathlib import Path
import sys

from sqlalchemy.orm import Session


REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (
    REPO_ROOT / "pipeline" / "scripts",
    REPO_ROOT / "pipeline" / "src",
    REPO_ROOT / "app" / "backend" / "src",
):
    path_text = str(candidate)
    if path_text not in sys.path:
        sys.path.insert(0, path_text)

import run_fang_mobile_project_refresh as refresh  # noqa: E402
from tj_house_backend.config import BackendSettings  # noqa: E402
from tj_house_backend.database import (  # noqa: E402
    create_engine_from_settings,
    create_session_factory,
    initialize_database,
)
from tj_house_backend.models import (  # noqa: E402
    Project,
    ProjectBuilding,
    ProjectBuildingRoom,
    ProjectBuildingSalesRun,
)


def _build_args(**overrides: object) -> argparse.Namespace:
    payload: dict[str, object] = {
        "project": "project-1",
        "browser_state": None,
        "db_path": None,
        "demo_json_path": None,
        "media_root": None,
        "output_root": str(REPO_ROOT / "tmp"),
        "city": None,
        "sales_stage": refresh.STAGE_ENABLED,
        "floorplan_stage": refresh.STAGE_DISABLED,
        "sales_mode": refresh.SALES_MODE_ANONYMOUS,
        "overview_delay_seconds": None,
        "project_detail_delay_seconds": refresh.DEFAULT_PROJECT_DETAIL_DELAY_SECONDS,
        "building_delay_seconds": None,
        "building_cooldown_every": None,
        "building_cooldown_seconds": None,
        "floorplan_delay_seconds": refresh.DEFAULT_FLOORPLAN_DELAY_SECONDS,
        "authenticated_guard_max_differing_rooms": (
            refresh.DEFAULT_AUTHENTICATED_GUARD_MAX_DIFFERING_ROOMS
        ),
        "timeout_seconds": 30.0,
    }
    payload.update(overrides)
    return argparse.Namespace(**payload)


def test_validate_args_allows_anonymous_floorplan_only_without_browser_state() -> None:
    args = _build_args(
        sales_stage=refresh.STAGE_DISABLED,
        floorplan_stage=refresh.STAGE_ENABLED,
        sales_mode=refresh.SALES_MODE_ANONYMOUS,
        browser_state=None,
    )

    refresh._validate_args(args)


def test_validate_args_requires_browser_state_for_authenticated_floorplan_only() -> None:
    args = _build_args(
        sales_stage=refresh.STAGE_DISABLED,
        floorplan_stage=refresh.STAGE_ENABLED,
        sales_mode=refresh.SALES_MODE_AUTHENTICATED,
        browser_state=None,
    )

    try:
        refresh._validate_args(args)
    except ValueError as exc:
        assert "browser-state" in str(exc)
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("expected authenticated floorplan-only mode to require browser-state")


def test_resolve_project_city_slug_uses_project_and_existing_urls() -> None:
    project = refresh.ResolvedProject(
        project_id="fang-1110130049",
        display_name="项目一",
        sale_status="在售",
        fang_url="https://tj.newhouse.fang.com/loupan/1110130049.htm",
        fang_alias=None,
        marketing_name=None,
        development_name=None,
        raw_payload={},
        from_database=True,
    )

    resolved = refresh._resolve_project_city_slug(
        project,
        requested_city=None,
        raw_payload={},
        existing_buildings=[
            {
                "sales_status_url": "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/",
            }
        ],
        raw_floorplans=[],
    )

    assert resolved == "tj"


def test_resolve_project_city_slug_requires_explicit_city_when_no_url_is_available() -> None:
    project = refresh.ResolvedProject(
        project_id="project-1",
        display_name="项目一",
        sale_status="在售",
        fang_url=None,
        fang_alias=None,
        marketing_name=None,
        development_name=None,
        raw_payload={},
        from_database=True,
    )

    try:
        refresh._resolve_project_city_slug(
            project,
            requested_city=None,
            raw_payload={},
            existing_buildings=[],
            raw_floorplans=[],
        )
    except ValueError as exc:
        assert "pass --city explicitly" in str(exc)
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("expected missing city inference to fail")


def test_collect_existing_latest_sales_project_record_uses_latest_sales_run(tmp_path: Path) -> None:
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    initialize_database(engine, settings.database_path)

    with Session(engine) as session:
        session.add(Project.from_demo_record({"project_id": "project-1", "display_name": "项目一"}))
        session.add(
            ProjectBuilding(
                building_id="project-1:building:10",
                project_id="project-1",
                building_name="10#",
                dongid="172054",
                sort_order=0,
            )
        )
        session.add(
            ProjectBuildingSalesRun(
                sales_run_id="project-1:sales-run:20260409000100",
                project_id="project-1",
                source_name="fang-mobile-sales-anonymous",
                capture_time="2026-04-09T00:01:00Z",
                status="partial",
            )
        )
        session.add(
            ProjectBuildingRoom(
                building_room_id="project-1:building:10:older",
                sales_run_id="project-1:sales-run:20260409000100",
                project_id="project-1",
                building_id="project-1:building:10",
                building_name="10#",
                dongid="172054",
                floor_no="10",
                room_no="1002",
                room_label="10#-1002",
                source_hxid="older-hxid",
                building_area_text="89㎡",
                building_area_sqm=89.0,
            )
        )
        session.add(
            ProjectBuildingSalesRun(
                sales_run_id="project-1:sales-run:20260409010100",
                project_id="project-1",
                source_name="fang-mobile-sales-anonymous",
                capture_time="2026-04-09T01:01:00Z",
                status="partial",
            )
        )
        session.add(
            ProjectBuildingRoom(
                building_room_id="project-1:building:10:newer-a",
                sales_run_id="project-1:sales-run:20260409010100",
                project_id="project-1",
                building_id="project-1:building:10",
                building_name="10#",
                dongid="172054",
                floor_no="18",
                room_no="1802",
                room_label="10#-1802",
                source_hxid="newer-hxid-a",
                building_area_text="89㎡",
                building_area_sqm=89.0,
            )
        )
        session.add(
            ProjectBuildingRoom(
                building_room_id="project-1:building:10:newer-b",
                sales_run_id="project-1:sales-run:20260409010100",
                project_id="project-1",
                building_id="project-1:building:10",
                building_name="10#",
                dongid="172054",
                floor_no="19",
                room_no="1902",
                room_label="10#-1902",
                source_hxid="newer-hxid-b",
                building_area_text="105㎡",
                building_area_sqm=105.0,
            )
        )
        session.commit()

    payload = refresh._collect_existing_latest_sales_project_record(session_factory, "project-1")

    assert payload is not None
    assert payload["sales_runs"][0]["sales_run_id"] == "project-1:sales-run:20260409010100"
    assert [
        room["source_hxid"]
        for room in payload["sales_runs"][0]["buildings"][0]["rooms"]
    ] == ["newer-hxid-a", "newer-hxid-b"]


def test_authenticated_sales_replacement_guard_allows_small_room_differences() -> None:
    existing = {
        "sales_runs": [
            {
                "source_name": "fang-mobile-sales-anonymous",
                "buildings": [
                    {
                        "rooms": [
                            {
                                "dongid": "172054",
                                "floor_no": "18",
                                "room_no": "1802",
                                "room_label": "10#-1802",
                                "status_code": "available",
                                "source_hxid": "hx-89",
                                "building_area_sqm": 89.0,
                            },
                            {
                                "dongid": "172054",
                                "floor_no": "19",
                                "room_no": "1902",
                                "room_label": "10#-1902",
                                "status_code": "sold",
                                "source_hxid": "hx-105",
                                "building_area_sqm": 105.0,
                            },
                        ]
                    }
                ],
            }
        ]
    }
    candidate = {
        "sales_runs": [
            {
                "source_name": "fang-mobile-sales-authenticated",
                "buildings": [
                    {
                        "rooms": [
                            {
                                "dongid": "172054",
                                "floor_no": "18",
                                "room_no": "1802",
                                "room_label": "10#-1802",
                                "status_code": "available",
                                "source_hxid": "hx-89",
                                "building_area_sqm": 89.0,
                            },
                            {
                                "dongid": "172054",
                                "floor_no": "20",
                                "room_no": "2002",
                                "room_label": "10#-2002",
                                "status_code": "available",
                                "source_hxid": "hx-105",
                                "building_area_sqm": 105.0,
                            },
                        ]
                    }
                ],
            }
        ]
    }

    guard = refresh._build_authenticated_sales_replacement_guard(
        existing_project_record=existing,
        candidate_project_record=candidate,
        max_differing_rooms=1,
    )

    assert guard["action"] == "replace"
    assert guard["existing_only_room_count"] == 1
    assert guard["candidate_only_room_count"] == 1
    assert guard["difference_count_total"] == 1


def test_authenticated_sales_replacement_guard_blocks_large_room_differences() -> None:
    existing = {
        "sales_runs": [
            {
                "source_name": "fang-mobile-sales-anonymous",
                "buildings": [
                    {
                        "rooms": [
                            {
                                "dongid": "172054",
                                "floor_no": "18",
                                "room_no": "1802",
                                "room_label": "10#-1802",
                                "status_code": "available",
                                "source_hxid": "hx-89",
                                "building_area_sqm": 89.0,
                            },
                            {
                                "dongid": "172054",
                                "floor_no": "19",
                                "room_no": "1902",
                                "room_label": "10#-1902",
                                "status_code": "sold",
                                "source_hxid": "hx-105",
                                "building_area_sqm": 105.0,
                            },
                            {
                                "dongid": "172054",
                                "floor_no": "20",
                                "room_no": "2002",
                                "room_label": "10#-2002",
                                "status_code": "sold",
                                "source_hxid": "hx-105",
                                "building_area_sqm": 105.0,
                            },
                        ]
                    }
                ],
            }
        ]
    }
    candidate = {
        "sales_runs": [
            {
                "source_name": "fang-mobile-sales-authenticated",
                "buildings": [
                    {
                        "rooms": [
                            {
                                "dongid": "172054",
                                "floor_no": "18",
                                "room_no": "1802",
                                "room_label": "10#-1802",
                                "status_code": "sold",
                                "source_hxid": "hx-89",
                                "building_area_sqm": 89.0,
                            }
                        ]
                    }
                ],
            }
        ]
    }

    guard = refresh._build_authenticated_sales_replacement_guard(
        existing_project_record=existing,
        candidate_project_record=candidate,
        max_differing_rooms=1,
    )

    assert guard["action"] == "blocked"
    assert guard["reason"] == "too_many_room_differences"
    assert guard["overlap_mismatch_room_count"] == 1
    assert guard["existing_only_room_count"] == 2
    assert guard["difference_count_total"] == 3


def test_room_compare_key_prefers_detail_url_when_available() -> None:
    room = {
        "dongid": "169652",
        "unit_no": "1 单元",
        "floor_no": "10",
        "room_no": "1001",
        "room_label": "3#-1 单元-10-1001",
        "room_detail_url": "https://m.fang.com/xf/tj/1110130041_37.htm",
    }

    key = refresh._build_room_compare_key(room)

    assert key == "url|https://m.fang.com/xf/tj/1110130041_37.htm"
