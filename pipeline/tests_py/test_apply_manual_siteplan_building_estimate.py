from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "apply_manual_siteplan_building_estimate.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "apply_manual_siteplan_building_estimate",
        SCRIPT_PATH,
    )
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_projective_transform_maps_control_points_exactly() -> None:
    module = _load_module()

    control_points = [
        {"image": [0.0, 0.0], "gcj02": [10.0, 20.0]},
        {"image": [100.0, 0.0], "gcj02": [20.0, 20.0]},
        {"image": [100.0, 80.0], "gcj02": [20.0, 10.0]},
        {"image": [0.0, 80.0], "gcj02": [10.0, 10.0]},
    ]

    transform = module.solve_projective_transform(control_points)

    for item in control_points:
        lng, lat = module.project_image_point(transform, item["image"])
        assert round(lng, 6) == item["gcj02"][0]
        assert round(lat, 6) == item["gcj02"][1]


def test_polygon_distance_is_zero_inside_and_positive_outside() -> None:
    module = _load_module()
    polygon = [
        [117.0, 39.0],
        [117.001, 39.0],
        [117.001, 39.001],
        [117.0, 39.001],
        [117.0, 39.0],
    ]

    assert module.point_in_polygon((117.0005, 39.0005), polygon) is True
    assert module.min_distance_to_polygon_meters((117.0005, 39.0005), polygon) == 0.0
    assert module.point_in_polygon((117.002, 39.0005), polygon) is False
    assert module.min_distance_to_polygon_meters((117.002, 39.0005), polygon) > 50.0
