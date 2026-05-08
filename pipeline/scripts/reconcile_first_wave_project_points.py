#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECTS_PATH = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "tianjin-first-wave-fang-projects.json"
)
DEFAULT_OUTPUT_ROOT = REPO_ROOT / "pipeline" / "artifacts" / "project_point_reconciliation"
DEFAULT_JSAPI_PROBE_SCRIPT_PATH = (
    REPO_ROOT / "pipeline" / "scripts" / "amap_place_search_jsapi_probe.mjs"
)
AMAP_JSAPI_KEY_ENV = "VITE_AMAP_KEY"
AMAP_SECURITY_JS_CODE_ENV = "VITE_AMAP_SECURITY_JS_CODE"
DEFAULT_CITY = "120000"
DEFAULT_QUERY_DELAY_SECONDS = 0.8
DEFAULT_SMALL_DRIFT_METERS = 40.0
DEFAULT_REVIEW_DRIFT_METERS = 120.0
DEFAULT_MAX_CANDIDATES_PER_QUERY = 5
SALES_CENTER_PATTERNS = (
    r"营销体验中心",
    r"营销中心",
    r"接待中心",
    r"售楼处",
    r"展示中心",
    r"城市展厅",
    r"展厅",
)
AUXILIARY_POI_PATTERNS = (
    r"配建",
    r"停车场",
    r"出入口",
    r"菜市场",
    r"快递",
    r"驿站",
    r"超市",
    r"营销中心",
    r"展示中心",
    r"体验中心",
)
HAN_VARIANT_TRANSLATION = str.maketrans({
    "蘭": "兰",
    "雲": "云",
    "峯": "峰",
    "錦": "锦",
    "龍": "龙",
    "悅": "悦",
    "華": "华",
    "璽": "玺",
    "國": "国",
    "潤": "润",
    "灣": "湾",
    "滙": "汇",
    "臺": "台",
    "園": "园",
    "廣": "广",
    "萬": "万",
    "東": "东",
    "號": "号",
    "門": "门",
    "鈺": "钰",
})
MANUAL_QUERY_ALIAS_OVERRIDES: dict[str, list[str]] = {}
X_PI = math.pi * 3000.0 / 180.0
EE = 0.00669342162296594323
A = 6378245.0


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_id_now() -> str:
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    lowered = value.translate(HAN_VARIANT_TRANSLATION).casefold()
    return re.sub(r"[\s·•．・\-—_()（）\[\]【】,.，、:：/\\\\]", "", lowered)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def split_aliases(raw_value: Any) -> list[str]:
    if not isinstance(raw_value, str):
        return []
    return [alias.strip() for alias in re.split(r"[,，;；\n]+", raw_value) if alias.strip()]


def build_query_plan(project: dict[str, Any]) -> dict[str, list[str]]:
    seen: set[str] = set()
    alias_queries: list[str] = []
    fallback_queries: list[str] = []
    project_id = project.get("project_id")
    if isinstance(project_id, str):
        for raw_alias in MANUAL_QUERY_ALIAS_OVERRIDES.get(project_id, []):
            normalized = normalize_text(raw_alias)
            if normalized and normalized not in seen:
                seen.add(normalized)
                alias_queries.append(raw_alias.strip())

    for raw_alias in split_aliases(project.get("fang_alias")):
        normalized = normalize_text(raw_alias)
        if normalized and normalized not in seen:
            seen.add(normalized)
            alias_queries.append(raw_alias)

    for key in ("marketing_name", "display_name", "development_name"):
        raw_value = project.get(key)
        if not isinstance(raw_value, str):
            continue
        value = raw_value.strip()
        normalized = normalize_text(value)
        if normalized and normalized not in seen:
            seen.add(normalized)
            fallback_queries.append(value)

    return {
        "alias_queries": alias_queries,
        "fallback_queries": fallback_queries,
    }


def _out_of_china(lng: float, lat: float) -> bool:
    return not (73.66 < lng < 135.05 and 3.86 < lat < 53.55)


def _transform_lat(lng: float, lat: float) -> float:
    value = (
        -100.0
        + 2.0 * lng
        + 3.0 * lat
        + 0.2 * lat * lat
        + 0.1 * lng * lat
        + 0.2 * math.sqrt(abs(lng))
    )
    value += (
        (20.0 * math.sin(6.0 * lng * math.pi) + 20.0 * math.sin(2.0 * lng * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (20.0 * math.sin(lat * math.pi) + 40.0 * math.sin(lat / 3.0 * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (160.0 * math.sin(lat / 12.0 * math.pi) + 320 * math.sin(lat * math.pi / 30.0))
        * 2.0
        / 3.0
    )
    return value


def _transform_lng(lng: float, lat: float) -> float:
    value = (
        300.0
        + lng
        + 2.0 * lat
        + 0.1 * lng * lng
        + 0.1 * lng * lat
        + 0.1 * math.sqrt(abs(lng))
    )
    value += (
        (20.0 * math.sin(6.0 * lng * math.pi) + 20.0 * math.sin(2.0 * lng * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (20.0 * math.sin(lng * math.pi) + 40.0 * math.sin(lng / 3.0 * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (150.0 * math.sin(lng / 12.0 * math.pi) + 300.0 * math.sin(lng / 30.0 * math.pi))
        * 2.0
        / 3.0
    )
    return value


def gcj02_to_wgs84(lng: float, lat: float) -> tuple[float, float]:
    if _out_of_china(lng, lat):
        return lng, lat
    delta_lat = _transform_lat(lng - 105.0, lat - 35.0)
    delta_lng = _transform_lng(lng - 105.0, lat - 35.0)
    rad_lat = lat / 180.0 * math.pi
    magic = math.sin(rad_lat)
    magic = 1 - EE * magic * magic
    sqrt_magic = math.sqrt(magic)
    delta_lat = (delta_lat * 180.0) / ((A * (1 - EE)) / (magic * sqrt_magic) * math.pi)
    delta_lng = (delta_lng * 180.0) / (A / sqrt_magic * math.cos(rad_lat) * math.pi)
    mg_lat = lat + delta_lat
    mg_lng = lng + delta_lng
    return lng * 2 - mg_lng, lat * 2 - mg_lat


def haversine_distance_m(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    radius_m = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lng = math.radians(lng2 - lng1)
    haversine = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lng / 2.0) ** 2
    )
    return 2.0 * radius_m * math.asin(math.sqrt(haversine))


def extract_gcj02_location(raw_value: Any) -> tuple[float, float] | None:
    if not isinstance(raw_value, str) or "," not in raw_value:
        return None
    raw_lng, raw_lat = raw_value.split(",", 1)
    try:
        return float(raw_lng), float(raw_lat)
    except ValueError:
        return None


def project_gcj02_coordinate(project: dict[str, Any]) -> tuple[float, float] | None:
    lng = project.get("longitude_gcj02")
    lat = project.get("latitude_gcj02")
    if not isinstance(lng, (int, float)) or not isinstance(lat, (int, float)):
        return None
    return float(lng), float(lat)


def looks_like_sales_center(*values: str | None) -> bool:
    text = " ".join(value.strip() for value in values if isinstance(value, str) and value.strip())
    if not text:
        return False
    return any(re.search(pattern, text) for pattern in SALES_CENTER_PATTERNS)


def looks_like_auxiliary_poi(*values: str | None) -> bool:
    text = " ".join(value.strip() for value in values if isinstance(value, str) and value.strip())
    if not text:
        return False
    return any(re.search(pattern, text) for pattern in AUXILIARY_POI_PATTERNS)


def is_residential_candidate(category_text: str | None) -> bool:
    if not isinstance(category_text, str):
        return False
    return "住宅小区" in category_text or "住宅区" in category_text


def build_candidate_record(
    *,
    project: dict[str, Any],
    query: str,
    source_api: str,
    raw_item: dict[str, Any],
    current_gcj02: tuple[float, float] | None,
    small_drift_meters: float,
    review_drift_meters: float,
) -> dict[str, Any] | None:
    location = extract_gcj02_location(raw_item.get("location"))
    if location is None:
        return None
    lng_gcj02, lat_gcj02 = location
    lng_wgs84, lat_wgs84 = gcj02_to_wgs84(lng_gcj02, lat_gcj02)

    title = raw_item.get("name") or raw_item.get("disp_name")
    category_text = raw_item.get("type") or raw_item.get("typecode") or raw_item.get("tag")
    district_text = " ".join(
        part.strip()
        for part in (
            raw_item.get("pname"),
            raw_item.get("cityname"),
            raw_item.get("adname"),
            raw_item.get("district"),
        )
        if isinstance(part, str) and part.strip()
    )
    address = raw_item.get("address")
    is_sales_center = looks_like_sales_center(title, category_text, address, district_text)
    is_auxiliary_poi = looks_like_auxiliary_poi(title, category_text, address)
    normalized_query = normalize_text(query)
    normalized_title = normalize_text(title)
    drift_distance_meters = None
    if current_gcj02 is not None:
        drift_distance_meters = round(
            haversine_distance_m(
                current_gcj02[0],
                current_gcj02[1],
                lng_gcj02,
                lat_gcj02,
            ),
            3,
        )

    if is_sales_center:
        classification = "review_sales_center"
    elif drift_distance_meters is None:
        classification = "review_missing_current_point"
    elif drift_distance_meters <= small_drift_meters:
        classification = "keep_current_small_drift"
    elif drift_distance_meters <= review_drift_meters:
        classification = "review_medium_drift"
    else:
        classification = "review_large_drift"

    return {
        "project_id": project.get("project_id"),
        "display_name": project.get("display_name"),
        "district": project.get("district"),
        "query_source": source_api,
        "query": query,
        "source_api": source_api,
        "amap_id": raw_item.get("id"),
        "title": title,
        "category_text": category_text,
        "address": address,
        "district_text": district_text or None,
        "longitude_gcj02": lng_gcj02,
        "latitude_gcj02": lat_gcj02,
        "longitude_wgs84": lng_wgs84,
        "latitude_wgs84": lat_wgs84,
        "drift_distance_meters": drift_distance_meters,
        "classification": classification,
        "is_sales_center": is_sales_center,
        "is_auxiliary_poi": is_auxiliary_poi,
        "is_residential_candidate": is_residential_candidate(category_text),
        "query_matches_title": bool(normalized_query and normalized_query in normalized_title),
        "raw_item": raw_item,
    }


class AmapJsApiProbeClient:
    def __init__(
        self,
        *,
        key: str,
        security_js_code: str,
        probe_script_path: Path,
    ) -> None:
        self._key = key
        self._security_js_code = security_js_code
        self._probe_script_path = probe_script_path

    def search_place_text(
        self,
        *,
        queries: list[str],
        city: str,
        max_results: int,
    ) -> list[dict[str, Any]]:
        command = [
            "node",
            str(self._probe_script_path),
            "--key",
            self._key,
            "--security-js-code",
            self._security_js_code,
            "--city",
            city,
            "--page-size",
            str(max_results),
        ]
        for query in queries:
            command.extend(["--query", query])

        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip() or "unknown jsapi probe failure"
            raise RuntimeError(f"AMap JSAPI probe failed: {detail}")
        payload = json.loads(completed.stdout)
        if not isinstance(payload, list):
            raise ValueError("unexpected AMap JSAPI probe payload type")
        return payload

def collect_project_candidates(
    *,
    project: dict[str, Any],
    client: AmapJsApiProbeClient,
    city: str,
    query_delay_seconds: float,
    max_candidates_per_query: int,
    small_drift_meters: float,
    review_drift_meters: float,
) -> dict[str, Any]:
    query_plan = build_query_plan(project)
    alias_queries = query_plan["alias_queries"]
    fallback_queries = query_plan["fallback_queries"]
    current_gcj02 = project_gcj02_coordinate(project)
    attempts: list[dict[str, Any]] = []
    alias_candidate_records: list[dict[str, Any]] = []
    fallback_candidate_records: list[dict[str, Any]] = []

    def _collect_for_queries(
        *,
        queries: list[str],
        query_source: str,
        bucket: list[dict[str, Any]],
    ) -> None:
        if not queries:
            return
        query_results = client.search_place_text(
            queries=queries,
            city=city,
            max_results=max_candidates_per_query,
        )
        for query_result in query_results:
            query = query_result.get("query")
            if not isinstance(query, str) or not query.strip():
                continue
            text_pois = query_result.get("pois") if isinstance(query_result.get("pois"), list) else []
            attempts.append(
                {
                    "query": query,
                    "query_source": query_source,
                    "place_text_count": len(text_pois),
                    "place_text_payload": query_result,
                }
            )

            for raw_item in text_pois[:max_candidates_per_query]:
                if not isinstance(raw_item, dict):
                    continue
                candidate = build_candidate_record(
                    project=project,
                    query=query,
                    source_api=query_source,
                    raw_item=raw_item,
                    current_gcj02=current_gcj02,
                    small_drift_meters=small_drift_meters,
                    review_drift_meters=review_drift_meters,
                )
                if candidate is None:
                    continue
                candidate_key = (
                    candidate.get("query_source"),
                    candidate.get("amap_id"),
                    candidate.get("longitude_gcj02"),
                    candidate.get("latitude_gcj02"),
                )
                if any(
                    (
                        existing.get("query_source"),
                        existing.get("amap_id"),
                        existing.get("longitude_gcj02"),
                        existing.get("latitude_gcj02"),
                    )
                    == candidate_key
                    for existing in bucket
                ):
                    continue
                bucket.append(candidate)

    _collect_for_queries(
        queries=alias_queries,
        query_source="alias",
        bucket=alias_candidate_records,
    )
    if not alias_candidate_records:
        _collect_for_queries(
            queries=fallback_queries,
            query_source="fallback",
            bucket=fallback_candidate_records,
        )

    candidate_records = alias_candidate_records if alias_candidate_records else fallback_candidate_records

    if query_delay_seconds > 0:
        time.sleep(query_delay_seconds)

    candidate_records.sort(
        key=lambda item: (
            0 if item["classification"] == "keep_current_small_drift" else 1,
            0 if item.get("is_residential_candidate") else 1,
            1 if item.get("is_auxiliary_poi") else 0,
            1 if item.get("is_sales_center") else 0,
            0 if item.get("query_matches_title") else 1,
            item["drift_distance_meters"] if item["drift_distance_meters"] is not None else 999999.0,
            item.get("query") or "",
            item.get("title") or "",
        )
    )

    keep_count = sum(
        1 for candidate in candidate_records if candidate["classification"] == "keep_current_small_drift"
    )
    review_candidates = [
        candidate for candidate in candidate_records if candidate["classification"] != "keep_current_small_drift"
    ]
    if keep_count > 0:
        project_status = "consistent"
        recommended_action = "keep_current_point"
    elif review_candidates:
        project_status = "review_required"
        recommended_action = "manual_review"
    else:
        project_status = "missing"
        recommended_action = "no_amap_candidates"

    best_candidate = candidate_records[0] if candidate_records else None
    return {
        "project_id": project.get("project_id"),
        "display_name": project.get("display_name"),
        "district": project.get("district"),
        "current_point": {
            "longitude_gcj02": current_gcj02[0],
            "latitude_gcj02": current_gcj02[1],
        }
        if current_gcj02 is not None
        else None,
        "alias_queries": alias_queries,
        "fallback_queries": fallback_queries,
        "effective_query_source": "alias" if alias_candidate_records else "fallback",
        "attempts": attempts,
        "candidates": candidate_records,
        "alias_candidates": alias_candidate_records,
        "fallback_candidates": fallback_candidate_records,
        "project_status": project_status,
        "recommended_action": recommended_action,
        "best_candidate": best_candidate,
    }


def build_review_entry(result: dict[str, Any]) -> dict[str, Any]:
    best_candidate = result.get("best_candidate")
    return {
        "project_id": result.get("project_id"),
        "display_name": result.get("display_name"),
        "district": result.get("district"),
        "project_status": result.get("project_status"),
        "recommended_action": result.get("recommended_action"),
        "current_point": result.get("current_point"),
        "alias_queries": result.get("alias_queries"),
        "fallback_queries": result.get("fallback_queries"),
        "effective_query_source": result.get("effective_query_source"),
        "best_candidate": {
            "query": best_candidate.get("query"),
            "query_source": best_candidate.get("query_source"),
            "title": best_candidate.get("title"),
            "category_text": best_candidate.get("category_text"),
            "address": best_candidate.get("address"),
            "longitude_gcj02": best_candidate.get("longitude_gcj02"),
            "latitude_gcj02": best_candidate.get("latitude_gcj02"),
            "drift_distance_meters": best_candidate.get("drift_distance_meters"),
            "classification": best_candidate.get("classification"),
        }
        if isinstance(best_candidate, dict)
        else None,
        "candidate_count": len(result.get("candidates") or []),
    }


def build_review_markdown(results: list[dict[str, Any]]) -> str:
    lines = [
        "# First-wave project point reconciliation review",
        "",
        "| 项目 | 区域 | 状态 | Query | 候选标题 | 分类/简介 | 地址 | 漂移(m) | 建议 |",
        "| --- | --- | --- | --- | --- | --- | --- | ---: | --- |",
    ]
    for result in results:
        best_candidate = result.get("best_candidate") or {}
        lines.append(
            "| {project} | {district} | {status} | {query} | {title} | {category} | {address} | {drift} | {action} |".format(
                project=(result.get("display_name") or "").replace("|", "/"),
                district=(result.get("district") or "").replace("|", "/"),
                status=(result.get("project_status") or "").replace("|", "/"),
                query=(best_candidate.get("query") or "").replace("|", "/"),
                title=(best_candidate.get("title") or "").replace("|", "/"),
                category=(best_candidate.get("category_text") or "").replace("|", "/"),
                address=(best_candidate.get("address") or "").replace("|", "/"),
                drift=best_candidate.get("drift_distance_meters")
                if best_candidate.get("drift_distance_meters") is not None
                else "",
                action=(result.get("recommended_action") or "").replace("|", "/"),
            )
        )
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reconcile first-wave Fang project points against AMap JSAPI PlaceSearch results.",
    )
    parser.add_argument("--projects-path", default=str(DEFAULT_PROJECTS_PATH))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--probe-script-path", default=str(DEFAULT_JSAPI_PROBE_SCRIPT_PATH))
    parser.add_argument("--city", default=DEFAULT_CITY)
    parser.add_argument(
        "--amap-key",
        default=os.environ.get(AMAP_JSAPI_KEY_ENV, ""),
        help=f"AMAP JSAPI key, or set {AMAP_JSAPI_KEY_ENV}",
    )
    parser.add_argument(
        "--amap-security-js-code",
        default=os.environ.get(AMAP_SECURITY_JS_CODE_ENV, ""),
        help=f"AMAP securityJsCode, or set {AMAP_SECURITY_JS_CODE_ENV}",
    )
    parser.add_argument("--query-delay-seconds", type=float, default=DEFAULT_QUERY_DELAY_SECONDS)
    parser.add_argument("--small-drift-meters", type=float, default=DEFAULT_SMALL_DRIFT_METERS)
    parser.add_argument("--review-drift-meters", type=float, default=DEFAULT_REVIEW_DRIFT_METERS)
    parser.add_argument(
        "--max-candidates-per-query",
        type=int,
        default=DEFAULT_MAX_CANDIDATES_PER_QUERY,
    )
    parser.add_argument(
        "--project-id",
        action="append",
        default=[],
        help="Repeat to reconcile only specific project ids.",
    )
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.amap_key:
        raise SystemExit(
            f"missing AMap JSAPI key; pass --amap-key or set {AMAP_JSAPI_KEY_ENV}"
        )
    if not args.amap_security_js_code:
        raise SystemExit(
            "missing AMap securityJsCode; pass --amap-security-js-code "
            f"or set {AMAP_SECURITY_JS_CODE_ENV}"
        )

    projects_path = Path(args.projects_path).expanduser().resolve()
    output_root = Path(args.output_root).expanduser().resolve()
    probe_script_path = Path(args.probe_script_path).expanduser().resolve()
    projects = load_json(projects_path)
    if not isinstance(projects, list):
        raise SystemExit("projects dataset must be a JSON list")

    selected_project_ids = {project_id.strip() for project_id in args.project_id if project_id.strip()}
    filtered_projects = [
        project
        for project in projects
        if isinstance(project, dict)
        and (not selected_project_ids or project.get("project_id") in selected_project_ids)
    ]
    if args.limit > 0:
        filtered_projects = filtered_projects[: args.limit]

    run_dir = output_root / run_id_now()
    run_dir.mkdir(parents=True, exist_ok=True)
    client = AmapJsApiProbeClient(
        key=args.amap_key,
        security_js_code=args.amap_security_js_code,
        probe_script_path=probe_script_path,
    )
    results: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    for index, project in enumerate(filtered_projects, start=1):
        project_id = project.get("project_id")
        display_name = project.get("display_name")
        print(f"[{index}/{len(filtered_projects)}] {project_id} {display_name}")
        try:
            result = collect_project_candidates(
                project=project,
                client=client,
                city=args.city,
                query_delay_seconds=args.query_delay_seconds,
                max_candidates_per_query=args.max_candidates_per_query,
                small_drift_meters=args.small_drift_meters,
                review_drift_meters=args.review_drift_meters,
            )
            results.append(result)
        except Exception as error:  # noqa: BLE001
            failures.append(
                {
                    "project_id": project_id,
                    "display_name": display_name,
                    "error": str(error),
                }
            )

    review_entries = [build_review_entry(result) for result in results]
    write_json(
        run_dir / "config.resolved.json",
        {
            "generated_at": iso_now(),
            "projects_path": str(projects_path),
            "probe_script_path": str(probe_script_path),
            "city": args.city,
            "query_delay_seconds": args.query_delay_seconds,
            "small_drift_meters": args.small_drift_meters,
            "review_drift_meters": args.review_drift_meters,
            "max_candidates_per_query": args.max_candidates_per_query,
            "project_ids": sorted(selected_project_ids),
            "limit": args.limit,
        },
    )
    write_json(
        run_dir / "manifest.json",
        {
            "generated_at": iso_now(),
            "input_project_count": len(filtered_projects),
            "result_count": len(results),
            "failure_count": len(failures),
            "review_required_count": sum(
                1 for result in results if result.get("project_status") == "review_required"
            ),
            "consistent_count": sum(
                1 for result in results if result.get("project_status") == "consistent"
            ),
            "missing_count": sum(1 for result in results if result.get("project_status") == "missing"),
        },
    )
    write_json(run_dir / "results.json", results)
    write_json(run_dir / "review_summary.json", review_entries)
    write_json(run_dir / "failures.json", failures)
    (run_dir / "review_summary.md").write_text(
        build_review_markdown(review_entries),
        encoding="utf-8",
    )
    print(json.dumps({"run_dir": str(run_dir), "results": len(results), "failures": len(failures)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
