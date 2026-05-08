from __future__ import annotations

import json
from typing import Any

from .models import (
    DEVELOPMENT_FIELDS,
    DEMO_PROJECT_FIELDS,
    JSON_TEXT_FIELDS,
    PROJECT_FIELD_SET,
    Development,
    ManualOverride,
    Permit,
    Project,
    SourceValue,
)


DEFAULT_IMPORT_SOURCE = "demo_import"


def _json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_load(raw_value: str) -> Any:
    return json.loads(raw_value)


def _coerce_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _pick_index_or_single(values: list[str], index: int) -> str | None:
    if not values:
        return None
    if index < len(values):
        return values[index]
    if len(values) == 1:
        return values[0]
    return None


def _unique_nonempty(values: list[str | None]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def build_development_from_record(record: dict[str, Any]) -> Development:
    return Development.from_demo_record(record)


def build_permits_from_record(record: dict[str, Any]) -> list[Permit]:
    project_id = record["project_id"]
    source_name = record.get("source_main") or DEFAULT_IMPORT_SOURCE
    permit_numbers = _coerce_string_list(record.get("official_permit_numbers"))
    project_names = _coerce_string_list(record.get("official_project_names"))
    developer_names = _coerce_string_list(record.get("official_developer_names"))
    usage_types = _coerce_string_list(record.get("official_usage_types"))
    requested_count = record.get("official_permit_count")
    issue_date = record.get("official_latest_issue_date")
    sample_bjh = record.get("official_sample_bjh")

    max_count = max(
        len(permit_numbers),
        len(project_names),
        len(developer_names),
        len(usage_types),
        int(requested_count) if isinstance(requested_count, int) and requested_count > 0 else 0,
    )

    permits: list[Permit] = []
    for index in range(max_count):
        permit_number = _pick_index_or_single(permit_numbers, index)
        permit_key = permit_number or f"idx-{index + 1}"
        permits.append(
            Permit(
                permit_id=f"{project_id}:{permit_key}",
                project_id=project_id,
                sort_order=index,
                permit_number=permit_number,
                project_name=_pick_index_or_single(project_names, index),
                developer_name=_pick_index_or_single(developer_names, index),
                usage_type=_pick_index_or_single(usage_types, index),
                issue_date=issue_date if isinstance(issue_date, str) else None,
                sample_bjh=sample_bjh if isinstance(sample_bjh, str) else None,
                source_name=source_name,
            )
        )
    return permits


def build_source_values_from_record(record: dict[str, Any]) -> list[SourceValue]:
    project_id = record["project_id"]
    source_name = record.get("source_main") or DEFAULT_IMPORT_SOURCE
    source_values: list[SourceValue] = []

    for field_name in DEMO_PROJECT_FIELDS:
        if field_name == "project_id":
            continue
        value = record.get(field_name)
        if value is None:
            continue
        source_values.append(
            SourceValue(
                source_value_id=f"{project_id}:{field_name}:{source_name}",
                project_id=project_id,
                field_name=field_name,
                source_name=source_name,
                field_value=_json_dump(value),
                is_selected=True,
            )
        )

    return source_values


def build_manual_overrides_from_record(record: dict[str, Any]) -> list[ManualOverride]:
    project_id = record["project_id"]
    raw_overrides = record.get("manual_overrides")
    if not isinstance(raw_overrides, dict):
        return []

    overrides: list[ManualOverride] = []
    for field_name, value in raw_overrides.items():
        if field_name not in PROJECT_FIELD_SET or field_name == "project_id" or value is None:
            continue
        overrides.append(
            ManualOverride(
                override_id=f"{project_id}:{field_name}",
                project_id=project_id,
                field_name=field_name,
                field_value=_json_dump(value),
                note="imported-from-demo-json",
            )
        )
    return overrides


def build_project_payload(
    development: Development,
    permits: list[Permit],
    source_values: list[SourceValue],
    overrides: list[ManualOverride],
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for field_name in DEVELOPMENT_FIELDS:
        value = getattr(development, field_name)
        if field_name in JSON_TEXT_FIELDS and isinstance(value, str):
            payload[field_name] = _json_load(value)
        else:
            payload[field_name] = value

    payload["official_latest_issue_date"] = max(
        (permit.issue_date for permit in permits if permit.issue_date),
        default=None,
    )
    payload["official_permit_count"] = len(permits)
    payload["official_developer_names"] = _unique_nonempty(
        [permit.developer_name for permit in permits]
    )
    payload["official_project_names"] = _unique_nonempty([permit.project_name for permit in permits])
    payload["official_permit_numbers"] = _unique_nonempty(
        [permit.permit_number for permit in permits]
    )
    payload["official_usage_types"] = _unique_nonempty([permit.usage_type for permit in permits])

    for source_value in source_values:
        if not source_value.is_selected or source_value.field_name not in PROJECT_FIELD_SET:
            continue
        payload[source_value.field_name] = _json_load(source_value.field_value)

    for override in overrides:
        if override.field_name not in PROJECT_FIELD_SET:
            continue
        payload[override.field_name] = _json_load(override.field_value)

    return payload


def build_project_from_normalized(
    development: Development,
    permits: list[Permit],
    source_values: list[SourceValue],
    overrides: list[ManualOverride],
    *,
    raw_payload: dict[str, Any] | None = None,
) -> Project:
    return Project.from_payload(
        build_project_payload(
            development=development,
            permits=permits,
            source_values=source_values,
            overrides=overrides,
        ),
        raw_payload=raw_payload,
    )
