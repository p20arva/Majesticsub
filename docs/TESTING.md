# Testing and Windows local acceptance

## Automated checks

Run these from the repository on Windows with 64-bit Python 3.12.

```powershell
.\scripts\setup.cmd
.\scripts\test.cmd -ra
```

By default, the launcher gives each invocation a fresh temporary directory inside `.venv`, removes its own directory after pytest exits, and disables pytest's repository cache. It forwards pytest arguments and exit codes. Simultaneous launches use separate temporary directories.

An explicit `--basetemp` takes precedence. Pytest clears that directory before using it, so reserve it for test output. The launcher leaves that directory alone after the run. Cache options such as `--lf`, `--cache-show`, `-p cacheprovider`, and `-o cache_dir=...` use pytest's cache behavior. The launcher also honors these options in `PYTEST_ADDOPTS` and pytest's configured `addopts`. [Pytest temporary directories](https://docs.pytest.org/en/stable/how-to/tmp_path.html#temporary-directory-location-and-retention) · [Pytest cache](https://docs.pytest.org/en/stable/how-to/cache.html)

To keep test output in a specified directory and use a custom cache, run this command.

```powershell
.\scripts\test.cmd -ra --basetemp ".\.venv\test output" -o "cache_dir=.venv\test cache"
```

The suite defaults to Qt's offscreen platform. Run these commands in an interactive session to use the native Windows platform.

```powershell
$env:QT_QPA_PLATFORM = 'windows'
.\scripts\test.cmd -ra
Remove-Item Env:QT_QPA_PLATFORM
```

The suite checks application startup and version consistency, settings and geometry, atomic saves, and schema 1 migration. Screenshot coverage includes full-resolution pixel and alpha round trips, Save As independence, all three import routes, edit and cancellation behavior, corrupt payloads, and safety limits. Launcher tests exercise unusable default storage, concurrent runs, cleanup after both pass and failure, explicit pytest settings, paths with spaces, and Windows batch exit codes.

## v0.0.2 media acceptance

The owner reported all 95 tests passing on Windows 11 in offscreen and native Qt, including targeted 125% and 150% runs, at the previously reviewed commit `c8db5df`. The resize fix passed 10/10 manual checks. The original media checklist passed 28/31. Keyboard shortcuts, ASS timing during play and pause, and ASS timing after seeking and stepping still require owner retesting. The owner reported nine `QFileSystemWatcher` access-denied messages after the successful offscreen summary. The native run did not report them. Their cause remains unknown.

Media unit and Qt state tests exercise FFprobe metadata, source time bases, CFR and VFR index behavior, missing and duplicate timestamps, boundaries, rounding, project migration, dirty state, and relinking without native dependencies. The optional integration tests start a real configured libmpv DLL and FFprobe. They generate color-marked video with FFmpeg, verify decoded pixels before and after seeks, and exercise real libass, external subtitle controls, frame navigation, resize, scene input, source file release, and stale session cancellation. The pytest launcher uses the same isolated storage for both test sets.

Set the DLL path in the environment for the real media tests. Use FFmpeg on PATH or an absolute `MAJESTICSUB_TEST_FFMPEG` path. The integration tests skip with a stated reason when Windows, the explicit libmpv setting, or the relevant FFmpeg capability is unavailable. Test audio uses libmpv's null sink for deterministic playback.

```powershell
$env:MAJESTICSUB_LIBMPV = 'C:\Media Tools\mpv\libmpv-2.dll'
$env:MAJESTICSUB_FFPROBE = 'C:\Media Tools\ffmpeg\bin\ffprobe.exe'
$env:MAJESTICSUB_TEST_FFMPEG = 'C:\Media Tools\ffmpeg\bin\ffmpeg.exe'
.\scripts\test.cmd -ra
$env:QT_QPA_PLATFORM = 'windows'
.\scripts\test.cmd -ra
Remove-Item Env:QT_QPA_PLATFORM
```

Generate a six-second synthetic demonstration video with the same FFmpeg installation, then open [the demo ASS](../examples/media-preview.ass).

```powershell
& $env:MAJESTICSUB_TEST_FFMPEG -f lavfi -i 'testsrc2=size=320x180:rate=24:duration=6' -f lavfi -i 'sine=frequency=440:duration=6' -c:v libx264 -pix_fmt yuv420p -c:a aac "$env:TEMP\majesticsub-demo.mp4"
.\scripts\run.cmd
```

### Windows owner checklist

- On Windows 10 and Windows 11, verify version 0.0.2, both workspaces, screenshot import, and an older schema 1 or 2 project. Confirm Smart Font Finder and Save remain usable with an absent media dependency.
- Use the native dialog and Explorer drop to open a local H.264 MP4 and H.265 MKV. Verify metadata, audible playback, A/V alignment, pause, mute, and volume. Include one VFR sample and check the time display and frame number.
- Seek using the timeline and timestamp field. After interacting with a playback button or the timeline, verify **[**, **]**, Left, Right, Space, Home, and End. Try several discrete steps while a seek is settling. Confirm arrows and brackets still edit the timestamp field normally and that media keys are inactive in Smart Font Finder and modal dialogs. Test brackets with the keyboard layouts used for editing.
- Verify the zoom menu order is Fit to window, 50%, Actual size (100%), 150%, and 200%. Check aspect, placement, and resize behavior at two window sizes and at 125% and 150% DPI.
- Open the owner's video and ASS in Majesticsub and in Aegisub. Confirm the interval before the first event is empty and check the first event's authored start and end. Repeat during play, pause and resume, forward and backward seek, previous and next frame, reload, unload and reopen, and project reopen with the stored index. Check a clip whose audio starts earlier than video if one is available.
- Save a project alongside its media, then move the project and its relative media together. Reopen, temporarily move the video and ASS out of place, and reopen again. Verify text and screenshot survive, Locate works, and changes persist only after Save. Check Save As with a destination elsewhere.
- While a video is indexing, open another video or close the app. Verify the earlier session releases the file. Try Save, Save As, New, Open, and close while a replacement video or ASS reference is still loading. Verify the status bar asks you to retry and the saved project stays intact. After success, retry and verify the new reference. Try malformed media and confirm a failed replacement preserves the previous working video and reference.
- Open a full episode and record when the first frame appears and how long indexing takes. Save during indexing and confirm the status identifies an absent validated index. Wait for the index to complete, save again, and reopen. Confirm the status reports reuse. Repeat with a renamed or copied video, and then with a different video relinked in its place. Check Save As and missing-media recovery.

See the tested backend, timing limitations and measured sample results in [Media engine](MEDIA_ENGINE.md).

### Resize and pending-reference regression

On Windows 10, the reviewed commit reached the probe's limit of 12 nested resize calls when a shown 1200 × 760 canvas with a 1920 × 1080 scene changed to 50% zoom. The stack repeated `VideoCanvas.resizeEvent`, `_apply_zoom`, and Qt scrollbar policy setters. The resize handler reset the transform and reapplied scrollbar policies while Qt was updating the viewport. The exact interaction that triggered the owner's log remains unknown. A separate probe confirmed that the reviewed Save implementation wrote the previous confirmed video reference while a replacement was in progress.

The canvas tests check that callbacks settle after window and scrollbar changes. They cover all zoom modes, maximizing and restoring, continuing to deliver frames during resize, clearing and reopening, and coordinate mapping. The real playback test also resizes and changes zoom while libmpv renders ASS over playing frames. Python exceptions reported by Qt callbacks, unraisable exceptions, and native override-error diagnostics fail these tests. Their diagnostics remain visible in the test output.

| Qt scaling | Offscreen | Native Windows |
| --- | --- | --- |
| 100%, full suite | 95 passed in 18.73 s | 95 passed in 20.33 s |
| 125%, targeted resize and playback | 3 passed in 2.07 s | 3 passed in 2.77 s |
| 150%, targeted resize and playback | 3 passed in 2.73 s | 3 passed in 2.68 s |

The full suites at that reviewed commit retained all 72 existing tests. The targeted runs selected three tests and deselected four. There were no failures or skips. The repeated canvas probe settled at resize depth one at each device pixel ratio on both Qt platforms.

To repeat the resize checks with the media dependencies configured as above, run the following from the repository root.

```powershell
foreach ($platform in @('offscreen', 'windows')) {
    $env:QT_QPA_PLATFORM = $platform
    foreach ($scale in @('1', '1.25', '1.5')) {
        $env:QT_SCALE_FACTOR = $scale
        .\scripts\test.cmd tests/test_video_canvas.py tests/test_media_integration.py -k 'video_canvas or overlay_click' -ra
        if ($LASTEXITCODE -ne 0) { throw "Resize regression failed on $platform at scale $scale" }
    }
}
Remove-Item Env:QT_SCALE_FACTOR, Env:QT_QPA_PLATFORM
.\scripts\test.cmd tests/test_pending_media.py -ra
```

### Development verification

The updated suite retained all 95 prior tests and added 24. Each full run with the configured backend passed all ten real-media integration cases. No Qt callback errors or watcher access-denied warnings appeared in the runs below.

| Windows 10 run | Offscreen Qt | Native Windows Qt |
| --- | --- | --- |
| Full suite at 100% | 119 passed in 31.21 s | 119 passed in 33.80 s |
| Targeted resize, playback, and keys at 100% | 4 passed in 3.07 s | 4 passed in 3.56 s |
| Targeted at 125% | 4 passed in 3.04 s | 4 passed in 3.63 s |
| Targeted at 150% | 4 passed in 3.19 s | 4 passed in 3.49 s |
| Without configured media dependencies | 109 passed, 10 real-media skips in 14.31 s | — |

For the final owner-acceptance follow-up, use the media paths from setup above. Run from the repository root.

```powershell
foreach ($platform in @('offscreen', 'windows')) {
    $env:QT_QPA_PLATFORM = $platform
    $env:QT_SCALE_FACTOR = '1'
    .\scripts\test.cmd -ra --tb=short
    if ($LASTEXITCODE -ne 0) { throw "Full test run failed on $platform" }
    foreach ($scale in @('1', '1.25', '1.5')) {
        $env:QT_SCALE_FACTOR = $scale
        .\scripts\test.cmd tests/test_video_canvas.py tests/test_media_integration.py -k 'video_canvas or overlay_click or keyboard_shortcuts' -ra --tb=short
        if ($LASTEXITCODE -ne 0) { throw "Targeted run failed on $platform at scale $scale" }
    }
}
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_SCALE_FACTOR = '1'
Remove-Item Env:MAJESTICSUB_LIBMPV, Env:MAJESTICSUB_FFPROBE, Env:MAJESTICSUB_TEST_FFMPEG
.\scripts\test.cmd -ra --tb=short
```

The real suite checks decoded pixels and timestamps, project Save and Save As, and confirms that a saved index skips decoded indexing after reopen or relocation. A same-path replacement and corrupt cache trigger a fresh job. The timing fixture reproduces a subtitle visibility mismatch at authored 5.00 seconds on the reviewed code with audio starting two seconds before video. Independent FFmpeg/libass comparisons use the first decoded video frame as time zero, using `setpts=PTS-STARTPTS,ass=timing.ass`. Coverage includes zero, five-second, and 30.05-second first events, gaps, overlapping and animated events, offset MP4, and VFR MKV with negative audio pre-roll. A synthetic Matroska attempt with negative displayed video timestamps produced frames without PTS on FFprobe 7.1.1, so negative video ticks are verified at the index layer only. The owner's media, physical keyboard layouts, and the Aegisub desktop comparison remain for retesting.

#### Earlier media-engine development results

| Windows 10 run | Passed | Failed | Skipped | Time |
| --- | ---: | ---: | ---: | ---: |
| Offscreen Qt with the configured backend | 72 | 0 | 0 | 15.52 s |
| Native Windows Qt with the configured backend | 72 | 0 | 0 | 16.82 s |
| Offscreen Qt with no DLL configured | 67 | 0 | 5 | 8.97 s |
| Native Qt at 150% scaling, targeted placement and overlay test | 1 | 0 | 0 | 2.00 s |

All 55 foundation regressions ran in these earlier full suites. The five skips were real media integration cases. The earlier DPI run selected the placement and overlay case.

## v0.0.1 owner acceptance

The owner approved v0.0.1 at commit `bc69a2ddd3c4ca327b5aac615fd4bac4c8602324`.

| Owner check | Result |
| --- | --- |
| Initial manual acceptance | 11/11 passed |
| Screenshot persistence acceptance, including automated verification | 12/12 passed |
| Offscreen regression | 55 passed in 7.48 seconds |
| Native Windows regression | 55 passed in 8.16 seconds, exit code 0 |

Neither regression run reported failed or skipped tests. Screenshot acceptance covered embedding, transparency, clipboard paste, drag and drop, reopening after the source file was removed, Save As, Clear, unsaved changes, and schema 1 compatibility.

The owner used `scripts\test.cmd -ra` with its default storage settings. The post-run inspection found only the pre-existing `pytest-screenshot-offscreen` and `pytest-screenshot-windows` directories. No new per-invocation directories remained.

The owner observed six `QFileSystemWatcher` access-denied warnings after the successful offscreen test summary. They did not recur in the owner's native Windows run. Their cause remains unconfirmed.

## v0.0.1 release regression

The release reruns used Windows 10 build 19045, Python 3.12.10, PySide6 6.12.0, and pytest 9.2.0.

| Qt mode | Passed | Failed | Skipped | Time | Exit code |
| --- | ---: | ---: | ---: | ---: | ---: |
| Offscreen | 55 | 0 | 0 | 8.67 s | 0 |
| Native Windows | 55 | 0 | 0 | 10.15 s | 0 |

The release reruns did not emit the reported watcher warnings. Only the two pre-existing pytest directories remained after both runs ended. Earlier launcher checks also passed with an unusable default pytest temp path and from a checkout path containing spaces.

## v0.0.1 Windows acceptance checklist

- Run setup, launch, and tests as a standard user from a directory whose name contains spaces. Repeat acceptance on Windows 10 and Windows 11.
- Confirm the main window and **Help → About Majesticsub** show v0.0.1. Switch workspaces using both tabs and the **View** menu. Resize the window and check the preview, properties, layers, and timeline remain usable. Confirm the editor tools and playback controls are disabled.
- Open a PNG or JPG from **Smart Font Finder**, paste a screenshot from the Windows clipboard, and drag a file from Explorer onto the preview. Try an invalid image. Verify the error leaves the last valid preview in place and **Clear** resets it.
- Enter translated text and import a screenshot. Use **Save Project** and **Save Project As** to create two files. Move the source image, reopen each project, and verify the text, image, dimensions, and label. Repeat with a pasted screenshot.
- Clear the screenshot in the copy and verify that the title marks it as modified. Reopen before saving to recover the image. Clear again, save, and verify the image is gone from the copy and still present in the original.
- With unsaved text and a replaced screenshot, try **New Project**, **Open Project**, and closing the window. Exercise **Save**, **Discard**, and **Cancel**. Confirm that cancelling Save As or opening a corrupt project preserves both edits.
- Open a schema 1 project and verify that its text loads with an empty screenshot. Save and verify that it opens as schema 2.
- Move and resize the window, close it, and start it again. In **Tools → Settings**, disable **Remember window size and position**, then restart to verify that geometry is no longer restored.

## GitHub Actions

The foundation uses local tests. If a workflow is added later, use one Linux job for platform-independent and offscreen Qt tests, cache downloads where beneficial, cancel superseded runs, set a short timeout, and avoid duplicate triggers. Run the Windows checklist locally without a standing Windows matrix.
