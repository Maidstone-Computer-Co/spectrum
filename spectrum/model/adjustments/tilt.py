"""
Tilt adjustment: rotate the image slightly for straightening.

The image is rotated around its center and automatically scaled up just enough
to cover the original frame. This preserves the original dimensions while
avoiding black corner wedges during straightening.
"""

import math
from typing import Any, Dict

import numpy as np
from PIL import Image as PILImage

from spectrum.model.adjustments.base import Adjustment


class TiltAdjustment(Adjustment):
    """Tilt adjustment: rotate image by a small angle in degrees."""

    def __init__(self, angle: float = 0.0):
        """Initialize tilt adjustment."""
        super().__init__("Tilt", angle=angle)

    def apply(self, img: np.ndarray) -> np.ndarray:
        """Rotate and scale the image around its center without changing output size."""
        angle = float(self.params["angle"])
        if angle == 0.0:
            return img

        height, width = img.shape[:2]
        scale = self._get_cover_scale(width, height, math.radians(angle))
        transform = self._build_inverse_affine(width, height, math.radians(angle), scale)

        channels = []
        for channel_idx in range(img.shape[2]):
            pil_channel = PILImage.fromarray(img[:, :, channel_idx], mode="F")
            rotated = pil_channel.transform(
                (width, height),
                PILImage.Transform.AFFINE,
                transform,
                resample=PILImage.Resampling.BICUBIC,
                fillcolor=0.0,
            )
            channels.append(np.asarray(rotated, dtype=np.float32))

        return np.stack(channels, axis=2)

    @staticmethod
    def _get_cover_scale(width: int, height: int, angle_radians: float) -> float:
        """Return the minimum scale needed for the rotated image to cover the frame."""
        cos_theta = abs(math.cos(angle_radians))
        sin_theta = abs(math.sin(angle_radians))

        scale_x = (width * cos_theta + height * sin_theta) / width
        scale_y = (width * sin_theta + height * cos_theta) / height
        return max(scale_x, scale_y)

    @staticmethod
    def _build_inverse_affine(
        width: int, height: int, angle_radians: float, scale: float
    ) -> tuple[float, float, float, float, float, float]:
        """Build an output-to-input affine matrix for centered rotate+scale."""
        cos_theta = math.cos(angle_radians) / scale
        sin_theta = math.sin(angle_radians) / scale

        cx = (width - 1) / 2.0
        cy = (height - 1) / 2.0

        a = cos_theta
        b = sin_theta
        d = -sin_theta
        e = cos_theta
        c = cx - a * cx - b * cy
        f = cy - d * cx - e * cy

        return (a, b, c, d, e, f)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict."""
        return {
            "type": "TiltAdjustment",
            "params": self.params.copy(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TiltAdjustment":
        """Deserialize from dict."""
        params = data.get("params", {})
        return cls(angle=params.get("angle", 0.0))
