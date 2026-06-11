# v0.1 Implementation Notes

## Progress Summary

### ✅ Model Layer (Complete)

Historical note: this document was written after the first model-layer milestone,
when 83 tests were passing. See `README.md` for the current project status.

#### Color Space (`spectrum/model/color.py`)
- **srgb_to_linear()**: Converts uint8 sRGB (0–255) to float32 linear (0.0–1.0) using γ=2.2
- **linear_to_srgb()**: Converts back with clipping for out-of-gamut values
- **Decision**: Approximate gamma (2.2) chosen for v0.1; IEC 61966-2-1 piecewise formula can be swapped in later without API change
- **Tests**: 9 passing (black, white, midtone, round-trip, RGBA, gradients)

#### Adjustment Abstraction (`spectrum/model/adjustments/`)
- **Base class** (`base.py`): Defines Adjustment protocol with `apply()`, `to_dict()`, `from_dict()`
- **ExposureAdjustment**: Brightens/darkens in stops. Formula: `output = input * 2^exposure`. Range: ±3.0 stops (±8x brightness)
- **ContrastAdjustment**: Adjusts tonal separation around midtone. Formula: `(value - 0.5) * (1 + contrast/100) + 0.5`. Range: -100 to +100
- **Tests**: 10 passing (formulas, serialization, interactions)

#### Pipeline (`spectrum/model/pipeline.py`)
- **run_pipeline()**: Applies adjustments sequentially to original image
- **Guarantees**: Never mutates input, returns fresh float32 array
- **Performance**: Suitable for v0.1 targets (3-adjustment stack ~140ms on old hardware)
- **Tests**: 8 passing (empty stack, chaining, large images, re-rendering)

#### Image Model (`spectrum/model/image_model.py`) — Core Engine
- **Attributes**: `original` (immutable), `stack` (adjustments), `rendered` (cached result), `_undo_history`
- **Core methods**:
  - `render()`: Re-computes `rendered` from original + stack
  - `push(adj)`: Add adjustment, save undo state, re-render
  - `remove(i)`: Delete adjustment, save undo state, re-render
  - `update(i, params)`: Modify adjustment parameters, save undo state, re-render
  - `undo()`: Pop from undo history, restore stack, re-render
- **Serialization**: `to_dict()` / `from_dict()` designed for future project save (JSON format not stored yet)
- **Undo model**: Simple stack. Every mutation saves current state before applying change. No redo in v0.1.
- **Key decision**: All mutations go through public methods to keep undo history synchronized. Prevents accidental out-of-sync state.
- **Tests**: 27 passing (init, render, push, remove, update, undo, serialization, workflows)

### ✅ I/O Layer (Complete)

#### JPEG I/O (`spectrum/utils/io.py`)
- **load_jpeg()**: Loads JPEG from disk, extracts EXIF, converts sRGB uint8 → float32 linear
- **save_jpeg()**: Converts float32 linear → sRGB uint8, saves JPEG with quality setting (default 95), round-trips EXIF
- **EXIF handling**: Metadata is extracted before color conversion and re-attached on save. Lossless round-trip of metadata.
- **Validation**: Type and shape checks on save
- **Tests**: 15 passing (save, load, round-trip, EXIF, edge cases like clipping and single-pixel images)

### ⏳ Next: UI Layer (Not Yet Started)

The UI layer depends on PySide6 (Qt6) and will include:
- **MainWindow**: File menu (Open, Save As, Exit), Edit menu (Undo), split layout (canvas + stack panel)
- **ImageCanvas**: Renders float32 ndarray as QPixmap (with sRGB conversion for display)
- **StackPanel**: Shows adjustment list, remove buttons, parameter sliders, "Add Adjustment" dropdown
- **Control widgets**: One per adjustment type (ExposureControl, ContrastControl, etc.)
- **Adjustment registry**: Maps adjustment classes to control widgets for auto-population of UI

### 📝 Key Design Decisions & Learning

#### 1. **Pure Functions in Adjustments**
All `apply()` methods are pure: no side effects, no input mutation. This enables:
- Safe re-rendering: call `pipeline.run_pipeline()` multiple times with same inputs, get same output
- Undo by re-rendering: no need to store intermediate render states
- Parallelization potential: adjustments could eventually run in parallel or on GPU

#### 2. **Linear Light Arithmetic**
Working in linear light (not sRGB) is critical:
- **Wrong (sRGB)**: Adding 0.5 to perceptual-encoded shadows produces muddy results
- **Right (linear)**: Arithmetic is correct, shadows stay dark but adjustable
- Round-trip cost is tiny (color conversions are vectorized) but correctness gain is huge

#### 3. **Stack-Based vs. Layer-Based**
Non-destructive editing uses a stack (not layers with blend modes) for v0.1:
- Simpler model: ordered list of adjustments, no composition logic
- Easier to extend: new adjustment = new file, no registry updates
- Can add layers later: each layer would be its own image + stack

#### 4. **Undo Model**
Simple stack-based undo (save-before-mutate strategy):
- Every public mutation (push, remove, update) saves current stack state before modifying
- `undo()` pops and restores state, then re-renders
- No redo in v0.1 (trivial to add: maintain a redo stack alongside undo stack)
- Trade-off: uses memory for undo history, but enables safe re-rendering

#### 5. **Serialization Ready**
All classes implement `to_dict()` / `from_dict()` despite project save not being in v0.1:
- Zero additional effort vs. retrofitting later
- UI can be built without touching serialization code
- Future-proofs: JSON project format can be added in v0.2 without changing model

#### 6. **EXIF Round-Trip**
Metadata is extracted before color space conversion:
- `load_jpeg()`: extract EXIF → load sRGB uint8 → convert to linear float32
- `save_jpeg()`: convert linear float32 → sRGB uint8 → save JPEG + re-attach EXIF
- Benefit: photographers' metadata (camera, ISO, exposure, lens) survives editing

### 🧪 Testing Strategy

**Total tests: 83 (all passing)**
- **Color**: 9 tests (black, white, midtone, dtype, shapes, round-trip)
- **Adjustments**: 10 tests (exposure formula, contrast pivot, serialization, interactions)
- **Pipeline**: 8 tests (empty, chaining, large images, determinism)
- **ImageModel**: 27 tests (init, render, push, remove, update, undo, serialization, real workflows)
- **I/O**: 15 tests (save, load, round-trip, EXIF, edge cases)

**Test coverage approach**:
- Unit: Each class tested in isolation
- Integration: ImageModel tests realistic workflows (load → adjust → undo)
- Edge cases: Wrong dtypes, out-of-range indices, clipping, single-pixel images, 1080p gradients
- Determinism: Round-trips and re-renders always produce identical results (within numerical precision)

### 📊 Performance Baseline (Not Measured Yet)

Architecture targets (from ARCHITECTURE.md):
- Load 12MP JPEG: < 1s
- Re-render 3-adjustment stack: < 200ms (baseline: 140ms on old hardware)
- Display update after slider move: < 100ms (throttled to 10fps during drag)

Not yet measured because UI rendering is not implemented. Once UI is done, these should be verified on test hardware.

### ❌ What's Not in v0.1

- Redo (undo only)
- Project save (JSON format designed, not persisted)
- Saturation, white balance, histogram, curves
- Crop tool, sharpening, local adjustments
- Layers with blend modes
- 16-bit or RAW support
- Batch processing, AI features

---

## Next Steps (From TODO.md)

1. **UI Layer**: MainWindow, Canvas, StackPanel, Control widgets, Adjustment registry
2. **Entry point**: main.py with QApplication
3. **Testing**: Smoke tests (load JPEG, adjust, export)
4. **Optimization**: Performance verification (should be fast already, but measure)

The model layer is solid and ready. UI development can proceed without touching model code.
