# SpectrumEditor QA Checklist

Use this checklist before larger UI releases or when changing organise/edit navigation.

## Organise And Edit

- Open a project and switch between Organise and Edit.
- Select photos from the gallery and filmstrip.
- Use Previous/Next buttons and Left/Right arrow shortcuts.
- Verify the highlighted filmstrip photo is the image shown in edit mode.
- Change pick/reject/clear status with buttons and `P`, `X`, `U`.
- Change ratings with `0` through `5`.
- Confirm badges update on gallery and filmstrip thumbnails without reloading the edit canvas.

## Filters

- Select one folder and multiple folders in the folder tree.
- Check Any rating, Unrated, 1+ through 5 stars, Picked, Rejected, Unreviewed, Edited, and Unedited filters.
- Confirm visible/total counts update after folder selection and pick/rating/edit changes.
- Confirm rejected photos remain visible in unfiltered folder views and only disappear when excluded by an active filter.

## Rotated Images

- Test a mixed folder containing landscape, portrait, and rotated phone JPEGs.
- Confirm orientation matches in gallery thumbnails, filmstrip thumbnails, edit canvas, and exported JPEGs.
- Include at least one EXIF orientation 6 and one EXIF orientation 8 image.

## Large Folders

- Generate repeatable folders with `python tests/performance_fixtures.py /tmp/spectrum-fixtures`.
- Open folders with 100, 500, and 1,000 images.
- Record time to first paint, time to full thumbnail population, UI responsiveness during thumbnail loading, and memory growth.
- Switch folders while thumbnails are still loading and confirm stale thumbnails do not appear in the new folder.
