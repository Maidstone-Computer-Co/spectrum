"""Tests for SQLite project database layer."""

import json
import tempfile
from pathlib import Path

import pytest

from spectrum.db.project_db import ProjectDB


@pytest.fixture
def temp_dir():
    """Create temporary directory for test projects."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def reset_singleton():
    """Reset ProjectDB singleton before each test."""
    ProjectDB._instance = None
    yield
    ProjectDB._instance = None


class TestProjectDB:
    """ProjectDB singleton tests."""

    def test_singleton(self, reset_singleton):
        """ProjectDB should be a singleton."""
        db1 = ProjectDB()
        db2 = ProjectDB()
        assert db1 is db2

    def test_create_project(self, temp_dir, reset_singleton):
        """Create new project in folder."""
        db = ProjectDB()
        project = db.create(temp_dir, name="Test Project")

        assert project.id == 1
        assert project.name == "Test Project"
        assert project.folder_path == str(Path(temp_dir).resolve())

        # Verify .spectrum file exists
        spectrum_file = Path(temp_dir) / ".spectrum"
        assert spectrum_file.exists()

    def test_create_project_default_name(self, temp_dir, reset_singleton):
        """Create project with auto-generated name from folder."""
        db = ProjectDB()
        project = db.create(temp_dir)

        assert project.name == Path(temp_dir).name

    def test_create_project_already_exists(self, temp_dir, reset_singleton):
        """Creating project in folder with existing .spectrum should fail."""
        db = ProjectDB()
        db.create(temp_dir, name="First")

        with pytest.raises(FileExistsError):
            db.create(temp_dir, name="Second")

    def test_open_project(self, temp_dir, reset_singleton):
        """Open existing project database."""
        # Create
        db = ProjectDB()
        project1 = db.create(temp_dir, name="Original Name")
        spectrum_file = Path(temp_dir) / ".spectrum"
        db.close()

        # Reset singleton and open
        ProjectDB._instance = None
        db = ProjectDB()
        project2 = db.open(str(spectrum_file))

        assert project2.id == project1.id
        assert project2.name == "Original Name"

    def test_open_library_creates_global_library(self, temp_dir, reset_singleton):
        """Open global library creates a reusable single library row."""
        library_path = Path(temp_dir) / "library.sqlite"
        db = ProjectDB()

        library = db.open_library(str(library_path))

        assert library_path.exists()
        assert library.name == "Library"
        assert library.folder_path == ""

        db.close()
        ProjectDB._instance = None
        db = ProjectDB()
        reopened = db.open_library(str(library_path))

        assert reopened.id == library.id
        assert reopened.name == "Library"

    def test_open_nonexistent_project(self, reset_singleton):
        """Opening nonexistent database should fail."""
        db = ProjectDB()
        with pytest.raises(FileNotFoundError):
            db.open("/nonexistent/.spectrum")

    def test_add_image(self, temp_dir, reset_singleton):
        """Add image to project."""
        db = ProjectDB()
        project = db.create(temp_dir)

        image = db.add_image(
            project.id,
            "/path/to/image.jpg",
            exif_data=json.dumps({"orientation": 1}),
        )

        assert image.id == 1
        assert image.project_id == project.id
        assert image.file_path == "/path/to/image.jpg"
        assert image.exif_data == json.dumps({"orientation": 1})
        assert image.current_stack_version == 0

    def test_add_image_duplicate_returns_existing(self, temp_dir, reset_singleton):
        """Adding same image twice returns the existing record."""
        db = ProjectDB()
        project = db.create(temp_dir)

        image1 = db.add_image(project.id, "/path/to/image.jpg")
        image2 = db.add_image(project.id, "/path/to/image.jpg")

        assert image1.id == image2.id

    def test_get_image(self, temp_dir, reset_singleton):
        """Load image record by ID."""
        db = ProjectDB()
        project = db.create(temp_dir)
        added = db.add_image(project.id, "/path/to/image.jpg")

        loaded = db.get_image(added.id)

        assert loaded.id == added.id
        assert loaded.file_path == "/path/to/image.jpg"

    def test_get_image_not_found(self, temp_dir, reset_singleton):
        """Getting nonexistent image should fail."""
        db = ProjectDB()
        db.create(temp_dir)

        with pytest.raises(ValueError):
            db.get_image(9999)

    def test_save_adjustments(self, temp_dir, reset_singleton):
        """Save adjustment stack version for image."""
        db = ProjectDB()
        project = db.create(temp_dir)
        image = db.add_image(project.id, "/path/to/image.jpg")

        # Save v1 with two adjustments
        adjustments = [
            {"type": "ExposureAdjustment", "params": {"exposure": 0.5}},
            {"type": "ContrastAdjustment", "params": {"contrast": 10}},
        ]
        image.save_adjustments(adjustments, new_version=1)

        assert image.current_stack_version == 1

        # Load back and verify
        loaded_adjs = image.load_adjustments()
        assert len(loaded_adjs) == 2
        assert loaded_adjs[0]["type"] == "ExposureAdjustment"
        assert loaded_adjs[0]["params"]["exposure"] == 0.5
        assert loaded_adjs[1]["type"] == "ContrastAdjustment"

    def test_load_adjustments_empty(self, temp_dir, reset_singleton):
        """Load adjustments for image with no edits."""
        db = ProjectDB()
        project = db.create(temp_dir)
        image = db.add_image(project.id, "/path/to/image.jpg")

        adjustments = image.load_adjustments()
        assert adjustments == []

    def test_get_adjustment_history(self, temp_dir, reset_singleton):
        """Get list of available versions for image."""
        db = ProjectDB()
        project = db.create(temp_dir)
        image = db.add_image(project.id, "/path/to/image.jpg")

        # Create v1 and v2
        adjs_v1 = [{"type": "ExposureAdjustment", "params": {"exposure": 0.5}}]
        image.save_adjustments(adjs_v1, new_version=1)

        adjs_v2 = [
            {"type": "ExposureAdjustment", "params": {"exposure": 0.5}},
            {"type": "ContrastAdjustment", "params": {"contrast": 10}},
        ]
        image.save_adjustments(adjs_v2, new_version=2)

        history = image.get_adjustment_history()
        assert history == [1, 2]

    def test_get_project_images(self, temp_dir, reset_singleton):
        """Get all images in project."""
        db = ProjectDB()
        project = db.create(temp_dir)

        db.add_image(project.id, "/path/to/image1.jpg")
        db.add_image(project.id, "/path/to/image2.jpg")

        images = db.get_project_images(project.id)
        assert len(images) == 2
        assert images[0].file_path == "/path/to/image1.jpg"
        assert images[1].file_path == "/path/to/image2.jpg"

    def test_image_library_metadata_defaults(self, temp_dir, reset_singleton):
        """New images default to unreviewed with no star rating."""
        db = ProjectDB()
        project = db.create(temp_dir)

        image = db.add_image(project.id, "/path/to/image.jpg")

        assert image.pick_status == "unreviewed"
        assert image.rating == 0

    def test_save_image_library_metadata(self, temp_dir, reset_singleton):
        """Pick status and star rating persist on image records."""
        db = ProjectDB()
        project = db.create(temp_dir)
        image = db.add_image(project.id, "/path/to/image.jpg")

        image.set_library_metadata(pick_status="picked", rating=4)
        loaded = db.get_image(image.id)

        assert loaded.pick_status == "picked"
        assert loaded.rating == 4

    def test_find_images_by_library_metadata(self, temp_dir, reset_singleton):
        """Find images by status, stars, and folder filters."""
        db = ProjectDB()
        project = db.create(temp_dir)
        first = db.add_image(project.id, str(Path(temp_dir) / "folder-a" / "one.jpg"))
        second = db.add_image(project.id, str(Path(temp_dir) / "folder-b" / "two.jpg"))
        third = db.add_image(project.id, str(Path(temp_dir) / "folder-a" / "three.jpg"))

        first.set_library_metadata(pick_status="picked", rating=5)
        second.set_library_metadata(pick_status="dismissed", rating=2)
        third.set_library_metadata(pick_status="picked", rating=3)

        picked = db.find_images(project.id, pick_status="picked")
        high_rated = db.find_images(project.id, min_rating=3)
        folder_high_rated = db.find_images(
            project.id,
            min_rating=3,
            folder_path=str(Path(temp_dir) / "folder-a"),
        )

        assert {image.id for image in picked} == {first.id, third.id}
        assert {image.id for image in high_rated} == {first.id, third.id}
        assert {image.id for image in folder_high_rated} == {first.id, third.id}

    def test_find_and_count_images_by_exact_rating_and_edited_state(
        self, temp_dir, reset_singleton
    ):
        """Find and count filters for unrated and recently edited photos."""
        db = ProjectDB()
        project = db.create(temp_dir)
        unrated = db.add_image(project.id, str(Path(temp_dir) / "unrated.jpg"))
        edited = db.add_image(project.id, str(Path(temp_dir) / "edited.jpg"))
        rated = db.add_image(project.id, str(Path(temp_dir) / "rated.jpg"))

        edited.save_adjustments(
            [{"type": "ExposureAdjustment", "params": {"exposure": 0.5}}],
            new_version=1,
        )
        rated.set_library_metadata(rating=4)

        assert {image.id for image in db.find_images(project.id, exact_rating=0)} == {
            unrated.id,
            edited.id,
        }
        assert [image.id for image in db.find_images(project.id, edited=True)] == [edited.id]
        assert db.count_images(project.id, exact_rating=0) == 2
        assert db.count_images(project.id, edited=True) == 1

    def test_persistence_across_reopens(self, temp_dir, reset_singleton):
        """Data persists across close/reopen."""
        # Create and add image
        db = ProjectDB()
        project = db.create(temp_dir)
        image = db.add_image(project.id, "/path/to/image.jpg")
        image.save_adjustments(
            [{"type": "ExposureAdjustment", "params": {"exposure": 0.5}}],
            new_version=1,
        )
        spectrum_file = Path(temp_dir) / ".spectrum"
        db.close()

        # Reopen and verify
        ProjectDB._instance = None
        db = ProjectDB()
        project2 = db.open(str(spectrum_file))
        images = db.get_project_images(project2.id)

        assert len(images) == 1
        assert images[0].file_path == "/path/to/image.jpg"
        assert images[0].current_stack_version == 1

        loaded_adjs = images[0].load_adjustments()
        assert len(loaded_adjs) == 1
        assert loaded_adjs[0]["params"]["exposure"] == 0.5

    def test_wal_mode_enabled(self, temp_dir, reset_singleton):
        """SQLite should use WAL mode for reliability."""
        db = ProjectDB()
        db.create(temp_dir)

        if db.conn:
            cursor = db.conn.cursor()
            cursor.execute("PRAGMA journal_mode")
            result = cursor.fetchone()[0].upper()
            assert result == "WAL", f"Expected WAL mode, got {result}"

    def test_foreign_keys_enabled(self, temp_dir, reset_singleton):
        """SQLite should enforce foreign key constraints."""
        db = ProjectDB()
        db.create(temp_dir)

        if db.conn:
            cursor = db.conn.cursor()
            cursor.execute("PRAGMA foreign_keys")
            result = cursor.fetchone()[0]
            assert result == 1, "Foreign keys should be enabled"

    def test_path_normalization_on_open(self, temp_dir, reset_singleton):
        """Opening with relative path should resolve to absolute."""
        db = ProjectDB()
        db.create(temp_dir)
        spectrum_file = Path(temp_dir) / ".spectrum"
        db.close()

        # Reset and open with string path (should be resolved)
        ProjectDB._instance = None
        db = ProjectDB()
        project2 = db.open(str(spectrum_file))

        # folder_path should be absolute and resolved
        assert Path(project2.folder_path).is_absolute()
        assert project2.folder_path == str(Path(temp_dir).resolve())
