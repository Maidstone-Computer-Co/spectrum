# AGENT.md

This repo is a small desktop photo editor built with Python, PySide6, Pillow, NumPy, and SQLite. The codebase is intentionally straightforward: the image model owns edit state, the database persists project/image history, and the Qt UI mostly coordinates those pieces.

## Goals

- Keep the app learnable and easy to extend.
- Prefer explicit, boring code over clever abstractions.
- Preserve non-destructive editing and persistent history as first-class behavior.

## Current Product Shape

- Entry point: `uv run python -m spectrum.main`
- Main window: `spectrum/ui/main_window.py`
- Core image state: `spectrum/model/image_model.py`
- Persistence layer: `spectrum/db/project_db.py`
- Session state: `spectrum/utils/session.py`

At startup the app restores the last browsed folder and tries to reopen the last project/image. If no project exists yet, it creates a default project under `~/Spectrum/.spectrum`.

## Architecture Map

- `spectrum/model/`
  - Pure image operations and adjustment classes.
  - `ImageModel` is the source of truth for the original image, adjustment stack, rendered preview, and undo/redo versioning.
  - Large images may get a downscaled preview cache for interactive rendering.
- `spectrum/db/`
  - SQLite-backed project storage.
  - Projects live in a `.spectrum` database file inside the project folder.
  - Image records persist adjustment history so undo/redo survives restarts.
- `spectrum/ui/`
  - Qt widgets for canvas, stack panel, histogram, and file browser.
  - `MainWindow` wires menus, session restore, DB integration, and image loading/saving.
- `spectrum/utils/`
  - JPEG I/O and session persistence helpers.

## Adjustment System

Implemented in the model layer:

- `CropAdjustment`
- `WhiteBalanceAdjustment`
- `ExposureAdjustment`
- `ContrastAdjustment`
- `SaturationAdjustment`

Important current nuance:

- The main editing UI in `spectrum/ui/stack_panel.py` assumes a fixed five-step stack in that order.
- `spectrum/ui/adjustment_registry.py` is partially outdated and only exposes `Exposure`, `Contrast`, and `Crop`, even though the UI controls package already includes saturation and white balance controls.

If you continue work in this area, prefer making the stack/registry story consistent instead of adding more one-off wiring.

## Developer Workflow

Install dependencies:

```bash
uv pip install -e .
```

Run the app:

```bash
uv run python -m spectrum.main
```

Run tests:

```bash
UV_CACHE_DIR=.uv-cache uv run pytest -q
```

Format and lint:

```bash
uv run ruff format
uv run ruff check --fix --unsafe-fixes
```

Packaged desktop build:

```bash
make package
```

## Testing Status

Latest local verification in this workspace:

- `180 passed, 2 skipped` via `UV_CACHE_DIR=.uv-cache uv run pytest -q`

Tests cover model math, DB behavior, session persistence, preview caching, and Qt UI widgets.

## Editing Guidelines

- Keep model-layer adjustments pure and serializable.
- Preserve `float32` linear-light image data in the core pipeline.
- Avoid introducing hidden state outside `ImageModel`, `ProjectDB`, or session storage.
- When changing UI behavior, check whether undo/redo, histogram refresh, and session restore still behave correctly.
- When changing persistence, keep existing `.spectrum` project files compatible unless a migration plan is added.

## Good Next Steps

- Align `adjustment_registry.py` with the fixed stack panel behavior.
- Replace stale product naming such as `NotPicasa V0.1` with the current app name.
- Refresh older docs in `QUICKSTART.md` and `docs/` when behavior changes.
