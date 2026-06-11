"""Tests for folder scope and metadata filter controls."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from spectrum.ui.file_browser import FileBrowser


@pytest.fixture(scope="session")
def app():
    """Create a QApplication for widget tests."""
    return QApplication.instance() or QApplication([])


def test_selected_folder_image_paths_include_multiple_selected_folder_trees(app, tmp_path):
    """Multi-selected folders should form a combined recursive scope."""
    folder_a = tmp_path / "a"
    folder_b = tmp_path / "b"
    nested = folder_a / "nested"
    folder_a.mkdir()
    folder_b.mkdir()
    nested.mkdir()
    first = folder_a / "one.jpg"
    nested_photo = nested / "nested.jpg"
    second = folder_b / "two.jpg"
    ignored = folder_b / "notes.txt"
    first.write_bytes(b"")
    nested_photo.write_bytes(b"")
    second.write_bytes(b"")
    ignored.write_text("not an image")

    browser = FileBrowser()
    browser.load_folder(tmp_path)
    browser.select_folders([folder_a, folder_b])

    assert {path.resolve() for path in browser.selected_folder_image_paths()} == {
        first.resolve(),
        nested_photo.resolve(),
        second.resolve(),
    }


def test_loaded_root_folder_is_selectable_tree_item(app, tmp_path):
    """The loaded root should appear in the tree and act as the default scope."""
    photo = tmp_path / "root.jpg"
    nested_folder = tmp_path / "nested"
    nested_folder.mkdir()
    nested_photo = nested_folder / "nested.jpg"
    photo.write_bytes(b"")
    nested_photo.write_bytes(b"")

    browser = FileBrowser()
    browser.load_folder(tmp_path)

    root_item = browser.tree.topLevelItem(0)
    assert root_item is not None
    assert root_item.text(0) == f"{tmp_path.name} (2)"
    assert root_item.data(0, FileBrowser.FOLDER_COUNT_ROLE) == 2
    assert root_item.isSelected()
    assert browser.selected_folders() == [tmp_path]
    assert {path.resolve() for path in browser.selected_folder_image_paths()} == {
        nested_photo.resolve(),
        photo.resolve(),
    }


def test_empty_folders_are_greyed_out_and_not_selectable(app, tmp_path):
    """Folders with no images in their subtree should be disabled."""
    empty_folder = tmp_path / "empty"
    populated_folder = tmp_path / "populated"
    empty_folder.mkdir()
    populated_folder.mkdir()
    (populated_folder / "photo.jpg").write_bytes(b"")

    browser = FileBrowser()
    browser.load_folder(tmp_path)

    root_item = browser.tree.topLevelItem(0)
    assert root_item is not None
    empty_item = root_item.child(0)
    populated_item = root_item.child(1)

    assert empty_item.text(0) == "empty (0)"
    assert empty_item.data(0, FileBrowser.FOLDER_COUNT_ROLE) == 0
    assert not (empty_item.flags() & Qt.ItemIsEnabled)
    assert not (empty_item.flags() & Qt.ItemIsSelectable)
    assert populated_item.text(0) == "populated (1)"
    assert populated_item.flags() & Qt.ItemIsEnabled
    assert populated_item.flags() & Qt.ItemIsSelectable


def test_filter_state_round_trips(app):
    """Metadata filter controls should restore from a saved state."""
    browser = FileBrowser()

    browser.set_filter_state({"min_rating": 3, "pick_status": "picked", "edited": True})

    assert browser.filter_state() == {
        "min_rating": 3,
        "pick_status": "picked",
        "edited": True,
    }
