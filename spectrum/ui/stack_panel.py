"""Stack panel widget showing fixed adjustments."""

from typing import Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
)
from PySide6.QtCore import Signal

from spectrum.model.image_model import ImageModel
from spectrum.model.adjustments.exposure import ExposureAdjustment
from spectrum.model.adjustments.contrast import ContrastAdjustment
from spectrum.model.adjustments.saturation import SaturationAdjustment
from spectrum.model.adjustments.white_balance import WhiteBalanceAdjustment
from spectrum.model.adjustments.tilt import TiltAdjustment
from spectrum.model.adjustments.crop import CropAdjustment
from spectrum.ui.canvas import ImageCanvas
from spectrum.ui.controls.exposure_ctrl import ExposureControl
from spectrum.ui.controls.contrast_ctrl import ContrastControl
from spectrum.ui.controls.saturation_ctrl import SaturationControl
from spectrum.ui.controls.white_balance_ctrl import WhiteBalanceControl
from spectrum.ui.controls.crop_ctrl import CropControl
from spectrum.ui.histogram import HistogramWidget


class StackPanel(QWidget):
    """
    Panel showing fixed adjustments.

    Adjustments are always present and applied in this order:
    1. Tilt (index 0)
    2. Crop (index 1)
    3. White Balance / Color Temperature (index 2)
    4. Exposure (index 3)
    5. Contrast (index 4)
    6. Saturation (index 5)
    """

    # Signal emitted when an adjustment changes (for undo/redo state updates)
    adjustment_changed = Signal()

    def __init__(self, model: ImageModel, canvas: Optional[ImageCanvas] = None):
        """
        Initialize stack panel with fixed adjustments.

        Args:
            model: ImageModel instance.
            canvas: ImageCanvas for updating display on changes.
        """
        super().__init__()
        self.model = model
        self.canvas = canvas

        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)

        # Ensure we have exactly 6 adjustments in the stack
        self._ensure_adjustments()

        # Histogram at the top
        self.histogram = HistogramWidget(model)
        if model.rendered is not None:
            self.histogram.update_histogram()
        layout.addWidget(self.histogram)

        # Crop tool (index 1)
        tilt_adj = self.model.stack[0]
        crop_adj = self.model.stack[1]
        self.crop_control = CropControl(
            on_change=lambda t, left_val, h, w: self._on_crop_change(t, left_val, h, w),
            tilt_value=tilt_adj.params.get("angle", 0.0),
            on_tilt_change=lambda val: self._on_tilt_change(val),
            on_tilt_drag_start=self._show_alignment_grid,
            on_tilt_drag_end=self._hide_alignment_grid,
        )
        # Canvas will be set later in main_window after it's created
        self.crop_control.set_crop_rect(
            crop_adj.params.get("top", 0.0),
            crop_adj.params.get("left", 0.0),
            crop_adj.params.get("height", 1.0),
            crop_adj.params.get("width", 1.0),
        )
        layout.addWidget(self.crop_control)

        # White Balance slider (index 2)
        white_balance_adj = self.model.stack[2]
        self.white_balance_control = WhiteBalanceControl(
            initial_value=white_balance_adj.params.get("temperature_offset", 0.0),
            on_change=lambda val: self._on_white_balance_change(val),
        )
        layout.addWidget(self.white_balance_control)

        # Exposure slider (index 3)
        exposure_adj = self.model.stack[3]
        self.exposure_control = ExposureControl(
            initial_value=exposure_adj.params.get("exposure", 0.0),
            on_change=lambda val: self._on_exposure_change(val),
        )
        layout.addWidget(self.exposure_control)

        # Contrast slider (index 4)
        contrast_adj = self.model.stack[4]
        self.contrast_control = ContrastControl(
            initial_value=contrast_adj.params.get("contrast", 0.0),
            on_change=lambda val: self._on_contrast_change(val),
        )
        layout.addWidget(self.contrast_control)

        # Saturation slider (index 5)
        saturation_adj = self.model.stack[5]
        self.saturation_control = SaturationControl(
            initial_value=saturation_adj.params.get("saturation", 0.0),
            on_change=lambda val: self._on_saturation_change(val),
        )
        layout.addWidget(self.saturation_control)

        layout.addStretch()
        self.setLayout(layout)

    def _ensure_adjustments(self) -> None:
        """Ensure the model has exactly the six fixed adjustments in the correct order."""
        defaults = [
            TiltAdjustment,
            CropAdjustment,
            WhiteBalanceAdjustment,
            ExposureAdjustment,
            ContrastAdjustment,
            SaturationAdjustment,
        ]

        existing_by_type = {type(adj): adj for adj in self.model.stack}
        self.model.stack = [existing_by_type.get(adj_type, adj_type()) for adj_type in defaults]

    def _show_alignment_grid(self) -> None:
        """Show the temporary grid while tilt is being dragged."""
        if self.canvas:
            self.canvas.set_alignment_grid_visible(True)

    def _hide_alignment_grid(self) -> None:
        """Hide the temporary straightening grid after tilt drag ends."""
        if self.canvas:
            self.canvas.set_alignment_grid_visible(False)

    def _on_tilt_change(self, value: float) -> None:
        """Handle tilt slider change."""
        self.model.update(0, {"angle": value})
        if self.canvas:
            self.canvas.update_display()
        self.histogram.update_histogram()
        self.adjustment_changed.emit()

    def _on_crop_change(self, top: float, left: float, height: float, width: float) -> None:
        """Handle crop region change."""
        self.model.update(1, {"top": top, "left": left, "height": height, "width": width})
        if self.canvas:
            self.canvas.update_display()
        self.histogram.update_histogram()
        self.adjustment_changed.emit()

    def _on_white_balance_change(self, value: float) -> None:
        """Handle white balance slider change."""
        self.model.update(2, {"temperature_offset": value})
        if self.canvas:
            self.canvas.update_display()
        self.histogram.update_histogram()
        self.adjustment_changed.emit()

    def _on_exposure_change(self, value: float) -> None:
        """Handle exposure slider change."""
        self.model.update(3, {"exposure": value})
        if self.canvas:
            self.canvas.update_display()
        self.histogram.update_histogram()
        self.adjustment_changed.emit()

    def _on_contrast_change(self, value: float) -> None:
        """Handle contrast slider change."""
        self.model.update(4, {"contrast": value})
        if self.canvas:
            self.canvas.update_display()
        self.histogram.update_histogram()
        self.adjustment_changed.emit()

    def _on_saturation_change(self, value: float) -> None:
        """Handle saturation slider change."""
        self.model.update(5, {"saturation": value})
        if self.canvas:
            self.canvas.update_display()
        self.histogram.update_histogram()
        self.adjustment_changed.emit()

    def refresh_stack(self) -> None:
        """Refresh control values from model (used by undo)."""
        if len(self.model.stack) >= 6:
            tilt_val = self.model.stack[0].params.get("angle", 0.0)
            top_val = self.model.stack[1].params.get("top", 0.0)
            left_val = self.model.stack[1].params.get("left", 0.0)
            height_val = self.model.stack[1].params.get("height", 1.0)
            width_val = self.model.stack[1].params.get("width", 1.0)

            temperature_val = self.model.stack[2].params.get("temperature_offset", 0.0)
            exposure_val = self.model.stack[3].params.get("exposure", 0.0)
            contrast_val = self.model.stack[4].params.get("contrast", 0.0)
            saturation_val = self.model.stack[5].params.get("saturation", 0.0)

            self.crop_control.set_tilt_value(tilt_val)
            self.crop_control.set_crop_rect(top_val, left_val, height_val, width_val)
            self.white_balance_control.set_value(temperature_val)
            self.exposure_control.set_value(exposure_val)
            self.contrast_control.set_value(contrast_val)
            self.saturation_control.set_value(saturation_val)
            self.histogram.update_histogram()
