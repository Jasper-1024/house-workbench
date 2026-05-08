from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    records: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def parse_request_count(log_text: str) -> int:
    match = re.search(r"'downloader/request_count':\s*(\d+)", log_text)
    return int(match.group(1)) if match else 0


def write_result(path: Path, payload: Dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    output_dir = Path(os.environ.get("OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)

    repo_url = os.environ.get("HOUSESPIDER_REPO_URL", "https://github.com/zhouyanye/houseSpider.git")
    start_urls = json.loads(
        os.environ.get("CITY_START_URLS_JSON", '["https://tj.newhouse.fang.com/house/s/"]')
    )
    close_page_count = int(os.environ.get("CLOSESPIDER_PAGECOUNT", "6"))
    concurrent_requests = int(os.environ.get("CONCURRENT_REQUESTS", "1"))

    sample_path = output_dir / "tj_new_house_sample.jsonl"
    run_log_path = output_dir / "house_spider_run.log"
    result_path = output_dir / "fang_validation_result.json"

    repo_dir = Path("/workspace/houseSpider")
    result: Dict[str, Any] = {
        "validated_at": utc_now_iso(),
        "viable": False,
        "path": "houseSpider/new_house_scrapy via Docker",
        "target_urls": start_urls,
        "limits": {
            "close_page_count": close_page_count,
            "concurrent_requests": concurrent_requests,
        },
        "fallback_path": {
            "list_url": "https://tj.newhouse.fang.com/house/s/",
            "detail_pattern": "https://tj.newhouse.fang.com/loupan/<newcode>.htm",
            "ajax_hint": "https://tj.newhouse.fang.com/loupan/<newcode>/house/ajax/fixtiousPhoneGet/?newcode=<newcode>",
        },
        "artifacts": {
            "sample_output": str(sample_path.name),
            "run_log": str(run_log_path.name),
            "result": str(result_path.name),
        },
    }

    try:
        subprocess.run(
            ["git", "clone", "--depth", "1", repo_url, str(repo_dir)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        commit = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        ).stdout.strip()
        commit_date = subprocess.run(
            ["git", "-C", str(repo_dir), "log", "-1", "--format=%cI"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        ).stdout.strip()
        result["house_spider"] = {
            "repo_url": repo_url,
            "commit": commit,
            "commit_date": commit_date,
        }

        (repo_dir / "new_house_start_urls.json").write_text(
            json.dumps(start_urls, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        feed_config = json.dumps(
            {str(sample_path): {"format": "jsonlines", "overwrite": True}},
            ensure_ascii=False,
        )
        run_env = os.environ.copy()
        run_env["PYTHONPATH"] = str(repo_dir)
        run_env["SCRAPY_SETTINGS_MODULE"] = "houseSpider.settings"
        scrapy_cmd = [
            "scrapy",
            "crawl",
            "new_house_scrapy",
            "-s",
            "SCHEDULER=scrapy.core.scheduler.Scheduler",
            "-s",
            "DUPEFILTER_CLASS=scrapy.dupefilters.RFPDupeFilter",
            "-s",
            "ITEM_PIPELINES={}",
            "-s",
            "DOWNLOAD_HANDLERS={}",
            "-s",
            "LOG_LEVEL=INFO",
            "-s",
            f"CONCURRENT_REQUESTS={concurrent_requests}",
            "-s",
            f"CLOSESPIDER_PAGECOUNT={close_page_count}",
            "-s",
            f"FEEDS={feed_config}",
        ]

        with run_log_path.open("w", encoding="utf-8") as log_handle:
            log_handle.write("COMMAND: " + " ".join(scrapy_cmd) + "\n")
            log_handle.flush()
            scrapy_run = subprocess.run(
                scrapy_cmd,
                cwd=repo_dir,
                env=run_env,
                check=False,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                text=True,
            )

        log_text = run_log_path.read_text(encoding="utf-8")
        samples = read_jsonl(sample_path)
        field_names = sorted({key for record in samples for key in record.keys()})

        result.update(
            {
                "scrapy_exit_code": scrapy_run.returncode,
                "request_count": parse_request_count(log_text),
                "sample_count": len(samples),
                "sample_fields": field_names,
                "sample_items": samples[:2],
                "viable": scrapy_run.returncode == 0 and bool(samples),
            }
        )
    except Exception as exc:
        result["error"] = str(exc)

    write_result(result_path, result)
    return 0 if result.get("viable") else 1


if __name__ == "__main__":
    sys.exit(main())
