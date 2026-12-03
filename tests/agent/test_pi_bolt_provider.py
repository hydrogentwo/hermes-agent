"""Tests for the bundled ``pi-bolt`` model-provider plugin.

Pins the registration seam: the plugin is discovered from
``plugins/model-providers/pi-bolt/``, resolves by name and aliases, and supplies
its RPC client through ``create_client()`` — no live binary or network needed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import providers as _providers
from agent.pi_bolt_backend import PiBoltClient

REPO = Path(__file__).resolve().parents[2]
PLUGIN_DIR = REPO / "plugins" / "model-providers" / "pi-bolt"


@pytest.fixture
def discovered():
    _providers._discover_providers()
    yield
    # discovery is cached; nothing to restore (we only added a bundled plugin)


def test_plugin_yaml_present():
    import hermes_yaml as yaml

    meta = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"))
    assert meta["kind"] == "model-provider"
    assert "pi-bolt" in meta["name"]


def test_profile_registered_by_name_and_aliases(discovered):
    for name in ("pi-bolt", "pibolt", "pi_bolt"):
        profile = _providers.get_provider_profile(name)
        assert profile.name == "pi-bolt"
        assert profile.auth_type == "external_process"
        assert profile.process_command == "pi-bolt"
        assert tuple(profile.process_args) == ("--mode", "rpc")
        assert "PI_BOLT_BIN" in profile.process_command_env_vars
        assert profile.process_args_env_var == "PI_BOLT_ARGS"


def test_profile_catalog_flags(discovered):
    profile = _providers.get_provider_profile("pi-bolt")
    # catalog comes from the subprocess (get_providers), not an HTTP /models call
    assert profile.supports_model_listing is False
    assert profile.supports_streaming is True
    assert profile.fallback_models, "fallback_models must be non-empty for the picker"
    assert all("/" in m for m in profile.fallback_models), "Pi-Bolt model ids are provider/model"


def test_create_client_returns_rpc_client(discovered, monkeypatch):
    from agent import pi_bolt_backend as pb

    monkeypatch.setattr(pb.PiBoltBackend, "start", lambda self: self)
    profile = _providers.get_provider_profile("pi-bolt")
    client = profile.create_client(base_url="ignored", api_key="ignored")
    assert isinstance(client, PiBoltClient)
    assert callable(client.chat.completions.create)
    assert client.HERMES_SKIP_TRANSPORT_WRAP is True


def test_discover_models_none_without_binary(discovered, monkeypatch):
    from agent import pi_bolt_backend as pb

    monkeypatch.setattr(pb, "binary_available", lambda binary=None: False)
    profile = _providers.get_provider_profile("pi-bolt")
    assert profile.discover_models() is None


def test_setup_status_reports_missing_binary(discovered, monkeypatch):
    from agent import pi_bolt_backend as pb

    monkeypatch.setattr(pb, "binary_available", lambda binary=None: False)
    profile = _providers.get_provider_profile("pi-bolt")
    status = profile.setup_status()
    assert status["available"] is False
    assert "PI_BOLT_BIN" in status["detail"]
    hint = profile.missing_credentials_hint()
    assert hint and "PI_BOLT_BIN" in hint
