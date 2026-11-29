"""Main window, project actions, and application preferences."""

from pathlib import Path

from PySide6.QtCore import QSettings, QSignalBlocker
from PySide6.QtGui import QAction, QImage, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
)

from . import __version__
from .project import PROJECT_EXTENSION, Project, ProjectError, load_project, save_project
from .screenshot import ScreenshotError, decode_screenshot
from .settings import remembers_window_geometry, store_window_geometry, window_geometry
from .workspaces import FontFinder, VisualEditor

APP_TITLE = f"Majesticsub v{__version__}"
PROJECT_FILTER = f"Majesticsub Projects (*{PROJECT_EXTENSION})"


class MainWindow(QMainWindow):
    def __init__(self, settings: QSettings) -> None:
        super().__init__()
        self.settings = settings
        self.project_path: Path | None = None
        self.saved_project = Project()
        self._screenshot_dirty = False
        self.resize(1220, 780)
        self.setMinimumSize(960, 660)
        geometry = window_geometry(settings)
        if geometry:
            self.restoreGeometry(geometry)

        self.editor = VisualEditor()
        self.font_finder = FontFinder()
        self.tabs = QTabWidget()
        self.tabs.addTab(self.editor, "Visual ASS Editor")
        self.tabs.addTab(self.font_finder, "Smart Font Finder")
        self.setCentralWidget(self.tabs)
        self.font_finder.translated_text.textChanged.connect(self._update_title)
        self.font_finder.screenshot_changed.connect(self._update_screenshot_dirty)
        self._create_menus()
        self._update_title()
        self.statusBar().showMessage("Ready")

    def _translated_text(self) -> str:
        document = self.font_finder.translated_text.document()
        return document.toRawText().replace("\u2029", "\n")

    @property
    def current_project(self) -> Project:
        return Project(self._translated_text(), self.font_finder.screenshot)

    @property
    def has_unsaved_changes(self) -> bool:
        return self._screenshot_dirty or self._translated_text() != self.saved_project.translated_text

    def _update_screenshot_dirty(self) -> None:
        self._screenshot_dirty = self.font_finder.screenshot != self.saved_project.screenshot
        self._update_title()

    def _update_title(self) -> None:
        title = APP_TITLE
        if self.project_path:
            title += f" — {self.project_path.name}"
        if self.has_unsaved_changes:
            title += " *"
        self.setWindowTitle(title)

    def _create_menus(self) -> None:
        shortcuts = QKeySequence.StandardKey
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction("&New Project", shortcuts.New, self.new_project)
        file_menu.addAction("&Open Project…", shortcuts.Open, self.open_project)
        file_menu.addAction("&Save Project", shortcuts.Save, self.save_project)
        file_menu.addAction("Save Project &As…", shortcuts.SaveAs, self.save_project_as)
        file_menu.addSeparator()
        file_menu.addAction("E&xit", shortcuts.Quit, self.close)

        edit_menu = self.menuBar().addMenu("&Edit")
        paste = edit_menu.addAction("Paste Screenshot", "Ctrl+Shift+V", self.font_finder.paste_screenshot)
        paste.setEnabled(False)
        self.tabs.currentChanged.connect(
            lambda index: paste.setEnabled(self.tabs.widget(index) is self.font_finder)
        )

        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction("Visual ASS Editor", lambda: self.tabs.setCurrentWidget(self.editor))
        view_menu.addAction("Smart Font Finder", lambda: self.tabs.setCurrentWidget(self.font_finder))

        tools_menu = self.menuBar().addMenu("&Tools")
        tools_menu.addAction("&Settings…", self.show_settings)
        aegisub_menu = self.menuBar().addMenu("&Aegisub")
        bridge = QAction("Aegisub Bridge (planned)", self)
        bridge.setEnabled(False)
        aegisub_menu.addAction(bridge)
        help_menu = self.menuBar().addMenu("&Help")
        help_menu.addAction("&About Majesticsub", self.show_about)

    def _set_project(self, project: Project, path: Path | None, image: QImage | None = None) -> None:
        self.project_path = path
        with QSignalBlocker(self.font_finder.translated_text), QSignalBlocker(self.font_finder):
            self.font_finder.translated_text.setPlainText(project.translated_text)
            if project.screenshot is not None and image is not None:
                self.font_finder.show_screenshot(project.screenshot, image)
            else:
                self.font_finder.clear_screenshot()
        self.saved_project = self.current_project
        self._screenshot_dirty = False
        self._update_title()

    def _confirm_project_change(self) -> bool:
        if not self.has_unsaved_changes:
            return True
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.question(
            self,
            "Unsaved Changes",
            "Save changes to the current project?",
            buttons.Save | buttons.Discard | buttons.Cancel,
            buttons.Save,
        )
        if choice == buttons.Save:
            return self.save_project()
        return choice == buttons.Discard

    def new_project(self) -> None:
        if self._confirm_project_change():
            self._set_project(Project(), None)
            self.statusBar().showMessage("New project", 4000)

    def open_project(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, "Open Project", "", PROJECT_FILTER)
        if not filename:
            return
        path = Path(filename).absolute()
        try:
            if path.suffix.lower() != PROJECT_EXTENSION:
                raise ProjectError(f"Choose a {PROJECT_EXTENSION} project.")
            project = load_project(path)
            image = decode_screenshot(project.screenshot) if project.screenshot is not None else None
        except (OSError, ProjectError, ScreenshotError) as error:
            QMessageBox.warning(self, "Could Not Open Project", str(error))
            return
        previous_save = self.saved_project
        if not self._confirm_project_change():
            return
        # Saving while reopening the same path already leaves the latest version active.
        if self.saved_project is previous_save or path != self.project_path:
            self._set_project(project, path, image)
        self.statusBar().showMessage("Project opened", 4000)

    def save_project(self) -> bool:
        if self.project_path is None:
            return self.save_project_as()
        return self._save_to(self.project_path)

    def save_project_as(self) -> bool:
        dialog = QFileDialog(self, "Save Project As", "", PROJECT_FILTER)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(PROJECT_EXTENSION[1:])
        dialog.selectFile(str(self.project_path) if self.project_path else f"Untitled{PROJECT_EXTENSION}")
        if not dialog.exec():
            return False
        path = Path(dialog.selectedFiles()[0]).absolute()
        if path.suffix.lower() != PROJECT_EXTENSION:
            QMessageBox.warning(self, "Could Not Save Project", f"Use the {PROJECT_EXTENSION} extension.")
            return False
        return self._save_to(path)

    def _save_to(self, path: Path) -> bool:
        project = self.current_project
        try:
            save_project(path, project)
        except (OSError, UnicodeError, ProjectError) as error:
            QMessageBox.warning(self, "Could Not Save Project", str(error))
            return False
        self.project_path = path
        self.saved_project = project
        self._screenshot_dirty = False
        self._update_title()
        self.statusBar().showMessage("Project saved", 4000)
        return True

    def show_settings(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Settings")
        remember = QCheckBox("Remember window size and position")
        remember.setChecked(remembers_window_geometry(self.settings))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.addWidget(remember)
        layout.addWidget(buttons)
        if dialog.exec():
            self.settings.setValue("window/rememberGeometry", remember.isChecked())
            store_window_geometry(self.settings, self.saveGeometry())
            self.statusBar().showMessage("Settings saved", 4000)

    def show_about(self) -> None:
        QMessageBox.about(
            self, "About Majesticsub", f"{APP_TITLE}\nThe Visual Typesetting Assistant for Aegisub"
        )

    def closeEvent(self, event) -> None:
        if self._confirm_project_change():
            store_window_geometry(self.settings, self.saveGeometry())
            event.accept()
        else:
            event.ignore()
