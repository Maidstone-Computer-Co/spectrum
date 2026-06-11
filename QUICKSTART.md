# Quick Start

Spectrum Editor is a desktop photo editor built with Python, PySide6, Pillow,
NumPy, and SQLite. It focuses on non-destructive edits, persistent history, and
an approachable codebase.

## Install

Install dependencies with uv:

```bash
uv pip install -e .
```

Run the app:

```bash
uv run python -m spectrum.main
```

The app restores the previous session when possible. If there is no existing
project, it creates a default project under `~/Spectrum/.spectrum`.

## Core Concepts

### Non-Destructive Editing

The original image is preserved. Edits are represented as an adjustment stack
that can be rendered, updated, undone, and persisted.

```python
from spectrum.model.adjustments import ContrastAdjustment, ExposureAdjustment
from spectrum.model.image_model import ImageModel
from spectrum.utils.io import load_jpeg, save_jpeg

linear_img, exif = load_jpeg("photo.jpg")
model = ImageModel(linear_img)

model.push(ExposureAdjustment(exposure=0.5))
model.push(ContrastAdjustment(contrast=20.0))

save_jpeg("photo_edited.jpg", model.rendered, exif_data=exif)
```

### Linear-Light Processing

Image operations run on `float32` linear-light data. The app converts JPEG input
from sRGB on load, then converts back to sRGB for display and export.

### Persistent Projects

Project state lives in SQLite. Image records persist the adjustment stack,
pick/dismiss state, ratings, and undo/redo history.

## Useful Commands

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

## Repository Map

```text
spectrum/
├── db/        # SQLite schema, project manager, persisted records
├── model/     # image model, color math, adjustment pipeline
├── ui/        # Qt widgets, main window, controls, histogram, canvas
└── utils/     # image I/O, update checks, session persistence
tests/         # model, database, session, preview, and UI coverage
```

More context:

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [PREVIEW_CACHE.md](PREVIEW_CACHE.md)
- [CROSS_PLATFORM.md](CROSS_PLATFORM.md)
- [README.md](README.md)
