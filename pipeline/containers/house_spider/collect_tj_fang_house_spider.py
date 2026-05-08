from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_request_count(log_text: str) -> int:
    match = re.search(r"'downloader/request_count':\s*(\d+)", log_text)
    return int(match.group(1)) if match else 0


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            payload = json.loads(line)
            if isinstance(payload, dict):
                rows.append(payload)
    return rows


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _unique_key(record: Dict[str, Any]) -> Tuple[str, str, str, str]:
    return (
        str(record.get("house_id") or "").strip(),
        str(record.get("title") or "").strip(),
        str(record.get("sub_title") or "").strip(),
        str(record.get("address") or "").strip(),
    )


def main() -> int:
    output_dir = Path(os.environ.get("OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)

    repo_url = os.environ.get("HOUSESPIDER_REPO_URL", "https://github.com/zhouyanye/houseSpider.git")
    start_urls = json.loads(
        os.environ.get("CITY_START_URLS_JSON", '["https://tj.newhouse.fang.com/house/s/"]')
    )
    close_page_count = int(os.environ.get("CLOSESPIDER_PAGECOUNT", "260"))
    concurrent_requests = int(os.environ.get("CONCURRENT_REQUESTS", "1"))
    download_delay_seconds = float(os.environ.get("DOWNLOAD_DELAY_SECONDS", "2.0"))

    sample_path = output_dir / "tj_new_house_sample.jsonl"
    run_log_path = output_dir / "house_spider_run.log"
    summary_path = output_dir / "fang_list_summary.json"

    repo_dir = Path("/workspace/houseSpider")
    summary: Dict[str, Any] = {
        "generated_at": utc_now_iso(),
        "collector": "house_spider",
        "repo_url": repo_url,
        "start_urls": start_urls,
        "close_page_count": close_page_count,
        "concurrent_requests": concurrent_requests,
        "download_delay_seconds": download_delay_seconds,
        "sample_path": str(sample_path.name),
        "run_log_path": str(run_log_path.name),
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
        summary["repo_commit"] = commit
        summary["repo_commit_date"] = commit_date

        (repo_dir / "new_house_start_urls.json").write_text(
            json.dumps(start_urls, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        feeds = json.dumps({str(sample_path): {"format": "jsonlines", "overwrite": True}}, ensure_ascii=False)
        command = [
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
            f"DOWNLOAD_DELAY={download_delay_seconds}",
            "-s",
            "RANDOMIZE_DOWNLOAD_DELAY=False",
            "-s",
            f"FEEDS={feeds}",
        ]
        env = os.environ.copy()
        env["PYTHONPATH"] = str(repo_dir)
        env["SCRAPY_SETTINGS_MODULE"] = "houseSpider.settings"

        with run_log_path.open("w", encoding="utf-8") as handle:
            handle.write("COMMAND: " + " ".join(command) + "\n")
            handle.flush()
            run = subprocess.run(
                command,
                cwd=repo_dir,
                env=env,
                stdout=handle,
                stderr=subprocess.STDOUT,
                check=False,
                text=True,
            )

        log_text = run_log_path.read_text(encoding="utf-8")
        samples = read_jsonl(sample_path)
        unique_keys = {_unique_key(record) for record in samples}
        summary.update(
            {
                "exit_code": run.returncode,
                "request_count": parse_request_count(log_text),
                "sample_count_raw": len(samples),
                "sample_count_unique": len(unique_keys),
                "fields": sorted({key for row in samples for key in row.keys()}),
                "sample_items": samples[:5],
            }
        )
    except Exception as exc:
        summary["error"] = str(exc)

    write_json(summary_path, summary)
    return 0 if not summary.get("error") and int(summary.get("sample_count_unique", 0)) > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
