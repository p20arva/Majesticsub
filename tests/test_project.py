import json

import pytest

from majesticsub.project import SCHEMA_VERSION, Project, ProjectError, load_project, save_project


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
    }
    assert list(tmp_path.iterdir()) == [path]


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
