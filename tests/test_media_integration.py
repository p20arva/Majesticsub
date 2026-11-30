"""Real Windows libmpv, FFprobe, and independent FFmpeg/libass verification."""

import json
import os
import shutil
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QColor, QDropEvent, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QGraphicsRectItem

from majesticsub.media import Dependencies
from majesticsub.playback import Playback
from majesticsub.project import Project, load_project, save_project
from majesticsub.window import MainWindow

WIDTH, HEIGHT = 160, 90
COLORS = [(215, 15, 15), (15, 215, 15), (15, 15, 215), (200, 200, 15), (200, 15, 200), (15, 200, 200)]
DEMO_ASS = Path(__file__).resolve().parents[1] / "examples" / "media-preview.ass"


@pytest.fixture(scope="module")
def backend():
    if sys.platform != "win32" or not os.environ.get("MAJESTICSUB_LIBMPV"):
        pytest.skip("Real media tests need Windows and an explicitly configured MAJESTICSUB_LIBMPV DLL.")
    ffmpeg = os.environ.get("MAJESTICSUB_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("Synthetic media integration tests need FFmpeg.")
    return Dependencies.discover(), ffmpeg


def ffmpeg_run(ffmpeg, args, *, cwd, input_bytes=None):
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-filter_threads", "1", *args],
        cwd=cwd, input=input_bytes, capture_output=True, timeout=25,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    return result.stdout


def make_video(ffmpeg, directory, name, *, times, encoder="libx264", offset=0, embedded=False):
    path = directory / name
    cfr = times == list(range(0, len(times) * 100, 100))
    expression = "N*100"
    if not cfr:
        expression = str(times[-1])
        for index, stamp in reversed(list(enumerate(times[:-1]))):
            expression = f"if(eq(N,{index}),{stamp},{expression})"
    audio_codec = "libopus" if path.suffix == ".mkv" else "aac"
    duration = (times[-1] + 150) / 1000
    args = [
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
        "-framerate", "10" if cfr else "1000", "-i", "-",
        "-f", "lavfi", "-i", f"sine=frequency=330:sample_rate=48000:duration={duration:g}",
    ]
    if embedded:
        shutil.copyfile(DEMO_ASS, directory / "embedded.ass")
        (directory / "attachment.txt").write_text("Synthetic attachment", encoding="utf-8")
        args += ["-i", "embedded.ass"]
    args += [
        "-map", "0:v:0", "-map", "1:a:0",
    ]
    if not cfr:
        args += ["-vf", f"setpts='{expression}'", "-fps_mode", "passthrough", "-enc_time_base", "1/1000"]
    args += ["-c:v", encoder, "-pix_fmt", "yuv420p", "-threads", "2", "-c:a", audio_codec]
    if encoder == "libx265":
        args += ["-x265-params", "pools=1:frame-threads=1:log-level=error"]
    elif encoder == "libaom-av1":
        args += ["-cpu-used", "8", "-row-mt", "0"]
    if embedded:
        args += ["-map", "2:s:0", "-c:s", "ass", "-attach", "attachment.txt",
                 "-metadata:s:t:0", "mimetype=text/plain"]
    args += ["-output_ts_offset", str(offset), str(path)]
    raw = b"".join(bytes(COLORS[n % len(COLORS)]) * WIDTH * HEIGHT for n in range(len(times)))
    ffmpeg_run(ffmpeg, args, cwd=directory, input_bytes=raw)
    return path


def wait_for(app, predicate, details=lambda: "", *, timeout=7):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(.008)
    pytest.fail(f"Timed out waiting for media. {details()}")


def assert_frame_color(image, index):
    actual = image.pixelColor(1, 1)
    expected = COLORS[index % len(COLORS)]
    assert all(abs(value - known) <= 7 for value, known in zip(
        (actual.red(), actual.green(), actual.blue()), expected, strict=True,
    ))


@pytest.mark.parametrize(
    ("name", "times", "encoder", "offset", "codec", "audio"),
    [
        ("CFR sample.mp4", [0, 100, 200, 300, 400, 500, 600, 700], "libx264", 2.5, "h264", "aac"),
        ("VFR sample.mkv", [0, 60, 180, 280, 315, 460, 790, 950], "libx265", 0, "hevc", "opus"),
        ("VFR AV1.mkv", [0, 70, 150, 340, 490, 610, 850, 970], "libaom-av1", 0, "av1", "opus"),
    ],
)
def test_real_decoded_frames_and_audio(qt_app, tmp_path, backend, name, times, encoder, offset, codec, audio):
    deps, ffmpeg = backend
    encoders = subprocess.check_output([ffmpeg, "-hide_banner", "-encoders"], timeout=10).decode(errors="replace")
    if encoder not in encoders:
        pytest.skip(f"Installed FFmpeg does not provide the synthetic {encoder} encoder.")
    source = make_video(ffmpeg, tmp_path, name, times=times, encoder=encoder, offset=offset, embedded=name.startswith("VFR sample"))
    original = source.read_bytes()
    samples = []
    indexed_on_open = []
    player = Playback(deps, source, audio_output="null")
    player.frame.connect(lambda image, *_: samples.append(image))
    player.opened.connect(lambda: indexed_on_open.append(len(player.index.pts)))
    errors = []
    player.failed.connect(errors.append)
    player.start()
    try:
        wait_for(qt_app, lambda: errors or (player.ready and player.index.complete), lambda: str(errors))
        assert not errors
        assert indexed_on_open == [0]
        assert len(player.index.pts) == len(times)
        # Compare decoded frame spacing with authored times after the container's uniform timestamp shift.
        actual_ms = [(player.index.time(n) - player.index.time(0)) * 1000 for n in range(len(times))]
        assert actual_ms == times
        assert player.info.codec == codec and audio in player.info.audio[0]
        assert player.player.text("sid") == "no"
        if offset:
            assert player.info.start > 2
            assert player.raw_time > 2
        assert player.frame_number == 0
        assert_frame_color(samples[-1], 0)

        for frame in (1, 4, 3, len(times) - 1, 0):
            player.seek_frame(frame)
            wait_for(qt_app, lambda: not player.seeking)
            assert not player.seek_message and player.frame_number == frame
            assert_frame_color(samples[-1], frame)

        if offset:
            plain = {}
            for frame in (0, 1, 6):
                player.seek_frame(frame)
                wait_for(qt_app, lambda: not player.seeking)
                assert player.frame_number == frame
                plain[frame] = samples[-1]
            player.change_ass("open", DEMO_ASS)
            wait_for(qt_app, lambda: player.subtitle_id not in (None, "no"))
            for frame in (0, 1, 6):
                player.seek_frame(frame)
                wait_for(qt_app, lambda: not player.seeking)
                assert player.frame_number == frame
                assert bool(changed_bounds(plain[frame], samples[-1])) == (frame == 1)
            player.seek_frame(0)
            wait_for(qt_app, lambda: not player.seeking)

        assert player.player.text("current-ao") == "null"
        assert player.player.text("audio-codec-name") == audio
        player.set_audio(28, True)
        wait_for(qt_app, lambda: player.player.number("volume") == 28 and player.player.text("mute") == "yes")
        player.set_paused(False)
        wait_for(qt_app, lambda: player.frame_number is not None and player.frame_number >= 2)
        assert abs(player.player.number("avsync")) < .15
        player.set_paused(True)
        wait_for(qt_app, lambda: player.player.text("pause") == "yes")
    finally:
        player.close()
    assert player.player is None and player._process.state().name == "NotRunning"
    assert original == source.read_bytes()
    renamed = source.with_name("released" + source.suffix)
    source.rename(renamed)
    assert renamed.is_file()


def changed_bounds(before, after):
    points = []
    for y in range(HEIGHT):
        for x in range(WIDTH):
            old, new = before.pixelColor(x, y), after.pixelColor(x, y)
            if max(abs(old.red() - new.red()), abs(old.green() - new.green()), abs(old.blue() - new.blue())) > 28:
                points.append((x, y))
    if points:
        xs, ys = zip(*points)
        return min(xs), min(ys), max(xs), max(ys)
    return None


@pytest.mark.parametrize(("name", "video_shift", "first_start", "vfr"), [
    ("audio leads.mp4", 2, 5, False),
    ("all shifted.mp4", 0, 0, False),
    ("long gap.mkv", 0, 30.05, True),
])
def test_ass_uses_first_video_frame_as_origin(qt_app, qt_callback_guard, tmp_path, backend,
                                              name, video_shift, first_start, vfr):
    deps, ffmpeg = backend
    source = tmp_path / name
    length = int(first_start) + 4
    args = ["-f", "lavfi", "-i", f"color=s={WIDTH}x{HEIGHT}:r=10:d={length}",
            "-f", "lavfi", "-i", f"sine=duration={length+video_shift}",
            "-c:a", "libopus" if vfr else "aac"]
    if vfr:
        args += ["-vf", "setpts=N+floor(N/5)", "-fps_mode", "vfr"]
    elif video_shift:
        args += ["-vf", f"setpts=PTS+{video_shift}/TB", "-fps_mode", "passthrough"]
    else:
        args += ["-output_ts_offset", "2.5"]
    ffmpeg_run(ffmpeg, [*args, "-c:v", "libx264", "-threads", "2", str(source)], cwd=tmp_path)
    ass = tmp_path / "timing.ass"
    header = DEMO_ASS.read_text(encoding="utf-8").split("Dialogue:")[0]

    def stamp(seconds):
        return f"0:{int(seconds)//60:02}:{seconds%60:05.2f}"

    def event(start, end, text):
        return f"Dialogue: 0,{stamp(start)},{stamp(end)},Default,,0,0,0,,{text}\n"

    ass.write_text(header + event(first_start, first_start + .5, r"{\an7\pos(15,10)}FIRST")
                   + event(first_start + .2, first_start + .7, r"{\an7\move(15,40,45,40)}OVERLAP")
                   + event(first_start + 1.1, first_start + 1.5, "SECOND"), encoding="utf-8")
    frames = []
    results = []
    player = Playback(deps, source, audio_output="null")
    player.frame.connect(lambda image, *_: frames.append(image))
    player.ass_finished.connect(lambda ok, message: results.append((ok, message)))
    player.start()
    try:
        wait_for(qt_app, lambda: player.ready and player.index.complete)
        origin = player.index.time(0)
        if video_shift:
            assert origin - player.info.start >= video_shift
        if vfr:
            assert player.info.start < 0 and origin == 0  # Opus pre-roll precedes the first video frame.
        relative = [player.index.time(i) - origin for i in range(len(player.index.pts))]
        selected = {0}
        for point in (first_start - max(video_shift, .2), first_start - .1, first_start, first_start + .2, first_start + .5,
                      first_start + .8, first_start + 1.1, first_start + 1.6):
            if point >= 0:
                selected.add(next(i for i, time in enumerate(relative) if time >= Fraction(str(round(point, 2)))))
        selected = sorted(selected)
        select = "+".join(f"eq(n\\,{frame})" for frame in selected)
        references = []
        for filters in (f"select={select}", f"setpts=PTS-STARTPTS,ass=timing.ass,select={select}"):
            raw = ffmpeg_run(ffmpeg, ["-i", str(source), "-vf", filters, "-fps_mode", "passthrough",
                                     "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-threads", "1",
                                     "-f", "rawvideo", "-"], cwd=tmp_path)
            size = WIDTH * HEIGHT * 3
            assert len(raw) == len(selected) * size
            references.append([QImage(raw[i:i+size], WIDTH, HEIGHT, WIDTH * 3,
                                       QImage.Format.Format_RGB888).copy() for i in range(0, len(raw), size)])
        expected = {n: changed_bounds(a, b) for n, a, b in zip(selected, *references, strict=True)}
        assert any(expected.values()) and None in expected.values()
        player.seek_frame(selected[-1])
        wait_for(qt_app, lambda: not player.seeking)
        player.change_ass("open", ass)
        wait_for(qt_app, lambda: results)
        assert results[-1] == (True, "")
        for frame, baseline in zip(selected, references[0], strict=True):
            player.seek_frame(frame)
            wait_for(qt_app, lambda: not player.seeking)
            assert player.frame_number == frame
            rendered = changed_bounds(baseline, frames[-1])
            assert bool(rendered) == bool(expected[frame]), (frame, relative[frame], rendered, expected[frame])
            if rendered:
                assert all(abs(a - b) <= 2 for a, b in zip(rendered, expected[frame], strict=True))
        if first_start:
            start = next(n for n in selected if expected[n])
            before = start - 1
            player.seek_frame(before)
            wait_for(qt_app, lambda: not player.seeking)
            assert player.frame_number == before
            assert changed_bounds(references[0][0], frames[-1]) is None
            played = {}

            def record(image, *_):
                if player.frame_number is not None:
                    played[player.frame_number] = image

            player.frame.connect(record)
            player.set_paused(False)
            wait_for(qt_app, lambda: start in played)
            player.set_paused(True)
            wait_for(qt_app, lambda: player.player.text("pause") == "yes")
            assert changed_bounds(references[0][0], played[start])
            player.frame.disconnect(record)
        player.seek_frame(0)
        wait_for(qt_app, lambda: not player.seeking)
        player.change_ass("reload")
        wait_for(qt_app, lambda: len(results) == 2)
        assert results[-1] == (True, "")
        player.change_ass("unload")
        wait_for(qt_app, lambda: len(results) == 3)
        assert results[-1] == (True, "")
        player.change_ass("open", ass)
        wait_for(qt_app, lambda: len(results) == 4)
        assert results[-1] == (True, "")
    finally:
        player.close()


def test_real_ass_boundaries_reload_and_independent_libass(qt_app, tmp_path, backend):
    deps, ffmpeg = backend
    filters = subprocess.check_output([ffmpeg, "-hide_banner", "-filters"], timeout=10).decode(errors="replace")
    if "ass               V->V" not in filters:
        pytest.skip("Installed FFmpeg has no ASS/libass reference filter.")
    source = make_video(ffmpeg, tmp_path, "ASS reference.mp4", times=list(range(0, 6000, 100)))
    ass = tmp_path / "external.ass"
    shutil.copyfile(DEMO_ASS, ass)
    player = Playback(deps, source, audio_output="null")
    images = []
    results = []
    player.frame.connect(lambda image, *_: images.append(image))
    player.ass_finished.connect(lambda success, message: results.append((success, message)))
    player.start()

    def seek(frame):
        player.seek_frame(frame)
        wait_for(qt_app, lambda: not player.seeking)
        assert player.frame_number == frame and not player.seek_message
        return images[-1]

    try:
        wait_for(qt_app, lambda: player.ready and player.index.complete)
        plain = {index: seek(index) for index in (0, 1, 2, 6, 12, 27, 39, 50)}
        seek(2)
        player.change_ass("open", ass)
        wait_for(qt_app, lambda: results and changed_bounds(plain[2], images[-1]))
        assert results[-1] == (True, "")
        assert "libass" in player.renderer_version
        live_bounds = changed_bounds(plain[2], images[-1])
        reference = []
        for filters in ("select=eq(n\\,2)", "ass=external.ass,select=eq(n\\,2)"):
            pixels = ffmpeg_run(
                ffmpeg, ["-i", str(source), "-vf", filters, "-frames:v", "1",
                         "-pix_fmt", "rgb24", "-c:v", "rawvideo", "-threads", "1", "-f", "rawvideo", "-"],
                cwd=tmp_path,
            )
            reference.append(QImage(pixels, WIDTH, HEIGHT, WIDTH * 3, QImage.Format.Format_RGB888).copy())
        expected = changed_bounds(*reference)
        assert expected and live_bounds
        assert all(abs(a - b) <= 1 for a, b in zip(expected, live_bounds, strict=True))

        for index in (0, 1, 2, 6, 2):
            bounds = changed_bounds(plain[index], seek(index))
            assert bool(bounds) == (index in (1, 2))
        seek(0)
        player.set_paused(False)
        wait_for(qt_app, lambda: player.frame_number in (1, 2))
        assert changed_bounds(plain[player.frame_number], images[-1])
        player.set_paused(True)
        wait_for(qt_app, lambda: player.player.text("pause") == "yes")
        for index in (12, 27, 39, 50):
            assert changed_bounds(plain[index], seek(index))
        wait_for(qt_app, lambda: "Majesticsub Missing Test Face" in player.player.font_selection)
        seek(2)
        player.hide_ass(True)
        wait_for(qt_app, lambda: changed_bounds(plain[2], images[-1]) is None)
        player.hide_ass(False)
        wait_for(qt_app, lambda: bool(changed_bounds(plain[2], images[-1])))
        old_color = images[-1].pixelColor(18, 12)
        ass.write_text(ass.read_text(encoding="utf-8").replace("&H10D8FF&", "&HFF50A0&"), encoding="utf-8")
        player.change_ass("reload")
        wait_for(qt_app, lambda: len(results) == 2 and images[-1].pixelColor(18, 12) != old_color)
        assert results[-1] == (True, "")
        player.change_ass("unload")
        wait_for(qt_app, lambda: len(results) == 3 and changed_bounds(plain[2], images[-1]) is None)
        assert results[-1] == (True, "")
    finally:
        player.close()


def test_real_project_relink_stale_load_and_overlay_click(qt_app, qt_callback_guard, tmp_path, backend):
    deps, ffmpeg = backend
    source = make_video(ffmpeg, tmp_path, "relink movie.mp4", times=list(range(0, 800, 100)))
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("media/libmpv", str(deps.libmpv))
    settings.setValue("media/ffprobe", str(deps.ffprobe))
    window = MainWindow(settings)
    window.show()
    media = window.editor.media
    try:
        path = tmp_path / "project.msub"
        save_project(path, Project("Keep me", video_path="missing.mp4", ass_path=str(DEMO_ASS)))
        window._set_project(load_project(path), path)
        assert not window.has_unsaved_changes
        assert "Locate Video" in media.video_button.text()
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(source))])
        drop = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime,
                          Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        media.canvas.dropEvent(drop)
        assert drop.isAccepted()
        obsolete = media.pending
        media.open_video(source)
        assert obsolete._disposed and obsolete._process.state().name == "NotRunning"
        obsolete.failed.emit("stale load")
        wait_for(qt_app, lambda: media.session and media.session.index.complete, media.status.text)
        assert "stale load" not in media.status.text()
        assert media.video_path == source and window.has_unsaved_changes
        assert load_project(path).video_path == "missing.mp4"
        assert window.save_project()
        assert load_project(path).video_path == source.name

        invalid = tmp_path / "broken.mp4"
        invalid.write_bytes(b"not a container")
        playing = media.session
        media.open_video(invalid)
        wait_for(qt_app, lambda: media.pending is None, media.status.text)
        assert media.session is playing and media.video_path == source
        assert "could not open" in media.status.text()

        wait_for(qt_app, lambda: playing.subtitle_id not in (None, "no"))
        media._step("last")
        wait_for(qt_app, lambda: not playing.seeking)
        assert playing.frame_number == 7
        assert_frame_color(media.canvas.image.pixmap().toImage(), 7)
        media._step(-1)
        wait_for(qt_app, lambda: not playing.seeking)
        assert playing.frame_number == 6
        assert_frame_color(media.canvas.image.pixmap().toImage(), 6)
        media._step("first")
        wait_for(qt_app, lambda: not playing.seeking)
        assert playing.frame_number == 0
        media._step(1)
        wait_for(qt_app, lambda: not playing.seeking)
        assert playing.frame_number == 1

        clicked = []

        class Overlay(QGraphicsRectItem):
            def mousePressEvent(self, event):
                clicked.append(event.scenePos())
                event.accept()

        overlay = Overlay(55, 35, 50, 20)
        overlay.setBrush(QColor("cyan"))
        overlay.setZValue(10)
        canvas = media.canvas
        canvas.scene().addItem(overlay)
        for width, height in ((1100, 720), (1320, 820)):
            window.resize(width, height)
            qt_app.processEvents()
            target = canvas.mapFromScene(QPointF(18, 12))
            viewport_image = canvas.viewport().grab().toImage()
            ratio = canvas.viewport().devicePixelRatioF()
            color = viewport_image.pixelColor(round(target.x() * ratio), round(target.y() * ratio))
            assert color.red() > 190 and color.green() > 150 and color.blue() < 90
        for zoom in (None, 1.0, 1.5):
            canvas.set_zoom(zoom)
            qt_app.processEvents()
            point = canvas.mapFromScene(QPointF(80, 45))
            mapped = canvas.video_point(point)
            assert mapped is not None and abs(mapped.x() - 80) < 2
            QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        assert len(clicked) == 3

        media.mute.setChecked(True)
        media.volume.setValue(25)
        rendered = []

        def resize_during_playback(image, *_):
            if not playing.paused and playing.frame_number is not None:
                rendered.append((playing.frame_number, image.pixelColor(18, 12)))
                update = len(rendered)
                if update <= 4:
                    window.resize(1030 + update * 43, 665 + update * 30)
                    canvas.set_zoom((None, .5, 1.0, 1.5)[update - 1])

        playing.frame.connect(resize_during_playback)
        playing.set_paused(False)
        wait_for(qt_app, lambda: len({number for number, _ in rendered}) >= 4)
        playing.set_paused(True)
        wait_for(qt_app, lambda: playing.player.text("pause") == "yes")
        assert any(
            number in (2, 4, 5) and color.red() > 190 and color.green() > 150 and color.blue() < 90
            for number, color in rendered
        ), "The ASS rectangle should be rendered on a playing frame during resize"
        assert not window.has_unsaved_changes
    finally:
        media.shutdown()
        # The relinked project has already been saved above.
        window.close()


def test_real_project_frame_index_reuse_relink_and_invalidation(
    qt_app, qt_callback_guard, tmp_path, backend, monkeypatch,
):
    deps, ffmpeg = backend
    source = make_video(ffmpeg, tmp_path, "episode.mp4", times=list(range(0, 800, 100)))
    other = make_video(ffmpeg, tmp_path, "other.mp4", times=list(range(0, 500, 100)))
    path, copy = tmp_path / "episode.msub", tmp_path / "Save As.msub"
    save_project(path, Project("Keep me", video_path=source.name, ass_path=str(DEMO_ASS)))
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("media/libmpv", str(deps.libmpv))
    settings.setValue("media/ffprobe", str(deps.ffprobe))
    window = MainWindow(settings)
    media = window.editor.media
    decoded = []
    decode = Playback._start_decoding
    pending_first_save = []

    def count_decoding(session):
        decoded.append(session.path)
        decode(session)

    monkeypatch.setattr(Playback, "_start_decoding", count_decoding)

    def ready():
        wait_for(qt_app, lambda: media.session and media.session.cached_index, media.status.text)
        return media.session

    try:
        window._set_project(load_project(path), path)
        first = media.pending
        first.opened.connect(lambda: pending_first_save.append(window.save_project()))
        first = ready()
        original = first.cached_index
        assert pending_first_save == [True] and load_project(path).frame_index is None
        assert decoded == [source]
        assert "next Save" in media.status.text() and not window.has_unsaved_changes
        assert window.save_project()
        assert load_project(path).frame_index == original
        assert window._save_to(copy)
        assert load_project(copy).frame_index == original

        window._set_project(load_project(copy), copy)
        restored = ready()
        assert restored.index_reused and decoded == [source]
        assert tuple(restored.index.pts) == original.pts
        wait_for(qt_app, lambda: restored.subtitle_id not in (None, "no"))
        restored.seek_frame(1)
        wait_for(qt_app, lambda: not restored.seeking)
        assert restored.frame_number == 1
        assert media.canvas.image.pixmap().toImage().pixelColor(18, 12).red() > 190

        window._set_project(Project(), None)
        renamed = source.with_name("relocated.mp4")
        source.rename(renamed)
        window._set_project(load_project(copy), copy)
        assert media.session is None and media.pending is None
        assert window.save_project() and load_project(copy).frame_index == original
        media.open_video(renamed)
        assert ready().index_reused and decoded == [source]
        assert window.save_project() and load_project(copy).video_path == renamed.name

        window._set_project(Project(), None)
        # Replace the file at the same path. The project still carries the old fingerprint.
        shutil.copyfile(other, renamed)
        window._set_project(load_project(copy), copy)
        rebuilt = ready()
        assert not rebuilt.index_reused and decoded == [source, renamed]
        assert rebuilt.cached_index.video_sha256 != original.video_sha256
        assert len(rebuilt.index.pts) == 5 and window.save_project()

        data = json.loads(copy.read_bytes())
        data["frame_index"]["pts"] = "corrupt"
        copy.write_text(json.dumps(data), encoding="utf-8")
        window._set_project(load_project(copy), copy)
        assert not ready().index_reused and decoded == [source, renamed, renamed]
        assert window.current_project.translated_text == "Keep me"
    finally:
        media.shutdown()
        window._set_project(Project(), None)
        window.close()


def test_keyboard_shortcuts_and_zoom_order(qt_app, qt_callback_guard, tmp_path, backend, monkeypatch):
    deps, ffmpeg = backend
    source = make_video(ffmpeg, tmp_path, "keyboard.mp4", times=list(range(0, 2200, 100)))
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("media/libmpv", str(deps.libmpv))
    settings.setValue("media/ffprobe", str(deps.ffprobe))
    window = MainWindow(settings)
    window.show()
    window.activateWindow()
    media = window.editor.media
    media.mute.setChecked(True)
    original_step = media._step
    requested = []

    def step(direction):
        requested.append((direction, media.session.frame_number))
        return original_step(direction)

    monkeypatch.setattr(media, "_step", step)

    def focus(widget):
        widget.setFocus()
        wait_for(qt_app, lambda: QApplication.focusWidget() is widget)

    def press(widget, key, frame):
        QTest.keyClick(widget, key)
        wait_for(qt_app, lambda: session.frame_number == frame and not session.seeking,
                 lambda: str((session.frame_number, session.raw_time, session._seek,
                              media._queued_time, media._steps, media.status.text(), requested)))

    try:
        zoom = media.findChild(QComboBox)
        assert [zoom.itemText(i) for i in range(zoom.count())] == [
            "Fit to window", "50%", "Actual size (100%)", "150%", "200%",
        ]
        assert [zoom.itemData(i) for i in range(zoom.count())] == [None, .5, 1., 1.5, 2.]
        media.open_video(source)
        wait_for(qt_app, lambda: media.session and media.session.index.complete)
        session = media.session
        focus(media.play_button)
        press(media.play_button, Qt.Key.Key_BracketRight, 1)
        focus(media.timeline_slider)
        press(media.timeline_slider, Qt.Key.Key_Right, 2)
        press(media.timeline_slider, Qt.Key.Key_Left, 1)
        press(media.timeline_slider, Qt.Key.Key_BracketLeft, 0)
        press(media.timeline_slider, Qt.Key.Key_End, 21)
        press(media.timeline_slider, Qt.Key.Key_Home, 0)
        for _ in range(4):
            QTest.keyClick(media.timeline_slider, Qt.Key.Key_BracketRight)
        wait_for(qt_app, lambda: session.frame_number == 4 and not session.seeking and not media._steps,
                 lambda: str((session.frame_number, media._steps, media.status.text(), requested)))
        focus(media.time_input)
        media.time_input.setText("123")
        QTest.keyClick(media.time_input, Qt.Key.Key_Left)
        QTest.keyClick(media.time_input, Qt.Key.Key_BracketLeft)
        assert media.time_input.text() == "12[3" and session.frame_number == 4
        focus(media.volume)
        media.volume.setValue(25)
        QTest.keyClick(media.volume, Qt.Key.Key_Left)
        assert media.volume.value() == 24 and session.frame_number == 4
        focus(media.play_button)
        QTest.keyClick(media.play_button, Qt.Key.Key_Space)
        wait_for(qt_app, lambda: not session.paused and session.player.text("pause") == "no")
        QTest.keyClick(media.play_button, Qt.Key.Key_Space)
        wait_for(qt_app, lambda: session.paused and session.player.text("pause") == "yes")
        previous = session.frame_number
        dialog = QDialog(window)
        dialog.setModal(True)
        dialog.show()
        wait_for(qt_app, lambda: QApplication.activeModalWidget() is dialog)
        QTest.keyClick(dialog, Qt.Key.Key_End)
        dialog.close()
        window.tabs.setCurrentWidget(window.font_finder)
        window.activateWindow()
        wait_for(qt_app, lambda: QApplication.activeWindow() is window)
        text = window.font_finder.translated_text
        focus(text)
        QTest.keyClick(text, Qt.Key.Key_BracketRight)
        assert text.toPlainText() == "]" and session.frame_number == previous
    finally:
        media.shutdown()
        window._set_project(Project(), None)
        window.close()
