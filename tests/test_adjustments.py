"""Tests for adjustment classes."""

import numpy as np
from spectrum.model.adjustments.tilt import TiltAdjustment
from spectrum.model.adjustments.exposure import ExposureAdjustment
from spectrum.model.adjustments.contrast import ContrastAdjustment
from spectrum.model.adjustments.saturation import SaturationAdjustment
from spectrum.model.adjustments.white_balance import WhiteBalanceAdjustment


class TestExposureAdjustment:
    """Test exposure adjustment."""

    def test_zero_exposure(self):
        """Zero exposure should not change image."""
        img = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        adj = ExposureAdjustment(exposure=0.0)
        result = adj.apply(img)
        assert np.allclose(result, img)

    def test_positive_exposure(self):
        """Positive exposure should brighten."""
        img = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        adj = ExposureAdjustment(exposure=1.0)  # 2^1 = 2x
        result = adj.apply(img)
        assert np.allclose(result, [[[1.0, 1.0, 1.0]]])

    def test_negative_exposure(self):
        """Negative exposure should darken."""
        img = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        adj = ExposureAdjustment(exposure=-1.0)  # 2^-1 = 0.5x
        result = adj.apply(img)
        assert np.allclose(result, [[[0.5, 0.5, 0.5]]])

    def test_exposure_formula(self):
        """Test exact exposure formula: 2^exposure."""
        img = np.array([[[0.25, 0.5, 1.0]]], dtype=np.float32)
        adj = ExposureAdjustment(exposure=2.0)  # 2^2 = 4x
        result = adj.apply(img)
        assert np.allclose(result, [[[1.0, 2.0, 4.0]]])

    def test_name(self):
        """Should have correct display name."""
        adj = ExposureAdjustment(exposure=0.5)
        assert adj.name == "Exposure"

    def test_to_dict(self):
        """Should serialize to dict."""
        adj = ExposureAdjustment(exposure=1.5)
        d = adj.to_dict()
        assert d["type"] == "ExposureAdjustment"
        assert d["params"]["exposure"] == 1.5

    def test_from_dict(self):
        """Should deserialize from dict."""
        data = {"type": "ExposureAdjustment", "params": {"exposure": 2.0}}
        adj = ExposureAdjustment.from_dict(data)
        assert adj.params["exposure"] == 2.0

    def test_round_trip_dict(self):
        """Serialize and deserialize should preserve values."""
        original = ExposureAdjustment(exposure=1.5)
        restored = ExposureAdjustment.from_dict(original.to_dict())
        assert restored.params["exposure"] == original.params["exposure"]


class TestContrastAdjustment:
    """Test contrast adjustment."""

    def test_zero_contrast(self):
        """Zero contrast should not change image."""
        img = np.array([[[0.2, 0.5, 0.8]]], dtype=np.float32)
        adj = ContrastAdjustment(contrast=0.0)
        result = adj.apply(img)
        assert np.allclose(result, img)

    def test_positive_contrast(self):
        """Positive contrast should increase separation from midtone."""
        img = np.array([[[0.4, 0.4, 0.4], [0.5, 0.5, 0.5], [0.6, 0.6, 0.6]]], dtype=np.float32)
        adj = ContrastAdjustment(contrast=100.0)
        result = adj.apply(img)
        assert result[0, 0, 0] < img[0, 0, 0]  # 0.4 decreases
        assert result[0, 1, 0] == 0.5  # 0.5 stays at center
        assert result[0, 2, 0] > img[0, 2, 0]  # 0.6 increases

    def test_negative_contrast(self):
        """Negative contrast should reduce separation."""
        img = np.array([[[0.2, 0.2, 0.2], [0.5, 0.5, 0.5], [0.8, 0.8, 0.8]]], dtype=np.float32)
        adj = ContrastAdjustment(contrast=-100.0)
        result = adj.apply(img)
        assert result[0, 0, 0] > img[0, 0, 0]  # 0.2 increases (moves toward 0.5)
        assert result[0, 1, 0] == 0.5  # 0.5 stays at center
        assert result[0, 2, 0] < img[0, 2, 0]  # 0.8 decreases (moves toward 0.5)

    def test_negative_contrast_uses_half_strength_scale(self):
        """Visible -100 should match the old effective -50 result."""
        img = np.array([[[0.2, 0.2, 0.2], [0.8, 0.8, 0.8]]], dtype=np.float32)
        exponent = 2.0 ** (-50.0 / 50.0)
        adjusted = ContrastAdjustment._log_logistic_curve(img, exponent)
        old_min_result = adjusted * 0.5 + 0.25
        visible_min_result = ContrastAdjustment(contrast=-100.0).apply(img)

        assert np.allclose(visible_min_result, old_min_result)

    def test_contrast_preserves_rgb_ratios(self):
        """Contrast should scale a pixel uniformly instead of shifting hue per channel."""
        img = np.array([[[0.25, 0.5, 0.75]]], dtype=np.float32)
        adj = ContrastAdjustment(contrast=75.0)
        result = adj.apply(img)

        assert np.allclose(result[0, 0] / result[0, 0, 1], img[0, 0] / img[0, 0, 1])

    def test_negative_contrast_lifts_black_and_lowers_white(self):
        """Negative contrast should compress exact endpoints toward midtone."""
        img = np.array([[[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]]], dtype=np.float32)
        adj = ContrastAdjustment(contrast=-100.0)
        result = adj.apply(img)

        assert np.all(result[0, 0] > 0.1)
        assert np.all(result[0, 1] < 0.9)

    def test_negative_contrast_compresses_saturated_color_channels(self):
        """Negative contrast should not leave saturated color channels pinned."""
        img = np.array([[[1.0, 0.0, 0.0]]], dtype=np.float32)
        adj = ContrastAdjustment(contrast=-100.0)
        result = adj.apply(img)

        assert result[0, 0, 0] < 0.9
        assert result[0, 0, 1] > 0.1
        assert result[0, 0, 2] > 0.1

    def test_contrast_preserves_midtone(self):
        """Midtone (0.5) should always stay at 0.5."""
        img = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        for c in [-100, -50, 0, 50, 100]:
            adj = ContrastAdjustment(contrast=c)
            result = adj.apply(img)
            assert np.allclose(result[0, 0, 0], 0.5)

    def test_name(self):
        """Should have correct display name."""
        adj = ContrastAdjustment(contrast=25.0)
        assert adj.name == "Contrast"

    def test_to_dict(self):
        """Should serialize to dict."""
        adj = ContrastAdjustment(contrast=30.0)
        d = adj.to_dict()
        assert d["type"] == "ContrastAdjustment"
        assert d["params"]["contrast"] == 30.0

    def test_from_dict(self):
        """Should deserialize from dict."""
        data = {"type": "ContrastAdjustment", "params": {"contrast": 50.0}}
        adj = ContrastAdjustment.from_dict(data)
        assert adj.params["contrast"] == 50.0

    def test_round_trip_dict(self):
        """Serialize and deserialize should preserve values."""
        original = ContrastAdjustment(contrast=45.0)
        restored = ContrastAdjustment.from_dict(original.to_dict())
        assert restored.params["contrast"] == original.params["contrast"]


class TestAdjustmentInteraction:
    """Test combinations of adjustments."""

    def test_exposure_then_contrast(self):
        """Exposure followed by contrast should both apply."""
        img = np.array([[[0.4, 0.4, 0.4]]], dtype=np.float32)

        # First: exposure +1 (2x brightness)
        exp = ExposureAdjustment(exposure=1.0)
        img = exp.apply(img)
        assert np.allclose(img, [[[0.8, 0.8, 0.8]]])

        cont = ContrastAdjustment(contrast=100.0)
        img = cont.apply(img)
        assert not np.allclose(img, [[[0.8, 0.8, 0.8]]])

    def test_contrast_then_exposure(self):
        """Order matters: contrast then exposure."""
        img = np.array([[[0.4, 0.5, 0.6]]], dtype=np.float32)

        # First: contrast +100 (sigmoid)
        cont = ContrastAdjustment(contrast=100.0)
        result_after_contrast = cont.apply(img)
        # Just verify contrast was applied
        assert not np.allclose(result_after_contrast, img)

        # Then: exposure +1 (2x) applied to original
        exp = ExposureAdjustment(exposure=1.0)
        result_after_exposure = exp.apply(img)
        assert np.allclose(result_after_exposure, [[[0.8, 1.0, 1.2]]])  # 0.4*2, 0.5*2, 0.6*2


class TestTiltAdjustment:
    """Test tilt adjustment."""

    def test_zero_tilt(self):
        """Zero tilt should not change image."""
        img = np.array([[[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]], dtype=np.float32)
        adj = TiltAdjustment(angle=0.0)
        result = adj.apply(img)
        assert np.allclose(result, img)

    def test_to_dict(self):
        """Should serialize to dict."""
        adj = TiltAdjustment(angle=1.5)
        d = adj.to_dict()
        assert d["type"] == "TiltAdjustment"
        assert d["params"]["angle"] == 1.5

    def test_from_dict(self):
        """Should deserialize from dict."""
        data = {"type": "TiltAdjustment", "params": {"angle": -2.0}}
        adj = TiltAdjustment.from_dict(data)
        assert adj.params["angle"] == -2.0

    def test_tilt_scales_to_avoid_black_corners(self):
        """Tilt should zoom enough to avoid black corner wedges."""
        img = np.ones((40, 60, 3), dtype=np.float32)
        adj = TiltAdjustment(angle=5.0)
        result = adj.apply(img)

        assert result.shape == img.shape
        assert np.min(result) > 0.95


class TestSaturationAdjustment:
    """Test saturation adjustment."""

    def test_zero_saturation(self):
        """Zero saturation should not change image."""
        img = np.array([[[0.5, 0.6, 0.7]]], dtype=np.float32)
        adj = SaturationAdjustment(saturation=0.0)
        result = adj.apply(img)
        assert np.allclose(result, img, atol=1e-5)

    def test_grayscale_input_unchanged(self):
        """Grayscale image (all channels equal) should stay grayscale."""
        img = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        for sat in [-1.0, -0.5, 0.0, 0.5, 1.0]:
            adj = SaturationAdjustment(saturation=sat)
            result = adj.apply(img)
            # All channels should remain equal
            assert np.allclose(result[0, 0, 0], result[0, 0, 1])
            assert np.allclose(result[0, 0, 1], result[0, 0, 2])

    def test_full_desaturation(self):
        """Full desaturation (-1.0) should produce grayscale."""
        img = np.array([[[0.8, 0.5, 0.2]]], dtype=np.float32)
        adj = SaturationAdjustment(saturation=-1.0)
        result = adj.apply(img)
        # All channels should be equal
        assert np.allclose(result[0, 0, 0], result[0, 0, 1], atol=1e-5)
        assert np.allclose(result[0, 0, 1], result[0, 0, 2], atol=1e-5)

    def test_increase_saturation_positive(self):
        """Positive saturation should increase color intensity."""
        img = np.array([[[0.6, 0.5, 0.4]]], dtype=np.float32)
        adj = SaturationAdjustment(saturation=0.5)
        result = adj.apply(img)
        # With increased saturation, color should be more intense
        # The delta between high and low channels should increase
        original_delta = 0.6 - 0.4
        result_delta = result[0, 0, 0] - result[0, 0, 2]
        assert result_delta > original_delta

    def test_decrease_saturation_negative(self):
        """Negative saturation should decrease color intensity."""
        img = np.array([[[0.8, 0.5, 0.2]]], dtype=np.float32)
        adj = SaturationAdjustment(saturation=-0.5)
        result = adj.apply(img)
        # With decreased saturation, color should be less intense
        # All channels should move closer to the average
        original_delta = 0.8 - 0.2
        result_delta = result[0, 0, 0] - result[0, 0, 2]
        assert result_delta < original_delta

    def test_brightness_preserved(self):
        """Saturation adjustment should preserve overall brightness (V in HSV)."""
        img = np.array([[[0.7, 0.5, 0.3]]], dtype=np.float32)
        original_max = np.max(img)
        for sat in [-1.0, -0.5, 0.0, 0.5, 1.0]:
            adj = SaturationAdjustment(saturation=sat)
            result = adj.apply(img)
            result_max = np.max(result)
            # Maximum brightness should be preserved
            assert np.allclose(result_max, original_max, atol=1e-5)

    def test_pure_red(self):
        """Pure red should stay red even with saturation changes."""
        img = np.array([[[1.0, 0.0, 0.0]]], dtype=np.float32)
        for sat in [-1.0, 0.0, 1.0]:
            adj = SaturationAdjustment(saturation=sat)
            result = adj.apply(img)
            # Should remain red (R channel highest)
            assert result[0, 0, 0] >= result[0, 0, 1]
            assert result[0, 0, 0] >= result[0, 0, 2]

    def test_pure_green(self):
        """Pure green should stay green even with saturation changes."""
        img = np.array([[[0.0, 1.0, 0.0]]], dtype=np.float32)
        for sat in [-1.0, 0.0, 1.0]:
            adj = SaturationAdjustment(saturation=sat)
            result = adj.apply(img)
            # Should remain green (G channel highest)
            assert result[0, 0, 1] >= result[0, 0, 0]
            assert result[0, 0, 1] >= result[0, 0, 2]

    def test_pure_blue(self):
        """Pure blue should stay blue even with saturation changes."""
        img = np.array([[[0.0, 0.0, 1.0]]], dtype=np.float32)
        for sat in [-1.0, 0.0, 1.0]:
            adj = SaturationAdjustment(saturation=sat)
            result = adj.apply(img)
            # Should remain blue (B channel highest)
            assert result[0, 0, 2] >= result[0, 0, 0]
            assert result[0, 0, 2] >= result[0, 0, 1]

    def test_name(self):
        """Should have correct display name."""
        adj = SaturationAdjustment(saturation=0.5)
        assert adj.name == "Saturation"

    def test_to_dict(self):
        """Should serialize to dict."""
        adj = SaturationAdjustment(saturation=0.75)
        d = adj.to_dict()
        assert d["type"] == "SaturationAdjustment"
        assert d["params"]["saturation"] == 0.75

    def test_from_dict(self):
        """Should deserialize from dict."""
        data = {"type": "SaturationAdjustment", "params": {"saturation": 0.5}}
        adj = SaturationAdjustment.from_dict(data)
        assert adj.params["saturation"] == 0.5

    def test_round_trip_dict(self):
        """Serialize and deserialize should preserve values."""
        original = SaturationAdjustment(saturation=0.6)
        restored = SaturationAdjustment.from_dict(original.to_dict())
        assert restored.params["saturation"] == original.params["saturation"]

    def test_multi_pixel_image(self):
        """Should work on multi-pixel images."""
        # Create a 2x2 image with different colors
        img = np.array(
            [
                [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
                [[0.0, 0.0, 1.0], [0.5, 0.5, 0.5]],
            ],
            dtype=np.float32,
        )
        adj = SaturationAdjustment(saturation=-0.5)
        result = adj.apply(img)
        # Should produce a valid result
        assert result.shape == img.shape
        assert result.dtype == np.float32
        # All values should be in valid range
        assert np.all(result >= 0.0) and np.all(result <= 1.0)


class TestWhiteBalanceAdjustment:
    """Test white balance adjustment."""

    def test_neutral_offset_0(self):
        """Offset 0.0 (neutral daylight) should not change neutral image."""
        img = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        adj = WhiteBalanceAdjustment(temperature_offset=0.0)
        result = adj.apply(img)
        # Should remain unchanged
        assert np.allclose(result, img, atol=1e-5)

    def test_neutral_offset_0_on_colored(self):
        """Offset 0.0 should not significantly change colored image."""
        img = np.array([[[0.8, 0.5, 0.2]]], dtype=np.float32)
        adj = WhiteBalanceAdjustment(temperature_offset=0.0)
        result = adj.apply(img)
        # Should remain very close to unchanged
        assert np.allclose(result, img, atol=1e-5)

    def test_warm_offset_negative(self):
        """Negative offset should increase red/yellow, decrease blue (warmer)."""
        img = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        adj = WhiteBalanceAdjustment(temperature_offset=-2.5)  # Warm (4000K)
        result = adj.apply(img)
        # Red should increase, blue should decrease
        assert result[0, 0, 0] > result[0, 0, 2]

    def test_cool_offset_positive(self):
        """Positive offset should decrease red, increase blue (cooler)."""
        img = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        adj = WhiteBalanceAdjustment(temperature_offset=1.0)  # Cool (7500K)
        result = adj.apply(img)
        # Red should decrease, blue should increase
        assert result[0, 0, 0] < result[0, 0, 2]

    def test_minimal_change_neutral(self):
        """Offset 0.0 (neutral) should produce minimal change on any image."""
        img = np.array([[[0.5, 0.5, 0.5]]], dtype=np.float32)
        adj = WhiteBalanceAdjustment(temperature_offset=0.0)
        result = adj.apply(img)
        # Should stay identical at neutral offset
        assert np.allclose(result, img, atol=1e-5)

    def test_offset_clamping_low(self):
        """Offset below -2.0 should clamp to -2.0 behavior (4000K)."""
        img = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        adj_below = WhiteBalanceAdjustment(temperature_offset=-3.0)
        adj_min = WhiteBalanceAdjustment(temperature_offset=-2.0)
        result_below = adj_below.apply(img)
        result_min = adj_min.apply(img)
        # Should be the same (clamped)
        assert np.allclose(result_below, result_min, atol=1e-5)

    def test_offset_clamping_high(self):
        """Offset above 2.0 should clamp to 2.0 behavior (8500K)."""
        img = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        adj_above = WhiteBalanceAdjustment(temperature_offset=3.0)
        adj_max = WhiteBalanceAdjustment(temperature_offset=2.0)
        result_above = adj_above.apply(img)
        result_max = adj_max.apply(img)
        # Should be the same (clamped)
        assert np.allclose(result_above, result_max, atol=1e-5)

    def test_output_clamped_to_0_1(self):
        """Output should always be clamped to [0, 1] range."""
        img = np.array([[[1.0, 0.2, 0.1]]], dtype=np.float32)
        for offset in [-2.0, 0.0, 2.0]:
            adj = WhiteBalanceAdjustment(temperature_offset=offset)
            result = adj.apply(img)
            assert np.all(result >= 0.0)
            assert np.all(result <= 1.0)

    def test_name(self):
        """Should have correct display name."""
        adj = WhiteBalanceAdjustment(temperature_offset=0.5)
        assert adj.name == "White Balance"

    def test_to_dict(self):
        """Should serialize to dict."""
        adj = WhiteBalanceAdjustment(temperature_offset=-0.5)
        d = adj.to_dict()
        assert d["type"] == "WhiteBalanceAdjustment"
        assert d["params"]["temperature_offset"] == -0.5

    def test_from_dict(self):
        """Should deserialize from dict."""
        data = {"type": "WhiteBalanceAdjustment", "params": {"temperature_offset": -0.45}}
        adj = WhiteBalanceAdjustment.from_dict(data)
        assert adj.params["temperature_offset"] == -0.45

    def test_from_dict_legacy_temperature(self):
        """Should migrate legacy temperature format to offset."""
        # Old format: absolute temperature in Kelvin
        data = {"type": "WhiteBalanceAdjustment", "params": {"temperature": 5500.0}}
        adj = WhiteBalanceAdjustment.from_dict(data)
        # Should convert to offset: (5500 - 6500) / 1000 = -1.0
        assert adj.params["temperature_offset"] == -1.0

    def test_round_trip_dict(self):
        """Serialize and deserialize should preserve values."""
        original = WhiteBalanceAdjustment(temperature_offset=0.7)
        restored = WhiteBalanceAdjustment.from_dict(original.to_dict())
        assert restored.params["temperature_offset"] == original.params["temperature_offset"]

    def test_multi_pixel_image(self):
        """Should work on multi-pixel images."""
        # Create a 2x2 image with different colors
        img = np.array(
            [
                [[1.0, 1.0, 1.0], [0.8, 0.5, 0.2]],
                [[0.2, 0.5, 0.8], [0.5, 0.5, 0.5]],
            ],
            dtype=np.float32,
        )
        adj = WhiteBalanceAdjustment(temperature_offset=-1.5)  # Warm
        result = adj.apply(img)
        # Should produce a valid result
        assert result.shape == img.shape
        assert result.dtype == np.float32
        # All values should be in valid range
        assert np.all(result >= 0.0) and np.all(result <= 1.0)

    def test_offset_monotonicity(self):
        """Increasing offset should monotonically increase blue channel."""
        img = np.array([[[1.0, 1.0, 1.0]]], dtype=np.float32)
        results = []
        for offset in [-2.0, -1.0, 0.0, 1.0, 2.0]:
            adj = WhiteBalanceAdjustment(temperature_offset=offset)
            result = adj.apply(img)
            results.append(result[0, 0, 2])  # Blue channel
        # Blue should increase as offset increases
        for i in range(len(results) - 1):
            assert results[i] <= results[i + 1]
