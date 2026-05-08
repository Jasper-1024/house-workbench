#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DEFAULT_DB_PATH = REPO_ROOT / "tj-house-runtime" / "state" / "sqlite" / "visualization.db"
DEFAULT_OUTPUT_ROOT = (
    REPO_ROOT / "pipeline" / "artifacts" / "tmp_live_runs" / "baidu-building-point-refresh"
)
DEFAULT_CDP_URL = "http://127.0.0.1:9222"
DEFAULT_QUERY_DELAY_MS = 1000
DEFAULT_MAX_DISTANCE_METERS = 1000.0

HAN_VARIANT_TRANSLATION = str.maketrans(
    {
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
        "體": "体",
    }
)

MCBAND = [12890594.86, 8362377.87, 5591021.0, 3481989.83, 1678043.12, 0.0]
MC2LL = [
    [
        1.410526172116255e-08,
        8.98305509648872e-06,
        -1.9939833816331,
        200.9824383106796,
        -187.2403703815547,
        91.6087516669843,
        -23.38765649603339,
        2.57121317296198,
        -0.03801003308653,
        17337981.2,
    ],
    [
        -7.435856389565537e-09,
        8.983055097726239e-06,
        -0.78625201886289,
        96.32687599759846,
        -1.85204757529826,
        -59.36935905485877,
        47.40033549296737,
        -16.50741931063887,
        2.28786674699375,
        10260144.86,
    ],
    [
        -3.030883460898826e-08,
        8.98305509983578e-06,
        0.30071316287616,
        59.74293618442277,
        7.357984074871,
        -25.38371002664745,
        13.45380521110908,
        -3.29883767235584,
        0.32710905363475,
        6856817.37,
    ],
    [
        -1.981981304930552e-08,
        8.983055099779535e-06,
        0.03278182852591,
        40.31678527705744,
        0.65659298677277,
        -4.44255534477492,
        0.85341911805263,
        0.12923347998204,
        -0.04625736007561,
        4482777.06,
    ],
    [
        3.09191371068437e-09,
        8.983055096812155e-06,
        6.995724062e-05,
        23.10934304144901,
        -2.3663490511e-04,
        -0.6321817810242,
        -0.00663494467273,
        0.03430082397953,
        -0.00466043876332,
        2555164.4,
    ],
    [
        2.890871144776878e-09,
        8.983055095805407e-06,
        -3.068298e-08,
        7.47137025468032,
        -3.53937994e-06,
        -0.02145144861037,
        -1.234426596e-05,
        1.0322952773e-04,
        -3.23890364e-06,
        826088.5,
    ],
]
X_PI = math.pi * 3000.0 / 180.0


@dataclass(frozen=True)
class ProjectRecord:
    project_id: str
    display_name: str
    marketing_name: str | None
    development_name: str | None
    fang_alias: str | None


@dataclass
class BuildingGroup:
    project_id: str
    project_display_name: str
    project_aliases: list[str]
    building_name: str
    building_number: str | None
    dongid: str | None
    sort_order: int
    building_ids: list[str]
    query_variants: list[str]
    has_complete_point: bool


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Probe Baidu Map building-level points for the current sales+notes pilot projects "
            "through CDP, then write matched GCJ-02 points back into SQLite."
        )
    )
    parser.add_argument("--project", action="append", dest="projects")
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--cdp-url", default=DEFAULT_CDP_URL)
    parser.add_argument("--query-delay-ms", type=int, default=DEFAULT_QUERY_DELAY_MS)
    parser.add_argument("--timeout-ms", type=int, default=120000)
    parser.add_argument("--max-distance-meters", type=float, default=DEFAULT_MAX_DISTANCE_METERS)
    parser.add_argument("--include-existing-points", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args(argv)


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    lowered = value.translate(HAN_VARIANT_TRANSLATION).casefold()
    return re.sub(r"[\s·•．・\-—_()（）\[\]【】,.，、:：/#＃/\\|｜]", "", lowered)


def _project_query_text(value: str | None) -> str | None:
    text = _normalize_string(value)
    if text is None:
        return None
    text = text.translate(HAN_VARIANT_TRANSLATION)
    text = re.sub(r"[·•．・|｜]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def _split_aliases(raw_value: str | None) -> list[str]:
    if raw_value is None:
        return []
    return [part.strip() for part in re.split(r"[、,，;；\n]+", raw_value) if part.strip()]


def _extract_building_number(value: str | None) -> str | None:
    if not value:
        return None
    translated = value.translate(HAN_VARIANT_TRANSLATION)
    matched = re.search(r"(\d{1,3})\s*(?:#|＃|号楼|号|栋|幢)", translated)
    if not matched:
        return None
    return str(int(matched.group(1)))


def _build_project_aliases(project: ProjectRecord) -> list[str]:
    seen: set[str] = set()
    aliases: list[str] = []
    for raw_value in (
        project.display_name,
        project.marketing_name,
        project.development_name,
        *_split_aliases(project.fang_alias),
    ):
        query_text = _project_query_text(raw_value)
        if query_text is None:
            continue
        normalized = _normalize_text(query_text)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        aliases.append(query_text)
    return aliases


def _build_query_variants(project_aliases: list[str], building_name: str) -> list[str]:
    seen: set[str] = set()
    query_variants: list[str] = []
    building_number = _extract_building_number(building_name)
    raw_building_name = _normalize_string(building_name)
    raw_building_name_query = raw_building_name.translate(HAN_VARIANT_TRANSLATION) if raw_building_name else None

    def add_query(raw_value: str | None) -> None:
        if raw_value is None:
            return
        query = re.sub(r"\s+", " ", raw_value).strip()
        if not query:
            return
        normalized = _normalize_text(query)
        if not normalized or normalized in seen:
            return
        seen.add(normalized)
        query_variants.append(query)

    for project_alias in project_aliases:
        if building_number is not None:
            add_query(f"{project_alias} {building_number}号楼")
            add_query(f"{project_alias} {building_number}栋")
            add_query(f"{project_alias} {building_number}#")
        if raw_building_name_query is not None:
            add_query(raw_building_name_query)
            if "#" in raw_building_name_query or "＃" in raw_building_name_query:
                add_query(
                    re.sub(r"[#＃]", "号楼", raw_building_name_query)
                )
    return query_variants


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _run_id_now() -> str:
    return _utc_now().strftime("%Y%m%dT%H%M%SZ")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _load_target_projects(connection: sqlite3.Connection, requested_projects: list[str] | None) -> list[ProjectRecord]:
    cursor = connection.cursor()
    rows = cursor.execute(
        """
        SELECT
            p.project_id,
            p.display_name,
            p.marketing_name,
            p.development_name,
            p.fang_alias
        FROM project AS p
        WHERE EXISTS (
            SELECT 1
            FROM project_building_sales_run AS r
            WHERE r.project_id = p.project_id
        )
          AND EXISTS (
            SELECT 1
            FROM project_floorplan AS f
            JOIN project_floorplan_note AS n
              ON n.floorplan_id = f.floorplan_id
            WHERE f.project_id = p.project_id
        )
        ORDER BY p.display_name, p.project_id
        """
    ).fetchall()

    projects = [
        ProjectRecord(
            project_id=row[0],
            display_name=row[1],
            marketing_name=row[2],
            development_name=row[3],
            fang_alias=row[4],
        )
        for row in rows
    ]
    if not requested_projects:
        return projects

    normalized_queries = {_normalize_text(value) for value in requested_projects if value.strip()}
    resolved: list[ProjectRecord] = []
    for project in projects:
        candidates = {
            _normalize_text(project.project_id),
            _normalize_text(project.display_name),
            _normalize_text(project.marketing_name),
            _normalize_text(project.development_name),
        }
        for alias in _split_aliases(project.fang_alias):
            candidates.add(_normalize_text(alias))
        if normalized_queries & candidates:
            resolved.append(project)
    return resolved


def _load_building_groups(
    connection: sqlite3.Connection,
    project: ProjectRecord,
) -> list[BuildingGroup]:
    cursor = connection.cursor()
    rows = cursor.execute(
        """
        SELECT
            building_id,
            building_name,
            dongid,
            sort_order,
            point_longitude_gcj02,
            point_latitude_gcj02
        FROM project_building
        WHERE project_id = ?
        ORDER BY sort_order, building_name, building_id
        """,
        (project.project_id,),
    ).fetchall()

    grouped: dict[tuple[str, str], BuildingGroup] = {}
    project_aliases = _build_project_aliases(project)
    for building_id, building_name_raw, dongid, sort_order, point_lng, point_lat in rows:
        building_name = _normalize_string(building_name_raw)
        if building_name is None:
            continue
        key = (dongid or "", _normalize_text(building_name))
        row_has_point = point_lng is not None and point_lat is not None
        if key not in grouped:
            grouped[key] = BuildingGroup(
                project_id=project.project_id,
                project_display_name=project.display_name,
                project_aliases=project_aliases,
                building_name=building_name,
                building_number=_extract_building_number(building_name),
                dongid=_normalize_string(dongid),
                sort_order=int(sort_order or 0),
                building_ids=[building_id],
                query_variants=_build_query_variants(project_aliases, building_name),
                has_complete_point=row_has_point,
            )
        else:
            grouped[key].building_ids.append(building_id)
            grouped[key].has_complete_point = grouped[key].has_complete_point and row_has_point

    return sorted(
        grouped.values(),
        key=lambda item: (item.sort_order, item.building_name, item.dongid or ""),
    )


def _build_query_plan(
    connection: sqlite3.Connection,
    projects: list[ProjectRecord],
    limit: int,
    include_existing_points: bool,
) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for project in projects:
        building_groups = _load_building_groups(connection, project)
        for building_group in building_groups:
            if not include_existing_points and building_group.has_complete_point:
                continue
            if not building_group.query_variants:
                continue
            jobs.append(
                {
                    "project_id": building_group.project_id,
                    "project_display_name": building_group.project_display_name,
                    "project_aliases": building_group.project_aliases,
                    "building_name": building_group.building_name,
                    "building_number": building_group.building_number,
                    "dongid": building_group.dongid,
                    "sort_order": building_group.sort_order,
                    "building_ids": building_group.building_ids,
                    "query_variants": building_group.query_variants,
                }
            )
            if limit > 0 and len(jobs) >= limit:
                return jobs
    return jobs


def _get_loop(value: float, lower: float, upper: float) -> float:
    while value > upper:
        value -= upper - lower
    while value < lower:
        value += upper - lower
    return value


def _get_range(value: float, lower: float, upper: float) -> float:
    return min(max(value, lower), upper)


def _baidu_convertor(lng: float, lat: float, factor: list[float]) -> tuple[float, float]:
    x_temp = factor[0] + factor[1] * abs(lng)
    cc = abs(lat) / factor[9]
    y_temp = (
        factor[2]
        + factor[3] * cc
        + factor[4] * cc**2
        + factor[5] * cc**3
        + factor[6] * cc**4
        + factor[7] * cc**5
        + factor[8] * cc**6
    )
    if lng < 0:
        x_temp *= -1
    if lat < 0:
        y_temp *= -1
    return x_temp, y_temp


def _baidu_mercator_to_bd09ll(lng: float, lat: float) -> tuple[float, float]:
    normalized_lng = _get_loop(lng, -20037726.37, 20037726.37)
    normalized_lat = _get_range(lat, -12474104.17, 12474104.17)
    factor = MC2LL[-1]
    for band, candidate in zip(MCBAND, MC2LL):
        if abs(normalized_lat) >= band:
            factor = candidate
            break
    return _baidu_convertor(normalized_lng, normalized_lat, factor)


def _bd09_to_gcj02(lng: float, lat: float) -> tuple[float, float]:
    x = lng - 0.0065
    y = lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * X_PI)
    theta = math.atan2(y, x) - 0.000003 * math.cos(x * X_PI)
    return z * math.cos(theta), z * math.sin(theta)


def _convert_baidu_mercator_to_gcj02(lng: float, lat: float) -> tuple[float, float]:
    bd09_lng, bd09_lat = _baidu_mercator_to_bd09ll(lng, lat)
    return _bd09_to_gcj02(bd09_lng, bd09_lat)


def _haversine_distance_meters(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    earth_radius_m = 6371000.0
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lng = math.radians(lng2 - lng1)
    a_value = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lng / 2) ** 2
    )
    return 2 * earth_radius_m * math.asin(math.sqrt(a_value))


def _run_probe(plan_path: Path, output_root: Path, args: argparse.Namespace) -> Path:
    command = [
        "node",
        str(SCRIPT_DIR / "probe_baidu_building_points_cdp.mjs"),
        "--input-plan",
        str(plan_path),
        "--output-dir",
        str(output_root),
        "--cdp-url",
        args.cdp_url,
        "--query-delay-ms",
        str(max(args.query_delay_ms, 0)),
        "--timeout-ms",
        str(max(args.timeout_ms, 1)),
    ]
    subprocess.run(command, cwd=str(REPO_ROOT / "pipeline"), check=True)
    candidates = sorted(
        [path for path in output_root.iterdir() if path.is_dir()],
        key=lambda item: item.name,
    )
    if not candidates:
        raise RuntimeError("probe did not produce any output directory")
    return candidates[-1]


def _apply_probe_results(
    connection: sqlite3.Connection,
    batch_summary_path: Path,
    max_distance_meters: float,
) -> dict[str, Any]:
    batch_summary = json.loads(batch_summary_path.read_text(encoding="utf-8"))
    updated_building_ids: set[str] = set()
    unmatched: list[dict[str, Any]] = []
    matched_without_point: list[dict[str, Any]] = []
    rejected_far: list[dict[str, Any]] = []
    updated_rows = 0
    project_point_rows = connection.execute(
        """
        SELECT project_id, longitude_gcj02, latitude_gcj02
        FROM project
        """
    ).fetchall()
    project_points = {
        str(project_id): (
            float(longitude_gcj02) if longitude_gcj02 is not None else None,
            float(latitude_gcj02) if latitude_gcj02 is not None else None,
        )
        for project_id, longitude_gcj02, latitude_gcj02 in project_point_rows
    }

    for result in batch_summary.get("results", []):
        status = result.get("status")
        if status == "matched":
            chosen_point = result.get("chosen_point") or {}
            raw_lng = chosen_point.get("baidu_mercator_lng")
            raw_lat = chosen_point.get("baidu_mercator_lat")
            if not isinstance(raw_lng, (int, float)) or not isinstance(raw_lat, (int, float)):
                matched_without_point.append(result)
                continue
            gcj_lng, gcj_lat = _convert_baidu_mercator_to_gcj02(float(raw_lng), float(raw_lat))
            point_source = f"baidu_map_building_query:{chosen_point.get('source') or 'unknown'}"
            project_id = str(result.get("project_id") or "")
            project_point = project_points.get(project_id)
            if project_point and project_point[0] is not None and project_point[1] is not None:
                distance_meters = _haversine_distance_meters(
                    project_point[0],
                    project_point[1],
                    gcj_lng,
                    gcj_lat,
                )
                if distance_meters > max_distance_meters:
                    rejected_far.append(
                        {
                            **result,
                            "distance_to_project_meters": round(distance_meters, 1),
                            "project_longitude_gcj02": round(project_point[0], 6),
                            "project_latitude_gcj02": round(project_point[1], 6),
                            "candidate_longitude_gcj02": round(gcj_lng, 6),
                            "candidate_latitude_gcj02": round(gcj_lat, 6),
                            "rejection_reason": f"distance_exceeds_{max_distance_meters:g}m",
                        }
                    )
                    continue
            building_ids = [item for item in result.get("building_ids", []) if isinstance(item, str) and item]
            if not building_ids:
                matched_without_point.append(result)
                continue
            placeholders = ", ".join("?" for _ in building_ids)
            cursor = connection.execute(
                f"""
                UPDATE project_building
                SET
                    point_longitude_gcj02 = ?,
                    point_latitude_gcj02 = ?,
                    point_source = ?
                WHERE building_id IN ({placeholders})
                """,
                (
                    round(gcj_lng, 6),
                    round(gcj_lat, 6),
                    point_source,
                    *building_ids,
                ),
            )
            updated_rows += cursor.rowcount
            updated_building_ids.update(building_ids)
            continue

        if status == "matched_without_point":
            matched_without_point.append(result)
            continue

        unmatched.append(result)

    connection.commit()
    return {
        "updated_row_count": updated_rows,
        "updated_building_count": len(updated_building_ids),
        "matched_without_point_count": len(matched_without_point),
        "rejected_far_count": len(rejected_far),
        "unmatched_count": len(unmatched),
        "matched_without_point": matched_without_point,
        "rejected_far": rejected_far,
        "unmatched": unmatched,
    }


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    db_path = Path(args.db_path).expanduser().resolve()
    output_root = Path(args.output_root).expanduser().resolve() / _run_id_now()
    output_root.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(db_path))
    try:
        projects = _load_target_projects(connection, args.projects)
        if not projects:
            raise RuntimeError("no target projects resolved for Baidu building point refresh")

        jobs = _build_query_plan(connection, projects, args.limit, args.include_existing_points)
        if not jobs:
            raise RuntimeError("no building query jobs were generated")

        plan_path = output_root / "query_plan.json"
        _write_json(
            plan_path,
            {
                "generated_at": _utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                "project_count": len(projects),
                "job_count": len(jobs),
                "projects": [project.__dict__ for project in projects],
                "jobs": jobs,
            },
        )

        probe_output_root = output_root / "probe"
        probe_output_root.mkdir(parents=True, exist_ok=True)
        probe_run_dir = _run_probe(plan_path, probe_output_root, args)
        import_summary = _apply_probe_results(
            connection,
            probe_run_dir / "batch_summary.json",
            args.max_distance_meters,
        )
        summary = {
            "generated_at": _utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "db_path": str(db_path),
            "project_count": len(projects),
            "job_count": len(jobs),
            "probe_run_dir": str(probe_run_dir),
            "max_distance_meters": args.max_distance_meters,
            "projects": [project.project_id for project in projects],
            **import_summary,
        }
        _write_json(output_root / "import_summary.json", summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
