from __future__ import annotations

import json
from pathlib import Path

import pytest

from tj_house_pipeline.official_reference_bundle import (
    build_official_reference_bundle,
    load_official_reference_bundle_config,
)


def test_load_official_reference_bundle_config_resolves_relative_paths(tmp_path: Path) -> None:
    source_file = tmp_path / "source.json"
    source_file.write_text(json.dumps({"ok": True}), encoding="utf-8")
    source_dir = tmp_path / "manual_capture"
    source_dir.mkdir()
    (source_dir / "capture_summary.json").write_text(json.dumps({"events": 2}), encoding="utf-8")

    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "output_root": "./bundle_out",
                "groups": [
                    {
                        "name": "encrypted_official",
                        "paths": ["./source.json"],
                    },
                    {
                        "name": "manual_capture",
                        "paths": ["./manual_capture"],
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    config = load_official_reference_bundle_config(str(config_path))

    assert config.output_root == (tmp_path / "bundle_out").resolve()
    assert config.groups[0].paths == [source_file.resolve()]
    assert config.groups[1].paths == [source_dir.resolve()]


def test_build_official_reference_bundle_copies_inputs_and_writes_manifest(tmp_path: Path) -> None:
    legacy_summary = tmp_path / "legacy_run_summary.json"
    legacy_summary.write_text(json.dumps({"requests_made": 3}), encoding="utf-8")

    manual_capture = tmp_path / "manual_capture"
    manual_capture.mkdir()
    (manual_capture / "capture_summary.json").write_text(
        json.dumps({"captured": 2}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "output_root": "./official_bundle",
                "groups": [
                    {
                        "name": "legacy_official",
                        "paths": ["./legacy_run_summary.json"],
                    },
                    {
                        "name": "manual_capture",
                        "paths": ["./manual_capture"],
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    summary = build_official_reference_bundle(str(config_path))
    bundle_dir = Path(summary["bundle_dir"])
    manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    resolved_config = json.loads((bundle_dir / "bundle_config.resolved.json").read_text(encoding="utf-8"))

    assert summary["group_count"] == 2
    assert summary["preserved_item_count"] == 2
    assert (bundle_dir / "legacy_official" / "01_legacy_run_summary.json").is_file()
    assert (bundle_dir / "manual_capture" / "01_manual_capture" / "capture_summary.json").is_file()
    assert len(manifest["entries"]) == 2
    assert manifest["entries"][0]["group"] == "legacy_official"
    assert manifest["entries"][1]["kind"] == "directory"
    assert resolved_config["groups"][1]["paths"][0] == str(manual_capture.resolve())


def test_build_official_reference_bundle_rejects_missing_path(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "output_root": "./official_bundle",
                "groups": [
                    {
                        "name": "encrypted_official",
                        "paths": ["./missing.json"],
                    }
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="configured reference path does not exist"):
        build_official_reference_bundle(str(config_path))

    assert not (tmp_path / "official_bundle").exists()
