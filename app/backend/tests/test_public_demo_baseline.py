from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

from sqlalchemy import func, select

from tj_house_backend.config import load_settings
from tj_house_backend.database import create_engine_from_settings, create_session_factory
from tj_house_backend.demo_import import import_demo_dataset
from tj_house_backend.models import Project, ProjectBuilding, ProjectPointCandidate


REPO_ROOT = Path(__file__).resolve().parents[3]
RUN_APP_SCRIPT_PATH = REPO_ROOT / "scripts" / "run-app.sh"
PRIVATE_RUN_APP_SCRIPT_PATH = REPO_ROOT / "private" / "scripts" / "run-app.sh"


def _import_checked_in_demo(tmp_path: Path):
    settings = load_settings(env={}).with_overrides(
        database_path=tmp_path / "visualization.db",
        media_root=tmp_path / "media",
    )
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
    return settings, session_factory, summary


def test_checked_in_public_demo_bundle_imports_and_reimports_without_duplicates(
    tmp_path: Path,
) -> None:
    settings, session_factory, summary = _import_checked_in_demo(tmp_path)

    assert summary.imported_project_count == 2
    assert summary.stored_project_count == 2
    assert summary.stored_project_boundary_count == 2
    assert summary.stored_point_candidate_count == 2
    assert summary.stored_project_building_count == 1
    assert (
        settings.media_root
        / "demo"
        / "floorplans"
        / "demo-aurora-commons"
        / "layout-a.svg"
    ).is_file()

    repeat_summary = import_demo_dataset(
        engine=create_engine_from_settings(settings),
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

    assert repeat_summary.imported_project_count == 2
    assert repeat_summary.stored_project_count == 2
    assert repeat_summary.stored_project_boundary_count == 2
    assert repeat_summary.stored_point_candidate_count == 2

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Project)) == 2
        assert session.scalar(select(func.count()).select_from(ProjectPointCandidate)) == 2
        assert session.scalar(select(func.count()).select_from(ProjectBuilding)) == 1
        assert session.scalar(
            select(Project.display_name).where(Project.project_id == "demo-aurora-commons")
        ) == "示例住区 A"


def test_run_app_demo_bootstrap_seeds_checked_in_demo_bundle(tmp_path: Path) -> None:
    database_path = tmp_path / "state" / "sqlite" / "visualization.db"
    media_root = tmp_path / "state" / "media"
    command = (
        f"source {shlex.quote(str(RUN_APP_SCRIPT_PATH))}; "
        "configure_demo_runtime_paths; "
        f"export TJ_HOUSE_BACKEND_DB_PATH={shlex.quote(str(database_path))}; "
        f"export TJ_HOUSE_BACKEND_MEDIA_ROOT={shlex.quote(str(media_root))}; "
        "bootstrap_demo_runtime_if_missing"
    )

    result = subprocess.run(
        ["bash", "-lc", command],
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    assert database_path.is_file()
    assert (media_root / "demo" / "floorplans" / "demo-aurora-commons" / "layout-a.svg").is_file()

    settings = load_settings(env={}).with_overrides(
        database_path=database_path,
        media_root=media_root,
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Project)) == 2
        assert session.scalar(
            select(Project.display_name).where(Project.project_id == "demo-cascade-yard")
        ) == "示例住区 B"


def test_private_run_app_requires_existing_runtime(tmp_path: Path) -> None:
    sqlite_dir = tmp_path / "private-runtime" / "sqlite"
    media_root = tmp_path / "private-runtime" / "media"
    sqlite_dir.mkdir(parents=True)
    media_root.mkdir(parents=True)

    command = (
        f"source {shlex.quote(str(PRIVATE_RUN_APP_SCRIPT_PATH))}; "
        "configure_private_runtime_environment; "
        "require_existing_private_runtime dev"
    )
    env = os.environ.copy()
    env["TJ_HOUSE_SQLITE_DIR_HOST_PATH"] = str(sqlite_dir)
    env["TJ_HOUSE_MEDIA_HOST_PATH"] = str(media_root)

    result = subprocess.run(
        ["bash", "-lc", command],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "private runtime database is missing for dev" in (result.stderr or result.stdout)
