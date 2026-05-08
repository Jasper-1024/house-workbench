from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FirstWaveFangInput:
    slug: str
    path: Path


@dataclass(frozen=True)
class FirstWaveFangMainlineConfig:
    inputs: tuple[FirstWaveFangInput, ...]
    output_json: Path
    output_csv: Path


def load_first_wave_fang_mainline_config(path: str) -> FirstWaveFangMainlineConfig:
    config_path = Path(path).expanduser().resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("first-wave Fang mainline config root must be a JSON object")

    inputs_raw = raw.get("inputs")
    if not isinstance(inputs_raw, list) or not inputs_raw:
        raise ValueError("inputs must be a non-empty JSON list")

    inputs: list[FirstWaveFangInput] = []
    for item in inputs_raw:
        if not isinstance(item, dict):
            raise ValueError("each input config item must be a JSON object")
        slug = str(item.get("slug") or "").strip()
        source_path = _resolve_path(config_path, item.get("path"))
        if not slug:
            raise ValueError("each input must define a non-empty slug")
        if not source_path.is_file():
            raise ValueError(f"input path does not exist: {source_path}")
        inputs.append(FirstWaveFangInput(slug=slug, path=source_path))

    return FirstWaveFangMainlineConfig(
        inputs=tuple(inputs),
        output_json=_resolve_path(config_path, raw.get("output_json")),
        output_csv=_resolve_path(config_path, raw.get("output_csv")),
    )


def build_first_wave_fang_mainline(config_path: str) -> dict[str, Any]:
    config = load_first_wave_fang_mainline_config(config_path)

    merged_rows: list[dict[str, Any]] = []
    district_item_counts: dict[str, int] = {}
    seen_project_ids: dict[str, str] = {}

    for dataset_input in config.inputs:
        rows = _load_json_list(dataset_input.path)
        district_item_counts[dataset_input.slug] = len(rows)
        for row in rows:
            project_id = str(row.get("project_id") or "").strip()
            if not project_id:
                raise ValueError(f"{dataset_input.path} contains a row without project_id")
            if project_id in seen_project_ids:
                raise ValueError(
                    f"duplicate project_id detected: {project_id} "
                    f"({seen_project_ids[project_id]} vs {dataset_input.slug})"
                )
            seen_project_ids[project_id] = dataset_input.slug
            merged_rows.append(row)

    config.output_json.parent.mkdir(parents=True, exist_ok=True)
    config.output_csv.parent.mkdir(parents=True, exist_ok=True)
    _write_json(config.output_json, merged_rows)
    _write_csv(config.output_csv, merged_rows)

    return {
        "input_count": len(config.inputs),
        "input_paths": [str(item.path) for item in config.inputs],
        "output_json": str(config.output_json),
        "output_csv": str(config.output_csv),
        "project_count": len(merged_rows),
        "district_item_counts": district_item_counts,
    }


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError(f"{path} must contain a JSON list")

    rows: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError(f"{path} must contain only JSON objects")
        rows.append(item)
    return rows


def _write_json(path: Path, payload: Any) -> None:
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


def _resolve_path(config_path: Path, value: Any) -> Path:
    if not value:
        raise ValueError("missing required path value")

    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = (config_path.parent / path).resolve()
    return path.resolve()
