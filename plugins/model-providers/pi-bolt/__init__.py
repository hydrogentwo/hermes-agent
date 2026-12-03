"""Pi-Bolt provider profile: the native Pi-Bolt agent as Hermes' backend.

Pi-Bolt (https://github.com/opensec-git/Pi-Bolt) is the Pi coding agent compiled
ahead of time to native code. Instead of an HTTP endpoint, this provider drives a
``pi-bolt --mode rpc`` subprocess (JSON-lines RPC on stdio) via
``agent.pi_bolt_backend.PiBoltClient``, which exposes the standard
``client.chat.completions.create()`` seam. Hermes stays the front end; Pi-Bolt's
agent loop (planning + native tools) is the backend engine.

Binary resolution: ``$PI_BOLT_BIN`` > ``pi-bolt`` on PATH; argv tail:
``$PI_BOLT_ARGS`` (shlex-split) > ``--mode rpc``. Pi-Bolt keeps its own provider
auth in ``~/.pi/agent`` (``pi-bolt login``), so no Hermes API key is required.
"""

from __future__ import annotations

import os
from typing import Any

from agent.pi_bolt_backend import (
    PiBoltBackend,
    PiBoltClient,
    binary_available,
    discover_models_offline,
    resolve_binary,
)
from providers import register_provider
from providers.base import ProviderProfile


class PiBoltProfile(ProviderProfile):
    """Native Pi-Bolt RPC backend (external process, OpenAI-shaped client)."""

    def create_client(self, **client_kwargs: Any) -> Any:
        """Return the RPC client; HTTP kwargs (base_url, api_key, …) are ignored."""
        backend = PiBoltBackend()
        client = PiBoltClient(backend)
        client.start()
        return client

    def discover_models(self, **kwargs: Any) -> list[dict[str, Any]] | None:
        """Live picker rows from Pi-Bolt's own provider catalog (``get_providers``)."""
        return discover_models_offline()

    def setup_status(self, **kwargs: Any) -> dict[str, Any] | None:
        """Subprocess-free status: binary presence + Pi-Bolt's own auth file."""
        binary = resolve_binary()
        available = binary_available(binary)
        auth_file = os.path.expanduser(os.path.join("~", ".pi", "agent", "auth.json"))
        logged_in = os.path.isfile(auth_file)
        return {
            "available": available,
            "logged_in": logged_in,
            "plan": "local",
            "detail": (
                f"binary {binary!r} on PATH; Pi-Bolt auth in ~/.pi/agent"
                if available
                else f"binary {binary!r} not found — install Pi-Bolt or set $PI_BOLT_BIN"
            ),
            "login_command": f"{binary} login",
        }

    def missing_credentials_hint(self) -> str | None:
        if binary_available():
            return None
        return (
            "Install Pi-Bolt (https://github.com/opensec-git/Pi-Bolt) or point "
            "$PI_BOLT_BIN at the binary, then run `pi-bolt login`."
        )


pi_bolt = PiBoltProfile(
    name="pi-bolt",
    aliases=("pibolt", "pi_bolt"),
    api_mode="chat_completions",
    display_name="Pi-Bolt",
    description="Native Pi-Bolt agent as backend (pi-bolt --mode rpc, JSONL stdio)",
    signup_url="https://github.com/opensec-git/Pi-Bolt",
    auth_type="external_process",
    env_vars=(),
    base_url="",
    process_command="pi-bolt",
    process_args=("--mode", "rpc"),
    process_command_env_vars=("PI_BOLT_BIN",),
    process_args_env_var="PI_BOLT_ARGS",
    login_args=("login",),
    supports_streaming=True,
    supports_model_listing=False,  # catalog comes from the subprocess, not /models
    supports_health_check=False,
    fallback_models=(
        "anthropic/claude-sonnet-4.5",
        "openai/gpt-5.2",
        "google/gemini-3-pro-preview",
        "openrouter/auto",
    ),
    model_aliases={
        "sonnet": "anthropic/claude-sonnet-4.5",
        "opus": "anthropic/claude-opus-4.5",
        "gpt": "openai/gpt-5.2",
        "gemini": "google/gemini-3-pro-preview",
    },
)

register_provider(pi_bolt)
