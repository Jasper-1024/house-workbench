from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple


BUILDING_SUFFIX_RE = re.compile(
    r"(?:[0-9一二三四五六七八九十百]+(?:[-、,，及和][0-9一二三四五六七八九十百]+)*)号楼$"
)
SECTION_SUFFIX_RE = re.compile(r"(?:[东南西北]苑|[一二三四五六七八九十ⅠⅡⅢIV]+期)$")
PUNCT_RE = re.compile(r"[·•\-\s,，、()（）\[\]【】/]+")
DISTRICT_RE = re.compile(
    r"(和平区|河东区|河西区|南开区|河北区|红桥区|东丽区|西青区|津南区|北辰区|武清区|宝坻区|滨海新区|宁河区|静海区|蓟州区|保税区)"
)


@dataclass
class FangCrosswalkConfig:
    output_root: Path
    official_master_path: Path
    fang_sample_paths: List[Path]
    max_candidates_per_project: int
    merge_score_threshold: int
    review_score_threshold: int


def build_fang_crosswalk(config_path: str) -> Dict[str, Any]:
    config = load_fang_crosswalk_config(config_path)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    official_projects = _load_official_master_projects(config.official_master_path)
    fang_records = _load_fang_records(config.fang_sample_paths)

    matched_rows = []
    review_rows = []
    unmatched_rows = []
    merged_rows = []

    for official in official_projects:
        ranked_candidates = _rank_fang_candidates(
            official=official,
            fang_records=fang_records,
            max_candidates=config.max_candidates_per_project,
        )
        top_candidate = ranked_candidates[0] if ranked_candidates else None
        top_score = int(top_candidate["score"]) if top_candidate else 0
        match_status = _classify_match(
            top_score,
            merge_score_threshold=config.merge_score_threshold,
            review_score_threshold=config.review_score_threshold,
        )

        review_payload = {
            "project_key": official.get("project_key") or "",
            "development_name": official.get("development_name") or "",
            "latest_issue_date": official.get("latest_issue_date") or "",
            "permit_count": official.get("permit_count") or 0,
            "top_score": top_score,
            "match_status": match_status,
            "candidates": ranked_candidates,
        }
        review_rows.append(review_payload)

        merged_row = _build_merged_row(
            official=official,
            top_candidate=top_candidate,
            match_status=match_status,
            merge_score_threshold=config.merge_score_threshold,
        )
        merged_rows.append(merged_row)

        if match_status == "matched":
            matched_rows.append(merged_row)
        elif match_status == "review":
            unmatched_rows.append(merged_row)
        else:
            unmatched_rows.append(merged_row)

    merged_json_path = run_dir / "official_with_fang.json"
    merged_csv_path = run_dir / "official_with_fang.csv"
    review_json_path = run_dir / "fang_match_review.json"
    summary_path = run_dir / "crosswalk_summary.json"

    merged_json_path.write_text(json.dumps(merged_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_merged_csv(merged_csv_path, merged_rows)
    review_json_path.write_text(json.dumps(review_rows, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "official_master_path": str(config.official_master_path),
        "fang_sample_paths": [str(path) for path in config.fang_sample_paths],
        "official_project_count": len(official_projects),
        "fang_record_count": len(fang_records),
        "matched_count": sum(1 for row in merged_rows if row["fang_match_status"] == "matched"),
        "review_count": sum(1 for row in merged_rows if row["fang_match_status"] == "review"),
        "unmatched_count": sum(1 for row in merged_rows if row["fang_match_status"] == "unmatched"),
        "thresholds": {
            "merge_score_threshold": config.merge_score_threshold,
            "review_score_threshold": config.review_score_threshold,
            "max_candidates_per_project": config.max_candidates_per_project,
        },
        "output_files": {
            "official_with_fang_json": str(merged_json_path),
            "official_with_fang_csv": str(merged_csv_path),
            "fang_match_review_json": str(review_json_path),
        },
        "notes": [
            "Matching is heuristic and intended for low-frequency sample cross-checking, not final authoritative reconciliation.",
            "Fang titles often use marketing names, while sub_title frequently carries the official project name.",
            "Rows marked review or unmatched should be checked manually before being treated as a merged truth source.",
        ],
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def load_fang_crosswalk_config(path: str) -> FangCrosswalkConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("fang crosswalk config root must be a JSON object")

    output_root = Path(raw.get("output_root", "artifacts/fang_crosswalk"))
    if not output_root.is_absolute():
        output_root = (config_path.parent / output_root).resolve()

    official_master_path = Path(str(raw.get("official_master_path", "")).strip())
    if not official_master_path:
        raise ValueError("official_master_path is required")
    if not official_master_path.is_absolute():
        official_master_path = (config_path.parent / official_master_path).resolve()

    fang_paths: List[Path] = []
    for value in raw.get("fang_sample_paths", []):
        sample_path = Path(str(value).strip())
        if not sample_path.is_absolute():
            sample_path = (config_path.parent / sample_path).resolve()
        fang_paths.append(sample_path)
    for pattern in raw.get("fang_sample_globs", []):
        glob_pattern = str(pattern).strip()
        if not glob_pattern:
            continue
        resolved_pattern = (config_path.parent / glob_pattern).resolve()
        fang_paths.extend(sorted(Path("/").glob(str(resolved_pattern).lstrip("/"))))
    fang_paths = _dedupe_paths([path for path in fang_paths if path.exists()])
    if not fang_paths:
        raise ValueError("at least one existing fang sample path is required")

    return FangCrosswalkConfig(
        output_root=output_root,
        official_master_path=official_master_path,
        fang_sample_paths=fang_paths,
        max_candidates_per_project=max(int(raw.get("max_candidates_per_project", 5)), 1),
        merge_score_threshold=int(raw.get("merge_score_threshold", 100)),
        review_score_threshold=int(raw.get("review_score_threshold", 70)),
    )


def _load_official_master_projects(path: Path) -> List[Dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("official master project file must contain a JSON list")
    return [item for item in payload if isinstance(item, dict)]


def _load_fang_records(paths: Iterable[Path]) -> List[Dict[str, Any]]:
    seen_keys = set()
    records: List[Dict[str, Any]] = []
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict):
                continue
            dedupe_key = (
                str(record.get("house_id") or "").strip(),
                str(record.get("title") or "").strip(),
                str(record.get("sub_title") or "").strip(),
                str(record.get("address") or "").strip(),
            )
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)
            record["_source_path"] = str(path)
            records.append(record)
    return records


def _rank_fang_candidates(
    *,
    official: Dict[str, Any],
    fang_records: List[Dict[str, Any]],
    max_candidates: int,
) -> List[Dict[str, Any]]:
    candidates = []
    for fang in fang_records:
        score, reasons = _score_candidate(official=official, fang=fang)
        if score <= 0:
            continue
        candidates.append(
            {
                "score": score,
                "reasons": reasons,
                "house_id": fang.get("house_id"),
                "title": fang.get("title"),
                "sub_title": fang.get("sub_title"),
                "region": fang.get("region"),
                "address": fang.get("address"),
                "price": fang.get("price"),
                "status": fang.get("status"),
                "developer": fang.get("developer"),
                "property_type": fang.get("property_type"),
                "finish_date": fang.get("finish_date"),
                "bedroom": fang.get("bedroom"),
                "min_area": fang.get("min_area"),
                "max_area": fang.get("max_area"),
                "baidu_longitude": fang.get("baidu_longitude"),
                "baidu_latitude": fang.get("baidu_latitude"),
                "tags": fang.get("tags"),
                "source_path": fang.get("_source_path"),
            }
        )
    candidates.sort(key=lambda item: (item["score"], str(item.get("price") or "")), reverse=True)
    return candidates[:max_candidates]


def _score_candidate(*, official: Dict[str, Any], fang: Dict[str, Any]) -> Tuple[int, List[str]]:
    score = 0
    reasons: List[str] = []

    official_name = str(official.get("development_name") or "").strip()
    official_root = _project_root(official_name)
    official_aliases = [
        official_name,
        official_root,
        *[str(value).strip() for value in official.get("official_project_names", [])],
    ]
    official_aliases = [alias for alias in official_aliases if alias]

    fang_title = str(fang.get("title") or "").strip()
    fang_sub_title = str(fang.get("sub_title") or "").strip()
    fang_address = str(fang.get("address") or "").strip()
    fang_developer = str(fang.get("developer") or "").strip()
    fang_region = str(fang.get("region") or "").strip()
    fang_text = " ".join(value for value in [fang_title, fang_sub_title, fang_address, fang_developer, fang_region] if value)

    fang_title_norm = _norm_text(fang_title)
    fang_sub_title_norm = _norm_text(fang_sub_title)
    fang_text_norm = _norm_text(fang_text)
    official_name_norm = _norm_text(official_name)
    official_root_norm = _norm_text(official_root)

    if official_name_norm and official_name_norm in {fang_title_norm, fang_sub_title_norm}:
        score += 130
        reasons.append("official_name_exact")
    elif official_name_norm and official_name_norm in fang_text_norm:
        score += 110
        reasons.append("official_name_in_fang_text")

    if official_root_norm and official_root_norm != official_name_norm:
        if official_root_norm in {fang_title_norm, fang_sub_title_norm}:
            score += 100
            reasons.append("project_root_exact")
        elif official_root_norm and official_root_norm in fang_text_norm and len(official_root_norm) >= 4:
            score += 80
            reasons.append("project_root_in_fang_text")

    alias_hit = False
    for alias in official_aliases:
        alias_norm = _norm_text(_strip_building_suffix(alias))
        if not alias_norm:
            continue
        if alias_norm in fang_text_norm and len(alias_norm) >= 4:
            if not alias_hit:
                score += 65
                alias_hit = True
            reasons.append(f"alias_hit:{alias}")
            break

    official_district = _extract_district(" | ".join(str(value) for value in official.get("addresses", [])))
    if official_district and fang_region and _district_matches(official_district, fang_region):
        score += 10
        reasons.append(f"district:{official_district}")

    address_score, address_reason = _address_similarity_score(
        " | ".join(str(value) for value in official.get("addresses", [])),
        fang_address,
    )
    score += address_score
    if address_reason:
        reasons.append(address_reason)

    developer_score, developer_reason = _developer_similarity_score(
        " | ".join(str(value) for value in official.get("developer_names", [])),
        fang_developer,
    )
    score += developer_score
    if developer_reason:
        reasons.append(developer_reason)

    return score, reasons


def _build_merged_row(
    *,
    official: Dict[str, Any],
    top_candidate: Dict[str, Any] | None,
    match_status: str,
    merge_score_threshold: int,
) -> Dict[str, Any]:
    merged = {
        "project_key": official.get("project_key"),
        "development_name": official.get("development_name"),
        "official_project_names": official.get("official_project_names", []),
        "permit_numbers": official.get("permit_numbers", []),
        "developer_names": official.get("developer_names", []),
        "addresses": official.get("addresses", []),
        "usage_types": official.get("usage_types", []),
        "permit_count": official.get("permit_count"),
        "latest_issue_date": official.get("latest_issue_date"),
        "sale_area_total": official.get("sale_area_total"),
        "sample_bjh": official.get("sample_bjh"),
        "fang_match_status": match_status,
        "fang_match_score": int(top_candidate["score"]) if top_candidate else 0,
        "fang_match_reasons": top_candidate.get("reasons", []) if top_candidate else [],
    }
    if top_candidate and int(top_candidate["score"]) >= merge_score_threshold:
        merged.update(
            {
                "fang_house_id": top_candidate.get("house_id"),
                "fang_title": top_candidate.get("title"),
                "fang_sub_title": top_candidate.get("sub_title"),
                "fang_region": top_candidate.get("region"),
                "fang_address": top_candidate.get("address"),
                "fang_price": top_candidate.get("price"),
                "fang_status": top_candidate.get("status"),
                "fang_developer": top_candidate.get("developer"),
                "fang_property_type": top_candidate.get("property_type"),
                "fang_finish_date": top_candidate.get("finish_date"),
                "fang_bedroom": top_candidate.get("bedroom"),
                "fang_min_area": top_candidate.get("min_area"),
                "fang_max_area": top_candidate.get("max_area"),
                "fang_baidu_longitude": top_candidate.get("baidu_longitude"),
                "fang_baidu_latitude": top_candidate.get("baidu_latitude"),
                "fang_tags": top_candidate.get("tags"),
                "fang_source_path": top_candidate.get("source_path"),
            }
        )
    else:
        merged.update(
            {
                "fang_house_id": None,
                "fang_title": None,
                "fang_sub_title": None,
                "fang_region": None,
                "fang_address": None,
                "fang_price": None,
                "fang_status": None,
                "fang_developer": None,
                "fang_property_type": None,
                "fang_finish_date": None,
                "fang_bedroom": None,
                "fang_min_area": None,
                "fang_max_area": None,
                "fang_baidu_longitude": None,
                "fang_baidu_latitude": None,
                "fang_tags": None,
                "fang_source_path": None,
            }
        )
    return merged


def _write_merged_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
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
        "fang_match_status",
        "fang_match_score",
        "fang_match_reasons",
        "fang_title",
        "fang_sub_title",
        "fang_region",
        "fang_address",
        "fang_price",
        "fang_status",
        "fang_developer",
        "fang_property_type",
        "fang_finish_date",
        "fang_bedroom",
        "fang_min_area",
        "fang_max_area",
        "fang_baidu_longitude",
        "fang_baidu_latitude",
        "fang_tags",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "project_key": row.get("project_key"),
                    "development_name": row.get("development_name"),
                    "permit_count": row.get("permit_count"),
                    "latest_issue_date": row.get("latest_issue_date"),
                    "sale_area_total": row.get("sale_area_total"),
                    "official_project_names": " | ".join(row.get("official_project_names", [])),
                    "permit_numbers": " | ".join(row.get("permit_numbers", [])),
                    "developer_names": " | ".join(row.get("developer_names", [])),
                    "addresses": " | ".join(row.get("addresses", [])),
                    "fang_match_status": row.get("fang_match_status"),
                    "fang_match_score": row.get("fang_match_score"),
                    "fang_match_reasons": " | ".join(row.get("fang_match_reasons", [])),
                    "fang_title": row.get("fang_title"),
                    "fang_sub_title": row.get("fang_sub_title"),
                    "fang_region": row.get("fang_region"),
                    "fang_address": row.get("fang_address"),
                    "fang_price": row.get("fang_price"),
                    "fang_status": row.get("fang_status"),
                    "fang_developer": row.get("fang_developer"),
                    "fang_property_type": row.get("fang_property_type"),
                    "fang_finish_date": row.get("fang_finish_date"),
                    "fang_bedroom": row.get("fang_bedroom"),
                    "fang_min_area": row.get("fang_min_area"),
                    "fang_max_area": row.get("fang_max_area"),
                    "fang_baidu_longitude": row.get("fang_baidu_longitude"),
                    "fang_baidu_latitude": row.get("fang_baidu_latitude"),
                    "fang_tags": " | ".join(row.get("fang_tags", []) if isinstance(row.get("fang_tags"), list) else [str(row.get("fang_tags") or "")]).strip(" |"),
                }
            )


def _strip_building_suffix(value: str) -> str:
    return BUILDING_SUFFIX_RE.sub("", value.strip()).strip()


def _project_root(value: str) -> str:
    stripped = _strip_building_suffix(value)
    return SECTION_SUFFIX_RE.sub("", stripped).strip() or stripped


def _norm_text(value: str) -> str:
    normalized = PUNCT_RE.sub("", str(value or "").strip())
    normalized = normalized.replace("Ⅱ", "二").replace("Ⅰ", "一").replace("Ⅲ", "三").replace("蘭", "兰")
    return normalized.lower()


def _extract_district(text: str) -> str:
    match = DISTRICT_RE.search(str(text or ""))
    return match.group(1) if match else ""


def _district_matches(official_district: str, fang_region: str) -> bool:
    official_core = official_district.replace("区", "")
    fang_core = fang_region.replace("区", "")
    return official_core and official_core in fang_core


def _address_similarity_score(official_address_text: str, fang_address: str) -> Tuple[int, str]:
    official_norm = _norm_text(official_address_text)
    fang_norm = _norm_text(fang_address)
    if not official_norm or not fang_norm:
        return 0, ""
    if official_norm in fang_norm or fang_norm in official_norm:
        return 40, "address_contains"
    match_size = SequenceMatcher(None, official_norm, fang_norm).find_longest_match(0, len(official_norm), 0, len(fang_norm)).size
    if match_size >= 8:
        return 35, f"address_lcs:{match_size}"
    if match_size >= 6:
        return 25, f"address_lcs:{match_size}"
    if match_size >= 4:
        return 15, f"address_lcs:{match_size}"
    return 0, ""


def _developer_similarity_score(official_developers_text: str, fang_developer: str) -> Tuple[int, str]:
    official_tokens = _developer_tokens(official_developers_text)
    fang_tokens = _developer_tokens(fang_developer)
    if not official_tokens or not fang_tokens:
        return 0, ""
    overlap = sorted(token for token in official_tokens if token in fang_tokens and len(token) >= 2)
    if not overlap:
        return 0, ""
    if len(overlap) >= 2:
        return 30, "developer_overlap:" + "/".join(overlap[:3])
    return 15, "developer_overlap:" + overlap[0]


def _developer_tokens(text: str) -> List[str]:
    cleaned = str(text or "")
    for token in [
        "天津市",
        "天津",
        "房地产",
        "开发",
        "置业",
        "建设",
        "发展",
        "集团",
        "股份",
        "有限公司",
        "有限责任公司",
        "城市更新",
        "经营",
        "产业",
        "运营",
        "实业",
    ]:
        cleaned = cleaned.replace(token, " ")
    return [token for token in re.split(r"\s+", cleaned) if token]


def _classify_match(score: int, *, merge_score_threshold: int, review_score_threshold: int) -> str:
    if score >= merge_score_threshold:
        return "matched"
    if score >= review_score_threshold:
        return "review"
    return "unmatched"


def _dedupe_paths(paths: List[Path]) -> List[Path]:
    unique: List[Path] = []
    seen = set()
    for path in paths:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        unique.append(resolved)
    return unique
