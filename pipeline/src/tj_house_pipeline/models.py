from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class RequestBounds:
    page_limit: int = 1
    page_size: int = 10
    detail_limit: int = 0
    delay_seconds: float = 1.0


@dataclass
class RunConfig:
    source: str
    output_root: Path
    request_bounds: RequestBounds = field(default_factory=RequestBounds)
    source_options: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RequestRecord:
    method: str
    url: str
    params: Optional[Dict[str, Any]] = None
    json_body: Optional[Dict[str, Any]] = None
    headers: Optional[Dict[str, str]] = None


@dataclass
class ResponseRecord:
    status_code: int
    headers: Dict[str, str]
    body: Any


@dataclass
class RunSummary:
    source: str
    run_id: str
    success: bool
    requests_made: int
    normalized_counts: Dict[str, int] = field(default_factory=dict)
    raw_snapshots: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

