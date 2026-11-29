"""Run pytest with temporary storage owned by this launcher invocation."""

import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

CACHE_FLAGS = {
    "--cache-clear", "--cache-show",
    "--lf", "--last-failed", "--ff", "--failed-first",
    "--nf", "--new-first", "--lfnf", "--last-failed-no-failures",
    "--sw", "--stepwise", "--sw-skip", "--stepwise-skip", "--sw-reset", "--stepwise-reset",
}
CACHE_PLUGINS = {"cacheprovider", "_pytest.cacheprovider", "stepwise", "_pytest.stepwise"}


class LauncherDefaults:
    def __init__(self, cleanup: ExitStack) -> None:
        self.cleanup = cleanup

    @pytest.hookimpl(tryfirst=True)
    def pytest_load_initial_conftests(self, early_config, parser, args) -> None:
        # At this point pytest has already combined config addopts, PYTEST_ADDOPTS and the CLI.
        options = parser.parse_known_args(args)
        if options.basetemp is None:
            venv_dir = (Path(__file__).resolve().parents[1] / ".venv").resolve()
            temp_dir = self.cleanup.enter_context(
                TemporaryDirectory(prefix="pytest-", dir=venv_dir, ignore_cleanup_errors=True)
            )
            # Pytest may recreate the child directory. The launcher owns its parent.
            args[:0] = ["--basetemp", str(Path(temp_dir) / "fixtures")]

        manager = early_config.pluginmanager
        if not manager.hasplugin("cacheprovider"):
            return
        option_args = args[:args.index("--")] if "--" in args else args
        cache_requested = (
            any(arg.partition("=")[0] in CACHE_FLAGS for arg in option_args)
            or any(name.strip() in CACHE_PLUGINS for name in (options.plugins or ()))
            or any(
                setting.partition("=")[0].strip() == "cache_dir"
                for setting in (options.override_ini or ())
            )
            or early_config.getini("cache_dir") != ".pytest_cache"
        )
        if not cache_requested:
            manager.set_blocked("cacheprovider")
            manager.set_blocked("stepwise")  # Stepwise requires the cache provider.


def main() -> int:
    with ExitStack() as cleanup:
        return pytest.main(sys.argv[1:], plugins=[LauncherDefaults(cleanup)])


if __name__ == "__main__":
    # Keep the same project import path as python -m pytest.
    sys.path.insert(0, str(Path.cwd()))
    raise SystemExit(main())
