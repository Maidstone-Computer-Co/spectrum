"""Tests for preview caching in ImageModel."""

import numpy as np

from spectrum.model.image_model import ImageModel
from spectrum.model.adjustments import ExposureAdjustment


class TestPreviewCreation:
    """Test preview cache creation logic."""

    def test_small_image_no_preview(self):
        """Images smaller than window threshold should not create preview."""
        # Window is 1920x1080 (default), scale factor is 2.0
        # Threshold = max(1920, 1080) * 2.0 = 3840
        # So 100x100 < 3840, no preview
        small = np.random.rand(100, 100, 3).astype(np.float32)
        model = ImageModel(small)
        assert model.preview is None
        assert model.original is small

    def test_image_at_window_threshold_no_preview(self):
        """Image at window threshold should not create preview."""
        # Threshold = 1920 * 2.0 = 3840
        img = np.random.rand(3840, 3840, 3).astype(np.float32)
        model = ImageModel(img)
        assert model.preview is None

    def test_image_above_window_threshold_creates_preview(self):
        """Image larger than window threshold should create preview."""
        # Threshold = 1920 * 2.0 = 3840
        # 3841x3841 > 3840, should create preview
        large = np.random.rand(3841, 3841, 3).astype(np.float32)
        model = ImageModel(large)
        assert model.preview is not None
        # Preview should scale to fit within threshold
        assert max(model.preview.shape[:2]) <= 3840

    def test_large_image_preview_scale(self):
        """Preview should maintain aspect ratio when downscaling."""
        # Default window 1920x1080, scale 2.0 = threshold 3840
        # 7680x5760 > 3840, so preview created
        # Scale factor = 3840 / 7680 = 0.5
        # 7680 * 0.5 = 3840, 5760 * 0.5 = 2880
        large = np.random.rand(7680, 5760, 3).astype(np.float32)
        model = ImageModel(large)
        assert model.preview.shape == (3840, 2880, 3)

    def test_wide_image_preview_scale(self):
        """Preview scaling for wide images."""
        # Threshold = 3840, image is 5760x7680 (wide format)
        # Scale factor = 3840 / 7680 = 0.5
        # 5760 * 0.5 = 2880, 7680 * 0.5 = 3840
        wide = np.random.rand(5760, 7680, 3).astype(np.float32)
        model = ImageModel(wide)
        assert model.preview.shape == (2880, 3840, 3)

    def test_preview_is_float32(self):
        """Preview should maintain float32 dtype."""
        large = np.random.rand(4000, 3000, 3).astype(np.float32)
        model = ImageModel(large)
        assert model.preview.dtype == np.float32

    def test_preview_value_range(self):
        """Preview values should be in [0, 1] range."""
        # Threshold = 3840, so 7680x5760 will have preview
        large = np.ones((7680, 5760, 3), dtype=np.float32) * 0.5
        model = ImageModel(large)
        assert model.preview.min() >= 0.0
        assert model.preview.max() <= 1.0


class TestRenderingWithPreview:
    """Test that rendering uses preview when available."""

    def test_render_uses_preview_when_available(self):
        """Render should operate on preview, not original."""
        # Threshold = 3840, so 7680x5760 will create preview
        large = np.random.rand(7680, 5760, 3).astype(np.float32)
        model = ImageModel(large)
        model.render()

        # Rendered should match preview shape, not original
        assert model.rendered.shape == model.preview.shape == (3840, 2880, 3)
        assert model.rendered.shape != model.original.shape

    def test_render_uses_original_when_no_preview(self):
        """Render should use original when preview is None."""
        small = np.random.rand(100, 100, 3).astype(np.float32)
        model = ImageModel(small)
        model.render()

        # Rendered should match original when no preview
        assert model.rendered.shape == small.shape
        assert model.preview is None

    def test_adjustments_applied_to_preview(self):
        """Adjustments should be applied to preview version."""
        # Threshold = 3840, so 7680x5760 will create preview
        large = np.ones((7680, 5760, 3), dtype=np.float32) * 0.5
        model = ImageModel(large)

        # Apply exposure adjustment
        model.push(ExposureAdjustment(exposure=1.0))

        # Result should be preview size, with exposure applied
        assert model.rendered.shape == (3840, 2880, 3)
        assert model.rendered.mean() > 0.5  # Should be brighter


class TestPreviewMemoryEfficiency:
    """Test memory benefits of preview caching."""

    def test_preview_reduces_memory(self):
        """Preview should use significantly less memory than original."""
        # Threshold = 3840, so 7680x5760 will create preview scaled to 3840x2880
        large = np.random.rand(7680, 5760, 3).astype(np.float32)
        model = ImageModel(large)

        original_size = model.original.nbytes
        preview_size = model.preview.nbytes if model.preview is not None else 0

        # Preview is exactly half the linear dimensions (scale = 0.5)
        # So 1/4 the area and memory
        expected_preview_size = 3840 * 2880 * 3 * 4  # float32 = 4 bytes
        assert preview_size == expected_preview_size
        assert preview_size < original_size / 3  # Conservative estimate


class TestDynamicWindowSize:
    """Test dynamic preview sizing based on window size."""

    def test_window_size_affects_preview(self):
        """Different window sizes should affect preview threshold."""
        large = np.random.rand(4000, 4000, 3).astype(np.float32)

        # Small window: 800x600, threshold = 800 * 2.0 = 1600
        # 4000 > 1600, so preview created
        model_small = ImageModel(large, window_width=800, window_height=600)
        assert model_small.preview is not None

        # Large window: 4000x3000, threshold = 4000 * 2.0 = 8000
        # 4000 < 8000, so no preview
        model_large = ImageModel(large, window_width=4000, window_height=3000)
        assert model_large.preview is None

    def test_set_window_size_recalculates_preview(self):
        """Changing window size should recalculate preview."""
        large = np.random.rand(4000, 4000, 3).astype(np.float32)

        # Start with large window, no preview
        model = ImageModel(large, window_width=4000, window_height=3000)
        initial_preview = model.preview

        # Shrink window to trigger preview creation
        model.set_window_size(800, 600)
        assert model.preview is not None
        assert initial_preview is None  # Was None before

    def test_set_window_size_ignores_small_changes(self):
        """Small window size changes should not recalculate preview."""
        large = np.random.rand(4000, 4000, 3).astype(np.float32)

        # Initial preview
        model = ImageModel(large, window_width=800, window_height=600)
        first_preview = model.preview

        # Small resize (within 10% threshold)
        # Old threshold = 800 * 2.0 = 1600
        # New threshold = 850 * 2.0 = 1700
        # Change = 100/1600 = 6.25% < 10%, so no recalculation
        model.set_window_size(850, 600)
        # Should still be the same preview object (not recalculated)
        assert model.preview is first_preview

    def test_set_window_size_significant_change(self):
        """Significant window size changes should recalculate preview."""
        large = np.random.rand(4000, 4000, 3).astype(np.float32)

        # Initial preview
        model = ImageModel(large, window_width=1000, window_height=750)
        first_preview = model.preview

        # Significant resize (>10% threshold)
        # Old threshold = 1000 * 2.0 = 2000
        # New threshold = 500 * 2.0 = 1000
        # Change = 1000/2000 = 50% > 10%, so recalculate
        model.set_window_size(500, 400)
        # Preview should be recalculated (different scale)
        assert model.preview is not first_preview
