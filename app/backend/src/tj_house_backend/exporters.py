from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Literal

from sqlalchemy.orm import Session, sessionmaker

from .database import list_projects
from .models import DEMO_PROJECT_FIELDS, JSON_TEXT_FIELDS, Project
from .project_serialization import serialize_project_detail


ExportFormat = Literal["csv", "geojson"]


def _project_to_export_dict(project: Project) -> dict[str, Any]:
    detail = serialize_project_detail(project).model_dump()
    export_row: dict[str, Any] = {}
    for field_name in DEMO_PROJECT_FIELDS:
        value = detail.get(field_name)
        if field_name in JSON_TEXT_FIELDS:
            export_row[field_name] = json.dumps(value, ensure_ascii=False)
        else:
            export_row[field_name] = value
    return export_row


def _build_geometry(project: Project) -> dict[str, Any] | None:
    if project.longitude_wgs84 is not None and project.latitude_wgs84 is not None:
        return {
            "type": "Point",
            "coordinates": [project.longitude_wgs84, project.latitude_wgs84],
        }
    if project.longitude_gcj02 is not None and project.latitude_gcj02 is not None:
        return {
            "type": "Point",
            "coordinates": [project.longitude_gcj02, project.latitude_gcj02],
        }
    if project.longitude is not None and project.latitude is not None:
        return {
            "type": "Point",
            "coordinates": [project.longitude, project.latitude],
        }
    return None


def export_projects(
    *,
    session_factory: sessionmaker[Session],
    output_path: Path,
    export_format: ExportFormat,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with session_factory() as session:
        projects = list_projects(session)

    if export_format == "csv":
        _write_csv(projects, output_path)
    elif export_format == "geojson":
        _write_geojson(projects, output_path)
    else:  # pragma: no cover - validated by argparse
        raise ValueError(f"unsupported export format: {export_format}")

    return {
        "output_path": str(output_path),
        "format": export_format,
        "project_count": len(projects),
    }


def _write_csv(projects: list[Project], output_path: Path) -> None:
    rows = [_project_to_export_dict(project) for project in projects]
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(DEMO_PROJECT_FIELDS))
        writer.writeheader()
        writer.writerows(rows)


def _write_geojson(projects: list[Project], output_path: Path) -> None:
    features: list[dict[str, Any]] = []
    for project in projects:
        detail = serialize_project_detail(project).model_dump()
        features.append(
            {
                "type": "Feature",
                "id": project.project_id,
                "geometry": _build_geometry(project),
                "properties": detail,
            }
        )

    payload = {
        "type": "FeatureCollection",
        "features": features,
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
