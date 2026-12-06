import os
import subprocess
import sys

import netpulse as n

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args, **kw):
    env = dict(os.environ, NETPULSE_HOME=os.path.join(ROOT, ".pytest_cli_home"), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, os.path.join(ROOT, "netpulse.py"), *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=60, env=env, stdin=subprocess.DEVNULL, **kw)


def test_version():
    r = run("--version")
    assert r.returncode == 0 and r.stdout.strip() == "netpulse " + n.VERSION


def test_help_lists_the_main_options():
    r = run("--help")
    assert r.returncode == 0
    for opt in ("--eco", "--log", "--theme", "--daily-cap-gb", "--no-store", "--no-public-ip", "--list-themes", "--once", "--json"):
        assert opt in r.stdout


def test_list_themes():
    r = run("--list-themes")
    assert r.returncode == 0 and "dracula" in r.stdout and "paper" in r.stdout


def test_refuses_to_run_without_a_terminal():
    r = run("--no-public-ip")
    assert r.returncode == 1 and "interactive terminal" in r.stdout
    assert not os.path.exists(os.path.join(ROOT, ".pytest_cli_home"))


def test_rejects_bad_targets_format():
    r = run("--targets", "1.1.1.1:notaport")
    assert r.returncode in (1, 2)


def test_version_is_consistent_across_the_repo():
    import re
    toml = open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8").read()
    assert re.search(r'^version = "%s"' % re.escape(n.VERSION), toml, re.M)
    assert ("## [%s]" % n.VERSION) in open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
