from __future__ import annotations

import time
from typing import Any, Dict, Optional

import requests

from tj_house_pipeline.models import RequestRecord, ResponseRecord


class BoundedHttpClient:
    def __init__(self, delay_seconds: float) -> None:
        self._delay_seconds = max(delay_seconds, 0.0)
        self._session = requests.Session()
        self._last_request_at = 0.0
        self.request_count = 0

    def request(
        self,
        *,
        method: str,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 30.0,
    ) -> tuple[RequestRecord, ResponseRecord]:
        now = time.monotonic()
        elapsed = now - self._last_request_at
        if self.request_count > 0 and elapsed < self._delay_seconds:
            time.sleep(self._delay_seconds - elapsed)

        response = self._session.request(
            method=method,
            url=url,
            params=params,
            json=json_body,
            headers=headers,
            timeout=timeout,
        )
        self._last_request_at = time.monotonic()
        self.request_count += 1

        request_record = RequestRecord(
            method=method,
            url=url,
            params=params,
            json_body=json_body,
            headers=headers,
        )
        response_record = ResponseRecord(
            status_code=response.status_code,
            headers=dict(response.headers),
            body=_decode_response_body(response),
        )
        return request_record, response_record


def _decode_response_body(response: requests.Response) -> Any:
    content_type = response.headers.get("content-type", "")
    if "json" in content_type.lower():
        return response.json()

    try:
        return response.json()
    except ValueError:
        return response.text
