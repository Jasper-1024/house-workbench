from __future__ import annotations

import argparse
import json
from typing import Optional

from tj_house_pipeline.config import load_config
from tj_house_pipeline.first_wave_fang_mainline import build_first_wave_fang_mainline
from tj_house_pipeline.fang_district_bundle import (
    build_fang_district_bundle,
    finalize_fang_district_bundle,
)
from tj_house_pipeline.fang_crosswalk import build_fang_crosswalk
from tj_house_pipeline.manual_capture import run_manual_official_detail_capture
from tj_house_pipeline.official_master_table import build_official_master_table
from tj_house_pipeline.official_reference_bundle import build_official_reference_bundle
from tj_house_pipeline.phase2_demo import build_phase2_demo_dataset
from tj_house_pipeline.phase2_scope import build_phase2_scope
from tj_house_pipeline.runner import run_ingestion
from tj_house_pipeline.tianjin_newhouse_baseline import build_tianjin_newhouse_baseline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tj-house-pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run a configured ingestion job.")
    run_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    manual_parser = subparsers.add_parser(
        "capture-manual-official-detail",
        help="Open a visible browser for manual captcha completion and capture official detail responses.",
    )
    manual_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    scope_parser = subparsers.add_parser(
        "build-phase2-scope",
        help="Build a scoped phase-2 candidate list from already-collected official listing artifacts.",
    )
    scope_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    master_parser = subparsers.add_parser(
        "build-official-master-table",
        help="Build a 10-15 project official 2025+ residential master table from collected listing artifacts.",
    )
    master_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    official_reference_parser = subparsers.add_parser(
        "build-official-reference-bundle",
        help="Assemble an offline official-source reference bundle from preserved local artifacts.",
    )
    official_reference_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    fang_crosswalk_parser = subparsers.add_parser(
        "build-fang-crosswalk",
        help="Cross-match the official master table against Fang sample data and export a merged review bundle.",
    )
    fang_crosswalk_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    demo_parser = subparsers.add_parser(
        "build-phase2-demo",
        help="Flatten the integrated sample bundle into a phase-2 demo dataset with GCJ-02 coordinates where available.",
    )
    demo_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    baseline_parser = subparsers.add_parser(
        "build-tianjin-newhouse-baseline",
        help="Run the formal Tianjin new-house baseline bundle and export raw, normalized, and final outputs.",
    )
    baseline_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    fang_district_parser = subparsers.add_parser(
        "build-fang-district-bundle",
        help="Run a district-scoped Fang-first bundle and export raw, parsed, and final offline outputs.",
    )
    fang_district_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    finalize_fang_district_parser = subparsers.add_parser(
        "finalize-fang-district-bundle",
        help="Finalize export/summary for an existing district run without re-crawling remote pages.",
    )
    finalize_fang_district_parser.add_argument("--config", required=True, help="Path to a JSON config file.")
    finalize_fang_district_parser.add_argument("--run-dir", required=True, help="Existing district run directory.")

    first_wave_mainline_parser = subparsers.add_parser(
        "build-first-wave-fang-mainline",
        help="Merge the completed first-wave district reference datasets into one offline Fang mainline dataset.",
    )
    first_wave_mainline_parser.add_argument("--config", required=True, help="Path to a JSON config file.")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        config = load_config(args.config)
        summary = run_ingestion(config)
        print(json.dumps({
            "source": summary.source,
            "run_id": summary.run_id,
            "success": summary.success,
            "requests_made": summary.requests_made,
            "normalized_counts": summary.normalized_counts,
            "run_dir": str(config.output_root / summary.source / summary.run_id),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.command == "capture-manual-official-detail":
        return run_manual_official_detail_capture(args.config)

    if args.command == "build-phase2-scope":
        summary = build_phase2_scope(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build-official-master-table":
        summary = build_official_master_table(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build-official-reference-bundle":
        summary = build_official_reference_bundle(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build-fang-crosswalk":
        summary = build_fang_crosswalk(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build-phase2-demo":
        summary = build_phase2_demo_dataset(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build-tianjin-newhouse-baseline":
        summary = build_tianjin_newhouse_baseline(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build-fang-district-bundle":
        summary = build_fang_district_bundle(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "finalize-fang-district-bundle":
        summary = finalize_fang_district_bundle(args.config, run_dir_path=args.run_dir)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build-first-wave-fang-mainline":
        summary = build_first_wave_fang_mainline(args.config)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    parser.error(f"unsupported command: {args.command}")
    return 2
