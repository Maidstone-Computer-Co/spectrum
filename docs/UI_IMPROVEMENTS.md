# UI Improvements Summary

## Simplification of Adjustment Controls

### Before
- User had to click "Add Adjustment" dropdown to add Exposure
- User had to click "Add" button to add Exposure  
- User had to repeat for Contrast
- Adjustments could be in any order
- User could remove adjustments

### After
- **Always-present Exposure slider** at the top of the right panel
- **Always-present Contrast slider** below Exposure
- Fixed application order: Exposure → Contrast
- Simpler, more intuitive interface
- No clutter from add/remove buttons

## Benefits

1. **Simpler UX** — Photographers expect basic exposure and contrast controls to always be there
2. **Predictable Behavior** — Adjustments always apply in the same order
3. **Faster Workflow** — No need to navigate dropdowns; just drag sliders
4. **Cleaner UI** — Removes the "Add Adjustment" complexity

## Technical Implementation

### StackPanel Changes
- Removed dropdown UI for adding adjustments
- Simplified to two fixed control widgets
- `_ensure_adjustments()` method maintains exactly 2 adjustments in stack
- Adjustment order is hard-coded: Exposure (index 0), Contrast (index 1)

### Model Impact
- ImageModel layer unchanged (still supports arbitrary stacks)
- StackPanel layer enforces the two-adjustment constraint
- Adjustments are created on demand if missing
- Undo/Redo still works with the fixed structure

## Application Order

```
Original Image (linear float32)
       ↓
    [Exposure] × 2^exposure  (brightness control)
       ↓
    [Contrast] using standard formula (tonal separation)
       ↓
   Rendered Image (linear float32)
       ↓
   Gamma Correction (display)
       ↓
   Canvas Display (sRGB uint8)
```

## Testing

Added 4 regression tests in `tests/test_stack_panel_ui.py`:
- `test_two_adjustment_order` — Verifies exposure before contrast
- `test_adjustment_application_order` — Tests both effects are applied
- `test_preserves_existing_parameters` — Existing values aren't lost
- `test_fixed_adjustment_indices` — Always indices 0 and 1

All 93 tests pass (including 6 canvas color tests + 4 stack panel tests).
