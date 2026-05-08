from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests


@dataclass
class FangBrowserStateClient:
    storage_state_path: Path | None
    page_delay_seconds: float
    image_delay_seconds: float
    timeout_seconds: float

    def __post_init__(self) -> None:
        state: dict[str, Any] = {}
        if self.storage_state_path is not None:
            state = json.loads(self.storage_state_path.read_text(encoding="utf-8"))
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/135.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            }
        )
        for cookie in state.get("cookies", []):
            if not isinstance(cookie, dict):
                continue
            self._session.cookies.set(
                cookie.get("name"),
                cookie.get("value"),
                domain=cookie.get("domain"),
                path=cookie.get("path", "/"),
            )
        self._last_request_at = 0.0
        self.request_count = 0

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        binary: bool = False,
    ) -> requests.Response:
        delay_seconds = self.image_delay_seconds if binary else self.page_delay_seconds
        self._sleep_if_needed(delay_seconds)
        response = self._session.get(url, headers=headers or {}, timeout=self.timeout_seconds, stream=False)
        if not binary:
            response.encoding = response.encoding or "utf-8"
        self._last_request_at = time.monotonic()
        self.request_count += 1
        return response

    def get_html(self, url: str, *, referer: str | None = None) -> requests.Response:
        headers = {"Referer": referer} if referer else None
        response = self.get(url, headers=headers)
        response.raise_for_status()
        return response

    def download_file(self, url: str, destination: Path, *, referer: str | None = None) -> str:
        self._sleep_if_needed(self.image_delay_seconds)
        headers = {"Referer": referer} if referer else {}
        with self._session.get(url, headers=headers, timeout=self.timeout_seconds, stream=True) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=65536):
                    if chunk:
                        handle.write(chunk)
        self._last_request_at = time.monotonic()
        self.request_count += 1
        return content_type

    def _sleep_if_needed(self, delay_seconds: float) -> None:
        delay_seconds = max(delay_seconds, 0.0)
        if delay_seconds <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if self._last_request_at and elapsed < delay_seconds:
            time.sleep(delay_seconds - elapsed)
