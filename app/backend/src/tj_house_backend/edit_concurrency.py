from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Mapping
from uuid import uuid4

from sqlalchemy.orm import Session

from .config import BackendSettings
from .models import GlobalEditLease, Project, ProjectFloorplan
from .schemas import EditLeaseStatusResponse


EDIT_LEASE_NAME = "global_edit"
FORWARDED_USER_HEADER = "X-Forwarded-User"
LEASE_TOKEN_HEADER = "X-TJ-House-Lease-Token"
EXPECTED_REVISION_HEADER = "X-TJ-House-Expected-Revision"
FALLBACK_REQUEST_USER = "local-dev"


class EditConflictError(Exception):
    def __init__(self, detail: str, *, payload: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.payload = payload or {}

    def to_response_payload(self) -> dict[str, Any]:
        return {
            "detail": self.detail,
            **self.payload,
        }


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_timestamp(raw_value: str | None) -> datetime | None:
    if not raw_value:
        return None
    normalized = raw_value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def read_request_user(headers: Mapping[str, str] | None) -> str:
    if headers is None:
        return FALLBACK_REQUEST_USER
    raw_value = headers.get(FORWARDED_USER_HEADER)
    if raw_value is None:
        raw_value = headers.get(FORWARDED_USER_HEADER.lower())
    if not isinstance(raw_value, str):
        return FALLBACK_REQUEST_USER
    normalized = raw_value.strip()
    return normalized or FALLBACK_REQUEST_USER


def read_lease_token(headers: Mapping[str, str] | None) -> str | None:
    if headers is None:
        return None
    raw_value = headers.get(LEASE_TOKEN_HEADER)
    if raw_value is None:
        raw_value = headers.get(LEASE_TOKEN_HEADER.lower())
    if not isinstance(raw_value, str):
        return None
    normalized = raw_value.strip()
    return normalized or None


def read_expected_revision(headers: Mapping[str, str] | None) -> int:
    if headers is None:
        raise EditConflictError("expected revision is required")
    raw_value = headers.get(EXPECTED_REVISION_HEADER)
    if raw_value is None:
        raw_value = headers.get(EXPECTED_REVISION_HEADER.lower())
    if not isinstance(raw_value, str) or not raw_value.strip():
        raise EditConflictError("expected revision is required")
    try:
        return int(raw_value.strip())
    except ValueError as error:
        raise EditConflictError("expected revision is invalid") from error


def _get_active_lease(
    session: Session,
    *,
    now: datetime | None = None,
) -> GlobalEditLease | None:
    reference_time = now or _utc_now()
    lease = session.get(GlobalEditLease, EDIT_LEASE_NAME)
    if lease is None:
        return None
    expires_at = _parse_timestamp(lease.expires_at)
    if expires_at is None or expires_at <= reference_time:
        session.delete(lease)
        session.flush()
        return None
    if not lease.lease_token or not lease.holder_user or not lease.holder_client_id:
        session.delete(lease)
        session.flush()
        return None
    return lease


def _serialize_lease(
    lease: GlobalEditLease | None,
    settings: BackendSettings,
    *,
    active: bool,
) -> EditLeaseStatusResponse:
    return EditLeaseStatusResponse(
        active=active,
        editing_project_id=lease.editing_project_id if active and lease is not None else None,
        expires_at=lease.expires_at if active and lease is not None else None,
        holder_user=lease.holder_user if active and lease is not None else None,
        lease_duration_seconds=settings.edit_lease_duration_seconds,
        lease_token=lease.lease_token if active and lease is not None else None,
        renew_interval_seconds=settings.edit_lease_renew_interval_seconds,
    )


def _lease_conflict(lease: GlobalEditLease, settings: BackendSettings) -> EditConflictError:
    payload = _serialize_lease(lease, settings, active=True).model_dump()
    payload.pop("lease_token", None)
    return EditConflictError("edit lease is already held", payload=payload)


def read_edit_lease_status(
    session: Session,
    *,
    settings: BackendSettings,
) -> EditLeaseStatusResponse:
    lease = _get_active_lease(session)
    return _serialize_lease(lease, settings, active=lease is not None)


def acquire_edit_lease(
    session: Session,
    *,
    settings: BackendSettings,
    holder_user: str,
    client_id: str,
    editing_project_id: str | None,
) -> EditLeaseStatusResponse:
    active_lease = _get_active_lease(session)
    now = _utc_now()
    expires_at = _format_timestamp(
        now + timedelta(seconds=settings.edit_lease_duration_seconds)
    )
    if active_lease is not None:
        if (
            active_lease.holder_user == holder_user
            and active_lease.holder_client_id == client_id
        ):
            active_lease.editing_project_id = editing_project_id
            active_lease.expires_at = expires_at
            session.flush()
            return _serialize_lease(active_lease, settings, active=True)
        raise _lease_conflict(active_lease, settings)

    lease = session.get(GlobalEditLease, EDIT_LEASE_NAME)
    if lease is None:
        lease = GlobalEditLease(lease_name=EDIT_LEASE_NAME)
        session.add(lease)

    lease.lease_token = uuid4().hex
    lease.holder_user = holder_user
    lease.holder_client_id = client_id
    lease.editing_project_id = editing_project_id
    lease.acquired_at = _format_timestamp(now)
    lease.expires_at = expires_at
    session.flush()
    return _serialize_lease(lease, settings, active=True)


def renew_edit_lease(
    session: Session,
    *,
    settings: BackendSettings,
    holder_user: str,
    client_id: str,
    lease_token: str,
    editing_project_id: str | None,
) -> EditLeaseStatusResponse:
    lease = _get_active_lease(session)
    if (
        lease is None
        or lease.lease_token != lease_token
        or lease.holder_user != holder_user
        or lease.holder_client_id != client_id
    ):
        raise EditConflictError("edit lease is not active for this client")

    lease.editing_project_id = editing_project_id
    lease.expires_at = _format_timestamp(
        _utc_now() + timedelta(seconds=settings.edit_lease_duration_seconds)
    )
    session.flush()
    return _serialize_lease(lease, settings, active=True)


def release_edit_lease(
    session: Session,
    *,
    settings: BackendSettings,
    holder_user: str,
    client_id: str,
    lease_token: str,
) -> EditLeaseStatusResponse:
    lease = _get_active_lease(session)
    if (
        lease is not None
        and lease.lease_token == lease_token
        and lease.holder_user == holder_user
        and lease.holder_client_id == client_id
    ):
        session.delete(lease)
        session.flush()
    return _serialize_lease(None, settings, active=False)


def require_edit_lease(
    session: Session,
    *,
    settings: BackendSettings,
    holder_user: str,
    lease_token: str | None,
) -> GlobalEditLease:
    if lease_token is None:
        raise EditConflictError("active edit lease is required")
    lease = _get_active_lease(session)
    if lease is None or lease.lease_token != lease_token or lease.holder_user != holder_user:
        raise EditConflictError("active edit lease is required")
    return lease


def require_project_revision(project: Project, expected_revision: int) -> None:
    current_revision = int(project.edit_revision or 0)
    if current_revision != expected_revision:
        raise EditConflictError(
            "project edit revision is stale",
            payload={
                "current_revision": current_revision,
                "expected_revision": expected_revision,
            },
        )


def require_floorplan_revision(floorplan: ProjectFloorplan, expected_revision: int) -> None:
    current_revision = int(floorplan.edit_revision or 0)
    if current_revision != expected_revision:
        raise EditConflictError(
            "floorplan edit revision is stale",
            payload={
                "current_revision": current_revision,
                "expected_revision": expected_revision,
            },
        )
