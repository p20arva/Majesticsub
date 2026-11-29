# Media engine

## Feasibility inputs

The released baseline is `eb1988b3c7ce01c66662bbeeed8d93d9cbcff3f3`. The Windows development host already has FFprobe and FFmpeg 7.1.1. Its FFmpeg configuration includes libass. The application's Qt Essentials installation provides Qt Widgets. Qt Multimedia would require the separate Qt Addons package.

The libmpv feasibility check uses the first-party mpv Windows x64 LGPL CI artifact `libmpv-v0.42.0-dev-g6a9819831-46259886005-x86_64-w64-mingw32-lgpl.zip`. Its published SHA-256 is `ad1eb1015daaf7b2052671d5ea2e96f08ca4b6cd36420f98b35f421ff74ee585`. This is a portable development input. The application uses explicitly configured local binaries and does not download dependencies. Review the archive's component notices and build configuration before any redistribution. [mpv installation and Windows builds](https://mpv.io/installation/) · [First-party CI release](https://github.com/mpv-player/mpv/releases/tag/git-release)

## Backend decision

| Candidate | Evaluation |
| --- | --- |
| libmpv native child-window embedding | Uses mpv's playback clock and audio output. A separate native video window complicates Qt scene stacking, selection handles, and mouse input. |
| libmpv software render API | Selected. The Windows x64 feasibility probe rendered MP4 and MKV into application-owned memory and identified forward and backward seeks by decoded pixel color. libmpv supplies the A/V clock, audio output, and libass. A Qt scene item displays the result below interactive items. |
| FFmpeg and FFprobe | FFprobe supplies stream metadata and exact source PTS ticks. FFmpeg CLI separately generated sample media and rendered the independent ASS reference. Using the CLI for live playback would also need an audio sink and an application-managed A/V clock. |
| Qt Multimedia | Evaluated against upstream APIs. `QVideoSink` can deliver frames and Qt Multimedia supplies an audio pipeline. It would require Qt Addons here, plus a solution for libass and verified PTS stepping. Its playback was not run on this host. |
| Direct libass | An appropriate future option for independent rendering of editable scene elements. The selected libmpv build already composites external ASS at the video clock and reports the renderer version. |

Software composition keeps input, aspect fit, zoom, and scene coordinates in Qt. The video item accepts no mouse buttons. Tests place a higher-Z scene item over video and exercise its mouse handler. Actual size maps each displayed video pixel to one physical screen pixel using Qt's device pixel ratio. Video coordinates are square-pixel, display-oriented scene coordinates. They describe the visible preview after aspect correction, independently of the coded raster dimensions. The software preview surface is capped at 1920 × 1080 while the scene retains the display dimensions. [libmpv render API](https://github.com/mpv-player/mpv/blob/master/include/mpv/render.h) · [Qt Multimedia overview](https://doc.qt.io/qt-6/multimediaoverview.html)

Scrollbar policies change only when switching between Fit and fixed zoom. A single queued update applies the resulting absolute transform after Qt settles the viewport. Fit uses the settled viewport and current video bounds. Fixed zoom uses the viewport's device pixel ratio and lets Qt handle scrollbar visibility. [Qt graphics view and resize recursion](https://doc.qt.io/qt-6/qgraphicsview.html#fitInView)

The first automated run with the CI build exposed Windows exception `0xe24c4a02` while mpv's built-in Lua UI was enabled. `load-scripts=no` covers user scripts. The application also disables the built-in console, stats, positioning, selection, command menu, context menu, and auto profiles before initialization. The follow-up integration run passed with Python's fault handler enabled. The app also disables automatic companion files, external references, embedded fonts, and automatic subtitle tracks. FFprobe uses a local file protocol allowlist and accepted container demuxers. [mpv script options](https://mpv.io/manual/stable/#options-load-scripts) · [Upstream Windows embedding report](https://github.com/jaseg/python-mpv/issues/305)

## Windows setup

1. Run `scripts\setup.cmd` with 64-bit Python 3.12.
2. Get a trusted Windows x64 build of libmpv with client API 2, software rendering and libass. Get `ffprobe.exe` from a trusted local FFmpeg distribution. Leave binaries outside the source and media directories. The existing FFprobe 7.1.1 full build and the CI DLL above were used here.
3. In **Tools → Settings**, browse to the absolute DLL and FFprobe paths. Alternatively, use the environment variables below. A configured Settings path takes precedence over the matching environment variable. FFprobe can also be found on absolute entries of the existing PATH.

```powershell
.\scripts\setup.cmd
$env:MAJESTICSUB_LIBMPV = 'C:\Media Tools\mpv\libmpv-2.dll'
$env:MAJESTICSUB_FFPROBE = 'C:\Media Tools\ffmpeg\bin\ffprobe.exe'
.\scripts\run.cmd
```

The DLL and FFprobe are opened only when video is requested. A missing or incompatible dependency produces a media error with setup guidance. Smart Font Finder and project actions still work. The app uses a user-selected DLL with the Windows loader's restricted search flags and starts FFprobe in its installed directory. The source distribution includes neither runtime binary. [Licensing and packaging](DEPENDENCIES.md)

## Timing and formats

FFprobe reads MKV and MP4 stream metadata and emits decoded frame PTS in presentation order. The app retains integer ticks and a rational stream time base. Libmpv plays with its source timestamps. The displayed playback clock subtracts the container start timestamp, with stream start and then zero as fallbacks when it is missing. The app sets libmpv's external subtitle delay to that same origin so ASS event time follows the media-relative clock. The timestamp input accepts seconds, minutes and seconds, or hours, minutes and seconds, with up to nine fractional digits. The clock rounds to milliseconds for display.

Frame numbers are one-based. Nominal and average FPS are metadata labels. Frame selection uses actual PTS, comparing the rendered player's time with indexed ticks within the smaller of half a tick or 0.25 ms. A timestamp seeks to the first indexed frame at or after the requested time. An indexed request beyond the end selects the last frame. Before indexing covers the requested time, the player performs a high-resolution timestamp seek and frame identity is displayed only when it can be matched. First, previous, next, and last pause before seeking. Last becomes available after the index completes. Timeline dragging changes the displayed target, and release commits a seek. Rapid requests retain one latest pending target.

The initial FFprobe job reads bounded metadata and the first frame displays before decoded indexing starts. Indexing is cancellable and capped at one million frames or 15 minutes. Missing, duplicate, or decreasing PTS and a mismatch between the FFprobe stream and libmpv's active video track disable indexed navigation. A seek that cannot confirm the selected frame shows an explicit message. A complete full-length episode index was not measured here. The source media stays on disk and can be renamed after closing in the integration tests.

| Container and codecs | Observed behavior |
| --- | --- |
| MP4, H.264 and AAC | CFR sample with a non-zero start. Source ticks remained spaced at 100 ms. Verified both directions and first and last color markers. |
| MKV, H.265 and Opus | VFR sample retained its authored intervals. Verified both directions by decoded pixels. The fixture included an embedded ASS track and an attachment. The embedded track stayed deselected. |
| MKV, AV1 and Opus | VFR sample decoded and verified in both directions with the tested build. |

Audio synchronization tests used libmpv's null sink to verify decoded audio, playback progression, and the reported A/V clock. A separate native Windows run verified WASAPI with an AAC sample and mute enabled. Listening and synchronization on the owner's speakers remain part of acceptance. The development host was Windows 10 build 19045 with Python 3.12.10 and PySide6 6.12.0. Windows 11 has a local acceptance procedure and was not available for execution. [Windows acceptance and test commands](TESTING.md#v002-media-acceptance)

## ASS rendering

[The demo ASS file](../examples/media-preview.ass) has a fixed PlayRes of 320 × 180. Its short vector event covers an exact event start and end test. Later events exercise position, move, X/Y and Z rotation, scale, transforms, fades, rectangular and vector clips, and font fallback. Test fonts come from the operating system.

The selected build reported `mpv v0.42.0-dev-g6a9819831`, internal FFmpeg `git-2026-11-29-bfce5ca`, and libass API `0x1705000`, source `21b5a54fceff49c126c201d4b51c6445287a5072`. FFprobe reported `7.1.1-full_build-www.gyan.dev`. The independent renderer was FFmpeg 7.1.1 with libass source `0.17.3-79-g1b699559025185e34d21a24cac477ca360cb917d`. At 160 × 90 the independent test compares the vector event's changed-pixel bounds within one video pixel. Differences in YUV conversion, font selection, libass revision, and font provider can change other pixels. The test for the missing demo font observes libass's font selection log. The app never claims pixel identity with other players or Aegisub builds.

## Measurements

One native Qt run on the Windows 10 development host used a six-second 1280 × 720 H.264/AAC sample at 24000/1001 FPS. These are single-run observations, not performance targets.

| Measurement | Observed |
| --- | ---: |
| Python imports through the shown main window | 1,041 ms |
| Video open through first decoded frame | 468 ms |
| Video open through 144 indexed timestamps | 748 ms |
| Decoded seek to frame 49 | 47 ms |
| App working set before and during playback | 73.6 MiB / 172.3 MiB |
| Peak app working set | 175.8 MiB |
| WASAPI A/V clock difference sample | +0.047 ms |

Peak working set covers the Python, Qt, and in-process libmpv code and excludes the separate FFprobe process. Software playback at larger sizes, different codecs, or slower machines may drop frames. Playback position, volume, and preview settings are session state.
