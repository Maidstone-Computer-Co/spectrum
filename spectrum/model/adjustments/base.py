"""
Base class for image adjustments.

Decision: Using ABC + abstract methods to define the contract.
Every Adjustment must implement apply(), to_dict(), and from_dict().
The base class enforces the interface and documents expected behavior.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict

import numpy as np


class Adjustment(ABC):
    """
    Abstract base class for all image adjustments.

    An Adjustment is a named, parameterised, pure function from image to image.

    Attributes:
        name: Human-readable label shown in the layer list
        params: Dict of current parameter values, e.g. {"exposure": 0.5}
    """

    def __init__(self, name: str, **params):
        """
        Initialize adjustment with a name and parameters.

        Args:
            name: Display name for this adjustment
            **params: Keyword arguments become self.params dict
        """
        self.name = name
        self.params = params

    @abstractmethod
    def apply(self, img: np.ndarray) -> np.ndarray:
        """
        Apply adjustment to image. Pure function (no side effects, no mutation).

        Args:
            img: float32 ndarray, shape (H, W, 3), linear light, RGB

        Returns:
            float32 ndarray of same shape, linear light, RGB
        """
        pass

    @abstractmethod
    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize adjustment to dict for undo history / project save.

        Returns:
            Dict with at least "type" (class name) and "params"
        """
        pass

    @classmethod
    @abstractmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Adjustment":
        """
        Deserialize adjustment from dict.

        Args:
            data: Dict as returned by to_dict()

        Returns:
            New Adjustment instance
        """
        pass
