from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from house_pipeline.browser_state import FangBrowserStateClient
from house_pipeline.city import resolve_fang_city_slug
from house_pipeline.fang_parsing import parse_fang_mobile_floorplan_detail_html


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "fang-mobile-floorplan-enrichment"
)
REQUEST_MODE_ANONYMOUS = "anonymous"
REQUEST_MODE_AUTHENTICATED = "authenticated"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Collect low-frequency Fang mobile floorplan pages and emit a "
            "floorplan-enrichment companion JSON for backend import."
        )
    )
    parser.add_argument("--targets-json", required=True)
    parser.add_argument("--browser-state")
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--city")
    parser.add_argument(
        "--request-mode",
        choices=[REQUEST_MODE_ANONYMOUS, REQUEST_MODE_AUTHENTICATED],
        default=REQUEST_MODE_ANONYMOUS,
    )
    parser.add_argument("--delay-seconds", type=float, default=10.0)
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args(argv)


def _load_targets(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("targets json must contain a list")
    targets = [item for item in payload if isinstance(item, dict)]
    if not targets:
        raise ValueError("targets json must contain at least one target")
    return targets


def _build_run_dir(output_root: Path) -> Path:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = output_root / run_id
    (run_dir / "raw_pages" / "floorplan_detail").mkdir(parents=True, exist_ok=True)
    (run_dir / "parsed").mkdir(parents=True, exist_ok=True)
    return run_dir


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _repo_relative_string(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path.resolve())


def _build_floorplan_url(*, city: str, newcode: str, hxid: str) -> str:
    return f"https://m.fang.com/xf/{city}/{newcode}/{hxid}.htm"


def _build_project_detail_url(*, city: str, newcode: str) -> str:
    return f"https://m.fang.com/xf/{city}/{newcode}.htm"


def _resolve_target_city_slug(target: dict[str, Any], *, explicit_city: str | None) -> str:
    floorplans = target.get("floorplans")
    candidates: list[Any] = [
        target.get("project_detail_url"),
        target.get("fang_url"),
        target.get("origin_url"),
    ]
    if isinstance(floorplans, list):
        for floorplan in floorplans:
            if not isinstance(floorplan, dict):
                continue
            candidates.extend(
                [
                    floorplan.get("detail_url"),
                    floorplan.get("mobile_detail_url"),
                    floorplan.get("detail_page_url"),
                    floorplan.get("referer_url"),
                ]
            )
    resolved = resolve_fang_city_slug(*candidates, explicit_city=explicit_city)
    if resolved is None:
        project_id = _clean_text(target.get("project_id")) or "unknown-project"
        raise ValueError(f"unable to infer Fang city slug for {project_id}; pass --city explicitly")
    return resolved


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    targets_json_path = Path(args.targets_json).expanduser().resolve()
    browser_state_path = (
        Path(args.browser_state).expanduser().resolve()
        if _clean_text(args.browser_state) is not None
        else None
    )
    output_root = Path(args.output_root).expanduser().resolve()
    if args.request_mode == REQUEST_MODE_AUTHENTICATED and browser_state_path is None:
        raise ValueError("authenticated request-mode requires --browser-state")

    targets = _load_targets(targets_json_path)
    if args.limit and args.limit > 0:
        targets = targets[: args.limit]

    run_dir = _build_run_dir(output_root)
    runtime_browser_state_path = (
        browser_state_path if args.request_mode == REQUEST_MODE_AUTHENTICATED else None
    )
    request_manifest = {
        "collector": "fang-mobile-floorplan-enrichment",
        "captured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "targets_json_path": str(targets_json_path),
        "browser_state_path": (
            str(runtime_browser_state_path) if runtime_browser_state_path is not None else None
        ),
        "requested_city": args.city,
        "request_mode": args.request_mode,
        "delay_seconds": max(args.delay_seconds, 0.0),
        "timeout_seconds": max(args.timeout_seconds, 1.0),
        "target_count": len(targets),
        "note": (
            "Browser-state cookies are used at runtime only and are not persisted into parsed artifacts."
            if args.request_mode == REQUEST_MODE_AUTHENTICATED
            else "Anonymous mode does not load browser-state cookies."
        ),
    }
    _write_json(run_dir / "request_manifest.json", request_manifest)

    client = FangBrowserStateClient(
        storage_state_path=runtime_browser_state_path,
        page_delay_seconds=max(args.delay_seconds, 0.0),
        image_delay_seconds=max(args.delay_seconds, 0.0),
        timeout_seconds=max(args.timeout_seconds, 1.0),
    )

    companion_projects: list[dict[str, Any]] = []
    project_summaries: list[dict[str, Any]] = []
    capture_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for project_target in targets:
        project_id = _clean_text(project_target.get("project_id"))
        newcode = _clean_text(project_target.get("newcode"))
        floorplans = project_target.get("floorplans")
        if project_id is None or newcode is None or not isinstance(floorplans, list):
            continue
        resolved_city = _resolve_target_city_slug(project_target, explicit_city=args.city)

        project_floorplans: list[dict[str, Any]] = []
        floorplan_statuses: list[dict[str, Any]] = []
        success_count = 0
        failure_count = 0
        for floorplan_index, floorplan_target in enumerate(floorplans):
            if not isinstance(floorplan_target, dict):
                continue
            hxid = _clean_text(
                floorplan_target.get("hxid") or floorplan_target.get("source_hxid")
            )
            if hxid is None:
                continue

            detail_url = _clean_text(floorplan_target.get("detail_url")) or _build_floorplan_url(
                city=resolved_city,
                newcode=newcode,
                hxid=hxid,
            )
            referer_url = _clean_text(floorplan_target.get("referer_url")) or _build_project_detail_url(
                city=resolved_city,
                newcode=newcode,
            )
            raw_path = run_dir / "raw_pages" / "floorplan_detail" / newcode / f"{hxid}.html"
            detail_path = run_dir / "parsed" / f"{newcode}.{hxid}.floorplan_mobile_detail.json"
            metrics_path = run_dir / "parsed" / f"{newcode}.{hxid}.floorplan_metrics.json"

            try:
                response = client.get_html(detail_url, referer=referer_url)
                raw_path.parent.mkdir(parents=True, exist_ok=True)
                raw_path.write_text(response.text, encoding="utf-8")

                parsed = parse_fang_mobile_floorplan_detail_html(response.text, detail_url=detail_url)
                _write_json(detail_path, parsed)
                _write_json(metrics_path, parsed.get("metrics", []))

                metric_source_path = _repo_relative_string(metrics_path)
                image_source_path = _repo_relative_string(raw_path)
                project_floorplans.append(
                    {
                        "source_hxid": parsed.get("hxid") or hxid,
                        "hxid": parsed.get("hxid") or hxid,
                        "layout_name": parsed.get("layout_name") or floorplan_target.get("layout_name"),
                        "room_text": parsed.get("room_text"),
                        "layout_area_text": parsed.get("layout_area_text"),
                        "layout_area_sqm": parsed.get("layout_area_sqm"),
                        "orientation_text": parsed.get("orientation_text"),
                        "sale_status": parsed.get("sale_status"),
                        "building_distribution_text": parsed.get("building_distribution_text"),
                        "building_distribution": parsed.get("building_distribution"),
                        "mobile_detail_url": detail_url,
                        "mobile_detail_source_artifact_path": image_source_path,
                        "metrics": [
                            {
                                **metric,
                                "source_artifact_path": metric.get("source_artifact_path")
                                or metric_source_path,
                            }
                            for metric in parsed.get("metrics", [])
                            if isinstance(metric, dict)
                        ],
                        "image_items": [
                            {
                                **image_item,
                                "source_artifact_path": image_item.get("source_artifact_path")
                                or image_source_path,
                            }
                            for image_item in parsed.get("image_items", [])
                            if isinstance(image_item, dict)
                        ],
                    }
                )
                floorplan_statuses.append(
                    {
                        "hxid": hxid,
                        "status": "success",
                        "detail_url": detail_url,
                        "detail_path": _repo_relative_string(detail_path),
                        "metrics_path": _repo_relative_string(metrics_path),
                    }
                )
                success_count += 1
            except Exception as exc:  # pragma: no cover - runtime collection only
                floorplan_statuses.append(
                    {
                        "hxid": hxid,
                        "status": "error",
                        "detail_url": detail_url,
                        "error": str(exc),
                    }
                )
                failure_count += 1

        manifest_path = run_dir / "parsed" / f"{newcode}.floorplan_mobile_manifest.json"
        _write_json(
            manifest_path,
            {
                "project_id": project_id,
                "city": resolved_city,
                "newcode": newcode,
                "capture_time": capture_time,
                "floorplans": project_floorplans,
                "statuses": floorplan_statuses,
            },
        )
        companion_projects.append(
            {
                "project_id": project_id,
                "city": resolved_city,
                "floorplans": project_floorplans,
            }
        )
        project_summaries.append(
            {
                "project_id": project_id,
                "city": resolved_city,
                "newcode": newcode,
                "floorplan_count": len(project_floorplans),
                "successful_floorplan_count": success_count,
                "failed_floorplan_count": failure_count,
                "manifest_path": _repo_relative_string(manifest_path),
            }
        )

    projects_json_path = run_dir / "parsed" / "floorplan-enrichment.projects.json"
    _write_json(projects_json_path, companion_projects)
    summary = {
        "collector": "fang-mobile-floorplan-enrichment",
        "captured_at": capture_time,
        "project_count": len(companion_projects),
        "floorplan_count": sum(len(project.get("floorplans", [])) for project in companion_projects),
        "projects_json_path": _repo_relative_string(projects_json_path),
        "project_summaries": project_summaries,
        "request_count_total": client.request_count,
    }
    _write_json(run_dir / "summary.json", summary)

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
