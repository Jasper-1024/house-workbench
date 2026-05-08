from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import requests


DISTRICT_RE = re.compile(
    r"(和平区|河东区|河西区|南开区|河北区|红桥区|东丽区|西青区|津南区|北辰区|武清区|宝坻区|滨海新区|宁河区|静海区|蓟州区|保税区)"
)
KNOWN_DISTRICTS = [
    "和平区",
    "河东区",
    "河西区",
    "南开区",
    "河北区",
    "红桥区",
    "东丽区",
    "西青区",
    "津南区",
    "北辰区",
    "武清区",
    "宝坻区",
    "滨海新区",
    "宁河区",
    "静海区",
    "蓟州区",
    "保税区",
]
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
YEAR_RE = re.compile(r"(20\d{2})")

try:
    from prcoords import bd_gcj as _prcoords_bd_gcj
    from prcoords import bd_wgs as _prcoords_bd_wgs
except ImportError:
    _VENDOR_PRCOORDS_ROOT = Path(__file__).resolve().parents[2] / ".vendor" / "prcoords"
    if _VENDOR_PRCOORDS_ROOT.exists():
        sys.path.insert(0, str(_VENDOR_PRCOORDS_ROOT))
        from prcoords import bd_gcj as _prcoords_bd_gcj
        from prcoords import bd_wgs as _prcoords_bd_wgs
    else:
        _prcoords_bd_gcj = None
        _prcoords_bd_wgs = None


@dataclass
class Phase2DemoConfig:
    output_root: Path
    integrated_sample_path: Path
    export_geojson: bool
    enrich_missing_fang_coordinates: bool
    request_delay_seconds: float
    request_timeout_seconds: float


def build_phase2_demo_dataset(config_path: str) -> Dict[str, Any]:
    config = load_phase2_demo_config(config_path)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    source_rows = _load_integrated_rows(config.integrated_sample_path)
    enriched_rows, enrichment_summary = _enrich_rows_with_fang_api(
        source_rows=source_rows,
        run_dir=run_dir,
        config=config,
    )
    enriched_json_path = run_dir / "integrated_projects_enriched.json"
    enriched_csv_path = run_dir / "integrated_projects_enriched.csv"
    enriched_json_path.write_text(json.dumps(enriched_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_enriched_csv(enriched_csv_path, enriched_rows)
    demo_rows = [_normalize_demo_row(row, index=index) for index, row in enumerate(enriched_rows, start=1)]
    geojson_wgs84 = _build_geojson(
        demo_rows,
        longitude_key="longitude_wgs84",
        latitude_key="latitude_wgs84",
        coordinate_system="WGS-84",
    )
    geojson_gcj02 = _build_geojson(
        demo_rows,
        longitude_key="longitude_gcj02",
        latitude_key="latitude_gcj02",
        coordinate_system="GCJ-02",
    )

    json_path = run_dir / "phase2_demo_projects.json"
    csv_path = run_dir / "phase2_demo_projects.csv"
    summary_path = run_dir / "phase2_demo_summary.json"

    json_path.write_text(json.dumps(demo_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_demo_csv(csv_path, demo_rows)

    output_files: Dict[str, str] = {
        "phase2_demo_projects_json": str(json_path),
        "phase2_demo_projects_csv": str(csv_path),
    }
    if config.export_geojson:
        geojson_wgs84_path = run_dir / "phase2_demo_projects_wgs84.geojson"
        geojson_gcj02_path = run_dir / "phase2_demo_projects_gcj02.geojson"
        geojson_wgs84_path.write_text(json.dumps(geojson_wgs84, ensure_ascii=False, indent=2), encoding="utf-8")
        geojson_gcj02_path.write_text(json.dumps(geojson_gcj02, ensure_ascii=False, indent=2), encoding="utf-8")
        output_files["phase2_demo_projects_wgs84_geojson"] = str(geojson_wgs84_path)
        output_files["phase2_demo_projects_gcj02_geojson"] = str(geojson_gcj02_path)

    with_wgs84 = sum(1 for row in demo_rows if row["longitude_wgs84"] is not None and row["latitude_wgs84"] is not None)
    with_gcj02 = sum(1 for row in demo_rows if row["longitude_gcj02"] is not None and row["latitude_gcj02"] is not None)
    with_bd09 = sum(1 for row in demo_rows if row["source_baidu_longitude"] is not None and row["source_baidu_latitude"] is not None)
    summary = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "integrated_sample_path": str(config.integrated_sample_path),
        "source_project_count": len(source_rows),
        "enriched_integrated_project_count": len(enriched_rows),
        "demo_project_count": len(demo_rows),
        "projects_with_baidu_coordinates": with_bd09,
        "projects_with_wgs84_coordinates": with_wgs84,
        "projects_with_gcj02_coordinates": with_gcj02,
        "projects_missing_coordinates": len(demo_rows) - with_wgs84,
        "wgs84_geojson_feature_count": len(geojson_wgs84["features"]),
        "gcj02_geojson_feature_count": len(geojson_gcj02["features"]),
        "fang_coordinate_enrichment": enrichment_summary,
        "output_files": output_files,
        "notes": [
            "Demo export keeps all sample rows, even when coordinates are still missing.",
            "When Fang provides BD-09 coordinates, the exporter precomputes both GCJ-02 and WGS-84.",
            "Flat fields longitude/latitude default to WGS-84 so generic GIS consumers do not need runtime conversion.",
            "GCJ-02 is still exported explicitly for China-map scenarios that need pre-shifted coordinates.",
        ],
    }
    summary["output_files"]["integrated_projects_enriched_json"] = str(enriched_json_path)
    summary["output_files"]["integrated_projects_enriched_csv"] = str(enriched_csv_path)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def load_phase2_demo_config(path: str) -> Phase2DemoConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("phase2 demo config root must be a JSON object")

    output_root = Path(raw.get("output_root", "artifacts/phase2_demo"))
    if not output_root.is_absolute():
        output_root = (config_path.parent / output_root).resolve()

    integrated_sample_path = Path(str(raw.get("integrated_sample_path", "")).strip())
    if not integrated_sample_path:
        raise ValueError("integrated_sample_path is required")
    if not integrated_sample_path.is_absolute():
        integrated_sample_path = (config_path.parent / integrated_sample_path).resolve()
    if not integrated_sample_path.exists():
        raise ValueError(f"integrated_sample_path does not exist: {integrated_sample_path}")

    return Phase2DemoConfig(
        output_root=output_root,
        integrated_sample_path=integrated_sample_path,
        export_geojson=bool(raw.get("export_geojson", True)),
        enrich_missing_fang_coordinates=bool(raw.get("enrich_missing_fang_coordinates", False)),
        request_delay_seconds=max(float(raw.get("request_delay_seconds", 1.5)), 0.0),
        request_timeout_seconds=max(float(raw.get("request_timeout_seconds", 20.0)), 1.0),
    )


def _load_integrated_rows(path: Path) -> List[Dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("integrated sample file must contain a JSON list")
    rows = [item for item in payload if isinstance(item, dict)]
    if not rows:
        raise ValueError("integrated sample file is empty")
    return rows


def _normalize_demo_row(row: Dict[str, Any], *, index: int) -> Dict[str, Any]:
    official_name = _clean_text(row.get("official_development_name"))
    marketing_name = _clean_text(row.get("fang_title"))
    if marketing_name == official_name:
        marketing_name = None
    display_name = marketing_name or official_name or f"sample_project_{index:02d}"

    official_addresses = _as_clean_list(row.get("official_addresses"))
    official_developers = _as_clean_list(row.get("official_developer_names"))
    official_permit_numbers = _as_clean_list(row.get("official_permit_numbers"))
    official_project_names = _as_clean_list(row.get("official_project_names"))
    official_usage_types = _as_clean_list(row.get("official_usage_types"))

    address = (
        _clean_text(row.get("fang_address"))
        or (official_addresses[0] if official_addresses else None)
    )
    district = _normalize_district_label(
        _clean_text(row.get("fang_region"))
        or _extract_district(address)
        or _extract_district(" | ".join(official_addresses))
    )

    bd_lon = _to_optional_float(row.get("fang_baidu_longitude"))
    bd_lat = _to_optional_float(row.get("fang_baidu_latitude"))
    gcj_lon, gcj_lat = _bd09_to_gcj02(bd_lon, bd_lat) if bd_lon is not None and bd_lat is not None else (None, None)
    wgs_lon, wgs_lat = _bd09_to_wgs84(bd_lon, bd_lat) if bd_lon is not None and bd_lat is not None else (None, None)

    price_unit = _parse_first_number(row.get("fang_unit_price"))
    total_min, total_max = _parse_range(row.get("fang_total_price_range"))
    area_min, area_max = _parse_range(row.get("fang_area_range"))
    finish_date = _clean_text(row.get("fang_finish_date"))
    finish_year = _extract_year(finish_date)

    project_key_source = row.get("official_sample_bjh") or f"{official_name}|{address}|{index}"
    project_id = hashlib.sha1(str(project_key_source).encode("utf-8")).hexdigest()[:16]

    return {
        "project_id": project_id,
        "display_name": display_name,
        "development_name": official_name,
        "marketing_name": marketing_name,
        "district": district,
        "address": address,
        "longitude": round(wgs_lon, 6) if wgs_lon is not None else None,
        "latitude": round(wgs_lat, 6) if wgs_lat is not None else None,
        "longitude_wgs84": round(wgs_lon, 6) if wgs_lon is not None else None,
        "latitude_wgs84": round(wgs_lat, 6) if wgs_lat is not None else None,
        "longitude_gcj02": round(gcj_lon, 6) if gcj_lon is not None else None,
        "latitude_gcj02": round(gcj_lat, 6) if gcj_lat is not None else None,
        "coordinate_system": "WGS-84" if wgs_lon is not None and wgs_lat is not None else None,
        "coordinate_status": "precomputed" if wgs_lon is not None and gcj_lon is not None else "missing",
        "coordinate_source": "PRCoords.bd_wgs+bd_gcj" if wgs_lon is not None and gcj_lon is not None else None,
        "source_baidu_longitude": bd_lon,
        "source_baidu_latitude": bd_lat,
        "official_latest_issue_date": _clean_text(row.get("official_latest_issue_date")),
        "official_permit_count": _to_optional_int(row.get("official_permit_count")),
        "official_sale_area_total": _to_optional_float(row.get("official_sale_area_total")),
        "official_developer_names": official_developers,
        "official_project_names": official_project_names,
        "official_permit_numbers": official_permit_numbers,
        "official_usage_types": official_usage_types,
        "official_sample_bjh": _clean_text(row.get("official_sample_bjh")),
        "sale_status": _clean_text(row.get("fang_status")),
        "property_type_text": _clean_text(row.get("fang_property_type")),
        "house_type_text": _clean_text(row.get("fang_bedroom")),
        "area_min_sqm": area_min,
        "area_max_sqm": area_max,
        "area_range_text": _clean_text(row.get("fang_area_range")),
        "price_unit_yuan_per_sqm": price_unit,
        "price_unit_text": _clean_text(row.get("fang_unit_price")),
        "price_total_min_wan": total_min,
        "price_total_max_wan": total_max,
        "price_total_text": _clean_text(row.get("fang_total_price_range")),
        "finish_date": finish_date,
        "finish_year": finish_year,
        "match_confidence": _clean_text(row.get("fang_match_confidence")),
        "match_basis": _clean_text(row.get("fang_match_basis")),
        "source_main": "official_2025plus",
        "source_aux": "fang",
        "fang_url": _clean_text(row.get("fang_url")),
        "fang_alias": _clean_text(row.get("fang_alias")),
    }


def _build_geojson(
    rows: List[Dict[str, Any]],
    *,
    longitude_key: str,
    latitude_key: str,
    coordinate_system: str,
) -> Dict[str, Any]:
    features = []
    for row in rows:
        longitude = row.get(longitude_key)
        latitude = row.get(latitude_key)
        if longitude is None or latitude is None:
            continue
        properties = dict(row)
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [longitude, latitude],
                },
                "properties": properties,
            }
        )
    return {
        "type": "FeatureCollection",
        "coordinate_system": coordinate_system,
        "features": features,
    }


def _enrich_rows_with_fang_api(
    *,
    source_rows: List[Dict[str, Any]],
    run_dir: Path,
    config: Phase2DemoConfig,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rows = [dict(row) for row in source_rows]
    summary = {
        "enabled": config.enrich_missing_fang_coordinates,
        "attempted": 0,
        "updated": 0,
        "already_present": sum(
            1
            for row in rows
            if row.get("fang_baidu_longitude") and row.get("fang_baidu_latitude")
        ),
        "missing_url": 0,
        "non_json": 0,
        "api_no_data": 0,
        "no_coordinate_in_api": 0,
        "errors": 0,
        "request_delay_seconds": config.request_delay_seconds,
        "request_timeout_seconds": config.request_timeout_seconds,
        "raw_response_dir": None,
    }
    if not config.enrich_missing_fang_coordinates:
        return rows, summary

    raw_dir = run_dir / "fang_api_responses"
    raw_dir.mkdir(parents=True, exist_ok=True)
    summary["raw_response_dir"] = str(raw_dir)

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "Cookie": _build_fang_otherid_cookie(),
        }
    )

    pending_indexes = [
        index for index, row in enumerate(rows)
        if not row.get("fang_baidu_longitude") or not row.get("fang_baidu_latitude")
    ]
    for position, index in enumerate(pending_indexes):
        row = rows[index]
        fang_url = _clean_text(row.get("fang_url"))
        if not fang_url:
            summary["missing_url"] += 1
            rows[index] = _mark_enrichment_status(row, status="missing_url")
            continue

        newcode = _extract_newcode_from_fang_url(fang_url)
        if not newcode:
            summary["missing_url"] += 1
            rows[index] = _mark_enrichment_status(row, status="invalid_url")
            continue

        summary["attempted"] += 1
        api_url = f"https://tj.newhouse.fang.com/loupan/{newcode}/house/ajax/fixtiousPhoneGet/?newcode={newcode}"
        response = None
        try:
            response = session.get(
                api_url,
                headers={"Referer": fang_url},
                timeout=config.request_timeout_seconds,
            )
            text = response.text
            payload_path = raw_dir / f"{newcode}.json"
            try:
                payload = response.json()
                payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            except ValueError:
                (raw_dir / f"{newcode}.html").write_text(text, encoding="utf-8")
                summary["non_json"] += 1
                rows[index] = _mark_enrichment_status(
                    row,
                    status="non_json",
                    api_url=api_url,
                )
                continue

            data = payload.get("data")
            if not isinstance(data, dict) or not data:
                summary["api_no_data"] += 1
                rows[index] = _mark_enrichment_status(
                    row,
                    status="api_no_data",
                    api_url=api_url,
                )
                continue

            updated_row = dict(row)
            updated_row["fang_house_id"] = updated_row.get("fang_house_id") or newcode
            updated_row["fang_baidu_longitude"] = data.get("baidu_coord_x")
            updated_row["fang_baidu_latitude"] = data.get("baidu_coord_y")
            updated_row["fang_address"] = _prefer_non_empty(
                _clean_text(data.get("EsfAddress")) or _clean_text(data.get("Address")) or _clean_text(data.get("地址")),
                _clean_text(updated_row.get("fang_address")),
            )
            updated_row["fang_developer"] = _prefer_non_empty(
                _clean_text(data.get("developerAll")),
                _clean_text(updated_row.get("fang_developer")),
            )
            updated_row["fang_property_type"] = _prefer_non_empty(
                _clean_text(data.get("operastion")),
                _clean_text(updated_row.get("fang_property_type")),
            )
            updated_row["fang_finish_date"] = _prefer_non_empty(
                _extract_finish_date(data.get("LivinDate")),
                _clean_text(updated_row.get("fang_finish_date")),
            )
            updated_row["fang_region"] = _prefer_non_empty(
                _normalize_district_label(_clean_text(data.get("District"))),
                _normalize_district_label(_clean_text(updated_row.get("fang_region"))),
            )
            updated_row["fang_total_door"] = _prefer_non_empty(
                _strip_suffix(_clean_text(data.get("TotalDoor")), "户"),
                _clean_text(updated_row.get("fang_total_door")),
            )
            updated_row["fang_green_rate"] = _prefer_non_empty(
                _strip_suffix(_clean_text(data.get("VirescenceRate")), "%"),
                _clean_text(updated_row.get("fang_green_rate")),
            )
            updated_row["fang_build_category"] = _prefer_non_empty(
                _clean_text(data.get("buildCategory")),
                _clean_text(updated_row.get("fang_build_category")),
            )
            updated_row["fang_decoration_status"] = _prefer_non_empty(
                _clean_text(data.get("FixStatus")),
                _clean_text(updated_row.get("fang_decoration_status")),
            )
            updated_row["fang_source_mode"] = _append_source_mode(updated_row.get("fang_source_mode"), "fang_ajax_fixtiousPhoneGet")
            updated_row = _mark_enrichment_status(
                updated_row,
                status="updated" if updated_row.get("fang_baidu_longitude") and updated_row.get("fang_baidu_latitude") else "no_coordinate_in_api",
                api_url=api_url,
            )
            rows[index] = updated_row
            if updated_row.get("fang_baidu_longitude") and updated_row.get("fang_baidu_latitude"):
                summary["updated"] += 1
            else:
                summary["no_coordinate_in_api"] += 1
        except requests.RequestException:
            summary["errors"] += 1
            rows[index] = _mark_enrichment_status(
                row,
                status="request_error",
                api_url=api_url,
            )

        if position < len(pending_indexes) - 1 and config.request_delay_seconds > 0:
            time.sleep(config.request_delay_seconds)

    summary["already_present"] = len(source_rows) - len(pending_indexes)
    return rows, summary


def _build_fang_otherid_cookie() -> str:
    current_hour = datetime.now().strftime("%Y%m%d%H")
    md5_value = hashlib.md5(f"ETFio#dr{current_hour}lzkrZlt".encode("utf-8")).hexdigest()
    return f"otherid={urllib.parse.quote(md5_value)}"


def _extract_newcode_from_fang_url(url: str) -> str | None:
    match = re.search(r"/loupan/(\d+)\.htm", url)
    return match.group(1) if match else None


def _write_demo_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    fieldnames = [
        "project_id",
        "display_name",
        "development_name",
        "marketing_name",
        "district",
        "address",
        "longitude",
        "latitude",
        "longitude_wgs84",
        "latitude_wgs84",
        "longitude_gcj02",
        "latitude_gcj02",
        "coordinate_system",
        "coordinate_status",
        "coordinate_source",
        "source_baidu_longitude",
        "source_baidu_latitude",
        "official_latest_issue_date",
        "official_permit_count",
        "official_sale_area_total",
        "official_developer_names",
        "official_project_names",
        "official_permit_numbers",
        "official_usage_types",
        "sale_status",
        "property_type_text",
        "house_type_text",
        "area_min_sqm",
        "area_max_sqm",
        "area_range_text",
        "price_unit_yuan_per_sqm",
        "price_unit_text",
        "price_total_min_wan",
        "price_total_max_wan",
        "price_total_text",
        "finish_date",
        "finish_year",
        "match_confidence",
        "match_basis",
        "source_main",
        "source_aux",
        "fang_url",
        "fang_alias",
        "official_sample_bjh",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "project_id": row.get("project_id"),
                    "display_name": row.get("display_name"),
                    "development_name": row.get("development_name"),
                    "marketing_name": row.get("marketing_name"),
                    "district": row.get("district"),
                    "address": row.get("address"),
                    "longitude": row.get("longitude"),
                    "latitude": row.get("latitude"),
                    "longitude_wgs84": row.get("longitude_wgs84"),
                    "latitude_wgs84": row.get("latitude_wgs84"),
                    "longitude_gcj02": row.get("longitude_gcj02"),
                    "latitude_gcj02": row.get("latitude_gcj02"),
                    "coordinate_system": row.get("coordinate_system"),
                    "coordinate_status": row.get("coordinate_status"),
                    "coordinate_source": row.get("coordinate_source"),
                    "source_baidu_longitude": row.get("source_baidu_longitude"),
                    "source_baidu_latitude": row.get("source_baidu_latitude"),
                    "official_latest_issue_date": row.get("official_latest_issue_date"),
                    "official_permit_count": row.get("official_permit_count"),
                    "official_sale_area_total": row.get("official_sale_area_total"),
                    "official_developer_names": " | ".join(row.get("official_developer_names", [])),
                    "official_project_names": " | ".join(row.get("official_project_names", [])),
                    "official_permit_numbers": " | ".join(row.get("official_permit_numbers", [])),
                    "official_usage_types": " | ".join(row.get("official_usage_types", [])),
                    "sale_status": row.get("sale_status"),
                    "property_type_text": row.get("property_type_text"),
                    "house_type_text": row.get("house_type_text"),
                    "area_min_sqm": row.get("area_min_sqm"),
                    "area_max_sqm": row.get("area_max_sqm"),
                    "area_range_text": row.get("area_range_text"),
                    "price_unit_yuan_per_sqm": row.get("price_unit_yuan_per_sqm"),
                    "price_unit_text": row.get("price_unit_text"),
                    "price_total_min_wan": row.get("price_total_min_wan"),
                    "price_total_max_wan": row.get("price_total_max_wan"),
                    "price_total_text": row.get("price_total_text"),
                    "finish_date": row.get("finish_date"),
                    "finish_year": row.get("finish_year"),
                    "match_confidence": row.get("match_confidence"),
                    "match_basis": row.get("match_basis"),
                    "source_main": row.get("source_main"),
                    "source_aux": row.get("source_aux"),
                    "fang_url": row.get("fang_url"),
                    "fang_alias": row.get("fang_alias"),
                    "official_sample_bjh": row.get("official_sample_bjh"),
                }
            )


def _write_enriched_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    ordered_keys: List[str] = []
    seen = set()
    for row in rows:
        for key in row.keys():
            if key in seen:
                continue
            seen.add(key)
            ordered_keys.append(key)

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ordered_keys)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: _csv_value(row.get(key))
                    for key in ordered_keys
                }
            )


def _as_clean_list(value: Any) -> List[str]:
    if isinstance(value, list):
        items = value
    elif value is None:
        items = []
    else:
        items = [value]
    cleaned = []
    for item in items:
        text = _clean_text(item)
        if text:
            cleaned.append(text)
    return cleaned


def _csv_value(value: Any) -> Any:
    if isinstance(value, list):
        return " | ".join(str(item) for item in value if str(item).strip())
    return value


def _clean_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _prefer_non_empty(primary: str | None, fallback: str | None) -> str | None:
    return primary or fallback


def _extract_district(text: str | None) -> str | None:
    if not text:
        return None
    match = DISTRICT_RE.search(text)
    return match.group(1) if match else None


def _normalize_district_label(value: str | None) -> str | None:
    text = _clean_text(value)
    if not text:
        return None
    for district in KNOWN_DISTRICTS:
        if text == district:
            return district
        if district.endswith("新区") and text == district.replace("新区", ""):
            return district
        if district.endswith("区") and text == district[:-1]:
            return district
    return text


def _extract_finish_date(value: Any) -> str | None:
    if isinstance(value, list):
        for item in value:
            text = _clean_text(item)
            if text:
                return text
        return None
    return _clean_text(value)


def _strip_suffix(value: str | None, suffix: str) -> str | None:
    if not value:
        return None
    return value.removesuffix(suffix).strip() or None


def _append_source_mode(existing: Any, extra: str) -> str:
    values = []
    for raw in [existing, extra]:
        text = _clean_text(raw)
        if not text:
            continue
        for part in text.split("+"):
            token = part.strip()
            if token and token not in values:
                values.append(token)
    return "+".join(values)


def _mark_enrichment_status(row: Dict[str, Any], *, status: str, api_url: str | None = None) -> Dict[str, Any]:
    updated = dict(row)
    updated["fang_coordinate_enrichment_status"] = status
    updated["fang_coordinate_enriched_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if api_url:
        updated["fang_coordinate_api_url"] = api_url
    return updated


def _parse_first_number(value: Any) -> float | None:
    if value is None:
        return None
    match = NUMBER_RE.search(str(value))
    return float(match.group(0)) if match else None


def _parse_range(value: Any) -> Tuple[float | None, float | None]:
    if value is None:
        return None, None
    numbers = [float(item) for item in NUMBER_RE.findall(str(value))]
    if not numbers:
        return None, None
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    return min(numbers), max(numbers)


def _extract_year(value: str | None) -> int | None:
    if not value:
        return None
    match = YEAR_RE.search(value)
    return int(match.group(1)) if match else None


def _to_optional_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_optional_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _bd09_to_gcj02(longitude: float, latitude: float) -> Tuple[float, float]:
    if _prcoords_bd_gcj is None:
        raise RuntimeError(
            "PRCoords is required for BD-09 -> GCJ-02 conversion. "
            "Install PRCoords or provide pipeline/.vendor/prcoords."
        )
    gcj = _prcoords_bd_gcj((latitude, longitude))
    return gcj.lon, gcj.lat


def _bd09_to_wgs84(longitude: float, latitude: float) -> Tuple[float, float]:
    if _prcoords_bd_wgs is None:
        raise RuntimeError(
            "PRCoords is required for BD-09 -> WGS-84 conversion. "
            "Install PRCoords or provide pipeline/.vendor/prcoords."
        )
    wgs = _prcoords_bd_wgs((latitude, longitude))
    return wgs.lon, wgs.lat
