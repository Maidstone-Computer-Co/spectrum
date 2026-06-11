"""Contrast adjustment control widget."""

from typing import Callable

from PySide6.QtWidgets import QSlider
from PySide6.QtCore import Qt

from spectrum.ui.controls.base import BaseControl


class ContrastControl(BaseControl):
    """Slider control for contrast adjustment (-100 to +100)."""

    def __init__(
        self,
        initial_value: float = 0.0,
        on_change: Callable[[float], None] = None,
    ):
        """
        Initialize contrast control.

        Args:
            initial_value: Initial contrast value (-100 to +100).
            on_change: Callback when value changes (not during drag).
        """
        super().__init__(
            label="Contrast:",
            initial_value=initial_value,
            on_change=on_change,
        )

    def _create_slider(self, initial_value: float) -> None:
        """Create horizontal slider for contrast (-100 to +100)."""
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(-100)
        self.slider.setMaximum(100)
        self.slider.setValue(int(initial_value))
        self.slider.setTickPosition(QSlider.TicksBelow)
        self.slider.setTickInterval(20)

    def _get_slider_value(self) -> float:
        """Get contrast value from slider."""
        return float(self.slider.value())

    def _set_slider_value(self, value: float) -> None:
        """Set slider value from contrast."""
        self.slider.setValue(int(value))

    def _format_value(self, value: float) -> str:
        """Format contrast value for display."""
        return f"{value:.0f}"

    def _get_default_value(self) -> float:
        """Default contrast is 0.0."""
        return 0.0
