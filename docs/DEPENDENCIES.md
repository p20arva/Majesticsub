# Dependencies and packaging

## Foundation

| Dependency | Role | Licensing reference |
| --- | --- | --- |
| Python 3.12 | Runtime and standard library | [Python license](https://docs.python.org/3.12/license.html) |
| PySide6-Essentials and Shiboken6 | Qt Core, Gui, and Widgets bindings and supporting runtime | [PySide6-Essentials package](https://pypi.org/project/PySide6-Essentials/), [Qt licensing](https://doc.qt.io/qt-6/licensing.html) |
| setuptools | Build backend | [Package metadata](https://pypi.org/project/setuptools/) |
| pytest | Development and tests | [MIT license](https://docs.pytest.org/en/stable/license.html) |

The Essentials wheel includes the Qt Widgets modules and leaves out the separate Qt Addons wheel. The version range stays within Qt branches whose published configuration includes Windows 10 1809 or newer on x64 and Windows 11. [Qt 6.12 supported platforms](https://doc.qt.io/qt-6.12/supported-platforms.html)

Run the foundation from a virtual environment. Before bundling a standalone executable, inventory the actual Qt libraries, plugins, Shiboken components, and their terms. Confirm the selected license route, preserve the applicable notices, and fulfill any corresponding-source and library replacement obligations. Evaluate installer size, Qt platform and image plugins, and startup on clean Windows 10 and 11 systems. Qt's own deployment tool is a packaging candidate. [Qt LGPL terms](https://doc.qt.io/qt-6/lgpl.html), [Qt for Python deployment](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html)

## Optional local media tools

| Dependency | Purpose | Licensing |
| --- | --- | --- |
| libmpv client API 2 with software render support and libass | Playback, audio, video frames, and external ASS preview | Review the selected build's LGPL or GPL and component notices |
| FFprobe | Metadata and asynchronous presentation timestamp indexing | Check the selected FFmpeg build configuration for applicable LGPL or GPL terms |
| FFmpeg with the `ass` filter | Synthetic integration fixtures and independent libass reference | Check encoder and filter availability in the selected build |

Choose trusted, compatible local binaries and configure their paths in the application. The first-party CI artifact used for development is documented with its SHA-256. Qt Multimedia and FFmpeg command-line playback were evaluated for this milestone. FFmpeg itself is optional for end users. [Media setup](MEDIA_ENGINE.md) · [mpv Windows build sources](https://mpv.io/installation/) · [FFmpeg licensing](https://ffmpeg.org/legal.html) · [libass license](https://github.com/libass/libass/blob/master/COPYING)

The owner will decide the Majesticsub project license.

## Future candidates

| Area | Candidates |
| --- | --- |
| Image analysis and motion tracking | OpenCV |
| Geometry | NumPy |
| Font metadata, glyph validation, and indexing | FontTools, SQLite |
| Approved font catalog | Google Fonts, subject to per-font license preservation and permitted use |
| MKV attachments | MKVToolNix |
| Aegisub integration | Lua |

Choose candidates as their milestones require them. Review licenses for the specific builds and bundled libraries, especially FFmpeg and libmpv build configurations. Validate downloaded font rights individually and store the source and license alongside the cache entry. [FFmpeg licensing](https://ffmpeg.org/legal.html), [libass license](https://github.com/libass/libass/blob/master/COPYING), [Google Fonts FAQ](https://fonts.google.com/faq)
