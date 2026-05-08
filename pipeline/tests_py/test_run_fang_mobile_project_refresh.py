from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "run_fang_mobile_project_refresh.py"
)
BATCH_SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "run_fang_mobile_project_refresh_batch.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("run_fang_mobile_project_refresh", SCRIPT_PATH)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_batch_module():
    spec = importlib.util.spec_from_file_location(
        "run_fang_mobile_project_refresh_batch",
        BATCH_SCRIPT_PATH,
    )
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_resolve_project_record_accepts_common_han_variants(tmp_path: Path) -> None:
    module = _load_module()
    demo_json_path = tmp_path / "demo.json"
    demo_records = [
        {
            "project_id": "fang-1110130709",
            "display_name": "金地清峯上",
            "marketing_name": "金地清峯上",
            "fang_alias": "庭润名邸",
            "fang_url": "https://tj.newhouse.fang.com/loupan/1110130709.htm",
        }
    ]
    demo_json_path.write_text(json.dumps(demo_records, ensure_ascii=False), encoding="utf-8")

    settings = module.BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = module.create_engine_from_settings(settings)
    session_factory = module.create_session_factory(engine)
    module.initialize_database(engine, settings.database_path)

    resolved = module.resolve_project_record(
        "金地清峰上",
        session_factory=session_factory,
        demo_records=demo_records,
    )

    assert resolved.project_id == "fang-1110130709"
    assert resolved.display_name == "金地清峯上"
    assert module._extract_newcode_from_project(resolved) == "1110130709"


def test_house_pipeline_cli_exposes_only_public_mobile_commands() -> None:
    _load_module()
    from house_pipeline import cli

    assert sorted(cli.COMMANDS) == [
        "collect-building-sales",
        "collect-floorplans",
        "refresh-batch",
        "refresh-project",
    ]


def test_resolve_project_city_slug_prefers_explicit_override() -> None:
    module = _load_module()
    project = module.ResolvedProject(
        project_id="fang-1110130709",
        display_name="项目一",
        sale_status="在售",
        fang_url="https://tj.newhouse.fang.com/loupan/1110130709.htm",
        fang_alias=None,
        marketing_name=None,
        development_name=None,
        raw_payload={},
        from_database=True,
    )

    resolved = module._resolve_project_city_slug(
        project,
        requested_city="sh",
        raw_payload={},
        existing_buildings=[],
        raw_floorplans=[],
    )

    assert resolved == "sh"


def test_resolve_delay_profile_uses_conservative_defaults() -> None:
    module = _load_module()

    args = module._parse_args(["--project", "fang-1110130049"])
    profile = module.resolve_delay_profile(args)

    assert profile.sales_mode == module.SALES_MODE_ANONYMOUS
    assert args.sales_stage == module.STAGE_ENABLED
    assert args.floorplan_stage == module.STAGE_DISABLED
    assert profile.overview_delay_seconds == 10.0
    assert profile.project_detail_delay_seconds == 10.0
    assert profile.building_delay_seconds == 10.0
    assert profile.building_cooldown_every == 0
    assert profile.building_cooldown_seconds == 0.0
    assert profile.floorplan_delay_seconds == 10.0


def test_resolve_delay_profile_allows_stage_override() -> None:
    module = _load_module()

    args = module._parse_args(
        [
            "--project",
            "fang-1110130049",
            "--sales-mode",
            "authenticated",
            "--browser-state",
            "state.json",
            "--overview-delay-seconds",
            "12.5",
            "--project-detail-delay-seconds",
            "8",
            "--building-delay-seconds",
            "45",
            "--building-cooldown-every",
            "4",
            "--building-cooldown-seconds",
            "75",
            "--floorplan-delay-seconds",
            "11",
        ]
    )
    profile = module.resolve_delay_profile(args)

    assert profile.overview_delay_seconds == 12.5
    assert profile.project_detail_delay_seconds == 8.0
    assert profile.building_delay_seconds == 45.0
    assert profile.building_cooldown_every == 4
    assert profile.building_cooldown_seconds == 75.0
    assert profile.floorplan_delay_seconds == 11.0


def test_validate_args_requires_browser_state_for_authenticated_sales() -> None:
    module = _load_module()
    args = module._parse_args(
        [
            "--project",
            "fang-1110130049",
            "--sales-mode",
            "authenticated",
        ]
    )

    try:
        module._validate_args(args)
    except ValueError as exc:
        assert "authenticated sales-mode requires --browser-state" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("expected authenticated sales-mode validation error")


def test_merge_building_targets_preserves_existing_point_fields() -> None:
    module = _load_module()

    merged = module.merge_building_targets(
        [
            {"building_name": "10#", "dongid": "172054", "page_url": "https://example.com/10"},
            {"building_name": "11#", "dongid": "172055"},
        ],
        [
            {
                "building_id": "project-1:building:10",
                "building_name": "10#",
                "dongid": "172054",
                "sales_status_url": "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/",
                "point_longitude_gcj02": 117.2065,
                "point_latitude_gcj02": 39.1012,
                "point_source": "manual",
            }
        ],
    )

    assert merged[0]["building_id"] == "project-1:building:10"
    assert merged[0]["sales_status_url"] == "https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/"
    assert merged[0]["point_longitude_gcj02"] == 117.2065
    assert merged[0]["point_latitude_gcj02"] == 39.1012
    assert merged[0]["page_url"] == "https://example.com/10"
    assert merged[0]["sort_order"] == 0
    assert merged[1]["building_name"] == "11#"
    assert merged[1]["dongid"] == "172055"
    assert merged[1]["sort_order"] == 1


def test_build_floorplan_targets_merges_existing_and_sales_hxids() -> None:
    module = _load_module()

    targets = module.build_floorplan_targets(
        sales_project_record={
            "project_id": "project-1",
            "sales_runs": [
                {
                    "buildings": [
                        {
                            "rooms": [
                                {"source_hxid": "132248", "building_area_sqm": 105.0},
                                {"source_hxid": "132249", "building_area_sqm": 118.0},
                            ]
                        }
                    ]
                }
            ],
        },
        existing_floorplans=[
            {
                "source_hxid": "132247",
                "sort_order": 0,
                "layout_name": "A户型",
                "layout_area_sqm": 89.0,
            }
        ],
        raw_floorplans=[
            {
                "source_hxid": "132248",
                "layout_name": "B户型",
                "layout_area_sqm": 105.0,
            }
        ],
    )

    assert [item["source_hxid"] for item in targets] == ["132247", "132248", "132249"]
    assert targets[0]["layout_name"] == "A户型"
    assert targets[1]["layout_name"] == "B户型"
    assert targets[2]["layout_area_sqm"] == 118.0


def test_extract_mobile_project_floorplan_cards_deduplicates_image_and_info_links() -> None:
    module = _load_module()
    html = """
    <ul>
      <li>
        <div class="hx-pic">
          <a data-hxid="311570" data-href="https://m.fang.com/xf/tj/1110130709/311570.htm">
            <img src="thumb.jpg" />
          </a>
        </div>
        <a data-hxid="311570" data-href="https://m.fang.com/xf/tj/1110130709/311570.htm">
          <div class="hx-int">3室2厅2卫 <span class="tag"> 在售 </span></div>
          <div class="hx-mj"><span>115.00㎡</span></div>
          <div class="price">356.5万元/套</div>
        </a>
      </li>
    </ul>
    """

    cards = module._extract_mobile_project_floorplan_cards(html)

    assert cards == [
        {
            "hxid": "311570",
            "source_hxid": "311570",
            "detail_url": "https://m.fang.com/xf/tj/1110130709/311570.htm",
            "room_text": "3室2厅2卫",
            "layout_area_text": "115.00㎡",
            "layout_area_sqm": 115.0,
            "sale_status": "在售",
            "price_reference_text": "356.5万元/套",
        }
    ]


def test_extract_mobile_project_floorplan_cards_supports_allhuxing_list_markup() -> None:
    module = _load_module()
    html = """
    <section>
      <a href="https://m.fang.com/xf/tj/1110130709/311853.htm">
        <div class="img wh85"><img src="thumb.jpg" /></div>
        <div class="relative">
          <h2><span>3室2厅2卫</span><i class="tag zs">在售</i></h2>
          <p>97.00㎡</p>
          <p>A1:97</p>
          <div class="h-price"><strong class="red-df f12"><i class="f14">300.7</i>万元/套</strong></div>
        </div>
      </a>
    </section>
    """

    cards = module._extract_mobile_project_floorplan_cards(
        html,
        page_url="https://m.fang.com/xf/tj/1110130709/allhuxing.html",
    )

    assert cards == [
        {
            "hxid": "311853",
            "source_hxid": "311853",
            "detail_url": "https://m.fang.com/xf/tj/1110130709/311853.htm",
            "room_text": "3室2厅2卫",
            "layout_area_text": "97.00㎡",
            "layout_area_sqm": 97.0,
            "sale_status": "在售",
            "price_reference_text": "300.7 万元/套",
            "layout_name": "A1:97",
        }
    ]


def test_parse_mobile_floorplan_detail_extracts_houseprice_urls() -> None:
    module = _load_module()
    from house_pipeline.fang_parsing import parse_fang_mobile_floorplan_detail_html

    html = """
    <html>
      <body>
        <section class="xqCard">
          <div class="xq-bigtit"><h1>3室2厅2卫</h1><span class="tag">在售</span></div>
          <div class="xq-hx-int">A1:97 | 建面97.00㎡ | 朝向南</div>
          <div class="price-box"><span class="price">300.7万元/套</span></div>
        </section>
        <section class="xqItems">
          <div class="tit">
            <a href="https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/">
              <h2>一房一价</h2><span>查看全部</span>
            </a>
          </div>
          <div class="loudong-yfyj-n">
            <ul>
              <li><a href="https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/"><p>6#-1单元-2-202</p><p>128.27㎡</p></a></li>
              <li><a href="https://m.fang.com/xf/business/houseprice/tj/1110130709/171943/"><p>18#-2单元-3-302</p><p>95.97㎡</p></a></li>
            </ul>
          </div>
        </section>
      </body>
    </html>
    """

    parsed = parse_fang_mobile_floorplan_detail_html(
        html,
        detail_url="https://m.fang.com/xf/tj/1110130709/311853.htm",
    )

    assert parsed["one_price_url"] == "https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/"
    assert parsed["houseprice_url"] == "https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/"
    assert parsed["houseprice_urls"] == [
        "https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/",
        "https://m.fang.com/xf/business/houseprice/tj/1110130709/171943/",
    ]
    assert parsed["houseprice_targets"][0]["dongid"] == "152120"
    assert parsed["houseprice_targets"][0]["building_name"] == "6#"
    assert parsed["houseprice_targets"][1]["dongid"] == "171943"
    assert parsed["houseprice_targets"][1]["building_name"] == "18#"


def test_mobile_floorplan_fallback_discovers_buildings_from_houseprice_switches() -> None:
    module = _load_module()
    html_by_url = {
        "https://m.fang.com/xf/tj/1110130709.html": "<html><body>no cards here</body></html>",
        "https://m.fang.com/xf/tj/1110130709/allhuxing.html": """
        <section>
          <a href="https://m.fang.com/xf/tj/1110130709/311853.htm">
            <div class="relative">
              <h2><span>3室2厅2卫</span><i class="tag zs">在售</i></h2>
              <p>97.00㎡</p>
              <p>A1:97</p>
            </div>
          </a>
        </section>
        """,
        "https://m.fang.com/xf/tj/1110130709/311853.htm": """
        <html>
          <body>
            <section class="xqCard">
              <div class="xq-bigtit"><h1>3室2厅2卫</h1><span class="tag">在售</span></div>
              <div class="xq-hx-int">A1:97 | 建面97.00㎡ | 朝向南</div>
            </section>
            <section class="xqItems">
              <div class="tit">
                <a href="https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/">
                  <h2>一房一价</h2><span>查看全部</span>
                </a>
              </div>
            </section>
          </body>
        </html>
        """,
        "https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/": """
        <html>
          <body>
            <section class="fj-top-box">
              <div class="fj-banner">
                <p class="int"><span><em>6#</em></span> 楼栋均价: 20000元/㎡</p>
                <p class="time">更新时间 2026-04-08</p>
              </div>
              <ul class="fj-top-nav">
                <li dongid="152120" class="active">6#</li>
                <li dongid="171943">18#</li>
              </ul>
              <div class="fj-top-tags"><div class="tags"><div><i style="background:#00aa00"></i>待售</div></div></div>
            </section>
            <section class="fj-lp-box"><div class="fj-lp"><div class="con"><ul></ul><ul></ul></div></div></section>
          </body>
        </html>
        """,
    }

    def fetch_html_text(url: str, referer: str | None = None) -> str:
        assert referer is None or isinstance(referer, str)
        if url not in html_by_url:
            raise AssertionError(f"unexpected url: {url}")
        return html_by_url[url]

    building_targets, discovery_summary = module._discover_building_targets_from_mobile_floorplans(
        browser_state_path=None,
        city="tj",
        newcode="1110130709",
        delay_seconds=0.0,
        timeout_seconds=5.0,
        existing_buildings=[],
        fetch_html_text=fetch_html_text,
    )

    assert discovery_summary["source"] == "mobile_floorplan_houseprice_fallback"
    assert discovery_summary["resolved_from"] == "houseprice_building_switches"
    assert [item["dongid"] for item in building_targets] == ["152120", "171943"]
    assert building_targets[0]["building_name"] == "6#"
    assert (
        building_targets[0]["page_url"]
        == "https://m.fang.com/xf/business/houseprice/tj/1110130709/152120/"
    )
    assert building_targets[1]["building_name"] == "18#"
    assert (
        building_targets[1]["page_url"]
        == "https://m.fang.com/xf/business/houseprice/tj/1110130709/171943/"
    )


def test_batch_build_single_project_command_uses_split_stage_delays() -> None:
    module = _load_batch_module()

    args = module._parse_args([])
    project = module.single_refresh.ResolvedProject(
        project_id="fang-1110130049",
        display_name="津铁格调罗宁花园",
        sale_status="在售",
        fang_url="https://tj.newhouse.fang.com/loupan/1110130049.htm",
        fang_alias="津铁格调罗宁花园",
        marketing_name="津铁格调罗宁花园",
        development_name=None,
        raw_payload={},
        from_database=True,
    )

    command = module._build_single_project_command(args, project)

    assert "--delay-seconds" not in command
    assert "--sales-stage" in command
    assert "--floorplan-stage" in command
    assert "--sales-mode" in command
    assert "--overview-delay-seconds" in command
    assert "--project-detail-delay-seconds" in command
    assert "--building-delay-seconds" in command
    assert "--building-cooldown-every" in command
    assert "--building-cooldown-seconds" in command
    assert "--floorplan-delay-seconds" in command
    assert "--browser-state" not in command
    assert "--city" not in command
    assert command[command.index("--sales-stage") + 1] == "enabled"
    assert command[command.index("--floorplan-stage") + 1] == "disabled"
    assert command[command.index("--sales-mode") + 1] == "anonymous"
    assert command[command.index("--overview-delay-seconds") + 1] == "10.0"
    assert command[command.index("--project-detail-delay-seconds") + 1] == "10.0"
    assert command[command.index("--building-delay-seconds") + 1] == "10.0"
    assert command[command.index("--building-cooldown-every") + 1] == "0"
    assert command[command.index("--building-cooldown-seconds") + 1] == "0.0"
    assert command[command.index("--floorplan-delay-seconds") + 1] == "10.0"


def test_batch_compute_post_project_wait_seconds_applies_cooldown_every_third_project() -> None:
    module = _load_batch_module()

    assert (
        module._compute_post_project_wait_seconds(
            project_index=0,
            total_projects=5,
            project_delay_seconds=60.0,
            project_cooldown_every=3,
            project_cooldown_seconds=180.0,
        )
        == 60.0
    )
    assert (
        module._compute_post_project_wait_seconds(
            project_index=2,
            total_projects=5,
            project_delay_seconds=60.0,
            project_cooldown_every=3,
            project_cooldown_seconds=180.0,
        )
        == 240.0
    )
    assert (
        module._compute_post_project_wait_seconds(
            project_index=4,
            total_projects=5,
            project_delay_seconds=180.0,
            project_cooldown_every=3,
            project_cooldown_seconds=300.0,
        )
        == 0.0
    )


def test_batch_load_target_projects_filters_non_on_sale(tmp_path: Path) -> None:
    module = _load_batch_module()
    demo_json_path = tmp_path / "demo.json"
    demo_json_path.write_text(
        json.dumps(
            [
                {
                    "project_id": "fang-1110130049",
                    "display_name": "津铁格调罗宁花园",
                    "sale_status": "在售",
                    "fang_url": "https://tj.newhouse.fang.com/loupan/1110130049.htm",
                },
                {
                    "project_id": "fang-1110125753",
                    "display_name": "格调步庭",
                    "sale_status": "售完",
                    "fang_url": "https://tj.newhouse.fang.com/loupan/1110125753.htm",
                },
                {
                    "project_id": "fang-land",
                    "display_name": "某地块",
                    "sale_status": "地块",
                    "fang_url": "https://tj.newhouse.fang.com/loupan/1110999999.htm",
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    args = module._parse_args(
        [
            "--demo-json-path",
            str(demo_json_path),
            "--db-path",
            str(tmp_path / "visualization.db"),
        ]
    )

    projects, skipped = module._load_target_projects(args)

    assert [project.project_id for project in projects] == ["fang-1110130049"]
    assert {item["project_id"] for item in skipped} == {"fang-1110125753", "fang-land"}
    assert all(item["skip_reason"] == "filtered_non_target_sale_status" for item in skipped)


def test_collect_post_import_summary_only_counts_latest_sales_run(tmp_path: Path) -> None:
    module = _load_module()
    demo_json_path = tmp_path / "demo.json"
    demo_json_path.write_text("[]", encoding="utf-8")

    settings = module.BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = module.create_engine_from_settings(settings)
    session_factory = module.create_session_factory(engine)
    module.initialize_database(engine, settings.database_path)

    with session_factory.begin() as session:
        session.add(module.Project(project_id="project-1", display_name="项目一"))
        session.add(
            module.ProjectBuilding(
                building_id="project-1:building:10",
                project_id="project-1",
                building_name="10#",
                sort_order=0,
            )
        )
        session.add(
            module.ProjectFloorplan(
                floorplan_id="project-1:floorplan:1",
                project_id="project-1",
                source_type="imported",
                sort_order=0,
                layout_name="A户型",
                source_hxid="311570",
            )
        )
        session.add_all(
            [
                module.ProjectBuildingSalesRun(
                    sales_run_id="project-1:sales-run:20260407090000",
                    project_id="project-1",
                    capture_time="2026-04-07T09:00:00Z",
                    building_count=1,
                    room_count=2,
                ),
                module.ProjectBuildingSalesRun(
                    sales_run_id="project-1:sales-run:20260407100000",
                    project_id="project-1",
                    capture_time="2026-04-07T10:00:00Z",
                    building_count=1,
                    room_count=1,
                ),
            ]
        )
        session.add_all(
            [
                module.ProjectBuildingRoom(
                    building_room_id="project-1:room:old-1",
                    sales_run_id="project-1:sales-run:20260407090000",
                    project_id="project-1",
                    building_id="project-1:building:10",
                    building_name="10#",
                    room_label="10#-101",
                    status_code="sold",
                ),
                module.ProjectBuildingRoom(
                    building_room_id="project-1:room:old-2",
                    sales_run_id="project-1:sales-run:20260407090000",
                    project_id="project-1",
                    building_id="project-1:building:10",
                    building_name="10#",
                    room_label="10#-102",
                    status_code="unsold",
                ),
                module.ProjectBuildingRoom(
                    building_room_id="project-1:room:new-1",
                    sales_run_id="project-1:sales-run:20260407100000",
                    project_id="project-1",
                    building_id="project-1:building:10",
                    building_name="10#",
                    room_label="10#-201",
                    status_code="unsold",
                ),
            ]
        )

    summary = module._collect_post_import_summary(
        session_factory=session_factory,
        project_id="project-1",
    )

    assert summary == {
        "project_id": "project-1",
        "display_name": "项目一",
        "latest_sales_run_id": "project-1:sales-run:20260407100000",
        "latest_capture_time": "2026-04-07T10:00:00Z",
        "building_count": 1,
        "room_count": 1,
        "floorplan_count": 1,
        "floorplan_hxids": ["311570"],
        "room_status_counts": {"unsold": 1},
    }
