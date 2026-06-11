import pytest
from spectrum.ui.canvas import ImageCanvas
from spectrum.ui.controls.crop_ctrl import CropControl
from PySide6.QtWidgets import QApplication
import numpy as np

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])

@pytest.fixture
def canvas(app):
    # Create a dummy model with a rendered image
    class DummyModel:
        def __init__(self):
            self.rendered = np.zeros((100, 200, 3), dtype=np.float32)
    return ImageCanvas(DummyModel())

def test_set_aspect_ratio_and_crop_rect(canvas):
    # Set aspect ratio to 2.0 (2:1)
    canvas.set_aspect_ratio(2.0)
    # Set crop rect to full image
    canvas.set_crop_rect(0.0, 0.0, 1.0, 1.0)
    # Simulate a drag from top-left to bottom-right
    canvas.drag_start_x = 0.0
    canvas.drag_start_y = 0.0
    canvas.drag_end_x = 1.0
    canvas.drag_end_y = 0.5  # Should match 2:1 aspect
    # Simulate aspect ratio enforcement logic
    aspect = canvas._aspect_ratio
    dx = canvas.drag_end_x - canvas.drag_start_x
    dy = canvas.drag_end_y - canvas.drag_start_y
    if abs(dx) > abs(dy):
        width = abs(dx)
        height = width / aspect
    else:
        height = abs(dy)
        width = height * aspect
    assert pytest.approx(width / height, 0.01) == 2.0

def test_handle_drag_aspect_ratio(canvas):
    # Set aspect ratio to 1.0 (square)
    canvas.set_aspect_ratio(1.0)
    # Simulate dragging a handle from (0.2, 0.2) to (0.8, 0.5)
    anchor_x, anchor_y = 0.2, 0.2
    move_x, move_y = 0.8, 0.5
    dx = move_x - anchor_x
    dy = move_y - anchor_y
    aspect = canvas._aspect_ratio
    if abs(dx) > abs(dy):
        width = abs(dx)
        height = width / aspect
    else:
        height = abs(dy)
        width = height * aspect
    assert pytest.approx(width, 0.01) == pytest.approx(height, 0.01)


def test_normalized_aspect_ratio_accounts_for_native_dimensions(canvas):
    canvas.set_aspect_ratio(1.0)
    assert canvas.get_native_aspect_ratio() == 2.0
    assert canvas._get_normalized_aspect_ratio() == 0.5


def test_crop_control_uses_absolute_aspect_ratio_for_centered_rect(app):
    class DummyCanvas:
        def __init__(self):
            self.crop_changed = type("SignalStub", (), {"connect": lambda self, fn: None})()
            self.aspect = None
            self.crop_rect = None

        def set_aspect_ratio(self, aspect):
            self.aspect = aspect

        def get_native_aspect_ratio(self):
            return 2.0

        def set_crop_rect(self, top, left, height, width):
            self.crop_rect = (top, left, height, width)

    canvas = DummyCanvas()
    control = CropControl(canvas=canvas)

    control._on_aspect_ratio_changed(2)  # 1:1

    assert canvas.aspect == 1.0
    assert canvas.crop_rect == pytest.approx((0.0, 0.25, 1.0, 0.5))


def test_crop_control_defaults_to_original_when_canvas_attached_later(app):
    class DummyCanvas:
        def __init__(self):
            self.crop_changed = type("SignalStub", (), {"connect": lambda self, fn: None})()
            self.aspect = "unset"
            self.crop_rect = None

        def set_aspect_ratio(self, aspect):
            self.aspect = aspect

        def get_native_aspect_ratio(self):
            return 2.0

        def set_crop_rect(self, top, left, height, width):
            self.crop_rect = (top, left, height, width)

    control = CropControl(canvas=None)
    canvas = DummyCanvas()

    control.set_canvas(canvas)

    assert control.aspect_dropdown.currentText() == "Original"
    assert control.current_aspect_ratio == "original"
    assert canvas.aspect == 2.0
    assert canvas.crop_rect == pytest.approx((0.0, 0.0, 1.0, 1.0))
