"""
Color space conversions: sRGB ↔ Linear light.

Decision: Using approximate gamma (2.2) for v0.1 rather than IEC 61966-2-1.
Rationale: Sufficient accuracy, simpler code, can swap in later without changing API.
Trade-off: Shadows may be very slightly more accurate with piecewise formula, but
difference is imperceptible to users in v0.1.
"""

import numpy as np


def srgb_to_linear(srgb_uint8: np.ndarray) -> np.ndarray:
    """
    Convert sRGB uint8 (0–255) to linear light float32 (0.0–1.0).

    Args:
        srgb_uint8: ndarray of shape (H, W, 3) or (H, W, 4) with dtype uint8

    Returns:
        ndarray of same shape, dtype float32, values in [0.0, 1.0]
        Linear light RGB (or RGBA if input is RGBA)
    """
    # Convert to float [0, 1]
    srgb_float = srgb_uint8.astype(np.float32) / 255.0

    # Apply gamma = 2.2
    linear = srgb_float**2.2

    return linear


def linear_to_srgb(linear: np.ndarray) -> np.ndarray:
    """
    Convert linear light float32 (0.0–1.0) to sRGB uint8 (0–255).

    Args:
        linear: ndarray of shape (H, W, 3) or (H, W, 4) with dtype float32

    Returns:
        ndarray of same shape, dtype uint8, values in [0, 255]
        sRGB uint8 (or RGBA if input is RGBA)
    """
    # Clip to [0, 1] to handle out-of-gamut values
    clipped = np.clip(linear, 0.0, 1.0)

    # Apply inverse gamma = 1/2.2
    srgb_float = clipped ** (1.0 / 2.2)

    # Convert to uint8 [0, 255]
    srgb_uint8 = (srgb_float * 255.0).astype(np.uint8)

    return srgb_uint8
