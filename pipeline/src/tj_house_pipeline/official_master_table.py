from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List


BUILDING_SUFFIX_RE = re.compile(
    r"(?:[0-9一二三四五六七八九十百]+(?:[-、,，及和][0-9一二三四五六七八九十百]+)*)号楼$"
)


@dataclass
class OfficialMasterTableConfig:
    output_root: Path
    official_listing_paths: List[Path]
    project_limit: int
    usage_type_values: List[str]
    usage_match_mode: str
    exclude_keywords: List[str]
    dedupe_building_suffix: bool


def build_official_master_table(config_path: str) -> Dict[str, Any]:
    config = load_official_master_table_config(config_path)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    source_records = _load_official_records(config.official_listing_paths)
    filtered_records = [
        record
        for record in source_records
        if _matches_residential_scope(
            row=record["data"],
            usage_type_values=config.usage_type_values,
            usage_match_mode=config.usage_match_mode,
            exclude_keywords=config.exclude_keywords,
        )
    ]

    grouped = _group_records(filtered_records, dedupe_building_suffix=config.dedupe_building_suffix)
    candidates = list(grouped.values())
    candidates.sort(
        key=lambda item: (
            item["latest_issue_date"] or "",
            item["permit_count"],
            item["development_name"],
        ),
        reverse=True,
    )
    if config.project_limit > 0:
        candidates = candidates[:config.project_limit]

    selected_project_keys = {candidate["project_key"] for candidate in candidates}
    selected_records = [
        record
        for record in filtered_records
        if _project_key_for_record(record["data"], dedupe_building_suffix=config.dedupe_building_suffix)
        in selected_project_keys
    ]

    master_json_path = run_dir / "official_master_projects.json"
    master_csv_path = run_dir / "official_master_projects.csv"
    selected_jsonl_path = run_dir / "selected_listing_records.jsonl"
    selected_index_csv_path = run_dir / "selected_listing_record_index.csv"
    summary_path = run_dir / "selection_summary.json"

    master_json_path.write_text(
        json.dumps(candidates, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_master_csv(master_csv_path, candidates)
    _write_selected_jsonl(selected_jsonl_path, selected_records)
    _write_selected_index_csv(selected_index_csv_path, selected_records, config.dedupe_building_suffix)

    summary = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "source_listing_paths": [str(path) for path in config.official_listing_paths],
        "source_rows_scanned": len(source_records),
        "matched_rows": len(filtered_records),
        "selected_project_count": len(candidates),
        "selected_listing_record_count": len(selected_records),
        "selection_rule": {
            "usage_type_values": config.usage_type_values,
            "usage_match_mode": config.usage_match_mode,
            "exclude_keywords": config.exclude_keywords,
            "project_limit": config.project_limit,
            "dedupe_building_suffix": config.dedupe_building_suffix,
        },
        "output_files": {
            "official_master_projects_json": str(master_json_path),
            "official_master_projects_csv": str(master_csv_path),
            "selected_listing_records_jsonl": str(selected_jsonl_path),
            "selected_listing_record_index_csv": str(selected_index_csv_path),
        },
        "notes": [
            "The master table is project-level and groups multiple building-level permits back to one development.",
            "Original selected listing wrappers are preserved verbatim in selected_listing_records.jsonl.",
            "Source encrypted raw response pages remain under each original encrypted_official run directory.",
        ],
    }
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


def load_official_master_table_config(path: str) -> OfficialMasterTableConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("official master table config root must be a JSON object")

    output_root = Path(raw.get("output_root", "artifacts/official_master_table"))
    if not output_root.is_absolute():
        output_root = (config_path.parent / output_root).resolve()

    listing_paths = []
    for value in raw.get("official_listing_paths", []):
        listing_path = Path(value)
        if not listing_path.is_absolute():
            listing_path = (config_path.parent / listing_path).resolve()
        listing_paths.append(listing_path)
    if not listing_paths:
        raise ValueError("official_listing_paths must contain at least one jsonl path")

    usage_type_values = [str(item).strip() for item in raw.get("usage_type_values", ["住宅"]) if str(item).strip()]
    usage_match_mode = str(raw.get("usage_match_mode", "exact")).strip().lower()
    if usage_match_mode not in {"exact", "contains"}:
        raise ValueError("usage_match_mode must be one of: exact, contains")

    return OfficialMasterTableConfig(
        output_root=output_root,
        official_listing_paths=listing_paths,
        project_limit=max(int(raw.get("project_limit", 15)), 0),
        usage_type_values=usage_type_values,
        usage_match_mode=usage_match_mode,
        exclude_keywords=[str(item).strip() for item in raw.get("exclude_keywords", ["底商", "配建"]) if str(item).strip()],
        dedupe_building_suffix=bool(raw.get("dedupe_building_suffix", True)),
    )


def _load_official_records(paths: Iterable[Path]) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for path in paths:
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict):
                continue
            data = record.get("data")
            if not isinstance(data, dict):
                continue
            records.append(
                {
                    "record": record,
                    "data": data,
                    "source_listing_path": str(path),
                    "source_line_number": line_number,
                }
            )
    return records


def _matches_residential_scope(
    *,
    row: Dict[str, Any],
    usage_type_values: List[str],
    usage_match_mode: str,
    exclude_keywords: List[str],
) -> bool:
    usage_type = str(row.get("yt") or "").strip()
    if usage_match_mode == "exact":
        if usage_type_values and usage_type not in usage_type_values:
            return False
    else:
        if usage_type_values and not any(value in usage_type for value in usage_type_values):
            return False

    haystack = " ".join(
        str(row.get(key, "") or "")
        for key in ["xmmc", "gsmc", "xmzl", "yt"]
    )
    if exclude_keywords and any(keyword in haystack for keyword in exclude_keywords):
        return False
    return True


def _group_records(
    records: Iterable[Dict[str, Any]],
    *,
    dedupe_building_suffix: bool,
) -> Dict[str, Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for record in records:
        row = record["data"]
        project_key = _project_key_for_record(row, dedupe_building_suffix=dedupe_building_suffix)
        development_name = _normalize_development_name(
            str(row.get("xmmc") or "").strip(),
            dedupe_building_suffix=dedupe_building_suffix,
        )
        issue_date = str(row.get("fzsj") or "").strip()
        sale_area = _to_float(row.get("xsmj"))
        developer_name = str(row.get("gsmc") or "").strip()

        candidate = grouped.setdefault(
            project_key,
            {
                "project_key": project_key,
                "development_name": development_name,
                "official_project_names": [],
                "permit_numbers": [],
                "issue_dates": [],
                "developer_names": [],
                "addresses": [],
                "usage_types": [],
                "sale_area_total": 0.0,
                "permit_count": 0,
                "latest_issue_date": "",
                "sample_bjh": "",
                "source_listing_paths": [],
                "source_line_numbers": [],
            },
        )
        _append_unique(candidate["official_project_names"], str(row.get("xmmc") or "").strip())
        _append_unique(candidate["permit_numbers"], str(row.get("xkzh") or "").strip())
        _append_unique(candidate["issue_dates"], issue_date)
        _append_unique(candidate["developer_names"], developer_name)
        _append_unique(candidate["addresses"], str(row.get("xmzl") or "").strip())
        _append_unique(candidate["usage_types"], str(row.get("yt") or "").strip())
        _append_unique(candidate["source_listing_paths"], record["source_listing_path"])
        candidate["source_line_numbers"].append(record["source_line_number"])
        candidate["sale_area_total"] += sale_area
        candidate["permit_count"] += 1
        if issue_date >= candidate["latest_issue_date"]:
            candidate["latest_issue_date"] = issue_date
            candidate["sample_bjh"] = str(row.get("bjh") or "").strip()

    for candidate in grouped.values():
        candidate["sale_area_total"] = round(candidate["sale_area_total"], 2)
        candidate["source_line_numbers"] = sorted(candidate["source_line_numbers"])
    return grouped


def _project_key_for_record(row: Dict[str, Any], *, dedupe_building_suffix: bool) -> str:
    development_name = _normalize_development_name(
        str(row.get("xmmc") or "").strip(),
        dedupe_building_suffix=dedupe_building_suffix,
    )
    developer_name = str(row.get("gsmc") or "").strip() or "unknown_developer"
    return f"{development_name} | {developer_name}"


def _normalize_development_name(project_name: str, *, dedupe_building_suffix: bool) -> str:
    normalized = project_name.strip()
    if dedupe_building_suffix:
        normalized = BUILDING_SUFFIX_RE.sub("", normalized).strip()
    return normalized or project_name.strip() or "unknown_project"


def _append_unique(values: List[Any], value: Any) -> None:
    if value and value not in values:
        values.append(value)


def _to_float(value: Any) -> float:
    try:
        if value in (None, ""):
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _write_master_csv(path: Path, candidates: List[Dict[str, Any]]) -> None:
    fieldnames = [
        "project_key",
        "development_name",
        "permit_count",
        "latest_issue_date",
        "sale_area_total",
        "official_project_names",
        "permit_numbers",
        "developer_names",
        "addresses",
        "usage_types",
        "sample_bjh",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for candidate in candidates:
            writer.writerow(
                {
                    "project_key": candidate["project_key"],
                    "development_name": candidate["development_name"],
                    "permit_count": candidate["permit_count"],
                    "latest_issue_date": candidate["latest_issue_date"],
                    "sale_area_total": candidate["sale_area_total"],
                    "official_project_names": " | ".join(candidate["official_project_names"]),
                    "permit_numbers": " | ".join(candidate["permit_numbers"]),
                    "developer_names": " | ".join(candidate["developer_names"]),
                    "addresses": " | ".join(candidate["addresses"]),
                    "usage_types": " | ".join(candidate["usage_types"]),
                    "sample_bjh": candidate["sample_bjh"],
                }
            )


def _write_selected_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record["record"], ensure_ascii=False))
            handle.write("\n")


def _write_selected_index_csv(
    path: Path,
    records: List[Dict[str, Any]],
    dedupe_building_suffix: bool,
) -> None:
    fieldnames = [
        "project_key",
        "development_name",
        "permit_number",
        "project_name",
        "issue_date",
        "usage_type",
        "source_listing_path",
        "source_line_number",
        "source_run_id",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            row = record["data"]
            raw_record = record["record"]
            provenance = raw_record.get("provenance") if isinstance(raw_record, dict) else {}
            writer.writerow(
                {
                    "project_key": _project_key_for_record(row, dedupe_building_suffix=dedupe_building_suffix),
                    "development_name": _normalize_development_name(
                        str(row.get("xmmc") or "").strip(),
                        dedupe_building_suffix=dedupe_building_suffix,
                    ),
                    "permit_number": str(row.get("xkzh") or "").strip(),
                    "project_name": str(row.get("xmmc") or "").strip(),
                    "issue_date": str(row.get("fzsj") or "").strip(),
                    "usage_type": str(row.get("yt") or "").strip(),
                    "source_listing_path": record["source_listing_path"],
                    "source_line_number": record["source_line_number"],
                    "source_run_id": str((provenance or {}).get("run_id") or ""),
                }
            )
