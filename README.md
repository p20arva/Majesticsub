# Majesticsub

**The Visual Typesetting Assistant for Aegisub**

Majesticsub is a local-first Windows desktop companion to Aegisub. v0.0.2 adds video playback, timestamp and frame navigation, and a real libass preview to the Visual ASS Editor.

## Install and run on Windows

Install from source in a Python virtual environment. Use 64-bit Python 3.12 and open PowerShell in the repository. The scripts work from paths with spaces and run under a standard user account.

```powershell
.\scripts\setup.cmd
.\scripts\run.cmd
.\scripts\test.cmd
```

To run the same workflow directly, use these commands.

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e '.[test]'
& .\.venv\Scripts\python.exe -m majesticsub
& .\.venv\Scripts\python.exe .\scripts\run_pytest.py -ra
```

Use `py -3.12 -m venv .venv` for the first command if you launch Python through `py`.

## Video and ASS preview

Set the absolute paths to a trusted local `libmpv-2.dll` and `ffprobe.exe` under **Tools → Settings** or use the environment variables below. An FFprobe executable already on an absolute PATH entry can be discovered automatically.

```powershell
$env:MAJESTICSUB_LIBMPV = 'C:\Media Tools\mpv\libmpv-2.dll'
$env:MAJESTICSUB_FFPROBE = 'C:\Media Tools\ffmpeg\bin\ffprobe.exe'
.\scripts\run.cmd
```

In **Visual ASS Editor**, open or drop a local MKV or MP4. Use the timeline to seek, the canvas shortcuts to step, and the **ASS** menu to open or toggle a subtitle file. Projects store references to video and ASS. Configure paths and verify playback using the documented backend and synthetic demo. [Media setup, formats, and accuracy](docs/MEDIA_ENGINE.md) · [Demo ASS](examples/media-preview.ass)

## Smart Font Finder and projects

1. Switch to **Smart Font Finder** and select **Open Image**, **Paste Image**, or drop one local image file on the preview. Use `Ctrl+Shift+V` to paste an image while the workspace is active.
2. Enter your text under **Translated text**. Use **File → Save Project** to store both the text and the full-resolution screenshot in a self-contained `.msub` file. **Clear** removes the screenshot from the active project. Save to apply the removal to the file.
3. Use **Tools → Settings** to control whether the window size and position are restored across launches.

Schema 1 and 2 projects upgrade to schema 3 on the next save. The screenshot and translated text remain editable even if a referenced file is unavailable. [Project format and image limits](docs/ARCHITECTURE.md#project-format)

The scene editing tools are disabled. Font matching, analysis, ASS generation, and Aegisub integration are planned.

## Repository

| Path | Contents |
| --- | --- |
| `src/majesticsub/` | Desktop entry point, workspace widgets, project persistence, screenshot input, and settings |
| `tests/` | Project, screenshot, settings, version, and desktop startup tests |
| `scripts/` | Windows setup, launch, and test commands |
| `docs/` | Product requirements, architecture, roadmap, ASS constraints, testing, and dependencies |

- [Requirements](docs/REQUIREMENTS.md) and [roadmap](docs/ROADMAP.md)
- [Architecture](docs/ARCHITECTURE.md) and [ASS limitations](docs/ASS_LIMITATIONS.md)
- [Media engine and libass verification](docs/MEDIA_ENGINE.md)
- [Testing and Windows acceptance](docs/TESTING.md)
- [Dependencies and licensing](docs/DEPENDENCIES.md)
- [Development rules](AGENTS.md) and [changelog](CHANGELOG.md)
