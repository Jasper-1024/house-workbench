from __future__ import annotations

import argparse
import csv
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from tj_house_pipeline.fang_parsing import (
    extract_hxid_from_fang_floorplan_url,
    parse_fang_detail_html,
    parse_fang_floorplan_detail_html,
)


@dataclass
class FangBrowserStateClient:
    storage_state_path: Path
    delay_seconds: float
    timeout_seconds: float

    def __post_init__(self) -> None:
        state = json.loads(self.storage_state_path.read_text(encoding="utf-8"))
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/135.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            }
        )
        for cookie in state.get("cookies", []):
            self._session.cookies.set(
                cookie["name"],
                cookie["value"],
                domain=cookie["domain"],
                path=cookie.get("path", "/"),
            )
        self._last_request_at = 0.0

    def get_html(self, url: str, *, referer: str | None = None) -> requests.Response:
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if self._last_request_at and elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

        headers = {"Referer": referer} if referer else {}
        response = self._session.get(url, headers=headers, timeout=self.timeout_seconds)
        response.encoding = response.encoding or "utf-8"
        self._last_request_at = time.monotonic()
        response.raise_for_status()
        return response


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect Fang Hedong floorplan detail pages with low-frequency browser-state cookies."
    )
    parser.add_argument("--projects-json", required=True)
    parser.add_argument("--browser-state", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--delay-seconds", type=float, default=2.2)
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    parser.add_argument("--limit", type=int, default=0)
    return parser.parse_args()


def _load_projects(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("projects json must contain a list")
    return [item for item in payload if isinstance(item, dict)]


def _build_run_dir(output_root: Path) -> Path:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = output_root / run_id
    (run_dir / "raw_pages" / "floorplan_detail").mkdir(parents=True, exist_ok=True)
    (run_dir / "parsed").mkdir(parents=True, exist_ok=True)
    return run_dir


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            serialized = {}
            for key, value in row.items():
                serialized[key] = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
            writer.writerow(serialized)


def _repo_relative_string(path: Path) -> str:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        return str(path.resolve().relative_to(repo_root))
    except ValueError:
        return str(path.resolve())


def main() -> None:
    args = _parse_args()
    projects_json = Path(args.projects_json).expanduser().resolve()
    browser_state = Path(args.browser_state).expanduser().resolve()
    output_root = Path(args.output_root).expanduser().resolve()

    projects = _load_projects(projects_json)
    if args.limit and args.limit > 0:
        projects = projects[: args.limit]

    run_dir = _build_run_dir(output_root)
    client = FangBrowserStateClient(
        storage_state_path=browser_state,
        delay_seconds=max(args.delay_seconds, 0.0),
        timeout_seconds=max(args.timeout_seconds, 1.0),
    )

    rows: list[dict[str, Any]] = []
    for project in projects:
        newcode = str(project.get("newcode") or "").strip()
        title = str(project.get("title") or "").strip()
        origin_url = str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm").strip()
        detail_path = Path(str(project.get("detail_path") or "")).expanduser().resolve()
        row: dict[str, Any] = {
            "newcode": newcode or None,
            "title": title or None,
            "origin_url": origin_url or None,
            "floorplan_detail_status": None,
            "detail_page_count": 0,
            "detail_success_count": 0,
            "detail_failure_count": 0,
            "price_total_count": 0,
            "building_distribution_count": 0,
            "floorplan_detail_manifest_path": None,
        }

        try:
            if not detail_path.is_file():
                raise FileNotFoundError(f"missing detail_path: {detail_path}")

            detail = parse_fang_detail_html(
                detail_path.read_text(encoding="utf-8", errors="ignore"),
                detail_url=origin_url,
            )
            layouts = detail.get("layouts") if isinstance(detail.get("layouts"), list) else []

            floorplans: list[dict[str, Any]] = []
            detail_page_count = 0
            success_count = 0
            failure_count = 0
            price_total_count = 0
            building_distribution_count = 0
            for index, layout in enumerate(layouts):
                detail_page_url = str(layout.get("detail_page_url") or "").strip()
                hxid = extract_hxid_from_fang_floorplan_url(detail_page_url)
                item: dict[str, Any] = {
                    "sort_order": index,
                    "layout_name": layout.get("layout_name"),
                    "layout_structure": layout.get("layout_structure"),
                    "layout_area_text": layout.get("layout_area_text"),
                    "layout_area_sqm": layout.get("layout_area_sqm"),
                    "detail_page_url": detail_page_url or None,
                    "hxid": hxid,
                    "detail_status": None,
                    "detail_error": None,
                    "detail_path": None,
                }
                if not detail_page_url:
                    item["detail_status"] = "missing_detail_page_url"
                    failure_count += 1
                    floorplans.append(item)
                    continue

                detail_page_count += 1
                raw_name = f"{hxid or f'layout_{index + 1:02d}'}.html"
                raw_path = run_dir / "raw_pages" / "floorplan_detail" / newcode / raw_name
                try:
                    response = client.get_html(detail_page_url, referer=origin_url)
                    raw_path.parent.mkdir(parents=True, exist_ok=True)
                    raw_path.write_text(response.text, encoding="utf-8")
                    parsed = parse_fang_floorplan_detail_html(response.text, detail_url=detail_page_url)
                    parsed_path = run_dir / "parsed" / f"{newcode}.{hxid or index}.floorplan_detail.json"
                    _write_json(parsed_path, parsed)
                    item.update(parsed)
                    item["detail_status"] = "success"
                    item["detail_path"] = str(raw_path)
                    success_count += 1
                    if parsed.get("price_total_text"):
                        price_total_count += 1
                    if parsed.get("building_distribution_text"):
                        building_distribution_count += 1
                except Exception as exc:  # pragma: no cover - exercised in runtime data collection
                    item["detail_status"] = "error"
                    item["detail_error"] = str(exc)
                    failure_count += 1
                floorplans.append(item)

            manifest = {
                "newcode": newcode or None,
                "title": title or None,
                "origin_url": origin_url or None,
                "floorplan_count": len(floorplans),
                "floorplans": floorplans,
            }
            manifest_path = run_dir / "parsed" / f"{newcode}.floorplan_detail_manifest.json"
            _write_json(manifest_path, manifest)

            row["detail_page_count"] = detail_page_count
            row["detail_success_count"] = success_count
            row["detail_failure_count"] = failure_count
            row["price_total_count"] = price_total_count
            row["building_distribution_count"] = building_distribution_count
            row["floorplan_detail_manifest_path"] = str(manifest_path)
            if detail_page_count == 0:
                row["floorplan_detail_status"] = "missing"
            elif failure_count == 0:
                row["floorplan_detail_status"] = "success"
            elif success_count > 0:
                row["floorplan_detail_status"] = "partial"
            else:
                row["floorplan_detail_status"] = "error"
        except Exception as exc:  # pragma: no cover - exercised in runtime data collection
            row["floorplan_detail_status"] = f"error:{exc}"

        rows.append(row)

    json_path = run_dir / "hedong_floorplan_detail_projects.json"
    csv_path = run_dir / "hedong_floorplan_detail_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "project_count": len(rows),
        "success_count": sum(1 for row in rows if row.get("floorplan_detail_status") == "success"),
        "detail_page_count": sum(int(row.get("detail_page_count") or 0) for row in rows),
        "detail_success_count": sum(int(row.get("detail_success_count") or 0) for row in rows),
        "detail_failure_count": sum(int(row.get("detail_failure_count") or 0) for row in rows),
        "price_total_count": sum(int(row.get("price_total_count") or 0) for row in rows),
        "building_distribution_count": sum(
            int(row.get("building_distribution_count") or 0) for row in rows
        ),
        "run_dir": _repo_relative_string(run_dir),
        "projects_json": _repo_relative_string(json_path),
        "projects_csv": _repo_relative_string(csv_path),
    }
    _write_json(run_dir / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
