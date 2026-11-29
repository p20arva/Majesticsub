# Architecture

## Application boundaries

| Module | Responsibility |
| --- | --- |
| `__main__.py` | Start Qt, apply the theme, and launch the main window |
| `window.py` | Drive menus, project actions, unsaved-change prompts, and preferences |
| `workspaces.py`, `theme.py` | Workspace widgets and shared styling |
| `project.py` | Immutable project value, schema validation, and disk I/O using the Python standard library |
| `screenshot.py` | Local image and MIME input, full-resolution PNG encoding, and PNG decoding using Qt |
| `settings.py` | Per-user Qt INI settings |
| `media.py`, `mpv.py` | Local dependency discovery, integer/rational timing and metadata, and the libmpv API binding |
| `playback.py`, `preview.py` | Player lifecycle, cancellable FFprobe jobs, Qt scene compositing, and controls |

The package's `__version__` supplies setuptools metadata, the Qt application version, the window title, and About. The project schema version evolves independently.

Qt Widgets provides native desktop events and resizable layouts. The editor composites libmpv software-rendered video and ASS into a `QGraphicsPixmapItem` in `QGraphicsScene`. Future scene items can draw and receive events above the video. FFprobe inspects the video stream and indexes decoded frame timestamps asynchronously. Future editable scene and export behavior belong in UI-independent modules with tests. [Media architecture and timing](MEDIA_ENGINE.md)

## Project format

Schema 3 stores UTF-8 JSON in a `.msub` file.

```json
{
  "schema_version": 3,
  "translated_text": "Translated sign",
  "screenshot": null,
  "video_path": "media/episode.mkv",
  "ass_path": "sign.ass"
}
```

All five fields are required. A project with a screenshot uses an object with `png_base64` and `label` in place of `null`. The label is the source filename or input label and can be empty. Schema 1 projects have only `schema_version` and `translated_text`. Schema 2 adds `screenshot`. Both versions are written as schema 3 on the next save.

Video and ASS references are paths or `null`. Save stores paths inside the project's directory tree as relative paths with forward slashes. Other files retain absolute paths. Opening a project resolves relative paths against its directory, including when the target is missing. Save As recomputes relative paths for its own destination. Locate actions replace unresolved references in memory and count as edits. Playback position, volume, and preview settings are session state.

The active project reference changes when its replacement opens successfully. Save, Save As, New, Open, and window close report that a reference change is in progress and ask the user to retry when it succeeds or fails. A failed load preserves the previous reference. Project actions can proceed during background loading of an already saved reference or reload of the same ASS file.

The Qt-free project layer validates UTF-8 JSON, the schema, strict Base64 decoding, PNG header and end markers, and payload and dimension limits. The Qt image codec validates the PNG pixel data before the application applies the new project. A failed read or write leaves the active document in place.

The original decoded image is encoded as PNG on import and retained as immutable bytes. The preview pixmap is scaled independently. Save and Save As write the retained PNG to the JSON file as Base64, with no dependency on the original image path or a sidecar file. The application compares the screenshot with its saved value when the screenshot changes. Text edits and preview resizing reuse that result.

| Limit | Maximum |
| --- | --- |
| Width or height | 8,192 pixels per side |
| Total image area | 16,777,216 pixels |
| Binary embedded PNG | 32 MiB |
| Complete `.msub` file | 48 MiB |
| Screenshot label | 1,024 characters |

Image input uses PNG-compatible decoded samples. Floating-point and CMYK inputs are rejected because PNG cannot preserve those pixel formats losslessly.

The writer flushes a temporary file in the destination directory and then calls `os.replace`. A failed replacement preserves the prior file under normal local filesystem semantics. Keep saved projects on a filesystem that supports atomic replacement. With concurrent processes, the last successful save wins.

The format can evolve to include durable object, layer, keyframe, animation curve, style, font, and media references. The eventual compiler will transform this editable model into ASS dialogue events and override tags.

## Settings and data

The Windows settings file is `%APPDATA%\Majesticsub\Majesticsub.ini`. It contains window geometry preferences and configured media dependency paths. The application reads user-selected media as input and writes projects only when the user saves.
