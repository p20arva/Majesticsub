# Changelog

## 0.0.2 — Media Engine and libass Rendering

- Added local MKV and MP4 playback and audio controls using libmpv, with a composited Qt scene for video and future interactive overlays.
- Added FFprobe media inspection, timestamp seeking, and forward and backward frame navigation backed by decoded presentation timestamps.
- Added external ASS open, reload, visibility, and unload with libass rendering on playback and paused frames.
- Added schema 3 video and ASS references, missing media relinking, and schema 1 and 2 migration.
- Added synthetic media integration tests and a reproducible ASS preview script.
- Stabilized canvas resizing and zoom transitions across Qt scrollbar thresholds.
- Kept project actions from saving stale media references while a replacement or ASS unload is in progress.

## 0.0.1 — Project Foundation

- Added a dark Windows desktop shell with Visual ASS Editor and Smart Font Finder workspaces.
- Added local file, clipboard, and drag-and-drop screenshot previews.
- Added versioned `.msub` projects with translated text, embedded lossless PNG screenshots, unsaved-change prompts, schema validation, and atomic replacement on save.
- Added schema 2 with support for opening schema 1 and upgrading it on save.
- Added per-user settings and window geometry persistence.
- Added Python packaging, Windows development scripts, automated tests, and foundation documentation.
- Isolated Windows pytest runs in per-invocation temporary directories and made the repository cache opt-in through pytest options.
- Completed Windows owner acceptance for the foundation and screenshot persistence. [Acceptance and regression results](docs/TESTING.md#v001-owner-acceptance)
