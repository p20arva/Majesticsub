import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDropEvent, QImage

from majesticsub.screenshot import (
    ScreenshotError,
    decode_screenshot,
    encode_screenshot,
    read_screenshot,
    screenshot_from_mime,
)
from majesticsub.workspaces import FontFinder


@pytest.fixture
def sample_image():
    image = QImage(24, 12, QImage.Format.Format_RGB32)
    image.fill(0xFF176CA0)
    return image


def test_screenshot_loads_from_file_and_local_url(tmp_path, sample_image):
    path = tmp_path / "sample still.png"
    assert sample_image.save(str(path))
    image = read_screenshot(path)
    assert image.size() == sample_image.size()
    assert image.pixelColor(0, 0) == sample_image.pixelColor(0, 0)

    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    dropped, label = screenshot_from_mime(data)
    assert dropped.size() == image.size()
    assert label == path.name


def test_clipboard_screenshot(sample_image):
    clipboard_data = QMimeData()
    clipboard_data.setImageData(sample_image)
    image, _ = screenshot_from_mime(clipboard_data)
    assert image.size() == sample_image.size()


@pytest.mark.parametrize(
    "pixel_format",
    [
        QImage.Format.Format_RGBA8888,
        QImage.Format.Format_RGBA8888_Premultiplied,
        QImage.Format.Format_RGBA64,
        QImage.Format.Format_RGB30,
    ],
)
def test_png_round_trip_preserves_decoded_pixels(pixel_format):
    original = QImage(3, 1, pixel_format)
    original.setPixelColor(0, 0, QColor.fromRgba64(12603, 36839, 34770, 23121))
    original.setPixelColor(1, 0, QColor.fromRgba64(19283, 33739, 14363, 0))
    original.setPixelColor(2, 0, QColor.fromRgba64(49120, 23456, 10003, 65535))
    restored = decode_screenshot(encode_screenshot(original, "sample"))

    assert restored.size() == original.size()
    for column in range(original.width()):
        actual = restored.pixelColor(column, 0).rgba64()
        expected = original.pixelColor(column, 0).rgba64()
        assert (actual.red(), actual.green(), actual.blue(), actual.alpha()) == (
            expected.red(), expected.green(), expected.blue(), expected.alpha()
        )


def test_oversized_import(tmp_path):
    original = QImage(8193, 1, QImage.Format.Format_ARGB32)
    original.fill(0)
    path = tmp_path / "wide.png"
    assert original.save(str(path))
    with pytest.raises(ScreenshotError, match="pixels"):
        read_screenshot(path)
    with pytest.raises(ScreenshotError, match="pixels"):
        encode_screenshot(original, "Wide clipboard image")


def test_workspace_previews_a_dropped_file(qt_app, tmp_path, sample_image):
    path = tmp_path / "dropped image.png"
    assert sample_image.save(str(path))
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    finder = FontFinder()
    finder.show()
    actions = Qt.DropAction.CopyAction
    button = Qt.MouseButton.LeftButton
    modifiers = Qt.KeyboardModifier.NoModifier
    drop = QDropEvent(QPointF(20, 20), actions, mime, button, modifiers)
    finder.preview.dropEvent(drop)
    assert drop.isAccepted()
    assert finder.preview.source.size() == sample_image.size()
    assert path.name in finder.image_details.text()
    finder.clear_button.click()
    assert finder.preview.source.isNull()
    finder.close()


def test_invalid_screenshot_file(tmp_path):
    path = tmp_path / "invalid.png"
    path.write_text("A mislabeled text file", encoding="utf-8")
    with pytest.raises(ScreenshotError, match="Could not read"):
        read_screenshot(path)
    with pytest.raises(ScreenshotError, match="existing local image"):
        read_screenshot(tmp_path / "missing.png")


@pytest.mark.parametrize("url", ["https://example.invalid/image.png", "file://server/share/image.png"])
def test_remote_screenshot_is_rejected(url):
    data = QMimeData()
    data.setUrls([QUrl(url)])
    with pytest.raises(ScreenshotError, match="single local image"):
        screenshot_from_mime(data)
