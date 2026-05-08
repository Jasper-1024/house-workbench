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
class Phase2ScopeConfig:
    output_root: Path
    official_listing_paths: List[Path]
    include_keywords: List[str]
    exclude_keywords: List[str]
    project_limit: int
    district_label: str
    dedupe_building_suffix: bool


def build_phase2_scope(config_path: str) -> Dict[str, Any]:
    config = load_phase2_scope_config(config_path)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    source_rows = _load_official_rows(config.official_listing_paths)
    filtered_rows = [
        row for row in source_rows
        if _matches_scope(
            row=row,
            include_keywords=config.include_keywords,
            exclude_keywords=config.exclude_keywords,
        )
    ]
    grouped = _group_rows(filtered_rows, dedupe_building_suffix=config.dedupe_building_suffix)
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

    json_path = run_dir / "candidate_projects.json"
    csv_path = run_dir / "candidate_projects.csv"
    summary_path = run_dir / "scope_summary.json"

    json_path.write_text(
        json.dumps(candidates, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_candidate_csv(csv_path, candidates)

    summary = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "district_label": config.district_label,
        "source_listing_paths": [str(path) for path in config.official_listing_paths],
        "source_rows_scanned": len(source_rows),
        "matched_rows": len(filtered_rows),
        "candidate_count": len(candidates),
        "include_keywords": config.include_keywords,
        "exclude_keywords": config.exclude_keywords,
        "dedupe_building_suffix": config.dedupe_building_suffix,
        "output_files": {
            "candidate_projects_json": str(json_path),
            "candidate_projects_csv": str(csv_path),
        },
        "notes": [
            "This scope builder only uses already-collected official permit listings.",
            "Exact Tianjin Station 20-minute filtering is deferred until coordinate enrichment is available.",
            "At sample stage, Hedong-district filtering is the recommended proxy for the Tianjin Station pilot scope.",
        ],
    }
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary


def load_phase2_scope_config(path: str) -> Phase2ScopeConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("phase2 scope config root must be a JSON object")

    output_root = Path(raw.get("output_root", "artifacts/phase2_scope"))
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

    return Phase2ScopeConfig(
        output_root=output_root,
        official_listing_paths=listing_paths,
        include_keywords=[str(item) for item in raw.get("include_keywords", []) if str(item).strip()],
        exclude_keywords=[str(item) for item in raw.get("exclude_keywords", []) if str(item).strip()],
        project_limit=max(int(raw.get("project_limit", 10)), 0),
        district_label=str(raw.get("district_label", "阶段二样本范围")),
        dedupe_building_suffix=bool(raw.get("dedupe_building_suffix", True)),
    )


def _load_official_rows(paths: Iterable[Path]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict):
                continue
            data = record.get("data")
            if not isinstance(data, dict):
                continue
            rows.append(data)
    return rows


def _matches_scope(
    *,
    row: Dict[str, Any],
    include_keywords: List[str],
    exclude_keywords: List[str],
) -> bool:
    haystack = " ".join(
        str(row.get(key, "") or "")
        for key in ["xkzh", "xmmc", "gsmc", "xmzl", "yt"]
    )

    if include_keywords and not any(keyword in haystack for keyword in include_keywords):
        return False
    if exclude_keywords and any(keyword in haystack for keyword in exclude_keywords):
        return False
    return True


def _group_rows(rows: Iterable[Dict[str, Any]], *, dedupe_building_suffix: bool) -> Dict[str, Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        project_name = str(row.get("xmmc") or "").strip()
        development_name = _normalize_development_name(project_name, dedupe_building_suffix=dedupe_building_suffix)
        issue_date = str(row.get("fzsj") or "").strip()
        sale_area = _to_float(row.get("xsmj"))
        candidate = grouped.setdefault(
            development_name,
            {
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
            },
        )
        _append_unique(candidate["official_project_names"], project_name)
        _append_unique(candidate["permit_numbers"], str(row.get("xkzh") or "").strip())
        _append_unique(candidate["issue_dates"], issue_date)
        _append_unique(candidate["developer_names"], str(row.get("gsmc") or "").strip())
        _append_unique(candidate["addresses"], str(row.get("xmzl") or "").strip())
        _append_unique(candidate["usage_types"], str(row.get("yt") or "").strip())
        candidate["sale_area_total"] += sale_area
        candidate["permit_count"] += 1
        if issue_date >= candidate["latest_issue_date"]:
            candidate["latest_issue_date"] = issue_date
            candidate["sample_bjh"] = str(row.get("bjh") or "").strip()

    for candidate in grouped.values():
        candidate["sale_area_total"] = round(candidate["sale_area_total"], 2)
    return grouped


def _normalize_development_name(project_name: str, *, dedupe_building_suffix: bool) -> str:
    normalized = project_name.strip()
    if dedupe_building_suffix:
        normalized = BUILDING_SUFFIX_RE.sub("", normalized).strip()
    return normalized or project_name.strip() or "unknown_project"


def _append_unique(values: List[str], value: str) -> None:
    if value and value not in values:
        values.append(value)


def _to_float(value: Any) -> float:
    try:
        if value in (None, ""):
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _write_candidate_csv(path: Path, candidates: List[Dict[str, Any]]) -> None:
    fieldnames = [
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
