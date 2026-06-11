"""Main application window."""

import threading
from pathlib import Path
from typing import Optional

from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QSplitter,
    QMessageBox,
    QFileDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QListWidget,
)
from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal

from spectrum import __version__
from spectrum.db.project_db import ProjectDB
from spectrum.db.models import Project, ImageRecord
from spectrum.model.image_model import ImageModel
from spectrum.utils.io import load_jpeg, save_jpeg
from spectrum.utils.session import SessionState
from spectrum.utils.update_checker import UpdateCheckError, UpdateInfo, check_for_update
from spectrum.ui.canvas import ImageCanvas
from spectrum.ui.stack_panel import StackPanel
from spectrum.ui.file_browser import FileBrowser
from spectrum.ui.photo_grid import PhotoGrid

APPLICATION_NAME = f"SpectrumEditor {__version__}"


class _UpdateSignals(QObject):
    """Signals used to return update checks from a worker thread."""

    finished = Signal(object, bool)


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self):
        """Initialize the main window."""
        super().__init__()
        self.setWindowTitle(APPLICATION_NAME)
        self.setGeometry(100, 100, 1200, 800)
        self.setWindowState(self.windowState() | Qt.WindowMaximized)

        # Library state
        self.project_db: Optional[ProjectDB] = None
        self.current_project: Optional[Project] = None
        self.current_image_record: Optional[ImageRecord] = None
        self._update_check_in_progress = False
        self._update_signals = _UpdateSignals(self)
        self._update_signals.finished.connect(self._handle_update_check_finished)
        self._edit_splitter_default_applied = False
        self._restored_filmstrip_scroll: int | None = None

        # Current image model (None until file is opened)
        self.model: Optional[ImageModel] = None
        self._current_path: Optional[Path] = None
        self._current_exif: dict = {}
        self._active_filter_paths: list[Path] = []

        # Create menu bar
        self._create_menu_bar()

        # Create central widget: split layout with canvas and stack panel
        self.canvas: Optional[ImageCanvas] = None
        self.stack_panel: Optional[StackPanel] = None
        self.gallery: Optional[PhotoGrid] = None
        self.filmstrip: Optional[PhotoGrid] = None
        self._create_central_widget()
        self._open_library_database()

        # Restore session state on startup (deferred to allow UI to settle)
        QTimer.singleShot(50, self._restore_folder)
        QTimer.singleShot(100, self._restore_workspace_context)
        QTimer.singleShot(150, self._restore_last_image)
        QTimer.singleShot(2000, self._check_for_updates_quietly)

    def _create_menu_bar(self) -> None:
        """Create File and Edit menu."""
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("File")

        open_action = file_menu.addAction("Change Root Folder")
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._change_root_folder)

        save_action = file_menu.addAction("Save As")
        save_action.setShortcut("Ctrl+Shift+S")
        save_action.triggered.connect(self._save_file)

        file_menu.addSeparator()

        exit_action = file_menu.addAction("Exit")
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)

        # Edit menu
        edit_menu = menubar.addMenu("Edit")

        self.undo_action = edit_menu.addAction("Undo")
        self.undo_action.setShortcut("Ctrl+Z")
        self.undo_action.triggered.connect(self._undo)
        self.undo_action.setEnabled(False)

        self.redo_action = edit_menu.addAction("Redo")
        self.redo_action.setShortcut("Ctrl+Shift+Z")
        self.redo_action.triggered.connect(self._redo)
        self.redo_action.setEnabled(False)

        edit_menu.addSeparator()
        self._add_shortcut_action("Next Photo", "Right", self._open_next_library_image, edit_menu)
        self._add_shortcut_action(
            "Previous Photo", "Left", self._open_previous_library_image, edit_menu
        )
        self._add_shortcut_action(
            "Pick Photo", "P", lambda: self._set_current_pick_status("picked"), edit_menu
        )
        self._add_shortcut_action(
            "Reject Photo", "X", lambda: self._set_current_pick_status("dismissed"), edit_menu
        )
        self._add_shortcut_action(
            "Clear Pick Status",
            "U",
            lambda: self._set_current_pick_status("unreviewed"),
            edit_menu,
        )
        for rating in range(0, 6):
            self._add_shortcut_action(
                f"Rate {rating}",
                str(rating),
                lambda _checked=False, value=rating: self._set_current_rating(value),
                edit_menu,
            )

        # Help menu
        help_menu = menubar.addMenu("Help")

        check_updates_action = help_menu.addAction("Check for Updates")
        check_updates_action.triggered.connect(lambda: self._check_for_updates(manual=True))

        about_action = help_menu.addAction("About SpectrumEditor")
        about_action.triggered.connect(self._show_about)

    def _add_shortcut_action(self, text: str, shortcut: str, slot, menu) -> QAction:
        """Create a window-level shortcut action."""
        action = QAction(text, self)
        action.setShortcut(shortcut)
        action.setShortcutContext(Qt.WindowShortcut)
        action.triggered.connect(slot)
        self.addAction(action)
        menu.addAction(action)
        return action

    def _show_about(self) -> None:
        """Show app version information."""
        QMessageBox.about(
            self,
            "About SpectrumEditor",
            f"SpectrumEditor {__version__}\n\nA desktop photo editor for non-destructive edits.",
        )

    def _check_for_updates_quietly(self) -> None:
        """Check for updates without notifying when none are available."""
        self._check_for_updates(manual=False)

    def _check_for_updates(self, *, manual: bool) -> None:
        """Start a GitHub release update check."""
        if self._update_check_in_progress:
            if manual:
                QMessageBox.information(self, "Updates", "An update check is already running.")
            return

        self._update_check_in_progress = True
        worker = threading.Thread(
            target=self._run_update_check,
            args=(manual,),
            name="spectrum-update-check",
            daemon=True,
        )
        worker.start()

    def _run_update_check(self, manual: bool) -> None:
        """Run update check in a worker thread."""
        try:
            result: UpdateInfo | UpdateCheckError | None = check_for_update(__version__)
        except UpdateCheckError as exc:
            result = exc
        self._update_signals.finished.emit(result, manual)

    def _handle_update_check_finished(
        self, result: UpdateInfo | UpdateCheckError | None, manual: bool
    ) -> None:
        """Show update check results on the UI thread."""
        self._update_check_in_progress = False

        if isinstance(result, UpdateCheckError):
            if manual:
                QMessageBox.warning(self, "Updates", str(result))
            return

        if result is None:
            if manual:
                QMessageBox.information(
                    self,
                    "Updates",
                    f"SpectrumEditor {__version__} is the latest version.",
                )
            return

        message = (
            f"SpectrumEditor {result.version} is available.\n\n"
            "Open the release page to download the latest build."
        )
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle("Update Available")
        box.setText(message)
        open_button = box.addButton("Open Release", QMessageBox.AcceptRole)
        box.addButton("Later", QMessageBox.RejectRole)
        box.exec()

        if box.clickedButton() == open_button:
            url = result.download_url or result.release_url
            if url:
                QDesktopServices.openUrl(QUrl(url))

    def _create_central_widget(self) -> None:
        """Create mode-based layout with shared filmstrip."""
        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setStyleSheet("background-color: #1a1a1a; color: #ddd;")
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(8, 6, 8, 6)
        toolbar_layout.setSpacing(8)

        self.organise_button = QPushButton("Organise")
        self.organise_button.setCheckable(True)
        self.organise_button.setChecked(True)
        self.organise_button.clicked.connect(self._show_organise_mode)
        self.edit_button = QPushButton("Edit")
        self.edit_button.setCheckable(True)
        self.edit_button.clicked.connect(self._show_edit_mode)
        toolbar_layout.addWidget(self.organise_button)
        toolbar_layout.addWidget(self.edit_button)

        toolbar_layout.addStretch(1)

        root_layout.addWidget(toolbar)

        self.mode_stack = QStackedWidget()

        organise_splitter = QSplitter(Qt.Horizontal)
        self.file_browser = FileBrowser()
        self.file_browser.photo_selected.connect(self._open_file_from_browser)
        self.file_browser.folder_selected.connect(self._on_folder_selected)
        self.file_browser.filter_changed.connect(self._on_filter_changed)
        organise_splitter.addWidget(self.file_browser)

        self.gallery = PhotoGrid(
            icon_size=QSize(220, 170),
            cell_size=QSize(240, 230),
            flow=QListWidget.LeftToRight,
            thumbnail_batch_size=1,
            thumbnail_interval_ms=20,
        )
        self.gallery.setWrapping(True)
        self.gallery.photo_selected.connect(self._load_image)
        organise_splitter.addWidget(self.gallery)
        organise_splitter.setStretchFactor(0, 0)
        organise_splitter.setStretchFactor(1, 1)
        organise_splitter.setSizes([260, 940])
        self.mode_stack.addWidget(organise_splitter)

        self._edit_splitter = QSplitter(Qt.Horizontal)
        canvas_placeholder = QWidget()
        canvas_placeholder.setStyleSheet("background-color: #222;")
        canvas_layout = QVBoxLayout(canvas_placeholder)
        welcome_label = QLabel(
            "No image selected\nChoose a photo in Organise or from the filmstrip"
        )
        welcome_label.setAlignment(Qt.AlignCenter)
        welcome_label.setStyleSheet("color: #999; font-size: 14px;")
        canvas_layout.addWidget(welcome_label)
        self._edit_splitter.addWidget(canvas_placeholder)

        adjustments_placeholder = QWidget()
        adjustments_placeholder.setStyleSheet("background-color: #2a2a2a;")
        adjustments_layout = QVBoxLayout(adjustments_placeholder)
        adjustments_layout.setContentsMargins(0, 0, 0, 0)
        adjustments_layout.setSpacing(0)
        self._edit_splitter.addWidget(adjustments_placeholder)
        self._edit_splitter.setStretchFactor(0, 3)
        self._edit_splitter.setStretchFactor(1, 1)
        self._edit_splitter.setSizes([900, 320])
        self._edit_splitter.splitterMoved.connect(
            lambda _pos, _index: self._persist_workspace_context()
        )
        self.mode_stack.addWidget(self._edit_splitter)

        root_layout.addWidget(self.mode_stack, 1)

        action_bar = QWidget()
        action_bar.setStyleSheet("background-color: #1a1a1a; color: #ddd;")
        action_layout = QHBoxLayout(action_bar)
        action_layout.setContentsMargins(8, 6, 8, 6)
        action_layout.setSpacing(8)

        self.previous_button = QPushButton("Previous")
        self.previous_button.clicked.connect(self._open_previous_library_image)
        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(self._open_next_library_image)
        action_layout.addWidget(self.previous_button)
        action_layout.addWidget(self.next_button)

        action_layout.addStretch(1)

        self.pick_button = QPushButton("Pick")
        self.pick_button.setToolTip("Mark as picked (P)")
        self.pick_button.setCheckable(True)
        self.pick_button.clicked.connect(lambda: self._set_current_pick_status("picked"))
        self.dismiss_button = QPushButton("Reject")
        self.dismiss_button.setToolTip(
            "Mark as rejected; rejected photos stay visible unless a filter excludes them (X)"
        )
        self.dismiss_button.setCheckable(True)
        self.dismiss_button.clicked.connect(lambda: self._set_current_pick_status("dismissed"))
        self.clear_status_button = QPushButton("Clear")
        self.clear_status_button.setToolTip("Clear pick/reject status (U)")
        self.clear_status_button.setCheckable(True)
        self.clear_status_button.clicked.connect(
            lambda: self._set_current_pick_status("unreviewed")
        )
        action_layout.addWidget(self.pick_button)
        action_layout.addWidget(self.dismiss_button)
        action_layout.addWidget(self.clear_status_button)

        action_layout.addSpacing(8)
        action_layout.addWidget(QLabel("Rating:"))

        self.star_buttons = []
        for rating in range(1, 6):
            button = QPushButton(str(rating))
            button.setFixedWidth(28)
            button.setToolTip(f"Rate {rating} star{'s' if rating > 1 else ''}")
            button.clicked.connect(
                lambda _checked=False, value=rating: self._set_current_rating(value)
            )
            self.star_buttons.append(button)
            action_layout.addWidget(button)
        self.clear_rating_button = QPushButton("0")
        self.clear_rating_button.setCheckable(True)
        self.clear_rating_button.setFixedWidth(28)
        self.clear_rating_button.setToolTip("Clear rating")
        self.clear_rating_button.clicked.connect(lambda: self._set_current_rating(0))
        action_layout.addWidget(self.clear_rating_button)

        root_layout.addWidget(action_bar)

        self.filmstrip = PhotoGrid(
            icon_size=QSize(138, 88),
            cell_size=QSize(152, 132),
            flow=QListWidget.LeftToRight,
            thumbnail_batch_size=2,
            thumbnail_interval_ms=30,
        )
        self.filmstrip.setWrapping(False)
        self.filmstrip.setFixedHeight(136)
        self.filmstrip.photo_selected.connect(self._load_image)
        root_layout.addWidget(self.filmstrip)

        self.setCentralWidget(root)
        self._main_splitter = organise_splitter
        self._center_splitter = self._edit_splitter
        self._canvas_placeholder = canvas_placeholder
        self._adjustments_placeholder = adjustments_placeholder

    def _change_root_folder(self) -> None:
        """Change the root folder shown in the folder tree."""
        folder = QFileDialog.getExistingDirectory(self, "Change Root Folder")
        if not folder:
            return

        root_folder = Path(folder)
        self._remember_library_root(root_folder)
        self.file_browser.load_folder(root_folder)
        self._index_visible_folder_images()
        self._on_filter_changed()

    def _open_file_from_browser(self, path: Path) -> None:
        """Open a file selected from the file browser."""
        self._load_image(path)

    def _show_organise_mode(self) -> None:
        """Switch to the organise workspace."""
        self.mode_stack.setCurrentIndex(0)
        self.organise_button.setChecked(True)
        self.edit_button.setChecked(False)
        self._persist_workspace_context()

    def _show_edit_mode(self) -> None:
        """Switch to the edit workspace."""
        self.mode_stack.setCurrentIndex(1)
        self.organise_button.setChecked(False)
        self.edit_button.setChecked(True)
        self._apply_default_edit_splitter_size()
        self._persist_workspace_context()

    def _apply_default_edit_splitter_size(self) -> None:
        """Set a sensible initial edit tools width while preserving user adjustment later."""
        if self._edit_splitter_default_applied:
            return
        context = SessionState.get_workspace_context()
        sizes = context.get("edit_splitter_sizes")
        if isinstance(sizes, list) and len(sizes) == 2 and all(isinstance(v, int) for v in sizes):
            self._edit_splitter.setSizes(sizes)
            self._edit_splitter_default_applied = True
            return
        total_width = self._edit_splitter.width()
        if total_width <= 0:
            return
        tools_width = min(340, max(280, total_width // 4))
        self._edit_splitter.setSizes([max(1, total_width - tools_width), tools_width])
        self._edit_splitter_default_applied = True

    def _on_folder_selected(self, _folder_path: Path) -> None:
        """Refresh gallery and filmstrip for the selected folder scope."""
        self._index_visible_folder_images()
        self._on_filter_changed()
        self._persist_workspace_context()

    def _on_filter_changed(self) -> None:
        """Refresh gallery and filmstrip for the selected folders and filters."""
        self._active_filter_paths = self._paths_for_active_filters()
        self._set_photo_views(self._active_filter_paths)
        self._refresh_filter_summary()

        if not self._active_filter_paths:
            return

        if self._current_path and self._current_path.resolve() in self._active_filter_paths:
            return

        self._load_image(self._active_filter_paths[0])
        self._persist_workspace_context()

    def _restore_folder(self) -> None:
        """Restore last browsed folder in file browser."""
        last_folder = SessionState.get_last_folder() or (
            self.current_project.folder_path if self.current_project else None
        )
        if last_folder and Path(last_folder).exists():
            try:
                root_folder = Path(last_folder)
                self._remember_library_root(root_folder)
                self.file_browser.load_folder(root_folder)
            except Exception:
                pass  # Silent fail, user can select folder manually

    def _remember_library_root(self, root_folder: Path) -> None:
        """Store the current root folder on the global library metadata row."""
        if not self.current_project:
            return
        resolved = str(root_folder.resolve())
        if self.current_project.folder_path == resolved:
            return
        self.current_project.folder_path = resolved
        self.current_project.save()

    def _open_library_database(self) -> None:
        """Open the global library database."""
        try:
            if self.project_db is None:
                self.project_db = ProjectDB()
            self.current_project = self.project_db.open_library()
            self.setWindowTitle(APPLICATION_NAME)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to open library database: {e}")

    def _restore_last_image(self) -> None:
        """Restore the last opened image from the global library."""
        last_image_path = SessionState.get_last_image()
        if not last_image_path or not Path(last_image_path).exists():
            return
        try:
            self._load_image_silent(Path(last_image_path))
        except Exception:
            pass

    def _restore_workspace_context(self) -> None:
        """Restore workspace mode, filters, and filmstrip position."""
        context = SessionState.get_workspace_context()
        selected_folders = context.get("selected_folders")
        if isinstance(selected_folders, list):
            folders = [Path(folder) for folder in selected_folders if Path(folder).is_dir()]
            self.file_browser.select_folders(folders)
        else:
            selected_folder = context.get("selected_folder")
            if isinstance(selected_folder, str) and Path(selected_folder).is_dir():
                self.file_browser.selected_folder = Path(selected_folder)

        filter_state = context.get("filters")
        if isinstance(filter_state, dict):
            self.file_browser.set_filter_state(filter_state)
        self._on_filter_changed()

        scroll = context.get("filmstrip_scroll")
        if isinstance(scroll, int):
            self._restored_filmstrip_scroll = scroll
            QTimer.singleShot(
                0,
                lambda: self.filmstrip.set_scroll_position(scroll) if self.filmstrip else None,
            )

        mode = context.get("mode")
        if mode == "edit":
            self._show_edit_mode()
        else:
            self._show_organise_mode()

    def _load_image_silent(self, path: Path) -> None:
        """Load an image without showing error dialogs (used for session restore)."""
        # Load image via I/O layer
        img, exif = load_jpeg(str(path))

        # Add to library if one is open
        if self.current_project and self.project_db:
            self.current_image_record = self.project_db.add_image(
                self.current_project.id, str(path.resolve()), exif_data=None
            )
        else:
            self.current_image_record = None

        # Create model with optional image_record for persistence
        # Pass canvas dimensions for dynamic preview sizing
        canvas_width = self._center_splitter.width()
        canvas_height = self._center_splitter.height()
        self.model = ImageModel(
            img,
            image_record=self.current_image_record,
            window_width=canvas_width if canvas_width > 0 else None,
            window_height=canvas_height if canvas_height > 0 else None,
        )

        # Load adjustments from DB if available
        if self.current_image_record:
            adj_dicts = self.current_image_record.load_adjustments()
            if adj_dicts:
                self.model._restore_from_dicts(adj_dicts)
                self.model._current_version = self.current_image_record.current_stack_version

        self.model.render()  # Initial render
        self._current_path = path
        self._current_exif = exif
        if self.gallery:
            self.gallery.set_current_path(path)
        if self.filmstrip:
            self.filmstrip.set_current_path(path)

        # Replace placeholders with actual widgets
        self._create_canvas()
        self._create_stack_panel()

        # Update title
        self.setWindowTitle(f"{APPLICATION_NAME} - {path.name}")

        # Update undo/redo buttons
        self._update_undo_redo_state()
        self._update_library_controls()
        self._refresh_filter_summary()
        self._refresh_current_thumbnail_preview()

    def _load_image(self, path: Path) -> None:
        """Load an image from the given path."""
        try:
            # Use silent load (handles all the logic)
            self._load_image_silent(path)

            SessionState.set_last_image(str(path.resolve()))
            self._persist_workspace_context()

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load image: {e}")

    def _create_canvas(self) -> None:
        """Create and add canvas widget."""
        self.canvas = ImageCanvas(self.model)
        old_canvas = self._center_splitter.widget(0)
        self._center_splitter.replaceWidget(0, self.canvas)
        old_canvas.deleteLater()

    def _create_stack_panel(self) -> None:
        """Create and add stack panel widget."""
        self.stack_panel = StackPanel(self.model, self.canvas)
        # Set the canvas on the crop control so it can interact with it
        self.stack_panel.crop_control.set_canvas(self.canvas)
        # Initialize crop rect on canvas
        if self.model and self.model.stack:
            crop_adj = self.model.stack[1]
            self.canvas.set_crop_rect(
                crop_adj.params.get("top", 0.0),
                crop_adj.params.get("left", 0.0),
                crop_adj.params.get("height", 1.0),
                crop_adj.params.get("width", 1.0),
            )

        # Connect stack panel signals to update library/edit state
        self.stack_panel.adjustment_changed.connect(self._on_adjustment_changed)

        old_panel = self._center_splitter.widget(1)
        self._center_splitter.replaceWidget(1, self.stack_panel)
        old_panel.deleteLater()

    def _save_file(self) -> None:
        """Save image as JPEG."""
        if self.model is None:
            QMessageBox.warning(self, "Warning", "No image loaded")
            return

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Image As",
            "",
            "JPEG Images (*.jpg *.jpeg);;All Files (*)",
        )

        if not path:
            return

        try:
            save_jpeg(path, self.model.rendered, self._current_exif, quality=95)
            QMessageBox.information(self, "Success", f"Image saved to {path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save image: {e}")

    def _undo(self) -> None:
        """Undo last adjustment."""
        if self.model is None:
            return

        result = self.model.undo()
        if result:
            if self.canvas:
                self.canvas.update_display()
            if self.stack_panel:
                self.stack_panel.refresh_stack()
            self._on_adjustment_changed()

        # Update undo/redo button states
        self._update_undo_redo_state()

    def _redo(self) -> None:
        """Redo last undone adjustment."""
        if self.model is None:
            return

        result = self.model.redo()
        if result:
            if self.canvas:
                self.canvas.update_display()
            if self.stack_panel:
                self.stack_panel.refresh_stack()
            self._on_adjustment_changed()

        # Update undo/redo button states
        self._update_undo_redo_state()

    def _update_undo_redo_state(self) -> None:
        """Update undo/redo button enabled state based on model history."""
        if self.model is None:
            self.undo_action.setEnabled(False)
            self.redo_action.setEnabled(False)
            return

        # Only DB-backed models support undo/redo
        if self.model._image_record:
            history = self.model._image_record.get_adjustment_history()
            self.undo_action.setEnabled(self.model._current_version > 0)
            self.redo_action.setEnabled(
                self.model._current_version < (history[-1] if history else 0)
            )
        else:
            self.undo_action.setEnabled(False)
            self.redo_action.setEnabled(False)

    def _on_adjustment_changed(self) -> None:
        """Refresh UI state derived from the current edit stack."""
        self._update_undo_redo_state()
        self._refresh_current_thumbnail_preview()
        self._refresh_filter_summary()

        if self.file_browser.filter_state().get("edited") is not None:
            self._active_filter_paths = self._paths_for_active_filters()
            self._set_photo_views(self._active_filter_paths)

    def _open_previous_library_image(self) -> None:
        """Open the previous image in the active filtered folder scope."""
        self._open_relative_library_image(-1)

    def _open_next_library_image(self) -> None:
        """Open the next image in the active filtered folder scope."""
        self._open_relative_library_image(1)

    def _open_relative_library_image(self, offset: int) -> None:
        """Open an image relative to the current one in the active filtered list."""
        if not self._active_filter_paths:
            self._active_filter_paths = self._paths_for_active_filters()
        if not self._active_filter_paths:
            return

        current = self._current_path.resolve() if self._current_path else None
        try:
            current_index = self._active_filter_paths.index(current) if current else -1
        except ValueError:
            current_index = -1

        next_index = (current_index + offset) % len(self._active_filter_paths)
        self._load_image(self._active_filter_paths[next_index])

    def _set_current_pick_status(self, pick_status: str) -> None:
        """Persist culling state for the current image."""
        if not self.current_image_record:
            return
        current_path = self._current_path.resolve() if self._current_path else None
        previous_paths = self._paths_for_active_filters()
        try:
            current_index = previous_paths.index(current_path) if current_path else 0
        except ValueError:
            current_index = 0

        self.current_image_record.set_library_metadata(pick_status=pick_status)
        self._update_library_controls()
        self._refresh_filter_summary()
        self._refresh_photo_metadata()
        self._advance_after_library_change(previous_paths, current_index)

    def _set_current_rating(self, rating: int) -> None:
        """Persist star rating for the current image."""
        if not self.current_image_record:
            return
        self.current_image_record.set_library_metadata(rating=rating)
        self._update_library_controls()
        self._refresh_filter_summary()
        self._refresh_photo_metadata()

        if self.file_browser.filter_state().get("min_rating") is not None:
            self._active_filter_paths = self._paths_for_active_filters()
            self._set_photo_views(self._active_filter_paths)

    def _advance_after_library_change(
        self,
        previous_paths: list[Path],
        previous_index: int,
    ) -> None:
        """Advance to a useful next image after a pick/dismiss decision."""
        updated_paths = self._paths_for_active_filters()
        self._active_filter_paths = updated_paths
        self._set_photo_views(updated_paths)

        if not previous_paths and not updated_paths:
            return

        if updated_paths:
            next_index = min(previous_index, len(updated_paths) - 1)
            self._load_image(updated_paths[next_index])
        elif previous_paths:
            next_index = (previous_index + 1) % len(previous_paths)
            self._load_image(previous_paths[next_index])

    def _set_photo_views(self, paths: list[Path]) -> None:
        """Update gallery and filmstrip with the same path list."""
        metadata = self._metadata_for_paths(paths)
        if self.gallery:
            self.gallery.set_metadata(metadata)
            self.gallery.set_paths(paths)
        if self.filmstrip:
            self.filmstrip.set_metadata(metadata)
            self.filmstrip.set_paths(paths)
        if self._current_path:
            if self.gallery:
                self.gallery.set_current_path(self._current_path)
            if self.filmstrip:
                self.filmstrip.set_current_path(self._current_path)
        if self._restored_filmstrip_scroll is not None and self.filmstrip:
            self.filmstrip.set_scroll_position(self._restored_filmstrip_scroll)
            self._restored_filmstrip_scroll = None
        self._persist_workspace_context()

    def _refresh_photo_metadata(self) -> None:
        """Refresh thumbnail badges without changing the active path list."""
        metadata = self._metadata_for_paths(self._active_filter_paths)
        if self.gallery:
            self.gallery.set_metadata(metadata)
        if self.filmstrip:
            self.filmstrip.set_metadata(metadata)

    def _refresh_current_thumbnail_preview(self) -> None:
        """Refresh gallery/filmstrip thumbnails from the current rendered edit preview."""
        if not self._current_path or not self.model:
            return

        current_path = self._current_path.resolve()
        has_edits = self.current_image_record is not None and self.model._current_version > 0
        if has_edits and self.model.rendered is not None:
            if self.gallery:
                self.gallery.set_rendered_thumbnail(current_path, self.model.rendered)
            if self.filmstrip:
                self.filmstrip.set_rendered_thumbnail(current_path, self.model.rendered)
            return

        if self.gallery:
            self.gallery.clear_rendered_thumbnail(current_path)
        if self.filmstrip:
            self.filmstrip.clear_rendered_thumbnail(current_path)

    def _metadata_for_paths(self, paths: list[Path]) -> dict[Path, tuple[str, int]]:
        """Return culling/rating metadata keyed by path."""
        if not self.current_project or not self.project_db:
            return {}
        records = {
            Path(image.file_path).resolve(): (image.pick_status, image.rating)
            for image in self.project_db.get_project_images(self.current_project.id)
        }
        return {
            path.resolve(): records[path.resolve()] for path in paths if path.resolve() in records
        }

    def _update_library_controls(self) -> None:
        """Sync the toolbar library controls with the selected image record."""
        if self.current_image_record:
            pick_status = self.current_image_record.pick_status
            rating = self.current_image_record.rating
        else:
            pick_status = "unreviewed"
            rating = 0

        self.pick_button.setChecked(pick_status == "picked")
        self.dismiss_button.setChecked(pick_status == "dismissed")
        self.clear_status_button.setChecked(pick_status == "unreviewed")

        for index, button in enumerate(self.star_buttons, start=1):
            button.setText("★" if index <= rating else str(index))
        self.clear_rating_button.setChecked(rating == 0)

    def _refresh_filter_summary(self) -> None:
        """Refresh the filter result summary in the sidebar."""
        folder_count = len(self.file_browser.selected_folder_image_paths())
        visible_count = len(self._paths_for_active_filters())
        folder_label = "folder" if len(self.file_browser.selected_folders()) == 1 else "folders"
        self.file_browser.set_filter_summary(
            f"{visible_count} of {folder_count} photos in selected {folder_label}"
        )

    def _paths_for_active_filters(self) -> list[Path]:
        """Return selected folder images matching the active metadata filters."""
        folder_paths = [path.resolve() for path in self.file_browser.selected_folder_image_paths()]
        if not folder_paths:
            return []

        filter_state = self.file_browser.filter_state()
        has_metadata_filter = any(value is not None for value in filter_state.values())
        if not has_metadata_filter:
            return folder_paths

        if not self.current_project or not self.project_db:
            return []

        min_rating = filter_state.get("min_rating")
        exact_rating = 0 if min_rating == 0 else None
        min_rating_filter = min_rating if isinstance(min_rating, int) and min_rating > 0 else None
        images = self.project_db.find_images(
            self.current_project.id,
            exact_rating=exact_rating,
            min_rating=min_rating_filter,
            pick_status=filter_state.get("pick_status"),
            edited=filter_state.get("edited"),
        )
        folder_set = set(folder_paths)
        matching_paths = {
            Path(image.file_path).resolve()
            for image in images
            if Path(image.file_path).exists()
        }
        return [path for path in folder_paths if path in folder_set and path in matching_paths]

    def _index_visible_folder_images(self) -> None:
        """Add selected folder files to the project without decoding them."""
        if not self.current_project or not self.project_db:
            return
        for path in self.file_browser.selected_folder_image_paths():
            try:
                self.project_db.add_image(self.current_project.id, str(path.resolve()))
            except Exception:
                continue

    def _persist_workspace_context(self) -> None:
        """Persist lightweight workflow state for the next launch."""
        if not hasattr(self, "mode_stack"):
            return
        mode = "edit" if self.mode_stack.currentIndex() == 1 else "organise"
        selected_folder = (
            str(self.file_browser.selected_folder)
            if getattr(self, "file_browser", None) and self.file_browser.selected_folder
            else None
        )
        selected_folders = [str(folder) for folder in self.file_browser.selected_folders()]
        filmstrip_scroll = self.filmstrip.scroll_position() if self.filmstrip else 0
        SessionState.set_workspace_context(
            mode=mode,
            selected_folder=selected_folder,
            selected_folders=selected_folders,
            filters=self.file_browser.filter_state(),
            filmstrip_scroll=filmstrip_scroll,
            edit_splitter_sizes=(
                self._edit_splitter.sizes() if hasattr(self, "_edit_splitter") else None
            ),
        )

    def closeEvent(self, event) -> None:
        """Persist workflow context before closing."""
        self._persist_workspace_context()
        super().closeEvent(event)

    def resizeEvent(self, event) -> None:
        """Handle window resize to update preview cache for new canvas size."""
        super().resizeEvent(event)

        # Update model with new canvas dimensions for dynamic preview sizing
        if self.model:
            canvas_width = self._center_splitter.width()
            canvas_height = self._center_splitter.height()
            if canvas_width > 0 and canvas_height > 0:
                self.model.set_window_size(canvas_width, canvas_height)
