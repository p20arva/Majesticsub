import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent, QImage

from majesticsub.screenshot import ScreenshotError, read_screenshot, screenshot_from_mime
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
