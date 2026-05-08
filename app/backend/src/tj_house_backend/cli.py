from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import uvicorn

from .config import (
    BOUNDARY_ALIAS_JSON_PATH_ENV,
    BOUNDARY_JSON_PATH_ENV,
    BUILDING_SALES_JSON_PATH_ENV,
    DATABASE_PATH_ENV,
    DEMO_JSON_PATH_ENV,
    FLOORPLAN_ENRICHMENT_JSON_PATH_ENV,
    TRANSIT_SUMMARY_JSON_PATH_ENV,
    POINT_CANDIDATE_JSON_PATH_ENV,
    POINT_OVERRIDE_JSON_PATH_ENV,
    BackendSettings,
    load_settings,
)
from .database import create_engine_from_settings, create_session_factory, initialize_database
from .demo_import import import_demo_dataset
from .exporters import export_projects
from .mcp_local_server import main as mcp_local_main


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="House Workbench backend helper commands.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve", help="Run the FastAPI backend.")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8010)
    serve_parser.add_argument("--reload", action="store_true")
    serve_parser.add_argument("--db-path")
    serve_parser.add_argument("--demo-json-path")
    serve_parser.add_argument("--boundary-json-path")
    serve_parser.add_argument("--boundary-alias-json-path")
    serve_parser.add_argument("--point-override-json-path")
    serve_parser.add_argument("--point-candidate-json-path")
    serve_parser.add_argument("--building-sales-json-path")
    serve_parser.add_argument("--floorplan-enrichment-json-path")
    serve_parser.add_argument("--transit-summary-json-path")
    serve_parser.set_defaults(func=_run_serve)

    init_db_parser = subparsers.add_parser("init-db", help="Create the SQLite database schema.")
    init_db_parser.add_argument("--db-path")
    init_db_parser.add_argument("--demo-json-path")
    init_db_parser.add_argument("--boundary-json-path")
    init_db_parser.add_argument("--boundary-alias-json-path")
    init_db_parser.add_argument("--point-override-json-path")
    init_db_parser.add_argument("--point-candidate-json-path")
    init_db_parser.add_argument("--building-sales-json-path")
    init_db_parser.add_argument("--floorplan-enrichment-json-path")
    init_db_parser.add_argument("--transit-summary-json-path")
    init_db_parser.set_defaults(func=_run_init_db)

    import_parser = subparsers.add_parser("import-demo", help="Import the checked-in demo dataset into SQLite.")
    import_parser.add_argument("--db-path")
    import_parser.add_argument("--demo-json-path")
    import_parser.add_argument("--boundary-json-path")
    import_parser.add_argument("--boundary-alias-json-path")
    import_parser.add_argument("--point-override-json-path")
    import_parser.add_argument("--point-candidate-json-path")
    import_parser.add_argument("--building-sales-json-path")
    import_parser.add_argument("--floorplan-enrichment-json-path")
    import_parser.add_argument("--transit-summary-json-path")
    import_parser.set_defaults(func=_run_import_demo)

    export_parser = subparsers.add_parser(
        "export-projects",
        help="Export the current compatibility project rows from SQLite.",
    )
    export_parser.add_argument("--db-path")
    export_parser.add_argument(
        "--format",
        choices=("csv", "geojson"),
        required=True,
    )
    export_parser.add_argument(
        "--output",
        required=True,
        help="Destination file path for the exported snapshot.",
    )
    export_parser.set_defaults(func=_run_export_projects)

    mcp_parser = subparsers.add_parser(
        "mcp-local",
        help="Run the local MCP server (stdio) for Copilot.",
    )
    mcp_parser.add_argument("--db-path")
    mcp_parser.set_defaults(func=_run_mcp_local)

    return parser


def _resolve_settings(args: argparse.Namespace) -> BackendSettings:
    settings = load_settings()
    return settings.with_overrides(
        database_path=args.db_path if getattr(args, "db_path", None) else None,
        demo_json_path=args.demo_json_path if getattr(args, "demo_json_path", None) else None,
        boundary_json_path=(
            args.boundary_json_path if getattr(args, "boundary_json_path", None) else None
        ),
        boundary_alias_json_path=(
            args.boundary_alias_json_path
            if getattr(args, "boundary_alias_json_path", None)
            else None
        ),
        point_override_json_path=(
            args.point_override_json_path
            if getattr(args, "point_override_json_path", None)
            else None
        ),
        point_candidate_json_path=(
            args.point_candidate_json_path
            if getattr(args, "point_candidate_json_path", None)
            else None
        ),
        building_sales_json_path=(
            args.building_sales_json_path
            if getattr(args, "building_sales_json_path", None)
            else None
        ),
        floorplan_enrichment_json_path=(
            args.floorplan_enrichment_json_path
            if getattr(args, "floorplan_enrichment_json_path", None)
            else None
        ),
        transit_summary_json_path=(
            args.transit_summary_json_path
            if getattr(args, "transit_summary_json_path", None)
            else None
        ),
    )


def _run_serve(args: argparse.Namespace) -> int:
    from .main import create_app

    settings = _resolve_settings(args)
    if getattr(args, "db_path", None):
        os.environ[DATABASE_PATH_ENV] = str(settings.database_path)
    if getattr(args, "demo_json_path", None):
        os.environ[DEMO_JSON_PATH_ENV] = str(settings.demo_json_path)
    if getattr(args, "boundary_json_path", None):
        os.environ[BOUNDARY_JSON_PATH_ENV] = str(settings.boundary_json_path)
    if getattr(args, "boundary_alias_json_path", None):
        os.environ[BOUNDARY_ALIAS_JSON_PATH_ENV] = str(settings.boundary_alias_json_path)
    if getattr(args, "point_override_json_path", None):
        os.environ[POINT_OVERRIDE_JSON_PATH_ENV] = str(settings.point_override_json_path)
    if getattr(args, "point_candidate_json_path", None):
        os.environ[POINT_CANDIDATE_JSON_PATH_ENV] = str(settings.point_candidate_json_path)
    if getattr(args, "building_sales_json_path", None):
        os.environ[BUILDING_SALES_JSON_PATH_ENV] = str(settings.building_sales_json_path)
    if getattr(args, "floorplan_enrichment_json_path", None):
        os.environ[FLOORPLAN_ENRICHMENT_JSON_PATH_ENV] = str(
            settings.floorplan_enrichment_json_path
        )
    if getattr(args, "transit_summary_json_path", None):
        os.environ[TRANSIT_SUMMARY_JSON_PATH_ENV] = str(settings.transit_summary_json_path)

    uvicorn.run(
        "tj_house_backend.main:create_app" if args.reload else create_app(settings),
        host=args.host,
        port=args.port,
        reload=args.reload,
        factory=args.reload,
    )
    return 0


def _run_init_db(args: argparse.Namespace) -> int:
    settings = _resolve_settings(args)
    engine = create_engine_from_settings(settings)
    initialize_database(engine, settings.database_path)
    print(
        json.dumps(
            {
                "database_path": str(settings.database_path),
                "status": "initialized",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _run_import_demo(args: argparse.Namespace) -> int:
    settings = _resolve_settings(args)
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    summary = import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        boundary_alias_json_path=settings.boundary_alias_json_path,
        point_override_json_path=settings.point_override_json_path,
        point_candidate_json_path=settings.point_candidate_json_path,
        building_sales_json_path=settings.building_sales_json_path,
        floorplan_enrichment_json_path=settings.floorplan_enrichment_json_path,
        transit_summary_json_path=settings.transit_summary_json_path,
        database_path=settings.database_path,
        media_root=settings.media_root,
    )
    print(json.dumps(summary.to_dict(), ensure_ascii=False, indent=2))
    return 0


def _run_export_projects(args: argparse.Namespace) -> int:
    settings = _resolve_settings(args)
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    summary = export_projects(
        session_factory=session_factory,
        output_path=Path(args.output).expanduser().resolve(),
        export_format=args.format,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _run_mcp_local(args: argparse.Namespace) -> int:
    argv: list[str] = []
    if getattr(args, "db_path", None):
        argv.extend(["--db-path", args.db_path])
    return int(mcp_local_main(argv=argv))


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
