"""Tests for color space conversions."""

import numpy as np
from spectrum.model.color import srgb_to_linear, linear_to_srgb


class TestSrgbToLinear:
    """Test sRGB uint8 → linear float conversion."""

    def test_black(self):
        """Black (0, 0, 0) should map to (0, 0, 0)."""
        srgb = np.array([[[0, 0, 0]]], dtype=np.uint8)
        linear = srgb_to_linear(srgb)
        assert np.allclose(linear, [[[0, 0, 0]]], atol=1e-6)

    def test_white(self):
        """White (255, 255, 255) should map to (1, 1, 1)."""
        srgb = np.array([[[255, 255, 255]]], dtype=np.uint8)
        linear = srgb_to_linear(srgb)
        assert np.allclose(linear, [[[1, 1, 1]]], atol=1e-6)

    def test_midtone(self):
        """Midtone should be nonlinear due to gamma."""
        srgb = np.array([[[128, 128, 128]]], dtype=np.uint8)
        linear = srgb_to_linear(srgb)
        # 128/255 ≈ 0.502, raised to 2.2 ≈ 0.214
        expected = (128.0 / 255.0) ** 2.2
        assert np.allclose(linear[0, 0, 0], expected, rtol=1e-5)

    def test_output_dtype(self):
        """Output should be float32."""
        srgb = np.array([[[100, 150, 200]]], dtype=np.uint8)
        linear = srgb_to_linear(srgb)
        assert linear.dtype == np.float32

    def test_rgb_and_rgba(self):
        """Should handle both RGB (H, W, 3) and RGBA (H, W, 4)."""
        # RGB
        srgb_rgb = np.array([[[255, 128, 0]]], dtype=np.uint8)
        linear_rgb = srgb_to_linear(srgb_rgb)
        assert linear_rgb.shape == (1, 1, 3)

        # RGBA
        srgb_rgba = np.array([[[255, 128, 0, 255]]], dtype=np.uint8)
        linear_rgba = srgb_to_linear(srgb_rgba)
        assert linear_rgba.shape == (1, 1, 4)
        # Alpha channel should also be converted
        assert np.isclose(linear_rgba[0, 0, 3], 1.0)


class TestLinearToSrgb:
    """Test linear float → sRGB uint8 conversion."""

    def test_black(self):
        """Black (0, 0, 0) should map to (0, 0, 0)."""
        linear = np.array([[[0.0, 0.0, 0.0]]], dtype=np.float32)
        srgb = linear_to_srgb(linear)
        assert np.array_equal(srgb, [[[0, 0, 0]]])

    def test_white(self):
        """White (1, 1, 1) should map to (255, 255, 255)."""
        linear = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        srgb = linear_to_srgb(linear)
        assert np.array_equal(srgb, [[[255, 255, 255]]])

    def test_midtone(self):
        """Midtone linear value should convert correctly."""
        linear_val = (128.0 / 255.0) ** 2.2
        linear = np.array([[[linear_val, linear_val, linear_val]]], dtype=np.float32)
        srgb = linear_to_srgb(linear)
        # Should round-trip back to ~128
        assert np.allclose(srgb[0, 0, 0], 128, atol=1)

    def test_clipping_above_1(self):
        """Values > 1.0 should be clipped to (255, 255, 255)."""
        linear = np.array([[[2.0, 1.5, 1.0]]], dtype=np.float32)
        srgb = linear_to_srgb(linear)
        assert srgb[0, 0, 0] == 255  # Clipped
        assert srgb[0, 0, 1] == 255  # Clipped
        assert srgb[0, 0, 2] == 255  # Not clipped

    def test_clipping_below_0(self):
        """Values < 0.0 should be clipped to (0, 0, 0)."""
        linear = np.array([[[-0.5, 0.0, 0.5]]], dtype=np.float32)
        srgb = linear_to_srgb(linear)
        assert srgb[0, 0, 0] == 0  # Clipped
        assert srgb[0, 0, 1] == 0  # Not clipped

    def test_output_dtype(self):
        """Output should be uint8."""
        linear = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        srgb = linear_to_srgb(linear)
        assert srgb.dtype == np.uint8

    def test_round_trip(self):
        """sRGB → linear → sRGB should be identity (within uint8 precision)."""
        original = np.array([[[0, 64, 128, 192, 255]]], dtype=np.uint8)
        original = original.reshape(1, 1, 5)  # Reshape for broadcasting

        linear = srgb_to_linear(original.astype(np.uint8))
        srgb = linear_to_srgb(linear)

        # Should match within 1–2 levels (uint8 quantization error)
        assert np.allclose(srgb.flatten(), original.flatten(), atol=2)


class TestMultiPixel:
    """Test on larger images."""

    def test_gradient(self):
        """Convert a gradient to linear and back."""
        # Create a simple 1×256 gradient
        gradient = np.arange(256, dtype=np.uint8).reshape(1, 256, 1)
        gradient = np.repeat(gradient, 3, axis=2)  # Expand to RGB

        linear = srgb_to_linear(gradient)
        assert linear.shape == gradient.shape
        assert linear.dtype == np.float32

        srgb = linear_to_srgb(linear)
        assert srgb.shape == gradient.shape
        assert srgb.dtype == np.uint8

        # Check round-trip error is small
        assert np.mean(np.abs(srgb.astype(int) - gradient.astype(int))) < 1.0
