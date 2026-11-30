"""Deterministic Qt tests for project actions while the playback backend is busy."""

from fractions import Fraction

import pytest
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog, QMessageBox

from majesticsub.media import FrameIndex, parse_metadata
from majesticsub.project import Project, load_project, save_project
from majesticsub.window import MainWindow


class ControlledPlayback(QObject):
    opened = Signal()
    frame = Signal(QImage, int, int)
    changed = Signal()
    failed = Signal(str)
    ass_finished = Signal(bool, str)

    def __init__(self, dependencies, path, parent):
        super().__init__(parent)
        self.info = parse_metadata({
            "streams": [{"index": 0, "codec_type": "video", "width": 1920, "height": 1080}],
            "format": {"duration": "1"},
        })
        self.index = FrameIndex(Fraction(1, 1000))
        self.index.complete = True
        self.index_for_save = None
        self.frame_number = None
        self.duration = self.info.duration
        self.position = Fraction(0)
        self.seeking = False
        self.paused = True
        self.seek_message = ""
        self.backend_version = self.decoder_version = self.renderer_version = "Controlled playback"
        self.subtitle_id = None
        self.ready = False
        self.closed = False
        self.ass_action = None

    def start(self):
        pass

    def close(self):
        self.closed = True

    def set_paused(self, value):
        self.paused = value

    def index_status(self, persisted):
        return ""

    def set_audio(self, volume, muted):
        pass

    def hide_ass(self, hidden):
        pass

    def complete_video(self, success=True):
        if success:
            self.ready = True
            self.opened.emit()
        else:
            self.failed.emit("Invalid video")

    def change_ass(self, action, source):
        self.ass_action = action

    def complete_ass(self, success=True):
        if success:
            self.subtitle_id = "no" if self.ass_action == "unload" else "1"
        self.ass_finished.emit(success, "" if success else "Invalid ASS")


@pytest.fixture
def loaded_window(qt_app, qt_callback_guard, monkeypatch, tmp_path):
    monkeypatch.setattr("majesticsub.preview.Playback", ControlledPlayback)
    monkeypatch.setattr("majesticsub.preview.Dependencies.discover", lambda *_: object())
    window = MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    media = window.editor.media
    video = tmp_path / "old.mp4"
    video.touch()
    ass = make_ass(tmp_path / "old.ass")
    media.open_video(video)
    media.pending.complete_video()
    media.open_ass(ass)
    media.session.complete_ass()
    assert window._save_to(tmp_path / "original.msub")
    yield window
    media.shutdown()
    window.deleteLater()
    qt_app.processEvents()


def make_ass(path):
    path.write_text("[Script Info]\nScriptType: v4.00+\n[Events]\n", encoding="utf-8")
    return path


def request_media_edit(window, kind, directory):
    media = window.editor.media
    candidate = directory / ("replacement.mp4" if kind == "video" else "replacement.ass")
    if kind == "video":
        candidate.touch()
        media.open_video(candidate)
        finish = media.pending.complete_video
    else:
        media.open_ass(make_ass(candidate))
        finish = media.session.complete_ass
    assert media.reference_change_pending
    return candidate, finish


@pytest.mark.parametrize("kind", ["video", "ass"])
@pytest.mark.parametrize("action", ["save_project", "save_project_as", "new_project", "open_project", "close"])
def test_project_action_waits_for_pending_media(loaded_window, monkeypatch, tmp_path, kind, action):
    window = loaded_window
    media = window.editor.media
    old_session = media.session
    source = window.project_path
    saved = window.saved_project
    original = load_project(source)
    assert not window.has_unsaved_changes
    candidate, finish = request_media_edit(window, kind, tmp_path)

    def unexpected_dialog(*args):
        pytest.fail("Project dialogs must wait for the media reference change")

    monkeypatch.setattr(QMessageBox, "question", unexpected_dialog)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", unexpected_dialog)
    monkeypatch.setattr(QFileDialog, "exec", unexpected_dialog)
    result = getattr(window, action)()
    if action in ("save_project", "save_project_as", "close"):
        assert result is False
    assert "Wait for it to finish" in window.statusBar().currentMessage()
    assert media.reference_change_pending and not old_session.closed
    assert window.saved_project is saved and window.project_path == source
    assert load_project(source) == original

    finish()
    assert not media.reference_change_pending and window.has_unsaved_changes
    copy = tmp_path / "copy.msub"
    other = tmp_path / "other.msub"
    save_project(other, Project("Other project"))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Save)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(other), ""))
    monkeypatch.setattr(QFileDialog, "exec", lambda dialog: 1)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda dialog: [str(copy)])
    result = getattr(window, action)()
    if action in ("save_project", "save_project_as", "close"):
        assert result is True
    if action == "new_project":
        assert window.project_path is None and window.current_project == Project()
    if action == "open_project":
        assert window.project_path == other and window.current_project == Project("Other project")
    if action == "close":
        assert media.session is None
    if action == "save_project_as":
        assert load_project(source) == original
    updated = load_project(copy if action == "save_project_as" else source)
    assert (updated.video_path if kind == "video" else updated.ass_path) == candidate.name


@pytest.mark.parametrize("kind", ["video", "ass"])
def test_failed_replacement_keeps_confirmed_media_and_unblocks_save(loaded_window, tmp_path, kind):
    window = loaded_window
    original = window.current_project
    _, finish = request_media_edit(window, kind, tmp_path)
    finish(False)
    assert not window.editor.media.reference_change_pending
    assert window.current_project == original and not window.has_unsaved_changes
    assert window.save_project()


def test_pending_ass_unload_blocks_save_until_removed(loaded_window):
    window = loaded_window
    media = window.editor.media
    media.unload_ass()
    assert media.reference_change_pending
    assert not window.save_project()
    assert load_project(window.project_path).ass_path == "old.ass"
    media.session.complete_ass()
    assert not media.reference_change_pending and window.has_unsaved_changes
    assert window.save_project()
    assert load_project(window.project_path).ass_path is None


@pytest.mark.parametrize("background", ["video reopen", "ass reload"])
def test_background_media_operation_does_not_block_save_or_close(loaded_window, background):
    window = loaded_window
    media = window.editor.media
    if background == "video reopen":
        window._set_project(load_project(window.project_path), window.project_path)
        worker = media.pending
    else:
        media._active_ass("reload")
        worker = media.session
        assert worker.ass_action == "reload"
    assert not media.reference_change_pending
    assert window.save_project()
    assert window.close()
    assert worker.closed


@pytest.mark.parametrize("action", ["save_project_as", "open_project", "new_project", "close"])
def test_pending_media_is_rechecked_after_modal_dialog(loaded_window, monkeypatch, tmp_path, action):
    window = loaded_window
    source = window.project_path
    original = load_project(source)
    other = tmp_path / "other.msub"
    save_project(other, Project("Other project"))
    window.font_finder.translated_text.setPlainText("unsaved edit")

    def request_edit(result):
        request_media_edit(window, "ass", tmp_path)
        return result

    monkeypatch.setattr(QFileDialog, "exec", lambda dialog: request_edit(1))
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda dialog: [str(other)])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: request_edit((str(other), "")))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: request_edit(QMessageBox.StandardButton.Discard))
    getattr(window, action)()
    assert window.editor.media.reference_change_pending
    assert window.project_path == source and window.current_project.translated_text == "unsaved edit"
    assert load_project(source) == original and load_project(other) == Project("Other project")
    assert "Wait for it to finish" in window.statusBar().currentMessage()


@pytest.mark.parametrize("kind", ["video", "ass"])
def test_competing_media_edit_does_not_discard_pending_reference(loaded_window, tmp_path, kind):
    window = loaded_window
    media = window.editor.media
    original = window.current_project
    candidate, finish = request_media_edit(window, kind, tmp_path)
    if kind == "video":
        media.open_ass(make_ass(tmp_path / "competing.ass"))
        assert media.ass_path.name == "old.ass"
    else:
        competing = tmp_path / "competing.mp4"
        competing.touch()
        media.open_video(competing)
        assert media.pending is None
    assert media.reference_change_pending and window.current_project == original
    finish()
    assert (media.video_path if kind == "video" else media.ass_path) == candidate
