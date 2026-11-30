from fractions import Fraction
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings

from majesticsub.media import (
    Dependencies, FrameIndex, MediaError, format_timestamp, local_file, parse_metadata, parse_timestamp,
)
from majesticsub.project import Project, load_project, portable_reference, resolve_reference, save_project
from majesticsub.window import MainWindow


def test_media_info_uses_time_base_and_ignores_cover_art():
    info = parse_metadata({
        "streams": [
            {"index": 0, "codec_type": "video", "disposition": {"attached_pic": 1}},
            {"index": 1, "codec_type": "audio", "codec_name": "opus", "channels": 2},
            {"index": 2, "codec_type": "video", "codec_name": "hevc", "width": 720, "height": 480,
             "display_aspect_ratio": "16:9", "time_base": "1/1000", "start_pts": 903,
             "avg_frame_rate": "24000/1001", "r_frame_rate": "30/1"},
        ],
        "format": {"format_name": "matroska,webm", "start_time": "0.895", "duration": "3.500"},
        "program_version": {"version": "7.1.1"},
    })
    assert (info.video_index, info.codec, info.width, info.height) == (2, "hevc", 720, 480)
    assert info.start == Fraction(895, 1000)
    assert info.duration == Fraction(7, 2)
    assert info.time_base == Fraction(1, 1000)
    assert info.display_aspect == Fraction(16, 9)
    assert info.nominal_rate == 30 and info.average_rate == Fraction(24000, 1001)
    assert "opus" in info.audio[0] and info.probe_version == "7.1.1"


def test_missing_metadata_is_explicit():
    info = parse_metadata({"streams": [{"index": 0, "codec_type": "video", "width": 160, "height": 90}]})
    assert info.time_base is info.duration is info.nominal_rate is info.average_rate is info.display_aspect is None
    assert FrameIndex(info.time_base).problem
    with pytest.raises(MediaError, match="no playable video"):
        parse_metadata({})


@pytest.mark.parametrize("ticks", [(90000, 93754, 97508, 101262), (90000, 91920, 95760, 102000)])
def test_index_cfr_and_vfr_bounds_and_rounding(ticks):
    index = FrameIndex(Fraction(1, 90000))
    for tick in ticks:
        index.append(f"frame|pts={tick}|side_data".encode())
    first, second, last = (Fraction(tick, 90000) for tick in (ticks[0], ticks[1], ticks[-1]))
    assert index.time(0) == first == 1
    assert index.at_or_after(first - Fraction(1, 20)) == 0
    assert index.at_or_after(first + Fraction(1, 1_000_000)) == 1
    assert index.at_or_after(second) == 1
    assert index.match(float(second)) == 1
    assert index.match(float(second + Fraction(1, 100_000))) is None
    assert index.at_or_after(last + 1) is None
    index.complete = True
    assert index.at_or_after(last) == index.at_or_after(last + 1) == 3
    assert index.match(float(last)) == 3


@pytest.mark.parametrize("bad", [b"frame|pts=N/A", b"frame", b"frame|pts=1", b"frame|pts=0"])
def test_unreliable_frames_disable_matching_and_seeking(bad):
    index = FrameIndex(Fraction(1, 1000))
    index.append(b"frame|pts=1")
    index.append(bad)
    assert index.problem
    assert index.match(.001) is None
    assert index.at_or_after(Fraction(1, 1000)) is None


def test_timestamp_formats_milliseconds_without_accumulating_float_error():
    assert parse_timestamp("1:12:03.000001") == Fraction(4323000001, 1000000)
    assert parse_timestamp("72:03.125") == Fraction(34585, 8)
    assert format_timestamp(Fraction(35999999, 10000)) == "01:00:00.000"
    with pytest.raises(MediaError):
        parse_timestamp("00:07:60")


def test_schema_two_migration_and_portable_media_paths(tmp_path):
    project_path = tmp_path / "portable.msub"
    project_path.write_text('{"schema_version":2,"translated_text":"Legacy","screenshot":null}', encoding="utf-8")
    assert load_project(project_path) == Project("Legacy")
    local_video = tmp_path / "Media Folder" / "a.mkv"
    absolute_ass = tmp_path.parent / "sign.ass"
    project = Project(
        "Legacy", video_path=portable_reference(str(local_video), project_path),
        ass_path=portable_reference(str(absolute_ass), project_path),
    )
    save_project(project_path, project)
    assert load_project(project_path) == project
    assert project.video_path == "Media Folder/a.mkv"
    assert resolve_reference(project.video_path, project_path) == local_video
    assert resolve_reference(project.ass_path, project_path) == absolute_ass


def test_missing_media_stays_in_project_and_relink_is_unsaved(qt_app, tmp_path):
    window = MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    path = tmp_path / "missing.msub"
    original = Project("Keep this text", video_path="missing.mkv", ass_path="missing.ass")
    save_project(path, original)
    window._set_project(load_project(path), path)
    media = window.editor.media
    assert (media.video_path, media.ass_path) == (tmp_path / "missing.mkv", tmp_path / "missing.ass")
    assert "Locate" in media.video_button.text() and "Locate" in media.ass_open.text()
    assert media.metadata.toPlainText().count("unavailable") == 2
    assert window.current_project.translated_text == "Keep this text"
    assert not window.has_unsaved_changes
    relink = tmp_path / "replacement.ass"
    relink.write_text("[Script Info]\nScriptType: v4.00+\n[Events]\n", encoding="utf-8")
    media.open_ass(relink)
    assert media.ass_path == relink
    assert window.has_unsaved_changes and window.windowTitle().endswith("*")
    assert load_project(path) == original
    assert window.save_project()
    assert load_project(path).ass_path == "replacement.ass"
    assert not window.has_unsaved_changes
    window.close()


def test_missing_backend_preserves_current_project(qt_app, monkeypatch, tmp_path):
    monkeypatch.delenv("MAJESTICSUB_LIBMPV", raising=False)
    monkeypatch.delenv("MAJESTICSUB_FFPROBE", raising=False)
    with pytest.raises(MediaError, match="Configure a local"):
        Dependencies.discover()
    with pytest.raises(MediaError, match="local file"):
        local_file(Path("https://example.invalid/video.mp4"), {".mp4"})
    video = tmp_path / "local.mp4"
    video.touch()
    window = MainWindow(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))
    window._set_project(Project("Text remains"), None)
    media = window.editor.media
    media.open_video(video)
    assert "Settings" in media.status.text()
    assert media.session is media.pending is None
    assert window.current_project == Project("Text remains")
    assert not window.has_unsaved_changes
    window.close()
