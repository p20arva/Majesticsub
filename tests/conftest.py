import os
import sys
import traceback

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication([])


@pytest.fixture
def qt_callback_guard(monkeypatch, capfd):
    """Turn Qt/PySide callback errors into test failures and preserve the diagnostics."""
    reported = []
    excepthook, unraisablehook = sys.excepthook, sys.unraisablehook

    def record_exception(kind, value, stack):
        reported.append("".join(traceback.format_exception(kind, value, stack)))
        excepthook(kind, value, stack)

    def record_unraisable(args):
        reported.append("".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
        unraisablehook(args)

    monkeypatch.setattr(sys, "excepthook", record_exception)
    monkeypatch.setattr(sys, "unraisablehook", record_unraisable)
    yield
    out, err = capfd.readouterr()
    sys.stdout.write(out)
    sys.stderr.write(err)
    assert not reported, "\n".join(reported)
    for diagnostic in ("Error calling Python override", "RecursionError", "SystemError:", "Windows fatal exception"):
        assert diagnostic not in err, err
