"""Histogram display widget showing RGB distribution."""

from typing import Optional

import numpy as np
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF
from PySide6.QtCore import QPointF

from spectrum.model.image_model import ImageModel
from spectrum.model.color import linear_to_srgb


class HistogramWidget(QWidget):
    """Display RGB histogram of the rendered image."""

    def __init__(self, model: Optional[ImageModel] = None):
        """
        Initialize histogram widget.

        Args:
            model: ImageModel instance to read rendered image from.
        """
        super().__init__()
        self.model = model
        self.hist_r: Optional[np.ndarray] = None
        self.hist_g: Optional[np.ndarray] = None
        self.hist_b: Optional[np.ndarray] = None
        self.setMinimumHeight(100)
        self.setStyleSheet("background-color: #1a1a1a;")

    def update_histogram(self) -> None:
        """Compute histogram from model.rendered and trigger repaint."""
        if self.model is None or self.model.rendered is None:
            self.hist_r = None
            self.hist_g = None
            self.hist_b = None
            self.update()
            return

        # Get rendered image (linear float32 RGB in 0-1 range)
        img = self.model.rendered

        # Convert to sRGB for histogram display (perceptual scale)
        # linear_to_srgb returns uint8, so convert back to float 0-1
        img_srgb_uint8 = linear_to_srgb(img)
        img_srgb = img_srgb_uint8.astype(np.float32) / 255.0

        # Compute histograms on sRGB-encoded values for perceptual distribution
        self.hist_r, _ = np.histogram(img_srgb[:, :, 0], bins=256, range=(0, 1))
        self.hist_g, _ = np.histogram(img_srgb[:, :, 1], bins=256, range=(0, 1))
        self.hist_b, _ = np.histogram(img_srgb[:, :, 2], bins=256, range=(0, 1))

        # Apply square root scaling to compress peaks while preserving shape
        self.hist_r = np.sqrt(self.hist_r.astype(np.float32))
        self.hist_g = np.sqrt(self.hist_g.astype(np.float32))
        self.hist_b = np.sqrt(self.hist_b.astype(np.float32))

        # Apply simple moving average smoothing to eliminate sawtooth pattern
        # Uses a window of 5 for smooth curves
        self.hist_r = self._smooth_histogram(self.hist_r)
        self.hist_g = self._smooth_histogram(self.hist_g)
        self.hist_b = self._smooth_histogram(self.hist_b)

        # Normalize histograms to 0-1 range for display
        max_val = max(
            self.hist_r.max() if self.hist_r.size > 0 else 0,
            self.hist_g.max() if self.hist_g.size > 0 else 0,
            self.hist_b.max() if self.hist_b.size > 0 else 0,
        )
        if max_val > 0:
            self.hist_r = self.hist_r / max_val
            self.hist_g = self.hist_g / max_val
            self.hist_b = self.hist_b / max_val

        self.update()

    def _smooth_histogram(self, hist: np.ndarray, window_size: int = 5) -> np.ndarray:
        """
        Smooth histogram using moving average to eliminate sawtooth pattern.

        Args:
            hist: Histogram values.
            window_size: Size of moving average window (must be odd).

        Returns:
            Smoothed histogram.
        """
        if len(hist) < window_size:
            return hist

        # Use convolution with uniform kernel for moving average
        kernel = np.ones(window_size) / window_size
        # Pad edges to preserve length
        padded = np.pad(hist, window_size // 2, mode="edge")
        smoothed = np.convolve(padded, kernel, mode="valid")
        return smoothed

    def paintEvent(self, event) -> None:
        """Paint histogram as RGB curves."""
        if self.hist_r is None or self.hist_g is None or self.hist_b is None:
            return

        painter = QPainter(self)
        try:
            w = self.width()
            h = self.height()
            margin = 4

            # Draw background
            painter.fillRect(0, 0, w, h, QColor("#1a1a1a"))

            # Draw histograms
            self._draw_histogram(painter, self.hist_r, QColor(255, 80, 80, 178), w, h, margin)
            self._draw_histogram(painter, self.hist_g, QColor(80, 255, 80, 178), w, h, margin)
            self._draw_histogram(painter, self.hist_b, QColor(80, 80, 255, 178), w, h, margin)
        finally:
            painter.end()

    def _draw_histogram(
        self,
        painter: QPainter,
        hist: np.ndarray,
        color: QColor,
        width: int,
        height: int,
        margin: int,
    ) -> None:
        """
        Draw a single histogram as a filled area.

        Args:
            painter: QPainter for drawing.
            hist: Normalized histogram values (0-1 range).
            color: Color for this histogram (with alpha channel).
            width: Widget width.
            height: Widget height.
            margin: Margin from edges.
        """
        if hist.size == 0:
            return

        # Calculate drawable area
        draw_w = width - 2 * margin
        draw_h = height - 2 * margin

        # Create polygon for filled area chart
        polygon = QPolygonF()
        bin_width = draw_w / len(hist)

        # Add top edge points (histogram curve)
        for i in range(len(hist)):
            x = margin + i * bin_width
            y = height - margin - hist[i] * draw_h
            polygon.append(QPointF(x, y))

        # Add bottom edge points (baseline)
        for i in range(len(hist) - 1, -1, -1):
            x = margin + i * bin_width
            y = height - margin
            polygon.append(QPointF(x, y))

        # Draw filled polygon
        painter.setBrush(color)
        painter.setPen(QPen(color))
        painter.drawPolygon(polygon)
