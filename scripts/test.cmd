@echo off
setlocal
pushd "%~dp0.." || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run scripts\setup.cmd first.
    popd
    exit /b 1
)
".venv\Scripts\python.exe" -m pytest %*
set "majesticsub_exit=%errorlevel%"
popd
exit /b %majesticsub_exit%
