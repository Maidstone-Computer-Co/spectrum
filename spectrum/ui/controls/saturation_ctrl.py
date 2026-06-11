"""Saturation adjustment control widget."""

from typing import Callable

from PySide6.QtWidgets import QSlider
from PySide6.QtCore import Qt

from spectrum.ui.controls.base import BaseControl


class SaturationControl(BaseControl):
    """Slider control for saturation adjustment (-1.0 to +1.0)."""

    def __init__(
        self,
        initial_value: float = 0.0,
        on_change: Callable[[float], None] = None,
    ):
        """
        Initialize saturation control.

        Args:
            initial_value: Initial saturation (-1.0 to +1.0).
            on_change: Callback when value changes (not during drag).
        """
        super().__init__(
            label="Saturation:",
            initial_value=initial_value,
            on_change=on_change,
        )

    def _create_slider(self, initial_value: float) -> None:
        """Create horizontal slider for saturation (-1.0 to +1.0)."""
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(-100)  # -1.0
        self.slider.setMaximum(100)  # +1.0
        self.slider.setValue(int(initial_value * 100))
        self.slider.setTickPosition(QSlider.TicksBelow)
        self.slider.setTickInterval(50)  # Tick every 0.5

    def _get_slider_value(self) -> float:
        """Convert slider value to saturation (-1.0 to +1.0)."""
        return self.slider.value() / 100.0

    def _set_slider_value(self, value: float) -> None:
        """Convert saturation to slider value."""
        self.slider.setValue(int(value * 100))

    def _format_value(self, value: float) -> str:
        """Format saturation value for display."""
        return f"{value:+.1f}"

    def _get_default_value(self) -> float:
        """Default saturation is 0.0."""
        return 0.0
