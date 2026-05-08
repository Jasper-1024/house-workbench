from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from tj_house_pipeline.first_wave_fang_mainline import (
    build_first_wave_fang_mainline,
    load_first_wave_fang_mainline_config,
)


def _write_dataset(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def test_load_first_wave_fang_mainline_config_resolves_paths(tmp_path: Path) -> None:
    dataset_path = tmp_path / "hedong.json"
    _write_dataset(dataset_path, [{"project_id": "demo-1"}])
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "inputs": [
                    {"slug": "hedong", "path": "./hedong.json"},
                ],
                "output_json": "./merged.json",
                "output_csv": "./merged.csv",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    config = load_first_wave_fang_mainline_config(str(config_path))

    assert config.inputs[0].slug == "hedong"
    assert config.inputs[0].path == dataset_path.resolve()
    assert config.output_json == (tmp_path / "merged.json").resolve()
    assert config.output_csv == (tmp_path / "merged.csv").resolve()


def test_build_first_wave_fang_mainline_merges_datasets_and_writes_outputs(tmp_path: Path) -> None:
    hedong_path = tmp_path / "hedong.json"
    nankai_path = tmp_path / "nankai.json"
    _write_dataset(hedong_path, [{"project_id": "demo-1", "display_name": "项目一", "district": "河东区"}])
    _write_dataset(nankai_path, [{"project_id": "demo-2", "display_name": "项目二", "district": "南开区"}])
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "inputs": [
                    {"slug": "hedong", "path": "./hedong.json"},
                    {"slug": "nankai", "path": "./nankai.json"},
                ],
                "output_json": "./merged.json",
                "output_csv": "./merged.csv",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    summary = build_first_wave_fang_mainline(str(config_path))

    output_json = tmp_path / "merged.json"
    output_csv = tmp_path / "merged.csv"
    merged_rows = json.loads(output_json.read_text(encoding="utf-8"))
    with output_csv.open("r", encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))

    assert summary["project_count"] == 2
    assert summary["district_item_counts"] == {"hedong": 1, "nankai": 1}
    assert [row["project_id"] for row in merged_rows] == ["demo-1", "demo-2"]
    assert len(csv_rows) == 2
    assert csv_rows[1]["district"] == "南开区"


def test_build_first_wave_fang_mainline_rejects_duplicate_project_id(tmp_path: Path) -> None:
    _write_dataset(tmp_path / "hedong.json", [{"project_id": "dup-1", "district": "河东区"}])
    _write_dataset(tmp_path / "nankai.json", [{"project_id": "dup-1", "district": "南开区"}])
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "inputs": [
                    {"slug": "hedong", "path": "./hedong.json"},
                    {"slug": "nankai", "path": "./nankai.json"},
                ],
                "output_json": "./merged.json",
                "output_csv": "./merged.csv",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="duplicate project_id"):
        build_first_wave_fang_mainline(str(config_path))
