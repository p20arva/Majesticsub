import base64
import json
import struct

import pytest

from majesticsub.project import SCHEMA_VERSION, Project, ProjectError, Screenshot, load_project, save_project

ONE_PIXEL_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACXBIWXMAAA9hAAAPYQGoP6dp"
    "AAAADUlEQVQImWNQMnZpAAACLgEakdVBRAAAAABJRU5ErkJggg=="
)


def test_new_project():
    assert Project().translated_text == ""


def test_project_round_trip_and_replace(tmp_path):
    path = tmp_path / "new project.msub"
    save_project(path, Project())
    project = Project("看板\nTranslated sign · παράδειγμα")
    save_project(path, project)

    assert load_project(path) == project
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "schema_version": SCHEMA_VERSION,
        "translated_text": project.translated_text,
        "screenshot": None,
        "video_path": None,
        "ass_path": None,
        "frame_index": None,
    }
    assert list(tmp_path.iterdir()) == [path]


def test_embedded_screenshot_round_trip(tmp_path):
    path = tmp_path / "embedded.msub"
    project = Project("Text", Screenshot(base64.b64decode(ONE_PIXEL_PNG), "看板.png"))
    save_project(path, project)
    assert load_project(path) == project
    assert json.loads(path.read_bytes()) == {
        "schema_version": SCHEMA_VERSION,
        "translated_text": "Text",
        "screenshot": {"png_base64": ONE_PIXEL_PNG, "label": "看板.png"},
        "video_path": None,
        "ass_path": None,
        "frame_index": None,
    }
    assert list(tmp_path.iterdir()) == [path]


def test_schema_one_upgrades_on_save(tmp_path):
    path = tmp_path / "legacy.msub"
    legacy = b'{"schema_version":1,"translated_text":"Legacy project"}'
    path.write_bytes(legacy)
    project = load_project(path)
    assert project == Project("Legacy project")
    assert path.read_bytes() == legacy

    save_project(path, project)
    assert json.loads(path.read_bytes()) == {
        "schema_version": SCHEMA_VERSION,
        "translated_text": "Legacy project",
        "screenshot": None,
        "video_path": None,
        "ass_path": None,
        "frame_index": None,
    }


def write_screenshot_project(path, encoded):
    path.write_text(json.dumps({
        "schema_version": 2, "translated_text": "Do not display",
        "screenshot": {"png_base64": encoded, "label": "test.png"},
    }), encoding="utf-8")


@pytest.mark.parametrize(
    ("encoded", "error"),
    [
        ("!!bad!!", "Base64"),
        ("bad\u2603", "Base64"),
        ("YWJj", "complete PNG"),
        (ONE_PIXEL_PNG[:-16], "complete PNG"),
    ],
)
def test_invalid_embedded_screenshot(tmp_path, encoded, error):
    path = tmp_path / "invalid screenshot.msub"
    write_screenshot_project(path, encoded)
    with pytest.raises(ProjectError, match=error):
        load_project(path)


@pytest.mark.parametrize("dimensions", [(0, 1), (8193, 1), (8192, 2049)])
def test_invalid_embedded_dimensions(tmp_path, dimensions):
    path = tmp_path / "oversized screenshot.msub"
    png = bytearray(base64.b64decode(ONE_PIXEL_PNG))
    struct.pack_into(">II", png, 16, *dimensions)
    write_screenshot_project(path, base64.b64encode(png).decode("ascii"))
    with pytest.raises(ProjectError, match="pixels"):
        load_project(path)


def test_png_payload_limit(tmp_path, monkeypatch):
    path = tmp_path / "oversized screenshot.msub"
    write_screenshot_project(path, ONE_PIXEL_PNG)
    size = len(base64.b64decode(ONE_PIXEL_PNG))
    for limit in (size - 4, size - 1):
        monkeypatch.setattr("majesticsub.project.MAX_PNG_BYTES", limit)
        with pytest.raises(ProjectError, match="PNG limit"):
            load_project(path)


def test_project_file_size_limit(tmp_path, monkeypatch):
    path = tmp_path / "oversized.msub"
    save_project(path, Project("Original"))
    original_contents = path.read_bytes()
    monkeypatch.setattr("majesticsub.project.MAX_PROJECT_BYTES", len(original_contents) - 1)
    with pytest.raises(ProjectError, match="file limit"):
        load_project(path)
    with pytest.raises(ProjectError, match="file limit"):
        save_project(path, Project("Longer replacement text"))
    assert path.read_bytes() == original_contents


@pytest.mark.parametrize(
    "contents",
    [
        b"{",
        b"\xff",
        b"[]",
        b'{"schema_version":true,"translated_text":""}',
        b'{"schema_version":1}',
        b'{"schema_version":1,"translated_text":123}',
        b'{"schema_version":1,"translated_text":"","extra":[]}',
        b'{"schema_version":1,"translated_text":"\\ud800"}',
        b'{"schema_version":1,"translated_text":"","translated_text":"duplicate"}',
        b'{"schema_version":2,"translated_text":""}',
        b'{"schema_version":2,"translated_text":"","screenshot":"invalid"}',
        b'{"schema_version":2,"translated_text":"","screenshot":{"png_base64":"abc","label":1}}',
    ],
)
def test_invalid_project(tmp_path, contents):
    path = tmp_path / "invalid.msub"
    path.write_bytes(contents)
    with pytest.raises(ProjectError):
        load_project(path)


def test_unsupported_schema_version(tmp_path):
    path = tmp_path / "future.msub"
    path.write_text('{"schema_version":42,"translated_text":""}', encoding="utf-8")
    with pytest.raises(ProjectError, match="version 42 is unsupported"):
        load_project(path)


def test_failed_replace_preserves_existing_project(tmp_path, monkeypatch):
    path = tmp_path / "original.msub"
    original = Project("Keep this")
    save_project(path, original)

    def deny_replace(source, destination):
        raise PermissionError("Destination is locked")

    monkeypatch.setattr("majesticsub.project.os.replace", deny_replace)
    with pytest.raises(PermissionError):
        save_project(path, Project("Unsaved revision"))
    assert load_project(path) == original
    assert list(tmp_path.iterdir()) == [path]
