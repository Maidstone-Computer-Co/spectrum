"""Tests for image processing pipeline."""

import numpy as np
from spectrum.model.pipeline import run_pipeline
from spectrum.model.adjustments.exposure import ExposureAdjustment
from spectrum.model.adjustments.contrast import ContrastAdjustment


class TestPipeline:
    """Test pipeline execution."""

    def test_empty_stack(self):
        """Empty adjustment stack should return copy of original."""
        original = np.array([[[0.1, 0.5, 0.9]]], dtype=np.float32)
        result = run_pipeline(original, [])
        assert np.array_equal(result, original)
        # Should be a copy, not the same object
        assert result is not original

    def test_single_adjustment(self):
        """Single adjustment should be applied."""
        original = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        stack = [ExposureAdjustment(exposure=1.0)]
        result = run_pipeline(original, stack)
        assert np.allclose(result, [[[1.0, 1.0, 1.0]]])

    def test_multiple_adjustments_in_order(self):
        """Multiple adjustments should be applied in sequence."""
        original = np.array([[[0.4, 0.5, 0.6]]], dtype=np.float32)

        # First: luminance-based contrast +100
        # Then: exposure +1 (2x multiplier)

        stack = [
            ContrastAdjustment(contrast=100.0),
            ExposureAdjustment(exposure=1.0),
        ]
        result = run_pipeline(original, stack)
        assert np.allclose(result, [[[0.731, 0.914, 1.097]]], atol=0.01)

    def test_original_not_modified(self):
        """Original array should not be modified by pipeline."""
        original = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        original_copy = original.copy()

        stack = [
            ExposureAdjustment(exposure=2.0),
            ContrastAdjustment(contrast=50.0),
        ]
        run_pipeline(original, stack)

        # Original should be unchanged
        assert np.array_equal(original, original_copy)

    def test_three_adjustment_stack(self):
        """Test typical 3-adjustment workflow."""
        img = np.array([[[0.25, 0.5, 0.75]]], dtype=np.float32)

        stack = [
            ExposureAdjustment(exposure=0.5),  # ~1.41x
            ContrastAdjustment(contrast=25.0),  # 1.25x factor
            ExposureAdjustment(exposure=-0.5),  # ~0.707x
        ]

        result = run_pipeline(img, stack)

        # Should have some adjustment applied
        assert not np.array_equal(result, img)
        # All values should be reasonable (no NaN, inf)
        assert np.all(np.isfinite(result))

    def test_large_image(self):
        """Test on realistic image size (e.g., 1080p = 1920×1080)."""
        # Create a gradient image
        height, width = 1080, 1920
        gradient = np.zeros((height, width, 3), dtype=np.float32)
        for i in range(height):
            gradient[i, :, 0] = i / height  # Red channel is vertical gradient
        gradient[:, :, 1] = np.linspace(0, 1, width)  # Green is horizontal
        gradient[:, :, 2] = 0.5  # Blue is constant

        stack = [
            ExposureAdjustment(exposure=0.5),
            ContrastAdjustment(contrast=30.0),
        ]

        result = run_pipeline(gradient, stack)

        assert result.shape == gradient.shape
        assert result.dtype == np.float32
        assert np.all(np.isfinite(result))
        assert not np.array_equal(result, gradient)  # Something should have changed


class TestPipelineRerendering:
    """Test that pipeline can be re-run to simulate re-renders."""

    def test_modify_adjustment_params(self):
        """Simulating parameter change: modify and re-run."""
        original = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)

        # First render with exposure=0
        adj = ExposureAdjustment(exposure=0.0)
        result1 = run_pipeline(original, [adj])
        assert np.array_equal(result1, original)

        # Change parameter and re-run
        adj.params["exposure"] = 1.0
        result2 = run_pipeline(original, [adj])
        assert np.allclose(result2, [[[1.0, 1.0, 1.0]]])

    def test_remove_adjustment(self):
        """Simulating removal: re-run with shorter stack."""
        original = np.array([[[0.4, 0.4, 0.4]]], dtype=np.float32)

        adj1 = ExposureAdjustment(exposure=1.0)
        adj2 = ContrastAdjustment(contrast=50.0)

        # Full stack
        result_full = run_pipeline(original, [adj1, adj2])

        # Remove second adjustment
        result_no_adj2 = run_pipeline(original, [adj1])

        # Result without adj2 should differ from full
        assert not np.array_equal(result_full, result_no_adj2)
