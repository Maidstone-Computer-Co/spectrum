"""Base class for adjustment control widgets."""

from abc import abstractmethod
from typing import Callable

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel
from PySide6.QtCore import QTimer, QEvent


class BaseControl(QWidget):
    """
    Abstract base class for adjustment control sliders.

    Provides common functionality:
    - Slider with label display
    - Drag vs. release callback handling
    - Double-click to reset to default value
    """

    def __init__(
        self,
        label: str,
        initial_value: float = 0.0,
        on_change: Callable[[float], None] = None,
        on_drag_start: Callable[[], None] = None,
        on_drag_end: Callable[[], None] = None,
    ):
        """
        Initialize base control.

        Args:
            label: Display label (e.g., "Exposure (stops):")
            initial_value: Initial slider value.
            on_change: Callback when slider released.
        """
        super().__init__()
        self.label_text = label
        self.on_change = on_change
        self.on_drag_start = on_drag_start
        self.on_drag_end = on_drag_end
        self._dragging = False

        # Subclass must set these in _create_slider()
        self.slider = None
        self.value_label = None

        # Debounce timer for real-time updates during drag
        self._drag_timer = QTimer()
        self._drag_timer.setInterval(100)  # 100ms between renders
        self._drag_timer.timeout.connect(self._on_drag_tick)

        layout = QVBoxLayout()

        # Label row
        label_layout = QHBoxLayout()
        label_layout.addWidget(QLabel(label))
        self.value_label = QLabel(self._format_value(initial_value))
        self.value_label.setMinimumWidth(50)  # Fixed width to prevent resizing
        label_layout.addWidget(self.value_label)
        label_layout.addStretch()
        layout.addLayout(label_layout)

        # Create and configure slider (subclass responsibility)
        self._create_slider(initial_value)
        self.slider.sliderMoved.connect(self._on_drag)
        self.slider.sliderPressed.connect(self._on_press)
        self.slider.sliderReleased.connect(self._on_release)
        self.slider.installEventFilter(self)  # Capture double-click events on slider
        layout.addWidget(self.slider)

        self.setLayout(layout)

    @abstractmethod
    def _create_slider(self, initial_value: float) -> None:
        """
        Create and configure the slider.

        Subclass should set self.slider and initialize it.

        Args:
            initial_value: Initial value to set on slider.
        """
        pass

    @abstractmethod
    def _get_slider_value(self) -> float:
        """
        Get the current slider value (converts from slider units to parameter units).

        Returns:
            Current parameter value (e.g., exposure in stops, temperature offset).
        """
        pass

    @abstractmethod
    def _set_slider_value(self, value: float) -> None:
        """
        Set slider value from parameter units (converts to slider units).

        Args:
            value: Parameter value.
        """
        pass

    @abstractmethod
    def _format_value(self, value: float) -> str:
        """
        Format parameter value for display.

        Args:
            value: Parameter value.

        Returns:
            Formatted string for label.
        """
        pass

    @abstractmethod
    def _get_default_value(self) -> float:
        """
        Get the default value for this control.

        Returns:
            Default parameter value (e.g., 0.0 for exposure, 0.0 for temperature offset).
        """
        pass

    def _on_press(self) -> None:
        """Mark that we're dragging and start the debounce timer."""
        self._dragging = True
        if self.on_drag_start:
            self.on_drag_start()
        self._drag_timer.start()

    def _on_drag(self) -> None:
        """Update label during drag."""
        value = self._get_slider_value()
        self.value_label.setText(self._format_value(value))

    def _on_drag_tick(self) -> None:
        """Called every 100ms during drag to update the image."""
        if self._dragging and self.on_change:
            value = self._get_slider_value()
            self.on_change(value)

    def _on_release(self) -> None:
        """End drag and trigger final callback."""
        self._dragging = False
        self._drag_timer.stop()
        value = self._get_slider_value()
        self.value_label.setText(self._format_value(value))
        if self.on_change:
            self.on_change(value)
        if self.on_drag_end:
            self.on_drag_end()

    def set_value(self, value: float) -> None:
        """Set slider value without triggering callback."""
        self.slider.blockSignals(True)
        self._set_slider_value(value)
        self.value_label.setText(self._format_value(value))
        self.slider.blockSignals(False)

    def eventFilter(self, obj, event) -> bool:
        """Handle double-click on slider to reset to default."""
        if obj == self.slider and event.type() == QEvent.MouseButtonDblClick:
            default_value = self._get_default_value()
            self._set_slider_value(default_value)
            self.value_label.setText(self._format_value(default_value))
            if self.on_change:
                self.on_change(default_value)
            return True
        return super().eventFilter(obj, event)

    def mouseDoubleClickEvent(self, event) -> None:
        """Reset to default value on double-click."""
        default_value = self._get_default_value()
        self._set_slider_value(default_value)
        self.value_label.setText(self._format_value(default_value))
        if self.on_change:
            self.on_change(default_value)
