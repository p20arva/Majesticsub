"""Read and write Majesticsub project documents without a Qt dependency."""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

SCHEMA_VERSION = 1
PROJECT_EXTENSION = ".msub"


class ProjectError(ValueError):
    """The project could not be decoded or has an unsupported schema."""


@dataclass(frozen=True)
class Project:
    translated_text: str = ""


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ProjectError("Project files cannot contain duplicate fields.")
    return fields


def load_project(path: Path) -> Project:
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    except ProjectError:
        raise
    except (ValueError, RecursionError) as error:
        raise ProjectError("The file is not a valid UTF-8 JSON project.") from error

    if not isinstance(data, dict) or type(data.get("schema_version")) is not int:
        raise ProjectError("The project must contain an integer schema_version.")
    if data["schema_version"] != SCHEMA_VERSION:
        raise ProjectError(f"Project schema version {data['schema_version']} is unsupported.")
    if data.keys() != {"schema_version", "translated_text"} or not isinstance(
        data["translated_text"], str
    ):
        raise ProjectError("Schema 1 requires translated_text and accepts no other fields.")
    try:
        data["translated_text"].encode("utf-8")
    except UnicodeError as error:
        raise ProjectError("The translated text contains invalid Unicode.") from error
    return Project(translated_text=data["translated_text"])


def save_project(path: Path, project: Project) -> None:
    data = {"schema_version": SCHEMA_VERSION, "translated_text": project.translated_text}
    contents = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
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
