#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
DATA_PIPELINE_SRC = REPO_ROOT / "pipeline" / "src"
BACKEND_SRC = REPO_ROOT / "app" / "backend" / "src"

for candidate in (str(SCRIPT_DIR), str(DATA_PIPELINE_SRC), str(BACKEND_SRC)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

import run_fang_mobile_project_refresh as single_refresh  # noqa: E402


DEFAULT_BATCH_OUTPUT_ROOT = (
    REPO_ROOT / "pipeline" / "artifacts" / "tmp_live_runs" / "fang-mobile-project-refresh-batch"
)
ACCOUNT_ABNORMAL_MARKER = "检测到账号异常，请联系客服"
DEFAULT_ANONYMOUS_PROJECT_DELAY_SECONDS = 60.0
DEFAULT_AUTHENTICATED_PROJECT_DELAY_SECONDS = 180.0
DEFAULT_PROJECT_COOLDOWN_EVERY = 3
DEFAULT_ANONYMOUS_PROJECT_COOLDOWN_SECONDS = 180.0
DEFAULT_AUTHENTICATED_PROJECT_COOLDOWN_SECONDS = 0.0
DEFAULT_AUTHENTICATED_PROJECTS_PER_HOUR = 3
DEFAULT_AUTHENTICATED_PROJECT_WINDOW_SECONDS = 3600.0
DEFAULT_AUTHENTICATED_PROJECT_MIN_DELAY_SECONDS = 600.0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run Fang mobile sales refresh for many projects with on-sale filtering and "
            "mode-specific throttling."
        )
    )
    parser.add_argument("--browser-state")
    parser.add_argument("--project", action="append", dest="projects")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--db-path")
    parser.add_argument("--demo-json-path")
    parser.add_argument("--media-root")
    parser.add_argument(
        "--project-output-root",
        default=str(single_refresh.DEFAULT_OUTPUT_ROOT),
    )
    parser.add_argument("--batch-output-root", default=str(DEFAULT_BATCH_OUTPUT_ROOT))
    parser.add_argument("--city")
    parser.add_argument(
        "--sales-stage",
        choices=[single_refresh.STAGE_ENABLED, single_refresh.STAGE_DISABLED],
        default=single_refresh.STAGE_ENABLED,
    )
    parser.add_argument(
        "--floorplan-stage",
        choices=[single_refresh.STAGE_ENABLED, single_refresh.STAGE_DISABLED],
        default=single_refresh.STAGE_DISABLED,
    )
    parser.add_argument(
        "--sales-mode",
        choices=[single_refresh.SALES_MODE_ANONYMOUS, single_refresh.SALES_MODE_AUTHENTICATED],
        default=single_refresh.SALES_MODE_ANONYMOUS,
    )
    parser.add_argument(
        "--overview-delay-seconds",
        type=float,
        default=None,
    )
    parser.add_argument(
        "--project-detail-delay-seconds",
        type=float,
        default=None,
    )
    parser.add_argument(
        "--building-delay-seconds",
        type=float,
        default=None,
    )
    parser.add_argument("--building-cooldown-every", type=int, default=None)
    parser.add_argument("--building-cooldown-seconds", type=float, default=None)
    parser.add_argument(
        "--floorplan-delay-seconds",
        type=float,
        default=None,
    )
    parser.add_argument("--project-delay-seconds", type=float, default=None)
    parser.add_argument("--project-cooldown-every", type=int, default=None)
    parser.add_argument("--project-cooldown-seconds", type=float, default=None)
    parser.add_argument("--authenticated-guard-max-differing-rooms", type=int, default=None)
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    return parser.parse_args(argv)


def _normalize_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize_delay_seconds(value: float | None, *, default: float) -> float:
    if value is None:
        return max(default, 0.0)
    return max(float(value), 0.0)


def _resolve_project_pacing(args: argparse.Namespace) -> tuple[float, float]:
    if args.sales_mode == single_refresh.SALES_MODE_AUTHENTICATED:
        return (
            _normalize_delay_seconds(
                args.project_delay_seconds,
                default=DEFAULT_AUTHENTICATED_PROJECT_DELAY_SECONDS,
            ),
            _normalize_delay_seconds(
                args.project_cooldown_seconds,
                default=DEFAULT_AUTHENTICATED_PROJECT_COOLDOWN_SECONDS,
            ),
        )
    return (
        _normalize_delay_seconds(
            args.project_delay_seconds,
            default=DEFAULT_ANONYMOUS_PROJECT_DELAY_SECONDS,
        ),
        _normalize_delay_seconds(
            args.project_cooldown_seconds,
            default=DEFAULT_ANONYMOUS_PROJECT_COOLDOWN_SECONDS,
        ),
    )


def _resolve_project_cooldown_every(args: argparse.Namespace) -> int:
    if args.project_cooldown_every is not None:
        return max(int(args.project_cooldown_every), 0)
    if args.sales_mode == single_refresh.SALES_MODE_AUTHENTICATED:
        return 0
    return DEFAULT_PROJECT_COOLDOWN_EVERY


def _uses_randomized_authenticated_project_pacing(args: argparse.Namespace) -> bool:
    return False


def _sample_randomized_wait_segments(
    *,
    segment_count: int,
    total_seconds: float,
    minimum_seconds: float,
    rng: random.Random,
) -> list[float]:
    normalized_segment_count = max(int(segment_count), 0)
    if normalized_segment_count <= 0:
        return []

    total_seconds = max(float(total_seconds), 0.0)
    minimum_seconds = max(float(minimum_seconds), 0.0)
    required_seconds = normalized_segment_count * minimum_seconds
    if required_seconds > total_seconds:
        raise ValueError("minimum randomized pacing exceeds window size")

    slack_seconds = total_seconds - required_seconds
    if normalized_segment_count == 1:
        return [total_seconds]

    cut_points = sorted(rng.uniform(0.0, slack_seconds) for _ in range(normalized_segment_count - 1))
    segments: list[float] = []
    previous = 0.0
    for cut in [*cut_points, slack_seconds]:
        segments.append(minimum_seconds + (cut - previous))
        previous = cut
    return segments


def _build_authenticated_project_wait_plan(total_projects: int) -> list[float]:
    normalized_total_projects = max(int(total_projects), 0)
    wait_plan = [0.0] * normalized_total_projects
    if normalized_total_projects <= 1:
        return wait_plan

    rng = random.SystemRandom()
    projects_per_window = DEFAULT_AUTHENTICATED_PROJECTS_PER_HOUR
    for block_start in range(0, normalized_total_projects, projects_per_window):
        block_size = min(projects_per_window, normalized_total_projects - block_start)
        if block_size <= 0:
            continue

        segments = _sample_randomized_wait_segments(
            segment_count=block_size,
            total_seconds=DEFAULT_AUTHENTICATED_PROJECT_WINDOW_SECONDS,
            minimum_seconds=DEFAULT_AUTHENTICATED_PROJECT_MIN_DELAY_SECONDS,
            rng=rng,
        )
        wait_count = block_size
        if block_start + block_size >= normalized_total_projects:
            wait_count -= 1
        for offset in range(max(wait_count, 0)):
            wait_plan[block_start + offset] = segments[offset]
    return wait_plan


def _result_contains_account_abnormal(result: dict[str, Any]) -> bool:
    for field in ("stderr", "stdout"):
        value = _normalize_string(result.get(field))
        if value and ACCOUNT_ABNORMAL_MARKER in value:
            return True
    return False


def _effective_sale_status(record: dict[str, Any]) -> str | None:
    sale_status = single_refresh._normalize_string(record.get("sale_status"))
    if sale_status is not None:
        return sale_status
    raw_payload = single_refresh._decode_raw_payload(record.get("raw_payload"))
    return single_refresh._normalize_string(raw_payload.get("sale_status"))


def _load_target_projects(
    args: argparse.Namespace,
) -> tuple[list[single_refresh.ResolvedProject], list[dict[str, Any]]]:
    settings = single_refresh.load_settings().with_overrides(
        database_path=args.db_path if args.db_path else None,
        demo_json_path=args.demo_json_path if args.demo_json_path else None,
        media_root=args.media_root if args.media_root else None,
    )
    engine = single_refresh.create_engine_from_settings(settings)
    session_factory = single_refresh.create_session_factory(engine)
    single_refresh.initialize_database(engine, settings.database_path)
    demo_records = single_refresh.load_demo_records(settings.demo_json_path)

    if args.projects:
        resolved: list[single_refresh.ResolvedProject] = []
        seen: set[str] = set()
        for query in args.projects:
            project = single_refresh.resolve_project_record(
                query,
                session_factory=session_factory,
                demo_records=demo_records,
            )
            if project.project_id in seen:
                continue
            seen.add(project.project_id)
            resolved.append(project)
        return resolved, []

    merged = single_refresh._merge_project_records(
        session_factory=session_factory,
        demo_records=demo_records,
    )
    eligible_projects: list[single_refresh.ResolvedProject] = []
    skipped_projects: list[dict[str, Any]] = []
    for record in sorted(
        merged,
        key=lambda item: (
            single_refresh.normalize_match_key(item.get("display_name")),
            item.get("project_id") or "",
        ),
    ):
        project_id = single_refresh._normalize_string(record.get("project_id"))
        if project_id is None:
            continue
        sale_status = _effective_sale_status(record)
        resolved = single_refresh.ResolvedProject(
            project_id=project_id,
            display_name=record["display_name"],
            sale_status=sale_status,
            fang_url=single_refresh._normalize_string(record.get("fang_url")),
            fang_alias=single_refresh._normalize_string(record.get("fang_alias")),
            marketing_name=single_refresh._normalize_string(record.get("marketing_name")),
            development_name=single_refresh._normalize_string(record.get("development_name")),
            raw_payload=single_refresh._decode_raw_payload(record.get("raw_payload")),
            from_database=bool(record.get("from_database")),
        )
        if sale_status == "在售":
            eligible_projects.append(resolved)
            continue
        skipped_projects.append(
            {
                "project_id": resolved.project_id,
                "display_name": resolved.display_name,
                "sale_status": sale_status,
                "status": "skipped",
                "skip_reason": "filtered_non_target_sale_status",
            }
        )
    if args.limit and args.limit > 0:
        eligible_projects = eligible_projects[: args.limit]
    return eligible_projects, skipped_projects


def _build_single_project_command(
    args: argparse.Namespace,
    project: single_refresh.ResolvedProject,
) -> list[str]:
    delay_profile = single_refresh.resolve_delay_profile(args)
    command = [
        sys.executable,
        str(SCRIPT_DIR / "run_fang_mobile_project_refresh.py"),
        "--project",
        project.project_id,
        "--output-root",
        str(Path(args.project_output_root).expanduser().resolve()),
        "--sales-stage",
        args.sales_stage,
        "--floorplan-stage",
        args.floorplan_stage,
        "--sales-mode",
        args.sales_mode,
        "--overview-delay-seconds",
        str(delay_profile.overview_delay_seconds),
        "--project-detail-delay-seconds",
        str(delay_profile.project_detail_delay_seconds),
        "--building-delay-seconds",
        str(delay_profile.building_delay_seconds),
        "--building-cooldown-every",
        str(delay_profile.building_cooldown_every),
        "--building-cooldown-seconds",
        str(delay_profile.building_cooldown_seconds),
        "--floorplan-delay-seconds",
        str(delay_profile.floorplan_delay_seconds),
        "--authenticated-guard-max-differing-rooms",
        str(
            single_refresh.DEFAULT_AUTHENTICATED_GUARD_MAX_DIFFERING_ROOMS
            if args.authenticated_guard_max_differing_rooms is None
            else max(int(args.authenticated_guard_max_differing_rooms), 0)
        ),
        "--timeout-seconds",
        str(args.timeout_seconds),
    ]
    if _normalize_string(args.city) is not None:
        command.extend(["--city", str(args.city)])
    if _normalize_string(args.browser_state) is not None:
        command.extend(["--browser-state", str(Path(args.browser_state).expanduser().resolve())])
    if args.db_path:
        command.extend(["--db-path", str(Path(args.db_path).expanduser().resolve())])
    if args.demo_json_path:
        command.extend(["--demo-json-path", str(Path(args.demo_json_path).expanduser().resolve())])
    if args.media_root:
        command.extend(["--media-root", str(Path(args.media_root).expanduser().resolve())])
    return command


def _run_single_project(args: argparse.Namespace, project: single_refresh.ResolvedProject) -> dict[str, Any]:
    command = _build_single_project_command(args, project)

    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        text=True,
        capture_output=True,
        check=False,
    )

    result: dict[str, Any] = {
        "project_id": project.project_id,
        "display_name": project.display_name,
        "returncode": completed.returncode,
    }
    if completed.returncode != 0:
        result["status"] = "error"
        result["stderr"] = completed.stderr[-4000:]
        result["stdout"] = completed.stdout[-4000:]
        return result

    payload = json.loads(completed.stdout)
    result["status"] = payload.get("status") or "success"
    result["skip_reason"] = payload.get("skip_reason")
    result["post_import"] = payload.get("post_import")
    result["collectors"] = payload.get("collectors")
    result["project"] = payload.get("project")
    return result


def _compute_post_project_wait_seconds(
    *,
    project_index: int,
    total_projects: int,
    project_delay_seconds: float,
    project_cooldown_every: int,
    project_cooldown_seconds: float,
) -> float:
    if project_index >= total_projects - 1:
        return 0.0
    wait_seconds = max(float(project_delay_seconds), 0.0)
    if project_cooldown_every > 0 and (project_index + 1) % project_cooldown_every == 0:
        wait_seconds += max(float(project_cooldown_seconds), 0.0)
    return wait_seconds


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    single_refresh._validate_args(args)
    projects, prefiltered_skips = _load_target_projects(args)
    delay_profile = single_refresh.resolve_delay_profile(args)
    project_delay_seconds, project_cooldown_seconds = _resolve_project_pacing(args)
    project_cooldown_every = _resolve_project_cooldown_every(args)
    randomized_authenticated_pacing = _uses_randomized_authenticated_project_pacing(args)
    authenticated_wait_plan = (
        _build_authenticated_project_wait_plan(len(projects))
        if randomized_authenticated_pacing
        else []
    )

    batch_run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    batch_dir = Path(args.batch_output_root).expanduser().resolve() / batch_run_id
    results: list[dict[str, Any]] = list(prefiltered_skips)
    halted_on_account_abnormal = False

    for project_index, project in enumerate(projects):
        result = _run_single_project(args, project)
        account_abnormal_detected = _result_contains_account_abnormal(result)
        if randomized_authenticated_pacing:
            wait_seconds = authenticated_wait_plan[project_index]
            next_project_cooldown_applied = False
            result["next_project_wait_strategy"] = "authenticated_randomized_hourly"
        else:
            wait_seconds = _compute_post_project_wait_seconds(
                project_index=project_index,
                total_projects=len(projects),
                project_delay_seconds=project_delay_seconds,
                project_cooldown_every=project_cooldown_every,
                project_cooldown_seconds=project_cooldown_seconds,
            )
            next_project_cooldown_applied = (
                project_cooldown_every > 0
                and (project_index + 1) % project_cooldown_every == 0
            )
        if account_abnormal_detected:
            wait_seconds = 0.0
        if wait_seconds > 0:
            result["next_project_wait_seconds"] = wait_seconds
            result["next_project_cooldown_applied"] = next_project_cooldown_applied
            print(
                json.dumps(
                    {
                        "event": "project_completed",
                        "project_id": project.project_id,
                        "status": result.get("status"),
                        "next_project_wait_seconds": wait_seconds,
                    },
                    ensure_ascii=False,
                ),
                file=sys.stderr,
                flush=True,
            )
        else:
            print(
                json.dumps(
                    {
                        "event": "project_completed",
                        "project_id": project.project_id,
                        "status": result.get("status"),
                        "next_project_wait_seconds": 0.0,
                    },
                    ensure_ascii=False,
                ),
                file=sys.stderr,
                flush=True,
            )
        results.append(result)
        if account_abnormal_detected:
            halted_on_account_abnormal = True
            result["halt_batch_reason"] = "account_abnormal_detected"
            break
        if args.stop_on_error and result.get("status") == "error":
            break
        if wait_seconds > 0:
            time.sleep(wait_seconds)

    summary = {
        "started_at": batch_run_id,
        "stage_switches": {
            "sales_stage": args.sales_stage,
            "floorplan_stage": args.floorplan_stage,
            "sales_mode": args.sales_mode,
        },
        "throttle": {
            "overview_delay_seconds": delay_profile.overview_delay_seconds,
            "project_detail_delay_seconds": delay_profile.project_detail_delay_seconds,
            "building_delay_seconds": delay_profile.building_delay_seconds,
            "building_cooldown_every": delay_profile.building_cooldown_every,
            "building_cooldown_seconds": delay_profile.building_cooldown_seconds,
            "floorplan_delay_seconds": delay_profile.floorplan_delay_seconds,
            "project_delay_seconds": None if randomized_authenticated_pacing else project_delay_seconds,
            "project_cooldown_every": (
                0 if randomized_authenticated_pacing else project_cooldown_every
            ),
            "project_cooldown_seconds": None if randomized_authenticated_pacing else project_cooldown_seconds,
            "project_pacing_mode": (
                "authenticated_randomized_hourly" if randomized_authenticated_pacing else "fixed_delay"
            ),
            "authenticated_projects_per_hour": (
                DEFAULT_AUTHENTICATED_PROJECTS_PER_HOUR if randomized_authenticated_pacing else None
            ),
            "authenticated_project_window_seconds": (
                DEFAULT_AUTHENTICATED_PROJECT_WINDOW_SECONDS if randomized_authenticated_pacing else None
            ),
            "authenticated_project_min_delay_seconds": (
                DEFAULT_AUTHENTICATED_PROJECT_MIN_DELAY_SECONDS if randomized_authenticated_pacing else None
            ),
        },
        "project_count": len(results),
        "scheduled_project_count": len(projects),
        "filtered_project_count": len(prefiltered_skips),
        "success_count": sum(1 for item in results if item.get("status") == "success"),
        "partial_count": sum(1 for item in results if item.get("status") == "partial"),
        "skipped_count": sum(1 for item in results if item.get("status") == "skipped"),
        "error_count": sum(1 for item in results if item.get("status") == "error"),
        "halted_on_error": bool(args.stop_on_error and any(item.get("status") == "error" for item in results)),
        "halted_on_account_abnormal": halted_on_account_abnormal,
        "results": results,
    }
    _write_json(batch_dir / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
