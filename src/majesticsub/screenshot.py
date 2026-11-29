"""Read screenshot inputs and encode or decode their full-resolution PNGs."""

from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QSize
from PySide6.QtGui import QImage, QImageReader, QPixelFormat, QPixmap

from .project import ProjectError, Screenshot, validate_screenshot_size


class ScreenshotError(ValueError):
    """The input cannot be used as a screenshot."""


def _validate_size(size: QSize) -> None:
    try:
        validate_screenshot_size(size.width(), size.height())
    except ProjectError as error:
        raise ScreenshotError(str(error)) from error


def read_screenshot(path: Path) -> QImage:
    if not path.is_file():
        raise ScreenshotError("Choose an existing local image file.")
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid():
        _validate_size(size)
    image = reader.read()
    if image.isNull():
        raise ScreenshotError(f"Could not read {path.name}: {reader.errorString()}")
    _validate_size(image.size())
    return image


def encode_screenshot(image: QImage, label: str) -> Screenshot:
    _validate_size(image.size())
    pixel_format = image.pixelFormat()
    image_format = QImage.Format
    if (
        pixel_format.typeInterpretation() == QPixelFormat.TypeInterpretation.FloatingPoint
        or image.format() == image_format.Format_CMYK8888
    ):
        raise ScreenshotError("This pixel format cannot be stored losslessly as PNG.")
    if (
        pixel_format.premultiplied() == QPixelFormat.AlphaPremultiplied.Premultiplied
        or image.format() in (image_format.Format_RGB30, image_format.Format_BGR30)
    ):
        # Use 16-bit straight-alpha samples to preserve the precision Qt exposes for these formats.
        image = image.convertToFormat(image_format.Format_RGBA64)
    buffer = QBuffer()
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "PNG"):
        raise ScreenshotError("Could not encode the screenshot as PNG.")
    try:
        return Screenshot(bytes(buffer.data()), label)
    except ProjectError as error:
        raise ScreenshotError(str(error)) from error


def decode_screenshot(screenshot: Screenshot) -> QImage:
    image = QImage.fromData(screenshot.png, "PNG")
    if image.isNull():
        raise ScreenshotError("The embedded PNG screenshot could not be read.")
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
