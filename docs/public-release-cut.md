# Public Release Cut

This document defines the scripted boundary for deriving the public repository from the mother repo. The public repo is generated from the mother repo's public mainline; it is not maintained as a second source-of-truth project.

## Export Command

In the mother repo, generate the public repo with:

```bash
./private/scripts/sync-public-repo.sh
```

Optional modes:

```bash
./private/scripts/sync-public-repo.sh --dry-run
./private/scripts/sync-public-repo.sh --target ../house-workbench-public
```

The export contract is fixed:

- source must be a clean mother-repo `HEAD`
- export reads tracked files from `HEAD`, not the current dirty worktree
- default target is the sibling repo `../house-workbench-public`
- target contents are mirrored exactly while preserving the target repo's `.git/`

## Machine-Readable Boundary

The mother repo keeps the export boundary in:

- `private/release/public-include.txt`
- `private/release/public-exclude.txt`

The include manifest defines the public top-level allowlist:

- `app/`
- `pipeline/`
- `demo/`
- `docs/`
- `scripts/`
- `README.md`
- `README.zh-CN.md`
- `LICENSE`
- `.gitignore`
- `.dockerignore`

Anything outside that allowlist is excluded by default unless a later public-edition change explicitly adds it.

The exclude manifest prunes mother-repo-only subpaths that still live under those public roots. This includes the current private deploy assets, private/sample pipeline subtrees, and any docs that have already been downshifted into `private/docs/`.

## Authoritative Public Metadata And Docs Surface

The public cut is expected to ship these root and docs entrypoints together:

- `README.md`
- `README.zh-CN.md`
- `LICENSE`
- `docs/setup.md`
- `docs/public-release-cut.md`

Supporting docs may be included when they directly explain the public app, pipeline, or demo surface, but private notes and mother-repo operating context stay out of the cut.

The authoritative public run command is `./scripts/run-app.sh demo`. The authoritative setup document is `docs/setup.md`.

## Mother-Repo-Only Content

The following roots and materials stay in the mother repo and do not enter the public cut:

- `private/`
- `openspec/`
- `.claude/`
- `.codex/`
- `AGENT.md`
- `.local/`
- `.pytest_cache/`
- `tj-house-runtime/`
- local databases such as `visualization.db`
- city-bound research material
- private notes, investigation logs, and historical experiments
- real collected datasets and real media exports
- browser-state dumps, cookies, tokens, and other private credentials
- transition-only wrappers such as `run_visualization.sh` and `startup.md`

## Final Publication Checks

Before publishing a public cut, confirm all of the following:

- the export command succeeds from a clean mother-repo `HEAD`
- the target public repo contains only the intended allowlist roots after exclusions
- root public metadata is present: `README.md`, `README.zh-CN.md`, and `LICENSE`
- setup and release-cut docs match the current public demo startup path
- the checked-in `demo/` bundle remains synthetic and city-neutral
- no real cookies, browser-state dumps, tokens, or private keys are present
- no committed runtime database, runtime media, or local artifact directory is present
- no README copy, screenshots, or examples re-bind the public repo to a real target city
- no private overlays, assistant scaffolding roots, or mother-repo-only notes leak into the cut

## Current Release Shape

The intended public release keeps the same mainline already used by the mother repo:

- `app/` consumes the local data layer
- `demo/` seeds the first runnable state
- `pipeline/` stays optional and follows the documented mobile-web bootstrap/completion flow
- `scripts/` remains the single authoritative public demo entry surface

The scripted export should preserve that shape rather than inventing a second public-only workflow.
