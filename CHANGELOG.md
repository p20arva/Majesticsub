# Changelog

## 0.0.1 — Project Foundation

- Added a dark Windows desktop shell with Visual ASS Editor and Smart Font Finder workspaces.
- Added local file, clipboard, and drag-and-drop screenshot previews.
- Added versioned `.msub` projects with translated text, embedded lossless PNG screenshots, unsaved-change prompts, schema validation, and atomic replacement on save.
- Added schema 2 with support for opening schema 1 and upgrading it on save.
- Added per-user settings and window geometry persistence.
- Added Python packaging, Windows development scripts, automated tests, and foundation documentation.
- Isolated Windows pytest runs in per-invocation temporary directories and made the repository cache opt-in through pytest options.
- Completed Windows owner acceptance for the foundation and screenshot persistence. [Acceptance and regression results](docs/TESTING.md#v001-owner-acceptance)
