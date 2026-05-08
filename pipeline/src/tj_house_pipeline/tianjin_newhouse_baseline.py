from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import requests

from tj_house_pipeline.fang_crosswalk import _score_candidate
from tj_house_pipeline.fang_parsing import (
    derive_floorplan_candidate_urls,
    extract_newcode_from_fang_url,
    parse_fang_detail_html,
    parse_fang_yfyj_html,
)
from tj_house_pipeline.models import RequestBounds, RunConfig
from tj_house_pipeline.official_master_table import build_official_master_table
from tj_house_pipeline.runner import run_ingestion


DISTRICT_RE = re.compile(
    r"(和平区|河东区|河西区|南开区|河北区|红桥区|东丽区|西青区|津南区|北辰区|武清区|宝坻区|滨海新区|宁河区|静海区|蓟州区|保税区)"
)
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
YEAR_RE = re.compile(r"(20\d{2})")

try:
    from prcoords import bd_gcj as _prcoords_bd_gcj
    from prcoords import bd_wgs as _prcoords_bd_wgs
except ImportError:
    _VENDOR_PRCOORDS_ROOT = Path(__file__).resolve().parents[2] / ".vendor" / "prcoords"
    if _VENDOR_PRCOORDS_ROOT.exists():
        sys.path.insert(0, str(_VENDOR_PRCOORDS_ROOT))
        from prcoords import bd_gcj as _prcoords_bd_gcj
        from prcoords import bd_wgs as _prcoords_bd_wgs
    else:
        _prcoords_bd_gcj = None
        _prcoords_bd_wgs = None


@dataclass
class OfficialConfig:
    page_limit: int
    page_size: int
    delay_seconds: float
    list_filters: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ScopeConfig:
    label: str
    include_keywords: List[str]
    exclude_keywords: List[str]
    exclude_fang_statuses: List[str]


@dataclass
class FangListRunConfig:
    label: str
    start_urls: List[str]
    list_request_budget: int
    list_concurrent_requests: int
    list_download_delay_seconds: float


@dataclass
class FangConfig:
    enabled: bool
    collector: str
    docker_image: str
    repo_url: str
    start_urls: List[str]
    list_request_budget: int
    list_concurrent_requests: int
    list_download_delay_seconds: float
    detail_delay_seconds: float
    detail_timeout_seconds: float
    max_candidates_per_project: int
    merge_score_threshold: int
    review_score_threshold: int
    supplemental_runs: List[FangListRunConfig] = field(default_factory=list)


@dataclass
class BaselineBundleConfig:
    output_root: Path
    official: OfficialConfig
    scope: ScopeConfig
    fang: FangConfig


@dataclass
class FangHttpClient:
    delay_seconds: float
    timeout_seconds: float

    def __post_init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/122.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Cookie": _build_fang_otherid_cookie(),
            }
        )
        self._last_request_at = 0.0
        self.request_count = 0

    def get(self, url: str, *, headers: Dict[str, str] | None = None, binary: bool = False) -> requests.Response:
        self._sleep_if_needed()
        response = self._session.get(url, headers=headers or {}, timeout=self.timeout_seconds)
        self._last_request_at = time.monotonic()
        self.request_count += 1
        if not binary:
            response.encoding = response.encoding or "utf-8"
        return response

    def _sleep_if_needed(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if self.request_count > 0 and elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)


def build_tianjin_newhouse_baseline(config_path: str) -> Dict[str, Any]:
    config = load_baseline_bundle_config(config_path)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    (run_dir / "bundle_config.resolved.json").write_text(
        json.dumps(_config_to_jsonable(config), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    official_stage = _run_official_stage(config.official, run_dir=run_dir)
    official_master = _run_official_master_stage(
        listing_path=Path(official_stage["permit_listing_path"]),
        run_dir=run_dir,
        scope=config.scope,
    )
    scoped_projects = _load_json(official_master["scoped_projects_json"])

    fang_list_summary: Dict[str, Any] = {
        "enabled": config.fang.enabled,
        "request_count": 0,
        "sample_count_raw": 0,
        "sample_count_unique": 0,
        "sample_path": None,
        "summary_path": None,
    }
    fang_list_records: List[Dict[str, Any]] = []
    if config.fang.enabled:
        fang_list_summary, fang_list_records = _run_fang_list_stage(config.fang, run_dir=run_dir)

    enriched_rows, fang_enrichment_summary = _enrich_scoped_projects(
        scoped_projects=scoped_projects,
        fang_list_records=fang_list_records,
        fang_config=config.fang,
        scope=config.scope,
        run_dir=run_dir,
    )
    final_outputs = export_baseline_bundle(run_dir=run_dir, rows=enriched_rows)

    summary = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "scope_label": config.scope.label,
        "official_stage": official_stage,
        "official_master_stage": official_master,
        "fang_list_stage": fang_list_summary,
        "fang_enrichment_stage": fang_enrichment_summary,
        "final_outputs": final_outputs,
        "notes": [
            "Official 2025+ collection remains the authoritative project skeleton for this bundle.",
            "Fang enrichment runs in low-frequency mode and allows partial or blocked projects without aborting the full export.",
            "Floorplan images are preserved as local files when a validated layout image path can be downloaded.",
        ],
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def export_baseline_bundle(*, run_dir: Path, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    json_path = run_dir / "baseline_projects.json"
    csv_path = run_dir / "baseline_projects.csv"
    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_rows_csv(csv_path, rows)
    return {
        "baseline_projects_json": str(json_path),
        "baseline_projects_csv": str(csv_path),
        "project_count": len(rows),
    }


def load_baseline_bundle_config(path: str) -> BaselineBundleConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("baseline config root must be a JSON object")

    output_root = Path(raw.get("output_root", "artifacts/tianjin_newhouse_baseline"))
    if not output_root.is_absolute():
        output_root = (config_path.parent / output_root).resolve()

    official_raw = raw.get("official", {}) if isinstance(raw.get("official"), dict) else {}
    scope_raw = raw.get("scope", {}) if isinstance(raw.get("scope"), dict) else {}
    fang_raw = raw.get("fang", {}) if isinstance(raw.get("fang"), dict) else {}
    supplemental_runs_raw = fang_raw.get("supplemental_runs", [])
    supplemental_runs: List[FangListRunConfig] = []
    if isinstance(supplemental_runs_raw, list):
        for index, item in enumerate(supplemental_runs_raw, start=1):
            if not isinstance(item, dict):
                continue
            start_urls = [str(value).strip() for value in item.get("start_urls", []) if str(value).strip()]
            if not start_urls:
                continue
            label = str(item.get("label", f"supplemental_{index}")).strip() or f"supplemental_{index}"
            supplemental_runs.append(
                FangListRunConfig(
                    label=label,
                    start_urls=start_urls,
                    list_request_budget=max(
                        int(item.get("list_request_budget", item.get("list_page_limit", fang_raw.get("list_request_budget", fang_raw.get("list_page_limit", 260))))),
                        1,
                    ),
                    list_concurrent_requests=max(int(item.get("list_concurrent_requests", fang_raw.get("list_concurrent_requests", 1))), 1),
                    list_download_delay_seconds=max(
                        float(item.get("list_download_delay_seconds", fang_raw.get("list_download_delay_seconds", 2.0))),
                        0.0,
                    ),
                )
            )

    return BaselineBundleConfig(
        output_root=output_root,
        official=OfficialConfig(
            page_limit=max(int(official_raw.get("page_limit", 20)), 1),
            page_size=max(int(official_raw.get("page_size", 50)), 1),
            delay_seconds=max(float(official_raw.get("delay_seconds", 2.5)), 0.0),
            list_filters=dict(official_raw.get("list_filters", {})),
        ),
        scope=ScopeConfig(
            label=str(scope_raw.get("label", "天津市区新房基础库")).strip() or "天津市区新房基础库",
            include_keywords=[str(item).strip() for item in scope_raw.get("include_keywords", []) if str(item).strip()],
            exclude_keywords=[str(item).strip() for item in scope_raw.get("exclude_keywords", ["底商", "配建"]) if str(item).strip()],
            exclude_fang_statuses=[str(item).strip() for item in scope_raw.get("exclude_fang_statuses", ["售完"]) if str(item).strip()],
        ),
        fang=FangConfig(
            enabled=bool(fang_raw.get("enabled", True)),
            collector=str(fang_raw.get("collector", "house_spider")).strip() or "house_spider",
            docker_image=str(fang_raw.get("docker_image", "tj-house-house-spider:latest")),
            repo_url=str(fang_raw.get("repo_url", "https://github.com/zhouyanye/houseSpider.git")),
            start_urls=[str(item).strip() for item in fang_raw.get("start_urls", ["https://tj.newhouse.fang.com/house/s/"]) if str(item).strip()],
            list_request_budget=max(int(fang_raw.get("list_request_budget", fang_raw.get("list_page_limit", 260))), 1),
            list_concurrent_requests=max(int(fang_raw.get("list_concurrent_requests", 1)), 1),
            list_download_delay_seconds=max(float(fang_raw.get("list_download_delay_seconds", 2.0)), 0.0),
            detail_delay_seconds=max(float(fang_raw.get("detail_delay_seconds", 6.0)), 0.0),
            detail_timeout_seconds=max(float(fang_raw.get("detail_timeout_seconds", 25.0)), 1.0),
            max_candidates_per_project=max(int(fang_raw.get("max_candidates_per_project", 3)), 1),
            merge_score_threshold=int(fang_raw.get("merge_score_threshold", 70)),
            review_score_threshold=int(fang_raw.get("review_score_threshold", 50)),
            supplemental_runs=supplemental_runs,
        ),
    )


def _run_official_stage(config: OfficialConfig, *, run_dir: Path) -> Dict[str, Any]:
    stage_root = run_dir / "stages"
    summary = run_ingestion(
        RunConfig(
            source="encrypted_official",
            output_root=stage_root,
            request_bounds=RequestBounds(
                page_limit=config.page_limit,
                page_size=config.page_size,
                detail_limit=0,
                delay_seconds=config.delay_seconds,
            ),
            source_options={
                "list_filters": config.list_filters,
            },
        )
    )
    official_run_dir = stage_root / "encrypted_official" / summary.run_id
    permit_listing_path = official_run_dir / "normalized" / "permit_listing.jsonl"
    return {
        "run_id": summary.run_id,
        "run_dir": str(official_run_dir),
        "requests_made": summary.requests_made,
        "normalized_counts": summary.normalized_counts,
        "permit_listing_path": str(permit_listing_path),
        "raw_snapshot_count": len(summary.raw_snapshots),
    }


def _run_official_master_stage(*, listing_path: Path, run_dir: Path, scope: ScopeConfig) -> Dict[str, Any]:
    stage_dir = run_dir / "official_master_stage"
    stage_dir.mkdir(parents=True, exist_ok=True)

    config_payload = {
        "output_root": str((run_dir / "official_master").resolve()),
        "official_listing_paths": [str(listing_path.resolve())],
        "project_limit": 0,
        "usage_type_values": ["住宅"],
        "usage_match_mode": "exact",
        "exclude_keywords": scope.exclude_keywords,
        "dedupe_building_suffix": True,
    }
    config_path = stage_dir / "official_master.config.json"
    config_path.write_text(json.dumps(config_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = build_official_master_table(str(config_path))

    master_json = Path(summary["output_files"]["official_master_projects_json"])
    scoped_projects = _filter_projects_by_scope(_load_json(master_json), scope=scope)
    scope_dir = run_dir / "scope"
    scope_dir.mkdir(parents=True, exist_ok=True)
    scoped_json_path = scope_dir / "scoped_projects.json"
    scoped_csv_path = scope_dir / "scoped_projects.csv"
    scoped_json_path.write_text(json.dumps(scoped_projects, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_rows_csv(scoped_csv_path, scoped_projects)

    return {
        "summary_path": str((master_json.parent / "selection_summary.json")),
        "official_master_projects_json": str(master_json),
        "official_master_projects_csv": summary["output_files"]["official_master_projects_csv"],
        "selected_listing_records_jsonl": summary["output_files"]["selected_listing_records_jsonl"],
        "selected_listing_record_index_csv": summary["output_files"]["selected_listing_record_index_csv"],
        "official_project_count": int(summary["selected_project_count"]),
        "scoped_projects_json": str(scoped_json_path),
        "scoped_projects_csv": str(scoped_csv_path),
        "scoped_project_count": len(scoped_projects),
    }


def _filter_projects_by_scope(projects: List[Dict[str, Any]], *, scope: ScopeConfig) -> List[Dict[str, Any]]:
    rows = []
    for project in projects:
        haystack = " | ".join(
            [
                str(project.get("development_name") or ""),
                " | ".join(str(value) for value in project.get("official_project_names", [])),
                " | ".join(str(value) for value in project.get("addresses", [])),
            ]
        )
        if scope.include_keywords and not any(keyword in haystack for keyword in scope.include_keywords):
            continue
        if scope.exclude_keywords and any(keyword in haystack for keyword in scope.exclude_keywords):
            continue
        rows.append(project)
    return rows


def _run_fang_list_stage(config: FangConfig, *, run_dir: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    if config.collector == "house_spider":
        return _run_fang_list_stage_house_spider(config, run_dir=run_dir)
    return _run_fang_list_stage_shangdidaren(config, run_dir=run_dir)


def _run_fang_list_stage_house_spider(config: FangConfig, *, run_dir: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    repo_root = Path(__file__).resolve().parents[2]
    dockerfile = repo_root / "containers" / "house_spider" / "Dockerfile"
    stage_dir = run_dir / "fang_list_stage"
    stage_dir.mkdir(parents=True, exist_ok=True)
    build_log_path = stage_dir / "docker_build.log"

    with build_log_path.open("w", encoding="utf-8") as build_log:
        subprocess.run(
            [
                "docker",
                "build",
                "-t",
                config.docker_image,
                "-f",
                str(dockerfile),
                str(repo_root),
            ],
            check=True,
            stdout=build_log,
            stderr=subprocess.STDOUT,
            text=True,
        )

    run_results = [
        _run_house_spider_list_run(
            config=config,
            run_config=run_config,
            stage_dir=stage_dir,
        )
        for run_config in _fang_list_run_configs(config)
    ]
    return _combine_fang_list_stage_runs(
        stage_dir=stage_dir,
        config=config,
        build_log_path=build_log_path,
        run_results=run_results,
    )


def _run_fang_list_stage_shangdidaren(config: FangConfig, *, run_dir: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    repo_root = Path(__file__).resolve().parents[2]
    dockerfile = repo_root / "containers" / "shangdidaren_spider" / "Dockerfile"
    stage_dir = run_dir / "fang_list_stage"
    stage_dir.mkdir(parents=True, exist_ok=True)
    build_log_path = stage_dir / "docker_build.log"

    with build_log_path.open("w", encoding="utf-8") as build_log:
        subprocess.run(
            [
                "docker",
                "build",
                "-t",
                config.docker_image,
                "-f",
                str(dockerfile),
                str(repo_root),
            ],
            check=True,
            stdout=build_log,
            stderr=subprocess.STDOUT,
            text=True,
        )

    run_results = [
        _run_shangdidaren_list_run(
            config=config,
            run_config=run_config,
            stage_dir=stage_dir,
        )
        for run_config in _fang_list_run_configs(config)
    ]
    return _combine_fang_list_stage_runs(
        stage_dir=stage_dir,
        config=config,
        build_log_path=build_log_path,
        run_results=run_results,
    )


def _fang_list_run_configs(config: FangConfig) -> List[FangListRunConfig]:
    return [
        FangListRunConfig(
            label="primary",
            start_urls=config.start_urls,
            list_request_budget=config.list_request_budget,
            list_concurrent_requests=config.list_concurrent_requests,
            list_download_delay_seconds=config.list_download_delay_seconds,
        ),
        *config.supplemental_runs,
    ]


def _run_house_spider_list_run(
    *,
    config: FangConfig,
    run_config: FangListRunConfig,
    stage_dir: Path,
) -> Dict[str, Any]:
    run_stage_dir = stage_dir / _slugify(run_config.label)
    run_stage_dir.mkdir(parents=True, exist_ok=True)
    run_log_path = run_stage_dir / "docker_run.log"
    sample_path = run_stage_dir / "tj_new_house_sample.jsonl"
    summary_path = run_stage_dir / "fang_list_summary.json"

    with run_log_path.open("w", encoding="utf-8") as run_log:
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-e",
                "OUTPUT_DIR=/output",
                "-e",
                f"HOUSESPIDER_REPO_URL={config.repo_url}",
                "-e",
                f"CITY_START_URLS_JSON={json.dumps(run_config.start_urls, ensure_ascii=False)}",
                "-e",
                f"CLOSESPIDER_PAGECOUNT={run_config.list_request_budget}",
                "-e",
                f"CONCURRENT_REQUESTS={run_config.list_concurrent_requests}",
                "-e",
                f"DOWNLOAD_DELAY_SECONDS={run_config.list_download_delay_seconds}",
                "-v",
                f"{run_stage_dir.resolve()}:/output",
                config.docker_image,
                "/opt/collect_tj_fang_house_spider.py",
            ],
            check=True,
            stdout=run_log,
            stderr=subprocess.STDOUT,
            text=True,
        )

    raw_records = _load_jsonl(sample_path)
    summary_payload = _load_json(summary_path)
    return {
        "label": run_config.label,
        "raw_records": raw_records,
        "summary": {
            **summary_payload,
            "label": run_config.label,
            "sample_path": str(sample_path),
            "summary_path": str(summary_path),
            "docker_run_log": str(run_log_path),
        },
    }


def _run_shangdidaren_list_run(
    *,
    config: FangConfig,
    run_config: FangListRunConfig,
    stage_dir: Path,
) -> Dict[str, Any]:
    run_stage_dir = stage_dir / _slugify(run_config.label)
    run_stage_dir.mkdir(parents=True, exist_ok=True)
    run_log_path = run_stage_dir / "docker_run.log"
    sample_path = run_stage_dir / "tj_new_house_sample.jsonl"
    summary_path = run_stage_dir / "fang_list_summary.json"

    with run_log_path.open("w", encoding="utf-8") as run_log:
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-e",
                "OUTPUT_DIR=/output",
                "-e",
                f"SPIDER_REPO_URL={config.repo_url}",
                "-e",
                f"CITY_START_URLS_JSON={json.dumps(run_config.start_urls, ensure_ascii=False)}",
                "-e",
                f"CLOSESPIDER_PAGECOUNT={run_config.list_request_budget}",
                "-e",
                f"CONCURRENT_REQUESTS={run_config.list_concurrent_requests}",
                "-e",
                f"DOWNLOAD_DELAY_SECONDS={run_config.list_download_delay_seconds}",
                "-v",
                f"{run_stage_dir.resolve()}:/output",
                config.docker_image,
            ],
            check=True,
            stdout=run_log,
            stderr=subprocess.STDOUT,
            text=True,
        )

    raw_records = _load_jsonl(sample_path)
    summary_payload = _load_json(summary_path)
    return {
        "label": run_config.label,
        "raw_records": raw_records,
        "summary": {
            **summary_payload,
            "label": run_config.label,
            "sample_path": str(sample_path),
            "summary_path": str(summary_path),
            "docker_run_log": str(run_log_path),
        },
    }


def _combine_fang_list_stage_runs(
    *,
    stage_dir: Path,
    config: FangConfig,
    build_log_path: Path,
    run_results: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    combined_raw_path = stage_dir / "tj_new_house_sample.raw.jsonl"
    combined_sample_path = stage_dir / "tj_new_house_sample.jsonl"
    summary_path = stage_dir / "fang_list_summary.json"

    combined_raw_records: List[Dict[str, Any]] = []
    run_summaries: List[Dict[str, Any]] = []
    for result in run_results:
        combined_raw_records.extend(result.get("raw_records", []))
        run_summaries.append(result.get("summary", {}))

    _write_jsonl(combined_raw_path, combined_raw_records)
    deduped_records = _dedupe_fang_list_records(combined_raw_records)
    _write_jsonl(combined_sample_path, deduped_records)

    flattened_start_urls = _unique_preserve(
        start_url
        for run_summary in run_summaries
        for start_url in run_summary.get("start_urls", [])
    )
    summary_payload = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "collector": config.collector,
        "repo_url": config.repo_url,
        "start_urls": flattened_start_urls,
        "request_count": sum(int(run_summary.get("request_count", 0) or 0) for run_summary in run_summaries),
        "sample_count_raw": len(combined_raw_records),
        "sample_count_unique": len(deduped_records),
        "sample_path": "tj_new_house_sample.jsonl",
        "raw_sample_path": "tj_new_house_sample.raw.jsonl",
        "docker_build_log": str(build_log_path),
        "runs": run_summaries,
    }
    summary_path.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return (
        {
            **summary_payload,
            "summary_path": str(summary_path),
            "sample_path": str(combined_sample_path),
            "raw_sample_path": str(combined_raw_path),
        },
        deduped_records,
    )


def _enrich_scoped_projects(
    *,
    scoped_projects: List[Dict[str, Any]],
    fang_list_records: List[Dict[str, Any]],
    fang_config: FangConfig,
    scope: ScopeConfig,
    run_dir: Path,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if not fang_config.enabled:
        rows = [_build_official_only_row(project) for project in scoped_projects]
        return rows, {
            "enabled": False,
            "matched": 0,
            "review": 0,
            "unmatched": len(rows),
            "success": 0,
            "partial": 0,
            "blocked": 0,
            "request_count": 0,
        }

    raw_root = run_dir / "fang_raw"
    detail_root = raw_root / "detail_html"
    yfyj_root = raw_root / "yfyj"
    coords_root = raw_root / "coords"
    blocked_root = raw_root / "blocked"
    floorplan_root = run_dir / "floorplans"
    for path in [detail_root, yfyj_root, coords_root, blocked_root, floorplan_root]:
        path.mkdir(parents=True, exist_ok=True)

    client = FangHttpClient(
        delay_seconds=fang_config.detail_delay_seconds,
        timeout_seconds=fang_config.detail_timeout_seconds,
    )

    rows: List[Dict[str, Any]] = []
    enrichment_counts = {"success": 0, "partial": 0, "blocked": 0, "unmatched": 0}
    match_status_counts = {"matched": 0, "review": 0, "unmatched": 0}

    for project in scoped_projects:
        match = _match_project_to_fang_list(
            official_project=project,
            fang_list_records=fang_list_records,
            max_candidates=fang_config.max_candidates_per_project,
            merge_score_threshold=fang_config.merge_score_threshold,
            review_score_threshold=fang_config.review_score_threshold,
        )
        if match["match_status"] == "unmatched" or not match.get("top_candidate"):
            row = _build_official_only_row(project, match=match)
            rows.append(row)
            match_status_counts["unmatched"] += 1
            enrichment_counts["unmatched"] += 1
            continue

        candidate = match["top_candidate"]
        detail_outcome = _fetch_fang_detail_bundle(
            client=client,
            candidate=candidate,
            detail_root=detail_root,
            yfyj_root=yfyj_root,
            coords_root=coords_root,
            blocked_root=blocked_root,
            floorplan_root=floorplan_root,
        )
        row = _build_baseline_row(
            official_project=project,
            match=match,
            detail_outcome=detail_outcome,
        )
        rows.append(row)
        match_status_counts[match["match_status"]] += 1
        enrichment_counts[row["enrichment_status"]] += 1

    rows = [
        row
        for row in rows
        if not row.get("sale_status")
        or row.get("sale_status") not in scope.exclude_fang_statuses
    ]

    floorplan_manifest_path = run_dir / "floorplan_manifest.json"
    manifest_rows = []
    for row in rows:
        manifest_rows.extend(row.get("floorplan_manifest_entries", []))
    floorplan_manifest_path.write_text(json.dumps(manifest_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for row in rows:
        if row.get("floorplan_manifest_entries"):
            row["floorplan_manifest_path"] = str(floorplan_manifest_path)
        row.pop("floorplan_manifest_entries", None)

    return rows, {
        "enabled": True,
        "matched": match_status_counts["matched"],
        "review": match_status_counts["review"],
        "unmatched": match_status_counts["unmatched"],
        "success": enrichment_counts["success"],
        "partial": enrichment_counts["partial"],
        "blocked": enrichment_counts["blocked"],
        "request_count": client.request_count,
        "floorplan_manifest_path": str(floorplan_manifest_path),
    }


def _fetch_fang_detail_bundle(
    *,
    client: FangHttpClient,
    candidate: Dict[str, Any],
    detail_root: Path,
    yfyj_root: Path,
    coords_root: Path,
    blocked_root: Path,
    floorplan_root: Path,
) -> Dict[str, Any]:
    origin_url = str(candidate.get("origin_url") or "").split("#", 1)[0]
    newcode = str(candidate.get("newcode") or "")
    outcome: Dict[str, Any] = {
        "candidate": candidate,
        "detail": None,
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

    if not origin_url or not newcode:
        outcome["detail_status"] = "blocked"
        return outcome

    detail_response = client.get(origin_url, headers={"Referer": "https://tj.newhouse.fang.com/house/s/"})
    detail_path = detail_root / f"{newcode}.html"
    detail_path.write_text(detail_response.text, encoding="utf-8")
    outcome["detail_path"] = str(detail_path)
    if _is_verification_page(detail_response):
        (blocked_root / f"detail_{newcode}.html").write_text(detail_response.text, encoding="utf-8")
        outcome["detail_status"] = "blocked"
    else:
        outcome["detail"] = parse_fang_detail_html(detail_response.text, detail_url=origin_url)
        outcome["detail_status"] = "success"

    yfyj_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/house/ajax/yfyjshow.htm"
    yfyj_response = client.get(
        yfyj_url,
        headers={
            "Referer": origin_url,
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "text/html, */*; q=0.01",
        },
    )
    yfyj_path = yfyj_root / f"{newcode}.html"
    yfyj_path.write_text(yfyj_response.text, encoding="utf-8")
    outcome["yfyj_path"] = str(yfyj_path)
    if _is_verification_page(yfyj_response):
        (blocked_root / f"yfyj_{newcode}.html").write_text(yfyj_response.text, encoding="utf-8")
        outcome["yfyj_status"] = "blocked"
    else:
        outcome["yfyj_items"] = parse_fang_yfyj_html(yfyj_response.text, base_url=origin_url)
        outcome["yfyj_status"] = "success" if outcome["yfyj_items"] else "empty"

    coords_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/house/ajax/fixtiousPhoneGet/?newcode={newcode}"
    coords_response = client.get(
        coords_url,
        headers={
            "Referer": origin_url,
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json, text/javascript, */*; q=0.01",
        },
    )
    coords_path = coords_root / f"{newcode}.json"
    try:
        coords_payload = coords_response.json()
        coords_path.write_text(json.dumps(coords_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        outcome["coords_payload"] = coords_payload
        outcome["coords_status"] = "success" if isinstance(coords_payload.get("data"), dict) else "empty"
    except ValueError:
        coords_path = coords_root / f"{newcode}.html"
        coords_path.write_text(coords_response.text, encoding="utf-8")
        outcome["coords_status"] = "blocked" if _is_verification_text(coords_response.text) else "non_json"
    outcome["coords_path"] = str(coords_path)

    if outcome.get("detail"):
        project_floorplan_dir = floorplan_root / _slugify(candidate.get("title") or newcode)
        project_floorplan_dir.mkdir(parents=True, exist_ok=True)
        for index, layout in enumerate(outcome["detail"]["layouts"], start=1):
            saved = _download_floorplan_for_layout(
                client=client,
                layout=layout,
                project_dir=project_floorplan_dir,
                referer=origin_url,
                newcode=newcode,
                index=index,
            )
            if saved:
                outcome["floorplan_manifest_entries"].append(saved)

    return outcome


def _download_floorplan_for_layout(
    *,
    client: FangHttpClient,
    layout: Dict[str, Any],
    project_dir: Path,
    referer: str,
    newcode: str,
    index: int,
) -> Dict[str, Any] | None:
    for candidate_url in derive_floorplan_candidate_urls(layout.get("thumbnail_url")):
        response = client.get(candidate_url, headers={"Referer": referer, "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"}, binary=True)
        content_type = response.headers.get("content-type", "")
        if "image" not in content_type.lower():
            continue
        extension = _extension_from_content_type(content_type) or Path(urllib.parse.urlparse(candidate_url).path).suffix or ".jpg"
        filename = f"{index:02d}_{_slugify(layout.get('layout_name') or newcode)}{extension}"
        file_path = project_dir / filename
        file_path.write_bytes(response.content)
        return {
            "newcode": newcode,
            "layout_name": layout.get("layout_name"),
            "layout_structure": layout.get("layout_structure"),
            "layout_area_text": layout.get("layout_area_text"),
            "thumbnail_url": layout.get("thumbnail_url"),
            "source_url": candidate_url,
            "saved_path": str(file_path),
        }
    return None


def _build_baseline_row(
    *,
    official_project: Dict[str, Any],
    match: Dict[str, Any],
    detail_outcome: Dict[str, Any],
) -> Dict[str, Any]:
    candidate = detail_outcome["candidate"]
    detail = detail_outcome.get("detail") or {}
    yfyj_items = detail_outcome.get("yfyj_items", [])
    coords_data = detail_outcome.get("coords_payload", {}).get("data") if isinstance(detail_outcome.get("coords_payload"), dict) else None
    coords = coords_data if isinstance(coords_data, dict) else {}

    official_name = _clean_text(official_project.get("development_name"))
    official_addresses = _as_clean_list(official_project.get("addresses"))
    official_developers = _as_clean_list(official_project.get("developer_names"))
    official_project_names = _as_clean_list(official_project.get("official_project_names"))
    official_permit_numbers = _as_clean_list(official_project.get("permit_numbers"))
    official_usage_types = _as_clean_list(official_project.get("usage_types"))

    direct_price_text = _first_non_empty(detail.get("price_text"), candidate.get("price"))
    list_house_types, list_area_min, list_area_max = _parse_house_info(candidate.get("house_info"))
    candidate_bedroom = _clean_text(candidate.get("bedroom"))
    candidate_min_area = _to_optional_float(candidate.get("min_area"))
    candidate_max_area = _to_optional_float(candidate.get("max_area"))
    if not list_house_types:
        list_house_types = candidate_bedroom
    if list_area_min is None:
        list_area_min = candidate_min_area
    if list_area_max is None:
        list_area_max = candidate_max_area
    layout_structures = _unique_preserve([_clean_text(item.get("layout_structure")) for item in detail.get("layouts", [])])
    layout_names = _unique_preserve([_clean_text(item.get("layout_name")) for item in detail.get("layouts", [])])
    layout_areas = [item.get("layout_area_sqm") for item in detail.get("layouts", []) if item.get("layout_area_sqm") is not None]
    yfyj_prices = [item.get("unit_price_yuan_per_sqm") for item in yfyj_items if item.get("unit_price_yuan_per_sqm") is not None]
    yfyj_areas = [item.get("area_sqm") for item in yfyj_items if item.get("area_sqm") is not None]

    price_unit = _parse_unit_price(direct_price_text)
    price_total_min, price_total_max = _parse_total_price_range_wan(direct_price_text)
    if price_unit is None:
        price_unit = _to_optional_float(candidate.get("price"))
    if price_unit is None and yfyj_prices:
        price_unit = min(yfyj_prices)
    if (price_total_min is None or price_total_max is None) and yfyj_prices and yfyj_areas:
        estimated_totals = [
            round((price * area) / 10000.0, 2)
            for price, area in zip(yfyj_prices, yfyj_areas)
            if price is not None and area is not None
        ]
        if estimated_totals:
            price_total_min = min(estimated_totals)
            price_total_max = max(estimated_totals)

    bd_lon = _to_optional_float(coords.get("baidu_coord_x"))
    bd_lat = _to_optional_float(coords.get("baidu_coord_y"))
    gcj_lon, gcj_lat = _bd09_to_gcj02(bd_lon, bd_lat) if bd_lon is not None and bd_lat is not None else (None, None)
    wgs_lon, wgs_lat = _bd09_to_wgs84(bd_lon, bd_lat) if bd_lon is not None and bd_lat is not None else (None, None)

    finish_date = _first_non_empty(
        detail.get("finish_date"),
        _extract_finish_date(coords.get("LivinDate")),
    )
    area_min = _choose_min(list_area_min, min(layout_areas) if layout_areas else None, min(yfyj_areas) if yfyj_areas else None)
    area_max = _choose_max(list_area_max, max(layout_areas) if layout_areas else None, max(yfyj_areas) if yfyj_areas else None)

    floorplan_entries = detail_outcome.get("floorplan_manifest_entries", [])
    floorplan_count = len(floorplan_entries)
    detail_success = detail_outcome.get("detail_status") == "success"
    coords_success = detail_outcome.get("coords_status") == "success" and bd_lon is not None and bd_lat is not None
    yfyj_success = detail_outcome.get("yfyj_status") == "success"
    blocked = all(
        status == "blocked"
        for status in [detail_outcome.get("detail_status"), detail_outcome.get("yfyj_status"), detail_outcome.get("coords_status")]
        if status not in {None, "missing"}
    )
    enrichment_status = "partial"
    if blocked:
        enrichment_status = "blocked"
    elif detail_success and coords_success and (floorplan_count > 0 or yfyj_success):
        enrichment_status = "success"

    address = _first_non_empty(
        detail.get("address"),
        _clean_text(coords.get("EsfAddress")) or _clean_text(coords.get("Address")),
        candidate.get("address"),
        official_addresses[0] if official_addresses else None,
    )
    district = _normalize_district_label(
        _first_non_empty(
            detail.get("district"),
            _clean_text(coords.get("District")),
            candidate.get("region"),
            _extract_district(address),
            _extract_district(" | ".join(official_addresses)),
        )
    )
    marketing_name = _clean_text(candidate.get("title"))
    if marketing_name == official_name:
        marketing_name = None
    display_name = marketing_name or official_name

    project_id = hashlib.sha1(
        str(official_project.get("sample_bjh") or f"{official_name}|{address}").encode("utf-8")
    ).hexdigest()[:16]

    return {
        "project_id": project_id,
        "display_name": display_name,
        "development_name": official_name,
        "marketing_name": marketing_name,
        "district": district,
        "address": address,
        "official_project_names": official_project_names,
        "official_permit_numbers": official_permit_numbers,
        "official_latest_issue_date": _clean_text(official_project.get("latest_issue_date")),
        "official_permit_count": _to_optional_int(official_project.get("permit_count")),
        "official_sale_area_total": _to_optional_float(official_project.get("sale_area_total")),
        "official_developer_names": official_developers,
        "official_usage_types": official_usage_types,
        "official_sample_bjh": _clean_text(official_project.get("sample_bjh")),
        "sale_status": _clean_text(_first_non_empty(detail.get("sale_status"), candidate.get("status"))),
        "developer_name": _first_non_empty(
            detail.get("developer"),
            _clean_text(coords.get("developerAll")),
            official_developers[0] if official_developers else None,
        ),
        "property_type_text": _first_non_empty(
            detail.get("property_type"),
            _clean_text(coords.get("operastion")),
            " | ".join(official_usage_types) if official_usage_types else None,
        ),
        "house_type_text": " | ".join(layout_structures) if layout_structures else list_house_types,
        "area_min_sqm": area_min,
        "area_max_sqm": area_max,
        "price_unit_yuan_per_sqm": price_unit,
        "price_unit_text": direct_price_text,
        "price_total_min_wan": price_total_min,
        "price_total_max_wan": price_total_max,
        "finish_date": finish_date,
        "finish_year": _extract_year(finish_date),
        "build_category": _clean_text(detail.get("build_category")) or _clean_text(coords.get("buildCategory")),
        "decoration_status": _clean_text(detail.get("decoration_status")) or _clean_text(coords.get("FixStatus")),
        "fang_match_status": match.get("match_status"),
        "fang_match_score": match.get("top_score"),
        "fang_match_reasons": match.get("top_reasons"),
        **_top_candidate_snapshot_fields(candidate),
        "fang_url": candidate.get("origin_url"),
        "fang_house_id": candidate.get("newcode"),
        "fang_candidate_name": candidate.get("title"),
        "fang_candidate_sub_title": candidate.get("sub_title"),
        "fang_list_price_text": candidate.get("price"),
        "fang_list_position": candidate.get("position"),
        "yfyj_item_count": len(yfyj_items),
        "layout_count": len(detail.get("layouts", [])),
        "layout_names": layout_names,
        "layout_structures": layout_structures,
        "floorplan_image_count": floorplan_count,
        "floorplan_manifest_entries": floorplan_entries,
        "source_baidu_longitude": bd_lon,
        "source_baidu_latitude": bd_lat,
        "longitude_gcj02": round(gcj_lon, 6) if gcj_lon is not None else None,
        "latitude_gcj02": round(gcj_lat, 6) if gcj_lat is not None else None,
        "longitude_wgs84": round(wgs_lon, 6) if wgs_lon is not None else None,
        "latitude_wgs84": round(wgs_lat, 6) if wgs_lat is not None else None,
        "enrichment_status": enrichment_status,
        "detail_status": detail_outcome.get("detail_status"),
        "yfyj_status": detail_outcome.get("yfyj_status"),
        "coords_status": detail_outcome.get("coords_status"),
        "detail_path": detail_outcome.get("detail_path"),
        "yfyj_path": detail_outcome.get("yfyj_path"),
        "coords_path": detail_outcome.get("coords_path"),
    }


def _build_official_only_row(project: Dict[str, Any], *, match: Dict[str, Any] | None = None) -> Dict[str, Any]:
    official_name = _clean_text(project.get("development_name"))
    addresses = _as_clean_list(project.get("addresses"))
    developers = _as_clean_list(project.get("developer_names"))
    usage_types = _as_clean_list(project.get("usage_types"))
    project_id = hashlib.sha1(str(project.get("sample_bjh") or official_name).encode("utf-8")).hexdigest()[:16]
    address = addresses[0] if addresses else None
    top_candidate = (match or {}).get("top_candidate") if isinstance(match, dict) else None
    return {
        "project_id": project_id,
        "display_name": official_name,
        "development_name": official_name,
        "marketing_name": None,
        "district": _normalize_district_label(_extract_district(address)),
        "address": address,
        "official_project_names": _as_clean_list(project.get("official_project_names")),
        "official_permit_numbers": _as_clean_list(project.get("permit_numbers")),
        "official_latest_issue_date": _clean_text(project.get("latest_issue_date")),
        "official_permit_count": _to_optional_int(project.get("permit_count")),
        "official_sale_area_total": _to_optional_float(project.get("sale_area_total")),
        "official_developer_names": developers,
        "official_usage_types": usage_types,
        "official_sample_bjh": _clean_text(project.get("sample_bjh")),
        "sale_status": None,
        "developer_name": developers[0] if developers else None,
        "property_type_text": " | ".join(usage_types) if usage_types else None,
        "house_type_text": None,
        "area_min_sqm": None,
        "area_max_sqm": None,
        "price_unit_yuan_per_sqm": None,
        "price_unit_text": None,
        "price_total_min_wan": None,
        "price_total_max_wan": None,
        "finish_date": None,
        "finish_year": None,
        "build_category": None,
        "decoration_status": None,
        "fang_match_status": (match or {}).get("match_status", "unmatched"),
        "fang_match_score": (match or {}).get("top_score", 0),
        "fang_match_reasons": (match or {}).get("top_reasons", []),
        **_top_candidate_snapshot_fields(top_candidate),
        "fang_url": None,
        "fang_house_id": None,
        "fang_candidate_name": None,
        "fang_candidate_sub_title": None,
        "fang_list_price_text": None,
        "fang_list_position": None,
        "yfyj_item_count": 0,
        "layout_count": 0,
        "layout_names": [],
        "layout_structures": [],
        "floorplan_image_count": 0,
        "floorplan_manifest_entries": [],
        "source_baidu_longitude": None,
        "source_baidu_latitude": None,
        "longitude_gcj02": None,
        "latitude_gcj02": None,
        "longitude_wgs84": None,
        "latitude_wgs84": None,
        "enrichment_status": "unmatched",
        "detail_status": None,
        "yfyj_status": None,
        "coords_status": None,
        "detail_path": None,
        "yfyj_path": None,
        "coords_path": None,
    }


def _top_candidate_snapshot_fields(candidate: Dict[str, Any] | None) -> Dict[str, Any]:
    candidate = candidate or {}
    return {
        "fang_top_candidate_name": _clean_text(candidate.get("title")),
        "fang_top_candidate_sub_title": _clean_text(candidate.get("sub_title")),
        "fang_top_candidate_region": _normalize_district_label(_clean_text(candidate.get("region"))),
        "fang_top_candidate_address": _clean_text(candidate.get("address")),
        "fang_top_candidate_developer": _clean_text(candidate.get("developer")),
        "fang_top_candidate_origin_url": _clean_text(candidate.get("origin_url")),
        "fang_top_candidate_newcode": _clean_text(candidate.get("newcode")),
    }


def _match_project_to_fang_list(
    *,
    official_project: Dict[str, Any],
    fang_list_records: List[Dict[str, Any]],
    max_candidates: int,
    merge_score_threshold: int,
    review_score_threshold: int,
) -> Dict[str, Any]:
    candidates = []
    for record in fang_list_records:
        transformed = _transform_fang_list_record(record)
        score, reasons = _score_candidate(official=official_project, fang=transformed)
        if score <= 0:
            continue
        candidates.append(
            {
                "score": score,
                "reasons": reasons,
                **transformed,
                "origin_url": transformed.get("origin_url") or record.get("origin_url"),
                "position": transformed.get("position") or record.get("position"),
                "price": transformed.get("price") or record.get("price"),
                "house_info": record.get("house_info"),
                "raw_record": record,
            }
        )
    candidates.sort(key=lambda item: item["score"], reverse=True)
    candidates = candidates[:max_candidates]
    top = candidates[0] if candidates else None
    top_score = int(top["score"]) if top else 0
    if top is None or top_score < review_score_threshold:
        match_status = "unmatched"
    elif top_score >= merge_score_threshold:
        match_status = "matched"
    else:
        match_status = "review"
    return {
        "match_status": match_status,
        "top_candidate": top,
        "top_score": top_score,
        "top_reasons": top.get("reasons", []) if top else [],
        "candidates": candidates,
    }


def _transform_fang_list_record(record: Dict[str, Any]) -> Dict[str, Any]:
    if record.get("title") or record.get("house_id"):
        house_id = record.get("house_id")
        origin_url = _clean_text(record.get("origin_url"))
        if not origin_url and house_id not in (None, ""):
            origin_url = f"https://tj.newhouse.fang.com/loupan/{house_id}.htm"
        return {
            "title": _clean_text(record.get("title")) or _clean_text(record.get("name")),
            "sub_title": _clean_text(record.get("sub_title")),
            "region": _normalize_district_label(_extract_district(record.get("region")) or _clean_text(record.get("region"))),
            "address": _clean_text(record.get("address")),
            "price": _clean_text(record.get("price")),
            "status": _clean_text(record.get("status")) or _clean_text(record.get("onsale")),
            "developer": _clean_text(record.get("developer")),
            "property_type": _clean_text(record.get("property_type")),
            "finish_date": _clean_text(record.get("finish_date")),
            "bedroom": _clean_text(record.get("bedroom")),
            "min_area": _to_optional_float(record.get("min_area")),
            "max_area": _to_optional_float(record.get("max_area")),
            "baidu_longitude": _to_optional_float(record.get("baidu_longitude")),
            "baidu_latitude": _to_optional_float(record.get("baidu_latitude")),
            "tags": list(record.get("tags")) if isinstance(record.get("tags"), list) else _split_special(record.get("tags")),
            "house_id": str(house_id).strip() if house_id not in (None, "") else extract_newcode_from_fang_url(origin_url),
            "newcode": str(house_id).strip() if house_id not in (None, "") else extract_newcode_from_fang_url(origin_url),
            "origin_url": origin_url,
            "position": _clean_text(record.get("address")),
        }
    region, address = _split_position(record.get("position"))
    house_types, area_min, area_max = _parse_house_info(record.get("house_info"))
    return {
        "title": _clean_text(record.get("name")),
        "sub_title": None,
        "region": region,
        "address": address,
        "price": _clean_text(record.get("price")),
        "status": _clean_text(record.get("onsale")),
        "developer": None,
        "property_type": None,
        "finish_date": None,
        "bedroom": house_types,
        "min_area": area_min,
        "max_area": area_max,
        "baidu_longitude": None,
        "baidu_latitude": None,
        "tags": _split_special(record.get("special")),
        "house_id": extract_newcode_from_fang_url(record.get("origin_url")),
        "newcode": extract_newcode_from_fang_url(record.get("origin_url")),
    }


def _split_position(value: Any) -> Tuple[str | None, str | None]:
    text = _clean_text(value)
    if not text:
        return None, None
    text = re.sub(r"^\[[^\]]+\]", "", text).strip()
    district = _extract_district(text)
    address = text
    if district:
        address = address.replace(district, "", 1).strip()
        district_core = district.replace("区", "")
        if address.startswith(district_core):
            address = address[len(district_core):].strip()
    return _normalize_district_label(district), address or text


def _parse_house_info(value: Any) -> Tuple[str | None, float | None, float | None]:
    text = _clean_text(value)
    if not text:
        return None, None, None
    parts = re.split(r"[—-]", text, maxsplit=1)
    house_types = _clean_text(parts[0]) if parts else None
    numbers = [float(item) for item in NUMBER_RE.findall(parts[1] if len(parts) > 1 else "")]
    if not numbers:
        return house_types, None, None
    if len(numbers) == 1:
        return house_types, numbers[0], numbers[0]
    return house_types, min(numbers), max(numbers)


def _split_special(value: Any) -> List[str]:
    text = _clean_text(value)
    if not text:
        return []
    return [token for token in text.split() if token]


def _dedupe_fang_list_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    deduped: List[Dict[str, Any]] = []
    seen = set()
    for record in records:
        key = (
            str(record.get("house_id") or extract_newcode_from_fang_url(record.get("origin_url")) or "").strip(),
            _clean_text(record.get("title") or record.get("name")) or "",
            _clean_text(record.get("sub_title")) or "",
            _clean_text(record.get("address") or record.get("position")) or "",
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(record)
    return deduped


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            payload = json.loads(line)
            if isinstance(payload, dict):
                rows.append(payload)
    return rows


def _write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False))
            handle.write("\n")


def _load_json(path: Path | str) -> List[Dict[str, Any]] | Dict[str, Any]:
    resolved = Path(path)
    return json.loads(resolved.read_text(encoding="utf-8"))


def _write_rows_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    fieldnames = sorted({key for row in rows for key in row.keys()})
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _csv_value(row.get(key)) for key in fieldnames})


def _csv_value(value: Any) -> Any:
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return value


def _first_non_empty(*values: Any) -> Any:
    for value in values:
        cleaned = _clean_text(value)
        if cleaned:
            return cleaned
    return None


def _as_clean_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [item for item in (_clean_text(item) for item in value) if item]


def _clean_text(value: Any) -> str | None:
    text = str(value or "").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def _normalize_district_label(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    if text.endswith("区") or text.endswith("新区"):
        return text
    return text + "区"


def _extract_district(text: Any) -> str | None:
    match = DISTRICT_RE.search(str(text or ""))
    return match.group(1) if match else None


def _parse_unit_price(value: Any) -> float | None:
    text = _clean_text(value)
    if not text:
        return None
    if "元/㎡" in text or "元/平方米" in text:
        return _parse_first_number(text)
    return None


def _parse_total_price_range_wan(value: Any) -> Tuple[float | None, float | None]:
    text = _clean_text(value)
    if not text or "万元/套" not in text:
        return None, None
    numbers = [float(item) for item in NUMBER_RE.findall(text)]
    if not numbers:
        return None, None
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    return min(numbers), max(numbers)


def _parse_first_number(value: Any) -> float | None:
    match = NUMBER_RE.search(str(value or ""))
    return float(match.group(0)) if match else None


def _extract_year(value: Any) -> int | None:
    match = YEAR_RE.search(str(value or ""))
    return int(match.group(1)) if match else None


def _extract_finish_date(value: Any) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    match = re.search(r"(20\d{2}-\d{2}-\d{2})", text)
    return match.group(1) if match else text


def _to_optional_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_optional_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _choose_min(*values: float | None) -> float | None:
    numbers = [value for value in values if value is not None]
    return min(numbers) if numbers else None


def _choose_max(*values: float | None) -> float | None:
    numbers = [value for value in values if value is not None]
    return max(numbers) if numbers else None


def _unique_preserve(values: Iterable[str | None]) -> List[str]:
    seen = set()
    output: List[str] = []
    for value in values:
        cleaned = _clean_text(value)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            output.append(cleaned)
    return output


def _slugify(value: Any) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", str(value or "").strip(), flags=re.UNICODE)
    text = re.sub(r"_+", "_", text).strip("_")
    return text[:80] or "item"


def _extension_from_content_type(content_type: str) -> str | None:
    lowered = content_type.lower()
    if "jpeg" in lowered or "jpg" in lowered:
        return ".jpg"
    if "png" in lowered:
        return ".png"
    if "webp" in lowered:
        return ".webp"
    return None


def _build_fang_otherid_cookie() -> str:
    current_hour = datetime.now().strftime("%Y%m%d%H")
    md5_value = hashlib.md5(f"ETFio#dr{current_hour}lzkrZlt".encode("utf-8")).hexdigest()
    return f"otherid={urllib.parse.quote(md5_value)}"


def _is_verification_text(text: str) -> bool:
    normalized = str(text or "")
    return "check.3g.fang.com/check.html" in normalized or "请完成下列验证后继续" in normalized


def _is_verification_page(response: requests.Response) -> bool:
    return "check.3g.fang.com/check.html" in response.url or _is_verification_text(response.text)


def _config_to_jsonable(config: BaselineBundleConfig) -> Dict[str, Any]:
    return {
        "output_root": str(config.output_root),
        "official": {
            "page_limit": config.official.page_limit,
            "page_size": config.official.page_size,
            "delay_seconds": config.official.delay_seconds,
            "list_filters": config.official.list_filters,
        },
        "scope": {
            "label": config.scope.label,
            "include_keywords": config.scope.include_keywords,
            "exclude_keywords": config.scope.exclude_keywords,
            "exclude_fang_statuses": config.scope.exclude_fang_statuses,
        },
        "fang": {
            "enabled": config.fang.enabled,
            "collector": config.fang.collector,
            "docker_image": config.fang.docker_image,
            "repo_url": config.fang.repo_url,
            "start_urls": config.fang.start_urls,
            "list_request_budget": config.fang.list_request_budget,
            "list_concurrent_requests": config.fang.list_concurrent_requests,
            "list_download_delay_seconds": config.fang.list_download_delay_seconds,
            "detail_delay_seconds": config.fang.detail_delay_seconds,
            "detail_timeout_seconds": config.fang.detail_timeout_seconds,
            "max_candidates_per_project": config.fang.max_candidates_per_project,
            "merge_score_threshold": config.fang.merge_score_threshold,
            "review_score_threshold": config.fang.review_score_threshold,
            "supplemental_runs": [
                {
                    "label": run.label,
                    "start_urls": run.start_urls,
                    "list_request_budget": run.list_request_budget,
                    "list_concurrent_requests": run.list_concurrent_requests,
                    "list_download_delay_seconds": run.list_download_delay_seconds,
                }
                for run in config.fang.supplemental_runs
            ],
        },
    }


def _bd09_to_gcj02(longitude: float, latitude: float) -> Tuple[float, float]:
    if _prcoords_bd_gcj is None:
        raise RuntimeError("PRCoords is required for BD-09 -> GCJ-02 conversion")
    point = _prcoords_bd_gcj((latitude, longitude))
    return point.lon, point.lat


def _bd09_to_wgs84(longitude: float, latitude: float) -> Tuple[float, float]:
    if _prcoords_bd_wgs is None:
        raise RuntimeError("PRCoords is required for BD-09 -> WGS-84 conversion")
    point = _prcoords_bd_wgs((latitude, longitude))
    return point.lon, point.lat
