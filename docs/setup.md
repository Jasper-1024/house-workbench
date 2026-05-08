# Local Setup

This document describes the current public runnable path for `House Workbench / 房产工作台`. It follows the same mainline used by the mother repo: one local app entrypoint, one checked-in synthetic demo baseline, and an optional mobile-web pipeline follow-up.

## 1. Prerequisites

- `python3`
- `node` and `npm`
- optional: Docker and Docker Compose for private/internal deploy mode
- optional: GaoDe browser credentials for the map UI

## 2. Install Local Dependencies

Backend:

```bash
cd app/backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
pip install -e '.[dev]'
```

Frontend:

```bash
cd app/frontend
npm install
```

## 3. Prepare Configuration

Frontend development credentials live in `app/frontend/.env.local`:

```bash
VITE_AMAP_KEY=replace-with-your-amap-web-key
VITE_AMAP_SECURITY_JS_CODE=replace-with-your-amap-security-js-code
VITE_API_BASE_URL=http://127.0.0.1:8010
```

Optional backend settings live in `app/.env`:

- Copy `app/.env.example` to `app/.env` if you want backend Copilot settings or other non-secret local overrides.
- The public `./scripts/run-app.sh demo` command always uses the repo-local runtime under `tj-house-runtime/`.
- The public demo command also forces the checked-in `demo/` bundle paths, so private runtime host-path overrides from `app/.env` are ignored there on purpose.

Copilot is optional and currently requires explicit enablement plus user-supplied credentials:

- backend: `TJ_HOUSE_COPILOT_ENABLED=1`
- frontend: `VITE_COPILOT_ENABLED=1`
- model provider: `OPENAI_API_KEY`
- optional place disambiguation helper: `TJ_HOUSE_COPILOT_AMAP_MCP_KEY`

The public repo does not ship real keys, cookies, browser-state dumps, or committed runtime databases.

## 4. Start The Current Public Path

Development mode:

```bash
./scripts/run-app.sh demo
```

What this does:

- starts the backend and frontend on the host
- always points them at the repo-local demo runtime under `tj-house-runtime/`
- auto-imports the checked-in `demo/` bundle on an empty demo runtime before the app becomes ready
- keeps the runtime isolated from any private SQLite/media directories configured elsewhere

Stop the demo by pressing `Ctrl-C` in the terminal that started it.

## 5. Private Runtime Note

This public setup note does not document the private `dev` / `deploy` / `stop` workflow. Those paths are intentionally separated from the public demo entrypoint so they cannot accidentally bootstrap or deploy the checked-in demo dataset.

## 6. Optional Pipeline Follow-Up

The public app does not require live collection on first run. After the local demo-backed app is working, the optional follow-up path is the public mobile-web pipeline described in [pipeline/README.md](../pipeline/README.md).

Public pipeline shape:

- `anonymous` bootstrap is the default public collection path
- `authenticated` completion is explicit opt-in only
- any authenticated browser state or cookies remain user-supplied and local

This is still the same mainline. The public docs do not introduce a separate public-only startup workflow.
