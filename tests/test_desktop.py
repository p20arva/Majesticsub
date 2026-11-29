import os
import subprocess
import sys
from importlib.metadata import version
from textwrap import dedent

from PySide6.QtCore import QByteArray, QSettings
from PySide6.QtWidgets import QFileDialog, QMessageBox

from majesticsub import __version__
from majesticsub.project import Project, load_project, save_project
from majesticsub.settings import remembers_window_geometry, store_window_geometry, window_geometry
from majesticsub.window import APP_TITLE, MainWindow


def test_application_version(qt_app, tmp_path, monkeypatch):
    window = MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    about_messages = []
    monkeypatch.setattr(QMessageBox, "about", lambda parent, title, text: about_messages.append(text))
    window.show_about()
    assert version("Majesticsub") == __version__ == "0.0.1"
    assert window.windowTitle() == APP_TITLE == f"Majesticsub v{__version__}"
    assert APP_TITLE in about_messages[0]
    window.close()


def test_settings_persist(tmp_path):
    path = str(tmp_path / "settings.ini")
    settings = QSettings(path, QSettings.Format.IniFormat)
    assert remembers_window_geometry(settings)
    geometry = QByteArray(b"geometry")
    store_window_geometry(settings, geometry)
    restored = QSettings(path, QSettings.Format.IniFormat)
    assert window_geometry(restored) == geometry

    restored.setValue("window/rememberGeometry", False)
    store_window_geometry(restored, geometry)
    settings = QSettings(path, QSettings.Format.IniFormat)
    assert not remembers_window_geometry(settings)
    assert window_geometry(settings).isEmpty()
    assert not settings.contains("window/geometry")


def test_window_restores_saved_size(qt_app, tmp_path):
    path = str(tmp_path / "settings.ini")
    window = MainWindow(QSettings(path, QSettings.Format.IniFormat))
    window.show()
    window.resize(window.minimumWidth(), 670)
    qt_app.processEvents()
    size = window.size()
    assert window.close()
    restored = MainWindow(QSettings(path, QSettings.Format.IniFormat))
    assert restored.size() == size
    restored.close()


def test_project_actions_protect_unsaved_text(qt_app, tmp_path, monkeypatch):
    window = MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    text = window.font_finder.translated_text
    assert window.current_project == Project()
    text.setPlainText("First\u00a0project\nSecond line")
    assert window.has_unsaved_changes
    assert window.windowTitle().endswith("*")

    buttons = QMessageBox.StandardButton
    monkeypatch.setattr(QMessageBox, "question", lambda *args: buttons.Cancel)
    window.new_project()
    assert window.current_project.translated_text == "First\u00a0project\nSecond line"
    assert not window.close()

    path = tmp_path / "draft.msub"
    assert window._save_to(path)
    assert load_project(path) == Project("First\u00a0project\nSecond line")
    assert not window.has_unsaved_changes
    text.setPlainText("Save these edits before opening")
    other = tmp_path / "other.msub"
    save_project(other, Project("Other project"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(other), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: buttons.Save)
    window.open_project()
    assert load_project(path) == Project("Save these edits before opening")
    assert window.current_project == Project("Other project")
    assert not window.has_unsaved_changes

    window.new_project()
    assert window.project_path is None
    assert window.current_project == Project()
    window.close()


def test_application_starts(qt_app, tmp_path):
    probe = dedent("""
        import runpy
        import sys
        from PySide6.QtCore import QSettings, QTimer
        from PySide6.QtWidgets import QApplication
        from majesticsub import __version__, settings
        from majesticsub.window import MainWindow

        settings.user_settings = lambda: QSettings(sys.argv[1], QSettings.Format.IniFormat)
        show = MainWindow.show

        def show_and_check(window):
            show(window)
            assert window.isVisible()
            assert QApplication.applicationVersion() == __version__
            assert window.tabs.count() == 2
            assert window.tabs.currentWidget() is window.editor
            window.tabs.setCurrentIndex(1)
            assert window.tabs.currentWidget() is window.font_finder
            QTimer.singleShot(0, window.close)

        MainWindow.show = show_and_check
        runpy.run_module("majesticsub", run_name="__main__")
    """)
    result = subprocess.run(
        [sys.executable, "-c", probe, str(tmp_path / "smoke.ini")],
        capture_output=True,
        text=True,
        timeout=20,
        env=os.environ.copy(),
    )
    assert result.returncode == 0, result.stdout + result.stderr
