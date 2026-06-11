"""
Crop adjustment: remove edges from image.

Decision: Crop region is stored as (top, left, height, width) in normalized
coordinates (0.0 to 1.0) relative to original image dimensions. This is
independent of display zoom and survives image reloads.

Normalization simplifies persistence and allows the crop to scale with
image resolution changes.
"""

from typing import Any, Dict

import numpy as np

from spectrum.model.adjustments.base import Adjustment


class CropAdjustment(Adjustment):
    """
    Crop adjustment: extract a rectangular region from the image.

    Crop region stored as normalized coordinates (0.0 to 1.0):
    - top: fraction of height from top edge
    - left: fraction of width from left edge
    - height: fraction of image height to keep
    - width: fraction of image width to keep
    """

    def __init__(
        self,
        top: float = 0.0,
        left: float = 0.0,
        height: float = 1.0,
        width: float = 1.0,
    ):
        """
        Initialize crop adjustment.

        Args:
            top: Top edge as fraction of image height (0.0 to 1.0)
            left: Left edge as fraction of image width (0.0 to 1.0)
            height: Height of crop region as fraction (0.0 to 1.0)
            width: Width of crop region as fraction (0.0 to 1.0)
        """
        super().__init__(
            "Crop",
            top=top,
            left=left,
            height=height,
            width=width,
        )

    def apply(self, img: np.ndarray) -> np.ndarray:
        """
        Apply crop to image.

        Args:
            img: float32 ndarray, shape (H, W, 3), linear light

        Returns:
            float32 ndarray, cropped region, linear light
        """
        h, w = img.shape[:2]

        # Convert normalized coords to pixel coords
        top_px = int(self.params["top"] * h)
        left_px = int(self.params["left"] * w)
        height_px = int(self.params["height"] * h)
        width_px = int(self.params["width"] * w)

        # Clamp to image bounds
        top_px = max(0, min(top_px, h - 1))
        left_px = max(0, min(left_px, w - 1))
        height_px = max(1, min(height_px, h - top_px))
        width_px = max(1, min(width_px, w - left_px))

        # Extract region
        return img[top_px : top_px + height_px, left_px : left_px + width_px, :]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict."""
        return {
            "type": "CropAdjustment",
            "params": self.params.copy(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CropAdjustment":
        """Deserialize from dict."""
        params = data.get("params", {})
        return cls(
            top=params.get("top", 0.0),
            left=params.get("left", 0.0),
            height=params.get("height", 1.0),
            width=params.get("width", 1.0),
        )
