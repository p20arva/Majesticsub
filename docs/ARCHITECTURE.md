# Architecture

## Application boundaries

| Module | Responsibility |
| --- | --- |
| `__main__.py` | Start Qt, apply the theme, and launch the main window |
| `window.py` | Drive menus, project actions, unsaved-change prompts, and preferences |
| `workspaces.py`, `theme.py` | Workspace widgets and shared styling |
| `project.py` | Immutable project value, schema validation, and disk I/O using the Python standard library |
| `screenshot.py` | Local image and MIME input validation using Qt |
| `settings.py` | Per-user Qt INI settings |

The package's `__version__` supplies setuptools metadata, the Qt application version, the window title, and About. The project schema version evolves independently.

Qt Widgets provides native desktop events and resizable layouts. The editor uses `QGraphicsView` and `QGraphicsScene` as the initial preview canvas. Qt owns presentation and interactions. Future editable scene, timing, and export behavior belong in UI-independent modules with tests. Video playback and actual ASS rendering will be evaluated in the media proof of concept.

## Project format

Schema 1 stores UTF-8 JSON in a `.msub` file.

```json
{
  "schema_version": 1,
  "translated_text": "Translated sign"
}
```

Both fields are required. A schema with additional persisted fields needs a new version or an explicit migration strategy. The loader rejects unsupported versions, incorrect field types, unknown or duplicate fields, and invalid UTF-8 or JSON. The application compares the current project text to the saved document to detect edits. A failed read or write leaves the active document in place.

The writer flushes a temporary file in the destination directory and then calls `os.replace`. A failed replacement preserves the prior file under normal local filesystem semantics. Keep saved projects on a filesystem that supports atomic replacement. With concurrent processes, the last successful save wins.

Screenshot previews from files, clipboard, or drops are project-session inputs held in memory. They are cleared when the user opens or creates another project. The format can evolve to include durable object, layer, keyframe, animation curve, style, font, and media references. The eventual compiler will transform this editable model into ASS dialogue events and override tags.

## Settings and data

The Windows settings file is `%APPDATA%\Majesticsub\Majesticsub.ini`. It contains the preference for restoring window geometry and, when enabled, the saved geometry. The application reads user-selected media as input and writes projects only when the user saves.
