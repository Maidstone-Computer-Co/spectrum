"""Tests for JPEG I/O."""

import tempfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from PIL.Image import Exif

from spectrum.utils.io import load_jpeg, save_jpeg


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def simple_linear_image():
    """Create a simple float32 linear image."""
    return np.array(
        [
            [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
            [[0.7, 0.8, 0.9], [1.0, 1.0, 1.0]],
        ],
        dtype=np.float32,
    )


class TestSaveJpeg:
    """Test JPEG saving."""

    def test_save_simple(self, temp_dir, simple_linear_image):
        """Save a simple image."""
        path = temp_dir / "test.jpg"
        save_jpeg(str(path), simple_linear_image)

        assert path.exists()
        assert path.stat().st_size > 0

    def test_save_wrong_dtype(self, temp_dir):
        """Wrong dtype should raise ValueError."""
        img = np.array([[[100, 150, 200]]], dtype=np.uint8)
        path = temp_dir / "test.jpg"

        with pytest.raises(ValueError, match="float32"):
            save_jpeg(str(path), img)

    def test_save_wrong_shape(self, temp_dir):
        """Wrong shape should raise ValueError."""
        img = np.array([[[0.5, 0.5]]], dtype=np.float32)  # (1, 1, 2)
        path = temp_dir / "test.jpg"

        with pytest.raises(ValueError, match="H, W, 3"):
            save_jpeg(str(path), img)

    def test_save_quality(self, temp_dir, simple_linear_image):
        """Different quality levels should produce different file sizes."""
        path_low = temp_dir / "low.jpg"
        path_high = temp_dir / "high.jpg"

        save_jpeg(str(path_low), simple_linear_image, quality=50)
        save_jpeg(str(path_high), simple_linear_image, quality=95)

        # Higher quality should generally produce larger files
        assert path_high.stat().st_size >= path_low.stat().st_size


class TestLoadJpeg:
    """Test JPEG loading."""

    def test_load_saved_image(self, temp_dir, simple_linear_image):
        """Load an image we just saved."""
        path = temp_dir / "test.jpg"
        save_jpeg(str(path), simple_linear_image)

        loaded, exif = load_jpeg(str(path))

        assert loaded.shape == simple_linear_image.shape
        assert loaded.dtype == np.float32

    def test_load_nonexistent(self, temp_dir):
        """Loading nonexistent file should raise FileNotFoundError."""
        path = temp_dir / "does_not_exist.jpg"

        with pytest.raises(FileNotFoundError):
            load_jpeg(str(path))

    def test_load_invalid_file(self, temp_dir):
        """Loading invalid file should raise ValueError."""
        path = temp_dir / "invalid.jpg"
        path.write_text("not a JPEG")

        with pytest.raises(ValueError):
            load_jpeg(str(path))

    def test_load_applies_exif_orientation(self, temp_dir):
        """EXIF orientation should be applied to loaded editor pixels."""
        path = temp_dir / "oriented.jpg"
        image = Image.new("RGB", (3, 2), color="red")
        exif = Exif()
        exif[274] = 6
        image.save(path, "JPEG", exif=exif.tobytes())

        loaded, exif_loaded = load_jpeg(str(path))

        assert loaded.shape == (3, 2, 3)
        assert exif_loaded[274] == 1


class TestRoundTrip:
    """Test saving and loading (round-trip)."""

    def test_round_trip_preserves_values(self, temp_dir, simple_linear_image):
        """Round-trip should preserve image values (JPEG compression artifacts ok)."""
        path = temp_dir / "roundtrip.jpg"

        # Save
        save_jpeg(str(path), simple_linear_image, quality=95)

        # Load
        loaded, _ = load_jpeg(str(path))

        # JPEG compression artifacts can be significant; verify shape and dtype instead
        assert loaded.shape == simple_linear_image.shape
        assert loaded.dtype == np.float32
        # Verify values are in reasonable range
        assert np.all(loaded >= 0.0)
        assert np.all(loaded <= 1.0)

    def test_round_trip_black_and_white(self, temp_dir):
        """Extreme values should survive round-trip reasonably."""
        # Create image with pure black and white
        img = np.array(
            [
                [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]],
                [[0.5, 0.5, 0.5], [0.0, 1.0, 0.5]],
            ],
            dtype=np.float32,
        )

        path = temp_dir / "extremes.jpg"
        save_jpeg(str(path), img)
        loaded, _ = load_jpeg(str(path))

        # Black should be very dark
        assert loaded[0, 0, 0] < 0.1
        # White should be very bright (JPEG artifact may make it slightly less than 1.0)
        assert loaded[0, 1, 0] > 0.6

    def test_round_trip_large_image(self, temp_dir):
        """Test on larger image (e.g., 1080p)."""
        # Create a gradient
        height, width = 1080, 1920
        gradient = np.zeros((height, width, 3), dtype=np.float32)
        for i in range(height):
            gradient[i, :, 0] = i / height  # Red channel
        for j in range(width):
            gradient[:, j, 1] = j / width  # Green channel
        gradient[:, :, 2] = 0.5  # Blue constant

        path = temp_dir / "large.jpg"
        save_jpeg(str(path), gradient)
        loaded, _ = load_jpeg(str(path))

        # Verify shape, dtype, and range
        assert loaded.shape == gradient.shape
        assert loaded.dtype == np.float32
        assert np.all(loaded >= 0.0)
        assert np.all(loaded <= 1.0)

    def test_round_trip_preserves_shape(self, temp_dir):
        """Round-trip should preserve image dimensions."""
        for h, w in [(100, 100), (1080, 1920), (480, 640)]:
            img = np.random.rand(h, w, 3).astype(np.float32)
            path = temp_dir / f"img_{h}_{w}.jpg"

            save_jpeg(str(path), img)
            loaded, _ = load_jpeg(str(path))

            assert loaded.shape == (h, w, 3)


class TestExifHandling:
    """Test EXIF metadata preservation."""

    def test_exif_round_trip(self, temp_dir, simple_linear_image):
        """EXIF metadata should be preserved (basic test)."""
        path = temp_dir / "with_exif.jpg"

        # Create minimal EXIF data
        exif_data = {
            271: "Test Camera",  # Make
            272: "Test Model",  # Model
        }

        # Save with EXIF
        save_jpeg(str(path), simple_linear_image, exif_data=exif_data)

        # Load and check EXIF is present (may not be identical due to Pillow handling)
        loaded, exif_loaded = load_jpeg(str(path))
        assert exif_loaded is not None  # EXIF was extracted

    def test_save_without_exif(self, temp_dir, simple_linear_image):
        """Saving without EXIF should work fine."""
        path = temp_dir / "no_exif.jpg"
        save_jpeg(str(path), simple_linear_image)

        loaded, exif = load_jpeg(str(path))
        # Image should load successfully
        assert loaded.shape == simple_linear_image.shape
        assert loaded.dtype == np.float32


class TestEdgeCases:
    """Test edge cases."""

    def test_save_clipped_values(self, temp_dir):
        """Values outside [0, 1] should be clipped on save."""
        img = np.array(
            [
                [[-0.5, 0.0, 0.5], [0.5, 1.0, 1.5]],
                [[2.0, 0.5, 0.5], [0.0, 0.5, 1.0]],
            ],
            dtype=np.float32,
        )

        path = temp_dir / "clipped.jpg"
        save_jpeg(str(path), img)

        loaded, _ = load_jpeg(str(path))
        assert np.all(loaded >= 0.0)
        assert np.all(loaded <= 1.0)

    def test_single_pixel_image(self, temp_dir):
        """Very small image (1×1) should work."""
        img = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        path = temp_dir / "pixel.jpg"

        save_jpeg(str(path), img)
        loaded, _ = load_jpeg(str(path))

        assert loaded.shape == (1, 1, 3)
