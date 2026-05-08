# House Workbench

House Workbench is a local real-estate workbench with a demo-backed local data layer, an optional mobile-web collection pipeline, and desktop/mobile surfaces for review and editing. This public edition ships fixed synthetic demo data only and keeps the same local runtime mainline used by the mother repo.

## Current Public Surface

- `app/`: the current desktop/mobile workbench built on local SQLite and local media
- `pipeline/`: the optional public mobile-web bootstrap/completion flow
- `demo/`: the checked-in synthetic demo bundle used for first-run bootstrap
- `scripts/run-app.sh`: the authoritative public demo entrypoint
- `docs/`: setup notes and public release-cut rules

## Demo Views

The visuals below were captured from the checked-in synthetic demo bundle running through the current local app path.

### Desktop

<img src="docs/media/demo-desktop.png" alt="Desktop demo view" width="1100" />

### Mobile

<img src="docs/media/demo-mobile.png" alt="Mobile demo view" width="360" />

## Quick Start

Install the current local stack:

```bash
cd app/backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
pip install -e '.[dev]'

cd ../frontend
npm install
```

Prepare configuration:

- Put your GaoDe browser credentials in `app/frontend/.env.local`.
- Copy `app/.env.example` to `app/.env` if you want extra backend or Copilot settings.

Start the current public path:

```bash
./scripts/run-app.sh demo
```

The public demo command always uses the repo-local runtime under `tj-house-runtime/` plus the checked-in `demo/` bundle. On an empty demo runtime, it auto-imports the bundle before starting backend and frontend.

## Configuration Boundary

- Required for the map UI:
  - `VITE_AMAP_KEY`
  - `VITE_AMAP_SECURITY_JS_CODE`
- Optional for extra backend settings:
  - `app/.env`
- Optional for Copilot:
  - `TJ_HOUSE_COPILOT_ENABLED=1`
  - `VITE_COPILOT_ENABLED=1`
  - `OPENAI_API_KEY`
  - `TJ_HOUSE_COPILOT_AMAP_MCP_KEY`

The repository does not ship real keys, cookies, browser-state exports, or private runtime credentials.

## Data Boundary

- `demo/` contains fixed synthetic project, companion, and media assets only.
- The runtime database and runtime media stay local and are not committed to the public repo.
- The public `pipeline/` mainline is optional for first run.
- Anonymous bootstrap is intended to work without cookies.
- Authenticated completion is explicit opt-in and uses user-provided local browser state or cookies.

Source-specific pipeline details live in [pipeline/README.md](pipeline/README.md).

## Support Surface

- `core`: local app startup, demo bootstrap, desktop/mobile browsing, local editing, and the checked-in public docs
- `optional`: mobile-web collection/import flow and Copilot when explicitly enabled and configured
- `experimental`: boundary review, point probes, and other low-stability fieldwork helpers
- `private-only`: private notes, real collected datasets, real runtime state, browser-state/cookies, `private/`, and `openspec/`

## Project Posture

- This repository is published as a personal research and practice workbench, not as a long-term supported product.
- Long-term compatibility and upstream source stability are not promised.
- For customization requests, use `<public-contact@example.com>`.
- For infringement or takedown requests, use `<abuse-contact@example.com>`.

## More Docs

- [Local setup](docs/setup.md)
- [Public release cut](docs/public-release-cut.md)
- [Demo bundle notes](demo/README.md)
- [Pipeline mainline](pipeline/README.md)

## License

This repository is released under [GPLv3](LICENSE).
