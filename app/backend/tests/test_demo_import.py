from __future__ import annotations

import json
import sqlite3
from http.client import IncompleteRead
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tj_house_backend.config import BackendSettings
from tj_house_backend.database import (
    create_engine_from_settings,
    create_session_factory,
    initialize_database,
)
from tj_house_backend.demo_import import import_demo_dataset, import_project_supplements
from tj_house_backend.floorplan_media_repair import repair_floorplan_media_references
from tj_house_backend.models import (
    Development,
    ManualOverride,
    Permit,
    Project,
    ProjectBoundary,
    ProjectBoundaryCandidate,
    ProjectBoundaryOverride,
    ProjectBuilding,
    ProjectBuildingFloorplan,
    ProjectBuildingRoom,
    ProjectBuildingSalesRun,
    ProjectFloorplan,
    ProjectFloorplanImage,
    ProjectFloorplanMobileSupplement,
    ProjectFloorplanMetric,
    ProjectFloorplanNote,
    ProjectFloorplanPhoto,
    ProjectPointCandidate,
    ProjectPointOverride,
    SourceValue,
)
from tj_house_backend.project_edit_session_service import save_project_edit_session


def _build_demo_records() -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "display_name": "项目一",
            "development_name": "项目一开发名",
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
            "official_latest_issue_date": "2026-03-01",
            "sale_status": "在售",
            "source_main": "official_2025plus",
        },
        {
            "project_id": "project-2",
            "display_name": "项目二",
            "district": "南开区",
            "longitude": 117.300001,
            "latitude": 39.200001,
            "longitude_wgs84": 117.300001,
            "latitude_wgs84": 39.200001,
            "longitude_gcj02": 117.306401,
            "latitude_gcj02": 39.201101,
            "sale_status": "在售",
            "source_main": "fang",
        },
    ]


def _build_boundary_records() -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "boundary_type": "project_polygon",
            "source": "baidu_consumer_page",
            "source_detail": "window.innerPoints",
            "confidence": "high",
            "captured_at": "2026-03-31",
            "source_artifact_path": "pipeline/artifacts/preserved_runs/baidu-boundary-probe-cdp/sample",
            "notes": ["raw-baidu-geometry-preserved"],
            "geometry_gcj02": {
                "coordinate_system": "gcj02",
                "point_count": 4,
                "closed": True,
                "bbox": {
                    "min_lng": 117.20,
                    "max_lng": 117.21,
                    "min_lat": 39.10,
                    "max_lat": 39.11,
                },
                "points": [
                    {"lng": 117.20, "lat": 39.10},
                    {"lng": 117.21, "lat": 39.10},
                    {"lng": 117.21, "lat": 39.11},
                    {"lng": 117.20, "lat": 39.10},
                ],
            },
            "geometry_wgs84": {
                "coordinate_system": "wgs84",
                "point_count": 4,
                "closed": True,
                "bbox": {
                    "min_lng": 117.19,
                    "max_lng": 117.20,
                    "min_lat": 39.09,
                    "max_lat": 39.10,
                },
                "points": [
                    {"lng": 117.19, "lat": 39.09},
                    {"lng": 117.20, "lat": 39.09},
                    {"lng": 117.20, "lat": 39.10},
                    {"lng": 117.19, "lat": 39.09},
                ],
            },
            "geometry_bd09ll": {
                "coordinate_system": "bd09ll",
                "point_count": 4,
                "closed": True,
                "bbox": {
                    "min_lng": 117.206,
                    "max_lng": 117.216,
                    "min_lat": 39.106,
                    "max_lat": 39.116,
                },
                "points": [
                    {"lng": 117.206, "lat": 39.106},
                    {"lng": 117.216, "lat": 39.106},
                    {"lng": 117.216, "lat": 39.116},
                    {"lng": 117.206, "lat": 39.106},
                ],
            },
            "geometry_bd_mercator": {
                "coordinate_system": "baidu-mercator",
                "point_count": 4,
                "closed": True,
                "bbox": {
                    "min_lng": 13050000.0,
                    "max_lng": 13051000.0,
                    "min_lat": 4716000.0,
                    "max_lat": 4717000.0,
                },
                "points": [
                    {"lng": 13050000.0, "lat": 4716000.0},
                    {"lng": 13051000.0, "lat": 4716000.0},
                    {"lng": 13051000.0, "lat": 4717000.0},
                    {"lng": 13050000.0, "lat": 4716000.0},
                ],
            },
        }
    ]


def _build_point_override_records() -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "status": "accepted",
            "longitude": 117.400001,
            "latitude": 39.400001,
            "longitude_wgs84": 117.400001,
            "latitude_wgs84": 39.400001,
            "longitude_gcj02": 117.406401,
            "latitude_gcj02": 39.401101,
            "coordinate_system": "wgs84",
            "coordinate_status": "accepted_override",
            "coordinate_source": "amap_web_service_override",
            "selected_query": "项目一别名",
            "selected_title": "项目一小区",
        }
    ]


def _build_point_candidate_records() -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "query": "项目一别名",
            "query_source": "alias",
            "source_api": "amap_jsapi_alias_batch",
            "amap_id": "B0TESTP1",
            "title": "项目一小区",
            "category_text": "商务住宅;住宅区;住宅小区",
            "address": "天津市河东区项目一地址",
            "district_text": "河东区",
            "longitude_gcj02": 117.406401,
            "latitude_gcj02": 39.401101,
            "longitude_wgs84": 117.400001,
            "latitude_wgs84": 39.400001,
            "drift_distance_meters": 12.5,
            "classification": "review_large_drift",
            "is_sales_center": False,
            "is_auxiliary_poi": False,
            "is_residential_candidate": True,
            "query_matches_title": False,
            "source_run_id": "20260401T031849Z",
            "source_artifact_path": "pipeline/artifacts/project_point_reconciliation/20260401T031849Z",
            "raw_item": {
                "id": "B0TESTP1",
                "name": "项目一小区",
                "type": "商务住宅;住宅区;住宅小区",
                "location": "117.406401,39.401101",
            },
        },
        {
            "project_id": "project-1",
            "query": "项目一别名",
            "query_source": "alias",
            "source_api": "amap_jsapi_alias_batch",
            "amap_id": "B0TESTP2",
            "title": "项目一营销中心",
            "category_text": "商务住宅;售楼处;营销中心",
            "address": "天津市河东区项目一营销中心",
            "district_text": "河东区",
            "longitude_gcj02": 117.306401,
            "latitude_gcj02": 39.301101,
            "longitude_wgs84": 117.300001,
            "latitude_wgs84": 39.300001,
            "drift_distance_meters": 50.0,
            "classification": "review_large_drift",
            "is_sales_center": True,
            "is_auxiliary_poi": False,
            "is_residential_candidate": False,
            "query_matches_title": False,
            "source_run_id": "20260401T031849Z",
            "source_artifact_path": "pipeline/artifacts/project_point_reconciliation/20260401T031849Z",
            "raw_item": {
                "id": "B0TESTP2",
                "name": "项目一营销中心",
                "type": "商务住宅;售楼处;营销中心",
                "location": "117.306401,39.301101",
            },
        },
    ]


def _build_boundary_alias_records() -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "display_name": "项目一",
            "query": "项目一别名",
            "boundary_type": "project_polygon",
            "source": "amap_consumer_page",
            "source_detail": "outline-polygon",
            "confidence": "medium",
            "captured_at": "2026-04-01",
            "source_artifact_path": "pipeline/artifacts/project_boundary_alias_compare/sample",
            "notes": ["alias-derived"],
            "geometry_gcj02": {
                "coordinate_system": "gcj02",
                "point_count": 5,
                "closed": True,
                "bbox": {
                    "min_lng": 117.205,
                    "max_lng": 117.216,
                    "min_lat": 39.105,
                    "max_lat": 39.116,
                },
                "points": [
                    {"lng": 117.205, "lat": 39.105},
                    {"lng": 117.216, "lat": 39.105},
                    {"lng": 117.216, "lat": 39.116},
                    {"lng": 117.210, "lat": 39.116},
                    {"lng": 117.205, "lat": 39.105},
                ],
            },
        }
    ]


def _build_demo_record_with_floorplans() -> dict[str, object]:
    record = _build_demo_records()[0]
    record["media"] = {
        "floorplans": [
            {
                "sort_order": 0,
                "layout_name": "A户型",
                "layout_structure": "3室2厅2卫",
                "layout_area_text": "建面 89㎡",
                "layout_area_sqm": 89.0,
                "media_file_name": "layout-a.png",
                "media_relative_path": "fang-demo/floorplans/project-1/layout-a.png",
                "image_items": [
                    {
                        "kind": "layout",
                        "label": "户型图",
                        "sort_order": 1,
                        "media_file_name": "layout-a.png",
                        "media_relative_path": "fang-demo/floorplans/project-1/layout-a.png",
                        "media_url": "/media/fang-demo/floorplans/project-1/layout-a.png",
                    }
                ],
            }
        ]
    }
    return record


def _build_floorplan_enrichment_records(
    *,
    image_source_path: Path,
) -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "floorplans": [
                {
                    "source_hxid": "132247",
                    "layout_area_sqm": 89.0,
                    "orientation_text": "南北",
                    "entry_area_text": "81.9㎡",
                    "total_area_text": "96.8㎡",
                    "mobile_detail_url": "https://m.fang.com/xf/tj/1110130049/132247.htm",
                    "mobile_detail_source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-floorplan-enrichment/demo",
                    "metrics": [
                        {
                            "group_key": "space",
                            "metric_key": "living_room_width",
                            "label": "客厅开间",
                            "value_text": "3.6米",
                            "sort_order": 0,
                            "source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-floorplan-enrichment/demo",
                            "extra": {"unit": "m"},
                        }
                    ],
                    "image_items": [
                        {
                            "kind": "space_ruler",
                            "label": "空间尺寸图",
                            "sort_order": 2,
                            "media_file_name": "space-ruler.png",
                            "media_relative_path": "fang-mobile/floorplans/project-1/space-ruler.png",
                            "media_url": "/media/fang-mobile/floorplans/project-1/space-ruler.png",
                            "source_image_url": "https://img.example.test/space-ruler-big.png",
                            "thumbnail_url": "https://img.example.test/space-ruler-thumb.png",
                            "source_artifact_path": str(image_source_path),
                        }
                    ],
                }
            ],
        }
    ]


def _build_building_sales_records() -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "buildings": [
                {
                    "building_id": "project-1:building:10",
                    "building_name": "10#",
                    "dongid": "172054",
                    "sales_status_url": "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/",
                    "sort_order": 0,
                    "point_longitude_gcj02": 117.2065,
                    "point_latitude_gcj02": 39.1012,
                    "point_source": "manual",
                }
            ],
            "sales_runs": [
                {
                    "sales_run_id": "project-1:sales-run:20260407",
                    "source_name": "fang_mobile_houseprice",
                    "capture_time": "2026-04-07T10:00:00Z",
                    "source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo",
                    "status": "success",
                    "buildings": [
                        {
                            "building_id": "project-1:building:10",
                            "building_name": "10#",
                            "dongid": "172054",
                            "sales_status_url": "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/",
                            "rooms": [
                                {
                                    "room_label": "10#-1单元-18-1802",
                                    "unit_no": "1单元",
                                    "floor_no": "18",
                                    "room_no": "1802",
                                    "status_code": "unsold",
                                    "status_color": "#33CC00",
                                    "building_area_text": "89.01㎡",
                                    "building_area_sqm": 89.01,
                                    "source_hxid": "132247",
                                    "room_detail_url": "https://m.fang.com/xf/tj/1110130049_154.htm",
                                    "source_html_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo/raw_pages/houseprice/1110130049/172054.html",
                                },
                                {
                                    "room_label": "10#-1单元-17-1702",
                                    "unit_no": "1单元",
                                    "floor_no": "17",
                                    "room_no": "1702",
                                    "status_code": "sold",
                                    "status_color": "#FF0000",
                                    "building_area_text": "89.01㎡",
                                    "building_area_sqm": 89.01,
                                    "source_hxid": "132247",
                                    "room_detail_url": "https://m.fang.com/xf/tj/1110130049_155.htm",
                                    "source_html_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo/raw_pages/houseprice/1110130049/172054.html",
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    ]


def _build_phased_building_sales_records(
    *,
    sales_run_id: str,
    source_name: str,
    status: str,
    capture_time: str,
    include_sales_status_url: bool,
    rooms: list[dict[str, object]],
) -> list[dict[str, object]]:
    building_record: dict[str, object] = {
        "building_id": "project-1:building:10",
        "building_name": "10#",
        "dongid": "172054",
        "sort_order": 0,
        "point_longitude_gcj02": 117.2065,
        "point_latitude_gcj02": 39.1012,
        "point_source": "manual",
    }
    if include_sales_status_url:
        building_record["sales_status_url"] = (
            "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/"
        )

    sales_run_building = dict(building_record)
    sales_run_building["rooms"] = rooms

    return [
        {
            "project_id": "project-1",
            "buildings": [building_record],
            "sales_runs": [
                {
                    "sales_run_id": sales_run_id,
                    "source_name": source_name,
                    "capture_time": capture_time,
                    "source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo",
                    "status": status,
                    "buildings": [sales_run_building],
                }
            ],
        }
    ]


def _build_new_floorplan_enrichment_records(
    *,
    image_source_path: Path,
) -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "floorplans": [
                {
                    "source_hxid": "132248",
                    "layout_name": "B户型",
                    "room_text": "4室2厅2卫",
                    "layout_area_text": "建面 105㎡",
                    "layout_area_sqm": 105.0,
                    "orientation_text": "南",
                    "entry_area_text": "95.0㎡",
                    "total_area_text": "110.0㎡",
                    "sale_status": "在售",
                    "building_distribution_text": "10#",
                    "building_distribution": ["10#"],
                    "mobile_detail_url": "https://m.fang.com/xf/tj/1110130049/132248.htm",
                    "mobile_detail_source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-floorplan-enrichment/demo",
                    "metrics": [
                        {
                            "group_key": "space",
                            "metric_key": "master_bedroom_width",
                            "label": "主卧开间",
                            "value_text": "3.8米",
                            "sort_order": 0,
                            "source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-floorplan-enrichment/demo",
                            "extra": {"unit": "m"},
                        }
                    ],
                    "image_items": [
                        {
                            "kind": "layout",
                            "label": "户型图",
                            "sort_order": 0,
                            "media_file_name": "b-layout.png",
                            "media_relative_path": "fang-mobile/floorplans/project-1/b-layout.png",
                            "media_url": "/media/fang-mobile/floorplans/project-1/b-layout.png",
                            "source_image_url": "https://img.example.test/b-layout-big.png",
                            "thumbnail_url": "https://img.example.test/b-layout-thumb.png",
                            "source_artifact_path": str(image_source_path),
                        }
                    ],
                }
            ],
        }
    ]


def _build_new_floorplan_building_sales_records() -> list[dict[str, object]]:
    return [
        {
            "project_id": "project-1",
            "buildings": [
                {
                    "building_id": "project-1:building:10",
                    "building_name": "10#",
                    "dongid": "172054",
                    "sort_order": 0,
                    "point_longitude_gcj02": 117.2065,
                    "point_latitude_gcj02": 39.1012,
                    "point_source": "manual",
                }
            ],
            "sales_runs": [
                {
                    "sales_run_id": "project-1:sales-run:20260408",
                    "source_name": "fang_mobile_houseprice",
                    "capture_time": "2026-04-08T10:00:00Z",
                    "source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo",
                    "status": "success",
                    "buildings": [
                        {
                            "building_id": "project-1:building:10",
                            "building_name": "10#",
                            "dongid": "172054",
                            "rooms": [
                                {
                                    "room_label": "10#-1单元-16-1601",
                                    "unit_no": "1单元",
                                    "floor_no": "16",
                                    "room_no": "1601",
                                    "status_code": "unsold",
                                    "status_color": "#33CC00",
                                    "building_area_text": "105.0㎡",
                                    "building_area_sqm": 105.0,
                                    "source_hxid": "132248",
                                    "room_detail_url": "https://m.fang.com/xf/tj/1110130049_201.htm",
                                    "source_html_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo/raw_pages/houseprice/1110130049/172054.html",
                                },
                                {
                                    "room_label": "10#-1单元-15-1501",
                                    "unit_no": "1单元",
                                    "floor_no": "15",
                                    "room_no": "1501",
                                    "status_code": "sold",
                                    "status_color": "#FF0000",
                                    "building_area_text": "105.0㎡",
                                    "building_area_sqm": 105.0,
                                    "source_hxid": "132248",
                                    "room_detail_url": "https://m.fang.com/xf/tj/1110130049_202.htm",
                                    "source_html_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo/raw_pages/houseprice/1110130049/172054.html",
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    ]


OLD_PROJECT_TABLE_SQL = """
CREATE TABLE project (
    project_id VARCHAR(64) NOT NULL PRIMARY KEY,
    display_name TEXT NOT NULL,
    development_name TEXT,
    marketing_name TEXT,
    district VARCHAR(32),
    address TEXT,
    longitude FLOAT,
    latitude FLOAT,
    longitude_wgs84 FLOAT,
    latitude_wgs84 FLOAT,
    longitude_gcj02 FLOAT,
    latitude_gcj02 FLOAT,
    coordinate_system VARCHAR(32),
    coordinate_status VARCHAR(32),
    coordinate_source TEXT,
    source_baidu_longitude FLOAT,
    source_baidu_latitude FLOAT,
    official_latest_issue_date VARCHAR(32),
    official_permit_count INTEGER,
    official_sale_area_total FLOAT,
    official_developer_names TEXT,
    official_project_names TEXT,
    official_permit_numbers TEXT,
    official_usage_types TEXT,
    official_sample_bjh TEXT,
    sale_status VARCHAR(32),
    property_type_text TEXT,
    house_type_text TEXT,
    area_min_sqm FLOAT,
    area_max_sqm FLOAT,
    area_range_text TEXT,
    price_unit_yuan_per_sqm FLOAT,
    price_unit_text TEXT,
    price_total_min_wan FLOAT,
    price_total_max_wan FLOAT,
    price_total_text TEXT,
    finish_date VARCHAR(32),
    finish_year INTEGER,
    match_confidence VARCHAR(64),
    match_basis TEXT,
    source_main VARCHAR(64),
    source_aux VARCHAR(64),
    fang_url TEXT,
    fang_alias TEXT
)
"""


def test_demo_import_is_repeatable_without_duplicate_rows(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    demo_records = _build_demo_records()
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    first_summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    demo_records[0]["display_name"] = "项目一（更新）"
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

    second_summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        project_count = session.scalar(select(func.count()).select_from(Project))
        development_count = session.scalar(select(func.count()).select_from(Development))
        permit_count = session.scalar(select(func.count()).select_from(Permit))
        source_value_count = session.scalar(select(func.count()).select_from(SourceValue))
        updated_project = session.get(Project, "project-1")
        updated_development = session.get(Development, "project-1")
        stored_permits = list(
            session.scalars(
                select(Permit).where(Permit.project_id == "project-1").order_by(Permit.sort_order.asc())
            ).all()
        )

    assert first_summary.imported_project_count == 2
    assert second_summary.imported_project_count == 2
    assert second_summary.stored_project_count == 2
    assert second_summary.stored_development_count == 2
    assert second_summary.stored_permit_count == 1
    assert second_summary.stored_source_value_count == source_value_count
    assert project_count == 2
    assert development_count == 2
    assert permit_count == 1
    assert updated_project is not None
    assert updated_development is not None
    assert updated_project.display_name == "项目一（更新）"
    assert updated_development.display_name == "项目一（更新）"
    assert updated_project.longitude_gcj02 == 117.206401
    assert len(stored_permits) == 1
    assert stored_permits[0].permit_number == "2026-0001"


def test_demo_import_persists_building_sales_and_floorplan_enrichment(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    building_sales_json_path = tmp_path / "building-sales.json"
    floorplan_enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    image_source_path = tmp_path / "source-artifacts" / "space-ruler.png"
    image_source_path.parent.mkdir(parents=True, exist_ok=True)
    image_source_path.write_bytes(b"space-ruler")
    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    building_sales_json_path.write_text(
        json.dumps(_build_building_sales_records(), ensure_ascii=False),
        encoding="utf-8",
    )
    floorplan_enrichment_json_path.write_text(
        json.dumps(
            _build_floorplan_enrichment_records(image_source_path=image_source_path),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        building_sales_json_path=building_sales_json_path,
        floorplan_enrichment_json_path=floorplan_enrichment_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        floorplan_enrichment_json_path=settings.floorplan_enrichment_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
            if floorplan is not None
            else None
        )
        building = session.get(ProjectBuilding, "project-1:building:10")
        sales_run = session.get(ProjectBuildingSalesRun, "project-1:sales-run:20260407")
        room_count = session.scalar(
            select(func.count()).select_from(ProjectBuildingRoom)
        )
        summary_row = session.scalar(
            select(ProjectBuildingFloorplan).where(
                ProjectBuildingFloorplan.building_id == "project-1:building:10"
            )
        )

    assert summary.stored_project_building_count == 1
    assert summary.stored_project_building_sales_run_count == 1
    assert summary.stored_project_building_room_count == 2
    assert summary.stored_project_building_floorplan_count == 1
    assert summary.stored_project_floorplan_metric_count == 0
    assert floorplan is not None
    assert floorplan.source_hxid == "132247"
    assert mobile_supplement is not None
    assert mobile_supplement.orientation_text == "南北"
    assert mobile_supplement.entry_area_text == "81.9㎡"
    assert mobile_supplement.total_area_text == "96.8㎡"
    assert any(
        isinstance(metric, dict)
        and metric.get("group_key") == "space"
        and metric.get("value_text") == "3.6米"
        for metric in json.loads(mobile_supplement.metrics_json or "[]")
    )
    assert any(
        isinstance(image, dict)
        and image.get("kind") == "space_ruler"
        and image.get("thumbnail_url") == "https://img.example.test/space-ruler-thumb.png"
        for image in json.loads(mobile_supplement.image_items_json or "[]")
    )
    assert building is not None
    assert building.sales_status_url == "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/"
    assert building.sale_state == "available"
    assert sales_run is not None
    assert int(room_count or 0) == 2
    assert summary_row is not None
    assert summary_row.floorplan_id == floorplan.floorplan_id
    assert summary_row.available_room_count == 1
    assert summary_row.sold_room_count == 1
    assert json.loads(summary_row.available_floors_json) == ["18"]
    assert (
        settings.media_root / "fang-mobile" / "floorplans" / "project-1" / "space-ruler.png"
    ).read_bytes() == b"space-ruler"


def test_import_project_supplements_creates_new_floorplan_from_mobile_enrichment(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    building_sales_json_path = tmp_path / "building-sales.json"
    floorplan_enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    image_source_path = tmp_path / "source-artifacts" / "b-layout.png"
    image_source_path.parent.mkdir(parents=True, exist_ok=True)
    image_source_path.write_bytes(b"b-layout")

    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    building_sales_json_path.write_text(
        json.dumps(_build_new_floorplan_building_sales_records(), ensure_ascii=False),
        encoding="utf-8",
    )
    floorplan_enrichment_json_path.write_text(
        json.dumps(
            _build_new_floorplan_enrichment_records(image_source_path=image_source_path),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    summary = import_project_supplements(
        engine=engine,
        session_factory=session_factory,
        database_path=settings.database_path,
        building_sales_json_path=building_sales_json_path,
        floorplan_enrichment_json_path=floorplan_enrichment_json_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplans = list(
            session.scalars(
                select(ProjectFloorplan)
                .where(ProjectFloorplan.project_id == "project-1")
                .order_by(ProjectFloorplan.sort_order.asc())
            ).all()
        )
        new_floorplan = session.scalar(
            select(ProjectFloorplan).where(
                ProjectFloorplan.project_id == "project-1",
                ProjectFloorplan.source_hxid == "132248",
            )
        )
        building_summary = session.scalar(
            select(ProjectBuildingFloorplan).where(
                ProjectBuildingFloorplan.building_id == "project-1:building:10",
                ProjectBuildingFloorplan.source_hxid == "132248",
            )
        )
        new_mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, new_floorplan.floorplan_id)
            if new_floorplan is not None
            else None
        )

    assert summary.imported_project_ids == ("project-1",)
    assert summary.building_sales_project_count == 1
    assert summary.floorplan_enrichment_project_count == 1
    assert len(floorplans) == 2
    assert new_floorplan is not None
    assert new_floorplan.layout_name == "B户型"
    assert new_floorplan.room_text == "4室2厅2卫"
    assert new_floorplan.layout_area_sqm == 105.0
    assert new_floorplan.entry_area_text == "95.0㎡"
    assert new_floorplan.total_area_text == "110.0㎡"
    assert new_mobile_supplement is not None
    assert any(
        isinstance(metric, dict)
        and metric.get("label") == "主卧开间"
        and metric.get("value_text") == "3.8米"
        for metric in json.loads(new_mobile_supplement.metrics_json or "[]")
    )
    assert any(
        isinstance(image, dict)
        and image.get("kind") == "layout"
        and image.get("thumbnail_url") == "https://img.example.test/b-layout-thumb.png"
        for image in json.loads(new_mobile_supplement.image_items_json or "[]")
    )
    assert building_summary is not None
    assert building_summary.floorplan_id == new_floorplan.floorplan_id
    assert building_summary.available_room_count == 1
    assert building_summary.sold_room_count == 1
    assert json.loads(building_summary.available_floors_json) == ["16"]
    assert (
        settings.media_root / "fang-mobile" / "floorplans" / "project-1" / "b-layout.png"
    ).read_bytes() == b"b-layout"


def test_import_project_supplements_merges_anonymous_then_authenticated_sales_runs(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    anonymous_sales_json_path = tmp_path / "building-sales.anonymous.json"
    authenticated_sales_json_path = tmp_path / "building-sales.authenticated.json"

    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    anonymous_sales_json_path.write_text(
        json.dumps(
            _build_phased_building_sales_records(
                sales_run_id="project-1:sales-run:20260407090000",
                source_name="fang-mobile-sales-anonymous",
                status="partial",
                capture_time="2026-04-07T09:00:00Z",
                include_sales_status_url=True,
                rooms=[
                    {
                        "room_label": "10#-1单元-18-1802",
                        "unit_no": "1单元",
                        "floor_no": "18",
                        "room_no": "1802",
                        "status_code": "unsold",
                        "status_color": "#33CC00",
                        "building_area_text": "89.01㎡",
                        "building_area_sqm": 89.01,
                        "source_hxid": "132247",
                    }
                ],
            ),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    authenticated_sales_json_path.write_text(
        json.dumps(
            _build_phased_building_sales_records(
                sales_run_id="project-1:sales-run:20260407100000",
                source_name="fang-mobile-sales-authenticated",
                status="success",
                capture_time="2026-04-07T10:00:00Z",
                include_sales_status_url=False,
                rooms=[
                    {
                        "room_label": "10#-1单元-18-1802",
                        "unit_no": "1单元",
                        "floor_no": "18",
                        "room_no": "1802",
                        "status_code": "unsold",
                        "status_color": "#33CC00",
                        "building_area_text": "89.01㎡",
                        "building_area_sqm": 89.01,
                        "source_hxid": "132247",
                    },
                    {
                        "room_label": "10#-1单元-17-1702",
                        "unit_no": "1单元",
                        "floor_no": "17",
                        "room_no": "1702",
                        "status_code": "sold",
                        "status_color": "#FF0000",
                        "building_area_text": "89.01㎡",
                        "building_area_sqm": 89.01,
                        "source_hxid": "132247",
                    },
                ],
            ),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )
    import_project_supplements(
        engine=engine,
        session_factory=session_factory,
        database_path=settings.database_path,
        building_sales_json_path=anonymous_sales_json_path,
        media_root=settings.media_root,
    )
    import_project_supplements(
        engine=engine,
        session_factory=session_factory,
        database_path=settings.database_path,
        building_sales_json_path=authenticated_sales_json_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        building = session.get(ProjectBuilding, "project-1:building:10")
        runs = list(
            session.scalars(
                select(ProjectBuildingSalesRun)
                .where(ProjectBuildingSalesRun.project_id == "project-1")
                .order_by(ProjectBuildingSalesRun.capture_time.asc())
            ).all()
        )
        latest_summary = session.scalar(
            select(ProjectBuildingFloorplan).where(
                ProjectBuildingFloorplan.project_id == "project-1",
                ProjectBuildingFloorplan.building_id == "project-1:building:10",
            )
        )

    assert building is not None
    assert building.sales_status_url == "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/"
    assert building.sale_state == "available"
    assert [run.source_name for run in runs] == [
        "fang-mobile-sales-anonymous",
        "fang-mobile-sales-authenticated",
    ]
    assert [run.status for run in runs] == ["partial", "success"]
    assert latest_summary is not None
    assert latest_summary.available_room_count == 1
    assert latest_summary.sold_room_count == 1


def test_import_project_supplements_keeps_distinct_hxids_with_same_area_separate(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    floorplan_enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    floorplan_enrichment_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "floorplans": [
                        {
                            "source_hxid": "311851",
                            "layout_name": "C1户型",
                            "room_text": "3室2厅2卫",
                            "layout_area_text": "97.00㎡",
                            "layout_area_sqm": 97.0,
                            "mobile_detail_url": "https://m.fang.com/xf/tj/1110130709/311851.htm",
                            "metrics": [
                                {
                                    "group_key": "score",
                                    "metric_key": "score_0",
                                    "label": "基础测评",
                                    "value_text": "9",
                                    "sort_order": 0,
                                }
                            ],
                        },
                        {
                            "source_hxid": "311853",
                            "layout_name": "C2户型",
                            "room_text": "3室2厅2卫",
                            "layout_area_text": "97.00㎡",
                            "layout_area_sqm": 97.0,
                            "mobile_detail_url": "https://m.fang.com/xf/tj/1110130709/311853.htm",
                            "metrics": [
                                {
                                    "group_key": "score",
                                    "metric_key": "score_0",
                                    "label": "基础测评",
                                    "value_text": "9",
                                    "sort_order": 0,
                                }
                            ],
                        },
                    ],
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    import_project_supplements(
        engine=engine,
        session_factory=session_factory,
        database_path=settings.database_path,
        floorplan_enrichment_json_path=floorplan_enrichment_json_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        hxids = list(
            session.scalars(
                select(ProjectFloorplan.source_hxid)
                .where(ProjectFloorplan.project_id == "project-1")
                .order_by(ProjectFloorplan.source_hxid.asc())
            ).all()
        )

    assert hxids == [None, "311851", "311853"]


def test_demo_import_downloads_floorplan_enrichment_media_from_primary_source_image_url(
    tmp_path: Path,
    monkeypatch,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    floorplan_enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    floorplan_enrichment_json_path.write_text(
        json.dumps(
            _build_floorplan_enrichment_records(
                image_source_path=tmp_path / "missing-artifacts" / "space-ruler.html"
            ),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    requested_urls: list[str] = []

    class _FakeHeaders:
        def get_content_type(self) -> str:
            return "image/png"

    class _FakeResponse:
        def __init__(self, payload: bytes) -> None:
            self.headers = _FakeHeaders()
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self) -> "_FakeResponse":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    def fake_urlopen(request, timeout: int = 30) -> _FakeResponse:
        del timeout
        requested_urls.append(request.full_url)
        if request.full_url != "https://img.example.test/space-ruler-big.png":
            raise AssertionError(f"unexpected download url: {request.full_url}")
        return _FakeResponse(b"space-ruler-big")

    monkeypatch.setattr("tj_house_backend.demo_import.urlopen", fake_urlopen)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        floorplan_enrichment_json_path=floorplan_enrichment_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        floorplan_enrichment_json_path=settings.floorplan_enrichment_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    assert requested_urls == ["https://img.example.test/space-ruler-big.png"]
    assert (
        settings.media_root / "fang-mobile" / "floorplans" / "project-1" / "space-ruler.png"
    ).read_bytes() == b"space-ruler-big"


def test_demo_import_rewrites_downloaded_media_path_when_content_type_mismatches_extension(
    tmp_path: Path,
    monkeypatch,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    floorplan_enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    floorplan_enrichment_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "floorplans": [
                        {
                            "source_hxid": "132247",
                            "layout_area_sqm": 89.0,
                            "image_items": [
                                {
                                    "kind": "layout",
                                    "label": "户型图",
                                    "sort_order": 1,
                                    "media_file_name": "layout.png",
                                    "media_relative_path": "fang-mobile/floorplans/project-1/layout.png",
                                    "media_url": "/media/fang-mobile/floorplans/project-1/layout.png",
                                    "source_image_url": "https://img.example.test/layout-large.png",
                                    "thumbnail_url": "https://img.example.test/layout-thumb.png",
                                    "source_artifact_path": str(
                                        tmp_path / "missing-artifacts" / "layout.png"
                                    ),
                                }
                            ],
                        }
                    ],
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    requested_urls: list[str] = []

    class _FakeHeaders:
        def get_content_type(self) -> str:
            return "image/jpeg"

    class _FakeResponse:
        def __init__(self, payload: bytes) -> None:
            self.headers = _FakeHeaders()
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self) -> "_FakeResponse":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    def fake_urlopen(request, timeout: int = 30) -> _FakeResponse:
        del timeout
        requested_urls.append(request.full_url)
        return _FakeResponse(b"\xff\xd8\xff\xe0\x00\x10JFIF-layout-jpeg")

    monkeypatch.setattr("tj_house_backend.demo_import.urlopen", fake_urlopen)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        floorplan_enrichment_json_path=floorplan_enrichment_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        floorplan_enrichment_json_path=settings.floorplan_enrichment_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        floorplan_enrichment_json_path=settings.floorplan_enrichment_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
            if floorplan is not None
            else None
        )

    assert requested_urls == [
        "https://img.example.test/layout-large.png",
        "https://img.example.test/layout-large.png",
    ]
    assert mobile_supplement is not None
    images = json.loads(mobile_supplement.image_items_json or "[]")
    assert len(images) == 1
    assert images[0]["media_file_name"] == "layout.jpg"
    assert images[0]["media_relative_path"] == "fang-mobile/floorplans/project-1/layout.jpg"
    assert images[0]["media_url"] == "/media/fang-mobile/floorplans/project-1/layout.jpg"
    assert not (
        settings.media_root / "fang-mobile" / "floorplans" / "project-1" / "layout.png"
    ).exists()
    assert (
        settings.media_root / "fang-mobile" / "floorplans" / "project-1" / "layout.jpg"
    ).read_bytes() == b"\xff\xd8\xff\xe0\x00\x10JFIF-layout-jpeg"


def test_demo_import_derives_missing_floorplan_enrichment_media_targets(
    tmp_path: Path,
    monkeypatch,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    floorplan_enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    floorplan_enrichment_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "floorplans": [
                        {
                            "source_hxid": "132247",
                            "layout_area_sqm": 89.0,
                            "image_items": [
                                {
                                    "kind": "space_ruler",
                                    "label": "空间尺寸图",
                                    "sort_order": 2,
                                    "source_image_url": "https://img.example.test/space-ruler-big.png",
                                    "thumbnail_url": "https://img.example.test/space-ruler-thumb.png",
                                    "source_artifact_path": str(
                                        tmp_path / "missing-artifacts" / "space-ruler.html"
                                    ),
                                }
                            ],
                        }
                    ],
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class _FakeHeaders:
        def get_content_type(self) -> str:
            return "image/png"

    class _FakeResponse:
        def __init__(self, payload: bytes) -> None:
            self.headers = _FakeHeaders()
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self) -> "_FakeResponse":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    def fake_urlopen(request, timeout: int = 30) -> _FakeResponse:
        del timeout
        if request.full_url != "https://img.example.test/space-ruler-big.png":
            raise AssertionError(f"unexpected download url: {request.full_url}")
        return _FakeResponse(b"space-ruler-big")

    monkeypatch.setattr("tj_house_backend.demo_import.urlopen", fake_urlopen)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        floorplan_enrichment_json_path=floorplan_enrichment_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        floorplan_enrichment_json_path=settings.floorplan_enrichment_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
            if floorplan is not None
            else None
        )

    assert mobile_supplement is not None
    images = json.loads(mobile_supplement.image_items_json or "[]")
    assert len(images) == 1
    assert images[0]["media_file_name"] == "132247-space-ruler-02.png"
    assert images[0]["media_relative_path"] == "fang-mobile/floorplans/project-1/132247-space-ruler-02.png"
    assert images[0]["media_url"] == "/media/fang-mobile/floorplans/project-1/132247-space-ruler-02.png"
    assert (
        settings.media_root / "fang-mobile" / "floorplans" / "project-1" / "132247-space-ruler-02.png"
    ).read_bytes() == b"space-ruler-big"


def test_demo_import_prefers_hxid_over_area_when_rebuilding_building_summaries(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    building_sales_json_path = tmp_path / "building-sales.json"

    demo_record = _build_demo_records()[0]
    demo_record["media"] = {
        "floorplans": [
            {
                "sort_order": 0,
                "layout_name": "HXID优先户型",
                "layout_structure": "3室2厅2卫",
                "layout_area_text": "建面 90㎡",
                "layout_area_sqm": 90.0,
                "source_hxid": "132247",
            },
            {
                "sort_order": 1,
                "layout_name": "面积兜底户型",
                "layout_structure": "3室2厅2卫",
                "layout_area_text": "建面 89㎡",
                "layout_area_sqm": 89.0,
            },
        ]
    }
    demo_json_path.write_text(json.dumps([demo_record], ensure_ascii=False), encoding="utf-8")
    building_sales_json_path.write_text(
        json.dumps(_build_building_sales_records(), ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        building_sales_json_path=building_sales_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        matched_floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.layout_name == "HXID优先户型")
        )
        fallback_floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.layout_name == "面积兜底户型")
        )
        summary_row = session.scalar(select(ProjectBuildingFloorplan))

    assert matched_floorplan is not None
    assert fallback_floorplan is not None
    assert summary_row is not None
    assert summary_row.floorplan_id == matched_floorplan.floorplan_id
    assert summary_row.floorplan_id != fallback_floorplan.floorplan_id


def test_initialize_database_adds_project_building_sales_status_url_column(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "legacy.db"
    connection = sqlite3.connect(database_path)
    try:
        connection.executescript(
            """
            CREATE TABLE project (
                project_id VARCHAR(64) PRIMARY KEY NOT NULL,
                display_name TEXT NOT NULL
            );

            CREATE TABLE project_building (
                building_id VARCHAR(160) PRIMARY KEY NOT NULL,
                project_id VARCHAR(64) NOT NULL,
                building_name TEXT,
                dongid VARCHAR(64),
                source_type VARCHAR(32),
                sort_order INTEGER NOT NULL DEFAULT 0,
                point_longitude_gcj02 FLOAT,
                point_latitude_gcj02 FLOAT,
                point_source TEXT,
                sale_state VARCHAR(32),
                status_note TEXT,
                source_note TEXT,
                edit_revision INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(project_id) REFERENCES project(project_id)
            );
            """
        )
        connection.commit()
    finally:
        connection.close()

    settings = BackendSettings(
        database_path=database_path,
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)

    initialize_database(engine, settings.database_path)

    verification = sqlite3.connect(database_path)
    try:
        columns = {
            row[1]: row[2]
            for row in verification.execute("PRAGMA table_info(project_building)")
        }
    finally:
        verification.close()

    assert "sales_status_url" in columns


def test_initialize_database_adds_development_transit_summary_columns(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "legacy.db"
    connection = sqlite3.connect(database_path)
    try:
        connection.executescript(
            """
            CREATE TABLE development (
                project_id VARCHAR(64) PRIMARY KEY NOT NULL,
                display_name TEXT NOT NULL
            );
            """
        )
        connection.commit()
    finally:
        connection.close()

    settings = BackendSettings(
        database_path=database_path,
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)

    initialize_database(engine, settings.database_path)

    verification = sqlite3.connect(database_path)
    try:
        columns = {
            row[1]: row[2]
            for row in verification.execute("PRAGMA table_info(development)")
        }
    finally:
        verification.close()

    assert "metro_station_name" in columns
    assert "metro_walking_distance_meters" in columns
    assert "metro_commute_tianjin_minutes" in columns
    assert "metro_commute_tianjinxi_minutes" in columns
    assert "metro_commute_tianjinbei_minutes" in columns
    assert "metro_commute_hub_code" in columns
    assert "metro_commute_minutes" in columns
    assert "metro_commute_summary_text" in columns


def test_project_edit_session_uses_supplement_backed_metro_source_fields_as_baseline(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    transit_summary_json_path = tmp_path / "transit.json"
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    transit_summary_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "metro_station_name": "顺驰桥",
                    "metro_walking_distance_meters": 200,
                    "metro_commute_tianjin_minutes": 25,
                    "metro_commute_tianjinxi_minutes": 29,
                    "metro_commute_tianjinbei_minutes": 31,
                    "metro_commute_hub_code": "tj",
                    "metro_commute_minutes": 25,
                    "metro_commute_summary_text": "顺驰桥 200m/天津 28min 天津西 32min 天津北 34min",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        transit_summary_json_path=transit_summary_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        transit_summary_json_path=settings.transit_summary_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session, session.begin():
        save_project_edit_session(
            session,
            project_id="project-1",
            field_overrides={
                "metro_walking_distance_meters": 468,
            },
            point_draft=None,
            building_point_drafts=[],
            boundary_draft=None,
            clear_boundary_draft=False,
            selected_boundary_group_id=None,
            deleted_boundary_group_ids=[],
            selected_boundary_candidate_id=None,
            deleted_boundary_candidate_ids=[],
        )

    with Session(engine) as session:
        project = session.get(Project, "project-1")
        overrides = list(
            session.scalars(
                select(ManualOverride)
                .where(ManualOverride.project_id == "project-1")
                .order_by(ManualOverride.field_name.asc())
            ).all()
        )

    assert project is not None
    assert project.metro_station_name == "顺驰桥"
    assert project.metro_walking_distance_meters == 468
    assert project.metro_commute_tianjin_minutes == 25
    assert project.metro_commute_tianjinxi_minutes == 29
    assert project.metro_commute_tianjinbei_minutes == 31
    assert project.metro_commute_hub_code == "tj"
    assert project.metro_commute_minutes == 25
    assert json.loads(project.metro_commute_targets_json) == [
        {
            "target_code": "tj",
            "target_label": "天津",
            "commute_minutes": 25,
        },
        {
            "target_code": "tjx",
            "target_label": "天津西",
            "commute_minutes": 29,
        },
        {
            "target_code": "tjb",
            "target_label": "天津北",
            "commute_minutes": 31,
        },
    ]
    assert project.metro_commute_summary_text == "顺驰桥 468m/天津 31min 天津西 35min 天津北 37min"
    assert [item.field_name for item in overrides] == [
        "metro_commute_summary_text",
        "metro_walking_distance_meters",
    ]


def test_demo_import_refreshes_untouched_imported_floorplan_seed_from_latest_raw_payload(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    source_root = tmp_path / "source-artifacts"
    old_layout_source = source_root / "floorplans" / "project-1" / "01-old.jpg"
    new_layout_source = source_root / "floorplans" / "project-1" / "01-new.jpg"
    old_layout_source.parent.mkdir(parents=True, exist_ok=True)
    old_layout_source.write_bytes(b"old-layout")
    new_layout_source.write_bytes(b"new-layout")

    def _build_record(source_artifact_path: Path, source_image_url: str) -> dict[str, object]:
        record = _build_demo_records()[0]
        record["media"] = {
            "floorplans": [
                {
                    "layout_name": "A1",
                    "layout_structure": "2室2厅1卫",
                    "layout_area_text": "建面 89㎡",
                    "media_file_name": "01.jpg",
                    "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.jpg",
                    "source_artifact_path": str(source_artifact_path),
                    "image_items": [
                        {
                            "kind": "layout",
                            "label": "户型图",
                            "sort_order": 1,
                            "media_file_name": "01.jpg",
                            "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.jpg",
                            "media_url": "/media/hedong-fang-demo/floorplans/project-1/01.jpg",
                            "source_image_url": source_image_url,
                            "source_artifact_path": str(source_artifact_path),
                        }
                    ],
                }
            ]
        }
        return record

    demo_json_path.write_text(
        json.dumps([_build_record(old_layout_source, "https://example.test/layout-old.jpg")], ensure_ascii=False),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    demo_json_path.write_text(
        json.dumps([_build_record(new_layout_source, "https://example.test/layout-new.jpg")], ensure_ascii=False),
        encoding="utf-8",
    )

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        layout_image = session.scalar(
            select(ProjectFloorplanImage).where(
                ProjectFloorplanImage.floorplan_id == floorplan.floorplan_id,
                ProjectFloorplanImage.kind == "layout",
            )
        )

    assert floorplan is not None
    assert layout_image is not None
    assert layout_image.source_image_url == "https://example.test/layout-new.jpg"
    assert layout_image.source_artifact_path == str(new_layout_source)
    assert (
        settings.media_root / "hedong-fang-demo" / "floorplans" / "project-1" / "01.jpg"
    ).read_bytes() == b"new-layout"


def test_demo_import_does_not_refresh_edited_imported_floorplan_seed(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    source_root = tmp_path / "source-artifacts"
    old_layout_source = source_root / "floorplans" / "project-1" / "01-old.jpg"
    new_layout_source = source_root / "floorplans" / "project-1" / "01-new.jpg"
    old_layout_source.parent.mkdir(parents=True, exist_ok=True)
    old_layout_source.write_bytes(b"old-layout")
    new_layout_source.write_bytes(b"new-layout")

    def _build_record(source_artifact_path: Path, source_image_url: str) -> dict[str, object]:
        record = _build_demo_records()[0]
        record["media"] = {
            "floorplans": [
                {
                    "layout_name": "A1",
                    "layout_structure": "2室2厅1卫",
                    "layout_area_text": "建面 89㎡",
                    "media_file_name": "01.jpg",
                    "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.jpg",
                    "source_artifact_path": str(source_artifact_path),
                    "image_items": [
                        {
                            "kind": "layout",
                            "label": "户型图",
                            "sort_order": 1,
                            "media_file_name": "01.jpg",
                            "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.jpg",
                            "media_url": "/media/hedong-fang-demo/floorplans/project-1/01.jpg",
                            "source_image_url": source_image_url,
                            "source_artifact_path": str(source_artifact_path),
                        }
                    ],
                }
            ]
        }
        return record

    demo_json_path.write_text(
        json.dumps([_build_record(old_layout_source, "https://example.test/layout-old.jpg")], ensure_ascii=False),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        assert floorplan is not None
        floorplan.edit_revision = 1
        session.commit()

    demo_json_path.write_text(
        json.dumps([_build_record(new_layout_source, "https://example.test/layout-new.jpg")], ensure_ascii=False),
        encoding="utf-8",
    )

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        layout_image = session.scalar(
            select(ProjectFloorplanImage).where(
                ProjectFloorplanImage.floorplan_id == floorplan.floorplan_id,
                ProjectFloorplanImage.kind == "layout",
            )
        )

    assert floorplan is not None
    assert int(floorplan.edit_revision or 0) == 1
    assert layout_image is not None
    assert layout_image.source_image_url == "https://example.test/layout-old.jpg"
    assert layout_image.source_artifact_path == str(old_layout_source)


def test_import_project_supplements_refreshes_floorplan_enrichment_but_preserves_notes_and_photos(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    initial_enrichment_json_path = tmp_path / "floorplan-enrichment.initial.json"
    updated_enrichment_json_path = tmp_path / "floorplan-enrichment.updated.json"
    old_image_source_path = tmp_path / "source-artifacts" / "space-ruler-old.png"
    new_image_source_path = tmp_path / "source-artifacts" / "space-ruler-new.png"
    old_image_source_path.parent.mkdir(parents=True, exist_ok=True)
    old_image_source_path.write_bytes(b"old-space-ruler")
    new_image_source_path.write_bytes(b"new-space-ruler")

    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    initial_enrichment_json_path.write_text(
        json.dumps(
            _build_floorplan_enrichment_records(image_source_path=old_image_source_path),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    updated_enrichment_records = _build_floorplan_enrichment_records(
        image_source_path=new_image_source_path
    )
    updated_enrichment_records[0]["floorplans"][0]["metrics"][0]["value_text"] = "9.9米"
    updated_enrichment_records[0]["floorplans"][0]["image_items"][0]["source_image_url"] = (
        "https://img.example.test/space-ruler-big-new.png"
    )
    updated_enrichment_records[0]["floorplans"][0]["image_items"][0]["thumbnail_url"] = (
        "https://img.example.test/space-ruler-thumb-new.png"
    )
    updated_enrichment_json_path.write_text(
        json.dumps(updated_enrichment_records, ensure_ascii=False),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        floorplan_enrichment_json_path=initial_enrichment_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
            if floorplan is not None
            else None
        )
        assert floorplan is not None
        floorplan.edit_revision = 1
        session.add(
            ProjectFloorplanPhoto(
                photo_id=f"{floorplan.floorplan_id}:photo:test",
                floorplan_id=floorplan.floorplan_id,
                sort_order=0,
                title="现场照片",
                media_file_name="photo.jpg",
                media_relative_path="local-edits/floorplans/project-1/photo.jpg",
                media_url="/media/local-edits/floorplans/project-1/photo.jpg",
                thumbnail_url="/media/local-edits/floorplans/project-1/photo-thumb.jpg",
            )
        )
        session.add(
            ProjectFloorplanNote(
                note_id=f"{floorplan.floorplan_id}:note:test",
                floorplan_id=floorplan.floorplan_id,
                sort_order=0,
                body="现场备注",
                created_at="2026-04-09T00:00:00Z",
                updated_at="2026-04-09T00:00:00Z",
            )
        )
        session.commit()

    summary = import_project_supplements(
        engine=engine,
        session_factory=session_factory,
        database_path=settings.database_path,
        floorplan_enrichment_json_path=updated_enrichment_json_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(ProjectFloorplan.project_id == "project-1")
        )
        mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
            if floorplan is not None
            else None
        )
        photo = (
            session.scalar(
                select(ProjectFloorplanPhoto).where(
                    ProjectFloorplanPhoto.floorplan_id == floorplan.floorplan_id
                )
            )
            if floorplan is not None
            else None
        )
        note = (
            session.scalar(
                select(ProjectFloorplanNote).where(
                    ProjectFloorplanNote.floorplan_id == floorplan.floorplan_id
                )
            )
            if floorplan is not None
            else None
        )

    assert summary.floorplan_enrichment_project_count == 1
    assert floorplan is not None
    assert int(floorplan.edit_revision or 0) == 1
    assert mobile_supplement is not None
    assert any(
        isinstance(metric, dict) and metric.get("value_text") == "9.9米"
        for metric in json.loads(mobile_supplement.metrics_json or "[]")
    )
    assert any(
        isinstance(image, dict)
        and image.get("kind") == "space_ruler"
        and image.get("source_image_url") == "https://img.example.test/space-ruler-big-new.png"
        and image.get("thumbnail_url") == "https://img.example.test/space-ruler-thumb-new.png"
        and image.get("source_artifact_path") == str(new_image_source_path)
        for image in json.loads(mobile_supplement.image_items_json or "[]")
    )
    assert photo is not None
    assert photo.media_relative_path == "local-edits/floorplans/project-1/photo.jpg"
    assert note is not None
    assert note.body == "现场备注"
    assert (
        settings.media_root / "fang-mobile" / "floorplans" / "project-1" / "space-ruler.png"
    ).read_bytes() == b"new-space-ruler"


def test_import_project_supplements_partial_floorplan_refresh_preserves_other_mobile_enrichment(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    initial_enrichment_json_path = tmp_path / "floorplan-enrichment.initial.json"
    partial_enrichment_json_path = tmp_path / "floorplan-enrichment.partial.json"
    a_image_source_path = tmp_path / "source-artifacts" / "floorplan-a-space-ruler.png"
    b_image_source_path = tmp_path / "source-artifacts" / "floorplan-b-layout.png"
    b_updated_image_source_path = tmp_path / "source-artifacts" / "floorplan-b-layout-updated.png"
    a_image_source_path.parent.mkdir(parents=True, exist_ok=True)
    a_image_source_path.write_bytes(b"floorplan-a-space-ruler")
    b_image_source_path.write_bytes(b"floorplan-b-layout")
    b_updated_image_source_path.write_bytes(b"floorplan-b-layout-updated")

    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )

    initial_a_record = _build_floorplan_enrichment_records(image_source_path=a_image_source_path)[0][
        "floorplans"
    ][0]
    initial_b_record = _build_new_floorplan_enrichment_records(image_source_path=b_image_source_path)[0][
        "floorplans"
    ][0]
    initial_enrichment_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "floorplans": [initial_a_record, initial_b_record],
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    updated_b_record = json.loads(json.dumps(initial_b_record, ensure_ascii=False))
    updated_b_record["metrics"][0]["value_text"] = "4.2米"
    updated_b_record["image_items"][0]["source_image_url"] = (
        "https://img.example.test/b-layout-big-updated.png"
    )
    updated_b_record["image_items"][0]["thumbnail_url"] = (
        "https://img.example.test/b-layout-thumb-updated.png"
    )
    updated_b_record["image_items"][0]["source_artifact_path"] = str(b_updated_image_source_path)
    partial_enrichment_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "floorplans": [updated_b_record],
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        floorplan_enrichment_json_path=initial_enrichment_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    summary = import_project_supplements(
        engine=engine,
        session_factory=session_factory,
        database_path=settings.database_path,
        floorplan_enrichment_json_path=partial_enrichment_json_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        untouched_floorplan = session.scalar(
            select(ProjectFloorplan).where(
                ProjectFloorplan.project_id == "project-1",
                ProjectFloorplan.source_hxid == "132247",
            )
        )
        updated_floorplan = session.scalar(
            select(ProjectFloorplan).where(
                ProjectFloorplan.project_id == "project-1",
                ProjectFloorplan.source_hxid == "132248",
            )
        )
        untouched_mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, untouched_floorplan.floorplan_id)
            if untouched_floorplan is not None
            else None
        )
        updated_mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, updated_floorplan.floorplan_id)
            if updated_floorplan is not None
            else None
        )

    assert summary.floorplan_enrichment_project_count == 1
    assert untouched_floorplan is not None
    assert untouched_mobile_supplement is not None
    assert untouched_mobile_supplement.mobile_detail_url == "https://m.fang.com/xf/tj/1110130049/132247.htm"
    assert any(
        isinstance(image, dict)
        and image.get("kind") == "space_ruler"
        and image.get("source_artifact_path") == str(a_image_source_path)
        for image in json.loads(untouched_mobile_supplement.image_items_json or "[]")
    )
    assert updated_floorplan is not None
    assert updated_mobile_supplement is not None
    assert any(
        isinstance(metric, dict) and metric.get("value_text") == "4.2米"
        for metric in json.loads(updated_mobile_supplement.metrics_json or "[]")
    )
    assert any(
        isinstance(image, dict)
        and image.get("kind") == "layout"
        and image.get("source_image_url") == "https://img.example.test/b-layout-big-updated.png"
        and image.get("thumbnail_url") == "https://img.example.test/b-layout-thumb-updated.png"
        and image.get("source_artifact_path") == str(b_updated_image_source_path)
        for image in json.loads(updated_mobile_supplement.image_items_json or "[]")
    )


def test_import_project_supplements_updates_layout_tags_for_existing_floorplan(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    image_source_path = tmp_path / "source-artifacts" / "space-ruler.png"
    image_source_path.parent.mkdir(parents=True, exist_ok=True)
    image_source_path.write_bytes(b"space-ruler")

    demo_json_path.write_text(
        json.dumps([_build_demo_record_with_floorplans()], ensure_ascii=False),
        encoding="utf-8",
    )
    enrichment_records = _build_floorplan_enrichment_records(image_source_path=image_source_path)
    enrichment_records[0]["floorplans"][0]["layout_tags"] = [
        "1个阳台",
        "2个飘窗",
        "明厨",
        "全明格局",
    ]
    enrichment_json_path.write_text(
        json.dumps(enrichment_records, ensure_ascii=False),
        encoding="utf-8",
    )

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    import_project_supplements(
        engine=engine,
        session_factory=session_factory,
        database_path=settings.database_path,
        floorplan_enrichment_json_path=enrichment_json_path,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        floorplan = session.scalar(
            select(ProjectFloorplan).where(
                ProjectFloorplan.project_id == "project-1",
                ProjectFloorplan.source_hxid == "132247",
            )
        )
        mobile_supplement = (
            session.get(ProjectFloorplanMobileSupplement, floorplan.floorplan_id)
            if floorplan is not None
            else None
        )

    assert floorplan is not None
    assert mobile_supplement is not None
    assert json.loads(mobile_supplement.layout_tags_json or "[]") == [
        "1个阳台",
        "2个飘窗",
        "明厨",
        "全明格局",
    ]


def test_repair_floorplan_media_references_updates_missing_layout_media_paths(
    tmp_path: Path,
) -> None:
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=tmp_path / "demo.json",
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    initialize_database(engine, settings.database_path)
    settings.media_root.mkdir(parents=True, exist_ok=True)

    candidate_media_path = (
        settings.media_root
        / "fang-mobile"
        / "floorplans"
        / "project-1"
        / "132247-layout-01.jpg"
    )
    candidate_media_path.parent.mkdir(parents=True, exist_ok=True)
    candidate_media_path.write_bytes(b"layout-image")

    with Session(engine) as session:
        session.add(Project(project_id="project-1", display_name="项目一"))
        floorplan = ProjectFloorplan(
            floorplan_id="project-1:floorplan:1",
            project_id="project-1",
            sort_order=0,
            source_hxid="132247",
            edit_revision=3,
        )
        session.add(floorplan)
        session.add(
            ProjectFloorplanImage(
                image_id="project-1:floorplan:1:image:layout",
                floorplan_id=floorplan.floorplan_id,
                kind="layout",
                label="户型图",
                sort_order=1,
                media_file_name="02.png",
                media_relative_path="hedong-fang-demo/floorplans/1110130049/02.png",
                media_url="/media/hedong-fang-demo/floorplans/1110130049/02.png",
                source_image_url="https://example.test/layout-old.png",
            )
        )
        session.add(
            ProjectFloorplanMobileSupplement(
                floorplan_id=floorplan.floorplan_id,
                project_id="project-1",
                source_hxid="132247",
                image_items_json=json.dumps(
                    [
                        {
                            "kind": "layout",
                            "label": "户型图",
                            "sort_order": 1,
                            "media_file_name": "02.png",
                            "media_relative_path": "hedong-fang-demo/floorplans/1110130049/02.png",
                            "media_url": "/media/hedong-fang-demo/floorplans/1110130049/02.png",
                            "source_image_url": "https://example.test/layout-old.png",
                        }
                    ],
                    ensure_ascii=False,
                ),
            )
        )
        session.commit()

    repair_count = repair_floorplan_media_references(
        session_factory,
        media_root=settings.media_root,
    )

    with Session(engine) as session:
        image = session.scalar(
            select(ProjectFloorplanImage).where(
                ProjectFloorplanImage.floorplan_id == "project-1:floorplan:1",
                ProjectFloorplanImage.kind == "layout",
            )
        )
        supplement = session.get(ProjectFloorplanMobileSupplement, "project-1:floorplan:1")

    assert repair_count == 2
    assert image is not None
    assert image.media_relative_path == "fang-mobile/floorplans/project-1/132247-layout-01.jpg"
    assert image.media_file_name == "132247-layout-01.jpg"
    assert image.media_url == "/media/fang-mobile/floorplans/project-1/132247-layout-01.jpg"
    assert supplement is not None
    supplement_image_items = json.loads(supplement.image_items_json or "[]")
    assert supplement_image_items[0]["media_relative_path"] == (
        "fang-mobile/floorplans/project-1/132247-layout-01.jpg"
    )
    assert supplement_image_items[0]["media_file_name"] == "132247-layout-01.jpg"
    assert supplement_image_items[0]["media_url"] == (
        "/media/fang-mobile/floorplans/project-1/132247-layout-01.jpg"
    )


def test_demo_import_applies_only_accepted_point_overrides(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    point_override_json_path = tmp_path / "point-overrides.json"
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    point_override_json_path.write_text(
        json.dumps(_build_point_override_records(), ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        point_override_json_path=point_override_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        project = session.get(Project, "project-1")
        development = session.get(Development, "project-1")

    assert summary.applied_point_override_count == 1
    assert project is not None
    assert development is not None
    assert project.longitude_gcj02 == 117.406401
    assert project.latitude_gcj02 == 39.401101
    assert project.coordinate_source == "amap_web_service_override"
    assert development.longitude_gcj02 == 117.406401
    assert development.coordinate_status == "accepted_override"


def test_demo_import_skips_unreviewed_point_overrides(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    point_override_json_path = tmp_path / "point-overrides.json"
    pending_override_records = _build_point_override_records()
    pending_override_records[0]["status"] = "pending_review"
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    point_override_json_path.write_text(
        json.dumps(pending_override_records, ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        point_override_json_path=point_override_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        project = session.get(Project, "project-1")

    assert summary.applied_point_override_count == 0
    assert project is not None
    assert project.longitude_gcj02 == 117.206401
    assert project.coordinate_source is None


def test_demo_import_refreshes_point_override_without_duplicates(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    point_override_json_path = tmp_path / "point-overrides.json"
    override_records = _build_point_override_records()
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    point_override_json_path.write_text(
        json.dumps(override_records, ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        point_override_json_path=point_override_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    override_records[0]["longitude_gcj02"] = 117.506401
    override_records[0]["latitude_gcj02"] = 39.501101
    override_records[0]["longitude"] = 117.500001
    override_records[0]["latitude"] = 39.500001
    override_records[0]["longitude_wgs84"] = 117.500001
    override_records[0]["latitude_wgs84"] = 39.500001
    point_override_json_path.write_text(
        json.dumps(override_records, ensure_ascii=False),
        encoding="utf-8",
    )

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        project_count = session.scalar(select(func.count()).select_from(Project))
        project = session.get(Project, "project-1")
        development = session.get(Development, "project-1")

    assert summary.applied_point_override_count == 1
    assert project_count == 2
    assert project is not None
    assert development is not None
    assert project.longitude_gcj02 == 117.506401
    assert project.latitude_gcj02 == 39.501101
    assert development.longitude_gcj02 == 117.506401


def test_demo_import_applies_manual_overrides_to_project_view(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    demo_records = _build_demo_records()
    demo_records[0]["manual_overrides"] = {
        "display_name": "项目一（人工覆盖）",
        "price_total_text": "420万元/套（手工）",
    }
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        project = session.get(Project, "project-1")
        development = session.get(Development, "project-1")
        override = session.get(ManualOverride, "project-1:display_name")

    assert summary.stored_manual_override_count == 2
    assert project is not None
    assert development is not None
    assert override is not None
    assert development.display_name == "项目一"
    assert project.display_name == "项目一（人工覆盖）"
    assert project.price_total_text == "420万元/套（手工）"


def test_demo_import_upgrades_old_project_schema_and_preserves_raw_payload(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    demo_records = _build_demo_records()
    demo_records[0]["media"] = {
        "floorplans": [
            {
                "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.jpg",
            }
        ]
    }
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

    database_path = tmp_path / "visualization.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute(OLD_PROJECT_TABLE_SQL)
        connection.commit()

    settings = BackendSettings(
        database_path=database_path,
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with sqlite3.connect(database_path) as connection:
        project_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(project)").fetchall()
        }

    with Session(engine) as session:
        project = session.get(Project, "project-1")

    assert summary.imported_project_count == 2
    assert "raw_payload_json" in project_columns
    assert project is not None
    assert project.raw_payload_json is not None
    assert json.loads(project.raw_payload_json)["media"]["floorplans"][0]["media_relative_path"] == (
        "hedong-fang-demo/floorplans/project-1/01.jpg"
    )


def test_demo_import_syncs_copyable_media_artifacts_into_media_root(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    source_root = tmp_path / "source-artifacts"
    layout_source = source_root / "floorplans" / "project-1" / "01.jpg"
    photo_source = source_root / "photos" / "project-1" / "01.png"
    review_source = source_root / "floorplans" / "project-1" / "01-review.html"
    layout_source.parent.mkdir(parents=True, exist_ok=True)
    photo_source.parent.mkdir(parents=True, exist_ok=True)
    layout_source.write_bytes(b"layout-image")
    photo_source.write_bytes(b"album-photo")
    review_source.write_text("<html>not-an-image</html>", encoding="utf-8")

    demo_records = _build_demo_records()
    demo_records[0]["media"] = {
        "floorplans": [
            {
                "layout_name": "A1",
                "layout_structure": "2室2厅1卫",
                "layout_area_text": "建面 89㎡",
                "media_file_name": "01.jpg",
                "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.jpg",
                "source_artifact_path": str(layout_source),
                "detail_media_file_name": "01-review.png",
                "detail_media_relative_path": "hedong-fang-demo/floorplans/project-1/01-review.png",
                "detail_source_artifact_path": str(review_source),
            }
        ],
        "photos": [
            {
                "category_code": "901",
                "category_name": "交通图",
                "title": "电子地图",
                "media_file_name": "01.png",
                "media_relative_path": "hedong-fang-demo/photos/project-1/01.png",
                "source_artifact_path": str(photo_source),
            }
        ],
    }
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    assert (
        settings.media_root / "hedong-fang-demo" / "floorplans" / "project-1" / "01.jpg"
    ).read_bytes() == b"layout-image"
    assert (
        settings.media_root / "hedong-fang-demo" / "photos" / "project-1" / "01.png"
    ).read_bytes() == b"album-photo"
    assert not (
        settings.media_root / "hedong-fang-demo" / "floorplans" / "project-1" / "01-review.png"
    ).exists()


def test_demo_import_downloads_media_when_local_artifact_cannot_be_reused(
    tmp_path: Path,
    monkeypatch,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    source_root = tmp_path / "source-artifacts"
    layout_source = source_root / "floorplans" / "project-1" / "01.jpg"
    review_source = source_root / "floorplans" / "project-1" / "01-review.html"
    layout_source.parent.mkdir(parents=True, exist_ok=True)
    layout_source.write_bytes(b"layout-jpg")
    review_source.write_text("<html>not-an-image</html>", encoding="utf-8")

    downloaded_payloads = {
        "https://example.test/layout.png": b"layout-png",
        "https://example.test/review.png": b"review-png",
    }

    class _FakeHeaders:
        def __init__(self, content_type: str) -> None:
            self._content_type = content_type

        def get_content_type(self) -> str:
            return self._content_type

    class _FakeResponse:
        def __init__(self, payload: bytes) -> None:
            self.headers = _FakeHeaders("image/png")
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self) -> "_FakeResponse":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    def fake_urlopen(request, timeout: int = 30) -> _FakeResponse:
        del timeout
        return _FakeResponse(downloaded_payloads[request.full_url])

    monkeypatch.setattr("tj_house_backend.demo_import.urlopen", fake_urlopen)

    demo_records = _build_demo_records()
    demo_records[0]["media"] = {
        "floorplans": [
            {
                "layout_name": "A1",
                "layout_structure": "2室2厅1卫",
                "layout_area_text": "建面 89㎡",
                "media_file_name": "01.png",
                "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.png",
                "source_artifact_path": str(layout_source),
                "detail_media_file_name": "01-review.png",
                "detail_media_relative_path": "hedong-fang-demo/floorplans/project-1/01-review.png",
                "detail_source_artifact_path": str(review_source),
                "detail_image_url": "https://example.test/review.png",
                "image_items": [
                    {
                        "kind": "layout",
                        "media_file_name": "01.png",
                        "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.png",
                        "source_artifact_path": str(layout_source),
                        "source_image_url": "https://example.test/layout.png",
                    }
                ],
            }
        ]
    }
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    assert (
        settings.media_root / "hedong-fang-demo" / "floorplans" / "project-1" / "01.png"
    ).read_bytes() == b"layout-png"
    assert (
        settings.media_root / "hedong-fang-demo" / "floorplans" / "project-1" / "01-review.png"
    ).read_bytes() == b"review-png"


def test_demo_import_skips_incomplete_media_downloads(
    tmp_path: Path,
    monkeypatch,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    demo_records = _build_demo_records()
    demo_records[0]["media"] = {
        "floorplans": [
            {
                "layout_name": "A1",
                "layout_structure": "2室2厅1卫",
                "layout_area_text": "建面 89㎡",
                "media_file_name": "01.png",
                "media_relative_path": "hedong-fang-demo/floorplans/project-1/01.png",
                "source_image_url": "https://example.test/layout.png",
            }
        ]
    }
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

    class _FakeHeaders:
        def get_content_type(self) -> str:
            return "image/png"

    class _BrokenResponse:
        def __init__(self) -> None:
            self.headers = _FakeHeaders()

        def read(self) -> bytes:
            raise IncompleteRead(b"partial", 10)

        def __enter__(self) -> "_BrokenResponse":
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

    def fake_urlopen(request, timeout: int = 30) -> _BrokenResponse:
        del request, timeout
        return _BrokenResponse()

    monkeypatch.setattr("tj_house_backend.demo_import.urlopen", fake_urlopen)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )

    assert summary.imported_project_count == len(demo_records)
    assert not (
        settings.media_root / "hedong-fang-demo" / "floorplans" / "project-1" / "01.png"
    ).exists()


def test_demo_import_persists_project_boundaries_from_companion_dataset(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    boundary_json_path.write_text(
        json.dumps(_build_boundary_records(), ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        boundary = session.get(ProjectBoundary, "project-1")

    assert summary.stored_project_boundary_count == 1
    assert boundary is not None
    assert boundary.source == "baidu_consumer_page"
    assert boundary.geometry_gcj02_json is not None
    assert json.loads(boundary.geometry_gcj02_json)["type"] == "Polygon"
    assert len(json.loads(boundary.geometry_gcj02_json)["coordinates"][0]) == 4
    assert json.loads(boundary.geometry_bd_mercator_json)["coordinate_system"] == "baidu-mercator"


def test_demo_import_persists_transit_summary_from_companion_dataset(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    transit_summary_json_path = tmp_path / "transit-summary.json"
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    transit_summary_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "station_name": "顺驰桥",
                    "walking_distance_meters": 200,
                    "hub_code": "tj",
                    "commute_minutes": 25,
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        transit_summary_json_path=transit_summary_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        transit_summary_json_path=settings.transit_summary_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        project = session.get(Project, "project-1")
        source_values = list(
            session.scalars(
                select(SourceValue)
                .where(
                    SourceValue.project_id == "project-1",
                    SourceValue.source_name == "amap_transit_summary",
                )
                .order_by(SourceValue.field_name.asc())
            ).all()
        )

    assert project is not None
    assert project.metro_station_name == "顺驰桥"
    assert project.metro_walking_distance_meters == 200
    assert project.metro_commute_tianjin_minutes == 25
    assert project.metro_commute_tianjinxi_minutes is None
    assert project.metro_commute_tianjinbei_minutes is None
    assert project.metro_commute_hub_code == "tj"
    assert project.metro_commute_minutes == 25
    assert project.metro_commute_summary_text == "顺驰桥 200m/天津 28min"
    assert json.loads(project.metro_commute_targets_json) == [
        {
            "target_code": "tj",
            "target_label": "天津",
            "commute_minutes": 25,
        }
    ]
    source_values_by_field = {
        item.field_name: json.loads(item.field_value)
        for item in source_values
    }
    assert [item.field_name for item in source_values] == sorted(
        [
            "metro_commute_hub_code",
            "metro_commute_minutes",
            "metro_commute_summary_text",
            "metro_commute_targets_json",
            "metro_commute_tianjin_minutes",
            "metro_commute_tianjinbei_minutes",
            "metro_commute_tianjinxi_minutes",
            "metro_station_name",
            "metro_walking_distance_meters",
        ]
    )
    assert source_values_by_field["metro_commute_targets_json"] == [
        {
            "target_code": "tj",
            "target_label": "天津",
            "commute_minutes": 25,
        }
    ]
    assert source_values_by_field["metro_commute_tianjinbei_minutes"] is None
    assert source_values_by_field["metro_commute_tianjinxi_minutes"] is None


def test_demo_import_refreshes_project_boundary_without_duplicates(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_records = _build_boundary_records()
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    boundary_json_path.write_text(json.dumps(boundary_records, ensure_ascii=False), encoding="utf-8")

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    boundary_records[0]["source"] = "amap_consumer_page"
    boundary_records[0]["source_detail"] = "boundary_overlay_candidate"
    boundary_records[0]["geometry_bd_mercator"] = None
    boundary_records[0]["geometry_gcj02"]["points"] = [
        {"lng": 117.20, "lat": 39.10},
        {"lng": 117.21, "lat": 39.10},
        {"lng": 117.215, "lat": 39.105},
        {"lng": 117.21, "lat": 39.11},
        {"lng": 117.20, "lat": 39.10},
    ]
    boundary_json_path.write_text(json.dumps(boundary_records, ensure_ascii=False), encoding="utf-8")

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        boundary_count = session.scalar(select(func.count()).select_from(ProjectBoundary))
        boundary = session.get(ProjectBoundary, "project-1")

    assert summary.stored_project_boundary_count == 1
    assert boundary_count == 1
    assert boundary is not None
    assert boundary.source == "amap_consumer_page"
    assert boundary.source_detail == "boundary_overlay_candidate"
    assert boundary.geometry_bd_mercator_json is None
    assert len(json.loads(boundary.geometry_gcj02_json)["coordinates"][0]) == 5


def test_demo_import_persists_boundary_candidates_from_source_and_alias_inputs(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_alias_json_path = tmp_path / "boundary-alias.json"
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    boundary_json_path.write_text(json.dumps(_build_boundary_records(), ensure_ascii=False), encoding="utf-8")
    boundary_alias_json_path.write_text(
        json.dumps(_build_boundary_alias_records(), ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        candidate_count = session.scalar(select(func.count()).select_from(ProjectBoundaryCandidate))
        candidates = list(
            session.scalars(
                select(ProjectBoundaryCandidate)
                .where(ProjectBoundaryCandidate.project_id == "project-1")
                .order_by(ProjectBoundaryCandidate.source.asc())
            ).all()
        )

    assert summary.stored_project_boundary_candidate_count == 2
    assert candidate_count == 2
    assert len(candidates) == 2
    assert candidates[0].review_status == "pending"
    assert candidates[1].source == "baidu_consumer_page"


def test_demo_import_persists_point_candidates_from_companion_dataset(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"
    demo_json_path.write_text(json.dumps(_build_demo_records(), ensure_ascii=False), encoding="utf-8")
    point_candidate_json_path.write_text(
        json.dumps(_build_point_candidate_records(), ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        point_candidate_json_path=point_candidate_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        candidate_count = session.scalar(select(func.count()).select_from(ProjectPointCandidate))
        candidates = list(
            session.scalars(
                select(ProjectPointCandidate)
                .where(ProjectPointCandidate.project_id == "project-1")
                .order_by(ProjectPointCandidate.title.asc())
            ).all()
        )

    assert summary.stored_point_candidate_count == 2
    assert candidate_count == 2
    assert len(candidates) == 2
    assert candidates[0].title == "项目一小区"
    assert candidates[0].review_status == "pending"
    assert candidates[1].is_sales_center is True


def test_demo_import_preserves_candidate_review_state_and_runtime_override_across_reimport(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"
    demo_records = _build_demo_records()
    candidate_records = _build_point_candidate_records()
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")
    point_candidate_json_path.write_text(
        json.dumps(candidate_records, ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        point_candidate_json_path=point_candidate_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        candidate = session.scalars(
            select(ProjectPointCandidate).where(ProjectPointCandidate.project_id == "project-1")
        ).first()
        assert candidate is not None
        candidate.review_status = "rejected"
        candidate.review_note = "manually rejected"
        session.add(
            ProjectPointOverride(
                project_id="project-1",
                source_type="manual_drag",
                longitude=117.500001,
                latitude=39.500001,
                longitude_wgs84=117.500001,
                latitude_wgs84=39.500001,
                longitude_gcj02=117.506401,
                latitude_gcj02=39.501101,
                coordinate_system="wgs84",
                coordinate_status="runtime_manual_override",
                coordinate_source="local_project_editor_manual_drag",
                note="manual correction",
                updated_at="2026-04-01T00:00:00Z",
            )
        )
        session.commit()

    demo_records[0]["display_name"] = "项目一（更新）"
    candidate_records[0]["title"] = "项目一小区（更新）"
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")
    point_candidate_json_path.write_text(
        json.dumps(candidate_records, ensure_ascii=False),
        encoding="utf-8",
    )

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        project = session.get(Project, "project-1")
        development = session.get(Development, "project-1")
        point_override = session.get(ProjectPointOverride, "project-1")
        candidate = session.scalars(
            select(ProjectPointCandidate).where(ProjectPointCandidate.project_id == "project-1")
        ).first()

    assert summary.stored_runtime_point_override_count == 1
    assert project is not None
    assert development is not None
    assert point_override is not None
    assert candidate is not None
    assert development.display_name == "项目一（更新）"
    assert project.display_name == "项目一（更新）"
    assert project.longitude_gcj02 == 117.506401
    assert project.latitude_gcj02 == 39.501101
    assert point_override.coordinate_source == "local_project_editor_manual_drag"
    assert candidate.review_status == "rejected"
    assert candidate.review_note == "manually rejected"
    assert candidate.title == "项目一小区（更新）"


def test_demo_import_preserves_boundary_candidate_review_state_and_runtime_override_across_reimport(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_alias_json_path = tmp_path / "boundary-alias.json"
    demo_records = _build_demo_records()
    boundary_records = _build_boundary_records()
    boundary_alias_records = _build_boundary_alias_records()
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")
    boundary_json_path.write_text(json.dumps(boundary_records, ensure_ascii=False), encoding="utf-8")
    boundary_alias_json_path.write_text(
        json.dumps(boundary_alias_records, ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        candidate = session.scalars(
            select(ProjectBoundaryCandidate)
            .where(ProjectBoundaryCandidate.project_id == "project-1")
            .where(ProjectBoundaryCandidate.source == "amap_consumer_page")
        ).one()
        candidate.review_status = "accepted"
        candidate.review_note = "selected manually"
        session.add(
            ProjectBoundaryOverride(
                project_id="project-1",
                source_type="candidate_select",
                source_candidate_id=candidate.candidate_id,
                boundary_type=candidate.boundary_type,
                source=candidate.source,
                source_detail=candidate.source_detail,
                confidence=candidate.confidence,
                captured_at=candidate.captured_at,
                source_artifact_path=candidate.source_artifact_path,
                notes_json=candidate.notes_json,
                geometry_gcj02_json=candidate.geometry_gcj02_json,
                geometry_wgs84_json=candidate.geometry_wgs84_json,
                geometry_bd09ll_json=candidate.geometry_bd09ll_json,
                geometry_bd_mercator_json=candidate.geometry_bd_mercator_json,
                note="manual boundary selection",
                updated_at="2026-04-01T00:00:00Z",
            )
        )
        session.commit()

    boundary_alias_records[0]["query"] = "项目一别名（更新）"
    boundary_alias_records[0]["geometry_gcj02"]["points"] = [
        {"lng": 117.205, "lat": 39.105},
        {"lng": 117.216, "lat": 39.105},
        {"lng": 117.217, "lat": 39.111},
        {"lng": 117.216, "lat": 39.116},
        {"lng": 117.210, "lat": 39.116},
        {"lng": 117.205, "lat": 39.105},
    ]
    boundary_alias_json_path.write_text(
        json.dumps(boundary_alias_records, ensure_ascii=False),
        encoding="utf-8",
    )

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        point_override_json_path=settings.point_override_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        boundary_override = session.get(ProjectBoundaryOverride, "project-1")
        candidate = session.scalars(
            select(ProjectBoundaryCandidate)
            .where(ProjectBoundaryCandidate.project_id == "project-1")
            .where(ProjectBoundaryCandidate.source == "amap_consumer_page")
        ).one()

    assert summary.stored_runtime_boundary_override_count == 1
    assert boundary_override is not None
    assert boundary_override.source == "amap_consumer_page"
    assert candidate.review_status == "accepted"
    assert candidate.review_note == "selected manually"
    assert candidate.query == "项目一别名（更新）"
    assert len(json.loads(candidate.geometry_gcj02_json)["coordinates"][0]) == 6


def test_demo_import_prunes_projects_removed_from_reference_dataset(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"

    demo_records = _build_demo_records()
    boundary_records = _build_boundary_records()
    point_candidate_records = _build_point_candidate_records()
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")
    boundary_json_path.write_text(json.dumps(boundary_records, ensure_ascii=False), encoding="utf-8")
    point_candidate_json_path.write_text(
        json.dumps(point_candidate_records, ensure_ascii=False),
        encoding="utf-8",
    )

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        point_candidate_json_path=point_candidate_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)

    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    demo_json_path.write_text(
        json.dumps([demo_records[0]], ensure_ascii=False),
        encoding="utf-8",
    )
    boundary_json_path.write_text(
        json.dumps([boundary_records[0]], ensure_ascii=False),
        encoding="utf-8",
    )
    point_candidate_json_path.write_text(
        json.dumps([point_candidate_records[0]], ensure_ascii=False),
        encoding="utf-8",
    )

    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        assert session.get(Project, "project-1") is not None
        assert session.get(Development, "project-1") is not None
        assert session.get(ProjectBoundary, "project-1") is not None
        assert session.get(Project, "project-2") is None
        assert session.get(Development, "project-2") is None
        assert session.scalar(
            select(func.count()).select_from(ProjectBoundary)
        ) == 1
        assert session.scalar(
            select(func.count()).select_from(ProjectPointCandidate)
        ) == 1

    assert summary.imported_project_count == 1
    assert summary.stored_project_count == 1
    assert summary.stored_development_count == 1
