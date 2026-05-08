#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROJECTS_PATH = (
    REPO_ROOT / "pipeline" / "reference_datasets" / "tianjin-first-wave-fang-projects.json"
)
DEFAULT_OUTPUT_PATH = (
    REPO_ROOT
    / "pipeline"
    / "reference_datasets"
    / "tianjin-first-wave-fang-project-boundaries.json"
)
DEFAULT_BAIDU_FINDINGS_PATH = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "baidu-boundary-probe-cdp"
    / "2026-03-31-findings.json"
)
DEFAULT_AMAP_FINDINGS_PATH = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "amap-boundary-probe"
    / "2026-03-31-findings.json"
)
DEFAULT_DUAL_SOURCE_PATH = (
    REPO_ROOT
    / "pipeline"
    / "artifacts"
    / "preserved_runs"
    / "project-boundary-dual-source"
    / "2026-03-31-additional-four-samples.json"
)
HAN_VARIANT_TRANSLATION = str.maketrans({
    "蘭": "兰",
    "雲": "云",
    "峯": "峰",
    "錦": "锦",
    "龍": "龙",
    "悅": "悦",
    "華": "华",
    "璽": "玺",
    "國": "国",
    "潤": "润",
    "灣": "湾",
    "滙": "汇",
    "臺": "台",
    "園": "园",
    "廣": "广",
    "萬": "万",
    "東": "东",
    "號": "号",
    "門": "门",
    "鈺": "钰",
})


X_PI = math.pi * 3000.0 / 180.0
EE = 0.00669342162296594323
A = 6378245.0
MCBAND = [12890594.86, 8362377.87, 5591021.0, 3481989.83, 1678043.12, 0.0]
MC2LL = [
    [
        1.410526172116255e-8,
        8.98305509648872e-6,
        -1.9939833816331,
        200.9824383106796,
        -187.2403703815547,
        91.6087516669843,
        -23.38765649603339,
        2.57121317296198,
        -0.03801003308653,
        17337981.2,
    ],
    [
        -7.435856389565537e-9,
        8.983055097726239e-6,
        -0.78625201886289,
        96.32687599759846,
        -1.85204757529826,
        -59.36935905485877,
        47.40033549296737,
        -16.50741931063887,
        2.28786674699375,
        10260144.86,
    ],
    [
        -3.030883460898826e-8,
        8.98305509983578e-6,
        0.30071316287616,
        59.74293618442277,
        7.357984074871,
        -25.38371002664745,
        13.45380521110908,
        -3.29883767235584,
        0.32710905363475,
        6856817.37,
    ],
    [
        -1.981981304930552e-8,
        8.983055099779535e-6,
        0.03278182852591,
        40.31678527705744,
        0.65659298677277,
        -4.44255534477492,
        0.85341911805263,
        0.12923347998204,
        -0.04625736007561,
        4482777.06,
    ],
    [
        3.09191371068437e-9,
        8.983055096812155e-6,
        6.995724062e-5,
        23.10934304144901,
        -0.00023663490511,
        -0.6321817810242,
        -0.00663494467273,
        0.03430082397953,
        -0.00466043876332,
        2555164.4,
    ],
    [
        2.890871144776878e-9,
        8.983055095805407e-6,
        -3.068298e-8,
        7.47137025468032,
        -3.53937994e-6,
        -0.02145144861037,
        -1.234426596e-5,
        0.00010322952773,
        -3.23890364e-6,
        826088.5,
    ],
]


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    lowered = value.translate(HAN_VARIANT_TRANSLATION).casefold()
    return re.sub(r"[\s·•．・\-—_()（）\[\]【】,.，、:：/\\\\]", "", lowered)


def _is_primary_amap_poi_info_url(url: str | None) -> bool:
    return isinstance(url, str) and "/service/poiInfo?" in url


def _is_closed(points: list[dict[str, float]]) -> bool:
    if len(points) < 2:
        return False
    first = points[0]
    last = points[-1]
    return math.isclose(first["lng"], last["lng"], abs_tol=1e-9) and math.isclose(
        first["lat"],
        last["lat"],
        abs_tol=1e-9,
    )


def _build_bbox(points: list[dict[str, float]]) -> dict[str, float]:
    if not points:
        return {}
    lng_values = [point["lng"] for point in points]
    lat_values = [point["lat"] for point in points]
    return {
        "min_lng": min(lng_values),
        "max_lng": max(lng_values),
        "min_lat": min(lat_values),
        "max_lat": max(lat_values),
    }


def _build_geometry(coordinate_system: str, points: list[dict[str, float]]) -> dict[str, Any]:
    return {
        "coordinate_system": coordinate_system,
        "point_count": len(points),
        "closed": _is_closed(points),
        "bbox": _build_bbox(points),
        "points": points,
    }


def _out_of_china(lng: float, lat: float) -> bool:
    return not (73.66 < lng < 135.05 and 3.86 < lat < 53.55)


def _transform_lat(lng: float, lat: float) -> float:
    value = (
        -100.0
        + 2.0 * lng
        + 3.0 * lat
        + 0.2 * lat * lat
        + 0.1 * lng * lat
        + 0.2 * math.sqrt(abs(lng))
    )
    value += (
        (20.0 * math.sin(6.0 * lng * math.pi) + 20.0 * math.sin(2.0 * lng * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (20.0 * math.sin(lat * math.pi) + 40.0 * math.sin(lat / 3.0 * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (160.0 * math.sin(lat / 12.0 * math.pi) + 320 * math.sin(lat * math.pi / 30.0))
        * 2.0
        / 3.0
    )
    return value


def _transform_lng(lng: float, lat: float) -> float:
    value = (
        300.0
        + lng
        + 2.0 * lat
        + 0.1 * lng * lng
        + 0.1 * lng * lat
        + 0.1 * math.sqrt(abs(lng))
    )
    value += (
        (20.0 * math.sin(6.0 * lng * math.pi) + 20.0 * math.sin(2.0 * lng * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (20.0 * math.sin(lng * math.pi) + 40.0 * math.sin(lng / 3.0 * math.pi))
        * 2.0
        / 3.0
    )
    value += (
        (150.0 * math.sin(lng / 12.0 * math.pi) + 300.0 * math.sin(lng / 30.0 * math.pi))
        * 2.0
        / 3.0
    )
    return value


def gcj02_to_wgs84(lng: float, lat: float) -> tuple[float, float]:
    if _out_of_china(lng, lat):
        return lng, lat
    d_lat = _transform_lat(lng - 105.0, lat - 35.0)
    d_lng = _transform_lng(lng - 105.0, lat - 35.0)
    rad_lat = lat / 180.0 * math.pi
    magic = math.sin(rad_lat)
    magic = 1 - EE * magic * magic
    sqrt_magic = math.sqrt(magic)
    d_lat = (d_lat * 180.0) / (((A * (1 - EE)) / (magic * sqrt_magic)) * math.pi)
    d_lng = (d_lng * 180.0) / ((A / sqrt_magic * math.cos(rad_lat)) * math.pi)
    return lng - d_lng, lat - d_lat


def gcj02_to_bd09(lng: float, lat: float) -> tuple[float, float]:
    z = math.sqrt(lng * lng + lat * lat) + 0.00002 * math.sin(lat * X_PI)
    theta = math.atan2(lat, lng) + 0.000003 * math.cos(lng * X_PI)
    return z * math.cos(theta) + 0.0065, z * math.sin(theta) + 0.006


def bd09_to_gcj02(lng: float, lat: float) -> tuple[float, float]:
    x = lng - 0.0065
    y = lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * X_PI)
    theta = math.atan2(y, x) - 0.000003 * math.cos(x * X_PI)
    return z * math.cos(theta), z * math.sin(theta)


def _baidu_convertor(x: float, y: float, factor: list[float]) -> tuple[float, float]:
    new_lng = factor[0] + factor[1] * abs(x)
    ratio = abs(y) / factor[9]
    new_lat = (
        factor[2]
        + factor[3] * ratio
        + factor[4] * ratio**2
        + factor[5] * ratio**3
        + factor[6] * ratio**4
        + factor[7] * ratio**5
        + factor[8] * ratio**6
    )
    return (-new_lng if x < 0 else new_lng), (-new_lat if y < 0 else new_lat)


def baidu_mercator_to_bd09ll(lng: float, lat: float) -> tuple[float, float]:
    factor = MC2LL[-1]
    abs_lat = abs(lat)
    for band, candidate in zip(MCBAND, MC2LL):
        if abs_lat >= band:
            factor = candidate
            break
    return _baidu_convertor(lng, lat, factor)


def _convert_points(
    points: list[dict[str, float]],
    converter: Any,
) -> list[dict[str, float]]:
    converted: list[dict[str, float]] = []
    for point in points:
        new_lng, new_lat = converter(point["lng"], point["lat"])
        converted.append({"lng": round(float(new_lng), 9), "lat": round(float(new_lat), 9)})
    return converted


def _parse_point_list(raw_points: Any) -> list[dict[str, float]]:
    if not isinstance(raw_points, list):
        return []
    result: list[dict[str, float]] = []
    for raw_point in raw_points:
        if not isinstance(raw_point, dict):
            continue
        lng = raw_point.get("lng")
        lat = raw_point.get("lat")
        if not isinstance(lng, (int, float)) or not isinstance(lat, (int, float)):
            continue
        result.append({"lng": float(lng), "lat": float(lat)})
    return result


def _parse_amap_aoi_value(value: str | None) -> list[dict[str, float]]:
    if not value or not isinstance(value, str):
        return []
    result: list[dict[str, float]] = []
    for pair in value.split("_"):
        try:
            lng_text, lat_text = pair.split(",", 1)
            result.append({"lng": float(lng_text), "lat": float(lat_text)})
        except ValueError:
            continue
    return result


def _match_project(projects: list[dict[str, Any]], query: str) -> dict[str, Any]:
    query_norm = _normalize_text(query)
    candidates: list[tuple[int, str, dict[str, Any]]] = []
    for project in projects:
        variants = [
            project.get("display_name"),
            project.get("marketing_name"),
            project.get("development_name"),
        ]
        for variant in variants:
            variant_text = variant if isinstance(variant, str) else None
            variant_norm = _normalize_text(variant_text)
            if not variant_norm:
                continue
            if query_norm == variant_norm:
                candidates.append((0, variant_norm, project))
            elif query_norm in variant_norm:
                candidates.append((1, variant_norm, project))
            elif variant_norm in query_norm:
                candidates.append((2, variant_norm, project))
    if not candidates:
        raise ValueError(f"unable to match project for query: {query}")

    candidates.sort(key=lambda item: (item[0], abs(len(item[1]) - len(query_norm))))
    best_project = candidates[0][2]
    best_project_id = best_project.get("project_id")
    for score, _, candidate_project in candidates[1:]:
        if score != candidates[0][0]:
            break
        if candidate_project.get("project_id") != best_project_id:
            raise ValueError(f"ambiguous project match for query: {query}")
    return best_project


def _extract_amap_overlay_points(artifact_dir: Path) -> list[dict[str, float]]:
    overlay_path = artifact_dir / "boundary_overlay_candidate.json"
    if not overlay_path.exists():
        return []
    payload = _load_json(overlay_path)
    overlays = payload.get("polygonOverlays")
    if not isinstance(overlays, list):
        return []
    for overlay in overlays:
        if not isinstance(overlay, dict):
            continue
        path_payload = overlay.get("path")
        if not isinstance(path_payload, dict):
            continue
        points = _parse_point_list(path_payload.get("points"))
        if len(points) >= 3:
            return points
    return []


def _extract_amap_poi_aoi_points(artifact_dir: Path, query: str) -> list[dict[str, float]]:
    query_norm = _normalize_text(query)
    best_points: list[dict[str, float]] = []
    best_score = 99

    for meta_path in sorted(artifact_dir.glob("[0-9][0-9][0-9].json")):
        metadata = _load_json(meta_path)
        if not isinstance(metadata, dict):
            continue
        url = metadata.get("url")
        if not _is_primary_amap_poi_info_url(url):
            continue
        body_path = meta_path.with_suffix(".txt")
        if not body_path.exists():
            continue
        try:
            body = _load_json(body_path)
        except json.JSONDecodeError:
            continue
        poi_list = body.get("data", {}).get("poi_list", [])
        if not isinstance(poi_list, list):
            continue
        for poi in poi_list:
            if not isinstance(poi, dict):
                continue
            domain_list = poi.get("domain_list")
            if not isinstance(domain_list, list):
                continue
            aoi_value: str | None = None
            for domain_item in domain_list:
                if not isinstance(domain_item, dict):
                    continue
                if domain_item.get("name") == "aoi" and isinstance(domain_item.get("value"), str):
                    aoi_value = domain_item["value"]
                    break
            points = _parse_amap_aoi_value(aoi_value)
            if len(points) < 3:
                continue
            poi_name = poi.get("name") or poi.get("disp_name") or ""
            poi_name_norm = _normalize_text(str(poi_name))
            score = 2
            if poi_name_norm == query_norm:
                score = 0
            elif query_norm in poi_name_norm or poi_name_norm in query_norm:
                score = 1
            if score < best_score:
                best_points = points
                best_score = score
    return best_points


def _extract_baidu_points(artifact_dir: Path) -> list[dict[str, float]]:
    candidate_path = artifact_dir / "boundary_innerPoints_candidate.json"
    if not candidate_path.exists():
        return []
    payload = _load_json(candidate_path)
    return _parse_point_list(payload.get("points"))


def _build_record_from_baidu(
    project: dict[str, Any],
    query: str,
    artifact_dir: Path,
    captured_at: str | None,
) -> dict[str, Any]:
    bd_mercator_points = _extract_baidu_points(artifact_dir)
    if len(bd_mercator_points) < 3:
        raise ValueError(f"no usable baidu boundary points: {query}")
    bd09_points = _convert_points(bd_mercator_points, baidu_mercator_to_bd09ll)
    gcj02_points = _convert_points(bd09_points, bd09_to_gcj02)
    wgs84_points = _convert_points(gcj02_points, gcj02_to_wgs84)
    return {
        "project_id": project["project_id"],
        "display_name": project.get("display_name"),
        "district": project.get("district"),
        "query": query,
        "boundary_type": "project_polygon",
        "source": "baidu_consumer_page",
        "source_detail": "window.innerPoints",
        "confidence": "high",
        "captured_at": captured_at,
        "source_artifact_path": str(artifact_dir.relative_to(REPO_ROOT)),
        "notes": [
            "preferred-source:baidu-first",
            "raw-baidu-geometry-preserved",
        ],
        "geometry_gcj02": _build_geometry("gcj02", gcj02_points),
        "geometry_wgs84": _build_geometry("wgs84", wgs84_points),
        "geometry_bd09ll": _build_geometry("bd09ll", bd09_points),
        "geometry_bd_mercator": _build_geometry("baidu-mercator", bd_mercator_points),
    }


def _build_record_from_amap(
    project: dict[str, Any],
    query: str,
    artifact_dir: Path,
    captured_at: str | None,
) -> dict[str, Any]:
    gcj02_points = _extract_amap_overlay_points(artifact_dir)
    source_detail = "boundary_overlay_candidate"
    confidence = "high"
    if len(gcj02_points) < 3:
        gcj02_points = _extract_amap_poi_aoi_points(artifact_dir, query)
        source_detail = "poi_info_aoi"
        confidence = "medium"
    if len(gcj02_points) < 3:
        raise ValueError(f"no usable amap boundary points: {query}")

    wgs84_points = _convert_points(gcj02_points, gcj02_to_wgs84)
    bd09_points = _convert_points(gcj02_points, gcj02_to_bd09)
    return {
        "project_id": project["project_id"],
        "display_name": project.get("display_name"),
        "district": project.get("district"),
        "query": query,
        "boundary_type": "project_polygon",
        "source": "amap_consumer_page",
        "source_detail": source_detail,
        "confidence": confidence,
        "captured_at": captured_at,
        "source_artifact_path": str(artifact_dir.relative_to(REPO_ROOT)),
        "notes": [
            "preferred-source:baidu-first",
            "amap-used-as-fallback-or-supplement",
        ],
        "geometry_gcj02": _build_geometry("gcj02", gcj02_points),
        "geometry_wgs84": _build_geometry("wgs84", wgs84_points),
        "geometry_bd09ll": _build_geometry("bd09ll", bd09_points),
        "geometry_bd_mercator": None,
    }


def _has_baidu_boundary(sample: dict[str, Any]) -> bool:
    return bool(
        sample.get("has_boundary")
        or sample.get("has_boundary_inner_points")
        or sample.get("point_count")
    )


def _has_amap_boundary(sample: dict[str, Any]) -> bool:
    return bool(
        sample.get("has_boundary_overlay_candidate")
        or sample.get("poi_info_has_aoi")
        or sample.get("boundary_point_count")
        or sample.get("overlay_point_count")
    )


def build_reference_records(
    *,
    projects_path: Path,
    baidu_findings_path: Path,
    amap_findings_path: Path,
    dual_source_path: Path,
) -> list[dict[str, Any]]:
    projects = _load_json(projects_path)
    if not isinstance(projects, list):
        raise ValueError("projects dataset must be a JSON list")

    baidu_findings = _load_json(baidu_findings_path)
    amap_findings = _load_json(amap_findings_path)
    dual_source = _load_json(dual_source_path)

    sample_by_query: dict[str, dict[str, Any]] = {}

    for sample in baidu_findings.get("samples", []):
        if not isinstance(sample, dict) or not isinstance(sample.get("query"), str):
            continue
        key = _normalize_text(sample["query"])
        bucket = sample_by_query.setdefault(key, {"query": sample["query"]})
        bucket["baidu"] = sample
        bucket.setdefault("captured_at", baidu_findings.get("captured_at"))

    for sample in amap_findings.get("samples", []):
        if not isinstance(sample, dict) or not isinstance(sample.get("query"), str):
            continue
        key = _normalize_text(sample["query"])
        bucket = sample_by_query.setdefault(key, {"query": sample["query"]})
        bucket["amap"] = sample
        bucket.setdefault("captured_at", amap_findings.get("captured_at"))

    for sample in dual_source.get("samples", []):
        if not isinstance(sample, dict) or not isinstance(sample.get("query"), str):
            continue
        key = _normalize_text(sample["query"])
        bucket = sample_by_query.setdefault(key, {"query": sample["query"]})
        bucket["recommended_boundary_source"] = sample.get("recommended_boundary_source")
        if isinstance(sample.get("baidu"), dict):
            bucket["baidu"] = {**bucket.get("baidu", {}), **sample["baidu"]}
        if isinstance(sample.get("amap"), dict):
            bucket["amap"] = {**bucket.get("amap", {}), **sample["amap"]}
        bucket["captured_at"] = dual_source.get("captured_at") or bucket.get("captured_at")

    records: list[dict[str, Any]] = []
    for sample in sample_by_query.values():
        query = sample["query"]
        project = _match_project(projects, query)
        recommended_source = sample.get("recommended_boundary_source")
        baidu_sample = sample.get("baidu") if isinstance(sample.get("baidu"), dict) else {}
        amap_sample = sample.get("amap") if isinstance(sample.get("amap"), dict) else {}
        captured_at = sample.get("captured_at")

        selected_source: str | None = None
        if recommended_source == "baidu" and _has_baidu_boundary(baidu_sample):
            selected_source = "baidu"
        elif recommended_source == "amap" and _has_amap_boundary(amap_sample):
            selected_source = "amap"
        elif _has_baidu_boundary(baidu_sample):
            selected_source = "baidu"
        elif _has_amap_boundary(amap_sample):
            selected_source = "amap"

        if selected_source == "baidu":
            artifact_dir = REPO_ROOT / str(baidu_sample["artifact_dir"])
            records.append(_build_record_from_baidu(project, query, artifact_dir, captured_at))
        elif selected_source == "amap":
            artifact_dir = REPO_ROOT / str(amap_sample["artifact_dir"])
            records.append(_build_record_from_amap(project, query, artifact_dir, captured_at))

    records.sort(key=lambda item: (item.get("district") or "", item.get("display_name") or ""))
    return records


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the offline project-boundary reference dataset from preserved artifacts."
    )
    parser.add_argument("--projects-path", default=str(DEFAULT_PROJECTS_PATH))
    parser.add_argument("--baidu-findings-path", default=str(DEFAULT_BAIDU_FINDINGS_PATH))
    parser.add_argument("--amap-findings-path", default=str(DEFAULT_AMAP_FINDINGS_PATH))
    parser.add_argument("--dual-source-path", default=str(DEFAULT_DUAL_SOURCE_PATH))
    parser.add_argument("--output-path", default=str(DEFAULT_OUTPUT_PATH))
    args = parser.parse_args()

    records = build_reference_records(
        projects_path=Path(args.projects_path).expanduser().resolve(),
        baidu_findings_path=Path(args.baidu_findings_path).expanduser().resolve(),
        amap_findings_path=Path(args.amap_findings_path).expanduser().resolve(),
        dual_source_path=Path(args.dual_source_path).expanduser().resolve(),
    )

    output_path = Path(args.output_path).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "output_path": str(output_path),
                "record_count": len(records),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
