from __future__ import annotations

from pathlib import Path

from tj_house_backend.config import load_settings


def test_load_settings_defaults_to_checked_in_public_demo_bundle() -> None:
    settings = load_settings(env={})

    repo_root = Path(__file__).resolve().parents[3]
    demo_root = repo_root / "demo"

    assert settings.demo_json_path == demo_root / "projects.json"
    assert settings.demo_json_path.is_file()
    assert settings.boundary_json_path == demo_root / "project-boundaries.json"
    assert settings.boundary_json_path.is_file()
    assert settings.boundary_alias_json_path is None
    assert settings.point_candidate_json_path == demo_root / "project-point-candidates.json"
    assert settings.point_candidate_json_path.is_file()
    assert settings.building_sales_json_path == demo_root / "project-building-sales.json"
    assert settings.building_sales_json_path.is_file()
    assert settings.floorplan_enrichment_json_path == (
        demo_root / "project-floorplan-enrichment.json"
    )
    assert settings.floorplan_enrichment_json_path.is_file()
    assert settings.transit_summary_json_path == demo_root / "project-transit-summaries.json"
    assert settings.transit_summary_json_path.is_file()
    assert settings.enable_runtime_companion_sync is True


def test_load_settings_allows_disabling_runtime_companion_sync() -> None:
    settings = load_settings(env={"TJ_HOUSE_BACKEND_ENABLE_RUNTIME_COMPANION_SYNC": "0"})

    assert settings.enable_runtime_companion_sync is False
