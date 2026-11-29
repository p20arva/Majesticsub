# Testing and Windows local acceptance

## Automated checks

Run these from the repository on Windows with 64-bit Python 3.12.

```powershell
.\scripts\setup.cmd
.\scripts\test.cmd -ra
```

The suite defaults to Qt's offscreen platform. Run these commands in an interactive session to use the native Windows platform.

```powershell
$env:QT_QPA_PLATFORM = 'windows'
.\scripts\test.cmd -ra
Remove-Item Env:QT_QPA_PLATFORM
```

The suite checks application and packaging version consistency, blank projects, Unicode round trips, corrupted inputs, unsupported schema versions, and preservation of an existing file after a failed save. Desktop coverage includes application startup, workspace switching, unsaved-change actions, per-user settings persistence with isolated files, and geometry restoration. Screenshot coverage includes image decoding, invalid inputs, clipboard MIME data, local file URLs, and a synthetic Qt drop event. Tests use temporary project, image, and settings files.

## v0.0.1 verification

- Windows 10 build 19045, Python 3.12.10, PySide6 6.12.0, and pytest 9.2.0. The offscreen and native Windows runs each passed all 24 tests with zero failures and zero skips.
- Setup, test, and launch scripts ran from an isolated copy with spaces in the path. The launch check opened the native window and closed it using a test timer. Both workspaces and a loaded screenshot preview were inspected at the 960 × 660 minimum size.
- Windows 11, the real Windows clipboard and Explorer drag and drop, and native file dialog interaction remain in the local acceptance checklist.

## Windows acceptance checklist

- Run setup, launch, and tests as a standard user from a directory whose name contains spaces. Repeat acceptance on Windows 10 and Windows 11.
- Confirm the main window and **Help → About Majesticsub** show v0.0.1. Switch workspaces using both tabs and the **View** menu. Resize the window and check the preview, properties, layers, and timeline remain usable. Confirm the editor tools and playback controls are disabled.
- Open a PNG or JPG from **Smart Font Finder**, paste a screenshot from the Windows clipboard, and drag a file from Explorer onto the preview. Try an invalid image. Verify the error leaves the last valid preview in place and **Clear** resets it.
- Enter translated text, choose **Save Project**, then **Save Project As** with a name containing spaces. Reopen both files and verify the saved text. Open a malformed or unsupported `.msub` and verify that it leaves the visible document intact.
- With unsaved text, try **New Project**, **Open Project**, and closing the window. Exercise **Save**, **Discard**, and **Cancel**. Confirm that cancelling a Save As dialog leaves the unsaved text in place.
- Move and resize the window, close it, and start it again. In **Tools → Settings**, disable **Remember window size and position**, then restart to verify that geometry is no longer restored.

## GitHub Actions

The foundation uses local tests. If a workflow is added later, use one Linux job for platform-independent and offscreen Qt tests, cache downloads where beneficial, cancel superseded runs, set a short timeout, and avoid duplicate triggers. Run the Windows checklist locally without a standing Windows matrix.
