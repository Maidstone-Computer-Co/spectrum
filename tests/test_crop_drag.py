import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from spectrum.ui.canvas import ImageCanvas


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def canvas(app):
    class DummyModel:
        def __init__(self):
            self.rendered = np.zeros((100, 200, 3), dtype=np.float32)

    return ImageCanvas(DummyModel())


def test_dragging_top_edge_keeps_horizontal_bounds(canvas):
    rect = canvas._drag_crop_rect("t", 0.45, 0.25, 0.2, 0.3, 0.5, 0.4, None)

    assert rect == pytest.approx((0.25, 0.3, 0.45, 0.4))


def test_dragging_left_edge_keeps_vertical_bounds(canvas):
    rect = canvas._drag_crop_rect("l", 0.2, 0.6, 0.2, 0.3, 0.5, 0.4, None)

    assert rect == pytest.approx((0.2, 0.2, 0.5, 0.5))


def test_dragging_top_edge_with_aspect_keeps_bottom_and_center(canvas):
    rect = canvas._drag_crop_rect("t", 0.1, 0.3, 0.2, 0.3, 0.5, 0.4, 0.5)

    assert rect == pytest.approx((0.3, 0.4, 0.4, 0.2))


def test_dragging_left_edge_with_aspect_keeps_right_and_center(canvas):
    rect = canvas._drag_crop_rect("l", 0.2, 0.9, 0.2, 0.3, 0.5, 0.4, 2.0)

    assert rect == pytest.approx((0.325, 0.2, 0.25, 0.5))


def test_dragging_inside_crop_rect_moves_without_resizing(canvas):
    canvas.handle_drag_start_point = (0.4, 0.5)

    rect = canvas._drag_crop_rect("move", 0.5, 0.65, 0.2, 0.3, 0.5, 0.4, None)

    assert rect == pytest.approx((0.35, 0.4, 0.5, 0.4))


def test_dragging_corner_keeps_opposite_corner(canvas):
    rect = canvas._drag_crop_rect("tl", 0.2, 0.1, 0.2, 0.3, 0.5, 0.4, None)

    assert rect == pytest.approx((0.1, 0.2, 0.6, 0.5))
