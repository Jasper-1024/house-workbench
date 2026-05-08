from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT_DIR = REPO_ROOT / "pipeline" / "scripts"

COMMANDS: dict[str, dict[str, str]] = {
    "refresh-project": {
        "script": "run_fang_mobile_project_refresh.py",
        "help": "Run the public mobile refresh flow for one local project.",
    },
    "refresh-batch": {
        "script": "run_fang_mobile_project_refresh_batch.py",
        "help": "Run the public mobile refresh flow for many local projects.",
    },
    "collect-building-sales": {
        "script": "collect_fang_mobile_building_sales.py",
        "help": "Collect mobile building-sales pages into a companion JSON bundle.",
    },
    "collect-floorplans": {
        "script": "collect_fang_mobile_floorplan_enrichment.py",
        "help": "Collect mobile floorplan detail pages into a companion JSON bundle.",
    },
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="house-pipeline",
        description="Public mobile pipeline entrypoints for House Workbench.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, metadata in COMMANDS.items():
        subparser = subparsers.add_parser(name, help=metadata["help"], description=metadata["help"])
        subparser.add_argument(
            "args",
            nargs=argparse.REMAINDER,
            help="Arguments passed through to the underlying script.",
        )
    return parser


def _load_script_main(script_filename: str):
    script_path = SCRIPT_DIR / script_filename
    module_name = f"house_pipeline_script_{script_path.stem}"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"unable to load script entrypoint: {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    main = getattr(module, "main", None)
    if not callable(main):
        raise RuntimeError(f"script does not expose callable main(): {script_path}")
    return main


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    metadata = COMMANDS[args.command]
    script_main = _load_script_main(metadata["script"])
    script_main(args.args)
    return 0
