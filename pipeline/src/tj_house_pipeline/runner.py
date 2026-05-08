from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from tj_house_pipeline.adapters import (
    EncryptedOfficialAdapter,
    FangValidationAdapter,
    LegacyOfficialAdapter,
)
from tj_house_pipeline.http_client import BoundedHttpClient
from tj_house_pipeline.logging_utils import configure_logging
from tj_house_pipeline.models import RunConfig, RunSummary
from tj_house_pipeline.snapshots import SnapshotWriter


ADAPTERS = {
    "legacy_official": LegacyOfficialAdapter,
    "encrypted_official": EncryptedOfficialAdapter,
    "fang_validation": FangValidationAdapter,
}


def run_ingestion(config: RunConfig) -> RunSummary:
    adapter_cls = ADAPTERS.get(config.source)
    if adapter_cls is None:
        raise ValueError(f"unsupported source: {config.source}")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snapshots = SnapshotWriter(config.output_root, config.source, run_id)
    logger = configure_logging(snapshots.run_dir / "run.log")
    logger.info("starting run source=%s run_id=%s", config.source, run_id)

    client = BoundedHttpClient(delay_seconds=config.request_bounds.delay_seconds)
    adapter = adapter_cls()
    summary = adapter.run(
        config=config,
        client=client,
        snapshots=snapshots,
        logger=logger,
        run_id=run_id,
    )
    snapshots.write_summary(summary)
    logger.info("completed run source=%s success=%s requests=%s", config.source, summary.success, summary.requests_made)
    return summary
