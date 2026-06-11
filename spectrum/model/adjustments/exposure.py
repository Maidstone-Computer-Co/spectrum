"""
Exposure adjustment: brighten/darken image in linear light.

Decision: Exposure measured in stops (powers of 2), range ±3.0.
Rationale: Photographers are familiar with stops; ±3 stops is ±8x brightness,
a practical range for typical editing. Formula: output = input * 2^exposure.
"""

from typing import Any, Dict

import numpy as np

from spectrum.model.adjustments.base import Adjustment


class ExposureAdjustment(Adjustment):
    """
    Brightness adjustment in stops (linear light).

    exposure: float, ±3.0 stops. Output intensity = input * 2^exposure.
    """

    def __init__(self, exposure: float = 0.0):
        """
        Initialize exposure adjustment.

        Args:
            exposure: Stops (range typically -3.0 to +3.0)
        """
        super().__init__("Exposure", exposure=exposure)

    def apply(self, img: np.ndarray) -> np.ndarray:
        """
        Apply exposure adjustment by multiplying linear RGB by 2^exposure.

        Args:
            img: float32 ndarray, shape (H, W, 3), linear light

        Returns:
            float32 ndarray, same shape, linear light, brightness adjusted
        """
        exposure = self.params["exposure"]
        multiplier = 2.0**exposure
        return img * multiplier

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict."""
        return {
            "type": "ExposureAdjustment",
            "params": self.params.copy(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExposureAdjustment":
        """Deserialize from dict."""
        params = data.get("params", {})
        return cls(exposure=params.get("exposure", 0.0))
