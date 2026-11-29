"""Decode screenshot input locally using Qt."""

from pathlib import Path

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QImage, QImageReader, QPixmap


class ScreenshotError(ValueError):
    """The input does not contain a readable local screenshot."""


def read_screenshot(path: Path) -> QImage:
    if not path.is_file():
        raise ScreenshotError("Choose an existing local image file.")
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ScreenshotError(f"Could not read {path.name}: {reader.errorString()}")
    return image


def _file_path(data: QMimeData) -> Path | None:
    urls = data.urls()
    if len(urls) == 1 and urls[0].isLocalFile() and not urls[0].host():
        return Path(urls[0].toLocalFile())
    return None


def supports_screenshot(data: QMimeData | None) -> bool:
    return data is not None and (data.hasImage() or _file_path(data) is not None)


def screenshot_from_mime(data: QMimeData | None) -> tuple[QImage, str]:
    if data is not None:
        if data.hasImage():
            image = data.imageData()
            if isinstance(image, QPixmap):
                image = image.toImage()
            if isinstance(image, QImage) and not image.isNull():
                return image, "Pasted image"
        path = _file_path(data)
        if path is not None:
            return read_screenshot(path), path.name
    raise ScreenshotError("Copy or drop an image or a single local image file.")
