# Spectrum Editor

Spectrum is a desktop photo editor focused on non-destructive editing, persistent history, and a codebase that stays easy to extend.

The app is built with Python, PySide6, Pillow, NumPy, and SQLite. Edits are applied in linear color space, stored in project-local `.spectrum` databases, and restored across app restarts.

## Current Capabilities

- Non-destructive editing with a persistent adjustment stack
- SQLite-backed projects stored as `.spectrum` files inside image folders
- Undo/redo history that survives app restarts
- Automatic session restore for the last project, image, and browsed folder
- Interactive preview rendering with downscaled preview caching for large images
- Desktop UI with canvas, histogram, file browser, and adjustment controls

Model-layer adjustments currently implemented:

- Crop
- White balance
- Exposure
- Contrast
- Saturation

## Project Layout

```text
spectrum/
├── db/        # SQLite schema, project manager, persisted records
├── model/     # image model, color math, adjustment pipeline
├── ui/        # Qt widgets, main window, controls, histogram, canvas
└── utils/     # image I/O and session persistence
tests/         # model, DB, session, preview, and UI coverage
```

Useful docs:

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [QUICKSTART.md](QUICKSTART.md)
- [PREVIEW_CACHE.md](PREVIEW_CACHE.md)
- [CROSS_PLATFORM.md](CROSS_PLATFORM.md)
- [AGENT.md](AGENT.md)

## Running The App

Install dependencies:

```bash
uv pip install -e .
```

Launch the desktop app:

```bash
uv run python -m spectrum.main
```

The app will try to restore the previous session on startup. If no project exists yet, it creates a default project under `~/Spectrum/.spectrum`.

## Development

Run tests:

```bash
UV_CACHE_DIR=.uv-cache uv run pytest -q
```

Format and lint:

```bash
uv run ruff format
uv run ruff check --fix --unsafe-fixes
```

Build a packaged app:

```bash
make package
```

## Publishing Updates

SpectrumEditor checks GitHub Releases for updates. On startup it quietly checks
the latest release for `Maidstone-Computer-Co/spectrum`, and the Help menu also
includes `Check for Updates`.

To publish a version:

```bash
git tag v0.4.0
git push origin v0.4.0
```

The tag pipeline builds Linux, macOS, and Windows archives, creates or updates
the GitHub release, and attaches them as release assets. Users on older versions
will be prompted to open the matching release asset or release page.

Other helpful make targets:

```bash
make run
make test
make lint
```

## Test Status

Current local result:

```text
180 passed, 2 skipped in 10.31s
```

Coverage areas include:

- color and pipeline math
- adjustment behavior
- `ImageModel` rendering and DB-backed undo/redo
- project database behavior
- session persistence
- preview cache behavior
- Qt UI widgets such as canvas, histogram, and stack panel

## License

Spectrum Editor is released under the [MIT License](LICENSE).

## Notes For Contributors

- `ImageModel` is the main source of truth for edit state and rendering.
- The UI currently assumes a fixed adjustment order in `spectrum/ui/stack_panel.py`.
- `spectrum/ui/adjustment_registry.py` is behind the rest of the app and does not yet expose every implemented adjustment.

If you are continuing development, start with [AGENT.md](AGENT.md) for repo-specific guidance.
