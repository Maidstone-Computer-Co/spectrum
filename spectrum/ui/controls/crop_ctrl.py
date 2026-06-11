"""Crop control widget with toggle button and status display."""

from typing import Callable, Tuple

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from spectrum.ui.controls.tilt_ctrl import TiltControl


class CropControl(QWidget):
    """Control widget for crop adjustment with toggle button."""

    def __init__(
        self,
        canvas=None,
        on_change: Callable[[float, float, float, float], None] = None,
        tilt_value: float = 0.0,
        on_tilt_change: Callable[[float], None] = None,
        on_tilt_drag_start: Callable[[], None] = None,
        on_tilt_drag_end: Callable[[], None] = None,
    ):
        """
        Initialize crop control.

        Args:
            canvas: Main ImageCanvas instance (should be set after creation)
            on_change: Callback when crop region changes
        """
        super().__init__()
        self.canvas = canvas
        self.on_change = on_change
        self.on_tilt_change = on_tilt_change
        self.crop_mode_active = False

        self.aspect_ratio_modes = [
            ("Free", None),
            ("Original", "original"),
            ("1:1", 1.0),
            ("4:3", 4/3),
            ("16:9", 16/9),
        ]
        self.current_aspect_ratio = None

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.tilt_control = TiltControl(
            initial_value=tilt_value,
            on_change=self.on_tilt_change,
            on_drag_start=on_tilt_drag_start,
            on_drag_end=on_tilt_drag_end,
        )
        self.tilt_control.setVisible(False)
        layout.addWidget(self.tilt_control)

        # Aspect ratio dropdown (only visible in crop mode)
        self.aspect_layout = QHBoxLayout()
        self.aspect_label = QLabel("Aspect Ratio:")
        self.aspect_dropdown = QComboBox()
        for label, _ in self.aspect_ratio_modes:
            self.aspect_dropdown.addItem(label)
        self.aspect_dropdown.currentIndexChanged.connect(self._on_aspect_ratio_changed)
        self.aspect_layout.addWidget(self.aspect_label)
        self.aspect_layout.addWidget(self.aspect_dropdown)
        self.aspect_label.setVisible(False)
        self.aspect_dropdown.setVisible(False)
        layout.addLayout(self.aspect_layout)

        # Mode toggle button
        self.mode_button = QPushButton("Crop...")
        self.mode_button.clicked.connect(self._toggle_crop_mode)
        layout.addWidget(self.mode_button)

        # Status label (only visible in crop mode)
        self.status_label = QLabel("Drag to select crop area")
        self.status_label.setVisible(False)
        layout.addWidget(self.status_label)

        # Reset button (only visible in crop mode)
        self.reset_btn = QPushButton("Reset Crop")
        self.reset_btn.clicked.connect(self._on_reset)
        self.reset_btn.setVisible(False)
        layout.addWidget(self.reset_btn)

        layout.addStretch()
        self.setLayout(layout)

        # Set default aspect ratio to original (native)
        self.aspect_dropdown.setCurrentIndex(1)
        self._on_aspect_ratio_changed(1)

    def _on_aspect_ratio_changed(self, idx: int) -> None:
        _, value = self.aspect_ratio_modes[idx]
        self.current_aspect_ratio = value
        self._apply_current_aspect_ratio()

    def _apply_current_aspect_ratio(self) -> None:
        """Apply the currently selected aspect ratio to the attached canvas."""
        if not self.canvas:
            return

        value = self.current_aspect_ratio
        if value == "original":
            aspect = None
            if hasattr(self.canvas, "get_native_aspect_ratio"):
                aspect = self.canvas.get_native_aspect_ratio()
            self.canvas.set_aspect_ratio(aspect)
            target_aspect = aspect
        else:
            self.canvas.set_aspect_ratio(value)
            target_aspect = value

        # Adjust crop rect to match new aspect ratio (centered, max size)
        if target_aspect:
            normalized_aspect = target_aspect
            if hasattr(self.canvas, "get_native_aspect_ratio"):
                native_aspect = self.canvas.get_native_aspect_ratio()
                if native_aspect:
                    normalized_aspect = target_aspect / native_aspect

            # Normalized crop: width/height is relative to image fractions
            if normalized_aspect >= 1.0:
                new_width = 1.0
                new_height = 1.0 / normalized_aspect
            else:
                new_width = normalized_aspect
                new_height = 1.0
            new_top = (1.0 - new_height) / 2
            new_left = (1.0 - new_width) / 2
            self.canvas.set_crop_rect(new_top, new_left, new_height, new_width)

    def set_canvas(self, canvas) -> None:
        """Set the main canvas after creation."""
        self.canvas = canvas
        if self.canvas:
            self.canvas.crop_changed.connect(self._on_crop_changed)
            self._apply_current_aspect_ratio()

    def _toggle_crop_mode(self) -> None:
        """Toggle crop mode on/off."""
        if not self.canvas:
            return

        if not self.crop_mode_active:
            # Entering crop mode - reset model to show full image, keep canvas selection overlay
            self.crop_mode_active = True
            if self.on_change:
                self.on_change(0.0, 0.0, 1.0, 1.0)  # Reset crop in model to full image
            # Keep the canvas crop rect visible - don't reset it
            self.canvas.set_crop_mode(True)
            self.mode_button.setText("Apply Crop")
            self.status_label.setVisible(True)
            self.reset_btn.setVisible(True)
            self.status_label.setText("Drag to select crop region")
            self.aspect_label.setVisible(True)
            self.aspect_dropdown.setVisible(True)
            self.tilt_control.setVisible(True)
        else:
            # Exiting crop mode - apply the crop to the model
            self.crop_mode_active = False
            self.canvas.set_crop_mode(False)
            self.mode_button.setText("Crop...")
            self.status_label.setVisible(False)
            self.reset_btn.setVisible(False)
            self.aspect_label.setVisible(False)
            self.aspect_dropdown.setVisible(False)
            self.tilt_control.setVisible(False)

            # Apply the crop that was selected
            top, left, height, width = self.canvas.get_crop_rect()
            if self.on_change:
                self.on_change(top, left, height, width)

    def _on_crop_changed(self, top: float, left: float, height: float, width: float) -> None:
        """Handle crop region change from canvas (only updates display, not model)."""
        # No status update needed
        pass

    def _on_reset(self) -> None:
        """Reset crop to full image."""
        if self.canvas:
            self.canvas.set_crop_rect(0.0, 0.0, 1.0, 1.0)
        self.status_label.setText("Crop reset to full image")
        if self.on_change:
            self.on_change(0.0, 0.0, 1.0, 1.0)

    def set_crop_rect(self, top: float, left: float, height: float, width: float) -> None:
        """Set crop region programmatically."""
        if self.canvas:
            self.canvas.set_crop_rect(top, left, height, width)

    def set_tilt_value(self, value: float) -> None:
        """Set tilt slider value programmatically."""
        self.tilt_control.set_value(value)

    def get_crop_rect(self) -> Tuple[float, float, float, float]:
        """Get current crop region."""
        if self.canvas:
            return self.canvas.get_crop_rect()
        return (0.0, 0.0, 1.0, 1.0)
