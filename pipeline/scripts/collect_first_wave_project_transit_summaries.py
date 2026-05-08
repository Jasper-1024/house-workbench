#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DEFAULT_PROJECTS_PATH = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "tianjin-first-wave-fang-projects.json"
)
DEFAULT_OUTPUT_ROOT = REPO_ROOT / "pipeline" / "artifacts" / "project_transit_summary_collection"
DEFAULT_PROBE_SCRIPT_PATH = REPO_ROOT / "pipeline" / "scripts" / "amap_transit_summary_jsapi_probe.mjs"
AMAP_JSAPI_KEY_ENV = "VITE_AMAP_KEY"
AMAP_SECURITY_JS_CODE_ENV = "VITE_AMAP_SECURITY_JS_CODE"
DEFAULT_CITY = "120000"
DEFAULT_STATION_RADIUS_METERS = 2500
DEFAULT_STATION_LIMIT = 6
DEFAULT_MAX_WALKING_CANDIDATES = 4
DEFAULT_PROJECT_DELAY_SECONDS = 0.5
DEFAULT_TRANSFER_DELAY_SECONDS = 0.5


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_id_now() -> str:
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def project_has_gcj02_coordinate(project: dict[str, Any]) -> bool:
    lng = project.get("longitude_gcj02")
    lat = project.get("latitude_gcj02")
    return isinstance(lng, (int, float)) and isinstance(lat, (int, float))


def build_probe_input(project: dict[str, Any]) -> dict[str, Any]:
    return {
        "project_id": project.get("project_id"),
        "display_name": project.get("display_name"),
        "district": project.get("district"),
        "longitude_gcj02": project.get("longitude_gcj02"),
        "latitude_gcj02": project.get("latitude_gcj02"),
    }


def build_companion_record(result: dict[str, Any]) -> dict[str, Any] | None:
    project_id = result.get("project_id")
    if not isinstance(project_id, str) or not project_id.strip():
        return None

    fields = {
        "project_id": project_id,
        "metro_station_name": result.get("metro_station_name"),
        "metro_walking_distance_meters": result.get("metro_walking_distance_meters"),
        "metro_commute_tianjin_minutes": result.get("metro_commute_tianjin_minutes"),
        "metro_commute_tianjinxi_minutes": result.get("metro_commute_tianjinxi_minutes"),
        "metro_commute_tianjinbei_minutes": result.get("metro_commute_tianjinbei_minutes"),
        "metro_commute_hub_code": result.get("metro_commute_hub_code"),
        "metro_commute_minutes": result.get("metro_commute_minutes"),
        "metro_commute_summary_text": result.get("metro_commute_summary_text"),
    }
    if all(value in (None, "") for key, value in fields.items() if key != "project_id"):
        return None
    return fields


def build_review_markdown(results: list[dict[str, Any]]) -> str:
    lines = [
        "# First-wave project transit summary collection review",
        "",
        "| 项目 | 区域 | 状态 | 最近地铁站 | 步行距离 | 通勤摘要 |",
        "| --- | --- | --- | --- | ---: | --- |",
    ]
    for result in results:
        lines.append(
            "| {project} | {district} | {status} | {station} | {distance} | {summary} |".format(
                project=(result.get("display_name") or "").replace("|", "/"),
                district=(result.get("district") or "").replace("|", "/"),
                status=(result.get("probe_status") or "").replace("|", "/"),
                station=(result.get("metro_station_name") or "").replace("|", "/"),
                distance=result.get("metro_walking_distance_meters")
                if result.get("metro_walking_distance_meters") is not None
                else "",
                summary=(result.get("metro_commute_summary_text") or "").replace("|", "/"),
            )
        )
    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect first-wave Fang project metro commute summaries through AMap JSAPI.",
    )
    parser.add_argument("--projects-path", default=str(DEFAULT_PROJECTS_PATH))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--probe-script-path", default=str(DEFAULT_PROBE_SCRIPT_PATH))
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
    parser.add_argument(
        "--station-radius-meters",
        type=int,
        default=DEFAULT_STATION_RADIUS_METERS,
    )
    parser.add_argument("--station-limit", type=int, default=DEFAULT_STATION_LIMIT)
    parser.add_argument(
        "--max-walking-candidates",
        type=int,
        default=DEFAULT_MAX_WALKING_CANDIDATES,
    )
    parser.add_argument(
        "--project-delay-seconds",
        type=float,
        default=DEFAULT_PROJECT_DELAY_SECONDS,
    )
    parser.add_argument(
        "--transfer-delay-seconds",
        type=float,
        default=DEFAULT_TRANSFER_DELAY_SECONDS,
    )
    parser.add_argument(
        "--project-id",
        action="append",
        default=[],
        help="Repeat to collect only specific project ids.",
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--write-reference-dataset",
        default="",
        help="Optional path to also write the generated companion JSON outside the run dir.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.amap_key:
        raise SystemExit(f"missing AMap JSAPI key; pass --amap-key or set {AMAP_JSAPI_KEY_ENV}")
    if not args.amap_security_js_code:
        raise SystemExit(
            "missing AMap securityJsCode; pass --amap-security-js-code "
            f"or set {AMAP_SECURITY_JS_CODE_ENV}"
        )

    projects_path = Path(args.projects_path).expanduser().resolve()
    output_root = Path(args.output_root).expanduser().resolve()
    probe_script_path = Path(args.probe_script_path).expanduser().resolve()
    reference_dataset_path = (
        Path(args.write_reference_dataset).expanduser().resolve()
        if args.write_reference_dataset
        else None
    )

    payload = load_json(projects_path)
    if not isinstance(payload, list):
        raise SystemExit("projects dataset must be a JSON list")

    selected_project_ids = {value.strip() for value in args.project_id if value.strip()}
    filtered_projects = [
        project
        for project in payload
        if isinstance(project, dict)
        and project_has_gcj02_coordinate(project)
        and (not selected_project_ids or project.get("project_id") in selected_project_ids)
    ]
    if args.limit > 0:
        filtered_projects = filtered_projects[: args.limit]

    run_dir = output_root / run_id_now()
    run_dir.mkdir(parents=True, exist_ok=True)
    probe_input_path = run_dir / "probe_input.json"
    probe_output_path = run_dir / "probe_output.json"
    write_json(probe_input_path, [build_probe_input(project) for project in filtered_projects])

    command = [
        "node",
        str(probe_script_path),
        "--city",
        args.city,
        "--input-path",
        str(probe_input_path),
        "--station-radius-meters",
        str(args.station_radius_meters),
        "--station-limit",
        str(args.station_limit),
        "--max-walking-candidates",
        str(args.max_walking_candidates),
        "--project-delay-ms",
        str(max(0, round(args.project_delay_seconds * 1000))),
        "--transfer-delay-ms",
        str(max(0, round(args.transfer_delay_seconds * 1000))),
    ]

    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT / "pipeline"),
        env={
            **os.environ,
            AMAP_JSAPI_KEY_ENV: args.amap_key,
            AMAP_SECURITY_JS_CODE_ENV: args.amap_security_js_code,
        },
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "unknown jsapi transit probe failure"
        raise SystemExit(f"AMap transit probe failed: {detail}")

    probe_output = json.loads(completed.stdout)
    if not isinstance(probe_output, dict):
        raise SystemExit("unexpected AMap transit probe payload type")
    write_json(probe_output_path, probe_output)

    results = probe_output.get("results") if isinstance(probe_output.get("results"), list) else []
    failures = probe_output.get("failures") if isinstance(probe_output.get("failures"), list) else []
    companion_records = [
        record
        for record in (build_companion_record(result) for result in results if isinstance(result, dict))
        if record is not None
    ]

    write_json(
        run_dir / "config.resolved.json",
        {
            "generated_at": iso_now(),
            "projects_path": str(projects_path),
            "probe_script_path": str(probe_script_path),
            "city": args.city,
            "station_radius_meters": args.station_radius_meters,
            "station_limit": args.station_limit,
            "max_walking_candidates": args.max_walking_candidates,
            "project_delay_seconds": args.project_delay_seconds,
            "transfer_delay_seconds": args.transfer_delay_seconds,
            "project_ids": sorted(selected_project_ids),
            "limit": args.limit,
            "write_reference_dataset": str(reference_dataset_path) if reference_dataset_path else None,
        },
    )
    write_json(
        run_dir / "manifest.json",
        {
            "generated_at": iso_now(),
            "input_project_count": len(filtered_projects),
            "result_count": len(results),
            "failure_count": len(failures),
            "companion_record_count": len(companion_records),
            "complete_count": sum(
                1 for result in results if isinstance(result, dict) and result.get("probe_status") == "complete"
            ),
            "missing_station_count": sum(
                1
                for result in results
                if isinstance(result, dict) and result.get("probe_status") == "missing_station"
            ),
            "missing_commute_count": sum(
                1
                for result in results
                if isinstance(result, dict) and result.get("probe_status") == "missing_commute"
            ),
        },
    )
    write_json(run_dir / "results.json", results)
    write_json(run_dir / "failures.json", failures)
    write_json(run_dir / "transit_summary_companion.json", companion_records)
    (run_dir / "review_summary.md").write_text(
        build_review_markdown([result for result in results if isinstance(result, dict)]),
        encoding="utf-8",
    )

    if reference_dataset_path is not None:
        write_json(reference_dataset_path, companion_records)

    print(
        json.dumps(
            {
                "run_dir": str(run_dir),
                "results": len(results),
                "failures": len(failures),
                "companion_records": len(companion_records),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
