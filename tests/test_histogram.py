"""Tests for histogram widget."""

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from spectrum.model.image_model import ImageModel
from spectrum.ui.histogram import HistogramWidget


@pytest.fixture(scope="session")
def qt_app():
    """Create a QApplication for the test session."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


class TestHistogramWidget:
    """Test histogram display widget."""

    def test_empty_histogram(self, qt_app):
        """Should handle empty model gracefully."""
        widget = HistogramWidget(model=None)
        widget.update_histogram()
        assert widget.hist_r is None
        assert widget.hist_g is None
        assert widget.hist_b is None

    def test_histogram_with_image(self, qt_app):
        """Should compute histograms from rendered image."""
        # Create a simple test image (linear float32)
        img = np.ones((10, 10, 3), dtype=np.float32) * 0.5
        model = ImageModel(img)
        model.render()  # Render to populate model.rendered

        widget = HistogramWidget(model=model)
        widget.update_histogram()

        assert widget.hist_r is not None
        assert widget.hist_g is not None
        assert widget.hist_b is not None
        assert len(widget.hist_r) == 256
        assert len(widget.hist_g) == 256
        assert len(widget.hist_b) == 256

    def test_histogram_normalization(self, qt_app):
        """Histograms should be normalized to 0-1 range."""
        # Create an image with all pixels at 0.5 (128 in uint8)
        img = np.ones((100, 100, 3), dtype=np.float32) * 0.5
        model = ImageModel(img)
        model.render()

        widget = HistogramWidget(model=model)
        widget.update_histogram()

        # With log scaling, the max bin (log(10000)) normalized to 1.0
        assert np.isclose(np.max(widget.hist_r), 1.0)
        assert np.isclose(np.max(widget.hist_g), 1.0)
        assert np.isclose(np.max(widget.hist_b), 1.0)

        # All histograms should be in [0, 1]
        assert np.all(widget.hist_r >= 0.0) and np.all(widget.hist_r <= 1.0)
        assert np.all(widget.hist_g >= 0.0) and np.all(widget.hist_g <= 1.0)
        assert np.all(widget.hist_b >= 0.0) and np.all(widget.hist_b <= 1.0)

    def test_histogram_with_different_channels(self, qt_app):
        """Should distinguish between R, G, B channels."""
        # Create image with different values per channel
        img = np.zeros((10, 10, 3), dtype=np.float32)
        img[:, :, 0] = 0.2  # Red channel: dark
        img[:, :, 1] = 0.5  # Green channel: medium
        img[:, :, 2] = 0.9  # Blue channel: bright
        model = ImageModel(img)
        model.render()

        widget = HistogramWidget(model=model)
        widget.update_histogram()

        # Find peaks of each histogram
        r_peak = np.argmax(widget.hist_r)
        g_peak = np.argmax(widget.hist_g)
        b_peak = np.argmax(widget.hist_b)

        # Peaks should be at different bins (corresponding to 0.2, 0.5, 0.9)
        # uint8 conversion: 0.2*255 ≈ 51, 0.5*255 ≈ 127, 0.9*255 ≈ 229
        assert r_peak < g_peak < b_peak

    def test_histogram_clipping(self, qt_app):
        """Should clip out-of-range values to [0, 1]."""
        # Create image with some out-of-range values
        img = np.ones((10, 10, 3), dtype=np.float32) * 1.5
        model = ImageModel(img)
        model.render()

        widget = HistogramWidget(model=model)
        widget.update_histogram()

        # Should clip to 1.0, all pixels at 255
        assert len(widget.hist_r) == 256
        # With log scaling, last bin should be normalized to 1.0
        assert np.isclose(widget.hist_r[-1], 1.0)

    def test_histogram_update_preserves_model(self, qt_app):
        """Histogram update should not modify model."""
        original_img = np.random.rand(10, 10, 3).astype(np.float32)
        model = ImageModel(original_img.copy())
        model.render()

        widget = HistogramWidget(model=model)
        widget.update_histogram()

        # Model image should be unchanged
        assert np.allclose(model.rendered, original_img)

    def test_histogram_multiple_updates(self, qt_app):
        """Should handle multiple histogram updates."""
        # First image
        img1 = np.ones((10, 10, 3), dtype=np.float32) * 0.3
        model = ImageModel(img1)
        model.render()
        widget = HistogramWidget(model=model)
        widget.update_histogram()
        hist1_r = widget.hist_r.copy()

        # Second image with different model
        img2 = np.ones((10, 10, 3), dtype=np.float32) * 0.7
        model = ImageModel(img2)
        model.render()
        widget.model = model
        widget.update_histogram()
        hist2_r = widget.hist_r.copy()

        # Histograms should be different
        assert not np.allclose(hist1_r, hist2_r)

    def test_histogram_with_none_model(self, qt_app):
        """Should gracefully handle None model."""
        widget = HistogramWidget(model=None)
        assert widget.hist_r is None

        widget.update_histogram()
        assert widget.hist_r is None
