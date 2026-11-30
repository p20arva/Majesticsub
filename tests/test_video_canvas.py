from math import ceil

import pytest
from PySide6.QtCore import QPoint, QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QMainWindow

from majesticsub.preview import VideoCanvas


class ObservedCanvas(VideoCanvas):
    def __init__(self):
        self.resize_calls = self.resize_depth = self.max_resize_depth = self.zoom_calls = 0
        super().__init__()

    def resizeEvent(self, event):
        self.resize_calls += 1
        self.resize_depth += 1
        self.max_resize_depth = max(self.max_resize_depth, self.resize_depth)
        try:
            # Bound a recurrence in the test itself. The callback guard will fail the test.
            assert self.resize_depth < 12, "Recursive VideoCanvas.resizeEvent"
            super().resizeEvent(event)
        finally:
            self.resize_depth -= 1

    def _apply_zoom(self):
        self.zoom_calls += 1
        assert not self.resize_depth, "Applying zoom synchronously in resizeEvent"
        super()._apply_zoom()


@pytest.fixture
def video_frame():
    image = QImage(160, 90, QImage.Format.Format_RGB32)
    image.fill(0xFF334466)
    return image


def settle(qt_app, canvas):
    for _ in range(8):
        qt_app.processEvents()
    callbacks = canvas.resize_calls, canvas.zoom_calls
    for _ in range(4):
        qt_app.processEvents()
    assert not canvas._zoom_update.isActive()
    assert callbacks == (canvas.resize_calls, canvas.zoom_calls), "Viewport callbacks did not settle"
    assert canvas.max_resize_depth <= 3


def assert_mapping(canvas, bounds):
    canvas.centerOn(bounds.center())
    point = bounds.center() + QPointF(8, -8)
    mapped = canvas.video_point(canvas.mapFromScene(point))
    assert mapped is not None
    tolerance = 1 / canvas.transform().m11()
    assert abs(mapped.x() - point.x()) <= tolerance
    assert abs(mapped.y() - point.y()) <= tolerance


def test_video_canvas_zoom_and_scrollbar_thresholds(qt_app, qt_callback_guard, video_frame):
    canvas = ObservedCanvas()
    canvas.resize(1200, 760)
    canvas.show()
    bounds = QRectF(0, 0, 1920, 1080)
    try:
        canvas.set_frame(video_frame, 1920, 1080)
        settle(qt_app, canvas)
        assert canvas.sceneRect() == bounds
        assert canvas.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        dpr = canvas.viewport().devicePixelRatioF()
        width, height = ceil(960 / dpr), ceil(540 / dpr)

        # At 50%, vary each axis around the content size so both scrollbars cross their thresholds.
        canvas.set_zoom(.5)
        for dx, dy, horizontal, vertical in (
            (64, 64, False, False), (-64, 64, True, False), (64, -64, False, True),
            (-64, -64, True, True), (64, 64, False, False),
        ):
            canvas.resize(width + dx, height + dy)
            settle(qt_app, canvas)
            assert canvas.transform().m11() == pytest.approx(.5 / dpr)
            assert canvas.horizontalScrollBar().isVisible() == horizontal
            assert canvas.verticalScrollBar().isVisible() == vertical
            assert_mapping(canvas, bounds)

        canvas.resize(850, 670)
        for mode in (1.0, None, 2.0, .5, 1.5, None) * 3:
            canvas.set_zoom(mode)
            settle(qt_app, canvas)
            viewport = canvas.viewport().size()
            expected = mode / dpr if mode is not None else min(
                (viewport.width() - 4) / 1920, (viewport.height() - 4) / 1080,
            )
            assert canvas.transform().m11() == pytest.approx(expected)
            assert canvas.transform().m22() == pytest.approx(expected)
            assert_mapping(canvas, bounds)
            if mode is None:
                assert not canvas.horizontalScrollBar().isVisible()
                assert not canvas.verticalScrollBar().isVisible()
                assert canvas.video_point(QPoint(5, 5)) is None
    finally:
        canvas.close()


def test_video_canvas_resize_during_frame_delivery(qt_app, qt_callback_guard, video_frame):
    window = QMainWindow()
    canvas = ObservedCanvas()
    window.setCentralWidget(canvas)
    window.resize(1020, 690)
    window.show()
    delivered = 0
    timer = QTimer(window, interval=0)

    def produce_frame():
        nonlocal delivered
        canvas.set_frame(video_frame, 1920, 1080)
        delivered += 1
        if delivered % 4 == 0:
            canvas.set_zoom((None, 1.0, .5, 1.5, 2.0)[delivered // 4 % 5])
        if delivered % 5 == 0:
            window.resize(870 + delivered * 4, 620 + delivered * 2)
        if delivered in (8, 24):
            window.showMaximized()
        if delivered in (12, 28):
            window.showNormal()
        if delivered == 40:
            timer.stop()

    try:
        timer.timeout.connect(produce_frame)
        timer.start()
        for _ in range(100):
            qt_app.processEvents()
            if not timer.isActive():
                break
        assert delivered == 40
        settle(qt_app, canvas)
        assert canvas.resize_calls < 200 and canvas.zoom_calls < 100

        canvas.set_zoom(None)
        canvas.clear()
        settle(qt_app, canvas)
        assert canvas.transform().isIdentity()
        assert canvas.video_point(canvas.viewport().rect().center()) is None
        # Reopen the same geometry after clearing, then replace it with a different aspect.
        for width, height in ((1920, 1080), (1440, 1080)):
            canvas.set_frame(video_frame, width, height)
            settle(qt_app, canvas)
            assert canvas.sceneRect() == QRectF(0, 0, width, height)
            assert_mapping(canvas, canvas.sceneRect())
    finally:
        timer.stop()
        window.close()
