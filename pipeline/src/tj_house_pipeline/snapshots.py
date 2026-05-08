from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List

from tj_house_pipeline.models import RequestRecord, ResponseRecord, RunSummary


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class SnapshotWriter:
    def __init__(self, output_root: Path, source: str, run_id: str) -> None:
        self.run_dir = output_root / source / run_id
        self.raw_dir = self.run_dir / "raw"
        self.normalized_dir = self.run_dir / "normalized"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.normalized_dir.mkdir(parents=True, exist_ok=True)
        self._raw_paths: List[str] = []
        self._normalized_counts: Dict[str, int] = {}

    def save_raw(
        self,
        *,
        label: str,
        request_record: RequestRecord,
        response_record: ResponseRecord,
        collected_at: str,
    ) -> str:
        path = self.raw_dir / f"{label}.json"
        payload = {
            "collected_at": collected_at,
            "request": asdict(request_record),
            "response": asdict(response_record),
        }
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._raw_paths.append(str(path.relative_to(self.run_dir)))
        return str(path)

    def append_normalized(
        self,
        *,
        record_type: str,
        records: Iterable[Dict[str, Any]],
    ) -> str:
        path = self.normalized_dir / f"{record_type}.jsonl"
        count = 0
        with path.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1

        self._normalized_counts[record_type] = self._normalized_counts.get(record_type, 0) + count
        return str(path)

    def write_summary(self, summary: RunSummary) -> str:
        path = self.run_dir / "run_summary.json"
        payload = {
            "source": summary.source,
            "run_id": summary.run_id,
            "success": summary.success,
            "requests_made": summary.requests_made,
            "normalized_counts": summary.normalized_counts,
            "raw_snapshots": summary.raw_snapshots,
            "notes": summary.notes,
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(path)

    @property
    def raw_paths(self) -> List[str]:
        return list(self._raw_paths)

    @property
    def normalized_counts(self) -> Dict[str, int]:
        return dict(self._normalized_counts)
