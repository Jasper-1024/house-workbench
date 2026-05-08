from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path


DATABASE_PATH_ENV = "TJ_HOUSE_BACKEND_DB_PATH"
DEMO_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_DEMO_JSON_PATH"
BOUNDARY_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_BOUNDARY_JSON_PATH"
BOUNDARY_ALIAS_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_BOUNDARY_ALIAS_JSON_PATH"
POINT_OVERRIDE_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_POINT_OVERRIDE_JSON_PATH"
POINT_CANDIDATE_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_POINT_CANDIDATE_JSON_PATH"
BUILDING_SALES_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_BUILDING_SALES_JSON_PATH"
FLOORPLAN_ENRICHMENT_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_FLOORPLAN_ENRICHMENT_JSON_PATH"
TRANSIT_SUMMARY_JSON_PATH_ENV = "TJ_HOUSE_BACKEND_TRANSIT_SUMMARY_JSON_PATH"
CORS_ORIGINS_ENV = "TJ_HOUSE_BACKEND_CORS_ORIGINS"
MEDIA_ROOT_ENV = "TJ_HOUSE_BACKEND_MEDIA_ROOT"
ENABLE_RUNTIME_COMPANION_SYNC_ENV = "TJ_HOUSE_BACKEND_ENABLE_RUNTIME_COMPANION_SYNC"
EDIT_LEASE_DURATION_SECONDS_ENV = "TJ_HOUSE_EDIT_LEASE_DURATION_SECONDS"
EDIT_LEASE_RENEW_INTERVAL_SECONDS_ENV = "TJ_HOUSE_EDIT_LEASE_RENEW_INTERVAL_SECONDS"

REPO_ROOT = Path(__file__).resolve().parents[4]
BACKEND_ROOT = REPO_ROOT / "app" / "backend"
RUNTIME_ROOT = REPO_ROOT / "tj-house-runtime"
DEMO_ROOT = REPO_ROOT / "demo"
DEFAULT_DATABASE_PATH = RUNTIME_ROOT / "state" / "sqlite" / "visualization.db"
DEFAULT_DEMO_JSON_PATH = DEMO_ROOT / "projects.json"
DEFAULT_BOUNDARY_JSON_PATH = DEMO_ROOT / "project-boundaries.json"
DEFAULT_BOUNDARY_ALIAS_JSON_PATH: Path | None = None
DEFAULT_POINT_OVERRIDE_JSON_PATH: Path | None = None
DEFAULT_POINT_CANDIDATE_JSON_PATH = DEMO_ROOT / "project-point-candidates.json"
DEFAULT_BUILDING_SALES_JSON_PATH: Path | None = DEMO_ROOT / "project-building-sales.json"
DEFAULT_FLOORPLAN_ENRICHMENT_JSON_PATH: Path | None = (
    DEMO_ROOT / "project-floorplan-enrichment.json"
)
DEFAULT_TRANSIT_SUMMARY_JSON_PATH: Path | None = DEMO_ROOT / "project-transit-summaries.json"
DEFAULT_MEDIA_ROOT = RUNTIME_ROOT / "state" / "media"
DEFAULT_CORS_ORIGINS = (
    "http://127.0.0.1:5173",
    "http://localhost:5173",
)
DEFAULT_ENABLE_RUNTIME_COMPANION_SYNC = True
DEFAULT_EDIT_LEASE_DURATION_SECONDS = 120
DEFAULT_EDIT_LEASE_RENEW_INTERVAL_SECONDS = 30


def _resolve_path(raw_value: str | None, *, default_path: Path, relative_base: Path) -> Path:
    if not raw_value:
        return default_path.resolve()

    candidate = Path(raw_value).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    return (relative_base / candidate).resolve()


def _resolve_optional_path(
    raw_value: str | None,
    *,
    default_path: Path | None,
    relative_base: Path,
) -> Path | None:
    if not raw_value:
        return default_path.resolve() if default_path is not None else None

    candidate = Path(raw_value).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    return (relative_base / candidate).resolve()


def _parse_bool(raw_value: str | None, *, default: bool) -> bool:
    if raw_value is None:
        return default

    normalized = raw_value.strip().lower()
    if normalized == "":
        return default
    if normalized in {"0", "false", "no", "off"}:
        return False
    return True


@dataclass(frozen=True)
class BackendSettings:
    database_path: Path
    demo_json_path: Path
    media_root: Path
    boundary_json_path: Path = DEFAULT_BOUNDARY_JSON_PATH
    boundary_alias_json_path: Path | None = DEFAULT_BOUNDARY_ALIAS_JSON_PATH
    point_override_json_path: Path | None = DEFAULT_POINT_OVERRIDE_JSON_PATH
    point_candidate_json_path: Path = DEFAULT_POINT_CANDIDATE_JSON_PATH
    building_sales_json_path: Path | None = DEFAULT_BUILDING_SALES_JSON_PATH
    floorplan_enrichment_json_path: Path | None = DEFAULT_FLOORPLAN_ENRICHMENT_JSON_PATH
    transit_summary_json_path: Path | None = DEFAULT_TRANSIT_SUMMARY_JSON_PATH
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    enable_runtime_companion_sync: bool = DEFAULT_ENABLE_RUNTIME_COMPANION_SYNC
    edit_lease_duration_seconds: int = DEFAULT_EDIT_LEASE_DURATION_SECONDS
    edit_lease_renew_interval_seconds: int = DEFAULT_EDIT_LEASE_RENEW_INTERVAL_SECONDS

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"

    def with_overrides(
        self,
        *,
        database_path: str | Path | None = None,
        demo_json_path: str | Path | None = None,
        boundary_json_path: str | Path | None = None,
        boundary_alias_json_path: str | Path | None = None,
        point_override_json_path: str | Path | None = None,
        point_candidate_json_path: str | Path | None = None,
        building_sales_json_path: str | Path | None = None,
        floorplan_enrichment_json_path: str | Path | None = None,
        transit_summary_json_path: str | Path | None = None,
        media_root: str | Path | None = None,
        cors_origins: tuple[str, ...] | None = None,
        enable_runtime_companion_sync: bool | None = None,
        edit_lease_duration_seconds: int | None = None,
        edit_lease_renew_interval_seconds: int | None = None,
    ) -> "BackendSettings":
        updated = self
        if database_path is not None:
            updated = replace(updated, database_path=Path(database_path).expanduser().resolve())
        if demo_json_path is not None:
            updated = replace(updated, demo_json_path=Path(demo_json_path).expanduser().resolve())
        if boundary_json_path is not None:
            updated = replace(
                updated,
                boundary_json_path=Path(boundary_json_path).expanduser().resolve(),
            )
        if boundary_alias_json_path is not None:
            updated = replace(
                updated,
                boundary_alias_json_path=Path(boundary_alias_json_path).expanduser().resolve(),
            )
        if point_override_json_path is not None:
            updated = replace(
                updated,
                point_override_json_path=Path(point_override_json_path).expanduser().resolve(),
            )
        if point_candidate_json_path is not None:
            updated = replace(
                updated,
                point_candidate_json_path=Path(point_candidate_json_path).expanduser().resolve(),
            )
        if building_sales_json_path is not None:
            updated = replace(
                updated,
                building_sales_json_path=Path(building_sales_json_path).expanduser().resolve(),
            )
        if floorplan_enrichment_json_path is not None:
            updated = replace(
                updated,
                floorplan_enrichment_json_path=Path(floorplan_enrichment_json_path)
                .expanduser()
                .resolve(),
            )
        if transit_summary_json_path is not None:
            updated = replace(
                updated,
                transit_summary_json_path=Path(transit_summary_json_path).expanduser().resolve(),
            )
        if media_root is not None:
            updated = replace(updated, media_root=Path(media_root).expanduser().resolve())
        if cors_origins is not None:
            updated = replace(updated, cors_origins=cors_origins)
        if enable_runtime_companion_sync is not None:
            updated = replace(
                updated,
                enable_runtime_companion_sync=bool(enable_runtime_companion_sync),
            )
        if edit_lease_duration_seconds is not None:
            updated = replace(
                updated,
                edit_lease_duration_seconds=int(edit_lease_duration_seconds),
            )
        if edit_lease_renew_interval_seconds is not None:
            updated = replace(
                updated,
                edit_lease_renew_interval_seconds=int(edit_lease_renew_interval_seconds),
            )
        return updated


def load_settings(env: dict[str, str] | None = None) -> BackendSettings:
    environment = env or os.environ
    raw_cors_origins = environment.get(CORS_ORIGINS_ENV, "")
    cors_origins = tuple(
        origin.strip()
        for origin in raw_cors_origins.split(",")
        if origin.strip()
    ) or DEFAULT_CORS_ORIGINS
    return BackendSettings(
        database_path=_resolve_path(
            environment.get(DATABASE_PATH_ENV),
            default_path=DEFAULT_DATABASE_PATH,
            relative_base=BACKEND_ROOT,
        ),
        demo_json_path=_resolve_path(
            environment.get(DEMO_JSON_PATH_ENV),
            default_path=DEFAULT_DEMO_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        boundary_json_path=_resolve_path(
            environment.get(BOUNDARY_JSON_PATH_ENV),
            default_path=DEFAULT_BOUNDARY_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        boundary_alias_json_path=_resolve_optional_path(
            environment.get(BOUNDARY_ALIAS_JSON_PATH_ENV),
            default_path=DEFAULT_BOUNDARY_ALIAS_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        point_override_json_path=_resolve_optional_path(
            environment.get(POINT_OVERRIDE_JSON_PATH_ENV),
            default_path=DEFAULT_POINT_OVERRIDE_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        point_candidate_json_path=_resolve_path(
            environment.get(POINT_CANDIDATE_JSON_PATH_ENV),
            default_path=DEFAULT_POINT_CANDIDATE_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        building_sales_json_path=_resolve_optional_path(
            environment.get(BUILDING_SALES_JSON_PATH_ENV),
            default_path=DEFAULT_BUILDING_SALES_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        floorplan_enrichment_json_path=_resolve_optional_path(
            environment.get(FLOORPLAN_ENRICHMENT_JSON_PATH_ENV),
            default_path=DEFAULT_FLOORPLAN_ENRICHMENT_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        transit_summary_json_path=_resolve_optional_path(
            environment.get(TRANSIT_SUMMARY_JSON_PATH_ENV),
            default_path=DEFAULT_TRANSIT_SUMMARY_JSON_PATH,
            relative_base=REPO_ROOT,
        ),
        media_root=_resolve_path(
            environment.get(MEDIA_ROOT_ENV),
            default_path=DEFAULT_MEDIA_ROOT,
            relative_base=BACKEND_ROOT,
        ),
        cors_origins=cors_origins,
        enable_runtime_companion_sync=_parse_bool(
            environment.get(ENABLE_RUNTIME_COMPANION_SYNC_ENV),
            default=DEFAULT_ENABLE_RUNTIME_COMPANION_SYNC,
        ),
        edit_lease_duration_seconds=max(
            1,
            int(
                environment.get(
                    EDIT_LEASE_DURATION_SECONDS_ENV,
                    DEFAULT_EDIT_LEASE_DURATION_SECONDS,
                )
            ),
        ),
        edit_lease_renew_interval_seconds=max(
            1,
            int(
                environment.get(
                    EDIT_LEASE_RENEW_INTERVAL_SECONDS_ENV,
                    DEFAULT_EDIT_LEASE_RENEW_INTERVAL_SECONDS,
                )
            ),
        ),
    )
