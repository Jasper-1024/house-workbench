from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from house_pipeline.browser_state import FangBrowserStateClient
from house_pipeline.city import resolve_fang_city_slug
from house_pipeline.fang_parsing import parse_fang_mobile_building_sales_html


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = (
    REPO_ROOT / "pipeline" / "artifacts" / "preserved_runs" / "fang-mobile-building-sales"
)
REQUEST_MODE_ANONYMOUS = "anonymous"
REQUEST_MODE_AUTHENTICATED = "authenticated"
ACCOUNT_ABNORMAL_MARKER = "检测到账号异常，请联系客服"


class AccountAbnormalDetectedError(RuntimeError):
    """Raised when Fang returns an account-abnormal page that should hard-stop the run."""


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Collect low-frequency authenticated Fang mobile houseprice pages and emit a "
            "building-sales companion JSON for backend import."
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
    parser.add_argument("--delay-seconds", type=float, default=30.0)
    parser.add_argument("--building-cooldown-every", type=int, default=0)
    parser.add_argument("--building-cooldown-seconds", type=float, default=0.0)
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
    (run_dir / "raw_pages" / "houseprice").mkdir(parents=True, exist_ok=True)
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


def _build_houseprice_url(*, city: str, newcode: str, dongid: str) -> str:
    return f"https://m.fang.com/xf/business/houseprice/{city}/{newcode}/{dongid}/"


def _build_project_detail_url(*, city: str, newcode: str) -> str:
    return f"https://m.fang.com/xf/{city}/{newcode}.htm"


def _build_sales_run_id(project_id: str, capture_time: str) -> str:
    compact = capture_time.replace("-", "").replace(":", "").replace("T", "").replace("Z", "")
    return f"{project_id}:sales-run:{compact}"


def _copy_building_identity(source: dict[str, Any]) -> dict[str, Any]:
    copied: dict[str, Any] = {}
    for key in [
        "building_id",
        "building_name",
        "dongid",
        "sales_status_url",
        "sort_order",
        "point_longitude_gcj02",
        "point_latitude_gcj02",
        "point_source",
        "model_relative_path",
        "model_source",
        "note",
    ]:
        if key in source:
            copied[key] = source[key]
    return copied


def _normalize_delay_seconds(value: float) -> float:
    return max(float(value), 0.0)


def _normalize_count(value: int) -> int:
    return max(int(value), 0)


def _resolve_target_city_slug(target: dict[str, Any], *, explicit_city: str | None) -> str:
    buildings = target.get("buildings")
    candidates: list[Any] = [
        target.get("project_detail_url"),
        target.get("fang_url"),
        target.get("origin_url"),
    ]
    if isinstance(buildings, list):
        for building in buildings:
            if not isinstance(building, dict):
                continue
            candidates.extend(
                [
                    building.get("page_url"),
                    building.get("sales_status_url"),
                    building.get("referer_url"),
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
        "collector": "fang-mobile-building-sales",
        "captured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "targets_json_path": str(targets_json_path),
        "browser_state_path": (
            str(runtime_browser_state_path) if runtime_browser_state_path is not None else None
        ),
        "requested_city": args.city,
        "request_mode": args.request_mode,
        "delay_seconds": _normalize_delay_seconds(args.delay_seconds),
        "building_cooldown_every": _normalize_count(args.building_cooldown_every),
        "building_cooldown_seconds": _normalize_delay_seconds(args.building_cooldown_seconds),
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
        page_delay_seconds=_normalize_delay_seconds(args.delay_seconds),
        image_delay_seconds=_normalize_delay_seconds(args.delay_seconds),
        timeout_seconds=max(args.timeout_seconds, 1.0),
    )

    companion_projects: list[dict[str, Any]] = []
    project_summaries: list[dict[str, Any]] = []
    capture_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for project_index, target in enumerate(targets):
        project_id = _clean_text(target.get("project_id"))
        newcode = _clean_text(target.get("newcode"))
        buildings = target.get("buildings")
        if project_id is None or newcode is None or not isinstance(buildings, list):
            continue
        resolved_city = _resolve_target_city_slug(target, explicit_city=args.city)

        source_artifact_path = _repo_relative_string(run_dir)
        project_buildings: list[dict[str, Any]] = []
        sales_run_buildings: list[dict[str, Any]] = []
        building_statuses: list[dict[str, Any]] = []
        building_success_count = 0
        building_failure_count = 0
        room_count = 0
        attempted_building_requests = 0
        processable_buildings = [
            item
            for item in buildings
            if isinstance(item, dict) and _clean_text(item.get("dongid")) is not None
        ]

        for building_index, building_target in enumerate(processable_buildings):
            building_name = _clean_text(building_target.get("building_name"))
            dongid = _clean_text(building_target.get("dongid"))
            if dongid is None:
                continue

            page_url = _clean_text(building_target.get("page_url")) or _build_houseprice_url(
                city=resolved_city,
                newcode=newcode,
                dongid=dongid,
            )
            referer_url = _clean_text(building_target.get("referer_url")) or _build_project_detail_url(
                city=resolved_city,
                newcode=newcode,
            )
            raw_path = run_dir / "raw_pages" / "houseprice" / newcode / f"{dongid}.html"
            building_summary_path = run_dir / "parsed" / f"{newcode}.{dongid}.building_summary.json"
            room_matrix_path = run_dir / "parsed" / f"{newcode}.{dongid}.room_matrix.json"

            stable_building = _copy_building_identity(building_target)
            if building_name is not None:
                stable_building.setdefault("building_name", building_name)
            stable_building.setdefault("dongid", dongid)
            stable_building["sales_status_url"] = page_url
            if "sort_order" not in stable_building:
                stable_building["sort_order"] = building_index

            try:
                response = client.get_html(page_url, referer=referer_url)
                raw_path.parent.mkdir(parents=True, exist_ok=True)
                raw_path.write_text(response.text, encoding="utf-8")

                parsed = parse_fang_mobile_building_sales_html(response.text, page_url=page_url)
                if parsed.get("has_account_abnormal"):
                    raise AccountAbnormalDetectedError(
                        f"{ACCOUNT_ABNORMAL_MARKER}: project_id={project_id}, "
                        f"newcode={newcode}, dongid={dongid}, page_url={page_url}"
                    )
                stable_building["building_name"] = (
                    _clean_text(parsed.get("building_name")) or stable_building.get("building_name")
                )
                stable_building["dongid"] = _clean_text(parsed.get("dongid")) or stable_building.get("dongid")

                room_records = []
                for room in parsed.get("room_cells", []):
                    if not isinstance(room, dict):
                        continue
                    room_records.append(
                        {
                            "building_name": room.get("building_name") or stable_building.get("building_name"),
                            "dongid": room.get("dongid") or stable_building.get("dongid"),
                            "unit_no": room.get("unit_no"),
                            "floor_no": room.get("floor_no"),
                            "room_no": room.get("room_no"),
                            "room_label": room.get("room_label"),
                            "status_color": room.get("status_color"),
                            "status_code": room.get("status_code"),
                            "building_area_text": room.get("building_area_text"),
                            "building_area_sqm": room.get("building_area_sqm"),
                            "source_hxid": room.get("source_hxid"),
                            "room_detail_url": room.get("room_detail_url"),
                            "source_html_path": _repo_relative_string(raw_path),
                        }
                    )

                building_summary = {
                    "project_id": project_id,
                    "newcode": newcode,
                    "building_name": stable_building.get("building_name"),
                    "dongid": stable_building.get("dongid"),
                    "sales_status_url": page_url,
                    "page_url": page_url,
                    "source_html_path": _repo_relative_string(raw_path),
                    "capture_time": capture_time,
                    "average_price_text": parsed.get("average_price_text"),
                    "average_price_yuan_per_sqm": parsed.get("average_price_yuan_per_sqm"),
                    "capture_date": parsed.get("capture_date"),
                    "status_legend": parsed.get("status_legend"),
                    "room_count": len(room_records),
                    "project_total_rooms": parsed.get("project_total_rooms"),
                    "page_message": parsed.get("page_message"),
                    "page_islogin": parsed.get("page_islogin"),
                    "page_userid": parsed.get("page_userid"),
                    "has_login_wall": parsed.get("has_login_wall"),
                    "has_account_abnormal": parsed.get("has_account_abnormal"),
                }
                _write_json(building_summary_path, building_summary)
                _write_json(room_matrix_path, room_records)

                sales_run_buildings.append(
                    {
                        "building_name": stable_building.get("building_name"),
                        "dongid": stable_building.get("dongid"),
                        "sales_status_url": stable_building.get("sales_status_url"),
                        "sort_order": stable_building.get("sort_order"),
                        "rooms": room_records,
                    }
                )
                building_statuses.append(
                    {
                        "building_name": stable_building.get("building_name"),
                        "dongid": stable_building.get("dongid"),
                        "sales_status_url": stable_building.get("sales_status_url"),
                        "status": "success",
                        "room_count": len(room_records),
                        "page_url": page_url,
                        "building_summary_path": _repo_relative_string(building_summary_path),
                        "room_matrix_path": _repo_relative_string(room_matrix_path),
                    }
                )
                building_success_count += 1
                room_count += len(room_records)
            except AccountAbnormalDetectedError:
                raise
            except Exception as exc:  # pragma: no cover - runtime collection only
                building_statuses.append(
                    {
                        "building_name": stable_building.get("building_name"),
                        "dongid": stable_building.get("dongid"),
                        "sales_status_url": stable_building.get("sales_status_url"),
                        "status": "error",
                        "error": str(exc),
                        "page_url": page_url,
                    }
                )
                building_failure_count += 1

            project_buildings.append(stable_building)
            attempted_building_requests += 1
            if (
                _normalize_count(args.building_cooldown_every) > 0
                and attempted_building_requests < len(processable_buildings)
                and attempted_building_requests % _normalize_count(args.building_cooldown_every) == 0
            ):
                time.sleep(_normalize_delay_seconds(args.building_cooldown_seconds))

        if building_success_count == 0:
            sales_run_status = "error"
        elif args.request_mode == REQUEST_MODE_ANONYMOUS:
            sales_run_status = "partial"
        elif building_failure_count == 0:
            sales_run_status = "success"
        else:
            sales_run_status = "partial"

        sales_run_id = _clean_text(target.get("sales_run_id")) or _build_sales_run_id(
            project_id,
            capture_time,
        )
        sales_run_record = {
            "sales_run_id": sales_run_id,
            "source_name": (
                "fang-mobile-sales-anonymous"
                if args.request_mode == REQUEST_MODE_ANONYMOUS
                else "fang-mobile-sales-authenticated"
            ),
            "capture_time": capture_time,
            "source_artifact_path": source_artifact_path,
            "status": sales_run_status,
            "note": (
                "Low-frequency anonymous Fang mobile houseprice bootstrap capture."
                if args.request_mode == REQUEST_MODE_ANONYMOUS
                else "Low-frequency authenticated Fang mobile houseprice completion capture."
            ),
            "building_count": len(sales_run_buildings),
            "room_count": room_count,
            "buildings": sales_run_buildings,
        }
        project_sales_run_path = run_dir / "parsed" / f"{newcode}.sales_run.json"
        _write_json(
            project_sales_run_path,
            {
                "project_id": project_id,
                "city": resolved_city,
                "newcode": newcode,
                "sales_run": sales_run_record,
                "building_statuses": building_statuses,
            },
        )

        companion_projects.append(
            {
                "project_id": project_id,
                "city": resolved_city,
                "buildings": project_buildings,
                "sales_runs": [sales_run_record],
            }
        )
        project_summaries.append(
            {
                "project_id": project_id,
                "city": resolved_city,
                "newcode": newcode,
                "sales_run_id": sales_run_id,
                "request_mode": args.request_mode,
                "status": sales_run_status,
                "building_count": len(project_buildings),
                "successful_building_count": building_success_count,
                "failed_building_count": building_failure_count,
                "attempted_building_request_count": attempted_building_requests,
                "room_count": room_count,
                "sales_run_path": _repo_relative_string(project_sales_run_path),
            }
        )

    projects_json_path = run_dir / "parsed" / "building-sales.projects.json"
    _write_json(projects_json_path, companion_projects)
    summary = {
        "collector": "fang-mobile-building-sales",
        "captured_at": capture_time,
        "request_mode": args.request_mode,
        "run_completeness": (
            "partial" if args.request_mode == REQUEST_MODE_ANONYMOUS else "complete"
        ),
        "project_count": len(companion_projects),
        "sales_run_count": sum(len(project.get("sales_runs", [])) for project in companion_projects),
        "building_count": sum(len(project.get("buildings", [])) for project in companion_projects),
        "room_count": sum(
            len(building.get("rooms", []))
            for project in companion_projects
            for sales_run in project.get("sales_runs", [])
            for building in sales_run.get("buildings", [])
        ),
        "projects_json_path": _repo_relative_string(projects_json_path),
        "project_summaries": project_summaries,
        "building_delay_seconds": _normalize_delay_seconds(args.delay_seconds),
        "building_cooldown_every": _normalize_count(args.building_cooldown_every),
        "building_cooldown_seconds": _normalize_delay_seconds(args.building_cooldown_seconds),
        "request_count_total": client.request_count,
    }
    _write_json(run_dir / "summary.json", summary)

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
