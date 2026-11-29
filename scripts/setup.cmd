@echo off
setlocal
pushd "%~dp0.." || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    python -c "import sys; raise SystemExit(sys.version_info[:2] != (3, 12))" >nul 2>&1
    if errorlevel 1 (
        py -3.12 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 (
        echo Could not create the virtual environment. Install 64-bit Python 3.12 first.
        popd
        exit /b 1
    )
)
".venv\Scripts\python.exe" -m pip install -e ".[test]"
set "majesticsub_exit=%errorlevel%"
popd
exit /b %majesticsub_exit%
