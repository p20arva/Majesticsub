"""Own one libmpv player and its cancellable FFprobe jobs."""

import json
import os
import time
from concurrent.futures import Future
from fractions import Fraction
from pathlib import Path
from threading import Event, Thread

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtGui import QImage

from .frame_cache import CachedFrameIndex, file_stamp, fingerprint
from .media import METADATA_FIELDS, PROBE_INPUT, Dependencies, FrameIndex, parse_metadata
from .mpv import Mpv, MpvError


class Playback(QObject):
    opened = Signal()
    frame = Signal(QImage, int, int)
    changed = Signal()
    failed = Signal(str)
    ass_finished = Signal(bool, str)

    def __init__(self, dependencies: Dependencies, path: Path, parent=None, *, audio_output=None):
        super().__init__(parent)
        self.path = path
        self.dependencies = dependencies
        self.audio_output = audio_output
        self.player = None
        self.info = None
        self.index = FrameIndex(None)
        self.candidate_index = None
        self.cached_index = None
        self.index_reused = False
        self._stamp = None
        self._hash = None
        self._hash_result: Future[str | None] | None = None
        self._cancel_hash = Event()
        self._first_raw = None
        self.raw_time = None
        self._clock = None
        self.paused = True
        self.ready = False
        self.backend_version = ""
        self.decoder_version = ""
        self.renderer_version = ""
        self.subtitle_id = None
        self.seek_message = ""
        self.seek_ms = None
        self.first_frame_ms = None
        self._started = 0.0
        self._index_started = 0.0
        self._index_finished = None
        self._index_notice_at = 0.0
        self._index_note = ""
        self._loaded = False
        self._disposed = False
        self._display_size = None
        self._seek = None
        self._ass_operation = None
        self._next_reply = 0
        self._phase = "metadata"
        self._output = bytearray()
        self._errors = bytearray()
        self._process = QProcess(self)
        self._process.setProgram(str(dependencies.ffprobe))
        self._process.setWorkingDirectory(str(dependencies.ffprobe.parent))
        self._process.readyReadStandardOutput.connect(self._read_output)
        self._process.readyReadStandardError.connect(self._read_errors)
        self._process.finished.connect(self._probe_finished)
        self._process.errorOccurred.connect(self._process_error)
        self._timer = QTimer(self, interval=12)
        self._timer.timeout.connect(self._poll)

    def start(self) -> None:
        self._started = time.monotonic()
        try:
            self._stamp = file_stamp(self.path.stat())
        except OSError as error:
            self.failed.emit(f"Could not inspect the video. {error}")
            return
        self._process.setArguments([
            *PROBE_INPUT, "-probesize", "8388608", "-analyzeduration", "5000000",
            "-show_entries", f"{METADATA_FIELDS}:program_version=version",
            "-of", "json", "-i", str(self.path),
        ])
        self._timer.start()
        self._process.start()

    def _process_error(self, error) -> None:
        if not self._disposed and error == QProcess.ProcessError.FailedToStart:
            self._probe_failed(f"Could not start FFprobe. {self._process.errorString()}")

    def _probe_failed(self, message: str) -> None:
        if self._phase == "index":
            self.index.problem = message
            self._index_finished = time.monotonic()
            self.changed.emit()
        else:
            self.failed.emit(message)

    def _read_errors(self) -> None:
        data = bytes(self._process.readAllStandardError())
        self._errors.extend(data[: max(0, 4096 - len(self._errors))])

    def _read_output(self) -> None:
        data = bytes(self._process.readAllStandardOutput())
        if self._disposed:
            return
        if self._phase == "metadata":
            if len(self._output) + len(data) > 256 * 1024:
                self._output.clear()
                self._process.kill()
                self._probe_failed("FFprobe returned too much stream metadata.")
            else:
                self._output.extend(data)
            return
        lines = (bytes(self._output) + data).split(b"\n")
        self._output = bytearray(lines.pop())
        for line in lines:
            self.index.append(line.rstrip(b"\r"))
            if self.index.problem:
                self._process.kill()
                break
        if len(self._output) > 64 * 1024:
            self.index.problem = "FFprobe returned an oversized frame record."
            self._process.kill()
    def _probe_finished(self, exit_code, _) -> None:
        if self._disposed:
            return
        self._read_output()
        self._read_errors()
        if self._disposed:
            return
        if self._phase == "index":
            if self._output:
                self.index.append(bytes(self._output).rstrip(b"\r"))
                self._output.clear()
            if not self.index.problem and (exit_code or self._errors or not self.index.pts):
                details = self._errors.decode("utf-8", errors="replace").strip()
                self.index.problem = f"FFprobe could not build a complete presentation timestamp index. {details[:300]}".strip()
            if not self._same_file():
                self.index.problem = "The video changed during indexing. Reopen it to rebuild the index."
            if not self.index.problem:
                self.index.complete = True
                self._capture_index()
            self._index_finished = time.monotonic()
            self.changed.emit()
            return
        if exit_code:
            details = self._errors.decode("utf-8", errors="replace").strip()
            self.failed.emit(f"FFprobe could not open this video. {details[:300]}")
            return
        try:
            self.info = parse_metadata(json.loads(self._output))
            self.index = FrameIndex(self.info.time_base)
            self.player = Mpv(self.dependencies.libmpv, audio_output=self.audio_output)
            self.backend_version = self.player.text("mpv-version") or "libmpv 2"
            self.decoder_version = self.player.text("ffmpeg-version") or "unknown"
            self.player.command("loadfile", str(self.path), "replace", reply=0)
        except (ValueError, TypeError, KeyError, MpvError) as error:
            self.failed.emit(f"Could not prepare video. {error}")

    def _start_index(self) -> None:
        # The FFprobe stream must match the video track actually selected by libmpv.
        active_stream = self.player.number("current-tracks/video/ff-index")
        if active_stream != self.info.video_index:
            self.index.problem = "The active video track differs from the indexed FFprobe track."
        if self.index.problem:
            return
        self._index_started = time.monotonic()
        self._phase = "verify"
        self._hash_result = result = Future()
        path, stamp, cancelled = self.path, self._stamp, self._cancel_hash

        def hash_video():
            try:
                result.set_result(fingerprint(path, stamp, cancelled))
            except OSError:
                result.set_result(None)

        Thread(target=hash_video, name="Majesticsub video fingerprint", daemon=True).start()
        if self.candidate_index is None:
            self._start_decoding()

    def _start_decoding(self) -> None:
        self._phase = "index"
        self._output.clear()
        self._errors.clear()
        threads = min(4, max(2, (os.cpu_count() or 2) // 2))
        self._process.setArguments([
            *PROBE_INPUT, "-threads", str(threads), "-select_streams", str(self.info.video_index),
            "-show_entries", "frame=pts", "-of", "compact=p=1:nk=0", "-i", str(self.path),
        ])
        self._process.start()

    def _same_file(self) -> bool:
        try:
            return file_stamp(self.path.stat()) == self._stamp
        except OSError:
            return False

    def _finish_hash(self, now: float) -> None:
        self._hash = self._hash_result.result()
        self._hash_result = None
        candidate, self.candidate_index = self.candidate_index, None
        if candidate is not None:
            restored = candidate.restore(self.info, self._hash, self._first_raw) if self._hash and self._same_file() else None
            if restored is not None:
                self.index = restored
                self.cached_index = candidate
                self.index_reused = True
                self._index_finished = now
            else:
                self._index_note = "Saved index did not match. "
                self._start_decoding()
        else:
            self._capture_index()
        self.changed.emit()

    def _capture_index(self) -> None:
        if self.index.complete and self._hash and self._same_file():
            self.cached_index = CachedFrameIndex(
                self._hash, self.info.video_index, self.index.time_base, self.info.start, tuple(self.index.pts)
            )

    @property
    def index_for_save(self) -> CachedFrameIndex | None:
        return self.cached_index if self.cached_index and self._same_file() else None

    def index_status(self, persisted) -> str:
        elapsed = (self._index_finished or time.monotonic()) - self._index_started if self._index_started else 0
        count = f"{len(self.index.pts):,} frames · {elapsed:.1f} s"
        if self.index.problem:
            return f"Index unavailable · {count} · {self.index.problem}"
        if self.index_reused:
            if self.cached_index is persisted:
                return f"Reused saved index · {count}"
            return f"Reused frame index · {count} · included on next Save"
        if self.index.complete:
            if self.cached_index:
                state = "saved" if self.cached_index is persisted else "included on next Save"
            else:
                state = "verifying media" if self._hash_result else "media validation failed"
            return f"Index complete · {count} · {state}"
        if self._phase == "verify":
            return f"Verifying saved index · {elapsed:.1f} s"
        return f"{self._index_note}Indexing · {count}"

    @property
    def frame_number(self) -> int | None:
        return self.index.match(self.raw_time)

    @property
    def duration(self) -> Fraction | None:
        return self.info.duration if self.info else None

    @property
    def position(self) -> Fraction:
        raw = self._clock if not self.paused and self._clock is not None else self.raw_time
        if raw is None or self.info is None:
            return Fraction(0)
        return max(Fraction(0), Fraction(raw) - self.info.start)

    @property
    def seeking(self) -> bool:
        return self._seek is not None

    @property
    def ass_loading(self) -> bool:
        return self._ass_operation is not None

    def _reply(self) -> int:
        self._next_reply += 1
        return self._next_reply

    def _poll(self) -> None:
        if self._disposed:
            return
        now = time.monotonic()
        if not self.ready and now - self._started > 20:
            self.failed.emit("Timed out waiting for the first video frame.")
            return
        if self._hash_result is not None and self._hash_result.done():
            self._finish_hash(now)
        if self._hash_result is not None and now - self._index_started > 900:
            self._cancel_hash.set()
            self._hash_result = None
            if self._phase == "verify":
                self.index.problem = "Media verification reached its 15-minute processing limit."
                self._index_finished = now
            self.changed.emit()
        if self._phase == "index" and self._index_finished is None and now - self._index_started > 900:
            self.index.problem = "The frame index reached its 15-minute processing limit."
            self._process.kill()
            self._index_finished = now
        if self._index_started and self._index_finished is None and now >= self._index_notice_at:
            self._index_notice_at = now + .25
            self.changed.emit()
        if self.player is None:
            return
        repaint = False
        try:
            for event, reply, reason, error in self.player.events():
                if event == Mpv.FILE_LOADED:
                    self._loaded = True
                elif event == Mpv.VIDEO_RECONFIG:
                    self._display_size = None
                elif event == Mpv.END_FILE and reason == Mpv.END_ERROR:
                    self.failed.emit(f"libmpv could not play this video. {self.player.last_error or self.player.error(error)}")
                    return
                elif event == Mpv.COMMAND_REPLY:
                    if error < 0 and reply == 0:
                        self.failed.emit(self.player.error(error))
                        return
                    self._command_reply(reply, error)
                    if self._disposed:
                        return
            version_changed = self.renderer_version != self.player.renderer_version
            self.renderer_version = self.player.renderer_version
            if self._loaded and self.player.has_frame():
                repaint = self._render_frame()
                if self._disposed:
                    return
            if self._seek is not None:
                self._settle_seek(now, repaint)
            if self.ready and (repaint or not self.paused or version_changed):
                self.paused = self.player.text("pause") == "yes"
                if not self.paused:
                    self._clock = self.player.number("time-pos")
                self.changed.emit()
        except (ValueError, MpvError) as error:
            self.failed.emit(str(error))

    def _render_frame(self) -> bool:
        if self._display_size is None:
            width = self.player.number("video-params/dw")
            height = self.player.number("video-params/dh")
            if not width or not height:
                return False
            if self.player.number("video-params/rotate") in (90, 270):
                width, height = height, width
            self._display_size = int(width), int(height)
        width, height = self._display_size
        # ponytail: one bounded software preview surface. A GPU render path can raise this ceiling.
        factor = min(1, 1920 / width, 1080 / height)
        render_width, render_height = max(1, round(width * factor)), max(1, round(height * factor))
        bits, stride = self.player.render(render_width, render_height)
        image = QImage(bits, render_width, render_height, stride, QImage.Format.Format_RGB32).copy()
        self.raw_time = self.player.number("time-pos")
        self.frame.emit(image, width, height)
        if not self.ready:
            self._first_raw = self.raw_time
            # With source PTS enabled, translate ASS time zero to the first displayed video frame.
            # The container can start earlier, for example when audio leads video.
            if self.raw_time is not None:
                self.player.command("set", "sub-delay", f"{self.raw_time:.9f}")
            self.ready = True
            self.first_frame_ms = (time.monotonic() - self._started) * 1000
            self._start_index()
            self.opened.emit()
        return True

    def _settle_seek(self, now: float, repaint: bool) -> None:
        reply, started, expected = self._seek
        matched = expected is None or self.frame_number == expected
        if repaint and matched and self.player.text("seeking") == "no":
            self.seek_ms = (now - started) * 1000
            self.seek_message = "" if expected is not None or self.frame_number is not None else (
                "Timestamp seek complete. Frame identity is unavailable."
            )
        elif now - started >= 4:
            self.seek_message = "The player did not confirm the selected frame or timestamp."
        else:
            return
        self._seek = None
        self.changed.emit()

    def _command_reply(self, reply: int, error: int) -> None:
        if self._seek and self._seek[0] == reply and error < 0:
            self._seek = None
            self.seek_message = f"Could not seek. {self.player.error(error)}"
            self.changed.emit()
        if self._ass_operation and self._ass_operation[0] == reply:
            _, action = self._ass_operation
            self._ass_operation = None
            if error < 0:
                self.ass_finished.emit(False, f"Could not {action} ASS. {self.player.error(error)}")
            else:
                previous = self.subtitle_id
                self.subtitle_id = self.player.text("sid")
                if action == "open" and previous not in (None, "no", self.subtitle_id):
                    self.player.command("sub-remove", previous, reply=self._reply())
                loaded = action == "unload" or self.subtitle_id not in (None, "no")
                self.ass_finished.emit(loaded, "" if loaded else "libmpv selected no external ASS track.")

    def _set(self, name: str, value: str) -> None:
        self.player.command("set", name, value, reply=self._reply())

    def set_paused(self, paused: bool) -> None:
        if not paused and self.player.text("eof-reached") == "yes":
            self.seek_time(Fraction(0))
        self._set("pause", "yes" if paused else "no")
        self.paused = paused
        self.changed.emit()

    def set_audio(self, volume: int, muted: bool) -> None:
        self._set("volume", str(volume))
        self._set("mute", "yes" if muted else "no")

    def seek_time(self, relative: Fraction) -> None:
        relative = max(Fraction(0), relative)
        if self.duration:
            relative = min(relative, self.duration)
        raw = self.info.start + relative
        frame = self.index.at_or_after(raw)
        if frame is not None:
            self.seek_frame(frame)
        else:
            self._seek_to(raw, None)

    def seek_frame(self, frame: int) -> None:
        if not self.index.problem and 0 <= frame < len(self.index.pts):
            self._seek_to(self.index.time(frame), frame)

    def _seek_to(self, raw: Fraction, expected: int | None) -> None:
        if self._seek is not None or not self.ready:
            return
        if expected is not None and expected == self.frame_number:
            self.seek_message = ""
            return
        reply = self._reply()
        self._seek = (reply, time.monotonic(), expected)
        self.seek_message = ""
        mode = "absolute+exact"
        if raw < 0 and self.raw_time is not None:
            raw -= Fraction(self.raw_time)
            mode = "relative+exact"
        try:
            self.player.command("seek", f"{float(raw):.9f}", mode, reply=reply)
        except MpvError:
            self._seek = None
            raise
        self.changed.emit()

    def change_ass(self, action: str, path: Path | None = None) -> None:
        if self._ass_operation is not None:
            return
        reply = self._reply()
        if action == "open":
            self.player.command("sub-add", str(path), "select", reply=reply)
        elif self.subtitle_id not in (None, "no"):
            self.player.command("sub-reload" if action == "reload" else "sub-remove", self.subtitle_id, reply=reply)
        else:
            self.ass_finished.emit(action == "unload", "There is no selected external ASS track.")
            return
        self._ass_operation = (reply, action)
        self.changed.emit()

    def hide_ass(self, hidden: bool) -> None:
        self._set("sub-visibility", "no" if hidden else "yes")

    def close(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._cancel_hash.set()
        self._timer.stop()
        if self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
            self._process.waitForFinished(1000)
        if self.player is not None:
            self.player.close()
            self.player = None
