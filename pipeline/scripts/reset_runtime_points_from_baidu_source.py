#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from prcoords import bd_gcj, bd_wgs


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = REPO_ROOT / "tj-house-runtime" / "state" / "sqlite" / "visualization.db"
TARGET_COORDINATE_SYSTEM = "wgs84"
TARGET_COORDINATE_STATUS = "precomputed"
TARGET_COORDINATE_SOURCE = "PRCoords.bd_wgs+bd_gcj"
SOURCE_NAME = "fang"
COORDINATE_FIELDS = (
    "longitude",
    "latitude",
    "longitude_wgs84",
    "latitude_wgs84",
    "longitude_gcj02",
    "latitude_gcj02",
    "coordinate_system",
    "coordinate_status",
    "coordinate_source",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Reset the runtime project/development coordinates from the stored "
            "Fang BD-09 source coordinates, then clear point-reference tables."
        )
    )
    parser.add_argument(
        "--db-path",
        default=str(DEFAULT_DB_PATH),
        help=f"SQLite database path. Default: {DEFAULT_DB_PATH}",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the number of affected rows without writing changes.",
    )
    return parser.parse_args()


def json_dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def decode_raw_payload(raw_value: str | None) -> dict[str, object]:
    if not raw_value:
        return {}
    payload = json.loads(raw_value)
    return payload if isinstance(payload, dict) else {}


def encode_raw_payload(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def compute_project_coordinates(bd_lon: float, bd_lat: float) -> dict[str, object]:
    gcj = bd_gcj((bd_lat, bd_lon))
    wgs = bd_wgs((bd_lat, bd_lon))
    return {
        "longitude": float(wgs.lon),
        "latitude": float(wgs.lat),
        "longitude_wgs84": float(wgs.lon),
        "latitude_wgs84": float(wgs.lat),
        "longitude_gcj02": float(gcj.lon),
        "latitude_gcj02": float(gcj.lat),
        "coordinate_system": TARGET_COORDINATE_SYSTEM,
        "coordinate_status": TARGET_COORDINATE_STATUS,
        "coordinate_source": TARGET_COORDINATE_SOURCE,
    }


def update_source_value(
    connection: sqlite3.Connection,
    *,
    project_id: str,
    field_name: str,
    field_value: object,
) -> None:
    value_json = json_dump(field_value)
    cursor = connection.execute(
        """
        UPDATE source_value
        SET field_value = ?, is_selected = 1
        WHERE project_id = ? AND field_name = ?
        """,
        (value_json, project_id, field_name),
    )
    if cursor.rowcount > 0:
        return

    connection.execute(
        """
        INSERT INTO source_value (
            source_value_id,
            project_id,
            field_name,
            source_name,
            field_value,
            is_selected
        ) VALUES (?, ?, ?, ?, ?, 1)
        """,
        (f"{project_id}:{field_name}:{SOURCE_NAME}", project_id, field_name, SOURCE_NAME, value_json),
    )


def load_project_rows(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    connection.row_factory = sqlite3.Row
    return list(
        connection.execute(
            """
            SELECT
                p.project_id,
                p.display_name,
                COALESCE(p.source_baidu_longitude, d.source_baidu_longitude) AS source_baidu_longitude,
                COALESCE(p.source_baidu_latitude, d.source_baidu_latitude) AS source_baidu_latitude,
                p.raw_payload_json
            FROM project AS p
            JOIN development AS d ON d.project_id = p.project_id
            ORDER BY p.project_id
            """
        )
    )


def main() -> None:
    args = parse_args()
    db_path = Path(args.db_path).expanduser().resolve()
    if not db_path.is_file():
        raise SystemExit(f"Database file not found: {db_path}")

    connection = sqlite3.connect(db_path)
    try:
        rows = load_project_rows(connection)
        if not rows:
            raise SystemExit("No project rows found in runtime database.")

        updates: list[tuple[str, str, float, float, dict[str, object], dict[str, object]]] = []
        missing_source: list[tuple[str, str]] = []
        for row in rows:
            bd_lon = row["source_baidu_longitude"]
            bd_lat = row["source_baidu_latitude"]
            if not isinstance(bd_lon, (int, float)) or not isinstance(bd_lat, (int, float)):
                missing_source.append((row["project_id"], row["display_name"]))
                continue

            computed = compute_project_coordinates(float(bd_lon), float(bd_lat))
            raw_payload = decode_raw_payload(row["raw_payload_json"])
            raw_payload.update(computed)
            updates.append(
                (
                    row["project_id"],
                    row["display_name"],
                    float(bd_lon),
                    float(bd_lat),
                    computed,
                    raw_payload,
                )
            )

        if missing_source:
            missing_lines = "\n".join(f"- {project_id} {display_name}" for project_id, display_name in missing_source)
            raise SystemExit(
                "Some projects are missing source_baidu coordinates and were not updated:\n"
                f"{missing_lines}"
            )

        existing_candidates = connection.execute(
            "SELECT COUNT(*) FROM project_point_candidate"
        ).fetchone()[0]
        existing_overrides = connection.execute(
            "SELECT COUNT(*) FROM project_point_override"
        ).fetchone()[0]

        if args.dry_run:
            print(f"db_path={db_path}")
            print(f"projects_to_reset={len(updates)}")
            print(f"project_point_candidate_rows_to_delete={existing_candidates}")
            print(f"project_point_override_rows_to_delete={existing_overrides}")
            for project_id, display_name, bd_lon, bd_lat, computed, _ in updates[:5]:
                print(
                    f"sample {project_id} {display_name}: "
                    f"bd09=({bd_lon:.12f}, {bd_lat:.12f}) -> "
                    f"gcj02=({computed['longitude_gcj02']:.12f}, {computed['latitude_gcj02']:.12f})"
                )
            return

        connection.execute("BEGIN IMMEDIATE")
        try:
            for project_id, _, _, _, computed, raw_payload in updates:
                connection.execute(
                    """
                    UPDATE project
                    SET
                        longitude = ?,
                        latitude = ?,
                        longitude_wgs84 = ?,
                        latitude_wgs84 = ?,
                        longitude_gcj02 = ?,
                        latitude_gcj02 = ?,
                        coordinate_system = ?,
                        coordinate_status = ?,
                        coordinate_source = ?,
                        raw_payload_json = ?
                    WHERE project_id = ?
                    """,
                    (
                        computed["longitude"],
                        computed["latitude"],
                        computed["longitude_wgs84"],
                        computed["latitude_wgs84"],
                        computed["longitude_gcj02"],
                        computed["latitude_gcj02"],
                        computed["coordinate_system"],
                        computed["coordinate_status"],
                        computed["coordinate_source"],
                        encode_raw_payload(raw_payload),
                        project_id,
                    ),
                )
                connection.execute(
                    """
                    UPDATE development
                    SET
                        longitude = ?,
                        latitude = ?,
                        longitude_wgs84 = ?,
                        latitude_wgs84 = ?,
                        longitude_gcj02 = ?,
                        latitude_gcj02 = ?,
                        coordinate_system = ?,
                        coordinate_status = ?,
                        coordinate_source = ?
                    WHERE project_id = ?
                    """,
                    (
                        computed["longitude"],
                        computed["latitude"],
                        computed["longitude_wgs84"],
                        computed["latitude_wgs84"],
                        computed["longitude_gcj02"],
                        computed["latitude_gcj02"],
                        computed["coordinate_system"],
                        computed["coordinate_status"],
                        computed["coordinate_source"],
                        project_id,
                    ),
                )
                for field_name in COORDINATE_FIELDS:
                    update_source_value(
                        connection,
                        project_id=project_id,
                        field_name=field_name,
                        field_value=computed[field_name],
                    )

            deleted_candidates = connection.execute("DELETE FROM project_point_candidate").rowcount
            deleted_overrides = connection.execute("DELETE FROM project_point_override").rowcount
            connection.commit()
        except Exception:
            connection.rollback()
            raise

        print(f"db_path={db_path}")
        print(f"projects_reset={len(updates)}")
        print(f"project_point_candidate_rows_deleted={deleted_candidates}")
        print(f"project_point_override_rows_deleted={deleted_overrides}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
