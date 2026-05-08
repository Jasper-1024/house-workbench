from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import jsonschema


@dataclass(frozen=True)
class SchemaValidationIssue:
    code: str
    message: str
    details: dict[str, Any]


def validate_json_schema(
    *,
    instance: Any,
    schema: dict[str, Any],
) -> list[SchemaValidationIssue]:
    try:
        validator = jsonschema.Draft202012Validator(schema)
    except Exception as exc:
        return [
            SchemaValidationIssue(
                code="INTERNAL",
                message="invalid json schema",
                details={"error": str(exc)},
            )
        ]

    issues: list[SchemaValidationIssue] = []
    for error in sorted(validator.iter_errors(instance), key=str):
        issues.append(
            SchemaValidationIssue(
                code="INVALID_ARGUMENT",
                message=error.message,
                details={
                    "path": list(error.path),
                    "schema_path": list(error.schema_path),
                },
            )
        )
    return issues


def build_mcp_error(
    *,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        }
    }
    return payload


def build_validation_error_result(
    issues: Iterable[SchemaValidationIssue],
) -> dict[str, Any]:
    issue_list = list(issues)
    message = issue_list[0].message if issue_list else "validation failed"
    return build_mcp_error(
        code="INVALID_ARGUMENT",
        message=message,
        details={"issues": [issue.__dict__ for issue in issue_list]},
    )

