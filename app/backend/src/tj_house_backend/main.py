from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api_context import BackendApiContext
from .config import BackendSettings, load_settings
from .database import (
    create_engine_from_settings,
    create_session_factory,
    initialize_runtime_editing_support,
)
from .floorplan_media_repair import repair_floorplan_media_references
from .routers import (
    create_building_sales_router,
    create_copilot_router,
    create_copilot_sessions_router,
    create_decision_scenes_router,
    create_edit_lease_router,
    create_floorplans_router,
    create_health_media_router,
    create_projects_router,
)

LOCALHOST_CORS_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"


def create_app(settings: BackendSettings | None = None) -> FastAPI:
    runtime_settings = settings or load_settings()
    engine = create_engine_from_settings(runtime_settings)
    session_factory = create_session_factory(engine)
    boundary_json_path = runtime_settings.boundary_json_path
    boundary_alias_json_path = runtime_settings.boundary_alias_json_path
    if not runtime_settings.enable_runtime_companion_sync:
        boundary_json_path = None
        boundary_alias_json_path = None
    initialize_runtime_editing_support(
        engine,
        boundary_json_path=boundary_json_path,
        boundary_alias_json_path=boundary_alias_json_path,
        point_candidate_json_path=None,
    )
    runtime_settings.media_root.mkdir(parents=True, exist_ok=True)
    repair_floorplan_media_references(session_factory, media_root=runtime_settings.media_root)

    app = FastAPI(title="House Workbench Backend")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(runtime_settings.cors_origins),
        allow_origin_regex=LOCALHOST_CORS_ORIGIN_REGEX,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = runtime_settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    context = BackendApiContext(
        settings=runtime_settings,
        engine=engine,
        session_factory=session_factory,
    )
    app.include_router(create_health_media_router(context))
    app.include_router(create_edit_lease_router(context))
    app.include_router(create_projects_router(context))
    app.include_router(create_decision_scenes_router(context))
    app.include_router(create_building_sales_router(context))
    app.include_router(create_floorplans_router(context))
    app.include_router(create_copilot_sessions_router(context))
    app.include_router(create_copilot_router(context))
    return app


app = create_app()
