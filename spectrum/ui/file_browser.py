"""File browser widget for folder and image navigation."""

from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QLabel,
    QComboBox,
    QAbstractItemView,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon

from spectrum.utils.session import SessionState


class FileBrowser(QWidget):
    """File browser for selecting photos from a folder structure."""

    # Signal emitted when a photo is selected: (Path)
    photo_selected = Signal(Path)
    folder_selected = Signal(Path)
    filter_changed = Signal()

    # Supported image extensions
    SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp"}
    FOLDER_PATH_ROLE = Qt.UserRole
    FOLDER_COUNT_ROLE = Qt.UserRole + 1

    def __init__(self):
        """Initialize the file browser."""
        super().__init__()
        self.current_folder: Optional[Path] = None
        self.selected_folder: Optional[Path] = None
        self._create_ui()

    def _create_ui(self) -> None:
        """Create the UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # File tree
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("Folders")
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.itemClicked.connect(self._on_item_clicked)
        self.tree.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.tree.setStyleSheet(
            """
            QTreeWidget {
                background-color: #2a2a2a;
                color: #ddd;
                border: 1px solid #444;
                border-radius: 4px;
            }
            QTreeWidget::item:hover {
                background-color: #3a3a3a;
            }
            QTreeWidget::item:selected {
                background-color: #0d47a1;
            }
            """
        )
        layout.addWidget(self.tree, 3)

        filter_label = QLabel("Filters:")
        layout.addWidget(filter_label)

        self.rating_filter = QComboBox()
        self.rating_filter.addItem("Any rating", None)
        self.rating_filter.addItem("Unrated", 0)
        for rating in range(1, 6):
            self.rating_filter.addItem(f"{rating}+ stars", rating)
        self.rating_filter.currentIndexChanged.connect(lambda _idx: self.filter_changed.emit())
        layout.addWidget(self.rating_filter)

        self.pick_filter = QComboBox()
        self.pick_filter.addItem("Any status", None)
        self.pick_filter.addItem("Picked", "picked")
        self.pick_filter.addItem("Rejected", "dismissed")
        self.pick_filter.addItem("Unreviewed", "unreviewed")
        self.pick_filter.currentIndexChanged.connect(lambda _idx: self.filter_changed.emit())
        layout.addWidget(self.pick_filter)

        self.edit_filter = QComboBox()
        self.edit_filter.addItem("Any edit state", None)
        self.edit_filter.addItem("Edited", True)
        self.edit_filter.addItem("Unedited", False)
        self.edit_filter.currentIndexChanged.connect(lambda _idx: self.filter_changed.emit())
        layout.addWidget(self.edit_filter)

        self.filter_summary = QLabel("")
        self.filter_summary.setStyleSheet("color: #999; font-size: 11px;")
        layout.addWidget(self.filter_summary)

        self.setStyleSheet("background-color: #1a1a1a; color: #ddd;")

    def filter_state(self) -> dict:
        """Return the active metadata filter state."""
        return {
            "min_rating": self.rating_filter.currentData(),
            "pick_status": self.pick_filter.currentData(),
            "edited": self.edit_filter.currentData(),
        }

    def set_filter_state(self, state: dict) -> None:
        """Restore metadata filter controls from session state."""
        self._set_combo_value(self.rating_filter, state.get("min_rating"))
        self._set_combo_value(self.pick_filter, state.get("pick_status"))
        self._set_combo_value(self.edit_filter, state.get("edited"))

    def set_filter_summary(self, text: str) -> None:
        """Update the filter result summary."""
        self.filter_summary.setText(text)

    @staticmethod
    def _set_combo_value(combo: QComboBox, value: object) -> None:
        """Select the combo item carrying value."""
        for index in range(combo.count()):
            if combo.itemData(index) == value:
                combo.setCurrentIndex(index)
                return

    def image_paths(self) -> list[Path]:
        """Return all image paths shown under the loaded folder."""
        if not self.current_folder:
            return []
        return self._image_paths_in_folder(self.current_folder)

    def selected_folder_image_paths(self) -> list[Path]:
        """Return image paths recursively inside selected folders."""
        folders = self.selected_folders()
        paths: list[Path] = []
        seen: set[Path] = set()
        for folder in folders:
            for path in self._image_paths_in_folder(folder):
                resolved = path.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    paths.append(path)
        return paths

    def selected_folders(self) -> list[Path]:
        """Return selected folder paths, falling back to current folder."""
        folders: list[Path] = []
        for item in self.tree.selectedItems():
            path_str = item.data(0, self.FOLDER_PATH_ROLE)
            if path_str:
                path = Path(path_str)
                if path.is_dir():
                    folders.append(path)
        if folders:
            return sorted(set(folders), key=lambda path: str(path).lower())
        if self.selected_folder:
            return [self.selected_folder]
        if self.current_folder:
            return [self.current_folder]
        return []

    def select_folders(self, folders: list[Path]) -> None:
        """Select folders in the tree by path."""
        targets = {folder.resolve() for folder in folders}
        self.tree.clearSelection()
        root = self.tree.invisibleRootItem()
        self._select_matching_folder_items(root, targets)
        if folders:
            self.selected_folder = folders[0]

    def _select_matching_folder_items(self, item: QTreeWidgetItem, targets: set[Path]) -> None:
        """Recursively select tree items matching target paths."""
        for index in range(item.childCount()):
            child = item.child(index)
            path_str = child.data(0, self.FOLDER_PATH_ROLE)
            if path_str and Path(path_str).resolve() in targets:
                child.setSelected(True)
            self._select_matching_folder_items(child, targets)

    def load_folder(self, folder_path: Path) -> None:
        """Load and display folder structure."""
        if not folder_path.is_dir():
            return

        self.current_folder = folder_path
        self.selected_folder = folder_path

        # Save this folder for session restore
        SessionState.set_last_folder(str(folder_path))

        # Clear existing tree
        self.tree.clear()

        # Populate tree
        root_item = QTreeWidgetItem()
        root_item.setData(0, self.FOLDER_PATH_ROLE, str(folder_path))
        root_item.setIcon(0, self._get_folder_icon())
        self.tree.addTopLevelItem(root_item)
        count = self._populate_tree(folder_path, root_item)
        self._apply_folder_count_state(root_item, folder_path.name or str(folder_path), count)
        root_item.setExpanded(True)
        if count > 0:
            root_item.setSelected(True)
            self.tree.setCurrentItem(root_item)
        self.folder_selected.emit(folder_path)

    def _populate_tree(self, folder_path: Path, parent_item: Optional[QTreeWidgetItem]) -> int:
        """Recursively populate tree with folders and return subtree image count."""
        try:
            items = sorted(folder_path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
        except PermissionError:
            return 0

        image_count = 0

        for item_path in items:
            # Skip hidden files
            if item_path.name.startswith("."):
                continue

            if item_path.is_dir():
                tree_item = QTreeWidgetItem()
                tree_item.setData(0, self.FOLDER_PATH_ROLE, str(item_path))
                tree_item.setIcon(0, self._get_folder_icon())
                if parent_item is None:
                    self.tree.addTopLevelItem(tree_item)
                else:
                    parent_item.addChild(tree_item)
                child_count = self._populate_tree(item_path, tree_item)
                self._apply_folder_count_state(tree_item, item_path.name, child_count)
                image_count += child_count
            elif item_path.suffix.lower() in self.SUPPORTED_EXTENSIONS:
                image_count += 1

        return image_count

    def _apply_folder_count_state(
        self, item: QTreeWidgetItem, display_name: str, image_count: int
    ) -> None:
        """Apply folder label, count, and disabled state."""
        item.setText(0, f"{display_name} ({image_count})")
        item.setData(0, self.FOLDER_COUNT_ROLE, image_count)
        if image_count == 0:
            item.setForeground(0, QBrush(QColor("#777")))
            item.setFlags(item.flags() & ~Qt.ItemIsSelectable & ~Qt.ItemIsEnabled)

    def _image_paths_in_folder(self, folder: Path) -> list[Path]:
        """Return supported images recursively under folder."""
        try:
            items = sorted(folder.iterdir(), key=lambda path: (not path.is_dir(), path.name.lower()))
        except PermissionError:
            return []

        paths: list[Path] = []
        for path in items:
            if path.name.startswith("."):
                continue
            if path.is_dir():
                paths.extend(self._image_paths_in_folder(path))
            elif path.suffix.lower() in self.SUPPORTED_EXTENSIONS:
                paths.append(path)
        return paths

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        """Handle folder selection in the tree."""
        path_str = item.data(0, self.FOLDER_PATH_ROLE)
        if not path_str:
            return

        path = Path(path_str)
        if path.is_dir():
            self.selected_folder = path
            self.folder_selected.emit(path)

    def _on_item_double_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        """Handle double-click on tree item."""
        path_str = item.data(0, self.FOLDER_PATH_ROLE)
        if not path_str:
            return

        path = Path(path_str)

        # If it's a file and an image, emit signal
        if path.is_file() and path.suffix.lower() in self.SUPPORTED_EXTENSIONS:
            self.photo_selected.emit(path)
        elif path.is_dir():
            self.selected_folder = path
            self.folder_selected.emit(path)

    @staticmethod
    def _get_folder_icon() -> QIcon:
        """Get folder icon (placeholder)."""
        icon = QIcon()
        # Qt provides built-in icons via QStyle, but we'll use a simple approach
        return icon

    @staticmethod
    def _get_image_icon() -> QIcon:
        """Get image icon (placeholder)."""
        icon = QIcon()
        return icon

    @staticmethod
    def _get_file_icon() -> QIcon:
        """Get generic file icon (placeholder)."""
        icon = QIcon()
        return icon
