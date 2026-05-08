from __future__ import annotations

import argparse
import json
from pathlib import Path

from tj_house_pipeline.hedong_fang_demo_dataset import (
    HedongFangDemoDatasetConfig,
    build_hedong_fang_demo_dataset,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECTS_JSON = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "fang-hedong-a77-browser-experiment"
    / "20260330T061415Z"
    / "hedong_a77_projects.json"
)
DEFAULT_ROOM_PREVIEW_JSON = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "fang-hedong-room-preview"
    / "20260330T071835Z"
    / "hedong_room_preview_projects.json"
)
DEFAULT_ALBUM_PROJECTS_JSON = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "fang-hedong-album-media"
    / "LATEST"
    / "hedong_album_projects.json"
)
DEFAULT_FLOORPLAN_PROJECTS_JSON = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "fang-hedong-floorplan-details"
    / "LATEST"
    / "hedong_floorplan_detail_projects.json"
)
DEFAULT_DELIVERY_PROJECTS_JSON = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "fang-hedong-delivery-details"
    / "LATEST"
    / "hedong_delivery_detail_projects.json"
)
DEFAULT_OUTPUT_JSON = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "hedong-fang-demo-projects.json"
)
DEFAULT_OUTPUT_CSV = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "hedong-fang-demo-projects.csv"
)
DEFAULT_MEDIA_ROOT = REPO_ROOT / "tj-house-runtime" / "state" / "media"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the tracked Hedong Fang demo dataset.")
    parser.add_argument("--projects-json", default=str(DEFAULT_PROJECTS_JSON))
    parser.add_argument("--room-preview-json", default=str(DEFAULT_ROOM_PREVIEW_JSON))
    parser.add_argument("--album-projects-json", default=str(DEFAULT_ALBUM_PROJECTS_JSON))
    parser.add_argument("--floorplan-projects-json", default=str(DEFAULT_FLOORPLAN_PROJECTS_JSON))
    parser.add_argument("--delivery-projects-json", default=str(DEFAULT_DELIVERY_PROJECTS_JSON))
    parser.add_argument("--output-json", default=str(DEFAULT_OUTPUT_JSON))
    parser.add_argument("--output-csv", default=str(DEFAULT_OUTPUT_CSV))
    parser.add_argument("--media-root", default=str(DEFAULT_MEDIA_ROOT))
    parser.add_argument("--media-url-prefix", default="/media/hedong-fang-demo")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    summary = build_hedong_fang_demo_dataset(
        HedongFangDemoDatasetConfig(
            projects_json_path=Path(args.projects_json).expanduser().resolve(),
            room_preview_json_path=Path(args.room_preview_json).expanduser().resolve(),
            album_projects_json_path=_resolve_optional_input(args.album_projects_json),
            floorplan_projects_json_path=_resolve_optional_input(args.floorplan_projects_json),
            delivery_projects_json_path=_resolve_optional_input(args.delivery_projects_json),
            output_json_path=Path(args.output_json).expanduser().resolve(),
            output_csv_path=Path(args.output_csv).expanduser().resolve(),
            media_root=Path(args.media_root).expanduser().resolve(),
            media_url_prefix=str(args.media_url_prefix),
        )
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def _resolve_optional_input(value: str | None) -> Path | None:
    text = str(value or "").strip()
    if not text:
        return None
    path = Path(text).expanduser()
    normalized = path.as_posix()
    if "/LATEST/" not in normalized:
        return path.resolve()

    parent_text, _, child_text = normalized.partition("/LATEST/")
    repo_root = Path(parent_text)
    if not repo_root.exists():
        return None
    runs = sorted([item for item in repo_root.iterdir() if item.is_dir()])
    if not runs:
        return None
    latest_run = runs[-1]
    return latest_run / child_text


if __name__ == "__main__":
    main()
