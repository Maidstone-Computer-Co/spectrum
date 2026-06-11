"""Regression tests for canvas widget and display functionality."""

import numpy as np
import pytest
from pathlib import Path

from spectrum.model.color import linear_to_srgb
from spectrum.utils.io import load_jpeg


class TestCanvasColorDisplay:
    """Test that colors are displayed correctly."""

    def test_linear_to_srgb_conversion(self):
        """Test linear to sRGB conversion is correct."""
        # Black should stay black
        black_linear = np.array([[[0.0, 0.0, 0.0]]], dtype=np.float32)
        black_srgb = linear_to_srgb(black_linear)
        assert black_srgb[0, 0, 0] == 0
        assert black_srgb[0, 0, 1] == 0
        assert black_srgb[0, 0, 2] == 0

        # White should stay white
        white_linear = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        white_srgb = linear_to_srgb(white_linear)
        assert white_srgb[0, 0, 0] == 255
        assert white_srgb[0, 0, 1] == 255
        assert white_srgb[0, 0, 2] == 255

        # Mid-gray should be reasonable
        gray_linear = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        gray_srgb = linear_to_srgb(gray_linear)
        # At gamma 2.2, 0.5^(1/2.2) ≈ 0.735, so 0.735*255 ≈ 187
        assert 180 < gray_srgb[0, 0, 0] < 195
        assert 180 < gray_srgb[0, 0, 1] < 195
        assert 180 < gray_srgb[0, 0, 2] < 195

    def test_srgb_uint8_range(self):
        """Test that sRGB output is always uint8 in valid range."""
        # Create random linear values
        linear = np.random.rand(10, 10, 3).astype(np.float32)
        srgb = linear_to_srgb(linear)

        assert srgb.dtype == np.uint8
        assert srgb.min() >= 0
        assert srgb.max() <= 255

    def test_clipping_out_of_gamut_values(self):
        """Test that out-of-gamut values are clipped correctly."""
        # Values > 1.0 should be clipped to white
        overbright = np.array([[[2.0, 2.0, 2.0]]], dtype=np.float32)
        srgb = linear_to_srgb(overbright)
        assert srgb[0, 0, 0] == 255
        assert srgb[0, 0, 1] == 255
        assert srgb[0, 0, 2] == 255

        # Negative values should be clipped to black
        negative = np.array([[[-0.5, -0.5, -0.5]]], dtype=np.float32)
        srgb = linear_to_srgb(negative)
        assert srgb[0, 0, 0] == 0
        assert srgb[0, 0, 1] == 0
        assert srgb[0, 0, 2] == 0

    def test_real_image_color_preservation(self):
        """Test that loading and converting real image preserves reasonable colors."""
        test_image = Path(__file__).parent.parent / "examples" / "NSPS.jpg"
        if not test_image.exists():
            pytest.skip("Test image not available")

        # Load image (returns linear float32)
        img, _ = load_jpeg(str(test_image))
        assert img.dtype == np.float32

        # Convert to sRGB
        srgb = linear_to_srgb(img)
        assert srgb.dtype == np.uint8

        # Basic sanity checks
        assert srgb.shape == img.shape
        assert srgb.min() >= 0
        assert srgb.max() <= 255


class TestCanvasQImagePILConversion:
    """Test that QImage can be created correctly from numpy data via PIL."""

    def test_pil_to_bytes_conversion(self):
        """Test that PIL conversion produces correct bytes."""
        from PIL import Image as PILImage

        # Create a simple test array (RGB, uint8)
        test_array = np.array(
            [[[255, 0, 0], [0, 255, 0]], [[0, 0, 255], [255, 255, 255]]],
            dtype=np.uint8,
        )

        # Convert via PIL (like canvas does)
        pil_img = PILImage.fromarray(test_array, mode="RGB")
        pil_data = pil_img.tobytes()

        # Should have 2*2*3 = 12 bytes (2 rows, 2 cols, 3 channels)
        assert len(pil_data) == 12

        # Verify specific pixel values are preserved
        # Red pixel: RGB(255,0,0) = bytes(255,0,0)
        assert pil_data[0:3] == b"\xff\x00\x00"
        # Green pixel: RGB(0,255,0) = bytes(0,255,0)
        assert pil_data[3:6] == b"\x00\xff\x00"

    def test_real_image_to_bytes_conversion(self):
        """Test PIL conversion with real image data."""
        test_image = Path(__file__).parent.parent / "examples" / "NSPS.jpg"
        if not test_image.exists():
            pytest.skip("Test image not available")

        img, _ = load_jpeg(str(test_image))
        srgb = linear_to_srgb(img)

        from PIL import Image as PILImage

        pil_img = PILImage.fromarray(srgb, mode="RGB")
        pil_data = pil_img.tobytes()

        # Should produce correct number of bytes
        h, w = srgb.shape[:2]
        expected_bytes = h * w * 3
        assert len(pil_data) == expected_bytes

        # Data should be non-empty and reasonable
        assert len(pil_data) > 0
        # All bytes should be in valid uint8 range (0-255)
        # This is implicitly true if PIL didn't error
