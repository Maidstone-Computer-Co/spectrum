"""Exposure adjustment control widget."""

from typing import Callable

from PySide6.QtWidgets import QSlider
from PySide6.QtCore import Qt

from spectrum.ui.controls.base import BaseControl


class ExposureControl(BaseControl):
    """Slider control for exposure adjustment (-3 to +3 stops)."""

    def __init__(
        self,
        initial_value: float = 0.0,
        on_change: Callable[[float], None] = None,
    ):
        """
        Initialize exposure control.

        Args:
            initial_value: Initial exposure in stops.
            on_change: Callback when value changes (not during drag).
        """
        super().__init__(
            label="Exposure (stops):",
            initial_value=initial_value,
            on_change=on_change,
        )

    def _create_slider(self, initial_value: float) -> None:
        """Create horizontal slider for exposure (-3.0 to +3.0 stops)."""
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(-30)  # -3.0 stops
        self.slider.setMaximum(30)  # +3.0 stops
        self.slider.setValue(int(initial_value * 10))
        self.slider.setTickPosition(QSlider.TicksBelow)
        self.slider.setTickInterval(10)  # Tick every 1.0 stop

    def _get_slider_value(self) -> float:
        """Convert slider value to exposure in stops."""
        return self.slider.value() / 10.0

    def _set_slider_value(self, value: float) -> None:
        """Convert exposure in stops to slider value."""
        self.slider.setValue(int(value * 10))

    def _format_value(self, value: float) -> str:
        """Format exposure value for display."""
        return f"{value:.1f}"

    def _get_default_value(self) -> float:
        """Default exposure is 0.0 stops."""
        return 0.0
