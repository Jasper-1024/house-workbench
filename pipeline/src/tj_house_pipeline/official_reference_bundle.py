from __future__ import annotations

import csv
import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


@dataclass
class OfficialReferenceGroupConfig:
    name: str
    paths: List[Path]


@dataclass
class OfficialReferenceBundleConfig:
    output_root: Path
    groups: List[OfficialReferenceGroupConfig]


def load_official_reference_bundle_config(path: str) -> OfficialReferenceBundleConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("official reference bundle config root must be a JSON object")

    output_root = Path(raw.get("output_root", "artifacts/official_reference_bundle"))
    if not output_root.is_absolute():
        output_root = (config_path.parent / output_root).resolve()

    groups: List[OfficialReferenceGroupConfig] = []
    for group_raw in raw.get("groups", []):
        if not isinstance(group_raw, dict):
            continue
        group_name = str(group_raw.get("name", "")).strip()
        if not group_name:
            continue
        resolved_paths: List[Path] = []
        for value in group_raw.get("paths", []):
            source_path = Path(str(value))
            if not source_path.is_absolute():
                source_path = (config_path.parent / source_path).resolve()
            resolved_paths.append(source_path)
        if not resolved_paths:
            raise ValueError(f"group '{group_name}' must contain at least one path")
        groups.append(OfficialReferenceGroupConfig(name=group_name, paths=resolved_paths))

    if not groups:
        raise ValueError("official reference bundle config must contain at least one group")

    return OfficialReferenceBundleConfig(output_root=output_root, groups=groups)


def build_official_reference_bundle(config_path: str) -> Dict[str, Any]:
    config = load_official_reference_bundle_config(config_path)
    for group in config.groups:
        for source_path in group.paths:
            if not source_path.exists():
                raise ValueError(f"configured reference path does not exist: {source_path}")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    resolved_config_path = run_dir / "bundle_config.resolved.json"
    manifest_path = run_dir / "manifest.json"
    summary_path = run_dir / "summary.json"

    resolved_config_path.write_text(
        json.dumps(
            {
                "output_root": str(config.output_root),
                "groups": [
                    {
                        "name": group.name,
                        "paths": [str(path) for path in group.paths],
                    }
                    for group in config.groups
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    manifest_entries: List[Dict[str, Any]] = []
    grouped_summary: Dict[str, Dict[str, Any]] = {}

    for group in config.groups:
        group_slug = _slugify(group.name)
        target_group_dir = run_dir / group_slug
        target_group_dir.mkdir(parents=True, exist_ok=True)

        group_entries: List[Dict[str, Any]] = []
        for index, source_path in enumerate(group.paths, start=1):
            target_path = target_group_dir / f"{index:02d}_{source_path.name}"
            if source_path.is_dir():
                shutil.copytree(source_path, target_path)
            else:
                shutil.copy2(source_path, target_path)

            entry = _build_manifest_entry(
                group_name=group.name,
                run_dir=run_dir,
                source_path=source_path,
                copied_path=target_path,
            )
            manifest_entries.append(entry)
            group_entries.append(entry)

        grouped_summary[group.name] = {
            "item_count": len(group_entries),
            "file_item_count": sum(1 for entry in group_entries if entry["kind"] == "file"),
            "directory_item_count": sum(1 for entry in group_entries if entry["kind"] == "directory"),
            "copied_size_bytes": sum(int(entry["copied_size_bytes"]) for entry in group_entries),
            "items": [
                {
                    "source_path": entry["source_path"],
                    "relative_copied_path": entry["relative_copied_path"],
                    "kind": entry["kind"],
                }
                for entry in group_entries
            ],
        }

    manifest_payload = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "entries": manifest_entries,
    }
    manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "output_root": str(config.output_root),
        "bundle_dir": str(run_dir),
        "group_count": len(config.groups),
        "preserved_item_count": len(manifest_entries),
        "manifest_path": str(manifest_path),
        "resolved_config_path": str(resolved_config_path),
        "groups": grouped_summary,
        "notes": [
            "This bundle is offline-only and is built from already-preserved local official artifacts.",
            "Official sources remain verification and permit-reference inputs, not the current Fang mainline.",
        ],
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def _slugify(value: str) -> str:
    cleaned = "".join(character if character.isalnum() else "_" for character in value.strip())
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return cleaned.strip("_").lower() or "group"


def _build_manifest_entry(
    *,
    group_name: str,
    run_dir: Path,
    source_path: Path,
    copied_path: Path,
) -> Dict[str, Any]:
    source_metrics = _collect_path_metrics(source_path)
    copied_metrics = _collect_path_metrics(copied_path)
    return {
        "group": group_name,
        "source_path": str(source_path),
        "copied_path": str(copied_path),
        "relative_copied_path": str(copied_path.relative_to(run_dir)),
        "kind": copied_metrics["kind"],
        "source_size_bytes": source_metrics["size_bytes"],
        "copied_size_bytes": copied_metrics["size_bytes"],
        "file_count": copied_metrics["file_count"],
        "details": copied_metrics["details"],
    }


def _collect_path_metrics(path: Path) -> Dict[str, Any]:
    if path.is_dir():
        file_count = 0
        total_bytes = 0
        for file_path in path.rglob("*"):
            if not file_path.is_file():
                continue
            file_count += 1
            total_bytes += file_path.stat().st_size
        return {
            "kind": "directory",
            "size_bytes": total_bytes,
            "file_count": file_count,
            "details": {
                "entry_count": len(list(path.iterdir())),
            },
        }

    details: Dict[str, Any] = {"suffix": path.suffix.lower()}
    suffix = path.suffix.lower()
    if suffix == ".json":
        details.update(_describe_json_file(path))
    elif suffix == ".jsonl":
        details["line_count"] = _count_nonempty_lines(path)
    elif suffix == ".csv":
        details["row_count"] = _count_csv_rows(path)

    return {
        "kind": "file",
        "size_bytes": path.stat().st_size,
        "file_count": 1,
        "details": details,
    }


def _describe_json_file(path: Path) -> Dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"json_type": "invalid"}

    if isinstance(payload, list):
        return {"json_type": "list", "top_level_count": len(payload)}
    if isinstance(payload, dict):
        return {"json_type": "dict", "top_level_count": len(payload)}
    return {"json_type": type(payload).__name__}


def _count_nonempty_lines(path: Path) -> int:
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _count_csv_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        row_count = 0
        for index, _ in enumerate(reader):
            if index == 0:
                continue
            row_count += 1
    return row_count
