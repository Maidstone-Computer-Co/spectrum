# SpectrumEditor TODO

Active backlog, ordered by priority. Sizes are rough implementation estimates:
`S` = half day or less, `M` = 1-2 days, `L` = several days, `XL` = substantial feature area.

## P0 - Fix Before Expanding

- [ ] **Verify thumbnail and edit-view orientation on a real mixed folder**  
  Size: `S`  
  Confirm EXIF orientation is consistent across gallery, filmstrip, edit canvas, and exported JPEGs. Include portrait, landscape, and rotated phone photos.

- [ ] **Profile folder selection with large folders**  
  Size: `M`  
  Measure load behavior with 100, 500, and 1,000 images. Identify remaining synchronous work on folder selection, thumbnail generation, DB lookup, and UI repaint.

- [x] **Make thumbnail generation cancellable per folder/filter change**  
  Size: `M`  
  If the user switches folders while thumbnails are still loading, stop the old queue immediately and avoid applying stale thumbnails to the new view.

- [x] **Add UI regression coverage for filmstrip keyboard navigation**  
  Size: `S`  
  Test that arrow-key movement in the filmstrip loads the highlighted image in edit mode, not just changes selection.

## P1 - Core Organise Workflow

- [x] **Show pick/rating badges on gallery and filmstrip thumbnails**  
  Size: `M`  
  Display picked/dismissed state and 1-5 star rating directly on thumbnails so organise mode is scannable.

- [x] **Persist and restore selected mode, folder, collection, and filmstrip position**  
  Size: `M`  
  Reopen the app into the same workflow context, not just the last project/image.

- [x] **Keyboard shortcuts for culling and rating**  
  Size: `S`  
  Add shortcuts for next/previous, pick, dismiss, clear, and 0-5 ratings. Keep focus behavior predictable between gallery, filmstrip, and edit canvas.

- [x] **Clarify pick/dismiss semantics**  
  Size: `S`  
  Decide whether dismiss means hidden from default folder views, only marked rejected, or excluded from export/collections. Update labels if needed.

- [x] **Replace collection list with metadata filters**  
  Size: `M`  
  Select one or more folders, then filter by rating, pick/reject state, and edit state.

## P1 - Performance and Reliability

- [ ] **Use background thumbnail workers**  
  Size: `L`  
  Move image decoding/scaling off the UI thread using Qt worker threads/signals. Keep the current progressive display behavior.

- [ ] **Disk thumbnail cache**  
  Size: `L`  
  Store generated thumbnails keyed by path, mtime, size, and requested thumbnail dimensions. Avoid regenerating thumbnails every app launch.

- [x] **Avoid reloading full edit model when only metadata filters change**  
  Size: `M`  
  Ensure pick/rating changes never trigger image decode/render unless the active filter membership changes.

- [x] **Add lightweight error states for unreadable images**  
  Size: `S`  
  Show broken/unsupported thumbnails without blocking the folder load.

## P2 - Filters

- [ ] **Custom saved filters**  
  Size: `L`  
  Let users create named filters with rules such as minimum stars, pick state, folder scope, and edited/unmodified state.

- [x] **Folder-scoped metadata filters**  
  Size: `M`  
  Support quick views like `3+ stars in selected folder`, `picked in selected folder`, and `unreviewed in selected folder`.

- [x] **Filter result counts**  
  Size: `S`  
  Show visible/total counts for the selected folders and active filters.

- [ ] **Saved filter schema migration story**  
  Size: `M`  
  Add a small migration mechanism before saved filter rules land in `.spectrum` databases.

## P2 - Edit Mode Polish

- [x] **Remember edit panel splitter width**  
  Size: `S`  
  Persist the user-adjusted tools panel width instead of only applying the default at first entry.

- [x] **Better edit-mode empty state**  
  Size: `S`  
  When no image is selected, show a clear edit empty state that points users back to organise mode or the filmstrip.

- [ ] **Preload next/previous edit image metadata**  
  Size: `M`  
  Make next/previous feel instant by warming DB records and optionally image dimensions for adjacent filmstrip items.

- [ ] **Warn or preserve unsaved export state**  
  Size: `M`  
  Clarify the difference between auto-saved non-destructive edits and explicit exported JPEGs.

## P3 - Library Management

- [x] **Use one global library database with changeable root folder**  
  Size: `M`  
  Store metadata in the global SQLite library and use File > Change Root Folder to choose browsing scope.

- [x] **Import/index library folders without opening every image**  
  Size: `M`  
  Add images to the library from folder scans so filters can include files before they have been opened in edit mode.

- [ ] **Recursive folder gallery option**  
  Size: `M`  
  Let users choose direct-folder-only versus recursive folder views.

- [ ] **Rename/move/missing file handling**  
  Size: `L`  
  Detect moved or missing images and provide a relink workflow.

- [ ] **Batch metadata operations**  
  Size: `L`  
  Apply pick/dismiss/rating to multiple selected thumbnails.

## P3 - Testing and Tooling

- [x] **Add screenshot/manual QA checklist for organise/edit modes**  
  Size: `S`  
  Cover mode switching, large folders, keyboard navigation, collections, rotated images, and rating/pick updates.

- [x] **Resolve existing full-repo ruff issue in crop control**  
  Size: `S`  
  Clean up the duplicate local import in `spectrum/ui/controls/crop_ctrl.py` so full-repo lint is green.

- [x] **Add performance fixtures**  
  Size: `M`  
  Generate synthetic image folders of different sizes/orientations for repeatable local performance checks.

## Done Recently

- [x] Organise/Edit mode split with shared filmstrip
- [x] Folder tree plus gallery view in organise mode
- [x] Filmstrip visible in both modes
- [x] Pick/dismiss and 0-5 star metadata persisted in SQLite
- [x] Folder-scoped metadata filters in the left panel
- [x] Progressive thumbnail loading with fixed-size custom painting
- [x] EXIF orientation applied consistently in edit image loading
