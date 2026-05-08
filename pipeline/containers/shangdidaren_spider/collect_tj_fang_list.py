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


RUNNER_SPIDER = """
import re
import scrapy


class TjSoufangSpider(scrapy.Spider):
    name = "soufangwang_tj"
    allowed_domains = ["fang.com"]
    start_urls = {start_urls!r}

    def parse(self, response):
        yield from self.parse_new(response)

    def parse_new(self, response):
        lis = response.xpath("//div[@class='nhouse_list']/div/ul/li")
        for li in lis:
            name = re.sub(r"\\s", "", "".join(li.xpath(".//div[contains(@class,'house_value')]//a/text()").getall()))
            rank = 4.5
            house_info = re.sub(r"\\s", "", "".join(li.xpath(".//div[contains(@class,'house_type')]//text()").getall()))
            position = li.xpath(".//div[@class='address']/a/@title").get()
            origin_url = response.urljoin(li.xpath(".//div[@class='address']/a/@href").get())
            onsale = li.xpath(".//div[@class='fangyuan']/span/text()").get()
            special = " ".join(li.xpath(".//div[@class='fangyuan']/a/text()").getall())
            price = re.sub(r"\\s", "", "".join(li.xpath(".//div[@class='nhouse_price']//text()").getall()))
            yield {{
                "name": name,
                "rank": rank,
                "house_info": house_info,
                "position": position,
                "onsale": onsale,
                "special": special,
                "price": price,
                "origin_url": origin_url,
                "city": "天津",
                "province": "天津",
            }}

        next_href = response.xpath("//div[@class='page']//a[@class='next']/@href").get()
        if next_href:
            yield response.follow(next_href, callback=self.parse_new)
"""


def main() -> int:
    output_dir = Path(os.environ.get("OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)

    repo_url = os.environ.get("SPIDER_REPO_URL", "https://github.com/shangdidaren/spider.git")
    start_urls = json.loads(os.environ.get("CITY_START_URLS_JSON", '["https://tj.newhouse.fang.com/house/s/"]'))
    page_limit = int(os.environ.get("CLOSESPIDER_PAGECOUNT", "25"))
    concurrent_requests = int(os.environ.get("CONCURRENT_REQUESTS", "1"))
    download_delay_seconds = float(os.environ.get("DOWNLOAD_DELAY_SECONDS", "3.0"))

    repo_dir = Path("/workspace/spider")
    runner_spider_path = repo_dir / "fang" / "spiders" / "tj_soufang_runner.py"
    sample_path = output_dir / "tj_new_house_sample.jsonl"
    run_log_path = output_dir / "collector_run.log"
    summary_path = output_dir / "fang_list_summary.json"

    result: Dict[str, Any] = {
        "generated_at": utc_now_iso(),
        "repo_url": repo_url,
        "start_urls": start_urls,
        "page_limit": page_limit,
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
        result["repo_commit"] = commit
        result["repo_commit_date"] = commit_date

        runner_spider_path.write_text(RUNNER_SPIDER.format(start_urls=start_urls), encoding="utf-8")

        feeds = json.dumps({str(sample_path): {"format": "jsonlines", "overwrite": True}}, ensure_ascii=False)
        command = [
            "scrapy",
            "crawl",
            "soufangwang_tj",
            "-s",
            "ITEM_PIPELINES={}",
            "-s",
            "SCHEDULER=scrapy.core.scheduler.Scheduler",
            "-s",
            "DUPEFILTER_CLASS=scrapy.dupefilters.RFPDupeFilter",
            "-s",
            "LOG_LEVEL=INFO",
            "-s",
            f"CONCURRENT_REQUESTS={concurrent_requests}",
            "-s",
            f"CLOSESPIDER_PAGECOUNT={page_limit}",
            "-s",
            f"DOWNLOAD_DELAY={download_delay_seconds}",
            "-s",
            f"FEEDS={feeds}",
        ]
        env = os.environ.copy()
        env["PYTHONPATH"] = str(repo_dir)
        env["SCRAPY_SETTINGS_MODULE"] = "fang.settings"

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
        unique_keys = {
            (
                str(item.get("origin_url") or "").strip(),
                str(item.get("name") or "").strip(),
                str(item.get("position") or "").strip(),
            )
            for item in samples
        }
        result.update(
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
        result["error"] = str(exc)

    write_json(summary_path, result)
    if result.get("error"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
