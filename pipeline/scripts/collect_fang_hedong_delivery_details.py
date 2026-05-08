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
    parse_fang_delivery_detail_html,
    parse_fang_detail_html,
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
        description="Collect Fang Hedong delivery-detail pages with low-frequency browser-state cookies."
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
    (run_dir / "raw_pages" / "housedetail").mkdir(parents=True, exist_ok=True)
    (run_dir / "raw_pages" / "delivery_detail").mkdir(parents=True, exist_ok=True)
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
        row: dict[str, Any] = {
            "newcode": newcode or None,
            "title": title or None,
            "origin_url": origin_url or None,
            "housedetail_url": f"https://tj.newhouse.fang.com/loupan/{newcode}/housedetail.htm" if newcode else None,
            "housedetail_path": None,
            "finish_detail_url": None,
            "delivery_detail_status": None,
            "delivery_detail_error": None,
            "finish_date": None,
            "finish_date_text": None,
            "finish_buildings_text": None,
            "finish_detail_text": None,
            "delivery_detail_path": None,
            "delivery_detail_parsed_path": None,
        }

        try:
            housedetail_url = str(row.get("housedetail_url") or "").strip()
            if not housedetail_url:
                raise ValueError("missing housedetail_url")

            housedetail_path = run_dir / "raw_pages" / "housedetail" / f"{newcode}.html"
            housedetail_response = client.get_html(housedetail_url, referer=origin_url or None)
            housedetail_path.write_text(housedetail_response.text, encoding="utf-8")
            row["housedetail_path"] = str(housedetail_path)

            detail = parse_fang_detail_html(
                housedetail_response.text,
                detail_url=housedetail_url,
            )
            finish_detail_url = str(detail.get("finish_detail_url") or "").strip()
            row["finish_detail_url"] = finish_detail_url or None
            if not finish_detail_url:
                row["delivery_detail_status"] = "missing"
                row["finish_date"] = detail.get("finish_date")
                row["finish_date_text"] = detail.get("finish_date_text")
                rows.append(row)
                continue

            raw_path = run_dir / "raw_pages" / "delivery_detail" / f"{newcode}.html"
            response = client.get_html(finish_detail_url, referer=housedetail_url)
            raw_path.write_text(response.text, encoding="utf-8")
            parsed = parse_fang_delivery_detail_html(response.text, detail_url=finish_detail_url)
            parsed_path = run_dir / "parsed" / f"{newcode}.delivery_detail.json"
            _write_json(parsed_path, parsed)

            row["delivery_detail_status"] = "success"
            row["finish_date"] = parsed.get("finish_date")
            row["finish_date_text"] = parsed.get("finish_date_text")
            row["finish_buildings_text"] = parsed.get("finish_buildings_text")
            row["finish_detail_text"] = parsed.get("finish_detail_text")
            row["delivery_detail_path"] = str(raw_path)
            row["delivery_detail_parsed_path"] = str(parsed_path)
        except Exception as exc:  # pragma: no cover - exercised in runtime data collection
            row["delivery_detail_status"] = "error"
            row["delivery_detail_error"] = str(exc)

        rows.append(row)

    json_path = run_dir / "hedong_delivery_detail_projects.json"
    csv_path = run_dir / "hedong_delivery_detail_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "project_count": len(rows),
        "success_count": sum(1 for row in rows if row.get("delivery_detail_status") == "success"),
        "missing_count": sum(1 for row in rows if row.get("delivery_detail_status") == "missing"),
        "error_count": sum(1 for row in rows if row.get("delivery_detail_status") == "error"),
        "output_json_path": str(json_path),
        "output_csv_path": str(csv_path),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
