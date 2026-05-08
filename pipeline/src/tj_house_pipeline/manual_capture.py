from __future__ import annotations

import subprocess
from pathlib import Path


def run_manual_official_detail_capture(config_path: str) -> int:
    repo_root = Path(__file__).resolve().parents[2]
    script_path = repo_root / "scripts" / "manual_official_detail_capture.mjs"
    completed = subprocess.run(
        ["node", str(script_path), "--config", config_path],
        cwd=repo_root,
        check=False,
    )
    return completed.returncode
