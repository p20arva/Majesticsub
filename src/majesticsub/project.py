"""Read and write Majesticsub project documents without a Qt dependency."""

import base64
import json
import os
import struct
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

SCHEMA_VERSION = 3
PROJECT_EXTENSION = ".msub"
MAX_PROJECT_BYTES = 48 * 1024 * 1024
MAX_PNG_BYTES = 32 * 1024 * 1024
MAX_SCREENSHOT_SIDE = 8192
MAX_SCREENSHOT_PIXELS = 16_777_216
_PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
_PNG_END = b"\x00\x00\x00\x00IEND\xae\x42\x60\x82"
# Signature, IHDR, one IDAT chunk (even if empty), and IEND.
_PNG_MIN_BYTES = 57


class ProjectError(ValueError):
    """The project data is invalid or exceeds the supported limits."""


def validate_screenshot_size(width: int, height: int) -> None:
    if (
        not 1 <= width <= MAX_SCREENSHOT_SIDE
        or not 1 <= height <= MAX_SCREENSHOT_SIDE
        or width * height > MAX_SCREENSHOT_PIXELS
    ):
        raise ProjectError("Screenshots must be at most 8192 px per side and 16,777,216 pixels.")


@dataclass(frozen=True)
class Screenshot:
    png: bytes = field(repr=False)
    label: str = ""

    def __post_init__(self) -> None:
        if len(self.png) > MAX_PNG_BYTES:
            raise ProjectError("The embedded screenshot exceeds the 32 MiB PNG limit.")
        if (
            len(self.png) < _PNG_MIN_BYTES
            or not self.png.startswith(_PNG_HEADER)
            or not self.png.endswith(_PNG_END)
        ):
            raise ProjectError("The embedded screenshot is not a complete PNG.")
        validate_screenshot_size(*struct.unpack_from(">II", self.png, len(_PNG_HEADER)))
        if len(self.label) > 1024:
            raise ProjectError("The screenshot label exceeds 1024 characters.")
        try:
            self.label.encode("utf-8")
        except UnicodeError as error:
            raise ProjectError("The screenshot label contains invalid Unicode.") from error


@dataclass(frozen=True)
class Project:
    translated_text: str = ""
    screenshot: Screenshot | None = None
    video_path: str | None = None
    ass_path: str | None = None


def _reference(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip() or "\x00" in value or len(value) > 32767:
        raise ProjectError("Media references must be nonempty filesystem paths or null.")
    try:
        value.encode("utf-8")
    except UnicodeError as error:
        raise ProjectError("A media reference contains invalid Unicode.") from error
    return value


def resolve_reference(reference: str | None, project_path: Path | None) -> Path | None:
    if reference is None:
        return None
    path = Path(reference)
    if not path.is_absolute() and project_path is not None and not path.drive and not path.root:
        path = project_path.parent / path
    return path


def portable_reference(reference: str | None, project_path: Path) -> str | None:
    if reference is None:
        return None
    path = Path(reference)
    if path.is_absolute() and path.is_relative_to(project_path.parent):
        relative = path.relative_to(project_path.parent)
        if ".." not in relative.parts:
            return relative.as_posix()
    return reference


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ProjectError("Project files cannot contain duplicate fields.")
    return fields


def _load_screenshot(data: object) -> Screenshot | None:
    if data is None:
        return None
    if not isinstance(data, dict) or data.keys() != {"png_base64", "label"}:
        raise ProjectError("The screenshot must contain png_base64 and label.")
    encoded, label = data["png_base64"], data["label"]
    if not isinstance(encoded, str) or not isinstance(label, str):
        raise ProjectError("The screenshot data and label must be strings.")
    if len(encoded) > 4 * ((MAX_PNG_BYTES + 2) // 3):
        raise ProjectError("The embedded screenshot exceeds the 32 MiB PNG limit.")
    try:
        png = base64.b64decode(encoded, validate=True)
    except ValueError as error:
        raise ProjectError("The embedded screenshot contains invalid Base64.") from error
    return Screenshot(png, label)


def load_project(path: Path) -> Project:
    with path.open("rb") as source:
        contents = source.read(MAX_PROJECT_BYTES + 1)
    if len(contents) > MAX_PROJECT_BYTES:
        raise ProjectError("The project exceeds the 48 MiB file limit.")
    try:
        data = json.loads(contents.decode("utf-8"), object_pairs_hook=_unique_fields)
    except ProjectError:
        raise
    except (ValueError, RecursionError) as error:
        raise ProjectError("The file is not a valid UTF-8 JSON project.") from error

    if not isinstance(data, dict) or type(data.get("schema_version")) is not int:
        raise ProjectError("The project must contain an integer schema_version.")
    version = data["schema_version"]
    if version not in (1, 2, SCHEMA_VERSION):
        raise ProjectError(f"Project schema version {version} is unsupported.")
    fields = {"schema_version", "translated_text"}
    if version >= 2:
        fields.add("screenshot")
    if version == SCHEMA_VERSION:
        fields.update(("video_path", "ass_path"))
    if data.keys() != fields or not isinstance(data["translated_text"], str):
        raise ProjectError(f"The project fields do not match schema {version}.")
    try:
        data["translated_text"].encode("utf-8")
    except UnicodeError as error:
        raise ProjectError("The translated text contains invalid Unicode.") from error
    return Project(
        translated_text=data["translated_text"],
        screenshot=_load_screenshot(data.get("screenshot")),
        video_path=_reference(data.get("video_path")),
        ass_path=_reference(data.get("ass_path")),
    )


def save_project(path: Path, project: Project) -> None:
    screenshot = project.screenshot
    embedded = None
    if screenshot is not None:
        embedded = {
            "png_base64": base64.b64encode(screenshot.png).decode("ascii"),
            "label": screenshot.label,
        }
    data = {
        "schema_version": SCHEMA_VERSION,
        "translated_text": project.translated_text,
        "screenshot": embedded,
        "video_path": _reference(project.video_path),
        "ass_path": _reference(project.ass_path),
    }
    contents = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if len(contents) > MAX_PROJECT_BYTES:
        raise ProjectError("The project exceeds the 48 MiB file limit.")
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="wb", dir=path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(contents)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
