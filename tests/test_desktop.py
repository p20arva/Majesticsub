import base64
import json
import os
import subprocess
import sys
from importlib.metadata import version
from textwrap import dedent
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QByteArray, QMimeData, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QColor, QDropEvent, QImage
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from majesticsub import __version__
from majesticsub.project import Project, load_project, save_project
from majesticsub.screenshot import decode_screenshot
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


@pytest.fixture
def screenshot_window(qt_app, tmp_path):
    return MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))


@pytest.mark.parametrize("source", ["file", "clipboard", "drop"])
def test_imported_screenshot_is_saved_and_reopened(qt_app, screenshot_window, tmp_path, monkeypatch, source):
    window = screenshot_window
    window.tabs.setCurrentWidget(window.font_finder)
    window.show()
    finder = window.font_finder
    image = QImage(1280, 720, QImage.Format.Format_RGBA8888)
    image.fill(QColor(10, 20, 30, 127))
    image.setPixelColor(1, 1, QColor(4, 5, 6, 0))
    source_path = tmp_path / "看板 image.png"
    assert image.save(str(source_path))
    mime = QMimeData()
    if source == "file":
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source_path), ""))
        finder.choose_screenshot()
    elif source == "clipboard":
        mime.setImageData(image)
        monkeypatch.setattr(QApplication, "clipboard", lambda: SimpleNamespace(mimeData=lambda: mime))
        finder.paste_screenshot()
    else:
        mime.setUrls([QUrl.fromLocalFile(str(source_path))])
        drop = QDropEvent(
            QPointF(20, 20), Qt.DropAction.CopyAction, mime,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        )
        finder.preview.dropEvent(drop)
        assert drop.isAccepted()
    qt_app.processEvents()

    assert finder.preview.pixmap().width() < image.width()
    assert window.has_unsaved_changes and window.windowTitle().endswith("*")
    screenshot = window.current_project.screenshot
    assert screenshot.label == ("Pasted image" if source == "clipboard" else source_path.name)
    source_path.unlink()
    finder.translated_text.setPlainText("Translated sign")
    original = tmp_path / "original.msub"
    copy = tmp_path / "independent copy.msub"
    monkeypatch.setattr(QFileDialog, "exec", lambda dialog: 1)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda dialog: [str(original)])
    assert window.save_project()
    assert not window.has_unsaved_changes

    def unexpected_encode(*args):
        pytest.fail("Saving or reopening a screenshot must reuse its PNG bytes")

    monkeypatch.setattr("majesticsub.workspaces.encode_screenshot", unexpected_encode)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda dialog: [str(copy)])
    assert window.save_project_as()
    assert load_project(copy) == load_project(original) == Project("Translated sign", screenshot)

    window.new_project()
    assert window.current_project == Project()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(copy), ""))
    window.open_project()
    assert window.current_project == Project("Translated sign", screenshot)
    assert screenshot.label in finder.image_details.text()
    assert "1280 × 720 px" in finder.image_details.text()
    restored = decode_screenshot(window.current_project.screenshot)
    assert restored.convertToFormat(image.format()) == image
    assert not window.has_unsaved_changes

    finder.clear_button.click()
    assert window.current_project == Project("Translated sign")
    assert window.has_unsaved_changes and window.windowTitle().endswith("*")
    assert load_project(copy).screenshot == screenshot
    assert window.save_project()
    assert load_project(copy).screenshot is None
    assert load_project(original).screenshot == screenshot
    assert not window.has_unsaved_changes
    window.close()


def test_cancel_and_invalid_input_preserve_screenshot_edits(screenshot_window, tmp_path, monkeypatch):
    window = screenshot_window
    finder = window.font_finder
    mime = QMimeData()
    image = QImage(8, 8, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    mime.setImageData(image)
    finder.load_mime(mime)
    saved_path = tmp_path / "saved.msub"
    assert window._save_to(saved_path)
    saved = window.current_project
    finder.load_mime(mime)
    assert not window.has_unsaved_changes

    image.fill(QColor("blue"))
    mime.setImageData(image)
    finder.load_mime(mime)
    assert window.current_project.screenshot != saved.screenshot
    assert window.has_unsaved_changes and window.windowTitle().endswith("*")
    finder.translated_text.setPlainText("Keep this revision")
    edited = window.current_project
    details = finder.image_details.text()
    window_title = window.windowTitle()
    preview = finder.preview.source.cacheKey()
    buttons = QMessageBox.StandardButton
    monkeypatch.setattr(QMessageBox, "question", lambda *args: buttons.Cancel)
    monkeypatch.setattr(QFileDialog, "exec", lambda dialog: 0)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(saved_path), ""))
    window.new_project()
    window.open_project()
    assert not window.close()
    assert not window.save_project_as()

    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: errors.append(text))
    finder.load_mime(QMimeData())
    assert errors and "single local image" in errors[-1]
    png = bytearray(edited.screenshot.png)
    png[png.index(b"IDAT") + 4] ^= 0xFF
    corrupted_path = tmp_path / "corrupted.msub"
    corrupted_path.write_text(json.dumps({
        "schema_version": 2, "translated_text": "Corrupt project text",
        "screenshot": {"png_base64": base64.b64encode(png).decode("ascii"), "label": "Bad PNG"},
    }), encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(corrupted_path), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: pytest.fail("Validate before prompting"))
    window.open_project()
    assert "embedded PNG screenshot" in errors[-1]
    assert window.current_project == edited
    assert window.project_path == saved_path
    assert window.windowTitle() == window_title
    assert finder.image_details.text() == details and finder.preview.source.cacheKey() == preview
    assert load_project(saved_path) == saved

    monkeypatch.setattr(QMessageBox, "question", lambda *args: buttons.Discard)
    window.new_project()
    assert window.current_project == Project()
    assert finder.preview.source.isNull()
    assert window.project_path is None and not window.has_unsaved_changes
    window.close()


def test_save_before_reopening_the_current_project(screenshot_window, tmp_path, monkeypatch):
    window = screenshot_window
    path = tmp_path / "current.msub"
    assert window._save_to(path)
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(QColor("green"))
    mime = QMimeData()
    mime.setImageData(image)
    window.font_finder.load_mime(mime)
    project = window.current_project
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Save)
    window.open_project()
    assert window.current_project == load_project(path) == project
    assert not window.has_unsaved_changes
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
