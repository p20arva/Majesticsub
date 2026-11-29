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

The owner will decide the Majesticsub project license.

## Future candidates

| Area | Candidates |
| --- | --- |
| ASS rendering | libass |
| Media inspection and playback | FFmpeg, FFprobe, libmpv |
| Image analysis and motion tracking | OpenCV |
| Geometry | NumPy |
| Font metadata, glyph validation, and indexing | FontTools, SQLite |
| Approved font catalog | Google Fonts, subject to per-font license preservation and permitted use |
| MKV attachments | MKVToolNix |
| Aegisub integration | Lua |

Choose candidates as their milestones require them. Review licenses for the specific builds and bundled libraries, especially FFmpeg and libmpv build configurations. Validate downloaded font rights individually and store the source and license alongside the cache entry. [FFmpeg licensing](https://ffmpeg.org/legal.html), [libass license](https://github.com/libass/libass/blob/master/COPYING), [Google Fonts FAQ](https://fonts.google.com/faq)
