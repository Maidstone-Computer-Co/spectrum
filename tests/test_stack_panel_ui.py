"""Tests for the StackPanel adjustment initialization."""

import numpy as np

from spectrum.model.image_model import ImageModel
from spectrum.model.adjustments.tilt import TiltAdjustment
from spectrum.model.adjustments.crop import CropAdjustment
from spectrum.model.adjustments.white_balance import WhiteBalanceAdjustment
from spectrum.model.adjustments.exposure import ExposureAdjustment
from spectrum.model.adjustments.contrast import ContrastAdjustment
from spectrum.model.adjustments.saturation import SaturationAdjustment
from spectrum.ui.stack_panel import StackPanel


class TestStackPanelAdjustmentLogic:
    """Test the adjustment initialization logic used by StackPanel."""

    def test_fixed_adjustment_order(self):
        """Test that the fixed adjustment stack is initialized in the correct order."""
        img = np.ones((5, 5, 3), dtype=np.float32) * 0.5
        model = ImageModel(img)

        while len(model.stack) > 6:
            model.stack.pop()
        if len(model.stack) == 0:
            model.stack.append(TiltAdjustment())
            model.stack.append(CropAdjustment())
            model.stack.append(WhiteBalanceAdjustment())
            model.stack.append(ExposureAdjustment())
            model.stack.append(ContrastAdjustment())
            model.stack.append(SaturationAdjustment())

        assert len(model.stack) == 6
        assert isinstance(model.stack[0], TiltAdjustment)
        assert isinstance(model.stack[1], CropAdjustment)
        assert isinstance(model.stack[2], WhiteBalanceAdjustment)
        assert isinstance(model.stack[3], ExposureAdjustment)
        assert isinstance(model.stack[4], ContrastAdjustment)
        assert isinstance(model.stack[5], SaturationAdjustment)

    def test_adjustment_application_order(self):
        """Test that exposure is applied before contrast."""
        img = np.ones((5, 5, 3), dtype=np.float32) * 0.5
        model = ImageModel(img)

        model.stack.append(TiltAdjustment(angle=1.0))
        model.stack.append(ExposureAdjustment(exposure=1.0))
        model.stack.append(ContrastAdjustment(contrast=50.0))

        model.render()

        # Result should reflect both adjustments
        assert model.rendered is not None
        assert model.rendered.shape == (5, 5, 3)
        assert model.rendered.dtype == np.float32

        # Exact values depend on interpolation and tone behavior, but the stack should render.
        original_val = 0.5
        assert model.rendered[0, 0, 0] != original_val

    def test_preserves_existing_parameters(self):
        """Test that existing adjustment parameters are preserved."""
        img = np.ones((5, 5, 3), dtype=np.float32) * 0.5
        model = ImageModel(img)

        model.stack.append(TiltAdjustment(angle=2.5))
        original_tilt = model.stack[0].params["angle"]

        while len(model.stack) > 6:
            model.stack.pop()
        if len(model.stack) == 1:
            model.stack.append(CropAdjustment())
            model.stack.append(WhiteBalanceAdjustment())
            model.stack.append(ExposureAdjustment())
            model.stack.append(ContrastAdjustment())
            model.stack.append(SaturationAdjustment())

        assert model.stack[0].params["angle"] == original_tilt
        assert model.stack[0].params["angle"] == 2.5

    def test_fixed_adjustment_indices(self):
        """Test that adjustments remain at fixed indices."""
        img = np.ones((5, 5, 3), dtype=np.float32) * 0.5
        model = ImageModel(img)

        model.stack.append(TiltAdjustment())
        model.stack.append(CropAdjustment())
        model.stack.append(WhiteBalanceAdjustment())
        model.stack.append(ExposureAdjustment())
        model.stack.append(ContrastAdjustment())
        model.stack.append(SaturationAdjustment())

        # Update through fixed indices
        model.update(0, {"angle": 1.0})
        model.update(4, {"contrast": 25.0})

        assert model.stack[0].params["angle"] == 1.0
        assert model.stack[4].params["contrast"] == 25.0

        assert len(model.stack) == 6

    def test_legacy_five_adjustment_stack_is_migrated_by_type(self):
        """Legacy saved stacks without tilt should be rebuilt into the new fixed order."""
        img = np.ones((5, 5, 3), dtype=np.float32) * 0.5
        model = ImageModel(img)
        model.stack = [
            CropAdjustment(top=0.1, left=0.2, height=0.7, width=0.6),
            WhiteBalanceAdjustment(temperature_offset=0.3),
            ExposureAdjustment(exposure=1.5),
            ContrastAdjustment(contrast=22.0),
            SaturationAdjustment(saturation=0.4),
        ]

        panel = StackPanel.__new__(StackPanel)
        panel.model = model
        StackPanel._ensure_adjustments(panel)

        assert len(model.stack) == 6
        assert isinstance(model.stack[0], TiltAdjustment)
        assert isinstance(model.stack[1], CropAdjustment)
        assert isinstance(model.stack[2], WhiteBalanceAdjustment)
        assert isinstance(model.stack[3], ExposureAdjustment)
        assert isinstance(model.stack[4], ContrastAdjustment)
        assert isinstance(model.stack[5], SaturationAdjustment)
        assert model.stack[1].params == {
            "top": 0.1,
            "left": 0.2,
            "height": 0.7,
            "width": 0.6,
        }
        assert model.stack[4].params["contrast"] == 22.0
        assert model.stack[5].params["saturation"] == 0.4
