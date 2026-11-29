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

## v0.0.1 verification

- Windows 10 build 19045, Python 3.12.10, PySide6 6.12.0, and pytest 9.2.0. The offscreen and native Windows runs each passed all 24 tests with zero failures and zero skips.
- Setup, test, and launch scripts ran from an isolated copy with spaces in the path. The launch check opened the native window and closed it using a test timer. Both workspaces and a loaded screenshot preview were inspected at the 960 × 660 minimum size.
- The owner reported 24 automated tests and 11 manual acceptance checks passed on Windows for commit `bfdc5cc`.
- After adding screenshot persistence, the offscreen and native Windows runs each passed all 48 tests with zero failures and zero skips. Native manual acceptance of the new persistence workflow is pending.
- After updating the test launcher, concurrent offscreen and native Windows runs each passed all 55 tests with an unusable default pytest temp path. A separate run from a checkout path containing spaces also passed all 55 tests and confirmed cleanup without creating a repository cache.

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
