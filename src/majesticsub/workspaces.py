"""The Visual ASS Editor and Smart Font Finder workspace layouts."""

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from .project import Screenshot
from .screenshot import (
    ScreenshotError,
    encode_screenshot,
    read_screenshot,
    screenshot_from_mime,
    supports_screenshot,
)

TOOLS = (
    "Select", "Move", "Rotate", "Tilt", "Scale", "Pivot", "Text", "Rectangle",
    "Ellipse", "Polygon", "Pen", "Eyedropper", "Clipping",
)


def _quiet_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("muted", True)
    label.setWordWrap(True)
    return label


def _panel(title: str, *contents: QWidget) -> QGroupBox:
    panel = QGroupBox(title)
    layout = QVBoxLayout(panel)
    for widget in contents:
        layout.addWidget(widget)
    return panel


def _planned_button(label: str) -> QPushButton:
    button = QPushButton(label)
    button.setEnabled(False)
    button.setToolTip(f"{label} is planned for a future release.")
    return button


class VisualEditor(QWidget):
    def __init__(self) -> None:
        super().__init__()
        tools = _panel("Tools", *(_planned_button(name) for name in TOOLS))
        tools.layout().addStretch()
        tools.setFixedWidth(126)

        self.canvas = QGraphicsView()
        self.canvas.setScene(QGraphicsScene(self.canvas))
        self.canvas.setBackgroundBrush(QColor("#10151e"))
        self.canvas.setAccessibleName("ASS preview canvas")
        self.canvas.setMinimumHeight(190)
        canvas_area = QWidget()
        canvas_layers = QStackedLayout(canvas_area)
        canvas_layers.setStackingMode(QStackedLayout.StackingMode.StackAll)
        canvas_layers.addWidget(self.canvas)
        empty_message = _quiet_label("Video preview and scene tools are planned.")
        empty_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_message.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        canvas_layers.addWidget(empty_message)
        canvas_layers.setCurrentWidget(empty_message)

        playback = QWidget()
        playback_bar = QHBoxLayout(playback)
        playback_bar.setContentsMargins(0, 0, 0, 0)
        for label in ("Previous frame", "Play", "Next frame"):
            playback_bar.addWidget(_planned_button(label))
        playback_bar.addStretch()
        preview = _panel("Preview", canvas_area, playback)
        preview.layout().setStretch(0, 1)
        timeline = _panel("Timeline", _quiet_label("Tracks and keyframes are planned."))
        timeline.layout().addStretch()
        timeline.setMinimumHeight(90)
        center = QSplitter(Qt.Orientation.Vertical)
        center.setChildrenCollapsible(False)
        center.addWidget(preview)
        center.addWidget(timeline)
        center.setSizes([420, 130])

        inspector = QSplitter(Qt.Orientation.Vertical)
        inspector.setChildrenCollapsible(False)
        for title, message in (
            ("Object properties", "Object editing is planned."),
            ("Layers", "Layer editing is planned."),
        ):
            panel = _panel(title, _quiet_label(message))
            panel.layout().addStretch()
            inspector.addWidget(panel)
        inspector.setSizes([290, 210])
        inspector.setMinimumWidth(190)

        editing_area = QSplitter(Qt.Orientation.Horizontal)
        editing_area.setChildrenCollapsible(False)
        editing_area.addWidget(center)
        editing_area.addWidget(inspector)
        editing_area.setSizes([650, 245])
        editing_area.setStretchFactor(0, 1)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(tools)
        layout.addWidget(editing_area, 1)


class ScreenshotPreview(QLabel):
    screenshot_dropped = Signal(QMimeData)

    def __init__(self) -> None:
        super().__init__()
        self.source = QPixmap()
        self.setObjectName("screenshotPreview")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Screenshot preview and drop area")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setMinimumSize(260, 200)
        self.set_image(QImage())

    def set_image(self, image: QImage) -> None:
        self.source = QPixmap.fromImage(image) if not image.isNull() else QPixmap()
        self._refresh()

    def _refresh(self) -> None:
        if self.source.isNull():
            self.setText("Drop a screenshot here")
        else:
            self.setPixmap(self.source.scaled(
                self.contentsRect().size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh()

    def dragEnterEvent(self, event) -> None:
        if supports_screenshot(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        if supports_screenshot(event.mimeData()):
            event.acceptProposedAction()
            self.screenshot_dropped.emit(event.mimeData())


class FontFinder(QWidget):
    screenshot: Screenshot | None
    screenshot_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        choose = QPushButton("Open Image…")
        choose.setObjectName("primaryAction")
        choose.clicked.connect(self.choose_screenshot)
        paste = QPushButton("Paste Image")
        paste.clicked.connect(self.paste_screenshot)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.clear_screenshot)
        self.preview = ScreenshotPreview()
        self.preview.screenshot_dropped.connect(self.load_mime)
        self.image_details = _quiet_label("")
        self.clear_screenshot()

        actions = QWidget()
        action_bar = QHBoxLayout(actions)
        action_bar.setContentsMargins(0, 0, 0, 0)
        for button in (choose, paste, self.clear_button):
            action_bar.addWidget(button)
        action_bar.addStretch()
        screenshot = _panel("Screenshot", actions, self.preview, self.image_details)
        screenshot.layout().setStretch(1, 1)

        self.translated_text = QPlainTextEdit()
        self.translated_text.setAccessibleName("Translated text")
        self.translated_text.setPlaceholderText("Enter the text to typeset")
        self.translated_text.setTabChangesFocus(True)
        details = QWidget()
        detail_panels = QVBoxLayout(details)
        detail_panels.setContentsMargins(0, 0, 0, 0)
        detail_panels.addWidget(_panel("Translated text", self.translated_text), 2)
        for title, message in (
            ("Font recommendations", "Font matching is planned."),
            ("Detected properties", "Screenshot analysis is planned."),
            ("ASS override tags", "Tag generation is planned."),
        ):
            panel = _panel(title, _quiet_label(message))
            panel.layout().addStretch()
            detail_panels.addWidget(panel, 1)
        details.setMinimumWidth(240)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(screenshot)
        splitter.addWidget(details)
        splitter.setSizes([660, 350])
        splitter.setStretchFactor(0, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.addWidget(splitter)

    def choose_screenshot(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open Screenshot", "", "Images (*.png *.jpg *.jpeg *.bmp);;All files (*)"
        )
        if filename:
            self.load_screenshot(Path(filename))

    def load_screenshot(self, path: Path) -> None:
        try:
            self._import_screenshot(read_screenshot(path), path.name)
        except (ScreenshotError, OSError) as error:
            QMessageBox.warning(self, "Screenshot Unavailable", str(error))

    def paste_screenshot(self) -> None:
        self.load_mime(QApplication.clipboard().mimeData())

    def load_mime(self, data: QMimeData | None) -> None:
        try:
            self._import_screenshot(*screenshot_from_mime(data))
        except (ScreenshotError, OSError) as error:
            QMessageBox.warning(self, "Screenshot Unavailable", str(error))

    def _import_screenshot(self, image: QImage, label: str) -> None:
        self.show_screenshot(encode_screenshot(image, label), image)

    def show_screenshot(self, screenshot: Screenshot, image: QImage) -> None:
        self.screenshot = screenshot
        self.preview.set_image(image)
        label = screenshot.label or "Screenshot"
        self.image_details.setText(f"{label}  ·  {image.width()} × {image.height()} px")
        self.clear_button.setEnabled(True)
        self.screenshot_changed.emit()

    def clear_screenshot(self) -> None:
        self.screenshot = None
        self.preview.set_image(QImage())
        self.image_details.setText("Screenshots are embedded when you save the project.")
        self.clear_button.setEnabled(False)
        self.screenshot_changed.emit()
