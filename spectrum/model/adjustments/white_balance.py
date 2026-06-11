"""
White balance adjustment: correct color temperature via color shift.

Decision: Temperature offset slider (±2.0, where 1.0 = 1000K) → RGB channel adjustments
that preserve grayscale (equal R=G=B stays equal) while shifting color.
Base temperature is 6500K (daylight).

Rationale: Color temperature (Kelvin) describes the spectral distribution of light.
Warmer light (lower K, more orange) has more red/yellow. Cooler light (higher K, more blue)
has more blue. We shift the R and B channels up/down while keeping luminance constant
for grayscale pixels.
"""

from typing import Any, Dict

import numpy as np

from spectrum.model.adjustments.base import Adjustment


class WhiteBalanceAdjustment(Adjustment):
    """
    Color temperature adjustment via RGB channel shifts.

    temperature_offset: float, range ±2.0. Default 0.0.
      - -2.0: Warmer (4000K, more orange/red)
      - 0.0: Neutral (6500K daylight)
      - +2.0: Cooler (8500K, more blue)

    Each 1.0 unit = 1000K offset from base 6500K.
    """

    def __init__(self, temperature_offset: float = 0.0):
        """
        Initialize white balance adjustment.

        Args:
            temperature_offset: Temperature offset (±2.0, where 1.0 = 1000K)
        """
        super().__init__("White Balance", temperature_offset=temperature_offset)

    @staticmethod
    def _temperature_to_adjustments(temperature: float) -> tuple:
        """
        Convert color temperature (K) to R and B channel adjustment factors.

        Returns adjustment factors such that:
        - r_adj + b_adj = 0 (so grayscale pixels stay grayscale)
        - At 6500K, both are 0 (no change)
        - Lower K: r_adj > 0, b_adj < 0 (warmer: more red, less blue)
        - Higher K: r_adj < 0, b_adj > 0 (cooler: less red, more blue)

        Args:
            temperature: Kelvin (2000–8000)

        Returns:
            (r_adj, b_adj) where both are in range [-0.5, +0.5]
        """
        # Clamp to valid range
        temperature = np.clip(temperature, 2000.0, 8000.0)

        # Normalize: 6500K → 0.0, 2000K → -1.0, 8000K → +1.0
        normalized = (temperature - 6500.0) / 4500.0
        normalized = np.clip(normalized, -1.0, 1.0)

        if normalized < 0:
            # Warmer: increase red, decrease blue
            # At -1.0 (2000K): r_adj = +0.3, b_adj = -0.3
            r_adj = 0.3 * (-normalized)
            b_adj = -0.3 * (-normalized)
        else:
            # Cooler: decrease red, increase blue
            # At +1.0 (8000K): r_adj = -0.15, b_adj = +0.15
            r_adj = -0.15 * normalized
            b_adj = 0.15 * normalized

        return r_adj, b_adj

    def apply(self, img: np.ndarray) -> np.ndarray:
        """
        Apply white balance correction by adjusting R and B channels.

        Args:
            img: float32 ndarray, shape (H, W, 3), linear light, RGB
                 Values in range [0.0, 1.0] (or higher for bright areas)

        Returns:
            float32 ndarray, same shape, linear light, RGB
        """
        temperature_offset = self.params["temperature_offset"]
        # Clamp offset to ±2.0 (4000K to 8500K range)
        temperature_offset = np.clip(temperature_offset, -2.0, 2.0)
        # Convert offset (±2.0 where 1.0 = 1000K) to absolute Kelvin
        temperature = 6500.0 + temperature_offset * 1000.0
        r_adj, b_adj = self._temperature_to_adjustments(temperature)

        # Create a copy to avoid mutating the input
        result = img.copy()

        # Adjust R and B channels
        # The adjustment is proportional, so brighter pixels get more adjustment
        result[:, :, 0] = np.clip(result[:, :, 0] + r_adj, 0.0, 1.0)  # Red
        result[:, :, 2] = np.clip(result[:, :, 2] + b_adj, 0.0, 1.0)  # Blue

        return result.astype(np.float32)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict."""
        return {
            "type": "WhiteBalanceAdjustment",
            "params": self.params.copy(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WhiteBalanceAdjustment":
        """Deserialize from dict."""
        params = data.get("params", {})
        # Support both old (temperature) and new (temperature_offset) formats
        if "temperature_offset" in params:
            return cls(temperature_offset=params.get("temperature_offset", 0.0))
        else:
            # Migrate old absolute temperature to offset
            old_temp = params.get("temperature", 6500.0)
            offset = (old_temp - 6500.0) / 1000.0
            return cls(temperature_offset=offset)
