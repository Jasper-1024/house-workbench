from __future__ import annotations

import re
from typing import Any


DESKTOP_CITY_RE = re.compile(r"https?://(?P<city>[a-z0-9-]+)\.newhouse\.fang\.com/", re.IGNORECASE)
MOBILE_DETAIL_CITY_RE = re.compile(r"https?://m\.fang\.com/xf/(?P<city>[a-z0-9-]+)/", re.IGNORECASE)
MOBILE_HOUSEPRICE_CITY_RE = re.compile(
    r"https?://m\.fang\.com/xf/business/houseprice/(?P<city>[a-z0-9-]+)/",
    re.IGNORECASE,
)


def normalize_city_slug(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    extracted = extract_fang_city_slug(text)
    if extracted is not None:
        return extracted
    return text.strip("/").lower() or None


def extract_fang_city_slug(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for pattern in (MOBILE_HOUSEPRICE_CITY_RE, MOBILE_DETAIL_CITY_RE, DESKTOP_CITY_RE):
        match = pattern.search(text)
        if match:
            city = str(match.group("city") or "").strip().lower()
            return city or None
    return None


def resolve_fang_city_slug(
    *candidates: Any,
    explicit_city: Any = None,
) -> str | None:
    normalized_explicit = normalize_city_slug(explicit_city)
    if normalized_explicit is not None:
        return normalized_explicit
    for candidate in candidates:
        normalized = extract_fang_city_slug(candidate)
        if normalized is not None:
            return normalized
    return None
