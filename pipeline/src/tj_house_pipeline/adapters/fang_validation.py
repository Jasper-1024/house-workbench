from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tj_house_pipeline.adapters.base import SourceAdapter
from tj_house_pipeline.http_client import BoundedHttpClient
from tj_house_pipeline.models import RunConfig, RunSummary
from tj_house_pipeline.snapshots import SnapshotWriter


class FangValidationAdapter(SourceAdapter):
    source_name = "fang_validation"

    def run(
        self,
        *,
        config: RunConfig,
        client: BoundedHttpClient,
        snapshots: SnapshotWriter,
        logger,
        run_id: str,
    ) -> RunSummary:
        repo_root = Path(__file__).resolve().parents[3]
        dockerfile = repo_root / "containers" / "house_spider" / "Dockerfile"
        image_tag = str(config.source_options.get("docker_image", "tj-house-fang-validation:latest"))
        repo_url = str(
            config.source_options.get(
                "repo_url",
                "https://github.com/zhouyanye/houseSpider.git",
            )
        )
        city_start_urls = config.source_options.get("city_start_urls", ["https://tj.newhouse.fang.com/house/s/"])
        close_page_count = int(config.source_options.get("close_page_count", 6))
        concurrent_requests = int(config.source_options.get("concurrent_requests", 1))
        build_log_path = snapshots.run_dir / "docker_build.log"
        container_log_path = snapshots.run_dir / "docker_run.log"
        result_path = snapshots.run_dir / "fang_validation_result.json"

        logger.info("building fang validation image=%s", image_tag)
        with build_log_path.open("w", encoding="utf-8") as build_log:
            subprocess.run(
                [
                    "docker",
                    "build",
                    "-t",
                    image_tag,
                    "-f",
                    str(dockerfile),
                    str(repo_root),
                ],
                check=True,
                stdout=build_log,
                stderr=subprocess.STDOUT,
                text=True,
            )

        logger.info("running fang validation container output_dir=%s", snapshots.run_dir)
        with container_log_path.open("w", encoding="utf-8") as container_log:
            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-e",
                    "OUTPUT_DIR=/output",
                    "-e",
                    f"HOUSESPIDER_REPO_URL={repo_url}",
                    "-e",
                    f"CITY_START_URLS_JSON={json.dumps(city_start_urls, ensure_ascii=False)}",
                    "-e",
                    f"CLOSESPIDER_PAGECOUNT={close_page_count}",
                    "-e",
                    f"CONCURRENT_REQUESTS={concurrent_requests}",
                    "-v",
                    f"{snapshots.run_dir.resolve()}:/output",
                    image_tag,
                ],
                check=True,
                stdout=container_log,
                stderr=subprocess.STDOUT,
                text=True,
            )

        result = json.loads(result_path.read_text(encoding="utf-8"))
        snapshots.append_normalized(
            record_type="validation_result",
            records=[
                {
                    "source": self.source_name,
                    "record_type": "validation_result",
                    "collected_at": result.get("validated_at"),
                    "identifiers": {
                        "source_identifier": "houseSpider/new_house_scrapy",
                        "project_name": None,
                        "developer_name": None,
                        "permit_number": None,
                    },
                    "provenance": {
                        "run_id": run_id,
                        "source": self.source_name,
                        "record_type": "validation_result",
                    },
                    "data": result,
                }
            ],
        )

        notes = [
            "Use the container workflow under pipeline/containers/house_spider for isolated Fang validation.",
            f"docker_build_log={build_log_path.relative_to(snapshots.run_dir)}",
            f"docker_run_log={container_log_path.relative_to(snapshots.run_dir)}",
            f"validation_result={result_path.relative_to(snapshots.run_dir)}",
        ]
        if result.get("fallback_path"):
            notes.append("fallback_path=documented")

        return RunSummary(
            source=self.source_name,
            run_id=run_id,
            success=bool(result.get("viable")),
            requests_made=int(result.get("request_count", 0)),
            normalized_counts=snapshots.normalized_counts,
            raw_snapshots=snapshots.raw_paths,
            notes=notes,
        )
