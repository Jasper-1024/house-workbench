from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from tj_house_pipeline.models import RequestBounds, RunConfig


def _as_dict(value: Any, field_name: str) -> Dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a JSON object")
    return value


def load_config(path: str) -> RunConfig:
    config_path = Path(path).resolve()
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("config root must be a JSON object")

    source = raw.get("source")
    if not source or not isinstance(source, str):
        raise ValueError("config.source must be a non-empty string")

    output_root = Path(raw.get("output_root", "artifacts"))
    if not output_root.is_absolute():
        output_root = (config_path.parent / output_root).resolve()
    bounds_raw = _as_dict(raw.get("request_bounds"), "request_bounds")
    request_bounds = RequestBounds(
        page_limit=int(bounds_raw.get("page_limit", 1)),
        page_size=int(bounds_raw.get("page_size", 10)),
        detail_limit=int(bounds_raw.get("detail_limit", 0)),
        delay_seconds=float(bounds_raw.get("delay_seconds", 1.0)),
    )

    return RunConfig(
        source=source,
        output_root=output_root,
        request_bounds=request_bounds,
        source_options=_as_dict(raw.get("source_options"), "source_options"),
    )
