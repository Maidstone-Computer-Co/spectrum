"""
Image model: manages original, adjustment stack, rendering, and undo/redo history.

Decision: ImageModel is the single source of truth. All mutations go through
push/remove/update, which automatically manage history and re-rendering.

Undo/Redo model: Stack-based with database persistence (if ImageRecord provided).
Every mutating operation increments stack_version and saves adjustments to DB.
Undo/Redo navigates versions without deleting history. Full history across sessions.

Rendering: Lazy + cached. rendered is None until first render() call.
Every mutation triggers render(). render() is idempotent and safe to call
repeatedly (uses pipeline.run_pipeline which never mutates original).
"""

from typing import TYPE_CHECKING, Any, Dict, List, Optional

import numpy as np
from PIL import Image as PILImage

from spectrum.model.adjustments.base import Adjustment
from spectrum.model.pipeline import run_pipeline

if TYPE_CHECKING:
    from spectrum.db.models import ImageRecord


class ImageModel:
    """
    Manages image state: original, adjustment stack, rendering, undo/redo.

    Attributes:
        original: float32 ndarray, shape (H, W, 3), linear light, RGB. Immutable.
        preview: Optional downscaled version of original for faster preview rendering.
            Created if original is much larger than display window.
        stack: List[Adjustment], applied in order to produce rendered.
        rendered: float32 ndarray, cached result of run_pipeline(source, stack).
            Uses preview if available, otherwise uses original.
        _current_version: Current stack version (0 = no edits, increments on each change).
        _image_record: Optional ImageRecord for database persistence. If provided,
            all changes are persisted to DB automatically.
    """

    # Default window size if not specified (typical HD)
    DEFAULT_WINDOW_WIDTH = 1920
    DEFAULT_WINDOW_HEIGHT = 1080

    # Scale factor: preview targets this multiple of window size
    # (e.g., 2.0 means preview is 2x larger than window for quality)
    PREVIEW_SCALE_FACTOR = 2.0

    def __init__(
        self,
        original: np.ndarray,
        image_record: Optional["ImageRecord"] = None,
        window_width: Optional[int] = None,
        window_height: Optional[int] = None,
    ):
        """
        Initialize model with original image.

        Args:
            original: float32 ndarray, shape (H, W, 3), linear light.
            image_record: Optional ImageRecord for database persistence.
            window_width: Width of display window in pixels (for dynamic preview sizing).
                If not provided, defaults to DEFAULT_WINDOW_WIDTH.
            window_height: Height of display window in pixels (for dynamic preview sizing).
                If not provided, defaults to DEFAULT_WINDOW_HEIGHT.

        Raises:
            ValueError: If original is wrong dtype or shape.
        """
        if original.dtype != np.float32:
            raise ValueError(f"original must be float32, got {original.dtype}")
        if len(original.shape) != 3 or original.shape[2] != 3:
            raise ValueError(f"original must be (H, W, 3), got {original.shape}")

        self.original = original
        self.window_width = window_width or self.DEFAULT_WINDOW_WIDTH
        self.window_height = window_height or self.DEFAULT_WINDOW_HEIGHT
        self.preview = self._create_preview(original)
        self.stack: List[Adjustment] = []
        self.rendered: Optional[np.ndarray] = None
        self._current_version = 0
        self._image_record = image_record

    def _create_preview(self, original: np.ndarray) -> Optional[np.ndarray]:
        """
        Create downscaled preview if original is much larger than display window.

        Calculates a dynamic threshold based on window size and PREVIEW_SCALE_FACTOR.
        If original longest dimension exceeds (window longest dimension * scale factor),
        downscale proportionally to fit that threshold. Uses high-quality PIL resampling.

        Args:
            original: float32 ndarray, shape (H, W, 3), linear light.

        Returns:
            Downscaled float32 ndarray, or None if no downscaling needed.
        """
        h, w = original.shape[:2]
        img_max_dim = max(h, w)

        # Calculate dynamic threshold based on window size
        window_max_dim = max(self.window_width, self.window_height)
        threshold = int(window_max_dim * self.PREVIEW_SCALE_FACTOR)

        # No preview needed if image is already small relative to window
        if img_max_dim <= threshold:
            return None

        # Calculate scale factor to fit within threshold
        scale = threshold / img_max_dim
        new_h = max(1, int(h * scale))
        new_w = max(1, int(w * scale))

        # Convert to PIL, resize, convert back
        # Note: original is linear float32, so we preserve that through resize
        pil_img = PILImage.fromarray((original * 255).astype(np.uint8), mode="RGB")
        pil_img = pil_img.resize((new_w, new_h), PILImage.Resampling.LANCZOS)
        preview = np.asarray(pil_img, dtype=np.float32) / 255.0

        return preview

    def set_window_size(self, width: int, height: int) -> None:
        """
        Update display window size and recalculate preview if needed.

        If window size changes significantly, the preview will be recreated
        to optimize for the new display size.

        Args:
            width: Window width in pixels.
            height: Window height in pixels.
        """
        if width <= 0 or height <= 0:
            return

        old_threshold = int(max(self.window_width, self.window_height) * self.PREVIEW_SCALE_FACTOR)
        self.window_width = width
        self.window_height = height
        new_threshold = int(max(width, height) * self.PREVIEW_SCALE_FACTOR)

        # Recalculate preview if threshold changed significantly (>10%)
        if abs(new_threshold - old_threshold) / old_threshold > 0.1:
            self.preview = self._create_preview(self.original)

    def render(self) -> np.ndarray:
        """
        Re-render image from source (preview or original) + stack. Cache result.

        Safe to call repeatedly; very cheap if nothing changed.
        Uses preview if available for faster rendering.

        Returns:
            float32 ndarray, shape (H, W, 3), linear light.
        """
        source = self.preview if self.preview is not None else self.original
        self.rendered = run_pipeline(source, self.stack)
        return self.rendered

    def push(self, adjustment: Adjustment) -> None:
        """
        Append adjustment to stack. Persist to DB (if available), then re-render.

        Args:
            adjustment: Adjustment instance to add.
        """
        # Append to stack
        self.stack.append(adjustment)

        # Increment version and persist to DB
        self._commit_version()

        # Re-render
        self.render()

    def remove(self, index: int) -> None:
        """
        Delete adjustment at index. Persist to DB (if available), then re-render.

        Args:
            index: Index in stack to remove (0-indexed).

        Raises:
            IndexError: If index out of range.
        """
        if not 0 <= index < len(self.stack):
            raise IndexError(f"index {index} out of range [0, {len(self.stack)})")

        # Remove from stack
        del self.stack[index]

        # Increment version and persist to DB
        self._commit_version()

        # Re-render
        self.render()

    def update(self, index: int, params: Dict[str, Any]) -> None:
        """
        Update adjustment parameters. Persist to DB (if available), then re-render.

        Args:
            index: Index in stack to update.
            params: Dict of parameters to update (merged with existing).

        Raises:
            IndexError: If index out of range.
        """
        if not 0 <= index < len(self.stack):
            raise IndexError(f"index {index} out of range [0, {len(self.stack)})")

        # Update params
        self.stack[index].params.update(params)

        # Increment version and persist to DB
        self._commit_version()

        # Re-render
        self.render()

    def undo(self) -> bool:
        """
        Decrement version to restore previous state.

        Returns:
            True if undo succeeded, False if at version 0 or no history available.
        """
        if not self._image_record:
            # No DB: can't undo without history
            return False

        # Query DB for all versions (excludes version 0)
        history = self._image_record.get_adjustment_history()

        # If at version 0, can't undo further
        if self._current_version == 0:
            return False

        # If we're at a version in history, go back one
        if self._current_version in history:
            curr_idx = history.index(self._current_version)
            if curr_idx == 0:
                # Go back to version 0 (no edits)
                self._load_version(0)
                return True
            else:
                # Go to previous version in history
                new_version = history[curr_idx - 1]
                self._load_version(new_version)
                return True

        # If current version not in history, can't undo
        return False

    def redo(self) -> bool:
        """
        Increment version to restore next state.

        Returns:
            True if redo succeeded, False if at latest version or no history available.
        """
        if not self._image_record:
            # No DB: can't redo without history
            return False

        # Query DB for all versions (excludes version 0)
        history = self._image_record.get_adjustment_history()
        if not history:
            return False

        # If at version 0, go to first version in history
        if self._current_version == 0:
            self._load_version(history[0])
            return True

        # If we're at a version in history, go forward one
        if self._current_version in history:
            curr_idx = history.index(self._current_version)
            if curr_idx >= len(history) - 1:
                # Already at latest, can't redo
                return False
            else:
                # Go to next version in history
                new_version = history[curr_idx + 1]
                self._load_version(new_version)
                return True

        # If current version not in history, can't redo
        return False

    def _commit_version(self) -> None:
        """Save current stack as new version to DB (if available)."""
        if not self._image_record:
            return

        new_version = self._current_version + 1
        stack_dicts = [adj.to_dict() for adj in self.stack]
        self._image_record.save_adjustments(stack_dicts, new_version=new_version)
        self._current_version = new_version

    def _load_version(self, version: int) -> None:
        """Load stack from specified version (DB-backed)."""
        if not self._image_record:
            raise RuntimeError("Cannot load version without ImageRecord")

        # Manually set version and load from DB
        self._image_record.current_stack_version = version
        self._current_version = version

        # Load adjustments for this version
        if version == 0:
            # Version 0 is the initial state (no adjustments)
            self.stack = []
        else:
            adj_dicts = self._image_record.load_adjustments()
            self._restore_from_dicts(adj_dicts)

        self.render()

    def _restore_from_dicts(self, stack_dicts: List[Dict[str, Any]]) -> None:
        """
        Restore stack from list of adjustment dicts.

        Registry maps type strings to Adjustment classes for deserialization.
        """
        from spectrum.model.adjustments import (
            TiltAdjustment,
            CropAdjustment,
            ExposureAdjustment,
            ContrastAdjustment,
            SaturationAdjustment,
            WhiteBalanceAdjustment,
        )

        registry = {
            "TiltAdjustment": TiltAdjustment,
            "CropAdjustment": CropAdjustment,
            "ExposureAdjustment": ExposureAdjustment,
            "ContrastAdjustment": ContrastAdjustment,
            "SaturationAdjustment": SaturationAdjustment,
            "WhiteBalanceAdjustment": WhiteBalanceAdjustment,
        }

        self.stack = []
        for d in stack_dicts:
            adj_type = d.get("type")
            if adj_type not in registry:
                raise ValueError(f"Unknown adjustment type: {adj_type}")
            adj_class = registry[adj_type]
            self.stack.append(adj_class.from_dict(d))

    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize model state to dict for project save.

        Returns:
            Dict with "original_shape", "stack" (list of adjustment dicts).
            Note: original image data is not included (loaded separately).
        """
        return {
            "original_shape": self.original.shape,
            "stack": [adj.to_dict() for adj in self.stack],
        }

    @classmethod
    def from_dict(
        cls,
        data: Dict[str, Any],
        original: np.ndarray,
        image_record: Optional["ImageRecord"] = None,
        window_width: Optional[int] = None,
        window_height: Optional[int] = None,
    ) -> "ImageModel":
        """
        Restore model from dict + original image.

        Args:
            data: Dict as returned by to_dict().
            original: float32 ndarray, shape (H, W, 3).
            image_record: Optional ImageRecord for database persistence.
            window_width: Width of display window for preview sizing.
            window_height: Height of display window for preview sizing.

        Returns:
            New ImageModel instance with preview cached if needed.
        """
        model = cls(
            original,
            image_record=image_record,
            window_width=window_width,
            window_height=window_height,
        )

        # Restore stack from dicts
        stack_dicts = data.get("stack", [])
        model._restore_from_dicts(stack_dicts)

        # If image_record provided, set version from record
        if image_record:
            model._current_version = image_record.current_stack_version

        # Render (using preview if available)
        model.render()

        return model
