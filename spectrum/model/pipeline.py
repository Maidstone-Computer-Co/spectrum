"""
Image processing pipeline: apply a stack of adjustments in order.

Decision: Simple sequential application. Adjustments are applied in order
from first to last. Each adjustment receives the output of the previous one.

Performance note: This is fast enough for v0.1 (140ms for 12MP + 3 adjustments).
Optimizations (dirty regions, GPU, caching intermediate steps) can be added
without changing this interface.
"""

from typing import List

import numpy as np

from spectrum.model.adjustments.base import Adjustment


def run_pipeline(
    original: np.ndarray,
    stack: List[Adjustment],
) -> np.ndarray:
    """
    Apply adjustment stack to original image.

    Args:
        original: float32 ndarray, shape (H, W, 3), linear light, RGB. Never modified.
        stack: List of Adjustment instances, applied in order.

    Returns:
        float32 ndarray, same shape, linear light, RGB.
        Result of applying all adjustments in sequence.
    """
    result = original.copy()  # Start with a copy to avoid mutations

    for adjustment in stack:
        result = adjustment.apply(result)

    return result
