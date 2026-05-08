from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "collect_first_wave_project_boundaries.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("collect_first_wave_project_boundaries", SCRIPT_PATH)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _tianjin_bbox() -> dict[str, float]:
    return {
        "min_lng": 116.8,
        "max_lng": 117.9,
        "min_lat": 38.5,
        "max_lat": 40.3,
    }


def test_classify_match_accepts_benign_construction_suffix() -> None:
    module = _load_module()

    status, matched_name = module.classify_match("保利津门天珺(建设中)", ["保利·津门天珺"])

    assert status == "exact"
    assert matched_name == "保利津门天珺(建设中)"


def test_classify_match_marks_phase_suffix_as_ambiguous_close_match() -> None:
    module = _load_module()

    status, matched_name = module.classify_match("金地清峯上一期", ["金地清峯上"])

    assert status == "close"
    assert matched_name == "金地清峯上一期"


def test_classify_match_treats_common_traditional_simplified_variants_as_exact() -> None:
    module = _load_module()

    status, matched_name = module.classify_match("泰达格调锦云", ["泰达格调·锦雲"])

    assert status == "exact"
    assert matched_name == "泰达格调锦云"

    status, matched_name = module.classify_match("华勘钰府", ["华勘鈺府"])

    assert status == "exact"
    assert matched_name == "华勘钰府"


def test_build_query_candidates_deduplicates_equivalent_names() -> None:
    module = _load_module()

    candidates = module.build_query_candidates(
        {
            "display_name": "保利·津门天珺",
            "marketing_name": "保利津门天珺",
            "development_name": "河西区陈塘科技商务区珠江道与内江路交口",
        }
    )

    assert candidates == ["保利·津门天珺"]


def test_build_query_candidates_includes_fang_aliases() -> None:
    module = _load_module()

    candidates = module.build_query_candidates(
        {
            "display_name": "津铁|格调蘭颂",
            "marketing_name": "津铁|格调蘭颂",
            "development_name": "河东区红星路与成林道交口东南侧",
            "fang_alias": "格调蘭颂,津东红（挂）2023-030号,格调锦云",
        }
    )

    assert "格调蘭颂" in candidates
    assert "津东红（挂）2023-030号" in candidates
    assert "格调锦云" in candidates


def test_build_query_candidates_includes_manual_alias_override() -> None:
    module = _load_module()

    candidates = module.build_query_candidates(
        {
            "project_id": "fang-1110122241",
            "display_name": "天房崇德园三期",
            "marketing_name": "天房崇德园三期",
            "fang_alias": "育杰北苑",
        }
    )

    assert "育杰北苑(崇德园三期)" in candidates


def test_build_query_candidates_with_mode_alias_only_uses_aliases_only() -> None:
    module = _load_module()

    candidates = module.build_query_candidates_with_mode(
        {
            "display_name": "路劲太阳城",
            "marketing_name": "路劲太阳城",
            "fang_alias": "皓鸿园,路劲太阳城皓鸿园",
        },
        module.QUERY_MODE_ALIAS_ONLY,
    )

    assert candidates == ["皓鸿园", "路劲太阳城皓鸿园"]


def test_build_query_candidates_with_mode_alias_first_prioritizes_aliases() -> None:
    module = _load_module()

    candidates = module.build_query_candidates_with_mode(
        {
            "display_name": "路劲太阳城",
            "marketing_name": "路劲太阳城",
            "fang_alias": "皓鸿园",
        },
        module.QUERY_MODE_ALIAS_FIRST,
    )

    assert candidates == ["皓鸿园", "路劲太阳城"]


def test_merge_query_candidates_refreshes_from_current_project_fields() -> None:
    module = _load_module()

    merged = module.merge_query_candidates(
        {
            "display_name": "津东直(挂)2025-32号",
            "marketing_name": "津东直(挂)2025-32号",
            "development_name": "津东直（挂）2025-32号",
            "address": "河东区直沽街与旺达道交口",
        },
        {
            "query_candidates": ["津东直(挂)2025-32号", "河东区直沽街与旺达道交口"],
        },
    )

    assert merged[0] == "津东直(挂)2025-32号"
    assert "河东区直沽街与旺达道交口" not in merged


def test_run_probe_command_allows_two_captcha_waits(tmp_path: Path) -> None:
    module = _load_module()
    script_path = tmp_path / "probe_ok.py"
    script_path.write_text(
        "\n".join(
            [
                "import sys, time",
                "print('CAPTCHA_WAIT search 1', flush=True)",
                "time.sleep(0.05)",
                "print('CAPTCHA_WAIT search 2', flush=True)",
                "time.sleep(0.05)",
                "print('PROBE_DONE ok', flush=True)",
            ]
        ),
        encoding="utf-8",
    )

    exit_code, blocked = module.run_probe_command(
        [sys.executable, str(script_path)],
        tmp_path / "probe_ok.log",
    )

    assert exit_code == 0
    assert blocked is False


def test_run_probe_command_blocks_after_third_captcha_wait(tmp_path: Path) -> None:
    module = _load_module()
    script_path = tmp_path / "probe_block.py"
    script_path.write_text(
        "\n".join(
            [
                "import time",
                "print('CAPTCHA_WAIT search 1', flush=True)",
                "time.sleep(0.05)",
                "print('CAPTCHA_WAIT search 2', flush=True)",
                "time.sleep(0.05)",
                "print('CAPTCHA_WAIT search 3', flush=True)",
                "time.sleep(10)",
            ]
        ),
        encoding="utf-8",
    )

    exit_code, blocked = module.run_probe_command(
        [sys.executable, str(script_path)],
        tmp_path / "probe_block.log",
    )

    assert blocked is True
    assert exit_code != 0


def test_recover_success_from_existing_artifacts_merges_baidu_result(tmp_path: Path) -> None:
    module = _load_module()
    project = {
        "project_id": "fang-1110130709",
        "display_name": "金地清峯上",
        "district": "河东区",
    }
    item = {
        "project_id": "fang-1110130709",
        "display_name": "金地清峯上",
        "query_candidates": ["金地清峯上"],
        "attempts": [],
    }
    artifact_dir = (
        tmp_path
        / "projects"
        / "fang-1110130709_金地清峯上"
        / "baidu"
        / "20260331T151755Z-474"
    )
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "page.json").write_text(
        json.dumps({"title": "金地清峯上 - 百度地图"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (artifact_dir / "page_candidates.json").write_text(
        json.dumps(
            {
                "firstResultTitle": "金地清峯上",
                "resultCards": [{"title": "金地清峯上"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (artifact_dir / "click_result.json").write_text(
        json.dumps({"clicked": True, "title": "金地清峯上"}, ensure_ascii=False),
        encoding="utf-8",
    )
    (artifact_dir / "boundary_innerPoints_candidate.json").write_text(
        json.dumps(
            {
                "points": [
                    {"lng": 12959000.0, "lat": 4825000.0},
                    {"lng": 12959010.0, "lat": 4825005.0},
                    {"lng": 12959020.0, "lat": 4825010.0},
                    {"lng": 12959000.0, "lat": 4825000.0},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    boundary_json_path = tmp_path / "boundaries.json"
    original_build_boundary_record = module.build_boundary_record
    original_merge_boundary_record = module.merge_boundary_record
    merged_records = []
    try:
        module.build_boundary_record = lambda project, source, query, artifact_dir: {
            "project_id": project["project_id"],
            "display_name": project["display_name"],
            "source": f"{source}_consumer_page",
            "query": query,
            "source_artifact_path": str(artifact_dir),
            "geometry_gcj02": {
                "bbox": {
                    "min_lng": 117.24,
                    "max_lng": 117.25,
                    "min_lat": 39.10,
                    "max_lat": 39.11,
                }
            },
        }
        module.merge_boundary_record = lambda boundary_json_path, record: merged_records.append(record)
        status, record = module.recover_success_from_existing_artifacts(
            project=project,
            item=item,
            project_output_dir=artifact_dir.parents[1],
            accepted_records_json_path=boundary_json_path,
            tianjin_bbox=_tianjin_bbox(),
        )
    finally:
        module.build_boundary_record = original_build_boundary_record
        module.merge_boundary_record = original_merge_boundary_record

    assert status == "success"
    assert record is not None
    assert record["project_id"] == "fang-1110130709"
    assert record["source"] == "baidu_consumer_page"
    assert item["selected_source"] == "baidu"
    assert item["boundary_record_merged"] is True
    assert item["attempts"][-1]["note"] == "recovered-from-existing-artifact"
    assert merged_records[0]["project_id"] == "fang-1110130709"


def test_can_retry_with_next_query_only_for_non_boundary_ambiguity() -> None:
    module = _load_module()

    assert module.can_retry_with_next_query(
        {
            "classification": "ambiguous",
            "boundary_present": False,
            "note": "baidu-results-present-without-confident-match",
        }
    ) is True
    assert module.can_retry_with_next_query(
        {
            "classification": "ambiguous",
            "boundary_present": True,
            "note": "baidu-boundary-found-without-confident-match",
        }
    ) is False


def test_is_land_parcel_project_uses_sale_status() -> None:
    module = _load_module()

    assert module.is_land_parcel_project({"sale_status": "地块"}) is True
    assert module.is_land_parcel_project({"sale_status": "在售"}) is False


def test_try_accept_ambiguous_boundary_via_project_coordinate_accepts_sales_center_match(
    tmp_path: Path,
) -> None:
    module = _load_module()
    artifact_dir = tmp_path / "artifact"
    artifact_dir.mkdir(parents=True, exist_ok=True)

    original_build_boundary_record = module.build_boundary_record
    try:
        module.build_boundary_record = lambda project, source, query, path: {
            "project_id": project["project_id"],
            "geometry_gcj02": {
                "bbox": {
                    "min_lng": 117.24,
                    "max_lng": 117.25,
                    "min_lat": 39.10,
                    "max_lat": 39.11,
                }
            },
            "notes": [],
        }
        record = module.try_accept_ambiguous_boundary_via_project_coordinate(
            project={
                "project_id": "fang-1",
                "display_name": "龙湖·海河砚熙台",
                "longitude_gcj02": 117.2459,
                "latitude_gcj02": 39.1076,
            },
            source="baidu",
            query="龙湖·海河砚熙台",
            attempt={
                "classification": "ambiguous",
                "boundary_present": True,
                "matched_name": "龙湖海河砚熙台营销中心",
                "artifact_dir": str(artifact_dir),
            },
            tianjin_bbox=_tianjin_bbox(),
        )
    finally:
        module.build_boundary_record = original_build_boundary_record

    assert record is not None
    assert record["confidence"] == "medium"
    assert "accepted-via-project-coordinate-bbox" in record["notes"]


def test_validate_boundary_record_spatial_consistency_rejects_faraway_bbox() -> None:
    module = _load_module()

    is_valid, distance_m = module.validate_boundary_record_spatial_consistency(
        {
            "longitude_gcj02": 117.18293167162949,
            "latitude_gcj02": 39.166908405819164,
        },
        {
            "geometry_gcj02": {
                "bbox": {
                    "min_lng": 116.307136496,
                    "max_lng": 116.311617359,
                    "min_lat": 39.695663455,
                    "max_lat": 39.699070491,
                }
            }
        },
    )

    assert is_valid is False
    assert distance_m is not None
    assert distance_m > 90000


def test_validate_boundary_record_in_tianjin_bbox_rejects_outside_bbox() -> None:
    module = _load_module()

    assert module.validate_boundary_record_in_tianjin_bbox(
        {
            "geometry_gcj02": {
                "bbox": {
                    "min_lng": 116.30,
                    "max_lng": 116.31,
                    "min_lat": 39.69,
                    "max_lat": 39.70,
                }
            }
        },
        _tianjin_bbox(),
    ) is False


def test_process_project_allows_amap_fallback_after_baidu_retryable_ambiguity(tmp_path: Path) -> None:
    module = _load_module()
    project = {
        "project_id": "fang-2",
        "display_name": "测试项目",
        "sale_status": "在售",
    }
    item = {
        "project_id": "fang-2",
        "display_name": "测试项目",
        "query_candidates": ["测试项目", "测试项目二"],
        "attempts": [],
    }

    original_run_single_source_attempt = module.run_single_source_attempt
    original_build_boundary_record = module.build_boundary_record
    original_merge_boundary_record = module.merge_boundary_record
    merged_records = []
    calls: list[tuple[str, str]] = []
    try:
        def fake_run_single_source_attempt(*, project, query, source, project_output_dir, cdp_url):
            calls.append((source, query))
            if source == "baidu":
                return {
                    "source": source,
                    "query": query,
                    "classification": "ambiguous",
                    "boundary_present": False,
                    "note": "baidu-results-present-without-confident-match",
                }
            return {
                "source": source,
                "query": query,
                "classification": "success",
                "artifact_dir": "tmp/amap-artifact",
            }

        module.run_single_source_attempt = fake_run_single_source_attempt
        module.build_boundary_record = lambda project, source, query, artifact_dir: {
            "project_id": project["project_id"],
            "source": source,
            "query": query,
            "geometry_gcj02": {
                "bbox": {
                    "min_lng": 117.24,
                    "max_lng": 117.25,
                    "min_lat": 39.10,
                    "max_lat": 39.11,
                }
            },
        }
        module.merge_boundary_record = lambda boundary_json_path, record: merged_records.append(record)

        status, record = module.process_project(
            project=project,
            item=item,
            project_output_dir=tmp_path / "project",
            cdp_url="http://127.0.0.1:9222",
            accepted_records_json_path=tmp_path / "boundaries.json",
            tianjin_bbox=_tianjin_bbox(),
        )
    finally:
        module.run_single_source_attempt = original_run_single_source_attempt
        module.build_boundary_record = original_build_boundary_record
        module.merge_boundary_record = original_merge_boundary_record

    assert status == "success"
    assert record == {
        "project_id": "fang-2",
        "source": "amap",
        "query": "测试项目",
        "geometry_gcj02": {
            "bbox": {
                "min_lng": 117.24,
                "max_lng": 117.25,
                "min_lat": 39.10,
                "max_lat": 39.11,
            }
        },
    }
    assert calls == [("baidu", "测试项目"), ("amap", "测试项目")]
    assert item["selected_source"] == "amap"
    assert item["boundary_record_merged"] is True
    assert merged_records == [record]


def test_process_project_accepts_baidu_boundary_when_sales_center_bbox_contains_project(
    tmp_path: Path,
) -> None:
    module = _load_module()
    artifact_dir = tmp_path / "artifact"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    project = {
        "project_id": "fang-3",
        "display_name": "龙湖·海河砚熙台",
        "sale_status": "在售",
        "longitude_gcj02": 117.2459,
        "latitude_gcj02": 39.1076,
    }
    item = {
        "project_id": "fang-3",
        "display_name": "龙湖·海河砚熙台",
        "query_candidates": ["龙湖·海河砚熙台"],
        "attempts": [],
    }

    original_run_single_source_attempt = module.run_single_source_attempt
    original_build_boundary_record = module.build_boundary_record
    original_merge_boundary_record = module.merge_boundary_record
    merged_records = []
    try:
        module.run_single_source_attempt = lambda **kwargs: {
            "source": "baidu",
            "query": "龙湖·海河砚熙台",
            "classification": "ambiguous",
            "boundary_present": True,
            "matched_name": "龙湖海河砚熙台营销中心",
            "artifact_dir": str(artifact_dir),
        }
        module.build_boundary_record = lambda project, source, query, artifact_dir: {
            "project_id": project["project_id"],
            "geometry_gcj02": {
                "bbox": {
                    "min_lng": 117.24,
                    "max_lng": 117.25,
                    "min_lat": 39.10,
                    "max_lat": 39.11,
                }
            },
            "notes": [],
        }
        module.merge_boundary_record = lambda boundary_json_path, record: merged_records.append(record)

        status, record = module.process_project(
            project=project,
            item=item,
            project_output_dir=tmp_path / "project",
            cdp_url="http://127.0.0.1:9222",
            accepted_records_json_path=tmp_path / "boundaries.json",
            tianjin_bbox=_tianjin_bbox(),
        )
    finally:
        module.run_single_source_attempt = original_run_single_source_attempt
        module.build_boundary_record = original_build_boundary_record
        module.merge_boundary_record = original_merge_boundary_record

    assert status == "success"
    assert record is not None
    assert record["confidence"] == "medium"
    assert item["selected_source"] == "baidu"
    assert item["boundary_record_merged"] is True
    assert merged_records and merged_records[0]["project_id"] == "fang-3"


def test_process_project_retries_next_query_after_spatial_mismatch_success(tmp_path: Path) -> None:
    module = _load_module()
    project = {
        "project_id": "fang-6",
        "sale_status": "在售",
        "longitude_gcj02": 117.24,
        "latitude_gcj02": 39.10,
    }
    item = {
        "project_id": "fang-6",
        "display_name": "测试项目",
        "query_candidates": ["别名一", "别名二"],
        "attempts": [],
    }

    original_run_single_source_attempt = module.run_single_source_attempt
    original_build_boundary_record = module.build_boundary_record
    original_merge_boundary_record = module.merge_boundary_record
    calls: list[tuple[str, str]] = []
    merged_records = []
    try:
        def fake_run_single_source_attempt(*, project, query, source, project_output_dir, cdp_url):
            calls.append((source, query))
            if query == "别名一" and source == "baidu":
                return {
                    "source": source,
                    "query": query,
                    "classification": "success",
                    "artifact_dir": "tmp/bad-artifact",
                }
            if query == "别名一" and source == "amap":
                return {
                    "source": source,
                    "query": query,
                    "classification": "missing",
                    "boundary_present": False,
                    "note": None,
                }
            return {
                "source": source,
                "query": query,
                "classification": "success",
                "artifact_dir": "tmp/good-artifact",
            }

        def fake_build_boundary_record(project, source, query, artifact_dir):
            if "bad-artifact" in str(artifact_dir):
                return {
                    "project_id": project["project_id"],
                    "source": source,
                    "query": query,
                    "geometry_gcj02": {
                        "bbox": {
                            "min_lng": 116.30,
                            "max_lng": 116.31,
                            "min_lat": 39.69,
                            "max_lat": 39.70,
                        }
                    },
                }
            return {
                "project_id": project["project_id"],
                "source": source,
                "query": query,
                "geometry_gcj02": {
                    "bbox": {
                        "min_lng": 117.239,
                        "max_lng": 117.241,
                        "min_lat": 39.099,
                        "max_lat": 39.101,
                    }
                },
            }

        module.run_single_source_attempt = fake_run_single_source_attempt
        module.build_boundary_record = fake_build_boundary_record
        module.merge_boundary_record = lambda boundary_json_path, record: merged_records.append(record)

        status, record = module.process_project(
            project=project,
            item=item,
            project_output_dir=tmp_path / "project",
            cdp_url="http://127.0.0.1:9222",
            accepted_records_json_path=tmp_path / "boundaries.json",
            tianjin_bbox=_tianjin_bbox(),
        )
    finally:
        module.run_single_source_attempt = original_run_single_source_attempt
        module.build_boundary_record = original_build_boundary_record
        module.merge_boundary_record = original_merge_boundary_record

    assert status == "success"
    assert record == {
        "project_id": "fang-6",
        "source": "baidu",
        "query": "别名二",
        "geometry_gcj02": {
            "bbox": {
                "min_lng": 117.239,
                "max_lng": 117.241,
                "min_lat": 39.099,
                "max_lat": 39.101,
            }
        },
    }
    assert calls == [("baidu", "别名一"), ("amap", "别名一"), ("baidu", "别名二")]
    assert item["attempts"][0]["classification"] == "ambiguous"
    assert item["attempts"][0]["note"] == "rejected-outside-tianjin-bbox"
    assert merged_records == [record]


def test_mark_manual_review_sets_reason_and_disables_merge() -> None:
    module = _load_module()
    item = {
        "project_id": "fang-4",
        "selected_source": "baidu",
        "boundary_record_merged": True,
    }

    status, record = module.mark_manual_review(
        item,
        reason="unresolved-amap-ambiguity:测试项目",
    )

    assert status == "manual_review"
    assert record is None
    assert item["selected_source"] is None
    assert item["boundary_record_merged"] is False
    assert item["manual_review_reason"] == "unresolved-amap-ambiguity:测试项目"


def test_process_project_marks_manual_review_when_queries_exhausted_after_ambiguity(
    tmp_path: Path,
) -> None:
    module = _load_module()
    project = {
        "project_id": "fang-5",
        "display_name": "测试项目",
        "sale_status": "在售",
    }
    item = {
        "project_id": "fang-5",
        "display_name": "测试项目",
        "query_candidates": ["测试项目"],
        "attempts": [],
    }

    original_run_single_source_attempt = module.run_single_source_attempt
    try:
        def fake_run_single_source_attempt(*, project, query, source, project_output_dir, cdp_url):
            if source == "baidu":
                return {
                    "source": source,
                    "query": query,
                    "classification": "missing",
                    "boundary_present": False,
                    "note": None,
                }
            return {
                "source": source,
                "query": query,
                "classification": "ambiguous",
                "boundary_present": True,
                "matched_name": "测试片区",
                "artifact_dir": str(tmp_path / "artifact"),
                "note": "amap-boundary-found-without-confident-match",
            }

        module.run_single_source_attempt = fake_run_single_source_attempt

        status, record = module.process_project(
            project=project,
            item=item,
            project_output_dir=tmp_path / "project",
            cdp_url="http://127.0.0.1:9222",
            accepted_records_json_path=tmp_path / "boundaries.json",
            tianjin_bbox=_tianjin_bbox(),
        )
    finally:
        module.run_single_source_attempt = original_run_single_source_attempt

    assert status == "manual_review"
    assert record is None
    assert item["selected_source"] is None
    assert item["boundary_record_merged"] is False
    assert item["manual_review_reason"] == "unresolved-amap-ambiguity:测试项目"


def test_process_project_skips_when_alias_only_has_no_alias_candidates(tmp_path: Path) -> None:
    module = _load_module()
    project = {
        "project_id": "fang-7",
        "display_name": "测试项目",
        "sale_status": "在售",
    }
    item = {
        "project_id": "fang-7",
        "display_name": "测试项目",
        "query_candidates": [],
        "attempts": [],
    }

    status, record = module.process_project(
        project=project,
        item=item,
        project_output_dir=tmp_path / "project",
        cdp_url="http://127.0.0.1:9222",
        accepted_records_json_path=tmp_path / "alias-boundaries.json",
        tianjin_bbox=_tianjin_bbox(),
        query_mode=module.QUERY_MODE_ALIAS_ONLY,
    )

    assert status == "skipped_no_alias_query"
    assert record is None
    assert item["skip_reason"] == "no-alias-query-candidate"


def test_process_project_marks_manual_review_when_boundary_build_fails(tmp_path: Path) -> None:
    module = _load_module()
    project = {
        "project_id": "fang-8",
        "display_name": "南开·铂悦融御",
        "sale_status": "在售",
        "longitude_gcj02": 117.1619,
        "latitude_gcj02": 39.1242,
    }
    item = {
        "project_id": "fang-8",
        "display_name": "南开·铂悦融御",
        "query_candidates": ["铂悦融御"],
        "attempts": [],
    }

    original_run_single_source_attempt = module.run_single_source_attempt
    original_build_boundary_record = module.build_boundary_record
    try:
        def fake_run_single_source_attempt(*, project, query, source, project_output_dir, cdp_url):
            if source == "baidu":
                return {
                    "source": source,
                    "query": query,
                    "classification": "missing",
                    "boundary_present": False,
                    "note": None,
                }
            return {
                "source": source,
                "query": query,
                "classification": "success",
                "artifact_dir": "tmp/amap-artifact",
            }

        def fake_build_boundary_record(project, source, query, artifact_dir):
            raise ValueError(f"no usable {source} boundary points: {query}")

        module.run_single_source_attempt = fake_run_single_source_attempt
        module.build_boundary_record = fake_build_boundary_record

        status, record = module.process_project(
            project=project,
            item=item,
            project_output_dir=tmp_path / "project",
            cdp_url="http://127.0.0.1:9222",
            accepted_records_json_path=tmp_path / "alias-boundaries.json",
            tianjin_bbox=_tianjin_bbox(),
        )
    finally:
        module.run_single_source_attempt = original_run_single_source_attempt
        module.build_boundary_record = original_build_boundary_record

    assert status == "manual_review"
    assert record is None
    assert item["attempts"][-1]["classification"] == "ambiguous"
    assert item["attempts"][-1]["note"] == "rejected-boundary-build-failed"
    assert "no usable amap boundary points" in item["attempts"][-1]["boundary_build_error"]
