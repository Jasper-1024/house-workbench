# Pipeline

This directory contains the public mobile-web data pipeline for `House Workbench / 房产工作台`.

The public default path is:

```text
mobile source -> bootstrap -> local data -> app
```

Public `pipeline/` only documents the mobile-web mainline. Legacy official-source, district-first, investigation, and other mother-repo-only flows may still exist in the mother repo, but they are not part of the public default entry surface.

## Public Mainline

The public mobile mainline is organized around three data groups:

- `A`: project bootstrap context needed to resolve one local project into a mobile collection target
- `B`: floorplan enrichment collected from mobile detail pages
- `C`: building / sales snapshots collected from mobile houseprice pages

The operational model stays simple:

- `bootstrap` is the default path and should work without cookies
- `completion` is optional and may use user-provided browser-state / cookies
- `app/` only reads local SQLite and local media after import

## Public Entrypoints

You can use either the neutral console entry or the underlying repository scripts.

Console entry:

```bash
cd pipeline
house-pipeline refresh-project --project "<local-project-name>"
house-pipeline refresh-batch
house-pipeline collect-building-sales --targets-json /abs/path/to/targets.json
house-pipeline collect-floorplans --targets-json /abs/path/to/targets.json
```

Repository scripts:

```bash
app/backend/.venv/bin/python pipeline/scripts/run_fang_mobile_project_refresh.py \
  --project "<local-project-name>"

app/backend/.venv/bin/python pipeline/scripts/run_fang_mobile_project_refresh_batch.py
```

## Bootstrap And Completion

Anonymous bootstrap for one project:

```bash
app/backend/.venv/bin/python pipeline/scripts/run_fang_mobile_project_refresh.py \
  --project "<local-project-name>"
```

Authenticated completion for one project:

```bash
app/backend/.venv/bin/python pipeline/scripts/run_fang_mobile_project_refresh.py \
  --project "<local-project-name>" \
  --sales-mode authenticated \
  --browser-state /abs/path/to/browser-state.json
```

Batch bootstrap for many local projects:

```bash
app/backend/.venv/bin/python pipeline/scripts/run_fang_mobile_project_refresh_batch.py
```

Batch authenticated completion:

```bash
app/backend/.venv/bin/python pipeline/scripts/run_fang_mobile_project_refresh_batch.py \
  --sales-mode authenticated \
  --browser-state /abs/path/to/browser-state.json
```

Notes:

- The public default is `anonymous` bootstrap.
- `authenticated` mode is explicit opt-in only.
- Browser-state and cookies are used at runtime only and must be provided by the operator.
- The repository does not ship real browser-state, cookies, or site credentials.

## Floorplan Enrichment

Floorplan enrichment stays on the same mobile mainline, but it is not enabled by default.

```bash
app/backend/.venv/bin/python pipeline/scripts/run_fang_mobile_project_refresh.py \
  --project "<local-project-name>" \
  --sales-mode authenticated \
  --browser-state /abs/path/to/browser-state.json \
  --floorplan-stage enabled
```

This keeps the default flow conservative:

- first bootstrap building / sales visibility
- then optionally complete richer authenticated sales data
- then opt in to floorplan enrichment if needed

## City Slug Behavior

Public mobile scripts no longer assume a fixed public city default.

City slug resolution order:

1. `--city`, if you pass it explicitly
2. existing Fang detail URLs already stored in local project data
3. existing mobile sales / detail URLs already present in local targets

If the city slug cannot be inferred safely, the script fails fast and asks you to pass `--city`.

## Local Data Handoff

The public mobile refresh flow imports into the same local data layer consumed by `app/`:

- local SQLite
- local companion JSON artifacts
- local media root

After import, the runtime stays local. The app does not need to keep calling the upstream mobile pages during normal browsing or editing.

## Public Boundary

The public mainline keeps these rules:

- no real cookies, tokens, or browser-state in the repository
- no promise of long-term source stability
- no requirement to use a specific city in public documentation or public defaults
- no requirement to use non-mobile legacy collectors as part of the public default workflow
