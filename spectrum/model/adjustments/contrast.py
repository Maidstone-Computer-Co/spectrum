"""Contrast adjustment: increase/decrease tonal separation."""

from typing import Any, Dict

import numpy as np

from spectrum.model.adjustments.base import Adjustment


class ContrastAdjustment(Adjustment):
    """
    Contrast adjustment (linear light).

    contrast: float, range -100 to +100.

    Uses a luminance-driven generalized log-logistic curve. This gives a
    smooth S-curve for positive contrast and the inverse behavior for negative
    contrast, while scaling RGB uniformly to better preserve hue.
    """

    def __init__(self, contrast: float = 0.0):
        """
        Initialize contrast adjustment.

        Args:
            contrast: Range -100 (flatten) to +100 (increase separation)
        """
        super().__init__("Contrast", contrast=contrast)

    def apply(self, img: np.ndarray) -> np.ndarray:
        """
        Apply contrast adjustment using a luminance-based S-curve.

        Args:
            img: float32 ndarray, shape (H, W, 3), linear light

        Returns:
            float32 ndarray, same shape, linear light, contrast adjusted
        """
        contrast = self.params["contrast"]

        if contrast == 0:
            return img

        contrast = max(-100.0, min(float(contrast), 100.0))
        effective_contrast = contrast * 0.5 if contrast < 0 else contrast
        exponent = 2.0 ** (effective_contrast / 50.0)

        if contrast < 0:
            curve_input = np.clip(img, 0.0, 1.0)
            adjusted = self._log_logistic_curve(curve_input, exponent)
            compression = -effective_contrast / 100.0
            return adjusted * (1.0 - compression) + 0.5 * compression

        luminance = (img[..., 0] * 0.2126 + img[..., 1] * 0.7152 + img[..., 2] * 0.0722).astype(
            img.dtype, copy=False
        )

        eps = np.array(1e-6, dtype=img.dtype)
        curve_input = np.clip(luminance, eps, 1.0 - eps)
        adjusted_luminance = self._log_logistic_curve(curve_input, exponent)

        gray = adjusted_luminance[..., np.newaxis]
        scale = np.ones_like(luminance)
        np.divide(adjusted_luminance, luminance, out=scale, where=luminance > eps)
        adjusted = img * scale[..., np.newaxis]

        grayscale = np.max(img, axis=-1) - np.min(img, axis=-1) <= eps
        adjusted = np.where(grayscale[..., np.newaxis], gray, adjusted)
        return adjusted

    @staticmethod
    def _log_logistic_curve(values: np.ndarray, exponent: float) -> np.ndarray:
        """Apply a generalized log-logistic curve around middle gray."""
        raised = values**exponent
        inverse_raised = (1.0 - values) ** exponent
        return raised / (raised + inverse_raised)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict."""
        return {
            "type": "ContrastAdjustment",
            "params": self.params.copy(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ContrastAdjustment":
        """Deserialize from dict."""
        params = data.get("params", {})
        return cls(contrast=params.get("contrast", 0.0))
