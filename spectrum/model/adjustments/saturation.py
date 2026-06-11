"""
Saturation adjustment: modify color intensity without changing brightness.

Decision: Convert RGB → HSV, adjust S (saturation) channel, convert back.
Saturation range: -1.0 (fully desaturated/grayscale) to +1.0 (maximum saturation).
Default: 0.0 (no change).

Rationale: HSV is the natural color space for saturation. Operating in HSV preserves
brightness (V channel) and hue while only adjusting color intensity (S channel).
"""

from typing import Any, Dict

import numpy as np

from spectrum.model.adjustments.base import Adjustment


class SaturationAdjustment(Adjustment):
    """
    Color saturation adjustment in HSV space.

    saturation: float, range -1.0 to +1.0. Default 0.0 (no change).
      - -1.0: fully desaturated (grayscale)
      - 0.0: no change
      - +1.0: maximum saturation (S channel saturated to 1.0)
    """

    def __init__(self, saturation: float = 0.0):
        """
        Initialize saturation adjustment.

        Args:
            saturation: Range -1.0 to +1.0
        """
        super().__init__("Saturation", saturation=saturation)

    def apply(self, img: np.ndarray) -> np.ndarray:
        """
        Apply saturation adjustment by modifying HSV S channel (optimized).

        Args:
            img: float32 ndarray, shape (H, W, 3), linear light, RGB
                 Values in range [0.0, 1.0]

        Returns:
            float32 ndarray, same shape, linear light, RGB
        """
        saturation = self.params["saturation"]

        # Early return if saturation is 0 (no change)
        if saturation == 0:
            return img.copy()

        # Reshape to (N, 3) for faster operations
        height, width = img.shape[:2]
        pixels = img.reshape(-1, 3)

        # Extract channels
        r = pixels[:, 0]
        g = pixels[:, 1]
        b = pixels[:, 2]

        # RGB to HSV conversion (vectorized)
        max_val = np.maximum(np.maximum(r, g), b)
        min_val = np.minimum(np.minimum(r, g), b)
        delta = max_val - min_val

        # Value
        v = max_val

        # Saturation (safe division)
        s = np.divide(delta, max_val, where=max_val != 0, out=np.zeros_like(v))

        # Hue (vectorized, only compute where needed)
        has_color = delta != 0
        delta_safe = np.where(has_color, delta, 1.0)

        hue = np.zeros_like(v)
        h_indices = (max_val == r) & has_color
        hue[h_indices] = 60.0 * ((g[h_indices] - b[h_indices]) / delta_safe[h_indices]) % 360

        h_indices = (max_val == g) & has_color
        hue[h_indices] = 60.0 * ((b[h_indices] - r[h_indices]) / delta_safe[h_indices]) + 120

        h_indices = (max_val == b) & has_color
        hue[h_indices] = 60.0 * ((r[h_indices] - g[h_indices]) / delta_safe[h_indices]) + 240

        # Adjust saturation
        if saturation >= 0:
            s_adjusted = s + saturation * (1.0 - s)
        else:
            s_adjusted = s * (1.0 + saturation)

        s_adjusted = np.clip(s_adjusted, 0.0, 1.0)

        # HSV to RGB conversion (vectorized)
        c = v * s_adjusted
        h_prime = hue / 60.0
        x = c * (1.0 - np.abs((h_prime % 2.0) - 1.0))
        m = v - c

        # Determine sector and assign RGB values
        h_sector = np.floor(h_prime).astype(np.int32) % 6
        result_pixels = np.zeros_like(pixels)

        # Vectorized sector assignment
        sector_0 = h_sector == 0
        result_pixels[sector_0, 0] = c[sector_0] + m[sector_0]
        result_pixels[sector_0, 1] = x[sector_0] + m[sector_0]
        result_pixels[sector_0, 2] = m[sector_0]

        sector_1 = h_sector == 1
        result_pixels[sector_1, 0] = x[sector_1] + m[sector_1]
        result_pixels[sector_1, 1] = c[sector_1] + m[sector_1]
        result_pixels[sector_1, 2] = m[sector_1]

        sector_2 = h_sector == 2
        result_pixels[sector_2, 0] = m[sector_2]
        result_pixels[sector_2, 1] = c[sector_2] + m[sector_2]
        result_pixels[sector_2, 2] = x[sector_2] + m[sector_2]

        sector_3 = h_sector == 3
        result_pixels[sector_3, 0] = m[sector_3]
        result_pixels[sector_3, 1] = x[sector_3] + m[sector_3]
        result_pixels[sector_3, 2] = c[sector_3] + m[sector_3]

        sector_4 = h_sector == 4
        result_pixels[sector_4, 0] = x[sector_4] + m[sector_4]
        result_pixels[sector_4, 1] = m[sector_4]
        result_pixels[sector_4, 2] = c[sector_4] + m[sector_4]

        sector_5 = h_sector == 5
        result_pixels[sector_5, 0] = c[sector_5] + m[sector_5]
        result_pixels[sector_5, 1] = m[sector_5]
        result_pixels[sector_5, 2] = x[sector_5] + m[sector_5]

        # For grayscale pixels (s == 0), set all channels to v
        gray_mask = s == 0
        result_pixels[gray_mask] = np.stack([v[gray_mask]] * 3, axis=1)

        result_pixels = np.clip(result_pixels, 0.0, 1.0)
        return result_pixels.reshape(height, width, 3).astype(np.float32)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict."""
        return {
            "type": "SaturationAdjustment",
            "params": self.params.copy(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SaturationAdjustment":
        """Deserialize from dict."""
        params = data.get("params", {})
        return cls(saturation=params.get("saturation", 0.0))
