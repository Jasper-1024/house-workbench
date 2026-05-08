from __future__ import annotations

from typing import Any, Iterable


DECISION_TAG_CODES = ("follow", "important", "sprint")
_DECISION_TAG_CODE_SET = frozenset(DECISION_TAG_CODES)


def normalize_decision_tag_code(value: Any, *, strict: bool = False) -> str | None:
    if value is None:
        return None

    decision_tag = value.strip() if isinstance(value, str) else str(value).strip()
    if not decision_tag:
        return None

    if decision_tag in _DECISION_TAG_CODE_SET:
        return decision_tag

    if strict:
        raise ValueError(
            f"decision_tag must be one of: {', '.join(DECISION_TAG_CODES)}"
        )

    return None


def build_project_decision_tag_counts(codes: Iterable[Any]) -> dict[str, int]:
    counts = {code: 0 for code in DECISION_TAG_CODES}
    for raw_code in codes:
        decision_tag = normalize_decision_tag_code(raw_code)
        if decision_tag is not None:
            counts[decision_tag] += 1
    return counts
