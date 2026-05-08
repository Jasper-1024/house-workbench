from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import subprocess
import sys

from tj_house_backend.cli import main
from tj_house_backend.config import BackendSettings
from tj_house_backend.database import create_engine_from_settings, create_session_factory
from tj_house_backend.demo_import import import_demo_dataset


def _write_demo_file(path: Path) -> None:
    path.write_text(
        json.dumps(
            [
                {
                    "project_id": "project-1",
                    "display_name": "项目一",
                    "district": "河东区",
                    "longitude": 117.200001,
                    "latitude": 39.100001,
                    "longitude_wgs84": 117.200001,
                    "latitude_wgs84": 39.100001,
                    "longitude_gcj02": 117.206401,
                    "latitude_gcj02": 39.101101,
                    "official_developer_names": ["开发商甲"],
                    "official_permit_numbers": ["2026-0001"],
                    "official_project_names": ["项目一1号楼"],
                    "official_usage_types": ["住宅"],
                    "sale_status": "在售",
                    "source_main": "official_2025plus",
                },
                {
                    "project_id": "project-2",
                    "display_name": "项目二",
                    "district": "南开区",
                    "longitude": 117.300001,
                    "latitude": 39.200001,
                    "longitude_wgs84": 117.300001,
                    "latitude_wgs84": 39.200001,
                    "longitude_gcj02": 117.306401,
                    "latitude_gcj02": 39.201101,
                    "sale_status": "待售",
                    "source_main": "fang",
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def test_export_projects_command_writes_csv_and_geojson(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    csv_path = tmp_path / "exports" / "projects.csv"
    geojson_path = tmp_path / "exports" / "projects.geojson"

    assert (
        main(
            [
                "export-projects",
                "--db-path",
                str(settings.database_path),
                "--format",
                "csv",
                "--output",
                str(csv_path),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "export-projects",
                "--db-path",
                str(settings.database_path),
                "--format",
                "geojson",
                "--output",
                str(geojson_path),
            ]
        )
        == 0
    )

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    row_by_id = {row["project_id"]: row for row in rows}
    assert json.loads(row_by_id["project-1"]["official_developer_names"]) == ["开发商甲"]
    assert row_by_id["project-2"]["sale_status"] == "待售"

    geojson_payload = json.loads(geojson_path.read_text(encoding="utf-8"))
    assert geojson_payload["type"] == "FeatureCollection"
    assert len(geojson_payload["features"]) == 2
    feature_by_id = {feature["id"]: feature for feature in geojson_payload["features"]}
    assert feature_by_id["project-1"]["geometry"]["type"] == "Point"
    assert feature_by_id["project-1"]["properties"]["project_id"] == "project-1"
    assert feature_by_id["project-2"]["properties"]["sale_status"] == "待售"


def test_cli_module_entrypoint_runs_subcommands(tmp_path: Path) -> None:
    demo_json_path = tmp_path / "demo.json"
    _write_demo_file(demo_json_path)
    settings = BackendSettings(
        database_path=tmp_path / "visualization.db",
        demo_json_path=demo_json_path,
        media_root=tmp_path / "media",
    )
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    import_demo_dataset(
        engine=engine,
        session_factory=session_factory,
        demo_json_path=settings.demo_json_path,
        boundary_json_path=settings.boundary_json_path,
        database_path=settings.database_path,
    )

    csv_path = tmp_path / "exports" / "projects.csv"
    backend_src = Path(__file__).resolve().parents[1] / "src"
    env = os.environ.copy()
    env["PYTHONPATH"] = (
        str(backend_src)
        if not env.get("PYTHONPATH")
        else f"{backend_src}{os.pathsep}{env['PYTHONPATH']}"
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tj_house_backend.cli",
            "export-projects",
            "--db-path",
            str(settings.database_path),
            "--format",
            "csv",
            "--output",
            str(csv_path),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert csv_path.exists()
    summary = json.loads(result.stdout)
    assert summary["project_count"] == 2
    assert summary["output_path"] == str(csv_path.resolve())
