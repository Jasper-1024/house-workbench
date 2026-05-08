from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from tj_house_backend.config import BackendSettings
from tj_house_backend.database import (
    create_engine_from_settings,
    create_session_factory,
    initialize_database,
    initialize_runtime_editing_support,
)
from tj_house_backend.decision_scenes import (
    _count_delivery_delay_months,
    _score_objective_dimension,
    _score_total_area,
    _score_total_price,
)
from tj_house_backend.demo_import import import_demo_dataset
from tj_house_backend.main import create_app
from tj_house_backend.models import (
    Base,
    Development,
    DecisionSceneDimension,
    Project,
    ProjectBuildingRoom,
    ProjectBuildingRoomStatusOverride,
    ProjectBoundaryCandidate,
    ProjectFloorplan,
    ProjectPointCandidate,
)


EDIT_LEASE_USER_HEADER = "X-Forwarded-User"
EDIT_LEASE_TOKEN_HEADER = "X-TJ-House-Lease-Token"
EXPECTED_REVISION_HEADER = "X-TJ-House-Expected-Revision"


class ApiClient:
    def __init__(self, app, *, base_url: str = "http://testserver") -> None:
        self.app = app
        self.base_url = base_url

    async def _request_async(self, method: str, url: str, **kwargs) -> httpx.Response:
        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url=self.base_url,
            follow_redirects=True,
        ) as client:
            return await client.request(method, url, **kwargs)

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        return asyncio.run(self._request_async(method, url, **kwargs))

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)

    def options(self, url: str, **kwargs) -> httpx.Response:
        return self.request("OPTIONS", url, **kwargs)


def _request_headers(
    *,
    user: str = "editor",
    lease_token: str | None = None,
    expected_revision: int | None = None,
) -> dict[str, str]:
    headers = {EDIT_LEASE_USER_HEADER: user}
    if lease_token is not None:
        headers[EDIT_LEASE_TOKEN_HEADER] = lease_token
    if expected_revision is not None:
        headers[EXPECTED_REVISION_HEADER] = str(expected_revision)
    return headers


def _acquire_edit_lease(
    client: ApiClient,
    *,
    user: str = "editor",
    client_id: str = "editor-tab",
    editing_project_id: str | None = "demo-1",
) -> dict[str, object]:
    response = client.post(
        "/edit-lease/acquire",
        json={
            "client_id": client_id,
            "editing_project_id": editing_project_id,
        },
        headers=_request_headers(user=user),
    )
    assert response.status_code == 200
    return response.json()


def _write_demo_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "demo-1",
                    "display_name": "演示项目",
                    "fang_alias": "示范园,演示花园",
                    "district": "河东区",
                    "address": "天津站附近",
                    "sale_status": "在售",
                    "house_type_text": "三居",
                    "metro_station_name": "顺驰桥",
                    "metro_walking_distance_meters": 200,
                    "metro_commute_tianjin_minutes": 25,
                    "metro_commute_tianjinxi_minutes": 29,
                    "metro_commute_tianjinbei_minutes": 31,
                    "metro_commute_hub_code": "tj",
                    "metro_commute_minutes": 25,
                    "metro_commute_summary_text": "顺驰桥 200m/天津 28min 天津西 32min 天津北 34min",
                    "price_unit_yuan_per_sqm": 35000.0,
                    "price_total_text": "300-500万元/套",
                    "finish_year": 2027,
                    "longitude_wgs84": 117.2,
                    "latitude_wgs84": 39.1,
                    "longitude_gcj02": 117.2064,
                    "latitude_gcj02": 39.1011,
                    "official_developer_names": ["开发商甲"],
                    "official_project_names": ["演示项目1号楼"],
                    "official_permit_numbers": ["2026-0001"],
                    "official_usage_types": ["住宅"],
                    "media": {
                        "floorplans": [
                            {
                                "sort_order": 0,
                                "layout_name": "建面 97㎡",
                                "layout_structure": "3室2厅2卫",
                                "entry_area_text": "81.9㎡",
                                "total_area_text": "96.8㎡",
                                "layout_area_sqm": 97.0,
                                "layout_tags": ["明卫", "双卧朝南"],
                                "media_relative_path": "hedong-fang-demo/floorplans/demo-1/01.jpg",
                                "thumbnail_url": "https://example.com/floorplan-thumb.jpg",
                                "detail_page_url": "https://example.com/floorplan-detail",
                                "detail_media_file_name": "01-review.png",
                                "detail_media_relative_path": "hedong-fang-demo/floorplans/demo-1/01-review.png",
                                "detail_media_url": "/media/hedong-fang-demo/floorplans/demo-1/01-review.png",
                                "building_distribution_text": "1#、2#",
                                "building_distribution": ["1#", "2#"],
                                "price_total_effective_text": "268万元/套",
                                "price_total_effective_min_wan": 268.0,
                                "price_total_effective_source": "detail_page_corrected",
                                "image_items": [
                                    {
                                        "kind": "review",
                                        "label": "评测图",
                                        "sort_order": 0,
                                        "media_file_name": "01-review.png",
                                        "media_relative_path": "hedong-fang-demo/floorplans/demo-1/01-review.png",
                                        "media_url": "/media/hedong-fang-demo/floorplans/demo-1/01-review.png",
                                    },
                                    {
                                        "kind": "layout",
                                        "label": "户型图",
                                        "sort_order": 1,
                                        "media_file_name": "01.jpg",
                                        "media_relative_path": "hedong-fang-demo/floorplans/demo-1/01.jpg",
                                        "media_url": "/media/hedong-fang-demo/floorplans/demo-1/01.jpg",
                                    },
                                ],
                            }
                        ],
                        "photos": [
                            {
                                "sort_order": 0,
                                "category_name": "效果图",
                                "title": "主视觉",
                                "media_relative_path": "hedong-fang-demo/photos/demo-1/01.jpg",
                                "thumbnail_url": "https://example.com/photo-thumb.jpg",
                            }
                        ],
                    },
                    "fang_data": {
                        "room_preview": {
                            "summary": {
                                "preview_status": "success",
                                "preview_current_building_title": "演示项目1#",
                                "project_total_rooms": 88,
                                "preview_room_count": 2,
                                "preview_status_counts": {"未售": 2},
                                "preview_first_room_number": "1101",
                            },
                            "sample_preview": {
                                "current_building_title": "演示项目1#",
                                "current_building_summary_text": "1个单元 22户 共11层",
                                "floor_labels": ["11层"],
                                "unit_columns": ["1单元", "1单元"],
                                "room_count": 2,
                                "status_counts": {"未售": 2},
                                "room_cells": [
                                    {
                                        "floor_label": "11层",
                                        "column_index": 0,
                                        "unit_name": "1单元",
                                        "sale_status": "未售",
                                        "room_number": "1101",
                                        "area_text": "97㎡",
                                        "area_sqm": 97.0,
                                        "price_text": "27628",
                                        "unit_price_yuan_per_sqm": 27628.0,
                                    }
                                ],
                            },
                        }
                    },
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_floorplan_enrichment_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "demo-1",
                    "floorplans": [
                        {
                            "source_hxid": "132247",
                            "layout_area_sqm": 97.0,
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
                                }
                            ],
                            "image_items": [
                                {
                                    "kind": "space_ruler",
                                    "label": "空间尺寸图",
                                    "sort_order": 2,
                                    "media_file_name": "space-ruler.png",
                                    "media_relative_path": "fang-mobile/floorplans/demo-1/space-ruler.png",
                                    "media_url": "/media/fang-mobile/floorplans/demo-1/space-ruler.png",
                                    "source_image_url": "https://img.example.test/space-ruler-big.png",
                                    "thumbnail_url": "https://img.example.test/space-ruler-thumb.png",
                                    "source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-floorplan-enrichment/demo/space-ruler.png",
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


def _write_building_sales_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "demo-1",
                    "buildings": [
                        {
                            "building_id": "demo-1:building:1",
                            "building_name": "1#",
                            "dongid": "172054",
                            "sales_status_url": "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/",
                            "sort_order": 0,
                            "point_longitude_gcj02": 117.20645,
                            "point_latitude_gcj02": 39.10115,
                            "point_source": "manual",
                        }
                    ],
                    "sales_runs": [
                        {
                            "sales_run_id": "demo-1:sales-run:20260407",
                            "source_name": "fang_mobile_houseprice",
                            "capture_time": "2026-04-07T10:00:00Z",
                            "source_artifact_path": "pipeline/artifacts/preserved_runs/fang-mobile-building-sales/demo",
                            "status": "success",
                            "buildings": [
                                {
                                    "building_id": "demo-1:building:1",
                                    "building_name": "1#",
                                    "dongid": "172054",
                                    "sales_status_url": "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/",
                                    "rooms": [
                                        {
                                            "room_label": "1#-1单元-11-1101",
                                            "unit_no": "1单元",
                                            "floor_no": "11",
                                            "room_no": "1101",
                                            "status_code": "unsold",
                                            "status_color": "#33CC00",
                                            "building_area_text": "97㎡",
                                            "building_area_sqm": 97.0,
                                            "source_hxid": "132247",
                                        },
                                        {
                                            "room_label": "1#-1单元-10-1001",
                                            "unit_no": "1单元",
                                            "floor_no": "10",
                                            "room_no": "1001",
                                            "status_code": "sold",
                                            "status_color": "#FF0000",
                                            "building_area_text": "97㎡",
                                            "building_area_sqm": 97.0,
                                            "source_hxid": "132247",
                                        },
                                    ],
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


def _write_boundary_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "demo-1",
                    "boundary_type": "project_polygon",
                    "source": "baidu_consumer_page",
                    "source_detail": "window.innerPoints",
                    "confidence": "high",
                    "captured_at": "2026-03-31",
                    "source_artifact_path": "pipeline/artifacts/preserved_runs/baidu-boundary-probe-cdp/demo-1",
                    "notes": ["raw-baidu-geometry-preserved"],
                    "geometry_gcj02": {
                        "coordinate_system": "gcj02",
                        "point_count": 4,
                        "closed": True,
                        "bbox": {
                            "min_lng": 117.2064,
                            "max_lng": 117.2074,
                            "min_lat": 39.1011,
                            "max_lat": 39.1021,
                        },
                        "points": [
                            {"lng": 117.2064, "lat": 39.1011},
                            {"lng": 117.2074, "lat": 39.1011},
                            {"lng": 117.2074, "lat": 39.1021},
                            {"lng": 117.2064, "lat": 39.1011},
                        ],
                    },
                    "geometry_wgs84": {
                        "coordinate_system": "wgs84",
                        "point_count": 4,
                        "closed": True,
                        "bbox": {
                            "min_lng": 117.2000,
                            "max_lng": 117.2010,
                            "min_lat": 39.1000,
                            "max_lat": 39.1010,
                        },
                        "points": [
                            {"lng": 117.2, "lat": 39.1},
                            {"lng": 117.201, "lat": 39.1},
                            {"lng": 117.201, "lat": 39.101},
                            {"lng": 117.2, "lat": 39.1},
                        ],
                    },
                    "geometry_bd09ll": {
                        "coordinate_system": "bd09ll",
                        "point_count": 4,
                        "closed": True,
                        "bbox": {
                            "min_lng": 117.2128,
                            "max_lng": 117.2138,
                            "min_lat": 39.1072,
                            "max_lat": 39.1082,
                        },
                        "points": [
                            {"lng": 117.2128, "lat": 39.1072},
                            {"lng": 117.2138, "lat": 39.1072},
                            {"lng": 117.2138, "lat": 39.1082},
                            {"lng": 117.2128, "lat": 39.1072},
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
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_point_candidate_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "demo-1",
                    "query": "演示项目别名",
                    "query_source": "alias",
                    "source_api": "amap_jsapi_alias_batch",
                    "amap_id": "AMAP-DEMO-1",
                    "title": "演示项目小区",
                    "category_text": "商务住宅;住宅区;住宅小区",
                    "address": "天津站附近",
                    "district_text": "河东区",
                    "longitude_gcj02": 117.2264,
                    "latitude_gcj02": 39.1211,
                    "longitude_wgs84": 117.22,
                    "latitude_wgs84": 39.12,
                    "drift_distance_meters": 50.0,
                    "classification": "review_large_drift",
                    "is_sales_center": False,
                    "is_auxiliary_poi": False,
                    "is_residential_candidate": True,
                    "query_matches_title": False,
                    "source_run_id": "20260401T031849Z",
                    "source_artifact_path": "pipeline/artifacts/project_point_reconciliation/20260401T031849Z",
                    "raw_item": {
                        "id": "AMAP-DEMO-1",
                        "name": "演示项目小区",
                        "type": "商务住宅;住宅区;住宅小区",
                        "location": "117.2264,39.1211",
                    },
                },
                {
                    "project_id": "demo-1",
                    "query": "演示项目别名",
                    "query_source": "alias",
                    "source_api": "amap_jsapi_alias_batch",
                    "amap_id": "AMAP-DEMO-2",
                    "title": "演示项目营销中心",
                    "category_text": "商务住宅;售楼处;营销中心",
                    "address": "天津站附近营销中心",
                    "district_text": "河东区",
                    "longitude_gcj02": 117.2364,
                    "latitude_gcj02": 39.1311,
                    "longitude_wgs84": 117.23,
                    "latitude_wgs84": 39.13,
                    "drift_distance_meters": 120.0,
                    "classification": "review_large_drift",
                    "is_sales_center": True,
                    "is_auxiliary_poi": False,
                    "is_residential_candidate": False,
                    "query_matches_title": False,
                    "source_run_id": "20260401T031849Z",
                    "source_artifact_path": "pipeline/artifacts/project_point_reconciliation/20260401T031849Z",
                    "raw_item": {
                        "id": "AMAP-DEMO-2",
                        "name": "演示项目营销中心",
                        "type": "商务住宅;售楼处;营销中心",
                        "location": "117.2364,39.1311",
                    },
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_boundary_alias_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "demo-1",
                    "display_name": "演示项目",
                    "query": "演示项目别名",
                    "boundary_type": "project_polygon",
                    "source": "amap_consumer_page",
                    "source_detail": "outline-polygon",
                    "confidence": "medium",
                    "captured_at": "2026-04-01",
                    "source_artifact_path": "pipeline/artifacts/project_boundary_alias_compare/demo-1",
                    "notes": ["alias-derived"],
                    "geometry_gcj02": {
                        "coordinate_system": "gcj02",
                        "point_count": 5,
                        "closed": True,
                        "bbox": {
                            "min_lng": 117.2260,
                            "max_lng": 117.2272,
                            "min_lat": 39.1208,
                            "max_lat": 39.1219,
                        },
                        "points": [
                            {"lng": 117.2260, "lat": 39.1208},
                            {"lng": 117.2272, "lat": 39.1208},
                            {"lng": 117.2272, "lat": 39.1219},
                            {"lng": 117.2265, "lat": 39.1219},
                            {"lng": 117.2260, "lat": 39.1208},
                        ],
                    },
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_duplicate_boundary_candidates_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "demo-1",
                    "display_name": "演示项目",
                    "query": "演示项目别名A",
                    "boundary_type": "project_polygon",
                    "source": "amap_consumer_page",
                    "source_detail": "outline-polygon",
                    "confidence": "medium",
                    "captured_at": "2026-04-01",
                    "source_artifact_path": "pipeline/artifacts/project-boundary-groups/demo-1-a",
                    "notes": ["duplicate-source-geometry"],
                    "geometry_gcj02": {
                        "coordinate_system": "gcj02",
                        "point_count": 4,
                        "closed": True,
                        "bbox": {
                            "min_lng": 117.2064,
                            "max_lng": 117.2074,
                            "min_lat": 39.1011,
                            "max_lat": 39.1021,
                        },
                        "points": [
                            {"lng": 117.2064, "lat": 39.1011},
                            {"lng": 117.2074, "lat": 39.1011},
                            {"lng": 117.2074, "lat": 39.1021},
                            {"lng": 117.2064, "lat": 39.1011},
                        ],
                    },
                },
                {
                    "project_id": "demo-1",
                    "display_name": "演示项目",
                    "query": "演示项目别名B",
                    "boundary_type": "project_polygon",
                    "source": "baidu_consumer_page",
                    "source_detail": "window.innerPoints.alias",
                    "confidence": "medium",
                    "captured_at": "2026-04-01",
                    "source_artifact_path": "pipeline/artifacts/project-boundary-groups/demo-1-b",
                    "notes": ["duplicate-source-geometry"],
                    "geometry_gcj02": {
                        "coordinate_system": "gcj02",
                        "point_count": 4,
                        "closed": True,
                        "bbox": {
                            "min_lng": 117.2064,
                            "max_lng": 117.2074,
                            "min_lat": 39.1011,
                            "max_lat": 39.1021,
                        },
                        "points": [
                            {"lng": 117.2064, "lat": 39.1011},
                            {"lng": 117.2074, "lat": 39.1011},
                            {"lng": 117.2074, "lat": 39.1021},
                            {"lng": 117.2064, "lat": 39.1011},
                        ],
                    },
                },
                {
                    "project_id": "demo-1",
                    "display_name": "演示项目",
                    "query": "演示项目别名C",
                    "boundary_type": "project_polygon",
                    "source": "amap_consumer_page",
                    "source_detail": "outline-polygon.distinct",
                    "confidence": "medium",
                    "captured_at": "2026-04-01",
                    "source_artifact_path": "pipeline/artifacts/project-boundary-groups/demo-1-c",
                    "notes": ["distinct-geometry"],
                    "geometry_gcj02": {
                        "coordinate_system": "gcj02",
                        "point_count": 5,
                        "closed": True,
                        "bbox": {
                            "min_lng": 117.2260,
                            "max_lng": 117.2272,
                            "min_lat": 39.1208,
                            "max_lat": 39.1219,
                        },
                        "points": [
                            {"lng": 117.2260, "lat": 39.1208},
                            {"lng": 117.2272, "lat": 39.1208},
                            {"lng": 117.2272, "lat": 39.1219},
                            {"lng": 117.2265, "lat": 39.1219},
                            {"lng": 117.2260, "lat": 39.1208},
                        ],
                    },
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_health_returns_not_ready_before_database_initialization(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )

    read_only_settings = BackendSettings(
        database_path=settings.database_path,
        demo_json_path=settings.demo_json_path,
        media_root=settings.media_root,
    )
    client = ApiClient(create_app(read_only_settings))

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "not_ready"


def test_health_returns_ok_after_database_initialization(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    initialize_database(engine, settings.database_path)

    read_only_settings = BackendSettings(
        database_path=settings.database_path,
        demo_json_path=settings.demo_json_path,
        media_root=settings.media_root,
    )
    client = ApiClient(create_app(read_only_settings))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["checks"]["database"] == "ok"


def test_projects_endpoints_return_expected_shapes(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    read_only_settings = BackendSettings(
        database_path=settings.database_path,
        demo_json_path=settings.demo_json_path,
        media_root=settings.media_root,
    )
    client = ApiClient(create_app(read_only_settings))

    list_response = client.get("/projects")
    detail_response = client.get("/projects/demo-1")
    missing_response = client.get("/projects/missing-project")

    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["total"] == 1
    assert list_payload["items"][0]["project_id"] == "demo-1"
    assert list_payload["items"][0]["longitude_gcj02"] == 117.2064
    assert list_payload["items"][0]["house_type_text"] == "三居"
    assert list_payload["items"][0]["metro_commute_targets"] == [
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
    assert list_payload["items"][0]["metro_commute_tianjin_minutes"] == 25
    assert list_payload["items"][0]["metro_commute_tianjinxi_minutes"] == 29
    assert list_payload["items"][0]["metro_commute_tianjinbei_minutes"] == 31
    assert (
        list_payload["items"][0]["metro_commute_summary_text"]
        == "顺驰桥 200m/天津 28min 天津西 32min 天津北 34min"
    )
    assert list_payload["items"][0]["fang_alias"] == "示范园,演示花园"
    assert list_payload["items"][0]["decision_tag_counts"] == {
        "follow": 0,
        "important": 0,
        "sprint": 0,
    }
    assert list_payload["items"][0]["sales_available_room_count"] is None
    assert list_payload["items"][0]["sales_sold_room_count"] is None
    assert list_payload["items"][0]["sales_total_room_count"] is None
    assert list_payload["items"][0]["sales_sold_rate_percent"] is None
    assert list_payload["items"][0]["boundary_summary"]["source"] == "baidu_consumer_page"
    assert list_payload["items"][0]["boundary_summary"]["confidence"] == "high"
    assert list_payload["items"][0]["boundary_summary"]["geometry_gcj02"]["type"] == "Polygon"
    assert list_payload["items"][0]["boundary_summary"]["geometry_gcj02"]["part_count"] == 1
    assert list_payload["items"][0]["boundary_summary"]["geometry_gcj02"]["point_count"] == 4

    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["project_id"] == "demo-1"
    assert detail_payload["fang_alias"] == "示范园,演示花园"
    assert detail_payload["decision_tag_counts"] == {
        "follow": 0,
        "important": 0,
        "sprint": 0,
    }
    assert detail_payload["media"]["floorplans"][0]["decision_tag"] is None
    assert detail_payload["metro_station_name"] == "顺驰桥"
    assert detail_payload["metro_walking_distance_meters"] == 200
    assert detail_payload["metro_commute_targets"] == [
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
    assert detail_payload["metro_commute_tianjin_minutes"] == 25
    assert detail_payload["metro_commute_tianjinxi_minutes"] == 29
    assert detail_payload["metro_commute_tianjinbei_minutes"] == 31
    assert detail_payload["metro_commute_hub_code"] == "tj"
    assert detail_payload["metro_commute_minutes"] == 25
    assert (
        detail_payload["metro_commute_summary_text"]
        == "顺驰桥 200m/天津 28min 天津西 32min 天津北 34min"
    )
    assert detail_payload["official_developer_names"] == ["开发商甲"]
    assert detail_payload["official_permit_numbers"] == ["2026-0001"]
    assert detail_payload["boundary"]["source"] == "baidu_consumer_page"
    assert detail_payload["boundary"]["geometry_gcj02"]["type"] == "Polygon"
    assert detail_payload["boundary"]["geometry_gcj02"]["part_count"] == 1
    assert detail_payload["boundary"]["geometry_gcj02"]["point_count"] == 4
    assert detail_payload["boundary"]["geometry_bd_mercator"]["coordinate_system"] == (
        "baidu-mercator"
    )
    assert detail_payload["media"]["floorplan_count"] == 1
    assert detail_payload["media"]["photo_count"] == 1
    assert detail_payload["media"]["floorplans"][0]["local_media_url"] == (
        "/media/hedong-fang-demo/floorplans/demo-1/01.jpg"
    )
    assert detail_payload["media"]["floorplans"][0]["image_items"][0]["local_media_url"] == (
        "/media/hedong-fang-demo/floorplans/demo-1/01-review.png"
    )
    assert detail_payload["media"]["floorplans"][0]["image_items"][1]["local_media_url"] == (
        "/media/hedong-fang-demo/floorplans/demo-1/01.jpg"
    )
    assert detail_payload["media"]["floorplans"][0]["building_distribution"] == ["1#", "2#"]
    assert detail_payload["media"]["floorplans"][0]["entry_area_text"] == "81.9㎡"
    assert detail_payload["media"]["floorplans"][0]["total_area_text"] == "96.8㎡"
    assert detail_payload["media"]["floorplans"][0]["price_total_effective_text"] == "268万元/套"
    assert detail_payload["room_status_preview"]["summary"]["preview_current_building_title"] == (
        "演示项目1#"
    )
    assert detail_payload["room_status_preview"]["sample_preview"]["room_cells"][0]["room_number"] == (
        "1101"
    )

    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == "project not found"


def test_project_detail_exposes_buildings_and_enriched_floorplan_sections(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    building_sales_json_path = tmp_path / "building-sales.json"
    floorplan_enrichment_json_path = tmp_path / "floorplan-enrichment.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_building_sales_file(building_sales_json_path)
    _write_floorplan_enrichment_file(floorplan_enrichment_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        building_sales_json_path=building_sales_json_path,
        floorplan_enrichment_json_path=floorplan_enrichment_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        floorplan_enrichment_json_path=settings.floorplan_enrichment_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    list_response = client.get("/projects")
    detail_response = client.get("/projects/demo-1")

    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["items"][0]["sales_available_room_count"] == 1
    assert list_payload["items"][0]["sales_sold_room_count"] == 1
    assert list_payload["items"][0]["sales_total_room_count"] == 2
    assert list_payload["items"][0]["sales_sold_rate_percent"] == 50

    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["buildings"][0]["building_id"] == "demo-1:building:1"
    assert detail_payload["buildings"][0]["sales_status_url"] == (
        "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/"
    )
    assert detail_payload["sales_available_room_count"] == 1
    assert detail_payload["sales_sold_room_count"] == 1
    assert detail_payload["sales_total_room_count"] == 2
    assert detail_payload["sales_sold_rate_percent"] == 50
    assert detail_payload["buildings"][0]["sale_state"] == "available"
    assert detail_payload["buildings"][0]["floorplans"][0]["available_room_count"] == 1
    assert detail_payload["buildings"][0]["floorplans"][0]["sold_room_count"] == 1
    assert detail_payload["buildings"][0]["floorplans"][0]["available_floors"] == ["11"]
    assert detail_payload["buildings"][0]["rooms"][0]["floor_no"] == "11"
    assert detail_payload["buildings"][0]["rooms"][0]["room_no"] == "1101"
    assert detail_payload["buildings"][0]["rooms"][0]["status_code"] == "unsold"

    floorplan_payload = detail_payload["media"]["floorplans"][0]
    assert floorplan_payload["source_hxid"] == "132247"
    assert floorplan_payload["orientation_text"] == "南北"
    assert floorplan_payload["mobile_detail_url"] == "https://m.fang.com/xf/tj/1110130049/132247.htm"
    assert floorplan_payload["metrics"][0]["group_key"] == "space"
    assert floorplan_payload["metrics"][0]["value_text"] == "3.6米"
    assert floorplan_payload["gallery_groups"][2]["kind"] == "space_ruler"
    assert floorplan_payload["gallery_groups"][2]["items"][0]["thumbnail_url"] == (
        "https://img.example.test/space-ruler-thumb.png"
    )


def test_building_sales_edit_session_updates_effective_detail_and_preserves_raw_room_snapshots(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    building_sales_json_path = tmp_path / "building-sales.json"
    _write_demo_file(demo_json_path)
    _write_building_sales_file(building_sales_json_path)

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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    initial_detail = client.get("/projects/demo-1")
    assert initial_detail.status_code == 200
    initial_payload = initial_detail.json()
    room_payload = initial_payload["buildings"][0]["rooms"][0]
    assert room_payload["status_code"] == "unsold"

    lease = _acquire_edit_lease(client)
    lease_token = str(lease["lease_token"])

    save_response = client.put(
        "/projects/demo-1/building-sales/edit-session",
        json={
            "room_updates": [
                {
                    "building_room_id": room_payload["building_room_id"],
                    "status_code": "sold",
                }
            ]
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=initial_payload["edit_revision"],
        ),
    )
    assert save_response.status_code == 200
    saved_payload = save_response.json()
    assert saved_payload["edit_revision"] == 1
    assert saved_payload["sales_available_room_count"] == 0
    assert saved_payload["sales_sold_room_count"] == 2
    assert saved_payload["sales_total_room_count"] == 2
    assert saved_payload["sales_sold_rate_percent"] == 100
    assert saved_payload["buildings"][0]["sale_state"] == "sold_out"
    assert saved_payload["buildings"][0]["floorplans"][0]["available_room_count"] == 0
    assert saved_payload["buildings"][0]["floorplans"][0]["sold_room_count"] == 2
    assert saved_payload["buildings"][0]["floorplans"][0]["available_floors"] == []
    assert saved_payload["buildings"][0]["rooms"][0]["status_code"] == "sold"

    with Session(engine) as session:
        raw_room = session.scalar(
            select(ProjectBuildingRoom).where(
                ProjectBuildingRoom.building_room_id == room_payload["building_room_id"]
            )
        )
        assert raw_room is not None
        assert raw_room.status_code == "unsold"
        overrides = list(session.scalars(select(ProjectBuildingRoomStatusOverride)).all())
        assert len(overrides) == 1
        assert overrides[0].status_code == "sold"

    revert_response = client.put(
        "/projects/demo-1/building-sales/edit-session",
        json={
            "room_updates": [
                {
                    "building_room_id": room_payload["building_room_id"],
                    "status_code": "available",
                }
            ]
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=saved_payload["edit_revision"],
        ),
    )
    assert revert_response.status_code == 200
    reverted_payload = revert_response.json()
    assert reverted_payload["edit_revision"] == 2
    assert reverted_payload["sales_available_room_count"] == 1
    assert reverted_payload["sales_sold_room_count"] == 1
    assert reverted_payload["sales_total_room_count"] == 2
    assert reverted_payload["sales_sold_rate_percent"] == 50
    assert reverted_payload["buildings"][0]["sale_state"] == "available"
    assert reverted_payload["buildings"][0]["floorplans"][0]["available_room_count"] == 1
    assert reverted_payload["buildings"][0]["floorplans"][0]["sold_room_count"] == 1
    assert reverted_payload["buildings"][0]["floorplans"][0]["available_floors"] == ["11"]
    assert reverted_payload["buildings"][0]["rooms"][0]["status_code"] == "unsold"

    with Session(engine) as session:
        overrides = list(session.scalars(select(ProjectBuildingRoomStatusOverride)).all())
        assert overrides == []


def test_building_sales_edit_session_requires_active_lease_and_fresh_project_revision(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    building_sales_json_path = tmp_path / "building-sales.json"
    _write_demo_file(demo_json_path)
    _write_building_sales_file(building_sales_json_path)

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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    initial_detail = client.get("/projects/demo-1").json()
    room_payload = initial_detail["buildings"][0]["rooms"][0]
    request_body = {
        "room_updates": [
            {
                "building_room_id": room_payload["building_room_id"],
                "status_code": "sold",
            }
        ]
    }

    save_without_lease = client.put(
        "/projects/demo-1/building-sales/edit-session",
        json=request_body,
        headers=_request_headers(expected_revision=initial_detail["edit_revision"]),
    )
    assert save_without_lease.status_code == 409

    lease = _acquire_edit_lease(client)
    save_with_stale_revision = client.put(
        "/projects/demo-1/building-sales/edit-session",
        json=request_body,
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=initial_detail["edit_revision"] + 1,
        ),
    )
    assert save_with_stale_revision.status_code == 409

    with Session(engine) as session:
        overrides = list(session.scalars(select(ProjectBuildingRoomStatusOverride)).all())
        assert overrides == []


def test_create_project_persists_new_local_project_into_existing_read_flows(tmp_path: Path) -> None:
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
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    seeded_floorplan_id = client.get("/projects/demo-1").json()["media"]["floorplans"][0][
        "floorplan_id"
    ]
    lease = _acquire_edit_lease(client, editing_project_id=None)
    create_response = client.post(
        "/projects",
        json={
            "longitude_gcj02": 117.2456,
            "latitude_gcj02": 39.1234,
            "district": "河北区",
        },
        headers=_request_headers(lease_token=str(lease["lease_token"])),
    )

    assert create_response.status_code == 201
    project_id = create_response.json()["project_id"]
    assert project_id.startswith("local-project:")

    list_response = client.get("/projects")
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["total"] == 2

    created_list_item = next(
        item for item in list_payload["items"] if item["project_id"] == project_id
    )
    assert created_list_item["display_name"] == "待命名小区"
    assert created_list_item["district"] == "河北区"
    assert created_list_item["longitude_gcj02"] == 117.2456
    assert created_list_item["latitude_gcj02"] == 39.1234
    assert created_list_item["boundary_summary"] is None

    detail_response = client.get(f"/projects/{project_id}")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["project_id"] == project_id
    assert detail_payload["display_name"] == "待命名小区"
    assert detail_payload["district"] == "河北区"
    assert detail_payload["longitude_gcj02"] == 117.2456
    assert detail_payload["latitude_gcj02"] == 39.1234
    assert detail_payload["coordinate_source"] == "local_project_editor_map_create"
    assert detail_payload["boundary"] is None
    assert detail_payload["media"]["floorplans"] == []
    assert detail_payload["media"]["photos"] == []
    assert detail_payload["room_status_preview"] is None

    edit_context_response = client.get(f"/projects/{project_id}/edit-context")
    assert edit_context_response.status_code == 200
    edit_context_payload = edit_context_response.json()
    assert edit_context_payload["project_id"] == project_id
    assert edit_context_payload["current_fields"]["display_name"] == "待命名小区"
    assert edit_context_payload["source_fields"]["district"] == "河北区"
    assert edit_context_payload["current_point"]["longitude_gcj02"] == 117.2456
    assert edit_context_payload["current_point"]["latitude_gcj02"] == 39.1234
    assert edit_context_payload["boundary_candidates"] == []
    assert edit_context_payload["boundary_candidate_groups"] == []

    with Session(engine) as session:
        created_development = session.get(Development, project_id)
        created_project = session.get(Project, project_id)

    assert created_development is not None
    assert created_project is not None
    assert created_development.display_name == "待命名小区"
    assert created_project.display_name == "待命名小区"


def test_create_project_rejects_invalid_coordinates_without_partial_rows(tmp_path: Path) -> None:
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
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    lease = _acquire_edit_lease(client, editing_project_id=None)
    create_response = client.post(
        "/projects",
        json={
            "longitude_gcj02": "bad-coordinate",
            "latitude_gcj02": 39.1234,
        },
        headers=_request_headers(lease_token=str(lease["lease_token"])),
    )

    assert create_response.status_code == 400
    assert create_response.json()["detail"] == (
        "longitude_gcj02 must be a valid numeric GCJ-02 coordinate"
    )

    with Session(engine) as session:
        assert session.query(Development).count() == 1
        assert session.query(Project).count() == 1

def test_project_detail_returns_null_boundary_when_not_stored(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=tmp_path / "missing-boundaries.json",
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    list_response = client.get("/projects")
    detail_response = client.get("/projects/demo-1")

    assert list_response.status_code == 200
    assert list_response.json()["items"][0]["boundary_summary"] is None
    assert detail_response.status_code == 200
    assert detail_response.json()["boundary"] is None


def test_project_detail_and_edit_context_reads_remain_side_effect_free(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        session.query(ProjectFloorplan).delete()
        session.query(ProjectBoundaryCandidate).delete()
        session.commit()

    read_only_settings = BackendSettings(
        database_path=settings.database_path,
        demo_json_path=settings.demo_json_path,
        media_root=settings.media_root,
    )
    client = ApiClient(create_app(read_only_settings))

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    assert detail_response.json()["media"]["floorplan_count"] == 1

    edit_context_response = client.get("/projects/demo-1/edit-context")
    assert edit_context_response.status_code == 200
    edit_context_payload = edit_context_response.json()
    assert edit_context_payload["current_fields"]["metro_commute_targets"] == [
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
    assert edit_context_payload["source_fields"]["metro_commute_targets"] == [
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
    assert len(edit_context_payload["boundary_candidates"]) == 1
    assert edit_context_payload["selected_boundary_candidate_id"] is not None

    with Session(engine) as session:
        assert session.query(ProjectFloorplan).count() == 0
        assert session.query(ProjectBoundaryCandidate).count() == 0


def test_projects_cors_preflight_allows_localhost_dev_ports(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    initialize_database(engine, settings.database_path)

    client = ApiClient(create_app(settings))

    response = client.options(
        "/projects",
        headers={
            "Origin": "http://127.0.0.1:5174",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5174"


def test_media_files_are_served_from_configured_media_root(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    media_root = tmp_path / "media"
    media_file = media_root / "hedong-fang-demo" / "floorplans" / "demo-1" / "01.jpg"
    media_file.parent.mkdir(parents=True, exist_ok=True)
    media_file.write_bytes(b"fake-jpg")

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=media_root,
    )

    client = ApiClient(create_app(settings))
    response = client.get("/media/hedong-fang-demo/floorplans/demo-1/01.jpg")

    assert response.status_code == 200
    assert response.content == b"fake-jpg"
    assert response.headers["cache-control"] == "no-cache, max-age=0, must-revalidate"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["expires"] == "0"

    versioned_response = client.get("/media/hedong-fang-demo/floorplans/demo-1/01.jpg?v=demo-1")

    assert versioned_response.status_code == 200
    assert versioned_response.content == b"fake-jpg"
    assert (
        versioned_response.headers["cache-control"]
        == "public, max-age=31536000, immutable"
    )
    assert "pragma" not in versioned_response.headers
    assert "expires" not in versioned_response.headers


def test_media_files_use_sniffed_mime_type_when_suffix_is_mismatched(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    media_root = tmp_path / "media"
    media_file = media_root / "hedong-fang-demo" / "floorplans" / "demo-1" / "layout.png"
    media_file.parent.mkdir(parents=True, exist_ok=True)
    media_file.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF-mismatched-jpeg")

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=media_root,
    )

    client = ApiClient(create_app(settings))
    response = client.get("/media/hedong-fang-demo/floorplans/demo-1/layout.png")

    assert response.status_code == 200
    assert response.content == b"\xff\xd8\xff\xe0\x00\x10JFIF-mismatched-jpeg"
    assert response.headers["content-type"].startswith("image/jpeg")


def test_project_edit_context_and_unified_point_edit_session(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_point_candidate_file(point_candidate_json_path)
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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))

    edit_context_response = client.get("/projects/demo-1/edit-context")
    assert edit_context_response.status_code == 200
    edit_context_payload = edit_context_response.json()
    assert edit_context_payload["project_id"] == "demo-1"
    assert edit_context_payload["current_point"]["longitude_gcj02"] == 117.2064
    assert edit_context_payload["source_point"]["longitude_gcj02"] == 117.2064
    assert edit_context_payload["boundary"]["source"] == "baidu_consumer_page"
    assert edit_context_payload["boundary"]["geometry_gcj02"]["point_count"] == 4
    lease = _acquire_edit_lease(client)

    manual_response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "point_draft": {
                "longitude_gcj02": 117.2464,
                "latitude_gcj02": 39.1411,
            },
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )
    assert manual_response.status_code == 200
    manual_payload = manual_response.json()
    assert manual_payload["current_point"]["longitude_gcj02"] == 117.2464
    assert manual_payload["current_point"]["coordinate_source"] == (
        "local_project_editor_manual_drag"
    )
    assert manual_payload["boundary"]["source"] == "baidu_consumer_page"

    clear_response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "point_draft": {
                "longitude_gcj02": 117.2064,
                "latitude_gcj02": 39.1011,
            },
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=manual_payload["edit_revision"],
        ),
    )
    assert clear_response.status_code == 200
    clear_payload = clear_response.json()
    assert clear_payload["current_point"]["longitude_gcj02"] == 117.2064
    assert clear_payload["boundary"]["source"] == "baidu_consumer_page"


def test_project_edit_session_persists_building_point_drafts(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    building_sales_json_path = tmp_path / "building-sales.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_building_sales_file(building_sales_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        building_sales_json_path=building_sales_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    edit_context_response = client.get("/projects/demo-1/edit-context")
    assert edit_context_response.status_code == 200
    edit_context_payload = edit_context_response.json()
    assert edit_context_payload["buildings"][0]["building_id"] == "demo-1:building:1"
    assert edit_context_payload["buildings"][0]["point_longitude_gcj02"] == 117.20645

    lease = _acquire_edit_lease(client)
    response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "building_point_drafts": [
                {
                    "building_id": "demo-1:building:1",
                    "longitude_gcj02": 117.21645,
                    "latitude_gcj02": 39.11115,
                }
            ],
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["buildings"][0]["point_longitude_gcj02"] == 117.21645
    assert payload["buildings"][0]["point_latitude_gcj02"] == 39.11115
    assert payload["buildings"][0]["point_source"] == "local_project_editor_manual_drag"

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["buildings"][0]["point_longitude_gcj02"] == 117.21645
    assert detail_payload["buildings"][0]["point_latitude_gcj02"] == 39.11115
    assert detail_payload["buildings"][0]["point_source"] == "local_project_editor_manual_drag"


def test_project_edit_session_creates_manual_buildings_from_new_drafts(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    building_sales_json_path = tmp_path / "building-sales.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_building_sales_file(building_sales_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        building_sales_json_path=building_sales_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    edit_context_response = client.get("/projects/demo-1/edit-context")
    assert edit_context_response.status_code == 200
    edit_context_payload = edit_context_response.json()

    lease = _acquire_edit_lease(client)
    response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "building_point_drafts": [
                {
                    "building_id": "local-building-draft:test-3",
                    "building_name": "3#",
                    "is_new": True,
                    "longitude_gcj02": 117.21777,
                    "latitude_gcj02": 39.11222,
                }
            ],
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["buildings"]) == 2
    created_building = next(
        building for building in payload["buildings"] if building["building_name"] == "3#"
    )
    assert created_building["building_id"].startswith("demo-1:manual-building:")
    assert created_building["point_longitude_gcj02"] == 117.21777
    assert created_building["point_latitude_gcj02"] == 39.11222
    assert created_building["point_source"] == "local_project_editor_manual_drag"
    assert created_building["source_type"] == "local_project_editor_manual_add"

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    detail_created_building = next(
        building for building in detail_payload["buildings"] if building["building_name"] == "3#"
    )
    assert detail_created_building["building_id"].startswith("demo-1:manual-building:")
    assert detail_created_building["point_longitude_gcj02"] == 117.21777
    assert detail_created_building["point_latitude_gcj02"] == 39.11222


def test_project_edit_session_saves_fields_point_and_boundary_together(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_alias_json_path = tmp_path / "boundary-alias.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_boundary_alias_file(boundary_alias_json_path)
    _write_point_candidate_file(point_candidate_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
        point_candidate_json_path=point_candidate_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    edit_context = client.get("/projects/demo-1/edit-context")
    assert edit_context.status_code == 200
    edit_context_payload = edit_context.json()
    assert edit_context_payload["current_fields"]["fang_alias"] == "示范园,演示花园"
    assert edit_context_payload["source_fields"]["fang_alias"] == "示范园,演示花园"
    assert edit_context_payload["edit_revision"] == 0
    alias_boundary_candidate_id = next(
        item["candidate_id"]
        for item in edit_context_payload["boundary_candidates"]
        if item["source"] == "amap_consumer_page"
    )
    lease = _acquire_edit_lease(client)

    response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {
                "display_name": "演示花园",
                "fang_alias": "示范园,演示项目",
                "price_total_text": "290-420万元/套",
                "finish_date": "2028-06",
            },
            "point_draft": {
                "longitude_gcj02": 117.2464,
                "latitude_gcj02": 39.1411,
            },
            "selected_boundary_candidate_id": alias_boundary_candidate_id,
            "deleted_boundary_candidate_ids": [],
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["edit_revision"] == 1
    assert payload["current_fields"]["display_name"] == "演示花园"
    assert payload["current_fields"]["fang_alias"] == "示范园,演示项目"
    assert payload["current_fields"]["price_total_text"] == "290-420万元/套"
    assert payload["current_fields"]["finish_date"] == "2028-06"
    assert payload["current_fields"]["finish_year"] == 2028
    assert payload["current_point"]["longitude_gcj02"] == 117.2464
    assert payload["current_point"]["coordinate_source"] == "local_project_editor_manual_drag"
    assert payload["active_boundary_override"]["source_type"] == "candidate_select"
    assert payload["boundary"]["source"] == "amap_consumer_page"
    assert payload["boundary"]["geometry_gcj02"]["point_count"] == 5
    assert payload["selected_boundary_candidate_id"] == alias_boundary_candidate_id

    list_response = client.get("/projects")
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["items"][0]["display_name"] == "演示花园"
    assert list_payload["items"][0]["fang_alias"] == "示范园,演示项目"
    assert list_payload["items"][0]["boundary_summary"]["source"] == "amap_consumer_page"

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["display_name"] == "演示花园"
    assert detail_payload["fang_alias"] == "示范园,演示项目"
    assert detail_payload["boundary"]["source"] == "amap_consumer_page"


def test_project_edit_session_can_hide_rejected_source_boundary(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)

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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    edit_context = client.get("/projects/demo-1/edit-context")
    assert edit_context.status_code == 200
    payload = edit_context.json()
    source_boundary_candidate_id = payload["selected_boundary_candidate_id"]
    assert source_boundary_candidate_id is not None
    lease = _acquire_edit_lease(client)

    response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "deleted_boundary_candidate_ids": [source_boundary_candidate_id],
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=payload["edit_revision"],
        ),
    )
    assert response.status_code == 200
    next_payload = response.json()
    assert next_payload["boundary"] is None
    assert next_payload["selected_boundary_candidate_id"] is None
    assert next_payload["active_boundary_override"] is None

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    assert detail_response.json()["boundary"] is None

    list_response = client.get("/projects")
    assert list_response.status_code == 200
    assert list_response.json()["items"][0]["boundary_summary"] is None


def test_project_edit_context_returns_null_boundary_when_not_stored(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"
    _write_demo_file(demo_json_path)
    _write_point_candidate_file(point_candidate_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=tmp_path / "missing-boundaries.json",
        point_candidate_json_path=point_candidate_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    response = client.get("/projects/demo-1/edit-context")

    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] == "demo-1"
    assert payload["boundary"] is None


def test_project_edit_context_groups_duplicate_boundary_candidates(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_groups_json_path = tmp_path / "boundary-groups.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_duplicate_boundary_candidates_file(boundary_groups_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_groups_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    response = client.get("/projects/demo-1/edit-context")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["boundary_candidates"]) == 4
    assert len(payload["boundary_candidate_groups"]) == 2

    source_group = next(
        group for group in payload["boundary_candidate_groups"] if group["source_backed"] is True
    )
    distinct_group = next(
        group for group in payload["boundary_candidate_groups"] if group["source_backed"] is False
    )
    assert source_group["member_count"] == 3
    assert source_group["geometry_hash"] is not None
    assert source_group["selected"] is True
    assert source_group["effective"] is True
    assert source_group["geometry_gcj02"]["type"] == "Polygon"
    assert payload["selected_boundary_group_id"] == source_group["group_id"]
    assert distinct_group["member_count"] == 1
    assert distinct_group["geometry_gcj02"]["point_count"] == 5


def test_project_edit_session_saves_manual_multipolygon_boundary_draft(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)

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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    edit_context_response = client.get("/projects/demo-1/edit-context")
    assert edit_context_response.status_code == 200
    edit_context_payload = edit_context_response.json()
    lease = _acquire_edit_lease(client)
    response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "boundary_draft": {
                "type": "MultiPolygon",
                "coordinate_system": "gcj02",
                "coordinates": [
                    [
                        [
                            [117.2260, 39.1208],
                            [117.2272, 39.1208],
                            [117.2272, 39.1219],
                            [117.2260, 39.1208],
                        ]
                    ],
                    [
                        [
                            [117.2280, 39.1220],
                            [117.2290, 39.1220],
                            [117.2290, 39.1230],
                            [117.2280, 39.1220],
                        ]
                    ],
                ],
            },
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["selected_boundary_group_id"] is None
    assert payload["active_boundary_override"]["source_type"] == "manual_boundary_draft"
    assert payload["boundary_draft"]["geometry_gcj02"]["type"] == "MultiPolygon"
    assert payload["boundary_draft"]["geometry_gcj02"]["part_count"] == 2
    assert payload["boundary"]["geometry_gcj02"]["type"] == "MultiPolygon"
    assert payload["boundary"]["geometry_gcj02"]["part_count"] == 2

    list_response = client.get("/projects")
    assert list_response.status_code == 200
    assert (
        list_response.json()["items"][0]["boundary_summary"]["geometry_gcj02"]["type"]
        == "MultiPolygon"
    )

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    assert detail_response.json()["boundary"]["geometry_gcj02"]["part_count"] == 2


def test_project_edit_session_clears_manual_boundary_draft_when_requested(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)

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
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    edit_context_response = client.get("/projects/demo-1/edit-context")
    assert edit_context_response.status_code == 200
    edit_context_payload = edit_context_response.json()
    lease = _acquire_edit_lease(client)
    save_response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "boundary_draft": {
                "type": "Polygon",
                "coordinate_system": "gcj02",
                "coordinates": [
                    [
                        [117.2260, 39.1208],
                        [117.2272, 39.1208],
                        [117.2272, 39.1219],
                        [117.2260, 39.1208],
                    ]
                ],
            },
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )
    assert save_response.status_code == 200
    assert save_response.json()["active_boundary_override"]["source_type"] == "manual_boundary_draft"

    saved_payload = save_response.json()
    clear_response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "clear_boundary_draft": True,
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=saved_payload["edit_revision"],
        ),
    )

    assert clear_response.status_code == 200
    payload = clear_response.json()
    assert payload["boundary_draft"] is None
    assert payload["active_boundary_override"]["source_type"] == "manual_boundary_clear"
    assert payload["boundary"] is None
    assert payload["selected_boundary_group_id"] is None

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    assert detail_response.json()["boundary"] is None

    list_response = client.get("/projects")
    assert list_response.status_code == 200
    assert list_response.json()["items"][0]["boundary_summary"] is None


def test_project_edit_session_selects_and_rejects_boundary_groups_together(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_groups_json_path = tmp_path / "boundary-groups.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_duplicate_boundary_candidates_file(boundary_groups_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_groups_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))
    edit_context = client.get("/projects/demo-1/edit-context")
    assert edit_context.status_code == 200
    edit_context_payload = edit_context.json()
    source_group = next(
        group for group in edit_context_payload["boundary_candidate_groups"] if group["source_backed"]
    )
    distinct_group = next(
        group
        for group in edit_context_payload["boundary_candidate_groups"]
        if not group["source_backed"]
    )
    lease = _acquire_edit_lease(client)

    response = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {},
            "selected_boundary_group_id": distinct_group["group_id"],
            "deleted_boundary_group_ids": [source_group["group_id"]],
        },
        headers=_request_headers(
            lease_token=str(lease["lease_token"]),
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["selected_boundary_group_id"] == distinct_group["group_id"]
    assert payload["active_boundary_override"]["source_type"] == "candidate_select"
    assert payload["boundary"]["geometry_gcj02"]["point_count"] == 5

    rejected_source_candidates = [
        candidate
        for candidate in payload["boundary_candidates"]
        if candidate["candidate_id"] in source_group["candidate_ids"]
    ]
    assert rejected_source_candidates
    assert all(candidate["review_status"] == "rejected" for candidate in rejected_source_candidates)

    accepted_distinct_candidates = [
        candidate
        for candidate in payload["boundary_candidates"]
        if candidate["candidate_id"] in distinct_group["candidate_ids"]
    ]
    assert accepted_distinct_candidates
    assert all(candidate["review_status"] == "accepted" for candidate in accepted_distinct_candidates)

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    assert detail_response.json()["boundary"]["geometry_gcj02"]["point_count"] == 5


def test_create_app_bootstraps_runtime_edit_tables_for_existing_database(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_point_candidate_file(point_candidate_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        point_candidate_json_path=point_candidate_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)

    Base.metadata.create_all(
        engine,
        tables=[Development.__table__, Project.__table__],
    )

    with Session(engine) as session:
        demo_record = json.loads(demo_json_path.read_text(encoding="utf-8"))[0]
        session.add(Development.from_demo_record(demo_record))
        session.add(Project.from_demo_record(demo_record))
        session.commit()

    client = ApiClient(create_app(settings))
    response = client.get("/projects/demo-1/edit-context")

    assert response.status_code == 200
    payload = response.json()
    assert payload["project_id"] == "demo-1"
    assert len(payload["boundary_candidates"]) == 1

    inspector = inspect(engine)
    assert inspector.has_table("project_boundary_candidate") is True
    assert inspector.has_table("project_boundary_override") is True
    assert inspector.has_table("project_point_candidate") is True
    assert inspector.has_table("project_point_override") is True
    assert inspector.has_table("project_floorplan") is True
    assert inspector.has_table("project_floorplan_image") is True
    assert inspector.has_table("project_floorplan_photo") is True
    assert inspector.has_table("project_floorplan_note") is True
    assert inspector.has_table("project_note") is True


def test_floorplan_routes_persist_crud_uploads_and_notes(tmp_path: Path) -> None:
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
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))

    initial_detail = client.get("/projects/demo-1")
    assert initial_detail.status_code == 200
    initial_payload = initial_detail.json()
    assert initial_payload["edit_revision"] == 0
    assert initial_payload["media"]["floorplan_count"] == 1
    seeded_floorplan = initial_payload["media"]["floorplans"][0]
    seeded_floorplan_id = seeded_floorplan["floorplan_id"]
    assert seeded_floorplan_id
    assert seeded_floorplan["edit_revision"] == 0
    assert len(seeded_floorplan["image_items"]) == 2
    assert seeded_floorplan["photos"] == []
    assert seeded_floorplan["notes"] == []
    assert seeded_floorplan["entry_area_text"] == "81.9㎡"
    assert seeded_floorplan["total_area_text"] == "96.8㎡"
    seeded_image_id = seeded_floorplan["image_items"][0]["image_id"]
    assert seeded_image_id
    lease = _acquire_edit_lease(client)
    lease_token = str(lease["lease_token"])

    create_floorplan_response = client.post(
        "/projects/demo-1/floorplans",
        json={
            "layout_name": "建面 128㎡",
            "layout_structure": "4室2厅2卫",
            "entry_area_text": "105㎡",
            "total_area_text": "128㎡",
            "layout_area_text": "建面约128㎡",
            "layout_area_sqm": 128.0,
            "sale_status": "在售",
            "price_total_effective_text": "420万元/套",
            "price_unit_text": "约32800元/㎡",
            "building_distribution_text": "3#、5#",
            "layout_tags": ["边厅", "南北通透"],
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=initial_payload["edit_revision"],
        ),
    )
    assert create_floorplan_response.status_code == 200
    created_floorplan = create_floorplan_response.json()
    created_floorplan_id = created_floorplan["floorplan_id"]
    assert created_floorplan_id
    assert created_floorplan["edit_revision"] == 0
    assert created_floorplan["layout_name"] == "建面 128㎡"
    assert created_floorplan["building_distribution"] == ["3#", "5#"]
    assert created_floorplan["entry_area_text"] == "105㎡"
    assert created_floorplan["total_area_text"] == "128㎡"

    update_floorplan_response = client.put(
        f"/projects/demo-1/floorplans/{created_floorplan_id}",
        json={
            "entry_area_text": "106㎡",
            "price_total_effective_text": "418万元/套",
            "sale_status": "待售",
            "total_area_text": "129㎡",
            "building_distribution_text": "3# 5# 7#",
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=created_floorplan["edit_revision"],
        ),
    )
    assert update_floorplan_response.status_code == 200
    updated_floorplan = update_floorplan_response.json()
    assert updated_floorplan["edit_revision"] == 1
    assert updated_floorplan["entry_area_text"] == "106㎡"
    assert updated_floorplan["price_total_effective_text"] == "418万元/套"
    assert updated_floorplan["sale_status"] == "待售"
    assert updated_floorplan["total_area_text"] == "129㎡"
    assert updated_floorplan["building_distribution"] == ["3#", "5#", "7#"]

    seeded_spot_id = f"{seeded_floorplan_id}:spot:test-crud"
    seeded_spot_response = client.put(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/edit-session",
        json={
            "floorplan": {},
            "spots": [
                {
                    "angle_degrees": 24,
                    "sort_order": 0,
                    "spot_id": seeded_spot_id,
                    "title": "客厅阳台",
                    "x_norm": 0.4,
                    "y_norm": 0.6,
                }
            ],
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=seeded_floorplan["edit_revision"],
        ),
    )
    assert seeded_spot_response.status_code == 200
    seeded_floorplan_with_spot = seeded_spot_response.json()

    create_note_response = client.post(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/notes",
        json={
            "body": "客厅面宽够用，采光正常。",
            "sort_order": 2,
            "spot_id": seeded_spot_id,
        },
    )
    assert create_note_response.status_code == 200
    created_note_floorplan = create_note_response.json()
    assert created_note_floorplan["floorplan_id"] == seeded_floorplan_id
    created_note = created_note_floorplan["notes"][0]
    assert created_note["body"] == "客厅面宽够用，采光正常。"
    assert created_note["sort_order"] == 2
    assert created_note["spot_id"] == seeded_spot_id
    note_id = created_note["note_id"]

    update_note_response = client.put(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/notes/{note_id}",
        json={
            "body": "客厅面宽够用，采光偏稳。",
            "sort_order": 3,
            "spot_id": seeded_spot_id,
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=seeded_floorplan_with_spot["edit_revision"],
        ),
    )
    assert update_note_response.status_code == 200
    updated_note_floorplan = update_note_response.json()
    assert updated_note_floorplan["floorplan_id"] == seeded_floorplan_id
    updated_note = updated_note_floorplan["notes"][0]
    assert updated_note["body"] == "客厅面宽够用，采光偏稳。"
    assert updated_note["sort_order"] == 3
    assert updated_note["spot_id"] == seeded_spot_id

    upload_image_response = client.post(
        f"/projects/demo-1/floorplans/{created_floorplan_id}/images",
        data={"kind": "layout", "label": "补拍户型图"},
        files={"file": ("layout.png", b"fake-layout-png", "image/png")},
    )
    assert upload_image_response.status_code == 200
    uploaded_image_floorplan = upload_image_response.json()
    assert uploaded_image_floorplan["floorplan_id"] == created_floorplan_id
    uploaded_image = uploaded_image_floorplan["image_items"][0]
    assert uploaded_image["kind"] == "layout"
    assert uploaded_image["label"] == "补拍户型图"
    assert uploaded_image["local_media_url"].startswith("/media/local-edits/floorplans/demo-1/")
    image_relative_path = uploaded_image["media_relative_path"]
    assert image_relative_path
    assert (settings.media_root / image_relative_path).exists()
    uploaded_image_id = uploaded_image["image_id"]

    duplicate_image_response = client.post(
        f"/projects/demo-1/floorplans/{created_floorplan_id}/images",
        data={"kind": "layout", "label": "补拍户型图"},
        files={"file": ("layout-copy.png", b"fake-layout-png", "image/png")},
    )
    assert duplicate_image_response.status_code == 200
    duplicate_image_floorplan = duplicate_image_response.json()
    assert duplicate_image_floorplan["floorplan_id"] == created_floorplan_id
    assert len(duplicate_image_floorplan["image_items"]) == 1
    duplicate_image = duplicate_image_floorplan["image_items"][0]
    assert duplicate_image["image_id"] == uploaded_image_id
    assert duplicate_image["media_relative_path"] == image_relative_path

    upload_photo_response = client.post(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/photos",
        data={"spot_id": seeded_spot_id, "title": "次卧采光"},
        files={"file": ("onsite.jpg", b"fake-onsite-jpg", "image/jpeg")},
    )
    assert upload_photo_response.status_code == 200
    uploaded_photo_floorplan = upload_photo_response.json()
    assert uploaded_photo_floorplan["floorplan_id"] == seeded_floorplan_id
    uploaded_photo = uploaded_photo_floorplan["photos"][0]
    assert uploaded_photo["spot_id"] == seeded_spot_id
    assert uploaded_photo["title"] == "次卧采光"
    assert uploaded_photo["local_media_url"].startswith("/media/local-edits/floorplans/demo-1/")
    photo_relative_path = uploaded_photo["media_relative_path"]
    assert photo_relative_path
    assert (settings.media_root / photo_relative_path).exists()
    uploaded_photo_id = uploaded_photo["photo_id"]

    invalid_spot_photo_response = client.post(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/photos",
        data={"spot_id": f"{seeded_floorplan_id}:spot:draft:missing", "title": "草稿点位附件"},
        files={"file": ("onsite-invalid.jpg", b"fake-invalid-jpg", "image/jpeg")},
    )
    assert invalid_spot_photo_response.status_code == 400
    assert invalid_spot_photo_response.json()["detail"] == "floorplan spot not found"

    duplicate_photo_response = client.post(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/photos",
        data={"title": "重复上传"},
        files={"file": ("onsite-copy.jpg", b"fake-onsite-jpg", "image/jpeg")},
    )
    assert duplicate_photo_response.status_code == 200
    duplicate_photo_floorplan = duplicate_photo_response.json()
    assert duplicate_photo_floorplan["floorplan_id"] == seeded_floorplan_id
    assert len(duplicate_photo_floorplan["photos"]) == 1
    duplicate_photo = duplicate_photo_floorplan["photos"][0]
    assert duplicate_photo["photo_id"] == uploaded_photo_id
    assert duplicate_photo["media_relative_path"] == photo_relative_path

    refreshed_detail = client.get("/projects/demo-1")
    assert refreshed_detail.status_code == 200
    refreshed_payload = refreshed_detail.json()
    assert refreshed_payload["media"]["floorplan_count"] == 2

    refreshed_seeded_floorplan = next(
        item
        for item in refreshed_payload["media"]["floorplans"]
        if item["floorplan_id"] == seeded_floorplan_id
    )
    refreshed_created_floorplan = next(
        item
        for item in refreshed_payload["media"]["floorplans"]
        if item["floorplan_id"] == created_floorplan_id
    )

    assert len(refreshed_seeded_floorplan["notes"]) == 1
    assert refreshed_seeded_floorplan["notes"][0]["body"] == "客厅面宽够用，采光偏稳。"
    assert refreshed_seeded_floorplan["notes"][0]["sort_order"] == 3
    assert refreshed_seeded_floorplan["notes"][0]["spot_id"] == seeded_spot_id
    assert len(refreshed_seeded_floorplan["photos"]) == 1
    assert refreshed_seeded_floorplan["photos"][0]["photo_id"] == uploaded_photo_id
    assert refreshed_seeded_floorplan["photos"][0]["spot_id"] == seeded_spot_id
    assert len(refreshed_created_floorplan["image_items"]) == 1
    assert refreshed_created_floorplan["image_items"][0]["image_id"] == uploaded_image_id

    delete_seeded_image_response = client.delete(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/images/{seeded_image_id}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=refreshed_seeded_floorplan["edit_revision"],
        ),
    )
    assert delete_seeded_image_response.status_code == 200
    deleted_seeded_image_floorplan = delete_seeded_image_response.json()
    assert deleted_seeded_image_floorplan["floorplan_id"] == seeded_floorplan_id
    assert len(deleted_seeded_image_floorplan["image_items"]) == 1

    after_image_delete = client.get("/projects/demo-1")
    assert after_image_delete.status_code == 200
    after_image_delete_floorplan = next(
        item
        for item in after_image_delete.json()["media"]["floorplans"]
        if item["floorplan_id"] == seeded_floorplan_id
    )
    delete_photo_response = client.delete(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/photos/{uploaded_photo_id}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=after_image_delete_floorplan["edit_revision"],
        ),
    )
    assert delete_photo_response.status_code == 200
    deleted_photo_floorplan = delete_photo_response.json()
    assert deleted_photo_floorplan["floorplan_id"] == seeded_floorplan_id
    assert deleted_photo_floorplan["photos"] == []

    after_photo_delete = client.get("/projects/demo-1")
    assert after_photo_delete.status_code == 200
    after_photo_delete_floorplan = next(
        item
        for item in after_photo_delete.json()["media"]["floorplans"]
        if item["floorplan_id"] == seeded_floorplan_id
    )
    delete_note_response = client.delete(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/notes/{note_id}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=after_photo_delete_floorplan["edit_revision"],
        ),
    )
    assert delete_note_response.status_code == 200
    deleted_note_floorplan = delete_note_response.json()
    assert deleted_note_floorplan["floorplan_id"] == seeded_floorplan_id
    assert deleted_note_floorplan["notes"] == []

    before_floorplan_delete = client.get("/projects/demo-1")
    assert before_floorplan_delete.status_code == 200
    delete_created_floorplan_response = client.delete(
        f"/projects/demo-1/floorplans/{created_floorplan_id}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=before_floorplan_delete.json()["edit_revision"],
        ),
    )
    assert delete_created_floorplan_response.status_code == 204

    final_detail = client.get("/projects/demo-1")
    assert final_detail.status_code == 200
    final_payload = final_detail.json()
    assert final_payload["media"]["floorplan_count"] == 1
    remaining_floorplan = final_payload["media"]["floorplans"][0]
    assert remaining_floorplan["floorplan_id"] == seeded_floorplan_id
    assert len(remaining_floorplan["image_items"]) == 1
    assert remaining_floorplan["notes"] == []
    assert remaining_floorplan["photos"] == []


def test_floorplan_decision_tag_route_persists_counts_and_rejects_unknown_tags(
    tmp_path: Path,
) -> None:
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
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))

    initial_detail = client.get("/projects/demo-1")
    assert initial_detail.status_code == 200
    initial_payload = initial_detail.json()
    seeded_floorplan_id = initial_payload["media"]["floorplans"][0]["floorplan_id"]
    assert seeded_floorplan_id
    assert initial_payload["decision_tag_counts"] == {
        "follow": 0,
        "important": 0,
        "sprint": 0,
    }
    assert initial_payload["media"]["floorplans"][0]["decision_tag"] is None

    lease = _acquire_edit_lease(client)
    lease_token = str(lease["lease_token"])
    create_floorplan_response = client.post(
        "/projects/demo-1/floorplans",
        json={
            "layout_name": "建面 118㎡",
            "layout_structure": "3室2厅2卫",
            "layout_area_text": "建面约118㎡",
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=initial_payload["edit_revision"],
        ),
    )
    assert create_floorplan_response.status_code == 200
    created_floorplan_id = create_floorplan_response.json()["floorplan_id"]
    assert created_floorplan_id

    set_important_response = client.put(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/decision-tag",
        json={"decision_tag": "important"},
    )
    assert set_important_response.status_code == 200
    assert set_important_response.json() == {
        "project_id": "demo-1",
        "floorplan_id": seeded_floorplan_id,
        "decision_tag": "important",
        "decision_tag_counts": {
            "follow": 0,
            "important": 1,
            "sprint": 0,
        },
    }

    set_follow_response = client.put(
        f"/projects/demo-1/floorplans/{created_floorplan_id}/decision-tag",
        json={"decision_tag": "follow"},
    )
    assert set_follow_response.status_code == 200
    assert set_follow_response.json()["decision_tag_counts"] == {
        "follow": 1,
        "important": 1,
        "sprint": 0,
    }

    list_response = client.get("/projects")
    assert list_response.status_code == 200
    list_item = list_response.json()["items"][0]
    assert list_item["decision_tag_counts"] == {
        "follow": 1,
        "important": 1,
        "sprint": 0,
    }

    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["decision_tag_counts"] == {
        "follow": 1,
        "important": 1,
        "sprint": 0,
    }
    decision_tags_by_floorplan_id = {
        item["floorplan_id"]: item["decision_tag"]
        for item in detail_payload["media"]["floorplans"]
    }
    assert decision_tags_by_floorplan_id[seeded_floorplan_id] == "important"
    assert decision_tags_by_floorplan_id[created_floorplan_id] == "follow"

    clear_response = client.put(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/decision-tag",
        json={"decision_tag": None},
    )
    assert clear_response.status_code == 200
    assert clear_response.json()["decision_tag"] is None
    assert clear_response.json()["decision_tag_counts"] == {
        "follow": 1,
        "important": 0,
        "sprint": 0,
    }

    invalid_response = client.put(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/decision-tag",
        json={"decision_tag": "unknown"},
    )
    assert invalid_response.status_code == 400
    assert invalid_response.json()["detail"] == (
        "decision_tag must be one of: follow, important, sprint"
    )


def test_project_note_routes_persist_and_return_project_detail(tmp_path: Path) -> None:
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
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))

    initial_detail = client.get("/projects/demo-1")
    assert initial_detail.status_code == 200
    initial_payload = initial_detail.json()
    assert initial_payload["edit_revision"] == 0
    assert initial_payload["notes"] == []

    create_note_response = client.post(
        "/projects/demo-1/notes",
        json={
            "body": "整体更适合改善自住，优先关注临街噪音。",
            "sort_order": 2,
        },
    )
    assert create_note_response.status_code == 200
    created_detail = create_note_response.json()
    assert created_detail["project_id"] == "demo-1"
    assert created_detail["edit_revision"] == 0
    assert len(created_detail["notes"]) == 1
    created_note = created_detail["notes"][0]
    assert created_note["body"] == "整体更适合改善自住，优先关注临街噪音。"
    assert created_note["sort_order"] == 2
    note_id = created_note["note_id"]

    lease = _acquire_edit_lease(client)
    lease_token = str(lease["lease_token"])

    update_note_response = client.put(
        f"/projects/demo-1/notes/{note_id}",
        json={
            "body": "整体更适合改善自住，先看噪音和楼栋余量。",
            "sort_order": 3,
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=created_detail["edit_revision"],
        ),
    )
    assert update_note_response.status_code == 200
    updated_detail = update_note_response.json()
    assert updated_detail["edit_revision"] == 1
    assert len(updated_detail["notes"]) == 1
    assert updated_detail["notes"][0]["body"] == "整体更适合改善自住，先看噪音和楼栋余量。"
    assert updated_detail["notes"][0]["sort_order"] == 3

    delete_note_response = client.delete(
        f"/projects/demo-1/notes/{note_id}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=updated_detail["edit_revision"],
        ),
    )
    assert delete_note_response.status_code == 200
    deleted_detail = delete_note_response.json()
    assert deleted_detail["edit_revision"] == 2
    assert deleted_detail["notes"] == []


def test_runtime_editing_support_prunes_stale_point_candidates_on_reseed(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    point_candidate_json_path = tmp_path / "point-candidates.json"
    _write_demo_file(demo_json_path)
    _write_point_candidate_file(point_candidate_json_path)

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
        demo_json_path=demo_json_path,
        boundary_json_path=None,
        point_candidate_json_path=point_candidate_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        assert session.query(ProjectPointCandidate).filter_by(project_id="demo-1").count() == 2

    point_candidate_records = json.loads(point_candidate_json_path.read_text(encoding="utf-8"))
    point_candidate_json_path.write_text(
        json.dumps(point_candidate_records[:1], ensure_ascii=False),
        encoding="utf-8",
    )

    initialize_runtime_editing_support(
        engine,
        point_candidate_json_path=point_candidate_json_path,
    )

    with Session(engine) as session:
        candidates = (
            session.query(ProjectPointCandidate)
            .filter_by(project_id="demo-1")
            .order_by(ProjectPointCandidate.title.asc())
            .all()
        )

    assert len(candidates) == 1
    assert candidates[0].title == "演示项目小区"


def test_runtime_editing_support_prunes_stale_boundary_candidates_on_reseed(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_alias_json_path = tmp_path / "boundary-alias.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_boundary_alias_file(boundary_alias_json_path)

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
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
        database_path=settings.database_path,
    )

    with Session(engine) as session:
        assert session.query(ProjectBoundaryCandidate).filter_by(project_id="demo-1").count() == 2

    boundary_alias_json_path.write_text("[]", encoding="utf-8")

    initialize_runtime_editing_support(
        engine,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
    )

    with Session(engine) as session:
        candidates = (
            session.query(ProjectBoundaryCandidate)
            .filter_by(project_id="demo-1")
            .order_by(ProjectBoundaryCandidate.source.asc())
            .all()
        )

    assert len(candidates) == 1
    assert candidates[0].source == "baidu_consumer_page"


def test_create_app_can_disable_runtime_companion_sync(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    boundary_alias_json_path = tmp_path / "boundary-alias.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
    _write_boundary_alias_file(boundary_alias_json_path)

    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
        media_root=tmp_path / "media",
        enable_runtime_companion_sync=False,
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

    app = create_app(settings)

    with Session(app.state.engine) as session:
        assert session.query(ProjectBoundaryCandidate).count() == 0


def test_floorplan_media_delete_endpoints_remove_uploaded_local_files(
    tmp_path: Path,
) -> None:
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

    client = ApiClient(create_app(settings))
    initial_detail = client.get("/projects/demo-1")
    assert initial_detail.status_code == 200
    lease = _acquire_edit_lease(client)
    lease_token = str(lease["lease_token"])
    create_floorplan_response = client.post(
        "/projects/demo-1/floorplans",
        json={
            "layout_name": "建面 128㎡",
            "layout_structure": "4室2厅2卫",
            "layout_area_text": "建面约128㎡",
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=initial_detail.json()["edit_revision"],
        ),
    )
    assert create_floorplan_response.status_code == 200
    floorplan_id = create_floorplan_response.json()["floorplan_id"]
    floorplan_revision = create_floorplan_response.json()["edit_revision"]

    upload_image_response = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/images",
        data={"kind": "layout", "label": "补拍户型图"},
        files={"file": ("layout.png", b"fake-layout-png", "image/png")},
    )
    assert upload_image_response.status_code == 200
    uploaded_image_floorplan = upload_image_response.json()
    uploaded_image = uploaded_image_floorplan["image_items"][0]
    image_disk_path = settings.media_root / uploaded_image["media_relative_path"]
    assert image_disk_path.exists()

    upload_photo_response = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/photos",
        data={"title": "客厅采光"},
        files={"file": ("onsite.jpg", b"fake-onsite-jpg", "image/jpeg")},
    )
    assert upload_photo_response.status_code == 200
    uploaded_photo_floorplan = upload_photo_response.json()
    uploaded_photo = uploaded_photo_floorplan["photos"][0]
    photo_disk_path = settings.media_root / uploaded_photo["media_relative_path"]
    assert photo_disk_path.exists()

    delete_image_response = client.delete(
        f"/projects/demo-1/floorplans/{floorplan_id}/images/{uploaded_image['image_id']}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=floorplan_revision,
        ),
    )
    assert delete_image_response.status_code == 200
    delete_image_payload = delete_image_response.json()
    assert delete_image_payload["floorplan_id"] == floorplan_id
    assert delete_image_payload["image_items"] == []
    assert image_disk_path.exists() is False

    refreshed_detail = client.get("/projects/demo-1")
    assert refreshed_detail.status_code == 200
    refreshed_floorplan = next(
        item
        for item in refreshed_detail.json()["media"]["floorplans"]
        if item["floorplan_id"] == floorplan_id
    )
    delete_photo_response = client.delete(
        f"/projects/demo-1/floorplans/{floorplan_id}/photos/{uploaded_photo['photo_id']}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=refreshed_floorplan["edit_revision"],
        ),
    )
    assert delete_photo_response.status_code == 200
    delete_photo_payload = delete_photo_response.json()
    assert delete_photo_payload["floorplan_id"] == floorplan_id
    assert delete_photo_payload["photos"] == []
    assert photo_disk_path.exists() is False


def test_deleting_floorplan_removes_uploaded_local_media_files(tmp_path: Path) -> None:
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

    client = ApiClient(create_app(settings))
    initial_detail = client.get("/projects/demo-1")
    assert initial_detail.status_code == 200
    lease = _acquire_edit_lease(client)
    lease_token = str(lease["lease_token"])
    create_floorplan_response = client.post(
        "/projects/demo-1/floorplans",
        json={
            "layout_name": "建面 89㎡",
            "layout_structure": "2室2厅1卫",
            "layout_area_text": "建面约89㎡",
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=initial_detail.json()["edit_revision"],
        ),
    )
    assert create_floorplan_response.status_code == 200
    floorplan_id = create_floorplan_response.json()["floorplan_id"]

    upload_image_response = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/images",
        data={"kind": "layout", "label": "户型图"},
        files={"file": ("layout.png", b"fake-layout-png", "image/png")},
    )
    assert upload_image_response.status_code == 200
    uploaded_image = upload_image_response.json()
    image_disk_path = settings.media_root / uploaded_image["media_relative_path"]
    assert image_disk_path.exists()

    upload_photo_response = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/photos",
        data={"title": "阳台视野"},
        files={"file": ("onsite.jpg", b"fake-onsite-jpg", "image/jpeg")},
    )
    assert upload_photo_response.status_code == 200
    uploaded_photo = upload_photo_response.json()
    photo_disk_path = settings.media_root / uploaded_photo["media_relative_path"]
    assert photo_disk_path.exists()

    refreshed_detail = client.get("/projects/demo-1")
    assert refreshed_detail.status_code == 200
    delete_floorplan_response = client.delete(
        f"/projects/demo-1/floorplans/{floorplan_id}",
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=refreshed_detail.json()["edit_revision"],
        ),
    )
    assert delete_floorplan_response.status_code == 204
    assert image_disk_path.exists() is False
    assert photo_disk_path.exists() is False


def test_floorplan_media_upload_rolls_back_written_file_on_persistence_failure(
    tmp_path: Path,
    monkeypatch,
) -> None:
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

    client = ApiClient(create_app(settings))
    seeded_floorplan_id = client.get("/projects/demo-1").json()["media"]["floorplans"][0][
        "floorplan_id"
    ]

    def fail_add_floorplan_image(*args, **kwargs):
        raise LookupError("floorplan image not found")

    def fail_add_floorplan_photo(*args, **kwargs):
        raise LookupError("floorplan photo not found")

    monkeypatch.setattr(
        "tj_house_backend.routers.floorplans.add_floorplan_image",
        fail_add_floorplan_image,
    )
    monkeypatch.setattr(
        "tj_house_backend.routers.floorplans.add_floorplan_photo",
        fail_add_floorplan_photo,
    )

    upload_image_response = client.post(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/images",
        data={"kind": "layout", "label": "户型图"},
        files={"file": ("layout.png", b"fake-layout-png", "image/png")},
    )
    assert upload_image_response.status_code == 404

    upload_photo_response = client.post(
        f"/projects/demo-1/floorplans/{seeded_floorplan_id}/photos",
        data={"title": "客厅采光"},
        files={"file": ("onsite.jpg", b"fake-onsite-jpg", "image/jpeg")},
    )
    assert upload_photo_response.status_code == 404

    assert list(settings.media_root.rglob("*.png")) == []
    assert list(settings.media_root.rglob("*.jpg")) == []


def test_edit_lease_endpoints_block_other_holders_and_expire_cleanly(
    tmp_path: Path,
    monkeypatch,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
        edit_lease_duration_seconds=60,
        edit_lease_renew_interval_seconds=20,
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

    client = ApiClient(create_app(settings))

    import tj_house_backend.edit_concurrency as edit_concurrency

    base_time = datetime(2026, 4, 3, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(edit_concurrency, "_utc_now", lambda: base_time)

    acquired = _acquire_edit_lease(client, user="alice", client_id="alice-tab")
    assert acquired["active"] is True
    assert acquired["holder_user"] == "alice"
    assert acquired["editing_project_id"] == "demo-1"
    assert acquired["lease_duration_seconds"] == 60
    assert acquired["renew_interval_seconds"] == 20

    active_status = client.get("/edit-lease")
    assert active_status.status_code == 200
    assert active_status.json()["active"] is True
    assert active_status.json()["holder_user"] == "alice"

    conflict = client.post(
        "/edit-lease/acquire",
        json={"client_id": "bob-tab", "editing_project_id": "demo-1"},
        headers=_request_headers(user="bob"),
    )
    assert conflict.status_code == 409
    assert conflict.json()["holder_user"] == "alice"

    monkeypatch.setattr(
        edit_concurrency,
        "_utc_now",
        lambda: base_time + timedelta(seconds=30),
    )
    renewed = client.post(
        "/edit-lease/renew",
        json={
            "client_id": "alice-tab",
            "editing_project_id": "demo-1",
            "lease_token": acquired["lease_token"],
        },
        headers=_request_headers(user="alice"),
    )
    assert renewed.status_code == 200
    assert renewed.json()["lease_token"] == acquired["lease_token"]

    monkeypatch.setattr(
        edit_concurrency,
        "_utc_now",
        lambda: base_time + timedelta(seconds=91),
    )
    expired_status = client.get("/edit-lease")
    assert expired_status.status_code == 200
    assert expired_status.json()["active"] is False

    reacquired = _acquire_edit_lease(client, user="bob", client_id="bob-tab")
    assert reacquired["holder_user"] == "bob"


def test_create_project_and_project_edit_session_require_active_edit_lease(
    tmp_path: Path,
) -> None:
    demo_json_path = tmp_path / "demo.json"
    boundary_json_path = tmp_path / "boundaries.json"
    _write_demo_file(demo_json_path)
    _write_boundary_file(boundary_json_path)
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
        demo_json_path=demo_json_path,
        boundary_json_path=boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))

    create_without_lease = client.post(
        "/projects",
        json={
            "district": "河东区",
            "longitude_gcj02": 117.2555,
            "latitude_gcj02": 39.1355,
        },
        headers=_request_headers(),
    )
    assert create_without_lease.status_code == 409

    edit_context = client.get("/projects/demo-1/edit-context")
    assert edit_context.status_code == 200
    edit_context_payload = edit_context.json()

    save_without_lease = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {
                "display_name": "演示项目（修订）",
            }
        },
        headers=_request_headers(expected_revision=edit_context_payload["edit_revision"]),
    )
    assert save_without_lease.status_code == 409

    lease = _acquire_edit_lease(client)
    lease_token = str(lease["lease_token"])

    save_with_stale_revision = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {
                "display_name": "演示项目（错误修订）",
            }
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=edit_context_payload["edit_revision"] + 1,
        ),
    )
    assert save_with_stale_revision.status_code == 409

    create_with_lease = client.post(
        "/projects",
        json={
            "district": "河东区",
            "longitude_gcj02": 117.2555,
            "latitude_gcj02": 39.1355,
        },
        headers=_request_headers(lease_token=lease_token),
    )
    assert create_with_lease.status_code == 201
    assert create_with_lease.json()["project_id"].startswith("local-project:")

    save_with_lease = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {
                "display_name": "演示项目（修订）",
            }
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )
    assert save_with_lease.status_code == 200
    assert save_with_lease.json()["edit_revision"] == 1

    stale_retry = client.put(
        "/projects/demo-1/edit-session",
        json={
            "field_overrides": {
                "display_name": "演示项目（再次修订）",
            }
        },
        headers=_request_headers(
            lease_token=lease_token,
            expected_revision=edit_context_payload["edit_revision"],
        ),
    )
    assert stale_retry.status_code == 409


def test_floorplan_edit_session_is_atomic_and_append_flows_stay_unlocked(
    tmp_path: Path,
) -> None:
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

    client = ApiClient(create_app(settings))
    detail_response = client.get("/projects/demo-1")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    seeded_floorplan = detail_payload["media"]["floorplans"][0]
    floorplan_id = seeded_floorplan["floorplan_id"]
    seeded_image_id = seeded_floorplan["image_items"][0]["image_id"]
    layout_image_id = seeded_floorplan["image_items"][1]["image_id"]

    lease = _acquire_edit_lease(client, user="alice", client_id="alice-tab")
    lease_token = str(lease["lease_token"])

    appended_image = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/images",
        data={"kind": "layout", "label": "现场补图"},
        files={"file": ("layout.png", b"fake-layout", "image/png")},
        headers=_request_headers(user="bob"),
    )
    assert appended_image.status_code == 200
    appended_image_payload = appended_image.json()
    appended_image_id = next(
        image["image_id"]
        for image in appended_image_payload["image_items"]
        if image["label"] == "现场补图"
    )

    appended_photo = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/photos",
        data={"title": "现场补拍"},
        files={"file": ("photo.jpg", b"fake-photo", "image/jpeg")},
        headers=_request_headers(user="bob"),
    )
    assert appended_photo.status_code == 200
    appended_photo_payload = appended_photo.json()
    appended_photo_id = next(
        photo["photo_id"]
        for photo in appended_photo_payload["photos"]
        if photo["title"] == "现场补拍"
    )

    deleted_photo = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/photos",
        data={"title": "待删除实拍"},
        files={"file": ("photo-delete.jpg", b"fake-photo-delete", "image/jpeg")},
        headers=_request_headers(user="bob"),
    )
    assert deleted_photo.status_code == 200
    deleted_photo_payload = deleted_photo.json()
    deleted_photo_id = next(
        photo["photo_id"]
        for photo in deleted_photo_payload["photos"]
        if photo["title"] == "待删除实拍"
    )

    appended_note = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/notes",
        json={"body": "现场补充笔记。"},
        headers=_request_headers(user="bob"),
    )
    assert appended_note.status_code == 200
    appended_note_payload = appended_note.json()
    appended_note_id = next(
        note["note_id"]
        for note in appended_note_payload["notes"]
        if note["body"] == "现场补充笔记。"
    )

    second_note = client.post(
        f"/projects/demo-1/floorplans/{floorplan_id}/notes",
        json={"body": "待删除笔记。"},
        headers=_request_headers(user="bob"),
    )
    assert second_note.status_code == 200
    second_note_payload = second_note.json()
    deleted_note_id = next(
        note["note_id"]
        for note in second_note_payload["notes"]
        if note["body"] == "待删除笔记。"
    )

    protected_update_without_lease = client.put(
        f"/projects/demo-1/floorplans/{floorplan_id}",
        json={"sale_status": "待售"},
        headers=_request_headers(user="bob", expected_revision=seeded_floorplan["edit_revision"]),
    )
    assert protected_update_without_lease.status_code == 409

    protected_delete_without_lease = client.delete(
        f"/projects/demo-1/floorplans/{floorplan_id}/images/{seeded_image_id}",
        headers=_request_headers(user="bob", expected_revision=seeded_floorplan["edit_revision"]),
    )
    assert protected_delete_without_lease.status_code == 409

    protected_delete_photo_without_lease = client.delete(
        f"/projects/demo-1/floorplans/{floorplan_id}/photos/{appended_photo_id}",
        headers=_request_headers(user="bob", expected_revision=seeded_floorplan["edit_revision"]),
    )
    assert protected_delete_photo_without_lease.status_code == 409

    protected_delete_note_without_lease = client.delete(
        f"/projects/demo-1/floorplans/{floorplan_id}/notes/{deleted_note_id}",
        headers=_request_headers(user="bob", expected_revision=seeded_floorplan["edit_revision"]),
    )
    assert protected_delete_note_without_lease.status_code == 409

    protected_floorplan_delete_without_lease = client.delete(
        f"/projects/demo-1/floorplans/{floorplan_id}",
        headers=_request_headers(user="bob", expected_revision=detail_payload["edit_revision"]),
    )
    assert protected_floorplan_delete_without_lease.status_code == 409

    edit_session_response = client.put(
        f"/projects/demo-1/floorplans/{floorplan_id}/edit-session",
        json={
            "deleted_image_ids": [appended_image_id],
            "deleted_note_ids": [deleted_note_id],
            "deleted_photo_ids": [deleted_photo_id],
            "floorplan": {
                "entry_area_text": "82.6㎡",
                "price_total_effective_text": "270万元/套",
                "sale_status": "待售",
                "total_area_text": "97.3㎡",
            },
            "spots": [
                {
                    "angle_degrees": 35,
                    "sort_order": 0,
                    "spot_id": f"{floorplan_id}:spot:test-1",
                    "title": "客厅阳台",
                    "x_norm": 0.42,
                    "y_norm": 0.58,
                }
            ],
            "photo_spot_updates": [
                {
                    "photo_id": appended_photo_id,
                    "spot_id": f"{floorplan_id}:spot:test-1",
                }
            ],
            "image_overlay_updates": [
                {
                    "flip_x": True,
                    "image_id": seeded_image_id,
                    "offset_x_norm": -0.08,
                    "offset_y_norm": 0.12,
                    "scale": 1.15,
                    "visible": True,
                },
                {
                    "flip_x": False,
                    "image_id": layout_image_id,
                    "visible": False,
                },
            ],
            "note_updates": [
                {
                    "body": "现场补充笔记（修订）。",
                    "note_id": appended_note_id,
                    "sort_order": 4,
                    "spot_id": f"{floorplan_id}:spot:test-1",
                }
            ],
        },
        headers=_request_headers(
            user="alice",
            lease_token=lease_token,
            expected_revision=seeded_floorplan["edit_revision"],
        ),
    )
    assert edit_session_response.status_code == 200
    edit_session_payload = edit_session_response.json()
    assert edit_session_payload["edit_revision"] == 1
    assert edit_session_payload["entry_area_text"] == "82.6㎡"
    assert edit_session_payload["sale_status"] == "待售"
    assert edit_session_payload["price_total_effective_text"] == "270万元/套"
    assert edit_session_payload["total_area_text"] == "97.3㎡"
    assert {note["note_id"] for note in edit_session_payload["notes"]} == {appended_note_id}
    assert edit_session_payload["notes"][0]["body"] == "现场补充笔记（修订）。"
    assert edit_session_payload["notes"][0]["sort_order"] == 4
    assert edit_session_payload["notes"][0]["spot_id"] == f"{floorplan_id}:spot:test-1"
    assert edit_session_payload["spots"] == [
        {
            "angle_degrees": 35.0,
            "sort_order": 0,
            "spot_id": f"{floorplan_id}:spot:test-1",
            "title": "客厅阳台",
            "x_norm": 0.42,
            "y_norm": 0.58,
        }
    ]
    assert appended_image_id not in {
        image["image_id"] for image in edit_session_payload["image_items"]
    }
    assert deleted_photo_id not in {
        photo["photo_id"] for photo in edit_session_payload["photos"]
    }
    assert {
        photo["photo_id"]: photo.get("spot_id") for photo in edit_session_payload["photos"]
    }[appended_photo_id] == f"{floorplan_id}:spot:test-1"
    overlay_by_image_id = {
        image["image_id"]: image.get("overlay") for image in edit_session_payload["image_items"]
    }
    assert overlay_by_image_id[seeded_image_id] == {
        "flip_x": True,
        "offset_x_norm": -0.08,
        "offset_y_norm": 0.12,
        "scale": 1.15,
        "visible": True,
    }
    assert overlay_by_image_id[layout_image_id] is None

    stale_retry = client.put(
        f"/projects/demo-1/floorplans/{floorplan_id}/edit-session",
        json={
            "floorplan": {
                "sale_status": "在售",
            },
            "deleted_image_ids": [seeded_image_id],
        },
        headers=_request_headers(
            user="alice",
            lease_token=lease_token,
            expected_revision=seeded_floorplan["edit_revision"],
        ),
    )
    assert stale_retry.status_code == 409

    refreshed_detail = client.get("/projects/demo-1")
    assert refreshed_detail.status_code == 200
    refreshed_floorplan = next(
        item
        for item in refreshed_detail.json()["media"]["floorplans"]
        if item["floorplan_id"] == floorplan_id
    )
    assert refreshed_floorplan["sale_status"] == "待售"
    assert refreshed_floorplan["entry_area_text"] == "82.6㎡"
    assert refreshed_floorplan["price_total_effective_text"] == "270万元/套"
    assert refreshed_floorplan["edit_revision"] == 1
    assert refreshed_floorplan["total_area_text"] == "97.3㎡"
    assert seeded_image_id in {image["image_id"] for image in refreshed_floorplan["image_items"]}
    assert refreshed_floorplan["spots"] == [
        {
            "angle_degrees": 35.0,
            "sort_order": 0,
            "spot_id": f"{floorplan_id}:spot:test-1",
            "title": "客厅阳台",
            "x_norm": 0.42,
            "y_norm": 0.58,
        }
    ]
    assert {
        photo["photo_id"]: photo.get("spot_id") for photo in refreshed_floorplan["photos"]
    }[appended_photo_id] == f"{floorplan_id}:spot:test-1"
    assert {
        note["note_id"]: note.get("spot_id") for note in refreshed_floorplan["notes"]
    }[appended_note_id] == f"{floorplan_id}:spot:test-1"
    refreshed_overlay_by_image_id = {
        image["image_id"]: image.get("overlay") for image in refreshed_floorplan["image_items"]
    }
    assert refreshed_overlay_by_image_id[seeded_image_id] == {
        "flip_x": True,
        "offset_x_norm": -0.08,
        "offset_y_norm": 0.12,
        "scale": 1.15,
        "visible": True,
    }
    assert refreshed_overlay_by_image_id[layout_image_id] is None

    unlink_after_spot_delete = client.put(
        f"/projects/demo-1/floorplans/{floorplan_id}/edit-session",
        json={
            "floorplan": {},
            "spots": [],
        },
        headers=_request_headers(
            user="alice",
            lease_token=lease_token,
            expected_revision=refreshed_floorplan["edit_revision"],
        ),
    )
    assert unlink_after_spot_delete.status_code == 200
    unlink_payload = unlink_after_spot_delete.json()
    assert unlink_payload["spots"] == []
    assert {
        photo["photo_id"]: photo.get("spot_id") for photo in unlink_payload["photos"]
    }[appended_photo_id] is None
    assert {
        note["note_id"]: note.get("spot_id") for note in unlink_payload["notes"]
    }[appended_note_id] is None


def test_decision_scene_crud_copy_delete_and_list_summary(tmp_path: Path) -> None:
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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    client = ApiClient(create_app(settings))

    created = client.post("/decision-scenes", json={"name": "首套通勤比较"})
    assert created.status_code == 201
    created_payload = created.json()
    scene_id = created_payload["scene_id"]
    assert created_payload["name"] == "首套通勤比较"
    assert created_payload["member_count"] == 0
    assert len(created_payload["dimensions"]) == 8
    assert [item["dimension_key"] for item in created_payload["dimensions"]] == [
        "total-price",
        "total-area",
        "commute",
        "inventory",
        "delivery",
        "layout-preference",
        "location",
        "location-school",
    ]
    assert [item["label"] for item in created_payload["dimensions"]][-2:] == ["位置", "学区"]
    assert created_payload["represented_projects"] == []
    assert created_payload["candidate_projects"] == []
    assert round(
        sum(float(item["weight_percent"]) for item in created_payload["dimensions"]),
        2,
    ) == 100.0
    with session_factory.begin() as session:
        scene_dimensions = list(
            session.scalars(
                select(DecisionSceneDimension).where(DecisionSceneDimension.scene_id == scene_id)
            )
        )
        for dimension in scene_dimensions:
            dimension.weight_percent = 12.0
        session.add(
            DecisionSceneDimension(
                dimension_id=f"{scene_id}:dimension:noise-environment",
                scene_id=scene_id,
                dimension_key="noise-environment",
                label="噪音环境",
                dimension_kind="subjective",
                score_scope="scene",
                weight_percent=16.0,
                sort_order=99,
            )
        )

    migrated_detail = client.get(f"/decision-scenes/{scene_id}")
    assert migrated_detail.status_code == 200
    migrated_payload = migrated_detail.json()
    assert [item["dimension_key"] for item in migrated_payload["dimensions"]] == [
        "total-price",
        "total-area",
        "commute",
        "inventory",
        "delivery",
        "layout-preference",
        "location",
        "location-school",
    ]
    assert round(
        sum(float(item["weight_percent"]) for item in migrated_payload["dimensions"]),
        2,
    ) == 100.0

    scene_list = client.get("/decision-scenes")
    assert scene_list.status_code == 200
    scene_list_payload = scene_list.json()
    assert scene_list_payload["total"] == 1
    assert scene_list_payload["items"][0]["scene_id"] == scene_id
    assert scene_list_payload["items"][0]["top_ranked_floorplans"] == []

    renamed = client.put(f"/decision-scenes/{scene_id}", json={"name": "首套比较 A"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "首套比较 A"

    delete_summary = client.get(f"/decision-scenes/{scene_id}/delete-summary")
    assert delete_summary.status_code == 200
    assert delete_summary.json()["member_count"] == 0

    copied = client.post(
        f"/decision-scenes/{scene_id}/copy",
        json={"name": "首套比较 A - 副本"},
    )
    assert copied.status_code == 200
    copied_payload = copied.json()
    copied_scene_id = copied_payload["scene_id"]
    assert copied_scene_id != scene_id
    assert copied_payload["name"] == "首套比较 A - 副本"
    assert [item["dimension_key"] for item in copied_payload["dimensions"]] == [
        item["dimension_key"] for item in renamed.json()["dimensions"]
    ]

    copied_delete_summary = client.get(f"/decision-scenes/{copied_scene_id}/delete-summary")
    assert copied_delete_summary.status_code == 200
    assert copied_delete_summary.json()["name"] == "首套比较 A - 副本"

    scene_list_after_copy = client.get("/decision-scenes")
    assert scene_list_after_copy.status_code == 200
    assert scene_list_after_copy.json()["total"] == 2

    deleted = client.delete(f"/decision-scenes/{copied_scene_id}")
    assert deleted.status_code == 204

    final_scene_list = client.get("/decision-scenes")
    assert final_scene_list.status_code == 200
    final_scene_list_payload = final_scene_list.json()
    assert final_scene_list_payload["total"] == 1
    assert final_scene_list_payload["items"][0]["scene_id"] == scene_id


def test_decision_scene_total_price_text_drives_objective_score(tmp_path: Path) -> None:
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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    text_only_floorplan_id = "demo-1:manual:price-text-only"
    effective_override_floorplan_id = "demo-1:manual:price-effective-override"
    unit_price_floorplan_id = "demo-1:manual:price-unit-only"
    with session_factory.begin() as session:
        session.add_all(
            [
                ProjectFloorplan(
                    floorplan_id=text_only_floorplan_id,
                    project_id="demo-1",
                    source_type="manual",
                    sort_order=10,
                    layout_name="总价区间取下限",
                    total_area_text="100㎡",
                    price_total_text="250-286万元/套",
                ),
                ProjectFloorplan(
                    floorplan_id=effective_override_floorplan_id,
                    project_id="demo-1",
                    source_type="manual",
                    sort_order=11,
                    layout_name="有效总价覆盖原始数值",
                    total_area_text="100㎡",
                    price_total_text="280万元/套",
                    price_total_min_wan=280.0,
                    price_total_effective_text="247万元/套",
                    price_total_effective_min_wan=247.0,
                ),
                ProjectFloorplan(
                    floorplan_id=unit_price_floorplan_id,
                    project_id="demo-1",
                    source_type="manual",
                    sort_order=12,
                    layout_name="单价不是总价",
                    total_area_text="100㎡",
                    price_total_effective_text="26000元/㎡",
                ),
            ]
        )

    client = ApiClient(create_app(settings))
    created = client.post("/decision-scenes", json={"name": "总价文本评分"})
    assert created.status_code == 201
    scene_id = created.json()["scene_id"]

    added_members = client.post(
        f"/decision-scenes/{scene_id}/members",
        json={
            "floorplan_ids": [
                text_only_floorplan_id,
                effective_override_floorplan_id,
                unit_price_floorplan_id,
            ]
        },
    )
    assert added_members.status_code == 200
    price_scores = {
        member["floorplan_id"]: next(
            score for score in member["scores"] if score["dimension_key"] == "total-price"
        )
        for member in added_members.json()["members"]
    }

    assert price_scores[text_only_floorplan_id]["raw_value"] == 270.0
    assert price_scores[text_only_floorplan_id]["final_score"] == 7.5
    assert price_scores[effective_override_floorplan_id]["raw_value"] == 267.0
    assert price_scores[effective_override_floorplan_id]["final_score"] == 7.65
    assert price_scores[unit_price_floorplan_id]["raw_value"] is None
    assert price_scores[unit_price_floorplan_id]["final_score"] == 0


def test_decision_scene_total_price_uses_adjusted_piecewise_score_curve() -> None:
    assert _score_total_price(240) == 9
    assert _score_total_price(270) == 7.5
    assert _score_total_price(300) == 6
    assert _score_total_price(310) == 4.5
    assert _score_total_price(320) == 3
    assert _score_total_price(330) == 2.5
    assert _score_total_price(340) == 2
    assert _score_total_price(341) == 1


def test_decision_scene_delivery_score_caps_early_delivery_at_eight() -> None:
    assert _count_delivery_delay_months(date(2024, 12, 31)) == 0
    assert _count_delivery_delay_months(date(2026, 12, 31)) == 0
    assert _count_delivery_delay_months(date(2027, 6, 30)) == 0
    assert _count_delivery_delay_months(date(2027, 7, 1)) == 1
    assert _count_delivery_delay_months(date(2027, 9, 30)) == 3
    assert _count_delivery_delay_months(date(2027, 12, 31)) == 6
    assert _count_delivery_delay_months(date(2028, 12, 31)) == 18

    assert _score_objective_dimension("delivery", 0) == 8
    assert _score_objective_dimension("delivery", 3) == 7
    assert _score_objective_dimension("delivery", 6) == 6
    assert _score_objective_dimension("delivery", 12) == 5
    assert _score_objective_dimension("delivery", 18) == 4


def test_decision_scene_total_area_uses_piecewise_score_curve() -> None:
    assert _score_total_area(70) == 3.5
    assert _score_total_area(75) == 4.5
    assert _score_total_area(77.5) == 5.5
    assert _score_total_area(85) == 7
    assert _score_total_area(96.8) == 8.2
    assert _score_total_area(110) == 8.3
    assert _score_total_area(124) == 8.1
    assert _score_total_area(131) == 7.8


def test_decision_scene_scoring_notes_ranking_and_export(tmp_path: Path) -> None:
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
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    manual_floorplan_id = "demo-1:manual:scene-b"
    with session_factory.begin() as session:
        session.add(
            ProjectFloorplan(
                floorplan_id=manual_floorplan_id,
                project_id="demo-1",
                source_type="manual",
                sort_order=1,
                layout_name="建面 105㎡",
                layout_structure="3室2厅2卫",
                layout_area_sqm=105.0,
                total_area_text="110.0㎡",
                price_total_text="320万元/套",
                price_total_min_wan=320.0,
                price_total_effective_text="320万元/套",
                price_total_effective_min_wan=320.0,
            )
        )

    client = ApiClient(create_app(settings))

    project_detail = client.get("/projects/demo-1")
    assert project_detail.status_code == 200
    base_floorplan_id = project_detail.json()["media"]["floorplans"][0]["floorplan_id"]

    created = client.post("/decision-scenes", json={"name": "重点户型比较"})
    assert created.status_code == 201
    scene_id = created.json()["scene_id"]

    added_members = client.post(
        f"/decision-scenes/{scene_id}/members",
        json={"floorplan_ids": [base_floorplan_id, manual_floorplan_id]},
    )
    assert added_members.status_code == 200
    added_payload = added_members.json()
    assert added_payload["member_count"] == 2
    assert [item["project_id"] for item in added_payload["represented_projects"]] == ["demo-1"]
    assert added_payload["candidate_projects"] == []
    manual_price_score = next(
        score
        for member in added_payload["members"]
        if member["floorplan_id"] == manual_floorplan_id
        for score in member["scores"]
        if score["dimension_key"] == "total-price"
    )
    assert manual_price_score["final_score_source"] == "rule"
    assert manual_price_score["scoring_rule_text"]
    manual_area_score = next(
        score
        for member in added_payload["members"]
        if member["floorplan_id"] == manual_floorplan_id
        for score in member["scores"]
        if score["dimension_key"] == "total-area"
    )
    assert manual_area_score["raw_value"] == 110.0
    assert manual_area_score["raw_value_text"] == "110㎡"
    assert manual_area_score["final_score"] == 8.3
    manual_school_score = next(
        score
        for member in added_payload["members"]
        if member["floorplan_id"] == manual_floorplan_id
        for score in member["scores"]
        if score["dimension_key"] == "location-school"
    )
    assert manual_school_score["label"] == "学区"
    assert manual_school_score["final_score"] == 5
    assert manual_school_score["final_score_source"] == "default"

    scoped_detail = client.get(
        f"/decision-scenes/{scene_id}",
        params=[
            ("candidate_project_ids", "demo-1"),
            ("candidate_project_ids", "missing-project"),
        ],
    )
    assert scoped_detail.status_code == 200
    scoped_detail_payload = scoped_detail.json()
    assert [item["project_id"] for item in scoped_detail_payload["represented_projects"]] == [
        "demo-1"
    ]
    assert [item["project_id"] for item in scoped_detail_payload["candidate_projects"]] == [
        "demo-1"
    ]
    assert scoped_detail_payload["candidate_projects"][0]["longitude_gcj02"] == 117.2064

    blocked_objective_score = client.put(
        f"/decision-scenes/{scene_id}/scores",
        json={
            "floorplan_id": manual_floorplan_id,
            "dimension_key": "total-price",
            "score_scope": "global",
            "final_score": 9,
        },
    )
    assert blocked_objective_score.status_code == 400
    assert "auto-scored" in blocked_objective_score.json()["detail"]

    subjective_score = client.put(
        f"/decision-scenes/{scene_id}/scores",
        json={
            "floorplan_id": manual_floorplan_id,
            "dimension_key": "layout-preference",
            "score_scope": "scene",
            "final_score": 10,
            "note": "更偏向大面宽",
        },
    )
    assert subjective_score.status_code == 200

    weight_update = client.put(
        f"/decision-scenes/{scene_id}/weights",
        json={
            "weights": [
                {"dimension_key": "total-price", "weight_percent": 0},
                {"dimension_key": "total-area", "weight_percent": 0},
                {"dimension_key": "commute", "weight_percent": 0},
                {"dimension_key": "inventory", "weight_percent": 0},
                {"dimension_key": "delivery", "weight_percent": 0},
                {"dimension_key": "layout-preference", "weight_percent": 100},
                {"dimension_key": "location", "weight_percent": 0},
                {"dimension_key": "location-school", "weight_percent": 0},
            ]
        },
    )
    assert weight_update.status_code == 200
    weight_payload = weight_update.json()
    assert weight_payload["ranking"][0]["floorplan_id"] == manual_floorplan_id

    updated_notes = client.put(
        f"/decision-scenes/{scene_id}/notes",
        json={
            "fields": {
                "scene_note": "当前更偏向 105 平米户型。\n\n重点关注横厅体验。"
            }
        },
    )
    assert updated_notes.status_code == 200
    assert updated_notes.json()["notes"]["scene_note"] == "当前更偏向 105 平米户型。\n\n重点关注横厅体验。"

    exported = client.get(f"/decision-scenes/{scene_id}/export")
    assert exported.status_code == 200
    export_payload = exported.json()
    markdown = export_payload["markdown"]
    assert export_payload["filename"].endswith(".md")
    assert "## 场景备注" in markdown
    assert "## 排名结果" in markdown
    assert "## 权重表" in markdown
    assert "## 详细比较" in markdown
    assert "当前更偏向 105 平米户型。" in markdown
    assert "重点关注横厅体验。" in markdown
