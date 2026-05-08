from __future__ import annotations

import json
from pathlib import Path

from tj_house_pipeline import hedong_fang_demo_dataset as demo_dataset


class _Point:
    def __init__(self, lon: float, lat: float) -> None:
        self.lon = lon
        self.lat = lat


def test_derive_effective_floorplan_total_price_estimates_from_unit_price() -> None:
    text, min_wan, max_wan, source = demo_dataset._derive_effective_floorplan_total_price(
        price_reference_text="33000-35000 元/平方米",
        price_reference_kind="unit_price",
        layout_area_sqm=110.0,
    )

    assert text == "363-385万(按单价×建面估算)"
    assert min_wan == 363.0
    assert max_wan == 385.0
    assert source == "detail_unit_price_area_estimate"


def test_build_floorplan_media_source_urls_prefers_derived_viewimage_candidates() -> None:
    urls = demo_dataset._build_floorplan_media_source_urls(
        source_image_url="http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg",
        image_url=(
            "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
            "demo-layout/748x600.jpg?t=1"
        ),
        thumbnail_url=(
            "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
            "demo-layout/124x82.jpg?t=1"
        ),
        prefer_source_image_url=False,
    )

    assert urls[0] == (
        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
        "demo-layout/748x600.jpg?t=1"
    )
    assert urls[1] == (
        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
        "demo-layout/1400x1050.jpg"
    )
    assert urls[2] == (
        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
        "demo-layout/900x600.jpg"
    )
    assert "http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg" in urls
    assert urls.index("http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg") < urls.index(
        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/demo-layout/124x82.jpg?t=1"
    )


def test_build_floorplan_media_source_urls_can_prefer_source_image_url_for_layout_assets() -> None:
    urls = demo_dataset._build_floorplan_media_source_urls(
        source_image_url="http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg",
        image_url=(
            "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
            "demo-layout/748x600.jpg?t=1"
        ),
        thumbnail_url=(
            "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
            "demo-layout/124x82.jpg?t=1"
        ),
        prefer_source_image_url=True,
    )

    assert urls[0] == "http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg"
    assert urls[1] == (
        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
        "demo-layout/748x600.jpg?t=1"
    )


def test_build_project_record_tolerates_delivery_error_without_detail_payload(
    tmp_path: Path,
    monkeypatch,
) -> None:
    artifact_root = tmp_path / "fang_run"
    detail_root = artifact_root / "fang_raw" / "detail_html"
    yfyj_root = artifact_root / "fang_raw" / "yfyj"
    coords_root = artifact_root / "fang_raw" / "coords"
    detail_root.mkdir(parents=True, exist_ok=True)
    yfyj_root.mkdir(parents=True, exist_ok=True)
    coords_root.mkdir(parents=True, exist_ok=True)

    detail_path = detail_root / "111.html"
    yfyj_path = yfyj_root / "111.html"
    coords_path = coords_root / "111.json"
    detail_path.write_text("<html></html>", encoding="utf-8")
    yfyj_path.write_text("<html></html>", encoding="utf-8")
    coords_path.write_text(json.dumps({"code": "100", "data": {}}, ensure_ascii=False), encoding="utf-8")

    monkeypatch.setattr(
        demo_dataset,
        "parse_fang_detail_html",
        lambda *args, **kwargs: {
            "address": "南开区测试路 1 号",
            "district": "南开区",
            "price_text": "33000元/平方米",
            "layouts": [],
        },
    )
    monkeypatch.setattr(demo_dataset, "parse_fang_yfyj_html", lambda *args, **kwargs: [])

    record = demo_dataset._build_project_record(
        project={
            "newcode": "111",
            "title": "测试楼盘",
            "origin_url": "https://tj.newhouse.fang.com/loupan/111.htm",
            "detail_path": str(detail_path),
            "yfyj_path": str(yfyj_path),
            "coords_path": str(coords_path),
            "list_status": "在售",
        },
        preview_record=None,
        album_record=None,
        floorplan_record=None,
        delivery_record={
            "delivery_detail_status": "error",
            "delivery_detail_error": "404",
            "delivery_detail_parsed_path": None,
        },
        media_root=tmp_path / "media",
        media_url_prefix="/media/test",
        media_namespace="test-namespace",
    )

    assert record["display_name"] == "测试楼盘"
    assert record["finish_date"] is None
    assert record["storage"]["media_root_relative"] == "test-namespace"


def test_build_project_record_remaps_legacy_workspace_paths(
    tmp_path: Path,
    monkeypatch,
) -> None:
    artifact_root = tmp_path / "fang_run"
    detail_root = artifact_root / "fang_raw" / "detail_html"
    yfyj_root = artifact_root / "fang_raw" / "yfyj"
    coords_root = artifact_root / "fang_raw" / "coords"
    detail_root.mkdir(parents=True, exist_ok=True)
    yfyj_root.mkdir(parents=True, exist_ok=True)
    coords_root.mkdir(parents=True, exist_ok=True)

    detail_path = detail_root / "111.html"
    yfyj_path = yfyj_root / "111.html"
    coords_path = coords_root / "111.json"
    detail_path.write_text("<html></html>", encoding="utf-8")
    yfyj_path.write_text("<html></html>", encoding="utf-8")
    coords_path.write_text(
        json.dumps(
            {
                "code": "100",
                "data": {
                    "Address": "南开区测试路 9 号",
                    "District": "南开区",
                    "baidu_coord_x": 117.2,
                    "baidu_coord_y": 39.1,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    preview_run = tmp_path / "room_preview_run"
    preview_path = preview_run / "raw_pages" / "fangyuan_preview" / "111.123.html"
    overview_path = preview_run / "raw_pages" / "fangyuan_overview" / "111.html"
    parsed_preview_path = preview_run / "parsed" / "111.123.fangyuan_preview.json"
    parsed_overview_path = preview_run / "parsed" / "111.fangyuan_overview.json"
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    overview_path.parent.mkdir(parents=True, exist_ok=True)
    parsed_preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview_path.write_text("<html></html>", encoding="utf-8")
    overview_path.write_text("<html></html>", encoding="utf-8")
    parsed_preview_path.write_text(
        json.dumps({"room_count": 3, "room_cells": [{"room_number": "101"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    parsed_overview_path.write_text(
        json.dumps({"project_total_rooms": 66}, ensure_ascii=False),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        demo_dataset,
        "parse_fang_detail_html",
        lambda *args, **kwargs: {
            "address": "南开区测试路 9 号",
            "district": "南开区",
            "price_text": "33000元/平方米",
            "layouts": [],
        },
    )
    monkeypatch.setattr(demo_dataset, "parse_fang_yfyj_html", lambda *args, **kwargs: [])

    original_repo_root = demo_dataset.REPO_ROOT
    demo_dataset.REPO_ROOT = tmp_path
    try:
        record = demo_dataset._build_project_record(
            project={
                "newcode": "111",
                "title": "测试楼盘",
                "origin_url": "https://tj.newhouse.fang.com/loupan/111.htm",
                "detail_path": "/workspace/home/fang_run/fang_raw/detail_html/111.html",
                "yfyj_path": "/workspace/home/fang_run/fang_raw/yfyj/111.html",
                "coords_path": "/workspace/home/fang_run/fang_raw/coords/111.json",
                "list_status": "在售",
            },
            preview_record={
                "sample_dongid": "123",
                "sample_dongid_source": "yfyj_first_item",
                "fangyuan_preview_status": "success",
                "fangyuan_total_rooms": 66,
                "fangyuan_preview_path": "/workspace/home/room_preview_run/raw_pages/fangyuan_preview/111.123.html",
                "fangyuan_overview_path": "/workspace/home/room_preview_run/raw_pages/fangyuan_overview/111.html",
            },
            album_record=None,
            floorplan_record=None,
            delivery_record=None,
            media_root=tmp_path / "media",
            media_url_prefix="/media/test",
            media_namespace="test-namespace",
        )
    finally:
        demo_dataset.REPO_ROOT = original_repo_root

    assert record["address"] == "南开区测试路 9 号"
    assert record["longitude_gcj02"] is not None
    assert record["fang_data"]["room_preview"]["sample_preview"]["room_count"] == 3
    assert record["fang_data"]["room_preview"]["overview"]["project_total_rooms"] == 66


def test_build_hedong_fang_demo_dataset_writes_media_backed_snapshot(
    tmp_path: Path,
    monkeypatch,
) -> None:
    artifact_root = tmp_path / "fang_run"
    detail_root = artifact_root / "fang_raw" / "detail_html"
    yfyj_root = artifact_root / "fang_raw" / "yfyj"
    coords_root = artifact_root / "fang_raw" / "coords"
    floorplans_root = artifact_root / "floorplans" / "测试楼盘"
    album_photo_root = artifact_root / "album_photos" / "111" / "904_效果图"
    detail_root.mkdir(parents=True, exist_ok=True)
    yfyj_root.mkdir(parents=True, exist_ok=True)
    coords_root.mkdir(parents=True, exist_ok=True)
    floorplans_root.mkdir(parents=True, exist_ok=True)
    album_photo_root.mkdir(parents=True, exist_ok=True)

    detail_path = detail_root / "111.html"
    yfyj_path = yfyj_root / "111.html"
    coords_path = coords_root / "111.json"
    detail_path.write_text("<html></html>", encoding="utf-8")
    yfyj_path.write_text("<html></html>", encoding="utf-8")
    coords_path.write_text(
        json.dumps(
            {
                "code": "100",
                "data": {
                    "Address": "河东区测试路 1 号",
                    "District": "河东",
                    "baidu_coord_x": 117.2,
                    "baidu_coord_y": 39.1,
                    "nicknames": "测试苑,测试别名",
                    "developerAll": "开发商甲",
                    "BuildCategory": "板楼",
                    "FixStatus": "毛坯",
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (floorplans_root / "01_source.jpg").write_bytes(b"jpg-data")
    album_photo_source = album_photo_root / "01_source.jpg"
    album_photo_source.write_bytes(b"album-jpg-data")

    preview_run = tmp_path / "room_preview_run"
    preview_path = preview_run / "raw_pages" / "fangyuan_preview" / "111.123.html"
    overview_path = preview_run / "raw_pages" / "fangyuan_overview" / "111.html"
    parsed_preview_path = preview_run / "parsed" / "111.123.fangyuan_preview.json"
    parsed_overview_path = preview_run / "parsed" / "111.fangyuan_overview.json"
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    overview_path.parent.mkdir(parents=True, exist_ok=True)
    parsed_preview_path.parent.mkdir(parents=True, exist_ok=True)
    preview_path.write_text("<html></html>", encoding="utf-8")
    overview_path.write_text("<html></html>", encoding="utf-8")
    parsed_preview_path.write_text(
        json.dumps(
            {
                "current_building_title": "测试楼盘1#",
                "room_count": 1,
                "status_counts": {"未售": 1},
                "room_cells": [{"room_number": "101"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    parsed_overview_path.write_text(
        json.dumps(
            {
                "building_switch_count": 1,
                "project_total_rooms": 88,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    projects_json = tmp_path / "projects.json"
    projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "title": "测试楼盘",
                    "origin_url": "https://tj.newhouse.fang.com/loupan/111.htm",
                    "detail_path": str(detail_path),
                    "yfyj_path": str(yfyj_path),
                    "coords_path": str(coords_path),
                    "list_unit_price_text": "32000 元/㎡(单价)",
                    "list_total_price_text": "260-320万元/套",
                    "detail_finish_date": "2027-06-30",
                    "list_house_type_text": "三居",
                    "list_status": "在售",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    room_preview_json = tmp_path / "room_preview.json"
    room_preview_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "sample_dongid": "123",
                    "sample_dongid_source": "yfyj_first_item",
                    "fangyuan_preview_status": "success",
                    "fangyuan_total_rooms": 88,
                    "fangyuan_building_switch_count": 1,
                    "preview_room_count": 1,
                    "preview_status_counts": {"未售": 1},
                    "preview_first_room_number": "101",
                    "preview_first_room_area_sqm": 99.1,
                    "preview_first_room_unit_price_yuan_per_sqm": 32100.0,
                    "preview_first_room_status": "未售",
                    "fangyuan_preview_path": str(preview_path),
                    "fangyuan_overview_path": str(overview_path),
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    album_manifest_path = tmp_path / "album_manifest.json"
    album_manifest_path.write_text(
        json.dumps(
            {
                "newcode": "111",
                "categories": [
                    {
                        "category_code": "904",
                        "category_name": "效果图",
                        "declared_count": 1,
                    },
                    {
                        "category_code": "900",
                        "category_name": "户型",
                        "declared_count": 4,
                    },
                ],
                "photos": [
                    {
                        "category_code": "904",
                        "category_name": "效果图",
                        "sort_order": 0,
                        "title": "鸟瞰图",
                        "page_url": "https://tj.newhouse.fang.com/loupan/111/photo/list_904.htm",
                        "detail_page_url": "https://tj.newhouse.fang.com/loupan/111/photo/d_other_1.htm",
                        "thumbnail_url": "https://example.com/thumb.jpg",
                        "source_image_url": "https://example.com/photo.jpg",
                        "download_path": str(album_photo_source),
                    },
                    {
                        "category_code": "900",
                        "category_name": "户型",
                        "sort_order": 1,
                        "title": "重复户型",
                        "page_url": "https://tj.newhouse.fang.com/loupan/111/photo/list_900.htm",
                        "detail_page_url": "https://tj.newhouse.fang.com/loupan/111/photo/d_house_1.htm",
                        "thumbnail_url": "https://example.com/layout-thumb.jpg",
                        "source_image_url": "https://example.com/layout.jpg",
                        "download_path": str(album_photo_source),
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    album_projects_json = tmp_path / "album_projects.json"
    album_projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "album_status": "success",
                    "album_url": "https://tj.newhouse.fang.com/loupan/111/photo/",
                    "declared_category_count": 2,
                    "category_count": 2,
                    "declared_photo_count": 5,
                    "photo_item_count": 2,
                    "download_success_count": 2,
                    "download_failure_count": 0,
                    "downloaded_photo_count": 2,
                    "album_root_path": str(tmp_path / "album.html"),
                    "album_manifest_path": str(album_manifest_path),
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    floorplan_manifest_path = tmp_path / "floorplan_detail_manifest.json"
    floorplan_manifest_path.write_text(
        json.dumps(
            {
                "newcode": "111",
                "floorplans": [
                    {
                        "sort_order": 0,
                        "detail_page_url": "https://example.com/layout",
                        "detail_status": "success",
                        "detail_path": str(tmp_path / "layout_detail.html"),
                        "layout_name": "测试 99 平",
                        "room_text": "3室2厅1卫1厨",
                        "building_area_text": "89㎡",
                        "building_area_sqm": 99.0,
                        "sale_status": "在售",
                        "layout_tags": ["南北通透", "全明格局"],
                        "building_distribution_text": "1#、2#",
                        "building_distribution": ["1#", "2#"],
                        "price_total_text": "250-270万元/套",
                        "image_url": "https://example.com/review-medium.png",
                        "source_image_url": "https://example.com/review-original.png",
                        "image_items": [
                            {
                                "sort_order": 0,
                                "label": "测评图",
                                "kind": "review",
                                "thumbnail_url": "https://example.com/review-thumb.png",
                                "image_url": "https://example.com/review-medium.png",
                                "source_image_url": "https://example.com/review-original.png",
                            },
                            {
                                "sort_order": 1,
                                "label": "测试 99 平户型",
                                "kind": "layout",
                                "thumbnail_url": "https://example.com/layout-thumb.png",
                                "image_url": "https://example.com/layout-medium.png",
                                "source_image_url": "https://example.com/layout-original.png",
                            },
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    floorplan_projects_json = tmp_path / "floorplan_projects.json"
    floorplan_projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "floorplan_detail_status": "success",
                    "detail_page_count": 1,
                    "detail_success_count": 1,
                    "detail_failure_count": 0,
                    "price_total_count": 1,
                    "building_distribution_count": 1,
                    "floorplan_detail_manifest_path": str(floorplan_manifest_path),
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    delivery_detail_parsed_path = tmp_path / "delivery_detail.json"
    delivery_detail_parsed_path.write_text(
        json.dumps(
            {
                "newcode": "111",
                "detail_url": "https://tj.newhouse.fang.com/loupan/111/dongtai/5_1/",
                "finish_date": "2027-06-30",
                "finish_date_text": "预计2027年6月交房",
                "finish_buildings_text": "1#,2#",
                "finish_detail_text": "预计2027年6月交房",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    delivery_projects_json = tmp_path / "delivery_projects.json"
    delivery_projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "finish_detail_url": "https://tj.newhouse.fang.com/loupan/111/dongtai/5_1/",
                    "delivery_detail_status": "success",
                    "delivery_detail_path": str(tmp_path / "delivery_detail.html"),
                    "delivery_detail_parsed_path": str(delivery_detail_parsed_path),
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        demo_dataset,
        "parse_fang_detail_html",
        lambda html, detail_url=None: {
            "address": "河东区测试路 1 号",
            "sale_status": "在售",
            "district": "河东",
            "property_type": "普通住宅",
            "price_text": "32000元/平方米",
            "finish_date": "2027-06-30",
            "developer": "开发商甲",
            "build_category": "板楼",
            "decoration_status": "毛坯",
            "layouts": [
                {
                    "layout_name": "测试 99 平",
                    "layout_structure": "3室2厅1卫",
                    "layout_area_text": "建面 99㎡",
                    "layout_area_sqm": 99.0,
                    "layout_tags": ["南北通透"],
                    "sale_status": "在售",
                    "thumbnail_url": "https://example.com/thumb.jpg",
                    "detail_page_url": "https://example.com/layout",
                }
            ],
        },
    )
    monkeypatch.setattr(
        demo_dataset,
        "parse_fang_yfyj_html",
        lambda html, base_url=None: [
            {
                "title": "1#-1单元-10-1001",
                "href": "https://example.com/fangyuan?dongid=123",
                "layout_structure": "3室2厅1卫",
                "area_text": "建面99㎡",
                "area_sqm": 99.0,
                "price_text": "32100元/平方米",
                "unit_price_yuan_per_sqm": 32100.0,
                "sale_status": "未售",
            }
        ],
    )
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_gcj", lambda point: _Point(point[1] + 0.01, point[0] + 0.02))
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_wgs", lambda point: _Point(point[1] - 0.01, point[0] - 0.02))
    downloaded_urls: list[str] = []

    def _fake_download(source_url, target_path):
        downloaded_urls.append(source_url)
        target_path.write_bytes(b"detail-image")
        return True

    monkeypatch.setattr(demo_dataset, "_download_media_asset", _fake_download)

    output_json = tmp_path / "reference_datasets" / "hedong-demo.json"
    output_csv = tmp_path / "reference_datasets" / "hedong-demo.csv"
    media_root = tmp_path / "media"

    summary = demo_dataset.build_hedong_fang_demo_dataset(
        demo_dataset.HedongFangDemoDatasetConfig(
            projects_json_path=projects_json,
            room_preview_json_path=room_preview_json,
            album_projects_json_path=album_projects_json,
            floorplan_projects_json_path=floorplan_projects_json,
            delivery_projects_json_path=delivery_projects_json,
            output_json_path=output_json,
            output_csv_path=output_csv,
            media_root=media_root,
            media_url_prefix="/media/hedong-fang-demo",
        )
    )

    assert summary["project_count"] == 1
    assert summary["floorplan_asset_count"] == 1
    assert summary["photo_asset_count"] == 1
    assert output_json.exists()
    assert output_csv.exists()

    dataset_rows = json.loads(output_json.read_text(encoding="utf-8"))
    assert len(dataset_rows) == 1
    row = dataset_rows[0]
    assert row["project_id"] == "fang-111"
    assert row["district"] == "河东区"
    assert row["price_unit_yuan_per_sqm"] == 32000.0
    assert row["price_total_min_wan"] == 260.0
    assert row["price_total_max_wan"] == 320.0
    assert row["longitude_wgs84"] == 117.19
    assert row["latitude_gcj02"] == 39.120000000000005
    assert row["finish_date_text"] == "预计2027年6月交房"
    assert row["finish_buildings_text"] == "1#,2#"
    assert row["media"]["floorplans"][0]["media_url"] == "/media/hedong-fang-demo/floorplans/111/01.png"
    assert row["media"]["floorplans"][0]["detail_media_url"] == "/media/hedong-fang-demo/floorplans/111/01-review.png"
    assert row["media"]["floorplans"][0]["room_text"] == "3室2厅1卫1厨"
    assert row["media"]["floorplans"][0]["building_distribution_text"] == "1#、2#"
    assert row["media"]["floorplans"][0]["building_distribution"] == ["1#", "2#"]
    assert row["media"]["floorplans"][0]["price_total_text"] == "250-270万元/套"
    assert row["media"]["floorplans"][0]["price_total_min_wan"] == 250.0
    assert row["media"]["floorplans"][0]["price_total_max_wan"] == 270.0
    assert row["media"]["floorplans"][0]["price_total_effective_text"] == "250-270万元/套"
    assert row["media"]["floorplans"][0]["price_total_effective_source"] == "detail_total_wan"
    assert len(row["media"]["floorplans"][0]["image_items"]) == 2
    assert row["media"]["floorplans"][0]["image_items"][0]["label"] == "评测图"
    assert row["media"]["floorplans"][0]["image_items"][1]["label"] == "户型图"
    assert row["media"]["floorplans"][0]["image_items"][0]["source_image_url"] == "https://example.com/review-original.png"
    assert row["media"]["floorplans"][0]["image_items"][1]["source_image_url"] == "https://example.com/layout-original.png"
    assert row["media"]["photos"][0]["media_url"] == "/media/hedong-fang-demo/photos/111/904_效果图/01.jpg"
    assert row["fang_data"]["room_preview"]["summary"]["preview_room_count"] == 1
    assert row["fang_data"]["album"]["summary"]["downloaded_photo_count"] == 2
    assert row["fang_data"]["floorplan_details"]["summary"]["price_total_count"] == 1
    assert row["fang_data"]["delivery_detail"]["detail"]["finish_buildings_text"] == "1#,2#"
    assert "https://example.com/layout-original.png" in downloaded_urls
    assert "https://example.com/review-original.png" in downloaded_urls

    copied_asset = media_root / "hedong-fang-demo" / "floorplans" / "111" / "01.png"
    assert copied_asset.exists()
    copied_detail_asset = media_root / "hedong-fang-demo" / "floorplans" / "111" / "01-review.png"
    assert copied_detail_asset.exists()
    copied_photo_asset = media_root / "hedong-fang-demo" / "photos" / "111" / "904_效果图" / "01.jpg"
    assert copied_photo_asset.exists()


def test_build_hedong_fang_demo_dataset_does_not_silently_fallback_to_old_layout_thumbnail(
    tmp_path: Path,
    monkeypatch,
) -> None:
    artifact_root = tmp_path / "fang_run"
    detail_root = artifact_root / "fang_raw" / "detail_html"
    yfyj_root = artifact_root / "fang_raw" / "yfyj"
    coords_root = artifact_root / "fang_raw" / "coords"
    floorplans_root = artifact_root / "floorplans" / "测试楼盘"
    detail_root.mkdir(parents=True, exist_ok=True)
    yfyj_root.mkdir(parents=True, exist_ok=True)
    coords_root.mkdir(parents=True, exist_ok=True)
    floorplans_root.mkdir(parents=True, exist_ok=True)

    detail_path = detail_root / "111.html"
    yfyj_path = yfyj_root / "111.html"
    coords_path = coords_root / "111.json"
    detail_path.write_text("<html></html>", encoding="utf-8")
    yfyj_path.write_text("<html></html>", encoding="utf-8")
    coords_path.write_text(
        json.dumps({"code": "100", "data": {"Address": "河东区测试路 1 号", "District": "河东"}}),
        encoding="utf-8",
    )
    old_thumb = floorplans_root / "01_source.jpg"
    old_thumb.write_bytes(b"legacy-thumb")

    projects_json = tmp_path / "projects.json"
    projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "title": "测试楼盘",
                    "origin_url": "https://tj.newhouse.fang.com/loupan/111.htm",
                    "detail_path": str(detail_path),
                    "yfyj_path": str(yfyj_path),
                    "coords_path": str(coords_path),
                    "list_status": "在售",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    room_preview_json = tmp_path / "room_preview.json"
    room_preview_json.write_text("[]", encoding="utf-8")

    floorplan_manifest_path = tmp_path / "floorplan_manifest.json"
    floorplan_manifest_path.write_text(
        json.dumps(
            {
                "newcode": "111",
                "title": "测试楼盘",
                "floorplans": [
                    {
                        "sort_order": 0,
                        "layout_name": "测试 99 平",
                        "layout_structure": "3室2厅1卫",
                        "layout_area_text": "建面 99㎡",
                        "layout_area_sqm": 99.0,
                        "room_text": "3室2厅1卫1厨",
                        "building_distribution_text": "1#",
                        "building_distribution": ["1#"],
                        "price_total_text": "250万元/套",
                        "detail_status": "success",
                        "detail_path": str(detail_root / "111-layout.html"),
                        "image_items": [
                            {
                                "sort_order": 1,
                                "label": "测试 99 平",
                                "kind": "layout",
                                "thumbnail_url": "https://example.com/layout-thumb.jpg",
                                "image_url": "https://example.com/layout-big.jpg",
                                "source_image_url": "https://example.com/layout-original.jpg",
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    floorplan_projects_json = tmp_path / "floorplan_projects.json"
    floorplan_projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "floorplan_detail_status": "success",
                    "floorplan_detail_manifest_path": str(floorplan_manifest_path),
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        demo_dataset,
        "parse_fang_detail_html",
        lambda html, detail_url=None: {
            "address": "河东区测试路 1 号",
            "sale_status": "在售",
            "district": "河东",
            "property_type": "普通住宅",
            "price_text": "32000元/平方米",
            "layouts": [
                {
                    "layout_name": "测试 99 平",
                    "layout_structure": "3室2厅1卫",
                    "layout_area_text": "建面 99㎡",
                    "layout_area_sqm": 99.0,
                    "thumbnail_url": "https://example.com/legacy-thumb.jpg",
                }
            ],
        },
    )
    monkeypatch.setattr(demo_dataset, "parse_fang_yfyj_html", lambda html, base_url=None: [])
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_gcj", lambda point: _Point(point[1], point[0]))
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_wgs", lambda point: _Point(point[1], point[0]))
    monkeypatch.setattr(demo_dataset, "_download_media_asset", lambda source_url, target_path: False)

    output_json = tmp_path / "reference_datasets" / "hedong-demo.json"
    output_csv = tmp_path / "reference_datasets" / "hedong-demo.csv"
    media_root = tmp_path / "media"

    summary = demo_dataset.build_hedong_fang_demo_dataset(
        demo_dataset.HedongFangDemoDatasetConfig(
            projects_json_path=projects_json,
            room_preview_json_path=room_preview_json,
            album_projects_json_path=None,
            floorplan_projects_json_path=floorplan_projects_json,
            delivery_projects_json_path=None,
            output_json_path=output_json,
            output_csv_path=output_csv,
            media_root=media_root,
            media_url_prefix="/media/hedong-fang-demo",
        )
    )

    row = json.loads(output_json.read_text(encoding="utf-8"))[0]
    floorplan = row["media"]["floorplans"][0]
    assert summary["floorplan_asset_count"] == 1
    assert floorplan["media_relative_path"] is None
    assert floorplan["image_items"] == []
    assert not (media_root / "hedong-fang-demo" / "floorplans" / "111" / "01.jpg").exists()


def test_build_hedong_fang_demo_dataset_records_successful_high_fidelity_layout_url(
    tmp_path: Path,
    monkeypatch,
) -> None:
    artifact_root = tmp_path / "fang_run"
    detail_root = artifact_root / "fang_raw" / "detail_html"
    yfyj_root = artifact_root / "fang_raw" / "yfyj"
    coords_root = artifact_root / "fang_raw" / "coords"
    detail_root.mkdir(parents=True, exist_ok=True)
    yfyj_root.mkdir(parents=True, exist_ok=True)
    coords_root.mkdir(parents=True, exist_ok=True)

    detail_path = detail_root / "111.html"
    yfyj_path = yfyj_root / "111.html"
    coords_path = coords_root / "111.json"
    detail_path.write_text("<html></html>", encoding="utf-8")
    yfyj_path.write_text("<html></html>", encoding="utf-8")
    coords_path.write_text(
        json.dumps({"code": "100", "data": {"Address": "河东区测试路 1 号", "District": "河东"}}),
        encoding="utf-8",
    )

    projects_json = tmp_path / "projects.json"
    projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "title": "测试楼盘",
                    "origin_url": "https://tj.newhouse.fang.com/loupan/111.htm",
                    "detail_path": str(detail_path),
                    "yfyj_path": str(yfyj_path),
                    "coords_path": str(coords_path),
                    "list_status": "在售",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    room_preview_json = tmp_path / "room_preview.json"
    room_preview_json.write_text("[]", encoding="utf-8")

    floorplan_manifest_path = tmp_path / "floorplan_manifest.json"
    floorplan_manifest_path.write_text(
        json.dumps(
            {
                "newcode": "111",
                "title": "测试楼盘",
                "floorplans": [
                    {
                        "sort_order": 0,
                        "layout_name": "测试 99 平",
                        "layout_structure": "3室2厅1卫",
                        "layout_area_text": "建面 99㎡",
                        "layout_area_sqm": 99.0,
                        "room_text": "3室2厅1卫1厨",
                        "building_distribution_text": "1#",
                        "building_distribution": ["1#"],
                        "price_total_text": "250万元/套",
                        "detail_status": "success",
                        "detail_path": str(detail_root / "111-layout.html"),
                        "image_items": [
                            {
                                "sort_order": 1,
                                "label": "测试 99 平",
                                "kind": "layout",
                                "thumbnail_url": (
                                    "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
                                    "demo-layout/124x82.jpg?t=1"
                                ),
                                "image_url": (
                                    "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
                                    "demo-layout/748x600.jpg?t=1"
                                ),
                                "source_image_url": (
                                    "http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg"
                                ),
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    floorplan_projects_json = tmp_path / "floorplan_projects.json"
    floorplan_projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "floorplan_detail_status": "success",
                    "floorplan_detail_manifest_path": str(floorplan_manifest_path),
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        demo_dataset,
        "parse_fang_detail_html",
        lambda html, detail_url=None: {
            "address": "河东区测试路 1 号",
            "sale_status": "在售",
            "district": "河东",
            "property_type": "普通住宅",
            "price_text": "32000元/平方米",
            "layouts": [
                {
                    "layout_name": "测试 99 平",
                    "layout_structure": "3室2厅1卫",
                    "layout_area_text": "建面 99㎡",
                    "layout_area_sqm": 99.0,
                    "thumbnail_url": (
                        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
                        "demo-layout/124x82.jpg?t=1"
                    ),
                }
            ],
        },
    )
    monkeypatch.setattr(demo_dataset, "parse_fang_yfyj_html", lambda html, base_url=None: [])
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_gcj", lambda point: _Point(point[1], point[0]))
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_wgs", lambda point: _Point(point[1], point[0]))

    downloaded_urls: list[str] = []

    def _fake_download(source_url, target_path):
        downloaded_urls.append(source_url)
        if "/748x600." not in source_url:
            return False
        target_path.write_bytes(b"high-fidelity-layout")
        return True

    monkeypatch.setattr(demo_dataset, "_download_media_asset", _fake_download)

    output_json = tmp_path / "reference_datasets" / "hedong-demo.json"
    output_csv = tmp_path / "reference_datasets" / "hedong-demo.csv"
    media_root = tmp_path / "media"

    summary = demo_dataset.build_hedong_fang_demo_dataset(
        demo_dataset.HedongFangDemoDatasetConfig(
            projects_json_path=projects_json,
            room_preview_json_path=room_preview_json,
            album_projects_json_path=None,
            floorplan_projects_json_path=floorplan_projects_json,
            delivery_projects_json_path=None,
            output_json_path=output_json,
            output_csv_path=output_csv,
            media_root=media_root,
            media_url_prefix="/media/hedong-fang-demo",
        )
    )

    row = json.loads(output_json.read_text(encoding="utf-8"))[0]
    floorplan = row["media"]["floorplans"][0]
    layout_image = floorplan["image_items"][0]

    assert summary["floorplan_asset_count"] == 1
    assert downloaded_urls[0] == (
        "http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg"
    )
    assert downloaded_urls[1] == (
        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
        "demo-layout/748x600.jpg?t=1"
    )
    assert [item["kind"] for item in floorplan["image_items"]] == ["layout"]
    assert layout_image["kind"] == "layout"
    assert layout_image["source_image_url"] == downloaded_urls[1]
    assert floorplan["media_relative_path"] == "hedong-fang-demo/floorplans/111/01.jpg"
    assert (media_root / "hedong-fang-demo" / "floorplans" / "111" / "01.jpg").exists()


def test_build_hedong_fang_demo_dataset_prefers_source_image_url_when_layout_download_succeeds(
    tmp_path: Path,
    monkeypatch,
) -> None:
    artifact_root = tmp_path / "fang_run"
    detail_root = artifact_root / "fang_raw" / "detail_html"
    yfyj_root = artifact_root / "fang_raw" / "yfyj"
    coords_root = artifact_root / "fang_raw" / "coords"
    detail_root.mkdir(parents=True, exist_ok=True)
    yfyj_root.mkdir(parents=True, exist_ok=True)
    coords_root.mkdir(parents=True, exist_ok=True)

    detail_path = detail_root / "111.html"
    yfyj_path = yfyj_root / "111.html"
    coords_path = coords_root / "111.json"
    detail_path.write_text("<html></html>", encoding="utf-8")
    yfyj_path.write_text("<html></html>", encoding="utf-8")
    coords_path.write_text(
        json.dumps({"code": "100", "data": {"Address": "河东区测试路 1 号", "District": "河东"}}),
        encoding="utf-8",
    )

    projects_json = tmp_path / "projects.json"
    projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "title": "测试楼盘",
                    "origin_url": "https://tj.newhouse.fang.com/loupan/111.htm",
                    "detail_path": str(detail_path),
                    "yfyj_path": str(yfyj_path),
                    "coords_path": str(coords_path),
                    "list_status": "在售",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    room_preview_json = tmp_path / "room_preview.json"
    room_preview_json.write_text("[]", encoding="utf-8")

    floorplan_manifest_path = tmp_path / "floorplan_manifest.json"
    floorplan_manifest_path.write_text(
        json.dumps(
            {
                "newcode": "111",
                "title": "测试楼盘",
                "floorplans": [
                    {
                        "sort_order": 0,
                        "layout_name": "测试 99 平",
                        "layout_structure": "3室2厅1卫",
                        "layout_area_text": "建面 99㎡",
                        "layout_area_sqm": 99.0,
                        "room_text": "3室2厅1卫1厨",
                        "building_distribution_text": "1#",
                        "building_distribution": ["1#"],
                        "price_total_text": "250万元/套",
                        "detail_status": "success",
                        "detail_path": str(detail_root / "111-layout.html"),
                        "image_items": [
                            {
                                "sort_order": 1,
                                "label": "测试 99 平",
                                "kind": "layout",
                                "thumbnail_url": (
                                    "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
                                    "demo-layout/124x82.jpg?t=1"
                                ),
                                "image_url": (
                                    "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
                                    "demo-layout/748x600.jpg?t=1"
                                ),
                                "source_image_url": (
                                    "http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg"
                                ),
                            }
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    floorplan_projects_json = tmp_path / "floorplan_projects.json"
    floorplan_projects_json.write_text(
        json.dumps(
            [
                {
                    "newcode": "111",
                    "floorplan_detail_status": "success",
                    "floorplan_detail_manifest_path": str(floorplan_manifest_path),
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        demo_dataset,
        "parse_fang_detail_html",
        lambda html, detail_url=None: {
            "address": "河东区测试路 1 号",
            "sale_status": "在售",
            "district": "河东",
            "property_type": "普通住宅",
            "price_text": "32000元/平方米",
            "layouts": [
                {
                    "layout_name": "测试 99 平",
                    "layout_structure": "3室2厅1卫",
                    "layout_area_text": "建面 99㎡",
                    "layout_area_sqm": 99.0,
                    "thumbnail_url": (
                        "https://imgwcs2.soufunimg.com/viewimage/house/2020_03/10/"
                        "demo-layout/124x82.jpg?t=1"
                    ),
                }
            ],
        },
    )
    monkeypatch.setattr(demo_dataset, "parse_fang_yfyj_html", lambda html, base_url=None: [])
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_gcj", lambda point: _Point(point[1], point[0]))
    monkeypatch.setattr(demo_dataset, "_prcoords_bd_wgs", lambda point: _Point(point[1], point[0]))

    downloaded_urls: list[str] = []

    def _fake_download(source_url, target_path):
        downloaded_urls.append(source_url)
        if source_url != "http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg":
            return False
        target_path.write_bytes(b"full-layout")
        return True

    monkeypatch.setattr(demo_dataset, "_download_media_asset", _fake_download)

    output_json = tmp_path / "reference_datasets" / "hedong-demo.json"
    output_csv = tmp_path / "reference_datasets" / "hedong-demo.csv"
    media_root = tmp_path / "media"

    demo_dataset.build_hedong_fang_demo_dataset(
        demo_dataset.HedongFangDemoDatasetConfig(
            projects_json_path=projects_json,
            room_preview_json_path=room_preview_json,
            album_projects_json_path=None,
            floorplan_projects_json_path=floorplan_projects_json,
            delivery_projects_json_path=None,
            output_json_path=output_json,
            output_csv_path=output_csv,
            media_root=media_root,
            media_url_prefix="/media/hedong-fang-demo",
        )
    )

    row = json.loads(output_json.read_text(encoding="utf-8"))[0]
    floorplan = row["media"]["floorplans"][0]
    layout_image = floorplan["image_items"][0]

    assert downloaded_urls == ["http://imgwcs2.soufunimg.com/house/2020_03/10/demo-layout.jpg"]
    assert layout_image["kind"] == "layout"
    assert layout_image["source_image_url"] == downloaded_urls[0]


def test_resolve_optional_path_remaps_legacy_workspace_prefix(tmp_path: Path) -> None:
    legacy_target = tmp_path / "legacy-target.txt"
    legacy_target.write_text("ok", encoding="utf-8")

    original_repo_root = demo_dataset.REPO_ROOT
    demo_dataset.REPO_ROOT = tmp_path
    try:
        resolved = demo_dataset._resolve_optional_path("/workspace/home/legacy-target.txt")
    finally:
        demo_dataset.REPO_ROOT = original_repo_root

    assert resolved == legacy_target.resolve()
