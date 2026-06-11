"""White balance adjustment control widget."""

from typing import Callable

from PySide6.QtWidgets import QSlider
from PySide6.QtCore import Qt

from spectrum.ui.controls.base import BaseControl


class WhiteBalanceControl(BaseControl):
    """Slider control for white balance temperature (±2.0, where 1.0 = 1000K)."""

    def __init__(
        self,
        initial_value: float = 0.0,
        on_change: Callable[[float], None] = None,
    ):
        """
        Initialize white balance control.

        Args:
            initial_value: Initial temperature offset (±2.0, default 0.0).
            on_change: Callback when value changes (not during drag).
        """
        super().__init__(
            label="Temperature (±):",
            initial_value=initial_value,
            on_change=on_change,
        )

    def _create_slider(self, initial_value: float) -> None:
        """Create horizontal slider for temperature (±2.0)."""
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(-200)  # -2.0
        self.slider.setMaximum(200)  # +2.0
        slider_value = int(initial_value * 100)
        self.slider.setValue(slider_value)
        self.slider.setTickPosition(QSlider.TicksBelow)
        self.slider.setTickInterval(50)  # Tick every 0.5

    def _get_slider_value(self) -> float:
        """Convert slider value to temperature offset."""
        return self.slider.value() / 100.0

    def _set_slider_value(self, value: float) -> None:
        """Convert temperature offset to slider value."""
        slider_value = int(value * 100)
        self.slider.setValue(slider_value)

    def _format_value(self, value: float) -> str:
        """Format temperature value for display."""
        return f"{value:+.1f}"

    def _get_default_value(self) -> float:
        """Default white balance is 0.0 offset."""
        return 0.0
