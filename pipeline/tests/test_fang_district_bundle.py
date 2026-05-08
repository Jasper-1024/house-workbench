from __future__ import annotations

import json
from pathlib import Path

from tj_house_pipeline.fang_district_bundle import load_fang_district_bundle_config
from tj_house_pipeline.fang_parsing import parse_fang_district_list_html


def test_parse_fang_district_list_html_extracts_projects_and_next_page() -> None:
    html_path = (
        Path(__file__).resolve().parents[1]
        / "artifacts"
        / "preserved_runs"
        / "fang-hedong-a77-browser-experiment"
        / "20260330T061415Z"
        / "list_pages"
        / "page_1.html"
    )
    parsed = parse_fang_district_list_html(
        html_path.read_text(encoding="utf-8", errors="ignore"),
        page_url="https://tj.newhouse.fang.com/house/s/hedong/a77/",
    )

    assert parsed["project_count"] == 20
    assert parsed["next_page_url"] == "https://tj.newhouse.fang.com/house/s/hedong/a77-b92/"
    assert parsed["projects"][0]["title"] == "金地清峯上"
    assert parsed["projects"][0]["newcode"] == "1110130709"
    assert parsed["projects"][0]["unit_price_text"] == "31000 元/㎡(单价)"


def test_load_fang_district_bundle_config_resolves_paths(tmp_path: Path) -> None:
    browser_state = tmp_path / "fang_state.json"
    browser_state.write_text(json.dumps({"cookies": [], "origins": []}), encoding="utf-8")
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "output_root": "./runs",
                "browser_state_path": "./fang_state.json",
                "district": {
                    "slug": "nankai",
                    "label": "南开区",
                    "start_url": "https://tj.newhouse.fang.com/house/s/nankai/a77/",
                },
                "request": {
                    "page_delay_seconds": 1.5,
                    "image_delay_seconds": 0.5,
                    "timeout_seconds": 40,
                },
                "media": {
                    "media_root": "./media",
                    "media_url_prefix": "/media/fang-nankai",
                },
                "export": {
                    "reference_output_json": "./nankai.json",
                    "reference_output_csv": "./nankai.csv",
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    config = load_fang_district_bundle_config(str(config_path))

    assert config.output_root == (tmp_path / "runs").resolve()
    assert config.browser_state_path == browser_state.resolve()
    assert config.district.slug == "nankai"
    assert config.media.media_namespace == "fang-nankai"
    assert config.export.reference_output_json == (tmp_path / "nankai.json").resolve()
