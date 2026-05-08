from __future__ import annotations

import json
from pathlib import Path

from tj_house_pipeline import tianjin_newhouse_baseline as baseline


def test_build_tianjin_newhouse_baseline_writes_summary_and_exports(tmp_path, monkeypatch) -> None:
    config_path = tmp_path / "baseline.config.json"
    config_path.write_text(
        json.dumps(
            {
                "output_root": str(tmp_path / "artifacts"),
                "official": {"page_limit": 1, "page_size": 1, "delay_seconds": 0.0, "list_filters": {}},
                "scope": {"label": "测试范围", "include_keywords": [], "exclude_keywords": [], "exclude_fang_statuses": ["售完"]},
                "fang": {"enabled": True},
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    scoped_json_path = tmp_path / "scoped_projects.json"
    scoped_json_path.write_text(
        json.dumps(
            [
                {
                    "development_name": "格调观麟花园北苑",
                    "official_project_names": ["格调观麟花园北苑1号楼"],
                    "permit_numbers": ["2026-0001"],
                    "addresses": ["南开区鞍山西道与红旗路交口"],
                    "developer_names": ["天津泰达建设集团有限公司"],
                    "usage_types": ["住宅"],
                    "latest_issue_date": "2026-03-01",
                    "permit_count": 1,
                    "sale_area_total": 12345.6,
                    "sample_bjh": "ABC123",
                }
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    def fake_official_stage(config, *, run_dir):
        return {
            "run_id": "official-run",
            "run_dir": str(run_dir / "stages" / "encrypted_official" / "official-run"),
            "requests_made": 1,
            "normalized_counts": {"permit_listing": 1},
            "permit_listing_path": str(tmp_path / "permit_listing.jsonl"),
            "raw_snapshot_count": 1,
        }

    def fake_official_master_stage(*, listing_path, run_dir, scope):
        return {
            "summary_path": str(tmp_path / "selection_summary.json"),
            "official_master_projects_json": str(tmp_path / "official_master_projects.json"),
            "official_master_projects_csv": str(tmp_path / "official_master_projects.csv"),
            "selected_listing_records_jsonl": str(tmp_path / "selected_listing_records.jsonl"),
            "selected_listing_record_index_csv": str(tmp_path / "selected_listing_record_index.csv"),
            "official_project_count": 1,
            "scoped_projects_json": str(scoped_json_path),
            "scoped_projects_csv": str(tmp_path / "scoped_projects.csv"),
            "scoped_project_count": 1,
        }

    def fake_run_fang_list_stage(config, *, run_dir):
        return (
            {
                "generated_at": "2026-03-29T00:00:00Z",
                "request_count": 2,
                "sample_count_raw": 1,
                "sample_count_unique": 1,
                "sample_path": str(tmp_path / "tj_new_house_sample.jsonl"),
                "summary_path": str(tmp_path / "fang_list_summary.json"),
            },
            [],
        )

    def fake_enrich_scoped_projects(*, scoped_projects, fang_list_records, fang_config, scope, run_dir):
        return (
            [
                {
                    "project_id": "proj-1",
                    "display_name": "格调观麟花园Ⅱ期",
                    "development_name": "格调观麟花园北苑",
                    "district": "南开区",
                    "address": "南开区鞍山西道与红旗路交口",
                    "sale_status": "在售",
                    "price_unit_yuan_per_sqm": 42000.0,
                    "floorplan_manifest_entries": [],
                    "enrichment_status": "partial",
                }
            ],
            {
                "enabled": True,
                "matched": 1,
                "review": 0,
                "unmatched": 0,
                "success": 0,
                "partial": 1,
                "blocked": 0,
                "request_count": 3,
                "floorplan_manifest_path": str(tmp_path / "floorplan_manifest.json"),
            },
        )

    monkeypatch.setattr(baseline, "_run_official_stage", fake_official_stage)
    monkeypatch.setattr(baseline, "_run_official_master_stage", fake_official_master_stage)
    monkeypatch.setattr(baseline, "_run_fang_list_stage", fake_run_fang_list_stage)
    monkeypatch.setattr(baseline, "_enrich_scoped_projects", fake_enrich_scoped_projects)

    summary = baseline.build_tianjin_newhouse_baseline(str(config_path))

    run_dir = Path(summary["final_outputs"]["baseline_projects_json"]).parent
    assert (run_dir / "baseline_projects.json").exists()
    assert (run_dir / "baseline_projects.csv").exists()
    assert (run_dir / "summary.json").exists()

    exported_rows = json.loads((run_dir / "baseline_projects.json").read_text(encoding="utf-8"))
    assert len(exported_rows) == 1
    assert exported_rows[0]["project_id"] == "proj-1"
    assert summary["fang_enrichment_stage"]["review"] == 0
    assert summary["fang_enrichment_stage"]["partial"] == 1


def test_load_baseline_bundle_config_supports_supplemental_fang_runs(tmp_path) -> None:
    config_path = tmp_path / "baseline.config.json"
    config_path.write_text(
        json.dumps(
            {
                "output_root": str(tmp_path / "artifacts"),
                "official": {"page_limit": 1, "page_size": 1, "delay_seconds": 0.0, "list_filters": {}},
                "scope": {"label": "测试范围", "include_keywords": [], "exclude_keywords": [], "exclude_fang_statuses": []},
                "fang": {
                    "enabled": True,
                    "start_urls": ["https://tj.newhouse.fang.com/house/s/"],
                    "supplemental_runs": [
                        {
                            "label": "district_pages",
                            "start_urls": ["https://tj.newhouse.fang.com/house/s/hedong/"],
                            "list_request_budget": 120,
                            "list_concurrent_requests": 1,
                            "list_download_delay_seconds": 2.0,
                        }
                    ],
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    config = baseline.load_baseline_bundle_config(str(config_path))

    assert config.fang.start_urls == ["https://tj.newhouse.fang.com/house/s/"]
    assert len(config.fang.supplemental_runs) == 1
    assert config.fang.supplemental_runs[0].label == "district_pages"
    assert config.fang.supplemental_runs[0].start_urls == ["https://tj.newhouse.fang.com/house/s/hedong/"]
    assert config.fang.supplemental_runs[0].list_request_budget == 120


def test_transform_fang_list_record_supports_house_spider_schema() -> None:
    transformed = baseline._transform_fang_list_record(
        {
            "title": "金地·锦墅里",
            "sub_title": "泽毓苑",
            "region": "西青",
            "address": "西青区秀川路18号",
            "price": 19000.0,
            "status": "在售",
            "developer": "天津金轩置业发展有限公司",
            "property_type": "洋房,叠拼",
            "finish_date": "2027-06-30",
            "bedroom": "二居, 三居",
            "min_area": "105",
            "max_area": "222",
            "baidu_longitude": 117.1622543334961,
            "baidu_latitude": 39.0499382019043,
            "tags": ["叠拼", "洋房"],
            "house_id": 1110132411,
        }
    )

    assert transformed["title"] == "金地·锦墅里"
    assert transformed["sub_title"] == "泽毓苑"
    assert transformed["region"] == "西青区"
    assert transformed["origin_url"] == "https://tj.newhouse.fang.com/loupan/1110132411.htm"
    assert transformed["newcode"] == "1110132411"
    assert transformed["min_area"] == 105.0
    assert transformed["baidu_longitude"] == 117.1622543334961


def test_match_project_to_fang_list_preserves_house_spider_origin_url() -> None:
    match = baseline._match_project_to_fang_list(
        official_project={
            "development_name": "泽毓苑",
            "official_project_names": ["泽毓苑8号楼"],
            "addresses": ["西青区秀川路18号"],
            "developer_names": ["天津金轩置业发展有限公司"],
        },
        fang_list_records=[
            {
                "title": "金地·锦墅里",
                "sub_title": "泽毓苑",
                "region": "西青",
                "address": "西青区秀川路18号",
                "price": 19000.0,
                "status": "在售",
                "developer": "天津金轩置业发展有限公司",
                "property_type": "洋房,叠拼",
                "bedroom": "二居, 三居",
                "min_area": "105",
                "max_area": "222",
                "tags": ["叠拼", "洋房"],
                "house_id": 1110132411,
            }
        ],
        max_candidates=3,
        merge_score_threshold=70,
        review_score_threshold=50,
    )

    assert match["match_status"] == "matched"
    assert match["top_candidate"]["origin_url"] == "https://tj.newhouse.fang.com/loupan/1110132411.htm"


def test_combine_fang_list_stage_runs_unions_primary_and_supplemental_records(tmp_path) -> None:
    stage_dir = tmp_path / "fang_list_stage"
    stage_dir.mkdir(parents=True, exist_ok=True)
    build_log_path = stage_dir / "docker_build.log"
    build_log_path.write_text("build ok", encoding="utf-8")

    config = baseline.FangConfig(
        enabled=True,
        collector="house_spider",
        docker_image="unused",
        repo_url="https://github.com/zhouyanye/houseSpider.git",
        start_urls=["https://tj.newhouse.fang.com/house/s/"],
        list_request_budget=260,
        list_concurrent_requests=1,
        list_download_delay_seconds=2.0,
        detail_delay_seconds=0.0,
        detail_timeout_seconds=5.0,
        max_candidates_per_project=3,
        merge_score_threshold=70,
        review_score_threshold=50,
    )
    run_results = [
        {
            "label": "primary",
            "raw_records": [
                {"house_id": "1", "title": "A盘", "sub_title": "甲苑", "address": "东路1号"},
                {"house_id": "2", "title": "B盘", "sub_title": "乙苑", "address": "东路2号"},
            ],
            "summary": {
                "label": "primary",
                "start_urls": ["https://tj.newhouse.fang.com/house/s/"],
                "request_count": 260,
                "sample_count_raw": 2,
                "sample_count_unique": 2,
                "sample_path": str(stage_dir / "primary" / "tj_new_house_sample.jsonl"),
                "summary_path": str(stage_dir / "primary" / "fang_list_summary.json"),
                "docker_run_log": str(stage_dir / "primary" / "docker_run.log"),
            },
        },
        {
            "label": "district_pages",
            "raw_records": [
                {"house_id": "2", "title": "B盘", "sub_title": "乙苑", "address": "东路2号"},
                {"house_id": "3", "title": "C盘", "sub_title": "丙苑", "address": "东路3号"},
            ],
            "summary": {
                "label": "district_pages",
                "start_urls": ["https://tj.newhouse.fang.com/house/s/hedong/"],
                "request_count": 120,
                "sample_count_raw": 2,
                "sample_count_unique": 2,
                "sample_path": str(stage_dir / "district_pages" / "tj_new_house_sample.jsonl"),
                "summary_path": str(stage_dir / "district_pages" / "fang_list_summary.json"),
                "docker_run_log": str(stage_dir / "district_pages" / "docker_run.log"),
            },
        },
    ]

    summary, deduped_records = baseline._combine_fang_list_stage_runs(
        stage_dir=stage_dir,
        config=config,
        build_log_path=build_log_path,
        run_results=run_results,
    )

    assert summary["request_count"] == 380
    assert summary["sample_count_raw"] == 4
    assert summary["sample_count_unique"] == 3
    assert len(summary["runs"]) == 2
    assert [row["house_id"] for row in deduped_records] == ["1", "2", "3"]
    assert (stage_dir / "tj_new_house_sample.jsonl").exists()
    assert (stage_dir / "tj_new_house_sample.raw.jsonl").exists()


def test_enrich_scoped_projects_tracks_review_count_and_unmatched_top_candidate(tmp_path, monkeypatch) -> None:
    def fake_fetch_fang_detail_bundle(*, client, candidate, detail_root, yfyj_root, coords_root, blocked_root, floorplan_root):
        return {
            "candidate": candidate,
            "detail": {},
            "detail_status": "missing",
            "detail_path": None,
            "yfyj_items": [],
            "yfyj_status": "missing",
            "yfyj_path": None,
            "coords_payload": None,
            "coords_status": "missing",
            "coords_path": None,
            "floorplan_manifest_entries": [],
        }

    monkeypatch.setattr(baseline, "_fetch_fang_detail_bundle", fake_fetch_fang_detail_bundle)

    fang_config = baseline.FangConfig(
        enabled=True,
        collector="house_spider",
        docker_image="unused",
        repo_url="https://github.com/zhouyanye/houseSpider.git",
        start_urls=["https://tj.newhouse.fang.com/house/s/"],
        list_request_budget=10,
        list_concurrent_requests=1,
        list_download_delay_seconds=0.0,
        detail_delay_seconds=0.0,
        detail_timeout_seconds=5.0,
        max_candidates_per_project=3,
        merge_score_threshold=70,
        review_score_threshold=50,
    )
    scope = baseline.ScopeConfig(
        label="测试范围",
        include_keywords=[],
        exclude_keywords=[],
        exclude_fang_statuses=["售完"],
    )

    scoped_projects = [
        {
            "development_name": "泽毓苑",
            "official_project_names": ["泽毓苑8号楼"],
            "addresses": ["西青区秀川路18号"],
            "developer_names": ["天津金轩置业发展有限公司"],
            "usage_types": ["住宅"],
            "latest_issue_date": "2026-03-01",
            "permit_count": 1,
            "sale_area_total": 12345.6,
            "sample_bjh": "MATCHED-1",
        },
        {
            "development_name": "格调迩雅庭苑",
            "official_project_names": ["格调迩雅庭苑1号楼"],
            "addresses": ["天津市河东区银梭路372号"],
            "developer_names": ["天津宏嘉城市开发建设有限公司"],
            "usage_types": ["住宅"],
            "latest_issue_date": "2026-03-01",
            "permit_count": 1,
            "sale_area_total": 23456.7,
            "sample_bjh": "REVIEW-1",
        },
        {
            "development_name": "格调隐翠轩",
            "official_project_names": ["格调隐翠轩1号楼"],
            "addresses": ["天津市南开区咸阳路66号"],
            "developer_names": ["天津南开城投城市更新产业运营有限公司"],
            "usage_types": ["住宅"],
            "latest_issue_date": "2026-03-01",
            "permit_count": 1,
            "sale_area_total": 34567.8,
            "sample_bjh": "UNMATCHED-1",
        },
    ]
    fang_list_records = [
        {
            "title": "金地·锦墅里",
            "sub_title": "泽毓苑",
            "region": "西青",
            "address": "西青区秀川路18号",
            "price": 19000.0,
            "status": "在售",
            "developer": "天津金轩置业发展有限公司",
            "property_type": "洋房,叠拼",
            "bedroom": "二居, 三居",
            "min_area": "105",
            "max_area": "222",
            "house_id": 1110132411,
        },
        {
            "title": "格调尔雅",
            "sub_title": "津东成(挂)2025-04号",
            "region": "河东",
            "address": "天津市河东区银梭路与金梭南道交口（工大旧址）",
            "price": 36000.0,
            "status": "在售",
            "developer": "天津宏嘉城市开发建设有限公司",
            "property_type": "普通住宅,洋房",
            "house_id": 1110131547,
        },
        {
            "title": "建投·奥体誉院",
            "sub_title": "津南翠（挂）2024-41号",
            "region": "南开",
            "address": "天津市南开区天拖北道南侧",
            "price": 33000.0,
            "status": "在售",
            "developer": "天津建投置地有限公司",
            "property_type": "普通住宅",
            "house_id": 1110123456,
        },
    ]

    rows, summary = baseline._enrich_scoped_projects(
        scoped_projects=scoped_projects,
        fang_list_records=fang_list_records,
        fang_config=fang_config,
        scope=scope,
        run_dir=tmp_path,
    )

    assert summary["matched"] == 1
    assert summary["review"] == 1
    assert summary["unmatched"] == 1

    review_row = next(row for row in rows if row["development_name"] == "格调迩雅庭苑")
    assert review_row["fang_match_status"] == "review"
    assert review_row["fang_top_candidate_name"] == "格调尔雅"
    assert review_row["fang_top_candidate_developer"] == "天津宏嘉城市开发建设有限公司"

    unmatched_row = next(row for row in rows if row["development_name"] == "格调隐翠轩")
    assert unmatched_row["fang_match_status"] == "unmatched"
    assert unmatched_row["fang_match_score"] == 35
    assert unmatched_row["fang_top_candidate_name"] == "建投·奥体誉院"
    assert unmatched_row["fang_top_candidate_sub_title"] == "津南翠（挂）2024-41号"
    assert unmatched_row["fang_top_candidate_origin_url"] == "https://tj.newhouse.fang.com/loupan/1110123456.htm"
