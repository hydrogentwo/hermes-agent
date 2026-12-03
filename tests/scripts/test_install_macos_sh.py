"""Tests for scripts/install-macos.sh — the macOS one-command hermes + Pi-Bolt setup.

The script guards on Darwin, so the functional cases shim `uname` (and
`hermes`/`pi-bolt`) on PATH and point HERMES_HOME at a temp dir — no real
installs happen.
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "install-macos.sh"


def _run(args, env_extra=None, shim_dir=None):
    env = dict(os.environ)
    if shim_dir:
        env["PATH"] = f"{shim_dir}:{env.get('PATH', '')}"
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=60
    )


def _shim(dir_path: Path, name: str, body: str) -> None:
    p = dir_path / name
    p.write_text(f"#!/usr/bin/env bash\n{body}\n", encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture
def mac_shims(tmp_path):
    """PATH shims making the script believe it runs on macOS arm64 with hermes+pi-bolt installed."""
    shim = tmp_path / "shim"
    shim.mkdir()
    _shim(shim, "uname", 'for a in "$@"; do case "$a" in -s) echo Darwin;; -m) echo arm64;; esac; done')
    _shim(shim, "sw_vers", 'echo "15.1"')
    _shim(shim, "hermes", 'echo "hermes 1.0.0"')
    _shim(shim, "pi-bolt", 'echo "pi-bolt 1.0.0"')
    return shim


def test_script_exists_executable_with_env_bash_shebang():
    assert SCRIPT.is_file()
    assert SCRIPT.stat().st_mode & stat.S_IXUSR, "installer must be executable"
    assert SCRIPT.read_text(encoding="utf-8").splitlines()[0] == "#!/usr/bin/env bash"


def test_bash_syntax_ok():
    result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_content_invariants():
    text = SCRIPT.read_text(encoding="utf-8")
    # Pi-Bolt via the supported Homebrew tap, npm fallback
    assert "brew install opensec-git/tap/pi-bolt" in text
    assert "npm install -g --allow-scripts=pi-bolt pi-bolt" in text
    # config snippet targets the pi-bolt provider
    assert "provider: pi-bolt" in text
    # never escalates (no sudo invocation anywhere), never clobbers an existing model block
    assert "\nsudo " not in text and not text.startswith("sudo ")
    assert "grep -q '^model:'" in text
    # platform guard + dry run + help
    assert '"Darwin"' in text
    assert "--dry-run" in text
    assert "--help" in text


def test_non_macos_exits_zero_with_pointer():
    result = _run([])
    assert result.returncode == 0
    assert "only runs on macOS" in result.stdout
    assert "hermes-agent.nousresearch.com/install.sh" in result.stdout


def test_dry_run_on_macos_changes_nothing(tmp_path, mac_shims):
    home = tmp_path / "hermes-home"
    result = _run(
        ["--dry-run", "--yes"],
        env_extra={"HERMES_HOME": str(home)},
        shim_dir=mac_shims,
    )
    assert result.returncode == 0, result.stderr
    assert "dry run" in result.stdout + result.stderr
    assert not home.exists() or not (home / "config.yaml").exists()


def test_fresh_config_gets_pi_bolt_block(tmp_path, mac_shims):
    home = tmp_path / "hermes-home"
    result = _run(["--yes"], env_extra={"HERMES_HOME": str(home)}, shim_dir=mac_shims)
    assert result.returncode == 0, result.stderr
    config = (home / "config.yaml").read_text(encoding="utf-8")
    assert "provider: pi-bolt" in config
    assert "model:" in config


def test_existing_model_block_is_never_rewritten(tmp_path, mac_shims):
    home = tmp_path / "hermes-home"
    home.mkdir()
    original = "model:\n  default: gpt-5.2\n  provider: openai\n"
    (home / "config.yaml").write_text(original, encoding="utf-8")
    result = _run(["--yes"], env_extra={"HERMES_HOME": str(home)}, shim_dir=mac_shims)
    assert result.returncode == 0, result.stderr
    assert (home / "config.yaml").read_text(encoding="utf-8") == original
    assert "not touching it" in result.stdout + result.stderr


def test_idempotent_second_run(tmp_path, mac_shims):
    home = tmp_path / "hermes-home"
    env_extra = {"HERMES_HOME": str(home)}
    first = _run(["--yes"], env_extra=env_extra, shim_dir=mac_shims)
    second = _run(["--yes"], env_extra=env_extra, shim_dir=mac_shims)
    assert first.returncode == 0 and second.returncode == 0
    assert "already uses provider pi-bolt" in second.stdout
    # still exactly one model block
    config = (home / "config.yaml").read_text(encoding="utf-8")
    assert config.count("provider: pi-bolt") == 1


def test_help_prints_usage():
    result = _run(["--help"])
    assert result.returncode == 0
    assert "install-macos.sh" in result.stdout
    assert "--dry-run" in result.stdout
