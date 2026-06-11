"""Image canvas widget for displaying the rendered image."""

from typing import Optional, Tuple

import numpy as np
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPixmap, QImage, QPainter, QColor, QPen
from PySide6.QtCore import Qt, Signal

from spectrum.model.image_model import ImageModel
from spectrum.model.color import linear_to_srgb


class ImageCanvas(QWidget):
    """Display rendered image with fit-to-window scaling and crop mode support."""

    crop_changed = Signal(float, float, float, float)

    def __init__(self, model: Optional[ImageModel]):
        """
        Initialize canvas.

        Args:
            model: ImageModel instance.
        """
        super().__init__()
        self.model = model
        self.pixmap = None
        self.setStyleSheet("background-color: #222;")

        # Crop mode state
        self.crop_mode = False
        self.crop_top = 0.0
        self.crop_left = 0.0
        self.crop_height = 1.0
        self.crop_width = 1.0

        # Drag state
        self.dragging = False
        self.drag_start_x = None
        self.drag_start_y = None
        self.drag_end_x = None
        self.drag_end_y = None

        # Handle dragging state
        self.dragging_handle = None  # "move", "tl", "tr", "bl", "br", "t", "b", "l", "r"
        self.handle_drag_start_crop = None
        self.handle_drag_start_point = None
        self.handle_size = 8  # pixels

        # Display geometry (cached in paintEvent)
        self.display_x = 0
        self.display_y = 0
        self.display_width = 0
        self.display_height = 0

        # Aspect ratio for crop (None = free)
        self._aspect_ratio = None
        self._alignment_grid_visible = False

        if model:
            self.update_display()

    def get_native_aspect_ratio(self):
        """Return the native aspect ratio (width/height) of the current image, or None if unknown."""
        if self.model and self.model.rendered is not None:
            h, w = self.model.rendered.shape[:2]
            if h > 0:
                return w / h
        return None

    def set_aspect_ratio(self, aspect):
        """Set the enforced aspect ratio for crop selection (None for free)."""
        self._aspect_ratio = aspect

    def _get_normalized_aspect_ratio(self) -> Optional[float]:
        """Convert pixel-space aspect ratio to normalized crop-space aspect ratio."""
        if not self._aspect_ratio:
            return None

        native_aspect = self.get_native_aspect_ratio()
        if not native_aspect:
            return self._aspect_ratio

        return self._aspect_ratio / native_aspect

    def set_crop_mode(self, enabled: bool) -> None:
        """Enter/exit crop mode."""
        self.crop_mode = enabled
        self.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.update()

    def set_crop_rect(self, top: float, left: float, height: float, width: float) -> None:
        """Set crop region programmatically."""
        self.crop_top = max(0.0, min(top, 1.0))
        self.crop_left = max(0.0, min(left, 1.0))
        self.crop_height = max(0.01, min(height, 1.0 - self.crop_top))
        self.crop_width = max(0.01, min(width, 1.0 - self.crop_left))
        self.update()

    def get_crop_rect(self) -> Tuple[float, float, float, float]:
        """Get current crop region."""
        return (self.crop_top, self.crop_left, self.crop_height, self.crop_width)

    def set_alignment_grid_visible(self, visible: bool) -> None:
        """Show or hide the temporary alignment grid overlay."""
        if self._alignment_grid_visible == visible:
            return
        self._alignment_grid_visible = visible
        self.update()

    def update_display(self) -> None:
        """Render model.rendered to pixmap and trigger repaint."""
        if self.model is None or self.model.rendered is None:
            self.pixmap = None
            self.update()
            return

        # Convert linear float32 to sRGB uint8
        rendered_srgb = linear_to_srgb(self.model.rendered)

        # Ensure proper memory layout and byte order
        rendered_uint8 = np.ascontiguousarray(rendered_srgb)

        # Convert to QPixmap using PIL for reliable color handling
        from PIL import Image as PILImage

        h, w = rendered_uint8.shape[:2]
        pil_img = PILImage.fromarray(rendered_uint8, mode="RGB")
        pil_data = pil_img.tobytes()

        q_img = QImage(
            pil_data,
            w,
            h,
            3 * w,
            QImage.Format.Format_RGB888,
        )
        self.pixmap = QPixmap.fromImage(q_img)
        self.update()

    def mousePressEvent(self, event):
        """Start drag selection or handle adjustment in crop mode."""
        if not self.crop_mode or self.pixmap is None:
            return

        # Check if clicking on a handle
        handle = self._get_handle_at_point(event.x(), event.y())
        if handle:
            self.dragging_handle = handle
            self.handle_drag_start_crop = (
                self.crop_top,
                self.crop_left,
                self.crop_height,
                self.crop_width,
            )
            self.handle_drag_start_point = self._screen_to_normalized(event.x(), event.y())
            return

        norm_x, norm_y = self._screen_to_normalized(event.x(), event.y())
        if self._point_in_crop_rect(norm_x, norm_y):
            self.dragging_handle = "move"
            self.handle_drag_start_crop = (
                self.crop_top,
                self.crop_left,
                self.crop_height,
                self.crop_width,
            )
            self.handle_drag_start_point = (norm_x, norm_y)
            return

        # Otherwise start selection
        self.dragging = True
        aspect = self._get_normalized_aspect_ratio()
        self.drag_start_x = norm_x
        self.drag_start_y = norm_y
        if aspect:
            # Start with a minimal box of the correct aspect ratio
            # Default direction: down and right
            min_size = 0.05  # 5% of image as minimal size
            if aspect >= 1.0:
                width = min_size
                height = min_size / aspect
            else:
                height = min_size
                width = min_size * aspect
            self.drag_end_x = norm_x + width
            self.drag_end_y = norm_y + height
        else:
            self.drag_end_x = norm_x
            self.drag_end_y = norm_y

    def mouseMoveEvent(self, event):
        """Update drag selection or handle position."""
        aspect = self._get_normalized_aspect_ratio()
        if self.dragging_handle and self.handle_drag_start_crop:
            norm_x, norm_y = self._screen_to_normalized(event.x(), event.y())
            start_top, start_left, start_height, start_width = self.handle_drag_start_crop
            new_top, new_left, new_height, new_width = self._drag_crop_rect(
                self.dragging_handle,
                norm_x,
                norm_y,
                start_top,
                start_left,
                start_height,
                start_width,
                aspect,
            )

            self.crop_top = new_top
            self.crop_left = new_left
            self.crop_height = new_height
            self.crop_width = new_width

            self.crop_changed.emit(self.crop_top, self.crop_left, self.crop_height, self.crop_width)
            self.update()
        elif self.dragging and self.crop_mode:
            # Selection dragging
            norm_x, norm_y = self._screen_to_normalized(event.x(), event.y())
            if aspect:
                dx = norm_x - self.drag_start_x
                dy = norm_y - self.drag_start_y
                # Determine drag direction
                if abs(dx) > abs(dy):
                    width = abs(dx)
                    height = width / aspect
                    width *= 1 if dx >= 0 else -1
                    height *= 1 if dy >= 0 else -1
                else:
                    height = abs(dy)
                    width = height * aspect
                    height *= 1 if dy >= 0 else -1
                    width *= 1 if dx >= 0 else -1
                # Clamp to bounds while preserving aspect
                new_left = self.drag_start_x if width >= 0 else self.drag_start_x + width
                new_top = self.drag_start_y if height >= 0 else self.drag_start_y + height
                max_width = min(1.0 - new_left, abs(width))
                max_height = min(1.0 - new_top, abs(height))
                if max_width / aspect <= max_height:
                    width = max_width if width >= 0 else -max_width
                    height = abs(width) / aspect * (1 if height >= 0 else -1)
                else:
                    height = max_height if height >= 0 else -max_height
                    width = abs(height) * aspect * (1 if width >= 0 else -1)
                self.drag_end_x = self.drag_start_x + width
                self.drag_end_y = self.drag_start_y + height
            else:
                self.drag_end_x = norm_x
                self.drag_end_y = norm_y
            self.update()
        else:
            # Update cursor when hovering over handles
            handle = self._get_handle_at_point(event.x(), event.y())
            self._update_cursor_for_handle(handle)

    def mouseReleaseEvent(self, event):
        """Finish drag and apply crop."""
        if self.dragging_handle:
            self.dragging_handle = None
            self.handle_drag_start_crop = None
            self.handle_drag_start_point = None
            self.update()
            return

        if not self.dragging:
            return

        self.dragging = False

        if (
            self.drag_start_x is None
            or self.drag_start_y is None
            or self.drag_end_x is None
            or self.drag_end_y is None
        ):
            return

        # Normalize to top-left, width, height
        left = min(self.drag_start_x, self.drag_end_x)
        top = min(self.drag_start_y, self.drag_end_y)
        right = max(self.drag_start_x, self.drag_end_x)
        bottom = max(self.drag_start_y, self.drag_end_y)

        width = right - left
        height = bottom - top

        # Ignore tiny selections
        if width < 0.01 or height < 0.01:
            self.dragging = False
            self.drag_start_x = None
            self.drag_start_y = None
            self.drag_end_x = None
            self.drag_end_y = None
            self.update()
            return

        self.crop_top = top
        self.crop_left = left
        self.crop_height = height
        self.crop_width = width

        self.crop_changed.emit(self.crop_top, self.crop_left, self.crop_height, self.crop_width)
        self.update()

        self.drag_start_x = None
        self.drag_start_y = None
        self.drag_end_x = None
        self.drag_end_y = None

    def _get_crop_screen_coords(self) -> Tuple[int, int, int, int]:
        """Get crop rectangle in screen coordinates (x, y, w, h)."""
        left = self.crop_left
        top = self.crop_top
        right = left + self.crop_width
        bottom = top + self.crop_height

        crop_x = self.display_x + int(left * self.display_width)
        crop_y = self.display_y + int(top * self.display_height)
        crop_w = int((right - left) * self.display_width)
        crop_h = int((bottom - top) * self.display_height)

        return (crop_x, crop_y, crop_w, crop_h)

    def _get_handle_at_point(self, screen_x: int, screen_y: int) -> Optional[str]:
        """Check if point is near a crop handle. Returns handle id or None."""
        if not self.crop_mode:
            return None

        crop_x, crop_y, crop_w, crop_h = self._get_crop_screen_coords()
        h = self.handle_size

        # Corner handles
        if abs(screen_x - crop_x) < h and abs(screen_y - crop_y) < h:
            return "tl"
        if abs(screen_x - (crop_x + crop_w)) < h and abs(screen_y - crop_y) < h:
            return "tr"
        if abs(screen_x - crop_x) < h and abs(screen_y - (crop_y + crop_h)) < h:
            return "bl"
        if abs(screen_x - (crop_x + crop_w)) < h and abs(screen_y - (crop_y + crop_h)) < h:
            return "br"

        # Edge handles
        if abs(screen_y - crop_y) < h and crop_x < screen_x < crop_x + crop_w:
            return "t"
        if abs(screen_y - (crop_y + crop_h)) < h and crop_x < screen_x < crop_x + crop_w:
            return "b"
        if abs(screen_x - crop_x) < h and crop_y < screen_y < crop_y + crop_h:
            return "l"
        if abs(screen_x - (crop_x + crop_w)) < h and crop_y < screen_y < crop_y + crop_h:
            return "r"

        return None

    def _point_in_crop_rect(self, norm_x: float, norm_y: float) -> bool:
        """Return whether a normalized point is inside the saved crop rectangle."""
        return (
            self.crop_left <= norm_x <= self.crop_left + self.crop_width
            and self.crop_top <= norm_y <= self.crop_top + self.crop_height
        )

    def _drag_crop_rect(
        self,
        handle: str,
        norm_x: float,
        norm_y: float,
        start_top: float,
        start_left: float,
        start_height: float,
        start_width: float,
        aspect: Optional[float],
    ) -> Tuple[float, float, float, float]:
        """Return a crop rect after dragging a move/resize handle."""
        min_size = 0.01
        start_bottom = start_top + start_height
        start_right = start_left + start_width

        if handle == "move":
            if not self.handle_drag_start_point:
                return (start_top, start_left, start_height, start_width)

            start_x, start_y = self.handle_drag_start_point
            new_left = start_left + norm_x - start_x
            new_top = start_top + norm_y - start_y
            new_left = max(0.0, min(new_left, 1.0 - start_width))
            new_top = max(0.0, min(new_top, 1.0 - start_height))
            return (new_top, new_left, start_height, start_width)

        if handle in {"t", "b", "l", "r"}:
            if aspect:
                return self._drag_crop_side_with_aspect(
                    handle,
                    norm_x,
                    norm_y,
                    start_top,
                    start_left,
                    start_height,
                    start_width,
                    aspect,
                )

            if handle == "t":
                new_top = max(0.0, min(norm_y, start_bottom - min_size))
                return (new_top, start_left, start_bottom - new_top, start_width)
            if handle == "b":
                new_bottom = max(start_top + min_size, min(norm_y, 1.0))
                return (start_top, start_left, new_bottom - start_top, start_width)
            if handle == "l":
                new_left = max(0.0, min(norm_x, start_right - min_size))
                return (start_top, new_left, start_height, start_right - new_left)

            new_right = max(start_left + min_size, min(norm_x, 1.0))
            return (start_top, start_left, start_height, new_right - start_left)

        anchors = {
            "tl": (start_right, start_bottom, -1, -1),
            "tr": (start_left, start_bottom, 1, -1),
            "bl": (start_right, start_top, -1, 1),
            "br": (start_left, start_top, 1, 1),
        }
        anchor_x, anchor_y, x_direction, y_direction = anchors.get(
            handle, (start_left, start_top, 1, 1)
        )

        if aspect:
            dx = max(min_size, abs(norm_x - anchor_x))
            dy = max(min_size, abs(norm_y - anchor_y))
            if dx / aspect <= dy:
                width = dx
                height = width / aspect
            else:
                height = dy
                width = height * aspect

            max_width = anchor_x if x_direction < 0 else 1.0 - anchor_x
            max_height = anchor_y if y_direction < 0 else 1.0 - anchor_y
            width = min(width, max_width)
            height = min(height, max_height)
            if width / aspect <= height:
                height = width / aspect
            else:
                width = height * aspect

            moving_x = anchor_x + x_direction * width
            moving_y = anchor_y + y_direction * height
        else:
            if x_direction < 0:
                moving_x = max(0.0, min(norm_x, anchor_x - min_size))
            else:
                moving_x = max(anchor_x + min_size, min(norm_x, 1.0))

            if y_direction < 0:
                moving_y = max(0.0, min(norm_y, anchor_y - min_size))
            else:
                moving_y = max(anchor_y + min_size, min(norm_y, 1.0))

        new_left = min(anchor_x, moving_x)
        new_top = min(anchor_y, moving_y)
        new_width = max(min_size, abs(moving_x - anchor_x))
        new_height = max(min_size, abs(moving_y - anchor_y))
        return (new_top, new_left, new_height, new_width)

    def _drag_crop_side_with_aspect(
        self,
        handle: str,
        norm_x: float,
        norm_y: float,
        start_top: float,
        start_left: float,
        start_height: float,
        start_width: float,
        aspect: float,
    ) -> Tuple[float, float, float, float]:
        """Resize a side handle while keeping aspect ratio and the opposite side fixed."""
        min_size = 0.01
        start_bottom = start_top + start_height
        start_right = start_left + start_width
        center_x = start_left + start_width / 2
        center_y = start_top + start_height / 2

        if handle in {"t", "b"}:
            if handle == "t":
                new_height = max(min_size, min(start_bottom - norm_y, start_bottom))
                fixed_bottom = start_bottom
            else:
                new_height = max(min_size, min(norm_y - start_top, 1.0 - start_top))
                fixed_bottom = None

            new_width = new_height * aspect
            max_width = 2 * min(center_x, 1.0 - center_x)
            if new_width > max_width:
                new_width = max_width
                new_height = new_width / aspect

            new_left = center_x - new_width / 2
            new_top = fixed_bottom - new_height if fixed_bottom is not None else start_top
            return (new_top, new_left, new_height, new_width)

        if handle == "l":
            new_width = max(min_size, min(start_right - norm_x, start_right))
            fixed_right = start_right
        else:
            new_width = max(min_size, min(norm_x - start_left, 1.0 - start_left))
            fixed_right = None

        new_height = new_width / aspect
        max_height = 2 * min(center_y, 1.0 - center_y)
        if new_height > max_height:
            new_height = max_height
            new_width = new_height * aspect

        new_left = fixed_right - new_width if fixed_right is not None else start_left
        new_top = center_y - new_height / 2
        return (new_top, new_left, new_height, new_width)

    def _update_cursor_for_handle(self, handle: Optional[str]) -> None:
        """Update cursor based on which handle is hovered."""
        cursor_map = {
            "tl": Qt.CursorShape.SizeFDiagCursor,
            "tr": Qt.CursorShape.SizeBDiagCursor,
            "bl": Qt.CursorShape.SizeBDiagCursor,
            "br": Qt.CursorShape.SizeFDiagCursor,
            "t": Qt.CursorShape.SizeVerCursor,
            "b": Qt.CursorShape.SizeVerCursor,
            "l": Qt.CursorShape.SizeHorCursor,
            "r": Qt.CursorShape.SizeHorCursor,
        }
        if handle in cursor_map:
            self.setCursor(cursor_map[handle])
        elif self.crop_mode:
            self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def _screen_to_normalized(self, screen_x: int, screen_y: int) -> Tuple[float, float]:
        """Convert screen coordinates to normalized image coordinates (0.0-1.0)."""
        if self.display_width == 0 or self.display_height == 0:
            return (0.0, 0.0)

        # Relative to display area
        rel_x = screen_x - self.display_x
        rel_y = screen_y - self.display_y

        # Clamp to display bounds
        rel_x = max(0, min(rel_x, self.display_width))
        rel_y = max(0, min(rel_y, self.display_height))

        # Normalize to 0.0-1.0
        norm_x = rel_x / self.display_width if self.display_width > 0 else 0.0
        norm_y = rel_y / self.display_height if self.display_height > 0 else 0.0

        return (norm_x, norm_y)

    def paintEvent(self, event) -> None:
        """Paint pixmap scaled to fit window, with optional crop overlay."""
        if self.pixmap is None:
            return

        # Scale to fit window, maintaining aspect ratio
        scaled = self.pixmap.scaled(
            self.width(),
            self.height(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        # Draw centered
        display_x = (self.width() - scaled.width()) // 2
        display_y = (self.height() - scaled.height()) // 2

        # Cache display geometry for coordinate mapping
        self.display_x = display_x
        self.display_y = display_y
        self.display_width = scaled.width()
        self.display_height = scaled.height()

        painter = QPainter(self)
        painter.drawPixmap(display_x, display_y, scaled)

        if self._alignment_grid_visible:
            self._draw_alignment_grid(painter, display_x, display_y)

        # Draw crop overlay if in crop mode
        if self.crop_mode:
            self._draw_crop_overlay(painter, display_x, display_y)

        painter.end()

    def _draw_crop_overlay(self, painter: QPainter, display_x: int, display_y: int) -> None:
        """Draw darkened area outside crop region with selection."""
        display_w = self.display_width
        display_h = self.display_height

        # Determine which region is the active crop
        if self.dragging and self.drag_start_x is not None:
            # Use the current drag selection
            left = min(self.drag_start_x, self.drag_end_x)
            top = min(self.drag_start_y, self.drag_end_y)
            right = max(self.drag_start_x, self.drag_end_x)
            bottom = max(self.drag_start_y, self.drag_end_y)
        else:
            # Use the saved crop region
            left = self.crop_left
            top = self.crop_top
            right = left + self.crop_width
            bottom = top + self.crop_height

        # Convert to screen coordinates
        crop_x = display_x + int(left * display_w)
        crop_y = display_y + int(top * display_h)
        crop_w = int((right - left) * display_w)
        crop_h = int((bottom - top) * display_h)

        # Draw darkened areas outside crop region
        dim_color = QColor(0, 0, 0, 150)

        # Top
        if crop_y > display_y:
            painter.fillRect(display_x, display_y, display_w, crop_y - display_y, dim_color)

        # Bottom
        if crop_y + crop_h < display_y + display_h:
            painter.fillRect(
                display_x,
                crop_y + crop_h,
                display_w,
                display_y + display_h - crop_y - crop_h,
                dim_color,
            )

        # Left
        if crop_x > display_x:
            painter.fillRect(display_x, crop_y, crop_x - display_x, crop_h, dim_color)

        # Right
        if crop_x + crop_w < display_x + display_w:
            painter.fillRect(
                crop_x + crop_w, crop_y, display_x + display_w - crop_x - crop_w, crop_h, dim_color
            )

        # Draw border around crop region
        pen = QPen(QColor(255, 200, 0), 2)
        painter.setPen(pen)
        painter.drawRect(crop_x, crop_y, crop_w, crop_h)

        # Draw handles at corners and edges
        handle_color = QColor(255, 200, 0)
        handle_size = self.handle_size

        # Corner handles
        painter.fillRect(
            crop_x - handle_size // 2,
            crop_y - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # TL
        painter.fillRect(
            crop_x + crop_w - handle_size // 2,
            crop_y - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # TR
        painter.fillRect(
            crop_x - handle_size // 2,
            crop_y + crop_h - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # BL
        painter.fillRect(
            crop_x + crop_w - handle_size // 2,
            crop_y + crop_h - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # BR

        # Edge handles
        painter.fillRect(
            crop_x + crop_w // 2 - handle_size // 2,
            crop_y - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # T
        painter.fillRect(
            crop_x + crop_w // 2 - handle_size // 2,
            crop_y + crop_h - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # B
        painter.fillRect(
            crop_x - handle_size // 2,
            crop_y + crop_h // 2 - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # L
        painter.fillRect(
            crop_x + crop_w - handle_size // 2,
            crop_y + crop_h // 2 - handle_size // 2,
            handle_size,
            handle_size,
            handle_color,
        )  # R

    def _draw_alignment_grid(self, painter: QPainter, display_x: int, display_y: int) -> None:
        """Draw a temporary straightening grid over the displayed image."""
        display_w = self.display_width
        display_h = self.display_height
        if display_w <= 0 or display_h <= 0:
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        minor_pen = QPen(QColor(255, 255, 255, 55), 1)
        major_pen = QPen(QColor(255, 255, 255, 110), 1)

        divisions = 8
        for idx in range(1, divisions):
            x = display_x + int(display_w * idx / divisions)
            y = display_y + int(display_h * idx / divisions)
            painter.setPen(major_pen if idx == divisions // 2 else minor_pen)
            painter.drawLine(x, display_y, x, display_y + display_h)
            painter.drawLine(display_x, y, display_x + display_w, y)

        border_pen = QPen(QColor(255, 255, 255, 90), 1)
        painter.setPen(border_pen)
        painter.drawRect(display_x, display_y, display_w, display_h)
        painter.restore()
