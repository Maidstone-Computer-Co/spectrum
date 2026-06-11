"""Thumbnail grid and filmstrip widgets for library navigation."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from spectrum.model.color import linear_to_srgb


PICK_STATUS_ROLE = Qt.UserRole + 1
RATING_ROLE = Qt.UserRole + 2
THUMBNAIL_GENERATION_ROLE = Qt.UserRole + 3
THUMBNAIL_ERROR_ROLE = Qt.UserRole + 4


@dataclass(frozen=True)
class _ThumbnailSignature:
    """Inputs that determine whether a file thumbnail is still reusable."""

    mtime_ns: int
    file_size: int
    icon_width: int
    icon_height: int


@dataclass(frozen=True)
class _ThumbnailCacheEntry:
    """Cached thumbnail icon plus its source signature."""

    icon: QIcon
    signature: _ThumbnailSignature
    has_error: bool


class _PhotoGridDelegate(QStyledItemDelegate):
    """Paint thumbnails above filenames without relying on QListWidget icon layout."""

    def __init__(self, *, icon_size: QSize, cell_size: QSize, parent: QListWidget):
        """Initialize the delegate."""
        super().__init__(parent)
        self._icon_size = icon_size
        self._cell_size = cell_size

    def sizeHint(self, _option, _index) -> QSize:
        """Return fixed cell size."""
        return self._cell_size

    def paint(self, painter: QPainter, option, index) -> None:
        """Paint a centered thumbnail with elided filename underneath."""
        painter.save()

        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor("#0d47a1"))

        padding = 6
        icon_rect = QRect(
            option.rect.x() + (option.rect.width() - self._icon_size.width()) // 2,
            option.rect.y() + padding,
            self._icon_size.width(),
            self._icon_size.height(),
        )

        icon = index.data(Qt.DecorationRole)
        if isinstance(icon, QIcon):
            icon.paint(painter, icon_rect, Qt.AlignCenter)

        self._paint_badges(painter, option, index, icon_rect)

        text = str(index.data(Qt.DisplayRole) or "")
        text_rect = QRect(
            option.rect.x() + padding,
            icon_rect.bottom() + 6,
            option.rect.width() - padding * 2,
            max(16, option.rect.bottom() - icon_rect.bottom() - padding),
        )
        painter.setPen(QColor("#ddd"))
        elided = option.fontMetrics.elidedText(text, Qt.ElideMiddle, text_rect.width())
        painter.drawText(text_rect, Qt.AlignHCenter | Qt.AlignTop, elided)

        painter.restore()

    def _paint_badges(self, painter: QPainter, option, index, icon_rect: QRect) -> None:
        """Paint pick/reject, rating, and broken-image badges on top of thumbnails."""
        rating = int(index.data(RATING_ROLE) or 0)
        pick_status = str(index.data(PICK_STATUS_ROLE) or "unreviewed")
        has_error = bool(index.data(THUMBNAIL_ERROR_ROLE))

        if rating > 0:
            label = "★" * rating
            metrics = option.fontMetrics
            width = min(icon_rect.width() - 10, metrics.horizontalAdvance(label) + 12)
            rect = QRect(icon_rect.left() + 5, icon_rect.bottom() - 25, width, 20)
            self._paint_pill(painter, rect, QColor("#101010"), QColor("#f8d34f"), label)

        if pick_status in {"picked", "dismissed"}:
            label = "P" if pick_status == "picked" else "X"
            bg = QColor("#1f8a4c") if pick_status == "picked" else QColor("#8a2f2f")
            rect = QRect(icon_rect.right() - 27, icon_rect.top() + 5, 22, 22)
            self._paint_pill(painter, rect, bg, QColor("#ffffff"), label)

        if has_error:
            label = "!"
            rect = QRect(icon_rect.left() + 5, icon_rect.top() + 5, 22, 22)
            self._paint_pill(painter, rect, QColor("#7a4b00"), QColor("#ffffff"), label)

    @staticmethod
    def _paint_pill(
        painter: QPainter, rect: QRect, background: QColor, foreground: QColor, label: str
    ) -> None:
        """Paint a compact rounded badge."""
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(rect, 5, 5)
        painter.fillPath(path, background)
        painter.setPen(foreground)
        painter.drawText(rect, Qt.AlignCenter, label)
        painter.restore()


class PhotoGrid(QListWidget):
    """Icon-based photo browser that can act as a gallery or filmstrip."""

    photo_selected = Signal(Path)

    def __init__(
        self,
        *,
        icon_size: QSize,
        flow: QListWidget.Flow,
        cell_size: QSize,
        thumbnail_batch_size: int = 2,
        thumbnail_interval_ms: int = 25,
    ):
        """Initialize a thumbnail list."""
        super().__init__()
        self.setIconSize(icon_size)
        self._paths: list[Path] = []
        self._current_path: Path | None = None
        self._metadata: dict[Path, tuple[str, int]] = {}
        self._icon_cache: dict[Path, _ThumbnailCacheEntry] = {}
        self._rendered_icon_cache: dict[Path, QIcon] = {}
        self._placeholder_icon = self._build_placeholder_icon()
        self._error_icon = self._build_error_icon()
        self._thumbnail_generation = 0
        self._next_thumbnail_row = 0
        self._thumbnail_batch_size = thumbnail_batch_size
        self._thumbnail_timer = QTimer(self)
        self._thumbnail_timer.setInterval(thumbnail_interval_ms)
        self._thumbnail_timer.timeout.connect(self._load_next_thumbnail_batch)

        self.setViewMode(QListWidget.IconMode)
        self.setGridSize(cell_size)
        self.setItemDelegate(
            _PhotoGridDelegate(icon_size=icon_size, cell_size=cell_size, parent=self)
        )
        self.setFlow(flow)
        self.setResizeMode(QListWidget.Adjust)
        self.setSelectionMode(QListWidget.SingleSelection)
        self.setMovement(QListWidget.Static)
        self.setUniformItemSizes(True)
        self.setTextElideMode(Qt.ElideMiddle)
        self.setSpacing(8)
        self.itemClicked.connect(self._on_item_clicked)
        self.setStyleSheet(
            """
            QListWidget {
                background-color: #202020;
                color: #ddd;
                border: 1px solid #3a3a3a;
            }
            QListWidget::item {
                padding: 4px;
            }
            QListWidget::item:selected {
                background-color: #0d47a1;
            }
            """
        )

    def set_paths(self, paths: list[Path]) -> None:
        """Replace displayed photo paths."""
        resolved_paths = [path.resolve() for path in paths]
        if resolved_paths == self._paths:
            if self._current_path:
                self.set_current_path(self._current_path)
            self._apply_metadata_to_items()
            return

        self._paths = resolved_paths
        current = self._current_path.resolve() if self._current_path else None

        self._thumbnail_timer.stop()
        self._thumbnail_generation += 1
        self._next_thumbnail_row = 0
        self.clear()
        for path in self._paths:
            item = QListWidgetItem(self._placeholder_icon, path.name)
            item.setData(Qt.UserRole, str(path))
            item.setData(THUMBNAIL_GENERATION_ROLE, self._thumbnail_generation)
            item.setToolTip(str(path))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            cached = self._cached_entry_for_path(path)
            if cached is not None:
                item.setIcon(cached.icon)
                item.setData(THUMBNAIL_ERROR_ROLE, cached.has_error)
            self.addItem(item)

        self._apply_metadata_to_items()
        if current:
            self.set_current_path(current)
        if self.count() > 0:
            self._thumbnail_timer.start()

    def set_metadata(self, metadata: dict[Path, tuple[str, int]]) -> None:
        """Set culling/rating metadata for visible thumbnails."""
        self._metadata = {
            path.resolve(): (pick_status, rating) for path, (pick_status, rating) in metadata.items()
        }
        self._apply_metadata_to_items()

    def set_rendered_thumbnail(self, path: Path, image: np.ndarray) -> None:
        """Use a rendered in-app preview for a thumbnail instead of the source file."""
        resolved_path = path.resolve()
        icon = self._icon_from_array(image)
        self._rendered_icon_cache[resolved_path] = icon
        self._set_item_icon(resolved_path, icon, has_error=False)

    def clear_rendered_thumbnail(self, path: Path) -> None:
        """Remove the rendered thumbnail override for a path."""
        resolved_path = path.resolve()
        self._rendered_icon_cache.pop(resolved_path, None)
        self._icon_cache.pop(resolved_path, None)
        icon, has_error = self._icon_for_path(resolved_path)
        self._set_item_icon(resolved_path, icon, has_error=has_error)

    def paths(self) -> list[Path]:
        """Return displayed photo paths."""
        return list(self._paths)

    def set_current_path(self, path: Path | None) -> None:
        """Select the item matching the current path."""
        self._current_path = path.resolve() if path else None
        self.clearSelection()
        if not self._current_path:
            return

        for index in range(self.count()):
            item = self.item(index)
            if Path(item.data(Qt.UserRole)) == self._current_path:
                self.setCurrentItem(item)
                self.scrollToItem(item, QListWidget.PositionAtCenter)
                return

    def scroll_position(self) -> int:
        """Return horizontal scroll position for session restore."""
        return self.horizontalScrollBar().value()

    def set_scroll_position(self, value: int) -> None:
        """Restore horizontal scroll position."""
        self.horizontalScrollBar().setValue(max(0, value))

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        """Emit the selected photo path."""
        self._emit_item_path(item)

    def keyPressEvent(self, event) -> None:
        """Load the highlighted photo when keyboard navigation changes selection."""
        previous_path = self._current_item_path()
        super().keyPressEvent(event)

        if event.key() not in {Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down}:
            return

        current_path = self._current_item_path()
        if current_path and current_path != previous_path:
            self._current_path = current_path
            self.photo_selected.emit(current_path)

    def _current_item_path(self) -> Path | None:
        """Return the current item path, if any."""
        item = self.currentItem()
        if item is None:
            return None
        path_str = item.data(Qt.UserRole)
        return Path(path_str) if path_str else None

    def _emit_item_path(self, item: QListWidgetItem) -> None:
        """Emit the path stored on a list item."""
        path_str = item.data(Qt.UserRole)
        if path_str:
            path = Path(path_str)
            self._current_path = path
            self.photo_selected.emit(path)

    def _icon_for_path(self, path: Path) -> tuple[QIcon, bool]:
        """Build a scaled thumbnail icon for a path."""
        rendered_icon = self._rendered_icon_cache.get(path)
        if rendered_icon is not None:
            return rendered_icon, False

        cached = self._cached_entry_for_path(path)
        if cached is not None:
            return cached.icon, cached.has_error

        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image_size = reader.size()
        if not image_size.isValid():
            self._cache_file_icon(path, self._error_icon, has_error=True)
            return self._error_icon, True

        scaled_size = image_size.scaled(self.iconSize(), Qt.KeepAspectRatio)
        reader.setScaledSize(scaled_size)
        image = reader.read()
        if image.isNull():
            self._cache_file_icon(path, self._error_icon, has_error=True)
            return self._error_icon, True

        canvas = QPixmap(self.iconSize())
        canvas.fill(QColor("#181818"))
        thumbnail = QPixmap.fromImage(image)
        x = (canvas.width() - thumbnail.width()) // 2
        y = (canvas.height() - thumbnail.height()) // 2

        painter = QPainter(canvas)
        painter.drawPixmap(x, y, thumbnail)
        painter.end()

        icon = QIcon(canvas)
        self._cache_file_icon(path, icon, has_error=False)
        return icon, False

    def _cached_entry_for_path(self, path: Path) -> _ThumbnailCacheEntry | None:
        """Return a cached thumbnail entry if the file signature still matches."""
        rendered_icon = self._rendered_icon_cache.get(path)
        if rendered_icon is not None:
            return _ThumbnailCacheEntry(
                icon=rendered_icon,
                signature=_ThumbnailSignature(
                    0,
                    0,
                    self.iconSize().width(),
                    self.iconSize().height(),
                ),
                has_error=False,
            )

        cached = self._icon_cache.get(path)
        if cached is None:
            return None
        signature = self._signature_for_path(path)
        if signature is None or signature != cached.signature:
            self._icon_cache.pop(path, None)
            return None
        return cached

    def _cache_file_icon(self, path: Path, icon: QIcon, *, has_error: bool) -> None:
        """Cache a file thumbnail when the file can be statted."""
        signature = self._signature_for_path(path)
        if signature is None:
            return
        self._icon_cache[path] = _ThumbnailCacheEntry(
            icon=icon,
            signature=signature,
            has_error=has_error,
        )

    def _signature_for_path(self, path: Path) -> _ThumbnailSignature | None:
        """Build the current file thumbnail signature."""
        try:
            stat = path.stat()
        except OSError:
            return None
        icon_size = self.iconSize()
        return _ThumbnailSignature(
            mtime_ns=stat.st_mtime_ns,
            file_size=stat.st_size,
            icon_width=icon_size.width(),
            icon_height=icon_size.height(),
        )

    def _icon_from_array(self, image: np.ndarray) -> QIcon:
        """Build a thumbnail icon from a rendered linear RGB image."""
        srgb = linear_to_srgb(image)
        height, width = srgb.shape[:2]
        image_bytes = srgb.tobytes()
        qt_image = QImage(image_bytes, width, height, width * 3, QImage.Format_RGB888).copy()
        scaled = qt_image.scaled(self.iconSize(), Qt.KeepAspectRatio, Qt.SmoothTransformation)

        canvas = QPixmap(self.iconSize())
        canvas.fill(QColor("#181818"))
        thumbnail = QPixmap.fromImage(scaled)
        x = (canvas.width() - thumbnail.width()) // 2
        y = (canvas.height() - thumbnail.height()) // 2

        painter = QPainter(canvas)
        painter.drawPixmap(x, y, thumbnail)
        painter.end()
        return QIcon(canvas)

    def _build_placeholder_icon(self) -> QIcon:
        """Create a stable blank icon so cells do not show cropped partial content."""
        pixmap = QPixmap(self.iconSize())
        pixmap.fill(QColor("#181818"))
        return QIcon(pixmap)

    def _build_error_icon(self) -> QIcon:
        """Create a stable broken-image icon for unreadable files."""
        pixmap = QPixmap(self.iconSize())
        pixmap.fill(QColor("#181818"))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(QPen(QColor("#b46d10"), 2))
        center = QPoint(pixmap.width() // 2, pixmap.height() // 2)
        size = min(pixmap.width(), pixmap.height()) // 3
        rect = QRect(center.x() - size // 2, center.y() - size // 2, size, size)
        painter.drawRect(rect)
        painter.drawLine(rect.topLeft(), rect.bottomRight())
        painter.drawLine(rect.topRight(), rect.bottomLeft())
        painter.end()
        return QIcon(pixmap)

    def _load_next_thumbnail_batch(self) -> None:
        """Load a small batch of thumbnails so folder changes paint quickly."""
        if self._next_thumbnail_row >= self.count():
            self._thumbnail_timer.stop()
            return

        for _ in range(self._thumbnail_batch_size):
            if self._next_thumbnail_row >= self.count():
                self._thumbnail_timer.stop()
                return
            row = self._next_thumbnail_row
            self._next_thumbnail_row += 1
            item = self.item(row)
            if item is None:
                continue
            if item.data(THUMBNAIL_GENERATION_ROLE) != self._thumbnail_generation:
                continue
            path_str = item.data(Qt.UserRole)
            if path_str:
                icon, has_error = self._icon_for_path(Path(path_str))
                item.setIcon(icon)
                item.setData(THUMBNAIL_ERROR_ROLE, has_error)

    def _set_item_icon(self, path: Path, icon: QIcon, *, has_error: bool) -> None:
        """Set the icon for a visible item matching path."""
        for row in range(self.count()):
            item = self.item(row)
            if item is None:
                continue
            path_str = item.data(Qt.UserRole)
            if path_str and Path(path_str).resolve() == path:
                item.setIcon(icon)
                item.setData(THUMBNAIL_ERROR_ROLE, has_error)
                self.update(self.visualItemRect(item))

    def _apply_metadata_to_items(self) -> None:
        """Copy metadata map values onto visible list items."""
        for row in range(self.count()):
            item = self.item(row)
            if item is None:
                continue
            path_str = item.data(Qt.UserRole)
            pick_status, rating = self._metadata.get(
                Path(path_str).resolve() if path_str else Path(), ("unreviewed", 0)
            )
            item.setData(PICK_STATUS_ROLE, pick_status)
            item.setData(RATING_ROLE, rating)
