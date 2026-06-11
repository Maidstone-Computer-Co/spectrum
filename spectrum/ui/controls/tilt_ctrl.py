"""Tilt adjustment control widget."""

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSlider

from spectrum.ui.controls.base import BaseControl


class TiltControl(BaseControl):
    """Slider control for small image straightening adjustments."""

    def __init__(
        self,
        initial_value: float = 0.0,
        on_change: Callable[[float], None] = None,
        on_drag_start: Callable[[], None] = None,
        on_drag_end: Callable[[], None] = None,
    ):
        """Initialize tilt control."""
        super().__init__(
            label="Tilt (deg):",
            initial_value=initial_value,
            on_change=on_change,
            on_drag_start=on_drag_start,
            on_drag_end=on_drag_end,
        )

    def _create_slider(self, initial_value: float) -> None:
        """Create horizontal slider for slight rotation (-5.0 to +5.0 degrees)."""
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(-50)
        self.slider.setMaximum(50)
        self.slider.setValue(int(initial_value * 10))
        self.slider.setTickPosition(QSlider.TicksBelow)
        self.slider.setTickInterval(10)

    def _get_slider_value(self) -> float:
        """Convert slider value to degrees."""
        return self.slider.value() / 10.0

    def _set_slider_value(self, value: float) -> None:
        """Convert degrees to slider value."""
        self.slider.setValue(int(value * 10))

    def _format_value(self, value: float) -> str:
        """Format degrees for display."""
        return f"{value:+.1f}"

    def _get_default_value(self) -> float:
        """Default tilt is 0.0 degrees."""
        return 0.0
