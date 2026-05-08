# Demo

This directory contains the checked-in public demo baseline.

Current contract:

- `projects.json` is the fixed synthetic mainline dataset.
- `project-*.json` companion files add optional offline detail used by the current workbench walkthrough.
- `media/` stores the checked-in source assets that are copied into the local runtime media root during `import-demo`.

It is intentionally separate from:

- `pipeline/` raw collection and normalization flows
- `private/` real runtime state and private material
