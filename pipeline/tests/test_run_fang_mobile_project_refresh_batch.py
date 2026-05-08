from __future__ import annotations

import argparse
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
for candidate in (
    REPO_ROOT / "pipeline" / "scripts",
    REPO_ROOT / "pipeline" / "src",
    REPO_ROOT / "app" / "backend" / "src",
):
    path_text = str(candidate)
    if path_text not in sys.path:
        sys.path.insert(0, path_text)

import run_fang_mobile_project_refresh as refresh  # noqa: E402
import run_fang_mobile_project_refresh_batch as batch  # noqa: E402


def _build_args(**overrides: object) -> argparse.Namespace:
    payload: dict[str, object] = {
        "sales_mode": refresh.SALES_MODE_ANONYMOUS,
        "project_delay_seconds": None,
        "project_cooldown_every": None,
        "project_cooldown_seconds": None,
    }
    payload.update(overrides)
    return argparse.Namespace(**payload)


def test_authenticated_project_defaults_use_fixed_180_seconds_without_extra_cooldown() -> None:
    args = _build_args(sales_mode=refresh.SALES_MODE_AUTHENTICATED)

    project_delay_seconds, project_cooldown_seconds = batch._resolve_project_pacing(args)
    project_cooldown_every = batch._resolve_project_cooldown_every(args)

    assert project_delay_seconds == 180.0
    assert project_cooldown_seconds == 0.0
    assert project_cooldown_every == 0
    assert batch._uses_randomized_authenticated_project_pacing(args) is False
    assert (
        batch._compute_post_project_wait_seconds(
            project_index=0,
            total_projects=2,
            project_delay_seconds=project_delay_seconds,
            project_cooldown_every=project_cooldown_every,
            project_cooldown_seconds=project_cooldown_seconds,
        )
        == 180.0
    )


def test_anonymous_project_defaults_keep_existing_cooldown_behavior() -> None:
    args = _build_args(sales_mode=refresh.SALES_MODE_ANONYMOUS)

    project_delay_seconds, project_cooldown_seconds = batch._resolve_project_pacing(args)
    project_cooldown_every = batch._resolve_project_cooldown_every(args)

    assert project_delay_seconds == 60.0
    assert project_cooldown_seconds == 180.0
    assert project_cooldown_every == batch.DEFAULT_PROJECT_COOLDOWN_EVERY


def test_build_single_project_command_omits_city_when_not_configured() -> None:
    project = refresh.ResolvedProject(
        project_id="fang-1110130049",
        display_name="项目一",
        sale_status="在售",
        fang_url="https://tj.newhouse.fang.com/loupan/1110130049.htm",
        fang_alias=None,
        marketing_name=None,
        development_name=None,
        raw_payload={},
        from_database=True,
    )
    args = batch._parse_args([])

    command = batch._build_single_project_command(args, project)

    assert "--city" not in command
