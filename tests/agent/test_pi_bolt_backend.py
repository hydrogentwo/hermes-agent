"""Tests for the Pi-Bolt RPC backend (agent/pi_bolt_backend.py).

A fake ``pi-bolt --mode rpc`` process speaks the real JSON-lines protocol: the
fake's stdin parses each command line and enqueues the correlated ``response``
plus scripted session events on its stdout queue, so command/response
correlation, event aggregation and the OpenAI-shaped adapter are all exercised
without a live binary or network.
"""

from __future__ import annotations

import json
import queue
from types import SimpleNamespace

import pytest

import agent.pi_bolt_backend as pb
from agent.pi_bolt_backend import (
    PiBoltBackend,
    PiBoltClient,
    PiBoltError,
    PromptResult,
    _split_model,
    resolve_args,
    serialize_messages,
)


class FakeStdout:
    """Blocking line iterator fed by the test (mimics the child's stdout)."""

    def __init__(self):
        self.q: queue.Queue = queue.Queue()

    def push(self, obj) -> None:
        self.q.put(json.dumps(obj) + "\n")

    def close(self) -> None:
        self.q.put(None)

    def __iter__(self):
        while True:
            item = self.q.get()
            if item is None:
                return
            yield item


class FakeStdin:
    """Parses command lines and routes them to a handler (mimics the child)."""

    def __init__(self, handler):
        self.handler = handler  # handler(cmd, proc)
        self.commands: list[dict] = []

    def write(self, s: str) -> None:
        for line in s.splitlines():
            if not line.strip():
                continue
            cmd = json.loads(line)
            self.commands.append(cmd)
            self.handler(cmd, self.proc)

    def flush(self) -> None:
        pass


class FakeStderr:
    def __iter__(self):
        return iter([])


class FakePopen:
    def __init__(self, argv, handler, **kwargs):
        self.argv = argv
        self.stdout = FakeStdout()
        self.stdin = FakeStdin(handler)
        self.stdin.proc = self
        self.stderr = FakeStderr()
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 0

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.returncode = -9


def make_backend(monkeypatch, handler) -> PiBoltBackend:
    """A PiBoltBackend whose Popen is a scripted fake process."""
    created: list[FakePopen] = []

    def fake_popen(argv, **kwargs):
        proc = FakePopen(argv, handler, **kwargs)
        created.append(proc)
        return proc

    monkeypatch.setattr(pb.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(pb, "binary_available", lambda binary=None: True)
    backend = PiBoltBackend(binary="/bin/true")
    backend.start()
    backend._fake = created[0]  # type: ignore[attr-defined]
    return backend


def ok_response(cmd, data=None):
    return {"id": cmd["id"], "type": "response", "command": cmd["type"], "success": True, "data": data or {}}


# ── helpers ──────────────────────────────────────────────────────


def test_split_model():
    assert _split_model("anthropic/claude-sonnet-4.5") == ("anthropic", "claude-sonnet-4.5")
    assert _split_model("gpt-5.2") is None
    assert _split_model("") is None
    assert _split_model("a/") is None


def test_resolve_args_env_override(monkeypatch):
    monkeypatch.setenv("PI_BOLT_ARGS", "--mode rpc --no-mcp")
    assert resolve_args() == ("--mode", "rpc", "--no-mcp")
    assert resolve_args(("--mode", "acp")) == ("--mode", "acp")


def test_serialize_messages_renders_transcript():
    messages = [
        {"role": "system", "content": "You are terse."},
        {"role": "user", "content": "Fix the bug."},
        {"role": "assistant", "content": "Looking.", "tool_calls": [
            {"function": {"name": "read_file", "arguments": "{\"path\": \"a.py\"}"}}
        ]},
        {"role": "tool", "name": "read_file", "content": "..."}
    ]
    text = serialize_messages(messages)
    assert "[system]\nYou are terse." in text
    assert "[user]\nFix the bug." in text
    assert "read_file({\"path\": \"a.py\"})" in text
    assert "[tool read_file]\n..." in text


# ── protocol ─────────────────────────────────────────────────────


def test_send_command_correlates_by_id_and_buffers_events(monkeypatch):
    def handler(cmd, proc):
        stdout = proc.stdout
        if cmd["type"] == "get_state":
            stdout.push({"type": "agent_start"})  # interleaved event, must be buffered
            stdout.push(ok_response(cmd, {"sessionId": "s1", "isStreaming": False}))

    backend = make_backend(monkeypatch, handler)
    proc = backend._fake
    state = backend.get_state()
    assert state["sessionId"] == "s1"
    assert backend._events and backend._events[0]["type"] == "agent_start"
    backend.stop()


def test_send_command_rejection_raises(monkeypatch):
    def handler(cmd, proc):
        proc.stdout.push({"id": cmd["id"], "type": "response", "command": cmd["type"],
                          "success": False, "error": "no such model"})

    backend = make_backend(monkeypatch, handler)
    with pytest.raises(PiBoltError, match="no such model"):
        backend.set_model("openai", "nope")
    backend.stop()


def test_prompt_collects_until_agent_end(monkeypatch):
    def handler(cmd, proc):
        stdout = proc.stdout
        if cmd["type"] == "new_session":
            stdout.push(ok_response(cmd, {"cancelled": False}))
        elif cmd["type"] == "prompt":
            stdout.push(ok_response(cmd, {"disposition": "accepted"}))
            stdout.push({"type": "agent_start"})
            stdout.push({"type": "message_update", "usage": {"input": 10, "output": 2, "cacheRead": 4, "totalTokens": 16},
                         "assistantMessageEvent": {"type": "text_delta", "delta": "Hello "}})
            stdout.push({"type": "message_update", "usage": {"input": 10, "output": 5, "totalTokens": 15},
                         "assistantMessageEvent": {"type": "text_delta", "delta": "world"}})
            stdout.push({"type": "tool_execution_start", "toolCallId": "t1", "toolName": "bash", "args": {}})
            stdout.push({"type": "agent_end", "messages": [
                {"role": "assistant", "stopReason": "stop",
                 "content": [{"type": "text", "text": "Hello world"},
                             {"type": "toolCall", "id": "t1", "name": "bash", "arguments": {"command": "ls"}}],
                 "usage": {"input": 10, "output": 5, "cacheRead": 4, "totalTokens": 19}},
            ]})

    backend = make_backend(monkeypatch, handler)
    result = backend.prompt("hi")
    assert isinstance(result, PromptResult)
    assert result.text == "Hello world"  # agent_end message is authoritative
    assert result.tool_calls == [{"id": "t1", "name": "bash", "arguments": {"command": "ls"}}]
    assert result.stop_reason == "stop"
    assert result.usage["prompt_tokens"] == 14  # input + cacheRead
    assert result.usage["completion_tokens"] == 5
    assert result.usage["total_tokens"] == 19
    assert any(e["type"] == "agent_end" for e in result.events)
    # fresh_session default: new_session precedes the prompt command
    types = [c["type"] for c in backend._fake.stdin.commands]
    assert types == ["new_session", "prompt"]
    backend.stop()


def test_prompt_rejected_raises(monkeypatch):
    def handler(cmd, proc):
        stdout = proc.stdout
        if cmd["type"] == "new_session":
            stdout.push(ok_response(cmd, {}))
        elif cmd["type"] == "prompt":
            stdout.push({"id": cmd["id"], "type": "response", "command": "prompt",
                         "success": False, "error": "queue full"})

    backend = make_backend(monkeypatch, handler)
    with pytest.raises(PiBoltError, match="queue full"):
        backend.prompt("hi")
    backend.stop()


def test_discover_models_rows(monkeypatch):
    providers = {"providers": [
        {"id": "anthropic", "name": "Anthropic", "configured": True, "available": ["claude-sonnet-4.5"],
         "models": [{"id": "claude-sonnet-4.5", "name": "Claude Sonnet 4.5", "reasoning": True, "contextWindow": 200000}]},
        {"id": "openai", "name": "OpenAI", "configured": False, "available": [],
         "models": [{"id": "gpt-5.2", "name": "GPT 5.2", "reasoning": True, "contextWindow": 400000}]},
    ]}

    def handler(cmd, proc):
        if cmd["type"] == "get_providers":
            proc.stdout.push(ok_response(cmd, providers))

    backend = make_backend(monkeypatch, handler)
    rows = backend.discover_models()
    by_id = {r["id"]: r for r in rows}
    assert set(by_id) == {"anthropic/claude-sonnet-4.5", "openai/gpt-5.2"}
    assert by_id["anthropic/claude-sonnet-4.5"]["label"] == "Claude Sonnet 4.5"
    assert "200k ctx" in by_id["anthropic/claude-sonnet-4.5"]["note"]
    assert "ready" in by_id["anthropic/claude-sonnet-4.5"]["note"]
    assert "ready" not in by_id["openai/gpt-5.2"]["note"]
    backend.stop()


# ── OpenAI-shaped adapter ────────────────────────────────────────


def _prompt_handler(proc):
    def handler(cmd, proc):
        stdout = proc.stdout
        if cmd["type"] == "new_session":
            stdout.push(ok_response(cmd, {}))
        elif cmd["type"] == "set_model":
            stdout.push(ok_response(cmd, {"provider": cmd["provider"], "id": cmd["modelId"]}))
        elif cmd["type"] == "prompt":
            stdout.push(ok_response(cmd, {"disposition": "accepted"}))
            stdout.push({"type": "message_update", "usage": {"input": 3, "output": 1, "totalTokens": 4},
                         "assistantMessageEvent": {"type": "text_delta", "delta": "done"}})
            stdout.push({"type": "agent_end", "messages": [
                {"role": "assistant", "stopReason": "stop",
                 "content": [{"type": "text", "text": "done"}],
                 "usage": {"input": 3, "output": 1, "totalTokens": 4}},
            ]})
    return handler


def test_chat_completions_create_non_stream_shape(monkeypatch):
    holder: list = []

    def handler(cmd, proc):
        _prompt_handler(proc)(cmd, proc)

    backend = make_backend(monkeypatch, handler)
    resp = backend.chat_completions_create(
        model="anthropic/claude-sonnet-4.5",
        messages=[{"role": "user", "content": "say done"}],
        stream=False,
    )
    choice = resp.choices[0]
    assert choice.message.content == "done"
    assert choice.message.role == "assistant"
    assert choice.finish_reason == "stop"
    assert resp.usage.prompt_tokens == 3
    assert resp.usage.completion_tokens == 1
    assert resp.usage.total_tokens == 4
    # model "provider/id" was applied via set_model before the prompt
    types = [c["type"] for c in backend._fake.stdin.commands]
    assert "set_model" in types and types.index("set_model") < types.index("prompt")
    backend.stop()


def test_chat_completions_create_stream_yields_chunks(monkeypatch):
    def handler(cmd, proc):
        _prompt_handler(proc)(cmd, proc)

    backend = make_backend(monkeypatch, handler)
    chunks = list(backend.chat_completions_create(
        model="anthropic/claude-sonnet-4.5",
        messages=[{"role": "user", "content": "say done"}],
        stream=True,
    ))
    contents = [c.choices[0].delta.content for c in chunks if getattr(c.choices[0].delta, "content", None)]
    assert contents == ["done"]
    final = chunks[-1]
    assert final.choices[0].finish_reason == "stop"
    assert final.usage is not None and final.usage.total_tokens == 4
    backend.stop()


def test_chat_completions_create_requires_messages(monkeypatch):
    backend = make_backend(monkeypatch, lambda cmd: None)
    with pytest.raises(PiBoltError):
        backend.chat_completions_create(model="x", messages=[])
    backend.stop()


def test_client_exposes_chat_completions_create(monkeypatch):
    backend = make_backend(monkeypatch, lambda cmd: None)
    client = PiBoltClient(backend)
    assert callable(client.chat.completions.create)
    assert client.HERMES_SKIP_TRANSPORT_WRAP is True
    assert client.HERMES_SKIP_ASYNC_WRAP is True
    backend.stop()


def test_start_without_binary_raises(monkeypatch):
    monkeypatch.setattr(pb, "binary_available", lambda binary=None: False)
    backend = PiBoltBackend(binary="pi-bolt-missing-xyz")
    with pytest.raises(PiBoltError, match="not found"):
        backend.start()
