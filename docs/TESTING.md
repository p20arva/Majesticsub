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

## Windows acceptance checklist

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
