@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Run scripts\setup.cmd first.
    popd
    exit /b 1
)
".venv\Scripts\python.exe" "scripts\run_pytest.py" %*
set "majesticsub_exit=%errorlevel%"
popd
exit /b %majesticsub_exit%
