"""Qt scene compositing and controls for local video and ASS preview."""

from collections import deque
from fractions import Fraction
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPixmap, QTransform
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QComboBox, QFileDialog, QGraphicsScene, QGraphicsView,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton, QSlider, QStackedLayout,
    QTextEdit, QToolButton, QVBoxLayout, QWidget,
)

from .media import (
    Dependencies, MediaError, VIDEO_SUFFIXES, format_timestamp, local_ass, local_file, parse_timestamp,
)
from .mpv import MpvError
from .playback import Playback

TIMELINE_MAX = 1_000_000


class VideoCanvas(QGraphicsView):
    video_dropped = Signal(object)

    def __init__(self):
        self.zoom = None
        self._video_rect = QRectF()
        self._zoom_update = None
        super().__init__()
        self._zoom_update = QTimer(self, singleShot=True, interval=0)
        self._zoom_update.timeout.connect(self._apply_zoom)
        self._configure_scrollbars()
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QColor("#10151e"))
        self.setAccessibleName("Video preview")
        self.setMinimumHeight(190)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)
        self.image = self.scene().addPixmap(QPixmap())
        self.image.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.image.setTransformationMode(Qt.TransformationMode.SmoothTransformation)

    def set_frame(self, image, width: int, height: int) -> None:
        self.image.setPixmap(QPixmap.fromImage(image))
        self.image.setTransform(QTransform.fromScale(width / image.width(), height / image.height()))
        bounds = QRectF(0, 0, width, height)
        if self._video_rect != bounds:
            self._video_rect = bounds
            self.setSceneRect(bounds)
            self._schedule_zoom()

    def clear(self) -> None:
        self.image.setPixmap(QPixmap())
        self._video_rect = QRectF()
        self.setSceneRect(QRectF())
        self._schedule_zoom()

    def video_point(self, viewport_point) -> QPointF | None:
        """Map a viewport point to square-pixel coordinates on the displayed video."""
        point = self.mapToScene(viewport_point)
        return point if self._video_rect.contains(point) else None

    def set_zoom(self, zoom: float | None) -> None:
        if self.zoom != zoom:
            self.zoom = zoom
            self._configure_scrollbars()
            self._schedule_zoom()

    def _configure_scrollbars(self) -> None:
        policy = Qt.ScrollBarPolicy.ScrollBarAlwaysOff if self.zoom is None else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        if self.horizontalScrollBarPolicy() != policy:
            self.setHorizontalScrollBarPolicy(policy)
        if self.verticalScrollBarPolicy() != policy:
            self.setVerticalScrollBarPolicy(policy)

    def _schedule_zoom(self) -> None:
        # Let Qt settle the viewport before fitting. Multiple resize events share one update.
        if self._zoom_update is not None and not self._zoom_update.isActive():
            self._zoom_update.start()

    def _apply_zoom(self) -> None:
        if self.zoom is None:
            scale = 1.0
            if not self._video_rect.isEmpty():
                viewport = self.viewport().rect().adjusted(2, 2, -2, -2)
                if viewport.isEmpty():
                    return
                scale = min(viewport.width() / self._video_rect.width(), viewport.height() / self._video_rect.height())
        else:
            scale = self.zoom / self.viewport().devicePixelRatioF()
        transform = QTransform.fromScale(scale, scale)
        if self.transform() != transform:
            self.setTransform(transform)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.zoom is None:
            self._schedule_zoom()

    def viewportEvent(self, event) -> bool:
        handled = super().viewportEvent(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._schedule_zoom()
        return handled

    @staticmethod
    def _drop_path(event) -> Path | None:
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile() and not urls[0].host():
            path = Path(urls[0].toLocalFile())
            if path.suffix.lower() in VIDEO_SUFFIXES:
                return path
        return None

    def dragEnterEvent(self, event) -> None:
        if self._drop_path(event):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if self._drop_path(event):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:
        path = self._drop_path(event)
        if path is not None:
            event.acceptProposedAction()
            self.video_dropped.emit(path)
        else:
            super().dropEvent(event)


class MediaPreview(QWidget):
    references_changed = Signal()

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.video_path = None
        self.ass_path = None
        self.persisted_index = None
        self._unavailable_index = None
        self.session = None
        self.pending = None
        self._video_replacement = False
        self._ass_edit = None
        self._ass_unavailable = False
        self._notice = ""
        self._queued_time = None
        self._steps = deque()
        self._step_timer = QTimer(self, singleShot=True, interval=0)
        self._step_timer.timeout.connect(self._flush_steps)
        self._last_info = ""
        self._seek_timer = QTimer(self, singleShot=True, interval=100)
        self._seek_timer.timeout.connect(self._flush_seek)

        self.canvas = VideoCanvas()
        self.canvas.video_dropped.connect(self.open_video)
        view = QWidget()
        stack = QStackedLayout(view)
        stack.setStackingMode(QStackedLayout.StackingMode.StackAll)
        stack.addWidget(self.canvas)
        self.empty = QLabel("Open or drop a local MKV or MP4 video")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        stack.addWidget(self.empty)
        stack.setCurrentWidget(self.empty)

        self.video_button = self._button("Open Video…", self.choose_video)
        self.close_button = self._button("Close", self.close_video, "Close Video")
        ass_button = QToolButton(text="ASS")
        ass_menu = QMenu(ass_button)
        self.ass_open = ass_menu.addAction("Open ASS…", self.choose_ass)
        self.ass_reload = ass_menu.addAction("Reload ASS", lambda: self._active_ass("reload"))
        self.ass_unload = ass_menu.addAction("Unload ASS", self.unload_ass)
        self.ass_visible = ass_menu.addAction("Show ASS")
        self.ass_visible.setCheckable(True)
        self.ass_visible.setChecked(True)
        self.ass_visible.toggled.connect(self._show_ass)
        ass_button.setMenu(ass_menu)
        ass_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        zoom = QComboBox()
        zoom.setAccessibleName("Video preview zoom")
        for label, scale in (("Fit to window", None), ("50%", .5), ("Actual size (100%)", 1.0), ("150%", 1.5), ("200%", 2.0)):
            zoom.addItem(label, scale)
        zoom.currentIndexChanged.connect(lambda index: self.canvas.set_zoom(zoom.itemData(index)))
        toolbar = self._row(self.video_button, self.close_button, ass_button, zoom)
        toolbar.layout().addStretch()

        self.first = self._button("|‹", lambda: self._step("first"), "Go to first frame")
        self.previous = self._button("‹", lambda: self._step(-1), "Previous frame")
        self.play_button = self._button("Play", self._toggle_play)
        self.next = self._button("›", lambda: self._step(1), "Next frame")
        self.last = self._button("›|", lambda: self._step("last"), "Go to last frame")
        self.first.setToolTip("First frame (Home)")
        self.previous.setToolTip("Previous frame ([ or Left)")
        self.play_button.setToolTip("Play/Pause (Space)")
        self.next.setToolTip("Next frame (] or Right)")
        self.last.setToolTip("Last frame (End)")
        self.volume = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, value=100)
        self.volume.setAccessibleName("Playback volume")
        self.volume.setFixedWidth(86)
        self.volume.valueChanged.connect(self._update_audio)
        self.mute = QPushButton("Mute", checkable=True)
        self.mute.toggled.connect(self._update_audio)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setProperty("muted", True)
        controls = self._row(self.first, self.previous, self.play_button, self.next, self.last)
        controls.layout().addStretch()
        controls.layout().addWidget(self.mute)
        controls.layout().addWidget(self.volume)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(toolbar)
        layout.addWidget(view, 1)
        layout.addWidget(controls)
        layout.addWidget(self.status)

        self.timeline_slider = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=TIMELINE_MAX)
        self.timeline_slider.setAccessibleName("Seek video timeline")
        self.timeline_slider.valueChanged.connect(self._slider_changed)
        self.timeline_slider.sliderReleased.connect(self._seek_timer.start)
        self.time_input = QLineEdit(placeholderText="HH:MM:SS.mmm")
        self.time_input.setAccessibleName("Seek timestamp")
        self.time_input.setMaximumWidth(128)
        self.time_input.setMaxLength(32)
        self.time_input.returnPressed.connect(self._enter_time)
        self.time_button = self._button("Seek", self._enter_time)
        self.time_label = QLabel()
        self.frame_label = QLabel()
        self.timeline = QWidget()
        timeline_layout = QVBoxLayout(self.timeline)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_layout.addWidget(self.timeline_slider)
        clock = self._row(self.time_input, self.time_button, self.time_label)
        clock.layout().addStretch()
        clock.layout().addWidget(self.frame_label)
        timeline_layout.addWidget(clock)
        self.metadata = QPlainTextEdit(readOnly=True)
        self.metadata.setAccessibleName("Media information")
        self.metadata.setMinimumHeight(92)
        QApplication.instance().installEventFilter(self)
        self.refresh()

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if kind not in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            return super().eventFilter(watched, event)
        focus = QApplication.focusWidget()
        if (
            not self.isVisible() or not self.session or self.pending is not None
            or not isinstance(watched, QWidget) or watched is not focus
            or not (self.isAncestorOf(focus) or self.timeline.isAncestorOf(focus))
            or QApplication.activeModalWidget()
            or QApplication.activePopupWidget()
        ):
            return super().eventFilter(watched, event)
        key = event.key()
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        direction = {"[": -1, "]": 1}.get(event.text())
        if direction is None and modifiers == Qt.KeyboardModifier.NoModifier:
            direction = {
                Qt.Key.Key_BracketLeft: -1, Qt.Key.Key_BracketRight: 1,
                Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1,
                Qt.Key.Key_Home: "first", Qt.Key.Key_End: "last", Qt.Key.Key_Space: "play",
            }.get(key)
        control = focus
        # The editor mounts the timeline in a separate pane.
        while direction is not None and control is not self and control is not self.timeline:
            if isinstance(control, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox, QComboBox)):
                direction = None
            elif control is self.volume and key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
                direction = None
            control = control.parentWidget()
        if direction is None:
            return super().eventFilter(watched, event)
        event.accept()
        if kind == QEvent.Type.KeyPress:
            if direction == "play":
                if not event.isAutoRepeat():
                    self._toggle_play()
            elif not event.isAutoRepeat() or not (self.session.seeking or self._steps):
                self._step(direction)
        return True

    @staticmethod
    def _button(text, callback, accessible=None):
        button = QPushButton(text)
        if accessible:
            button.setAccessibleName(accessible)
            button.setToolTip(accessible)
        button.clicked.connect(callback)
        return button

    @staticmethod
    def _row(*widgets):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in widgets:
            layout.addWidget(widget)
        return row

    def choose_video(self) -> None:
        if self._ass_reference_pending:
            self._show_error("Wait for the ASS reference change before opening another video.")
            return
        filename, _ = QFileDialog.getOpenFileName(self, self.video_button.text(), "", "Local video (*.mkv *.mp4)")
        if filename:
            self.open_video(Path(filename))

    def choose_ass(self) -> None:
        if self.pending is not None:
            self._show_error("Wait for the video to finish opening before changing ASS.")
            return
        filename, _ = QFileDialog.getOpenFileName(self, self.ass_open.text(), "", "ASS subtitles (*.ass)")
        if filename:
            self.open_ass(Path(filename))

    def _show_error(self, error) -> None:
        self._notice = str(error)
        self.refresh()

    @property
    def _ass_reference_pending(self) -> bool:
        if self._ass_edit is None:
            return False
        action, path = self._ass_edit
        return action != "reload" and path != self.ass_path

    @property
    def reference_change_pending(self) -> bool:
        return (self.pending is not None and self._video_replacement) or self._ass_reference_pending

    @property
    def frame_index(self):
        return self.session.index_for_save if self.session else self._unavailable_index

    def open_video(self, path: Path) -> None:
        if self._ass_reference_pending:
            self._show_error("Wait for the ASS reference change before opening another video.")
            return
        try:
            target = local_file(path, VIDEO_SUFFIXES)
            deps = Dependencies.discover(
                self.settings.value("media/libmpv", "", type=str),
                self.settings.value("media/ffprobe", "", type=str),
            )
        except (OSError, MediaError) as error:
            self._show_error(f"Video unavailable. {error}")
            return
        pending, self.pending = self.pending, None
        self._dispose(pending)
        self._call("set_paused", True)
        self._notice = f"Loading {path.name}…"
        session = Playback(deps, target, self)
        session.candidate_index = self.frame_index
        self._video_replacement = path != self.video_path
        self._steps.clear()
        self.pending = session
        session.opened.connect(lambda: self._opened(session, path))
        session.frame.connect(lambda image, w, h: self._frame(session, image, w, h))
        session.changed.connect(lambda: self._changed(session))
        session.failed.connect(lambda message: self._failed(session, message))
        session.ass_finished.connect(lambda success, message: self._ass_finished(session, success, message))
        session.start()
        self.refresh()

    def _opened(self, session, path) -> None:
        if session is not self.pending:
            return
        previous = self.video_path
        old_session = self.session
        self.session, self.pending = session, None
        self.video_path = path
        self._unavailable_index = None
        self._ass_edit = None
        self._queued_time = None
        self._notice = ""
        self._dispose(old_session)
        self._update_audio()
        self._show_ass(self.ass_visible.isChecked())
        if self.ass_path:
            self.open_ass(self.ass_path)
        if previous != path:
            self.references_changed.emit()
        self.refresh()

    def _frame(self, session, image, width, height) -> None:
        if session is self.session or (session is self.pending and not session.ready):
            self.canvas.set_frame(image, width, height)
            self.empty.hide()

    def _changed(self, session) -> None:
        if session is self.session:
            self.refresh()
            if self._steps and not session.seeking and not self._step_timer.isActive():
                self._step_timer.start()

    def _failed(self, session, message) -> None:
        if session is self.pending:
            self.pending = None
        elif session is self.session:
            self.session = None
            self._ass_edit = None
            if not self.pending:
                self.canvas.clear()
        else:
            return
        self._dispose(session)
        self._show_error(message)

    @staticmethod
    def _dispose(session) -> None:
        if session is not None:
            session.close()
            session.deleteLater()

    def close_video(self) -> None:
        if self._ass_reference_pending:
            self._show_error("Wait for the ASS reference change before closing the video.")
            return
        self._stop_players()
        self.video_path = None
        self._unavailable_index = None
        self._notice = ""
        self.references_changed.emit()
        self.refresh()

    def set_references(self, video: Path | None, ass: Path | None, frame_index=None) -> None:
        self._stop_players()
        self.video_path, self.ass_path = video, ass
        self.persisted_index = self._unavailable_index = frame_index
        self._notice = ""
        self._ass_unavailable = False
        if ass:
            self.open_ass(ass)
        if video:
            self.open_video(video)
        self.refresh()

    def _stop_players(self) -> None:
        self._seek_timer.stop()
        self._step_timer.stop()
        self._steps.clear()
        self._queued_time = self._ass_edit = None
        pending, session = self.pending, self.session
        self.pending = self.session = None
        self._dispose(pending)
        self._dispose(session)
        self.canvas.clear()

    def shutdown(self) -> None:
        self._stop_players()

    def _call(self, method, *args) -> None:
        if self.session is not None:
            try:
                getattr(self.session, method)(*args)
            except MpvError as error:
                self._show_error(error)

    def _toggle_play(self) -> None:
        if self.session is not None and not self.pending:
            self._call("set_paused", not self.session.paused)

    def _update_audio(self, *_):
        self._call("set_audio", self.volume.value(), self.mute.isChecked())

    def _step(self, direction) -> None:
        session = self.session
        if not session or self.pending or session.index.problem or not session.index.pts:
            return
        if session.seeking or self._steps:
            if len(self._steps) < 16:
                self._steps.append(direction)
            else:
                self._show_error("Frame step queue is full. Wait for the current seeks.")
            return
        self._step_now(direction)

    def _flush_steps(self) -> None:
        session = self.session
        if not session or self.pending or session.seek_message or session.index.problem:
            self._steps.clear()
            return
        if session.seeking:
            return
        if self._steps:
            self._step_now(self._steps.popleft())
            if self._steps and not session.seeking:
                self._step_timer.start()

    def _step_now(self, direction) -> None:
        session = self.session
        frame = session.frame_number
        if direction == "first":
            target = 0
        elif direction == "last" and session.index.complete:
            target = len(session.index.pts) - 1
        elif direction in (-1, 1) and frame is not None:
            target = frame + direction
        else:
            return
        self._notice = ""
        self._call("set_paused", True)
        if 0 <= target < len(session.index.pts):
            self._call("seek_frame", target)

    def _enter_time(self) -> None:
        try:
            self._queued_time = parse_timestamp(self.time_input.text())
        except MediaError as error:
            self._show_error(error)
            return
        self._flush_seek()

    def _slider_changed(self, value) -> None:
        if self.session and self.session.duration:
            self._queued_time = self.session.duration * value / TIMELINE_MAX
            if self.timeline_slider.isSliderDown():
                self._seek_timer.stop()
                self._update_clock(self._queued_time)
            else:
                self._seek_timer.start()

    def _flush_seek(self) -> None:
        if self._queued_time is None or not self.session or self.pending:
            return
        if self.session.seeking:
            self._seek_timer.start()
            return
        target, self._queued_time = self._queued_time, None
        self._notice = ""
        self._call("set_paused", True)
        self._call("seek_time", target)
        self.refresh()

    def open_ass(self, path: Path) -> None:
        if self.pending is not None:
            self._show_error("Wait for the video to finish opening before changing ASS.")
            return
        if self._ass_edit:
            return
        try:
            source = local_ass(path)
        except (MediaError, OSError) as error:
            if path == self.ass_path:
                self._ass_unavailable = True
            self._show_error(f"ASS unavailable. {error}")
            return
        if path == self.ass_path:
            self._ass_unavailable = False
        if self.session:
            self._active_ass("open", path, source)
        else:
            self._save_ass_reference(path)
            self.refresh()

    def _active_ass(self, action: str, path=None, source=None) -> None:
        if self.pending is not None or self._ass_edit or self.session is None:
            return
        if action == "reload":
            try:
                local_ass(self.ass_path)
            except (MediaError, OSError) as error:
                self._show_error(f"ASS unavailable. {error}")
                return
        self._notice = ""
        self._ass_edit = (action, path)
        try:
            self.session.change_ass(action, source)
        except MpvError as error:
            self._ass_edit = None
            self._show_error(error)

    def _ass_finished(self, session, success, message) -> None:
        if session is not self.session or not self._ass_edit:
            return
        (action, path), self._ass_edit = self._ass_edit, None
        if success and action != "reload":
            self._save_ass_reference(path)
        if not success and path == self.ass_path:
            self._ass_unavailable = True
        self._notice = message
        self.refresh()

    def _save_ass_reference(self, path) -> None:
        if path != self.ass_path:
            self.ass_path = path
            self._ass_unavailable = False
            self.references_changed.emit()

    def _show_ass(self, visible: bool) -> None:
        self._call("hide_ass", not visible)

    def unload_ass(self) -> None:
        if self.pending is not None or self._ass_edit:
            return
        if self.session and self.session.subtitle_id not in (None, "no"):
            self._active_ass("unload")
        else:
            self._save_ass_reference(None)
            self.refresh()

    def _update_clock(self, position) -> None:
        duration = self.session.duration
        self.time_label.setText(f"{format_timestamp(position)} / {format_timestamp(duration) if duration else '—'}")
        if not self.time_input.hasFocus():
            self.time_input.setText(format_timestamp(position))

    def refresh(self) -> None:
        session = self.session
        active = session is not None and self.pending is None
        can_step = active and not session.seeking and not session.index.problem and bool(session.index.pts)
        frame = session.frame_number if session is not None else None
        self.first.setEnabled(bool(can_step))
        self.previous.setEnabled(bool(can_step and frame is not None and frame > 0))
        self.next.setEnabled(bool(can_step and frame is not None and frame + 1 < len(session.index.pts)))
        self.last.setEnabled(bool(can_step and session.index.complete))
        self.play_button.setEnabled(active)
        self.play_button.setText("Pause" if session and not session.paused else "Play")
        self.mute.setEnabled(active)
        self.volume.setEnabled(active)
        self.close_button.setEnabled(bool(session or self.pending or self.video_path) and not self._ass_reference_pending)
        self.video_button.setText("Locate Video…" if self.video_path and not session else "Open Video…")
        self.ass_open.setText("Locate ASS…" if self.ass_path and not (session and session.subtitle_id not in (None, "no")) else "Open ASS…")
        self.ass_open.setEnabled(self.pending is None and self._ass_edit is None)
        self.ass_reload.setEnabled(bool(active and self.ass_path and session.subtitle_id not in (None, "no") and not self._ass_edit))
        self.ass_unload.setEnabled(bool(self.ass_path and not self._ass_edit and self.pending is None))
        self.ass_visible.setEnabled(bool(active and session.subtitle_id not in (None, "no")))
        self.timeline_slider.setEnabled(bool(active and session.duration))
        self.time_input.setEnabled(active)
        self.time_button.setEnabled(active)
        if session:
            if not self.timeline_slider.isSliderDown() and self._queued_time is None:
                self._update_clock(session.position)
                if session.duration:
                    with QSignalBlocker(self.timeline_slider):
                        self.timeline_slider.setValue(min(TIMELINE_MAX, round(session.position / session.duration * TIMELINE_MAX)))
            total = f" / {len(session.index.pts)}" if session.index.complete else ""
            self.frame_label.setText(f"Frame {frame + 1 if frame is not None else '—'}{total}")
        else:
            self.time_label.setText("00:00:00.000 / —")
            self.frame_label.setText("Frame —")
            self.time_input.clear()
            with QSignalBlocker(self.timeline_slider):
                self.timeline_slider.setValue(0)
        self.empty.setVisible(self.canvas.image.pixmap().isNull())
        notice = self._notice or ((session.seek_message or ("Seeking…" if session.seeking else "")) if session else "")
        index_status = session.index_status(self.persisted_index) if session else ""
        self.status.setText("\n".join(filter(None, (notice, index_status))))
        info = self._metadata_text()
        if info != self._last_info:
            self.metadata.setPlainText(info)
            self._last_info = info

    def _metadata_text(self) -> str:
        session = self.session
        lines = []
        if self.video_path:
            lines.append(f"Video · {self.video_path.name}" + (" · unavailable" if session is None and not self.pending else ""))
        if self.ass_path:
            suffix = ""
            if self._ass_unavailable:
                suffix = " · unavailable"
            elif not (session and session.subtitle_id not in (None, "no")):
                suffix = " · awaiting video"
            lines.append(f"ASS · {self.ass_path.name}{suffix}")
        if session:
            info = session.info
            aspect = info.display_aspect
            dar = f"{aspect.numerator}:{aspect.denominator}" if aspect else "—"
            lines.extend((
                f"{info.container} · {info.codec} · {info.width} × {info.height}",
                f"Display aspect ratio {dar}",
                f"Nominal FPS {info.nominal_rate or '—'} · Average FPS {info.average_rate or '—'}",
                f"Video streams · {', '.join(info.video)}",
                f"Audio streams · {', '.join(info.audio) or 'None'}",
                session.backend_version,
                f"FFmpeg {session.decoder_version} · FFprobe {info.probe_version}",
                session.renderer_version or "libass version awaiting renderer log",
            ))
        return "\n".join(lines) or "Open a video to inspect its streams."
