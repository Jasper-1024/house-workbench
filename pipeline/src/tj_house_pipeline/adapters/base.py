from __future__ import annotations

from abc import ABC, abstractmethod
from logging import Logger

from tj_house_pipeline.http_client import BoundedHttpClient
from tj_house_pipeline.models import RunConfig, RunSummary
from tj_house_pipeline.snapshots import SnapshotWriter


class SourceAdapter(ABC):
    source_name: str

    @abstractmethod
    def run(
        self,
        *,
        config: RunConfig,
        client: BoundedHttpClient,
        snapshots: SnapshotWriter,
        logger: Logger,
        run_id: str,
    ) -> RunSummary:
        raise NotImplementedError
