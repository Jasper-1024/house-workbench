from __future__ import annotations

import json
import math
from typing import Any


LEGACY_TRANSIT_TARGET_SPECS = (
    {
        "code": "tj",
        "field_name": "metro_commute_tianjin_minutes",
        "label": "天津",
    },
    {
        "code": "tjx",
        "field_name": "metro_commute_tianjinxi_minutes",
        "label": "天津西",
    },
    {
        "code": "tjb",
        "field_name": "metro_commute_tianjinbei_minutes",
        "label": "天津北",
    },
)
LEGACY_TRANSIT_TARGET_LABEL_BY_CODE = {
    spec["code"]: spec["label"] for spec in LEGACY_TRANSIT_TARGET_SPECS
}
LEGACY_TRANSIT_TARGET_FIELD_BY_CODE = {
    spec["code"]: spec["field_name"] for spec in LEGACY_TRANSIT_TARGET_SPECS
}
LEGACY_TRANSIT_TARGET_CODE_BY_LABEL = {
    spec["label"]: spec["code"] for spec in LEGACY_TRANSIT_TARGET_SPECS
}
WALKING_METERS_PER_MINUTE = 80


def _get_payload_value(payload: Any, field_name: str) -> Any:
    if isinstance(payload, dict):
        return payload.get(field_name)
    return getattr(payload, field_name, None)


def normalize_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        trimmed = value.strip()
        return trimmed or None
    trimmed = str(value).strip()
    return trimmed or None


def coerce_nonnegative_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        coerced = int(value)
        return coerced if coerced >= 0 else None

    normalized = normalize_optional_text(value)
    if normalized is None:
        return None
    try:
        coerced = int(normalized)
    except ValueError:
        return None
    return coerced if coerced >= 0 else None


def normalize_target_code(value: Any) -> str | None:
    normalized = normalize_optional_text(value)
    if normalized is None:
        return None
    return normalized.lower()


def resolve_target_label(target_code: str | None, target_label: Any) -> str | None:
    normalized_label = normalize_optional_text(target_label)
    if normalized_label is not None:
        return normalized_label
    if target_code is None:
        return None
    return LEGACY_TRANSIT_TARGET_LABEL_BY_CODE.get(target_code, target_code)


def normalize_metro_commute_target(
    raw_target: Any,
    *,
    strict: bool = False,
) -> dict[str, Any] | None:
    if not isinstance(raw_target, dict):
        if strict:
            raise ValueError("metro_commute_targets items must be objects")
        return None

    target_code = normalize_target_code(
        raw_target.get("target_code") if "target_code" in raw_target else raw_target.get("code")
    )
    target_label = resolve_target_label(
        target_code,
        raw_target.get("target_label") if "target_label" in raw_target else raw_target.get("label"),
    )
    commute_minutes_raw = (
        raw_target.get("commute_minutes")
        if "commute_minutes" in raw_target
        else raw_target.get("minutes")
    )
    commute_minutes = coerce_nonnegative_int(commute_minutes_raw)
    if target_label is None:
        if strict:
            raise ValueError("metro_commute_targets items must include target_label")
        return None
    if commute_minutes is None:
        if strict:
            raise ValueError("metro_commute_targets items must include commute_minutes")
        return None

    return {
        "target_code": target_code,
        "target_label": target_label,
        "commute_minutes": commute_minutes,
    }


def normalize_metro_commute_targets(
    value: Any,
    *,
    strict: bool = False,
) -> list[dict[str, Any]]:
    if value is None:
        return []

    raw_targets = value
    if isinstance(value, str):
        normalized = value.strip()
        if not normalized:
            return []
        try:
            raw_targets = json.loads(normalized)
        except json.JSONDecodeError:
            if strict:
                raise ValueError("metro_commute_targets must be a valid JSON list") from None
            return []

    if not isinstance(raw_targets, list):
        if strict:
            raise ValueError("metro_commute_targets must be a list")
        return []

    normalized_targets: list[dict[str, Any]] = []
    for raw_target in raw_targets:
        normalized_target = normalize_metro_commute_target(raw_target, strict=strict)
        if normalized_target is None:
            continue
        normalized_targets.append(normalized_target)
    return normalized_targets


def serialize_metro_commute_targets_json(targets: Any) -> str | None:
    normalized_targets = normalize_metro_commute_targets(targets)
    if not normalized_targets:
        return None
    return json.dumps(normalized_targets, ensure_ascii=False)


def build_legacy_metro_commute_targets(payload: Any) -> list[dict[str, Any]]:
    targets: list[dict[str, Any]] = []
    seen_codes: set[str] = set()

    for spec in LEGACY_TRANSIT_TARGET_SPECS:
        commute_minutes = coerce_nonnegative_int(_get_payload_value(payload, spec["field_name"]))
        if commute_minutes is None:
            continue
        targets.append(
            {
                "target_code": spec["code"],
                "target_label": spec["label"],
                "commute_minutes": commute_minutes,
            }
        )
        seen_codes.add(spec["code"])

    legacy_best_code = normalize_target_code(_get_payload_value(payload, "metro_commute_hub_code"))
    legacy_best_minutes = coerce_nonnegative_int(_get_payload_value(payload, "metro_commute_minutes"))
    if legacy_best_code and legacy_best_minutes is not None and legacy_best_code not in seen_codes:
        targets.append(
            {
                "target_code": legacy_best_code,
                "target_label": LEGACY_TRANSIT_TARGET_LABEL_BY_CODE.get(
                    legacy_best_code,
                    legacy_best_code,
                ),
                "commute_minutes": legacy_best_minutes,
            }
        )

    return targets


def resolve_metro_commute_targets(payload: Any) -> list[dict[str, Any]]:
    structured_targets = normalize_metro_commute_targets(
        _get_payload_value(payload, "metro_commute_targets_json")
    )
    if structured_targets:
        return structured_targets

    direct_targets = normalize_metro_commute_targets(_get_payload_value(payload, "metro_commute_targets"))
    if direct_targets:
        return direct_targets

    return build_legacy_metro_commute_targets(payload)


def estimate_walking_minutes(walking_distance_meters: Any) -> int | None:
    normalized_distance = coerce_nonnegative_int(walking_distance_meters)
    if normalized_distance is None:
        return None
    if normalized_distance == 0:
        return 0
    return max(1, math.ceil(normalized_distance / WALKING_METERS_PER_MINUTE))


def build_metro_commute_summary_text(
    *,
    station_name: Any,
    walking_distance_meters: Any,
    targets: Any,
) -> str | None:
    normalized_station_name = normalize_optional_text(station_name)
    normalized_distance = coerce_nonnegative_int(walking_distance_meters)
    walking_minutes = estimate_walking_minutes(normalized_distance)
    normalized_targets = normalize_metro_commute_targets(targets)
    if (
        normalized_station_name is None
        or normalized_distance is None
        or walking_minutes is None
        or not normalized_targets
    ):
        return None

    target_segments = [
        f"{target['target_label']} {target['commute_minutes'] + walking_minutes}min"
        for target in normalized_targets
    ]
    return f"{normalized_station_name} {normalized_distance}m/" + " ".join(target_segments)


def build_metro_commute_compatibility_fields(
    *,
    station_name: Any,
    walking_distance_meters: Any,
    targets: Any,
) -> dict[str, Any]:
    normalized_targets = normalize_metro_commute_targets(targets)
    compatibility_fields: dict[str, Any] = {
        "metro_commute_targets_json": normalized_targets or None,
        "metro_commute_tianjin_minutes": None,
        "metro_commute_tianjinxi_minutes": None,
        "metro_commute_tianjinbei_minutes": None,
        "metro_commute_hub_code": None,
        "metro_commute_minutes": None,
        "metro_commute_summary_text": build_metro_commute_summary_text(
            station_name=station_name,
            walking_distance_meters=walking_distance_meters,
            targets=normalized_targets,
        ),
    }

    best_target: dict[str, Any] | None = None
    best_target_code: str | None = None
    for target in normalized_targets:
        target_code = target.get("target_code") or LEGACY_TRANSIT_TARGET_CODE_BY_LABEL.get(
            target["target_label"]
        )
        if target_code in LEGACY_TRANSIT_TARGET_FIELD_BY_CODE:
            compatibility_fields[LEGACY_TRANSIT_TARGET_FIELD_BY_CODE[target_code]] = target[
                "commute_minutes"
            ]
        if (
            best_target is None
            or target["commute_minutes"] < best_target["commute_minutes"]
        ):
            best_target = target
            best_target_code = target_code

    if best_target is not None:
        compatibility_fields["metro_commute_hub_code"] = best_target_code
        compatibility_fields["metro_commute_minutes"] = best_target["commute_minutes"]

    return compatibility_fields
