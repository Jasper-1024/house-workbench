from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "pipeline" / "scripts" / "audit_first_wave_project_boundaries.py"
SPEC = importlib.util.spec_from_file_location("audit_first_wave_project_boundaries", SCRIPT_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_point_in_polygon_detects_inside_and_outside() -> None:
    ring = [
        {"lng": 0.0, "lat": 0.0},
        {"lng": 1.0, "lat": 0.0},
        {"lng": 1.0, "lat": 1.0},
        {"lng": 0.0, "lat": 1.0},
    ]

    assert MODULE.point_in_polygon(0.5, 0.5, ring) is True
    assert MODULE.point_in_polygon(1.5, 0.5, ring) is False


def test_classify_point_distance_marks_near_warn_and_error() -> None:
    thresholds = MODULE.AuditThresholds(warn_distance_m=50.0, error_distance_m=100.0)
    ring = [
        {"lng": 117.200000, "lat": 39.100000},
        {"lng": 117.201000, "lat": 39.100000},
        {"lng": 117.201000, "lat": 39.101000},
        {"lng": 117.200000, "lat": 39.101000},
    ]

    inside = MODULE.classify_point_distance(117.2005, 39.1005, ring, thresholds)
    near = MODULE.classify_point_distance(117.2012, 39.1005, ring, thresholds)
    warn = MODULE.classify_point_distance(117.2017, 39.1005, ring, thresholds)
    error = MODULE.classify_point_distance(117.2025, 39.1005, ring, thresholds)

    assert inside[0] == "inside"
    assert inside[1] == 0.0
    assert inside[2] is True

    assert near[0] == "near"
    assert 0.0 < near[1] <= 50.0
    assert near[2] is False

    assert warn[0] == "warn"
    assert 50.0 < warn[1] <= 100.0
    assert warn[2] is False

    assert error[0] == "error"
    assert error[1] > 100.0
    assert error[2] is False
