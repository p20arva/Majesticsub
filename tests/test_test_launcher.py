import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from textwrap import dedent

import pytest

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def launcher_project(tmp_path):
    project = tmp_path / "project with spaces"
    scripts = project / "scripts"
    scripts.mkdir(parents=True)
    shutil.copyfile(REPO / "scripts/run_pytest.py", scripts / "run_pytest.py")
    (project / ".venv").mkdir()
    (project / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")

    unusable_temp = project / "unusable temp root"
    unusable_temp.write_text("A file cannot be used as a temp directory.", encoding="utf-8")
    env = {
        **os.environ,
        "PYTEST_DEBUG_TEMPROOT": str(unusable_temp),
        "PYTEST_ADDOPTS": "",
        "PYTEST_PLUGINS": "",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    return project, env


def invoke(project, env, *args):
    return subprocess.run(
        [sys.executable, str(project / "scripts/run_pytest.py"), *args],
        cwd=project, env=env, capture_output=True, text=True, timeout=30,
    )


def test_launcher_parallel_defaults_and_exit_codes(launcher_project):
    project, env = launcher_project
    unrelated = project / ".venv" / "pytest-unrelated"
    unrelated.mkdir()
    (unrelated / "keep.txt").write_text("keep", encoding="utf-8")
    (project / "test_parallel.py").write_text(dedent("""
        import os
        import time

        def test_probe(tmp_path, tmp_path_factory, pytestconfig):
            assert not pytestconfig.pluginmanager.hasplugin("cacheprovider")
            run = os.environ["MAJESTICSUB_TEST_RUN"]
            assert tmp_path.is_dir()
            project = pytestconfig.rootpath
            (project / f"{run}.txt").write_text(str(tmp_path_factory.getbasetemp()), encoding="utf-8")
            other = project / ("fail.txt" if run == "pass" else "pass.txt")
            deadline = time.monotonic() + 10
            while not other.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert other.exists(), "Both independent runs should reach the test"
            assert run == "pass", "intentional probe failure"
    """), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=2) as pool:
        passed, failed = pool.map(
            lambda run: invoke(project, {**env, "MAJESTICSUB_TEST_RUN": run}, "-ra", "test_parallel.py"),
            ("pass", "fail"),
        )
    assert passed.returncode == 0, passed.stdout + passed.stderr
    assert failed.returncode == 1, failed.stdout + failed.stderr
    assert "intentional probe failure" in failed.stdout
    paths = [Path((project / f"{run}.txt").read_text(encoding="utf-8")) for run in ("pass", "fail")]
    assert paths[0] != paths[1]
    assert all(path.is_relative_to(project / ".venv") and not path.parent.exists() for path in paths)
    assert not (project / ".pytest_cache").exists()
    assert list((project / ".venv").iterdir()) == [unrelated]
    assert (unrelated / "keep.txt").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("option_source", ["separate", "attached", "environment", "configuration"])
def test_launcher_honors_explicit_temp_and_cache(launcher_project, option_source):
    project, env = launcher_project
    base = project / "explicit test temp"
    cache = project / "explicit test cache"
    venv = project / ".venv"
    venv.rmdir()
    venv.write_text("Automatic temporary storage is unavailable.", encoding="utf-8")
    (project / "test choices.py").write_text(dedent("""
        def test_choices(tmp_path_factory, pytestconfig):
            base = tmp_path_factory.getbasetemp()
            assert base == pytestconfig.rootpath / "explicit test temp"
            (base / "result.txt").write_text("retain this", encoding="utf-8")
            pytestconfig.cache.set("probe/value", 42)
    """), encoding="utf-8")
    option_text = f'--basetemp "{base.as_posix()}" -o "cache_dir={cache.as_posix()}"'
    args = []
    if option_source == "separate":
        args = ["--basetemp", str(base), "-o", f"cache_dir={cache}"]
    elif option_source == "attached":
        args = [f"--basetemp={base}", f"--override-ini=cache_dir={cache}"]
    elif option_source == "environment":
        env["PYTEST_ADDOPTS"] = option_text
    else:
        (project / "pytest.ini").write_text(f"[pytest]\naddopts = {option_text}\n", encoding="utf-8")

    result = invoke(project, env, *args, "-ra", "test choices.py::test_choices")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (base / "result.txt").read_text(encoding="utf-8") == "retain this"
    assert (cache / "v/probe/value").read_text(encoding="utf-8").strip() == "42"
    assert not (project / ".pytest_cache").exists()
    assert venv.is_file()


def test_launcher_respects_cache_plugin_and_cache_flags(launcher_project):
    project, env = launcher_project
    (project / "test_cache.py").write_text(dedent("""
        def test_cache(pytestconfig):
            pytestconfig.cache.set("probe/retained", "existing value")
    """), encoding="utf-8")
    result = invoke(project, env, "-p", "cacheprovider")
    assert result.returncode == 0, result.stdout + result.stderr
    result = invoke(project, env, "--cache-show=probe/*")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "existing value" in result.stdout

    (project / "test_cache.py").write_text(dedent("""
        def test_cache_disabled(pytestconfig):
            assert not pytestconfig.pluginmanager.hasplugin("cacheprovider")
    """), encoding="utf-8")
    result = invoke(project, env, "-p", "no:cacheprovider")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (project / ".pytest_cache" / "v/probe/retained").is_file()


@pytest.mark.skipif(sys.platform != "win32", reason="The batch entry point requires Windows")
def test_windows_batch_forwards_arguments_and_exit_code(launcher_project):
    project, env = launcher_project
    probe = project / "test batch probe.py"
    probe.write_text("def test_selected():\n    assert False\n", encoding="utf-8")
    base = project / "batch test temp"
    batch_args = subprocess.list2cmdline([
        str(REPO / "scripts/test.cmd"), "--basetemp", str(base), "-ra", str(probe) + "::test_selected",
    ])
    # cmd /s strips the outer pair, preserving the quotes on each argument.
    command = f'{subprocess.list2cmdline([os.environ["COMSPEC"], "/d", "/s", "/c"])} "{batch_args}"'
    result = subprocess.run(
        command, cwd=project, env=env, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "1 failed" in result.stdout and "test_selected" in result.stdout
