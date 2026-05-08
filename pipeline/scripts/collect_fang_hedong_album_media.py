from __future__ import annotations

import argparse
import csv
import json
import mimetypes
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from tj_house_pipeline.fang_parsing import parse_fang_album_html


@dataclass
class FangBrowserStateClient:
    storage_state_path: Path
    page_delay_seconds: float
    image_delay_seconds: float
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
        self._sleep_if_needed(self.page_delay_seconds)
        headers = {"Referer": referer} if referer else {}
        response = self._session.get(url, headers=headers, timeout=self.timeout_seconds)
        response.encoding = response.encoding or "utf-8"
        response.raise_for_status()
        self._last_request_at = time.monotonic()
        return response

    def download_file(self, url: str, destination: Path, *, referer: str | None = None) -> str:
        self._sleep_if_needed(self.image_delay_seconds)
        headers = {"Referer": referer} if referer else {}
        with self._session.get(url, headers=headers, timeout=self.timeout_seconds, stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=65536):
                    if chunk:
                        handle.write(chunk)
        self._last_request_at = time.monotonic()
        return content_type

    def _sleep_if_needed(self, delay_seconds: float) -> None:
        delay_seconds = max(delay_seconds, 0.0)
        if delay_seconds <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if self._last_request_at and elapsed < delay_seconds:
            time.sleep(delay_seconds - elapsed)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect Fang Hedong album pages and media.")
    parser.add_argument("--projects-json", required=True)
    parser.add_argument("--browser-state", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--page-delay-seconds", type=float, default=2.2)
    parser.add_argument("--image-delay-seconds", type=float, default=0.35)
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
    (run_dir / "raw_pages" / "album").mkdir(parents=True, exist_ok=True)
    (run_dir / "parsed").mkdir(parents=True, exist_ok=True)
    (run_dir / "photos").mkdir(parents=True, exist_ok=True)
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
            serialized: dict[str, Any] = {}
            for key, value in row.items():
                serialized[key] = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
            writer.writerow(serialized)


def _slugify(value: Any) -> str:
    text = "".join(char if char.isalnum() or char in {"_", "-"} or "\u4e00" <= char <= "\u9fff" else "_" for char in str(value or ""))
    text = "_".join(part for part in text.split("_") if part)
    return text[:80] or "item"


def _guess_extension(url: str, content_type: str | None = None) -> str:
    path = urlparse(url).path
    suffix = Path(path).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        return suffix
    guessed = mimetypes.guess_extension(content_type or "", strict=False)
    return guessed or ".jpg"


def _repo_relative_string(path: Path) -> str:
    repo_root = Path(__file__).resolve().parents[2]
    try:
        return str(path.resolve().relative_to(repo_root))
    except ValueError:
        return str(path.resolve())


def _collect_page(
    *,
    client: FangBrowserStateClient,
    url: str,
    referer: str | None,
    raw_path: Path,
) -> dict[str, Any]:
    response = client.get_html(url, referer=referer)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(response.text, encoding="utf-8")
    return parse_fang_album_html(response.text, page_url=url)


def _build_manifest(
    *,
    project: dict[str, Any],
    pages_by_category: dict[str, dict[str, Any]],
    run_dir: Path,
    client: FangBrowserStateClient,
) -> dict[str, Any]:
    newcode = str(project.get("newcode") or "").strip()
    title = str(project.get("title") or "").strip()
    photos: list[dict[str, Any]] = []

    for category_code, payload in pages_by_category.items():
        category_name = str(payload.get("current_category_name") or category_code).strip() or category_code
        category_segment = f"{category_code}_{_slugify(category_name)}"
        page_url = str(payload.get("page_url") or "").strip() or None
        items = payload.get("images") if isinstance(payload.get("images"), list) else []
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            source_url = str(item.get("image_url") or "").strip()
            target_path = None
            download_status = "missing_image_url"
            error = None
            if source_url:
                extension = _guess_extension(source_url)
                target_path = (
                    run_dir
                    / "photos"
                    / newcode
                    / category_segment
                    / f"{index:02d}{extension}"
                )
                try:
                    client.download_file(
                        source_url,
                        target_path,
                        referer=str(item.get("detail_page_url") or page_url or project.get("origin_url") or ""),
                    )
                    download_status = "success"
                except Exception as exc:  # pragma: no cover - exercised in runtime data collection
                    error = str(exc)
                    download_status = "error"

            photos.append(
                {
                    "category_code": category_code,
                    "category_name": category_name,
                    "sort_order": item.get("sort_order"),
                    "title": item.get("title"),
                    "page_url": page_url,
                    "detail_page_url": item.get("detail_page_url"),
                    "thumbnail_url": item.get("thumbnail_url"),
                    "source_image_url": source_url or None,
                    "download_status": download_status,
                    "download_error": error,
                    "download_path": str(target_path) if target_path is not None else None,
                }
            )

    categories = []
    declared_category_count = 0
    declared_photo_count = 0
    for payload in pages_by_category.values():
        declared_category_count = max(
            declared_category_count,
            int(payload.get("category_count") or 0),
        )
        for category in payload.get("categories") if isinstance(payload.get("categories"), list) else []:
            if not isinstance(category, dict):
                continue
            code = str(category.get("category_code") or "").strip()
            if code and not any(existing.get("category_code") == code for existing in categories):
                categories.append(category)
                if isinstance(category.get("declared_count"), int):
                    declared_photo_count += int(category["declared_count"])

    return {
        "newcode": newcode,
        "title": title or None,
        "album_url": f"https://tj.newhouse.fang.com/loupan/{newcode}/photo/",
        "categories": categories,
        "declared_category_count": declared_category_count,
        "declared_photo_count": declared_photo_count,
        "photo_count": len(photos),
        "photos": photos,
    }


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
        page_delay_seconds=max(args.page_delay_seconds, 0.0),
        image_delay_seconds=max(args.image_delay_seconds, 0.0),
        timeout_seconds=max(args.timeout_seconds, 1.0),
    )

    rows: list[dict[str, Any]] = []
    for project in projects:
        newcode = str(project.get("newcode") or "").strip()
        title = str(project.get("title") or "").strip()
        origin_url = str(project.get("origin_url") or f"https://tj.newhouse.fang.com/loupan/{newcode}.htm").strip()
        album_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/photo/"
        project_raw_root = run_dir / "raw_pages" / "album" / newcode
        row: dict[str, Any] = {
            "newcode": newcode or None,
            "title": title or None,
            "origin_url": origin_url or None,
            "album_url": album_url,
            "album_status": None,
            "album_root_path": None,
            "album_manifest_path": None,
            "declared_category_count": 0,
            "category_count": 0,
            "declared_photo_count": 0,
            "photo_item_count": 0,
            "download_success_count": 0,
            "download_failure_count": 0,
            "downloaded_photo_count": 0,
            "category_names": [],
        }

        try:
            root_path = project_raw_root / "album.html"
            root_parsed = _collect_page(
                client=client,
                url=album_url,
                referer=origin_url,
                raw_path=root_path,
            )
            _write_json(run_dir / "parsed" / f"{newcode}.album_root.json", root_parsed)
            row["album_root_path"] = str(root_path)

            pages_by_category: dict[str, dict[str, Any]] = {}
            current_code = str(root_parsed.get("current_category_code") or "").strip()
            if current_code:
                pages_by_category[current_code] = root_parsed

            for category in root_parsed.get("categories") if isinstance(root_parsed.get("categories"), list) else []:
                if not isinstance(category, dict):
                    continue
                category_code = str(category.get("category_code") or "").strip()
                category_url = str(category.get("url") or "").strip()
                if not category_code or not category_url or category_code in pages_by_category:
                    continue
                page_path = project_raw_root / f"list_{category_code}.html"
                category_parsed = _collect_page(
                    client=client,
                    url=category_url,
                    referer=album_url,
                    raw_path=page_path,
                )
                _write_json(run_dir / "parsed" / f"{newcode}.list_{category_code}.json", category_parsed)
                pages_by_category[category_code] = category_parsed

            manifest = _build_manifest(
                project=project,
                pages_by_category=pages_by_category,
                run_dir=run_dir,
                client=client,
            )
            manifest_path = run_dir / "parsed" / f"{newcode}.album_manifest.json"
            _write_json(manifest_path, manifest)

            photos = manifest.get("photos") if isinstance(manifest.get("photos"), list) else []
            row["album_status"] = "success"
            row["album_manifest_path"] = str(manifest_path)
            row["declared_category_count"] = manifest.get("declared_category_count")
            row["category_count"] = len(manifest.get("categories") if isinstance(manifest.get("categories"), list) else [])
            row["declared_photo_count"] = manifest.get("declared_photo_count")
            row["photo_item_count"] = len(photos)
            row["download_success_count"] = sum(
                1 for item in photos if isinstance(item, dict) and item.get("download_status") == "success"
            )
            row["download_failure_count"] = sum(
                1 for item in photos if isinstance(item, dict) and item.get("download_status") == "error"
            )
            row["downloaded_photo_count"] = row["download_success_count"]
            row["category_names"] = [
                category.get("category_name")
                for category in manifest.get("categories")
                if isinstance(category, dict)
            ]
        except Exception as exc:  # pragma: no cover - exercised in runtime data collection
            row["album_status"] = f"error:{exc}"

        rows.append(row)

    json_path = run_dir / "hedong_album_projects.json"
    csv_path = run_dir / "hedong_album_projects.csv"
    _write_json(json_path, rows)
    _write_csv(csv_path, rows)

    summary = {
        "project_count": len(rows),
        "success_count": sum(1 for row in rows if row.get("album_status") == "success"),
        "photo_item_count": sum(int(row.get("photo_item_count") or 0) for row in rows),
        "download_success_count": sum(int(row.get("download_success_count") or 0) for row in rows),
        "download_failure_count": sum(int(row.get("download_failure_count") or 0) for row in rows),
        "run_dir": str(run_dir),
        "projects_json": str(json_path),
        "projects_csv": str(csv_path),
    }
    _write_json(run_dir / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
