# SpectrumEditor — Design Document

**Version:** 0.1  
**Stack:** Python · PySide6 · Pillow · NumPy  
**Target:** Cross-platform desktop (Windows, macOS, Linux), older hardware friendly

---

## Goals

A lightweight, learnable photo editor built to grow. The first version is deliberately minimal — the architecture is designed so that adding a new adjustment is a matter of minutes, not a refactor. Every major decision below is made in service of that principle.

**Non-goals (for now):** AI features, cloud sync, batch processing, non-JPEG formats, mobile.

---

## Stack

| Concern | Choice | Reason |
|---|---|---|
| UI framework | PySide6 (Qt6) | Mature, truly cross-platform, good performance on old hardware |
| Image I/O | Pillow | Simple JPEG read/write, handles EXIF |
| Image data & math | NumPy | Universal lingua franca; everything speaks it |
| Packaging | PyInstaller | Single-file executables, no Python required on target machine |

---

## Core Architectural Decisions

### 1. Non-Destructive, Stack-Based Editing

The original image is never modified. Editing is represented as an ordered list of adjustments (the "stack") applied on top of the original. The rendered image is always a fresh computation: `original → adjustment_1 → adjustment_2 → … → output`.

This means:
- Undo = pop the last item from the stack
- Remove any layer = delete that item from the stack, re-render
- Re-edit a layer = update its parameters, re-render
- The original is always recoverable

### 2. Linear Float Color Space

Images are loaded from JPEG (sRGB, uint8 0–255), then **immediately converted to linear light float32 (0.0–1.0)** for all internal processing. They are converted back to sRGB uint8 only at export and display time.

**Why this matters:** JPEG stores perceptual (gamma-encoded) values. Arithmetic like "add 0.5 exposure" is only mathematically correct in linear light. Operating in sRGB produces muddy shadows and blown highlights — the same reason cheap phone editors look cheap.

Conversion:
```python
# sRGB → linear (approximate, sufficient for v1)
linear = (srgb / 255.0) ** 2.2

# Linear → sRGB for display/export
srgb = np.clip(linear, 0.0, 1.0) ** (1.0 / 2.2) * 255
```

A more precise version uses the IEC 61966-2-1 piecewise formula, which can be swapped in later without changing anything else.

### 3. File Format: JPEG Only

- Load via Pillow; preserve and round-trip EXIF metadata
- Internal format: float32 NumPy array, shape `(H, W, 3)`, linear light, RGB channel order
- Export: convert back to sRGB uint8, save via Pillow with configurable quality (default 95)
- No lossless internal save format in v1 — the adjustment stack is the "project"

---

## The Adjustment Abstraction

Every edit is an `Adjustment` — a named, parameterised, pure function from image to image.

```
Adjustment
  .name        str          Human-readable label shown in the layer list
  .params      dict         Current parameter values  {"exposure": 0.5}
  .apply(img)  ndarray      Pure function: takes float32 array, returns float32 array
  .to_dict()   dict         Serialise for save/undo history
  .from_dict() Adjustment   Deserialise
```

`apply()` must be **pure** — no side effects, no mutation of the input. This is what makes re-rendering cheap and safe.

See the _Adjustment Abstraction_ section below for a deep-dive.

---

## Pipeline

```
ImageModel
  .original       ndarray (float32, linear, H×W×3)   never touched after load
  .stack          list[Adjustment]                    ordered list of adjustments
  .rendered       ndarray (float32)                   cached result of full pipeline
  
  .render()       Run original through each adjustment in order, cache result
  .push(adj)      Append to stack, re-render
  .remove(i)      Delete stack[i], re-render
  .update(i, p)   Update stack[i].params, re-render
  .undo()         Pop last item, re-render
```

Re-rendering on every change is fast enough for typical JPEG sizes (12MP ≈ 140ms on old hardware for a 3-adjustment stack). Optimisations like dirty-region rendering or thumbnail previews can be added later without changing the interface.

---

## Project Structure

```
photoedit/
├── main.py                  Entry point, creates QApplication and MainWindow
├── model/
│   ├── image_model.py       ImageModel: original, stack, render()
│   ├── pipeline.py          run_pipeline(original, stack) → rendered
│   ├── color.py             srgb_to_linear(), linear_to_srgb()
│   └── adjustments/
│       ├── base.py          Adjustment base class / protocol
│       ├── crop.py          CropAdjustment (applied first for performance)
│       ├── exposure.py      ExposureAdjustment
│       ├── contrast.py      ContrastAdjustment
│       └── saturation.py    SaturationAdjustment   ← just add a file to add a feature
├── ui/
│   ├── main_window.py       MainWindow layout
│   ├── canvas.py            ImageCanvas widget (renders ndarray → QPixmap, supports crop overlay)
│   ├── stack_panel.py       Fixed adjustment controls in order
│   └── controls/
│       ├── crop_ctrl.py     Interactive crop mode with canvas overlay
│       ├── exposure_ctrl.py Sliders and labels for ExposureAdjustment
│       └── ...              One file per adjustment type
└── utils/
    └── io.py                load_jpeg(), save_jpeg() with EXIF handling
```

The key property: **adding a new adjustment requires touching exactly two files** — a new `adjustments/foo.py` and a new `controls/foo_ctrl.py`. No central registry, no modification of existing code.

---

## UI Layout

```
┌──────────────────────────────────────────────────┐
│  File  Edit                              [toolbar]│
├────────────────────────┬─────────────────────────┤
│                        │  ADJUSTMENTS             │
│                        │  ┌───────────────────┐  │
│                        │  │ ✕  Exposure  +0.3 │  │
│    Canvas              │  │    ──●─────────── │  │
│    (image here)        │  ├───────────────────┤  │
│                        │  │ ✕  Contrast  +10  │  │
│                        │  │    ──────●──────  │  │
│                        │  └───────────────────┘  │
│                        │  [+ Add Adjustment ▾]    │
└────────────────────────┴─────────────────────────┘
```

- Canvas is resizable; image fits within it (no scrolling in v1)
- Stack panel shows live parameter values and a remove (✕) button per layer
- "Add Adjustment" is a dropdown menu — populated automatically from registered adjustments
- No floating panels, no tabs, no modal dialogs except File Open/Save

---

## Undo Model

Simple stack-based undo in v1:

- Every mutating operation (`push`, `remove`, `update`) appends the previous stack state to an undo history list
- Cmd/Ctrl+Z pops the last state and restores it
- No redo in v1 (can be added trivially later)
- History is in-memory only; it is lost on close

---

## Saving / Loading Projects

v0.3: export only (save the rendered JPEG). The adjustment stack is not persisted to disk yet — the app is session-only.

v0.4 (planned): SQLite-backed project save. Schema:
- `projects` table: `id`, `name`, `original_path`, `original_exif` (JSON), `created_at`, `updated_at`
- `adjustments` table: `id`, `project_id`, `sequence`, `type`, `params` (JSON), `created_at`

This provides persistent project state across reboots, easy querying of project history, and atomic transactions for consistency. Adding new adjustment types requires no schema migration.

Designed for extension: `to_dict()`/`from_dict()` on each adjustment and on `ImageModel` means a project format can be implemented with no architectural changes.

---

## Performance Targets (Old Hardware Baseline)

| Operation | Target |
|---|---|
| Load 12MP JPEG | < 1s |
| Re-render 3-adjustment stack | < 200ms |
| Display update after slider move | < 100ms (throttled to 10fps during drag) |

Slider dragging should throttle re-renders (e.g. re-render at most every 100ms while dragging, then final render on mouse-up).

---

## Version Roadmap

| Version | What's added |
|---|---|
| **0.1** | Load JPEG, exposure + contrast adjustments, stack panel, export |
| **0.2** | Saturation, white balance (color temperature), file browser for folder navigation |
| **0.3** | Crop tool, histogram display |
| 0.4 | Basic sharpening, SQLite project save/load |
| 0.5 | Curves adjustment |
| Later | Layers with blend modes, local adjustments, 16-bit support, RAW |

## Adjustment Order

Adjustments are applied in this fixed order for optimal results and performance:

1. **Crop** — applied first to reduce pixel count before any color/tone work, improving performance
2. **White Balance (Color Temperature)** — correct color cast on the cropped region
3. **Exposure** — adjust overall brightness after color correction
4. **Contrast** — refine tonal distribution
5. **Saturation** — adjust color intensity last to avoid amplifying temperature artifacts

This order is enforced in the fixed adjustment stack.
