"""Tests for ImageModel."""

import tempfile
from pathlib import Path

import numpy as np
import pytest

from spectrum.db.project_db import ProjectDB
from spectrum.model.image_model import ImageModel
from spectrum.model.adjustments.exposure import ExposureAdjustment
from spectrum.model.adjustments.contrast import ContrastAdjustment
from spectrum.model.adjustments.tilt import TiltAdjustment


@pytest.fixture
def simple_image():
    """Create a simple 2×2 test image (linear, float32)."""
    return np.array(
        [
            [[0.2, 0.4, 0.6], [0.4, 0.5, 0.6]],
            [[0.3, 0.5, 0.7], [0.5, 0.5, 0.5]],
        ],
        dtype=np.float32,
    )


@pytest.fixture
def reset_singleton():
    """Reset ProjectDB singleton before/after tests."""
    ProjectDB._instance = None
    yield
    ProjectDB._instance = None


@pytest.fixture
def temp_project(simple_image, reset_singleton):
    """Create a temporary project with an image record."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ProjectDB()
        project = db.create(tmpdir, name="Test Project")
        image_record = db.add_image(project.id, "/fake/image.jpg")
        yield image_record, db
        db.close()


class TestImageModelInit:
    """Test ImageModel initialization."""

    def test_init_valid(self, simple_image):
        """Valid image should initialize without error."""
        model = ImageModel(simple_image)
        assert model.original is simple_image
        assert model.stack == []
        assert model.rendered is None

    def test_init_wrong_dtype(self):
        """Wrong dtype should raise ValueError."""
        img = np.array([[[100, 150, 200]]], dtype=np.uint8)
        with pytest.raises(ValueError, match="float32"):
            ImageModel(img)

    def test_init_wrong_shape(self):
        """Wrong shape should raise ValueError."""
        img = np.array([[[0.5, 0.5]]], dtype=np.float32)  # (1, 1, 2) not (1, 1, 3)
        with pytest.raises(ValueError, match="H, W, 3"):
            ImageModel(img)


class TestRender:
    """Test rendering pipeline."""

    def test_render_empty_stack(self, simple_image):
        """Render with empty stack should return copy of original."""
        model = ImageModel(simple_image)
        result = model.render()
        assert np.array_equal(result, simple_image)
        # Should be a copy
        assert result is not simple_image

    def test_render_caches_result(self, simple_image):
        """render() should cache result in .rendered."""
        model = ImageModel(simple_image)
        result = model.render()
        assert model.rendered is result

    def test_render_idempotent(self, simple_image):
        """Calling render() twice should give same result."""
        model = ImageModel(simple_image)
        r1 = model.render()
        r2 = model.render()
        assert np.array_equal(r1, r2)


class TestPush:
    """Test push: adding adjustments."""

    def test_push_single(self, simple_image):
        """Push one adjustment."""
        model = ImageModel(simple_image)
        adj = ExposureAdjustment(exposure=1.0)
        model.push(adj)

        assert len(model.stack) == 1
        assert model.stack[0] is adj
        assert model.rendered is not None

    def test_push_multiple(self, simple_image):
        """Push multiple adjustments in order."""
        model = ImageModel(simple_image)
        adj1 = ExposureAdjustment(exposure=0.5)
        adj2 = ContrastAdjustment(contrast=25.0)

        model.push(adj1)
        assert len(model.stack) == 1

        model.push(adj2)
        assert len(model.stack) == 2
        assert model.stack[0] is adj1
        assert model.stack[1] is adj2

    def test_push_without_db_no_version_increment(self, simple_image):
        """Push without ImageRecord doesn't increment version."""
        model = ImageModel(simple_image)
        assert model._current_version == 0

        model.push(ExposureAdjustment(exposure=0.5))
        assert model._current_version == 0

        model.push(ContrastAdjustment(contrast=25.0))
        assert model._current_version == 0

    def test_push_with_db_increments_version(self, simple_image, temp_project):
        """Push with ImageRecord should increment version and persist."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)
        assert model._current_version == 0

        model.push(ExposureAdjustment(exposure=0.5))
        assert model._current_version == 1

        model.push(ContrastAdjustment(contrast=25.0))
        assert model._current_version == 2

        # Verify persisted
        assert image_record.current_stack_version == 2
        history = image_record.get_adjustment_history()
        assert history == [1, 2]


class TestRemove:
    """Test remove: deleting adjustments."""

    def test_remove_single(self, simple_image):
        """Remove a single adjustment."""
        model = ImageModel(simple_image)
        model.push(ExposureAdjustment(exposure=1.0))

        assert len(model.stack) == 1
        model.remove(0)
        assert len(model.stack) == 0

    def test_remove_from_middle(self, simple_image):
        """Remove adjustment from middle of stack."""
        model = ImageModel(simple_image)
        adj1 = ExposureAdjustment(exposure=0.5)
        adj2 = ContrastAdjustment(contrast=25.0)
        adj3 = ExposureAdjustment(exposure=1.0)

        model.push(adj1)
        model.push(adj2)
        model.push(adj3)

        model.remove(1)

        assert len(model.stack) == 2
        assert model.stack[0] is adj1
        assert model.stack[1] is adj3

    def test_remove_out_of_range(self, simple_image):
        """Remove with invalid index should raise IndexError."""
        model = ImageModel(simple_image)
        model.push(ExposureAdjustment(exposure=1.0))

        with pytest.raises(IndexError):
            model.remove(5)


class TestUpdate:
    """Test update: changing adjustment parameters."""

    def test_update_single_param(self, simple_image):
        """Update a single parameter."""
        model = ImageModel(simple_image)
        adj = ExposureAdjustment(exposure=0.0)
        model.push(adj)

        r1 = model.rendered.copy()

        model.update(0, {"exposure": 1.0})
        r2 = model.rendered

        # Results should differ
        assert not np.array_equal(r1, r2)
        # Parameter should be updated
        assert model.stack[0].params["exposure"] == 1.0

    def test_update_multiple_params(self, simple_image):
        """Update multiple parameters at once."""
        model = ImageModel(simple_image)
        adj = ContrastAdjustment(contrast=0.0)
        model.push(adj)

        model.update(0, {"contrast": 50.0})
        assert model.stack[0].params["contrast"] == 50.0

    def test_update_out_of_range(self, simple_image):
        """Update with invalid index should raise IndexError."""
        model = ImageModel(simple_image)
        adj = ExposureAdjustment(exposure=1.0)
        model.push(adj)

        with pytest.raises(IndexError):
            model.update(5, {"exposure": 2.0})


class TestUndo:
    """Test undo/redo with database-backed history."""

    def test_undo_without_db_fails(self, simple_image):
        """Undo without ImageRecord should return False."""
        model = ImageModel(simple_image)
        model.push(ExposureAdjustment(exposure=1.0))

        result = model.undo()
        assert result is False

    def test_undo_with_db_single_push(self, simple_image, temp_project):
        """Undo should revert a push when DB is available."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        adj = ExposureAdjustment(exposure=1.0)
        model.push(adj)
        assert len(model.stack) == 1
        assert model._current_version == 1

        result = model.undo()
        assert result is True
        assert len(model.stack) == 0
        assert model._current_version == 0

    def test_undo_multiple_with_db(self, simple_image, temp_project):
        """Undo multiple operations."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        model.push(ExposureAdjustment(exposure=0.5))
        model.push(ContrastAdjustment(contrast=25.0))
        assert len(model.stack) == 2
        assert model._current_version == 2

        model.undo()
        assert len(model.stack) == 1
        assert model._current_version == 1

        model.undo()
        assert len(model.stack) == 0
        assert model._current_version == 0

    def test_undo_update_with_db(self, simple_image, temp_project):
        """Undo should revert an update."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        adj = ExposureAdjustment(exposure=0.0)
        model.push(adj)
        r1 = model.rendered.copy()

        model.update(0, {"exposure": 2.0})
        r2 = model.rendered.copy()
        assert not np.array_equal(r1, r2)

        model.undo()
        r3 = model.rendered
        assert np.array_equal(r1, r3)

    def test_undo_empty_history_with_db(self, simple_image, temp_project):
        """Undo with empty history should return False."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        result = model.undo()
        assert result is False


class TestRedo:
    """Test redo with database-backed history."""

    def test_redo_without_db_fails(self, simple_image):
        """Redo without ImageRecord should return False."""
        model = ImageModel(simple_image)
        result = model.redo()
        assert result is False

    def test_redo_after_undo(self, simple_image, temp_project):
        """Redo should restore a state after undo."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        model.push(ExposureAdjustment(exposure=1.0))
        r_bright = model.rendered.copy()

        model.undo()
        assert len(model.stack) == 0

        result = model.redo()
        assert result is True
        assert len(model.stack) == 1
        assert np.array_equal(model.rendered, r_bright)

    def test_redo_multiple(self, simple_image, temp_project):
        """Redo multiple times."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        model.push(ExposureAdjustment(exposure=0.5))
        model.push(ContrastAdjustment(contrast=25.0))
        assert model._current_version == 2

        model.undo()
        model.undo()
        assert model._current_version == 0

        model.redo()
        assert model._current_version == 1

        model.redo()
        assert model._current_version == 2

    def test_redo_at_latest_fails(self, simple_image, temp_project):
        """Redo when already at latest version should return False."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        model.push(ExposureAdjustment(exposure=1.0))
        result = model.redo()
        assert result is False


class TestSerialization:
    """Test to_dict/from_dict for project save."""

    def test_to_dict_empty_stack(self, simple_image):
        """to_dict with empty stack."""
        model = ImageModel(simple_image)
        data = model.to_dict()

        assert "original_shape" in data
        assert data["original_shape"] == (2, 2, 3)
        assert data["stack"] == []

    def test_to_dict_with_stack(self, simple_image):
        """to_dict with adjustments in stack."""
        model = ImageModel(simple_image)
        model.push(ExposureAdjustment(exposure=0.5))
        model.push(ContrastAdjustment(contrast=25.0))

        data = model.to_dict()
        assert len(data["stack"]) == 2
        assert data["stack"][0]["type"] == "ExposureAdjustment"
        assert data["stack"][1]["type"] == "ContrastAdjustment"

    def test_from_dict_empty(self, simple_image):
        """from_dict with empty stack."""
        data = {
            "original_shape": (2, 2, 3),
            "stack": [],
        }

        model = ImageModel.from_dict(data, simple_image)
        assert len(model.stack) == 0
        assert model.rendered is not None

    def test_from_dict_with_stack(self, simple_image):
        """from_dict restores stack."""
        data = {
            "original_shape": (2, 2, 3),
            "stack": [
                {"type": "TiltAdjustment", "params": {"angle": 1.25}},
                {"type": "ExposureAdjustment", "params": {"exposure": 0.5}},
                {"type": "ContrastAdjustment", "params": {"contrast": 25.0}},
            ],
        }

        model = ImageModel.from_dict(data, simple_image)
        assert len(model.stack) == 3
        assert isinstance(model.stack[0], TiltAdjustment)
        assert model.stack[0].params["angle"] == 1.25
        assert isinstance(model.stack[1], ExposureAdjustment)
        assert model.stack[1].params["exposure"] == 0.5

    def test_round_trip(self, simple_image):
        """Serialize and deserialize should preserve state."""
        model1 = ImageModel(simple_image)
        model1.push(ExposureAdjustment(exposure=1.0))
        model1.push(ContrastAdjustment(contrast=50.0))
        r1 = model1.rendered.copy()

        # Serialize
        data = model1.to_dict()

        # Deserialize
        model2 = ImageModel.from_dict(data, simple_image)

        # Should match
        assert len(model2.stack) == 2
        assert np.array_equal(model2.rendered, r1)


class TestWorkflow:
    """Integration tests for typical workflows."""

    def test_load_adjust_undo_with_db(self, simple_image, temp_project):
        """Typical workflow: load, adjust, undo (DB-backed)."""
        image_record, db = temp_project
        model = ImageModel(simple_image, image_record=image_record)

        # Add exposure
        model.push(ExposureAdjustment(exposure=1.0))
        r_bright = model.rendered.copy()

        # Add contrast
        model.push(ContrastAdjustment(contrast=50.0))
        model.rendered.copy()

        # Undo contrast
        model.undo()
        assert np.array_equal(model.rendered, r_bright)
        assert len(model.stack) == 1

    def test_edit_stack_live(self, simple_image):
        """Editing stack without DB (in-memory mode)."""
        model = ImageModel(simple_image)

        # Add and adjust live
        model.push(ExposureAdjustment(exposure=0.0))
        r1 = model.rendered.copy()

        model.update(0, {"exposure": 1.0})
        r2 = model.rendered.copy()

        # Should differ
        assert not np.array_equal(r1, r2)

        # Add another
        model.push(ContrastAdjustment(contrast=25.0))
        assert len(model.stack) == 2

    def test_persistence_across_loads(self, simple_image):
        """Create, close, reopen project and verify state."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create project and add edits
            db = ProjectDB()
            project = db.create(tmpdir, name="Test")
            image_record = db.add_image(project.id, "/fake/image.jpg")

            model = ImageModel(simple_image, image_record=image_record)
            model.push(ExposureAdjustment(exposure=0.5))
            model.push(ContrastAdjustment(contrast=25.0))

            spectrum_file = Path(tmpdir) / ".spectrum"
            db.close()
            ProjectDB._instance = None

            # Reopen project
            db2 = ProjectDB()
            project2 = db2.open(str(spectrum_file))
            images = db2.get_project_images(project2.id)

            assert len(images) == 1
            assert images[0].current_stack_version == 2
            history = images[0].get_adjustment_history()
            assert history == [1, 2]

            db2.close()
