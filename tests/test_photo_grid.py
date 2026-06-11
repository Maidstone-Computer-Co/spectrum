"""Regression tests for thumbnail grid and filmstrip behavior."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from PySide6.QtCore import QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QListWidget

from spectrum.ui.photo_grid import PICK_STATUS_ROLE, RATING_ROLE, PhotoGrid


@pytest.fixture(scope="session")
def app():
    """Create a QApplication for widget tests."""
    return QApplication.instance() or QApplication([])


def test_keyboard_navigation_emits_highlighted_photo(app):
    """Arrow-key movement should load the newly highlighted filmstrip image."""
    grid = PhotoGrid(
        icon_size=QSize(32, 24),
        cell_size=QSize(48, 48),
        flow=QListWidget.LeftToRight,
    )
    first = Path("/tmp/one.jpg")
    second = Path("/tmp/two.jpg")
    selected: list[Path] = []
    grid.photo_selected.connect(selected.append)

    grid.set_paths([first, second])
    grid.setCurrentRow(0)
    grid.show()
    grid.setFocus()

    QTest.keyClick(grid, Qt.Key_Right)

    assert selected == [second.resolve()]


def test_metadata_is_applied_to_existing_items(app):
    """Thumbnail badges use the latest culling and rating metadata."""
    grid = PhotoGrid(
        icon_size=QSize(32, 24),
        cell_size=QSize(48, 48),
        flow=QListWidget.LeftToRight,
    )
    path = Path("/tmp/picked.jpg")

    grid.set_paths([path])
    grid.set_metadata({path: ("picked", 4)})

    item = grid.item(0)
    assert item.data(PICK_STATUS_ROLE) == "picked"
    assert item.data(RATING_ROLE) == 4


def test_rendered_thumbnail_updates_existing_item(app):
    """Edited previews should replace the visible file thumbnail."""
    grid = PhotoGrid(
        icon_size=QSize(32, 24),
        cell_size=QSize(48, 48),
        flow=QListWidget.LeftToRight,
    )
    path = Path("/tmp/edited.jpg")
    rendered = np.zeros((8, 8, 3), dtype=np.float32)
    rendered[:, :, 0] = 1.0

    grid.set_paths([path])
    before = grid.item(0).icon().cacheKey()
    grid.set_rendered_thumbnail(path, rendered)

    assert grid.item(0).icon().cacheKey() != before


def test_file_thumbnail_cache_reuses_unchanged_file(app, tmp_path):
    """Returning to a folder should reuse thumbnails for unchanged files."""
    path = tmp_path / "photo.jpg"
    Image.new("RGB", (12, 12), (255, 0, 0)).save(path)
    grid = PhotoGrid(
        icon_size=QSize(32, 24),
        cell_size=QSize(48, 48),
        flow=QListWidget.LeftToRight,
    )

    first_icon, first_error = grid._icon_for_path(path)
    second_icon, second_error = grid._icon_for_path(path)

    assert not first_error
    assert not second_error
    assert second_icon.cacheKey() == first_icon.cacheKey()


def test_file_thumbnail_cache_invalidates_changed_file(app, tmp_path):
    """File signature changes should force thumbnail regeneration."""
    path = tmp_path / "photo.jpg"
    Image.new("RGB", (12, 12), (255, 0, 0)).save(path)
    grid = PhotoGrid(
        icon_size=QSize(32, 24),
        cell_size=QSize(48, 48),
        flow=QListWidget.LeftToRight,
    )

    first_icon, _ = grid._icon_for_path(path)
    Image.new("RGB", (20, 20), (0, 255, 0)).save(path)
    second_icon, second_error = grid._icon_for_path(path)

    assert not second_error
    assert second_icon.cacheKey() != first_icon.cacheKey()
