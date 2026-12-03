"""Pi-Bolt backend: drive a native ``pi-bolt --mode rpc`` process as the agent backend.

Pi-Bolt (https://github.com/opensec-git/Pi-Bolt) is the Pi coding agent compiled
ahead of time to native code — one executable, no JIT. In ``--mode rpc`` it speaks
a JSON-lines protocol on stdin/stdout:

- commands in:  ``{"id": "1", "type": "prompt", "message": "..."}`` (also
  ``set_model``, ``get_providers``, ``get_state``, ``new_session``, ``abort``, …)
- out: responses ``{"id": "1", "type": "response", "command": "prompt",
  "success": true, "data": …}`` correlated by ``id``, interleaved with session
  events (``agent_start``, ``message_update``, ``tool_execution_*``, ``agent_end``,
  ``agent_settled`` …) as bare JSON lines.

This module wraps one such process in :class:`PiBoltBackend` and exposes an
OpenAI-shaped ``client.chat.completions.create()`` via :class:`PiBoltClient`, so the
standard AIAgent loop can run on the Pi-Bolt backend through the provider plugin's
``create_client()`` hook without core edits.

Backend semantics: Hermes is the front end (CLI, gateway, personality, its own
tools); Pi-Bolt is the engine. A ``prompt`` runs Pi-Bolt's full agent loop —
planning, its native tools (read/write/edit/bash/web), and multi-turn tool use —
inside its own session. Hermes-declared tool schemas are therefore not forwarded
on the wire; Pi-side tool activity is collected in :attr:`PromptResult.events`
instead of being re-emitted as Hermes tool calls (which would double-execute).
"""

from __future__ import annotations

import json
import logging
import os
import queue
import shlex
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Callable, Iterator, Optional

logger = logging.getLogger(__name__)

DEFAULT_BINARY = "pi-bolt"
DEFAULT_ARGS = ("--mode", "rpc")
BINARY_ENV_VAR = "PI_BOLT_BIN"
ARGS_ENV_VAR = "PI_BOLT_ARGS"

# Stop reasons Pi-Bolt reports on an assistant message, mapped to OpenAI
# finish_reason vocabulary. Tool use is executed Pi-side, so from Hermes' side
# every completed turn is a plain stop.
_STOP_REASON_MAP = {
    "stop": "stop",
    "tool_use": "stop",
    "length": "length",
    "error": "stop",
    "aborted": "stop",
}


class PiBoltError(RuntimeError):
    """Raised when the Pi-Bolt process fails, exits, or rejects a command."""


@dataclass
class PromptResult:
    """One completed Pi-Bolt agent run (``prompt`` → ``agent_end``)."""

    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    stop_reason: str = "stop"
    error: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)


def resolve_binary(binary: str | None = None) -> str:
    """Pi-Bolt binary path: explicit arg > ``$PI_BOLT_BIN`` > ``pi-bolt`` on PATH."""
    return binary or os.environ.get(BINARY_ENV_VAR) or DEFAULT_BINARY


def resolve_args(args: tuple[str, ...] | list[str] | None = None) -> tuple[str, ...]:
    """Argv tail: explicit arg > ``$PI_BOLT_ARGS`` (shlex-split) > ``--mode rpc``."""
    if args:
        return tuple(args)
    env_args = os.environ.get(ARGS_ENV_VAR)
    if env_args:
        return tuple(shlex.split(env_args))
    return DEFAULT_ARGS


def binary_available(binary: str | None = None) -> bool:
    """True when the Pi-Bolt executable resolves (PATH lookup or absolute path)."""
    resolved = resolve_binary(binary)
    if os.path.sep in resolved or (os.path.altsep and os.path.altsep in resolved):
        return os.path.isfile(resolved) and os.access(resolved, os.X_OK)
    return shutil.which(resolved) is not None


def _text_of_content(content: Any) -> str:
    """Extract text blocks from a Pi assistant message's content list."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text") or ""))
        elif isinstance(block, str):
            parts.append(block)
    return "".join(parts)


def _tool_calls_of_content(content: Any) -> list[dict[str, Any]]:
    calls = []
    for block in content or []:
        if isinstance(block, dict) and block.get("type") == "toolCall":
            calls.append(
                {
                    "id": block.get("id"),
                    "name": block.get("name"),
                    "arguments": block.get("arguments"),
                }
            )
    return calls


def _normalize_usage(usage: Any) -> dict[str, int]:
    """Map Pi's ``Usage`` (input/output/cacheRead/cacheWrite/totalTokens) to OpenAI names."""
    if not isinstance(usage, dict):
        usage = vars(usage) if usage is not None and hasattr(usage, "__dict__") else {}
    get = usage.get if isinstance(usage, dict) else lambda k, d=0: d
    prompt = int(get("input", 0) or 0) + int(get("cacheRead", 0) or 0) + int(get("cacheWrite", 0) or 0)
    completion = int(get("output", 0) or 0)
    total = int(get("totalTokens", 0) or 0) or (prompt + completion)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
        "cached_tokens": int(get("cacheRead", 0) or 0),
    }


def serialize_messages(messages: list[dict[str, Any]]) -> str:
    """Render an OpenAI-shaped message list as one prompt string for Pi-Bolt.

    Pi-Bolt keeps its own session history, so each Hermes call sends the full
    transcript explicitly (a fresh ``new_session`` per call keeps the two
    histories from double-counting).
    """
    parts: list[str] = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = m.get("role") or "user"
        content = m.get("content")
        if isinstance(content, list):
            content = _text_of_content(content)
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        tool_calls = m.get("tool_calls") or []
        if role == "assistant" and tool_calls:
            calls = "; ".join(
                f"{tc.get('function', {}).get('name')}({tc.get('function', {}).get('arguments', '')})"
                for tc in tool_calls
                if isinstance(tc, dict)
            )
            text = f"{text}\n[tool calls: {calls}]" if text else f"[tool calls: {calls}]"
        name = m.get("name")
        header = f"[{role}{' ' + name if name else ''}]"
        parts.append(f"{header}\n{text}" if text else header)
    return "\n\n".join(parts)


def _split_model(model: str) -> tuple[str, str] | None:
    """``"provider/model-id"`` → ``(provider, model_id)``; None when not Pi-shaped."""
    if not model or "/" not in model:
        return None
    provider, _, model_id = model.partition("/")
    if provider and model_id:
        return provider, model_id
    return None


def _usage_namespace(u: dict[str, int]) -> Any:
    return SimpleNamespace(
        prompt_tokens=u.get("prompt_tokens", 0),
        completion_tokens=u.get("completion_tokens", 0),
        total_tokens=u.get("total_tokens", 0),
    )


def _message_namespace(text: str, tool_calls: list[dict[str, Any]]) -> Any:
    tcs = [
        SimpleNamespace(
            id=tc.get("id") or f"call_{i}",
            type="function",
            function=SimpleNamespace(name=tc.get("name"), arguments=json.dumps(tc.get("arguments") or {})),
        )
        for i, tc in enumerate(tool_calls)
    ]
    return SimpleNamespace(role="assistant", content=text or None, tool_calls=tcs or None)


def _response_namespace(result: PromptResult, model: str) -> Any:
    finish = _STOP_REASON_MAP.get(result.stop_reason, "stop")
    choice = SimpleNamespace(
        index=0,
        message=_message_namespace(result.text, result.tool_calls),
        finish_reason=finish,
    )
    return SimpleNamespace(
        id=f"pibolt-{uuid.uuid4().hex[:12]}",
        object="chat.completion",
        created=int(time.time()),
        model=model,
        choices=[choice],
        usage=_usage_namespace(result.usage),
    )


def _chunk_namespace(delta: Any = None, finish_reason: str | None = None, usage: Any = None, model: str = "") -> Any:
    choice = SimpleNamespace(index=0, delta=delta or SimpleNamespace(), finish_reason=finish_reason)
    return SimpleNamespace(
        id=f"pibolt-{uuid.uuid4().hex[:12]}",
        object="chat.completion.chunk",
        created=int(time.time()),
        model=model,
        choices=[choice],
        usage=usage,
    )


class PiBoltBackend:
    """One ``pi-bolt --mode rpc`` subprocess speaking the JSON-lines RPC protocol.

    A single reader thread moves stdout lines onto a queue; commands correlate
    responses by ``id`` and session events are buffered per prompt run.
    """

    def __init__(
        self,
        binary: str | None = None,
        args: tuple[str, ...] | list[str] | None = None,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        startup_timeout: float = 30.0,
    ) -> None:
        self.binary = resolve_binary(binary)
        self.args = resolve_args(args)
        self.cwd = cwd
        self.env = env
        self.startup_timeout = startup_timeout
        self.process: subprocess.Popen | None = None
        self._lines: "queue.Queue[Any]" = queue.Queue()
        self._lock = threading.Lock()
        self._reader: threading.Thread | None = None
        self._stderr_tail: list[str] = []
        self._stderr_thread: threading.Thread | None = None
        self._events: list[dict[str, Any]] = []
        self._event_cond = threading.Condition()
        self._closed = False

    # ── lifecycle ────────────────────────────────────────────────

    def start(self) -> "PiBoltBackend":
        if self.process is not None and self.process.poll() is None:
            return self
        if not binary_available(self.binary):
            raise PiBoltError(
                f"Pi-Bolt binary {self.binary!r} not found. Install Pi-Bolt "
                "(https://github.com/opensec-git/Pi-Bolt) or set $PI_BOLT_BIN."
            )
        env = dict(os.environ)
        if self.env:
            env.update(self.env)
        self.process = subprocess.Popen(
            [self.binary, *self.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=self.cwd,
            env=env,
        )
        self._closed = False
        self._reader = threading.Thread(target=self._read_stdout, name="pi-bolt-stdout", daemon=True)
        self._reader.start()
        self._stderr_thread = threading.Thread(target=self._read_stderr, name="pi-bolt-stderr", daemon=True)
        self._stderr_thread.start()
        return self

    def _read_stdout(self) -> None:
        assert self.process is not None and self.process.stdout is not None
        try:
            for line in self.process.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    self._lines.put(json.loads(line))
                except json.JSONDecodeError:
                    logger.debug("pi-bolt: non-JSON stdout line: %r", line[:200])
        except Exception as exc:  # process died mid-read
            logger.debug("pi-bolt stdout reader stopped: %s", exc)
        finally:
            self._lines.put(_PROCESS_EXIT)

    def _read_stderr(self) -> None:
        assert self.process is not None and self.process.stderr is not None
        try:
            for line in self.process.stderr:
                self._stderr_tail.append(line.rstrip())
                if len(self._stderr_tail) > 200:
                    del self._stderr_tail[:100]
        except Exception:
            pass

    def stop(self) -> None:
        self._closed = True
        proc = self.process
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        except Exception as exc:
            logger.debug("pi-bolt stop: %s", exc)
        finally:
            self.process = None

    def __enter__(self) -> "PiBoltBackend":
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.stop()

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stderr_tail(self, n: int = 20) -> str:
        return "\n".join(self._stderr_tail[-n:])

    # ── wire protocol ────────────────────────────────────────────

    def _next_line(self, timeout: float | None = 30.0) -> Any:
        try:
            item = self._lines.get(timeout=timeout if timeout is not None else self.startup_timeout)
        except queue.Empty:
            raise PiBoltError(f"pi-bolt: timed out after {timeout}s waiting for stdout ({self.stderr_tail(5)})")
        if item is _PROCESS_EXIT:
            code = self.process.poll() if self.process else None
            raise PiBoltError(f"pi-bolt process exited (code={code}). {self.stderr_tail(10)}")
        return item

    def _send(self, command: dict[str, Any]) -> None:
        if not self.running:
            raise PiBoltError("pi-bolt process is not running; call start() first")
        assert self.process is not None and self.process.stdin is not None
        command.setdefault("id", uuid.uuid4().hex[:12])
        try:
            self.process.stdin.write(json.dumps(command) + "\n")
            self.process.stdin.flush()
        except (BrokenPipeError, ValueError) as exc:
            raise PiBoltError(f"pi-bolt stdin closed: {exc}") from exc
        return command["id"]

    def send_command(self, command: dict[str, Any], timeout: float = 30.0) -> dict[str, Any]:
        """Send one command and wait for its correlated ``response`` line.

        Session events arriving meanwhile are buffered in ``self._events``.
        """
        cmd_id = self._send(command)
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PiBoltError(f"pi-bolt: command {command.get('type')!r} timed out")
            line = self._next_line(timeout=remaining)
            if isinstance(line, dict) and line.get("type") == "response" and line.get("id") == cmd_id:
                if line.get("success") is False:
                    raise PiBoltError(f"pi-bolt rejected {command.get('type')!r}: {line.get('error')}")
                return line
            self._buffer_event(line)

    def _buffer_event(self, line: Any) -> None:
        if isinstance(line, dict) and line.get("type") not in ("response",):
            with self._event_cond:
                self._events.append(line)
                self._event_cond.notify_all()

    # ── high-level commands ──────────────────────────────────────

    def get_state(self, timeout: float = 15.0) -> dict[str, Any]:
        return self.send_command({"type": "get_state"}, timeout=timeout).get("data") or {}

    def get_providers(self, timeout: float = 30.0) -> list[dict[str, Any]]:
        return (self.send_command({"type": "get_providers"}, timeout=timeout).get("data") or {}).get("providers") or []

    def set_model(self, provider: str, model_id: str, timeout: float = 15.0) -> dict[str, Any]:
        return self.send_command({"type": "set_model", "provider": provider, "modelId": model_id}, timeout=timeout).get("data") or {}

    def new_session(self, timeout: float = 15.0) -> dict[str, Any]:
        return self.send_command({"type": "new_session"}, timeout=timeout).get("data") or {}

    def abort(self, timeout: float = 10.0) -> None:
        self.send_command({"type": "abort"}, timeout=timeout)

    def discover_models(self, timeout: float = 30.0) -> list[dict[str, Any]]:
        """Model picker rows ``[{id, label, note}]`` from Pi-Bolt's own provider catalog."""
        rows: list[dict[str, Any]] = []
        for provider in self.get_providers(timeout=timeout):
            pid = provider.get("id") or ""
            for m in provider.get("models") or []:
                mid = m.get("id") or ""
                if not pid or not mid:
                    continue
                note_bits = []
                if m.get("reasoning"):
                    note_bits.append("reasoning")
                ctx = m.get("contextWindow")
                if ctx:
                    note_bits.append(f"{ctx // 1000}k ctx")
                if mid in (provider.get("available") or []):
                    note_bits.append("ready")
                rows.append(
                    {
                        "id": f"{pid}/{mid}",
                        "label": m.get("name") or mid,
                        "note": ", ".join(note_bits),
                    }
                )
        return rows

    # ── prompt (agent run) ───────────────────────────────────────

    def prompt(
        self,
        message: str,
        *,
        images: list[str] | None = None,
        fresh_session: bool = True,
        timeout: float | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> PromptResult:
        """Run one Pi-Bolt agent turn and collect until ``agent_end``.

        With ``fresh_session`` (default) a ``new_session`` command is sent first so
        each Hermes call sees exactly the transcript Hermes sent — no double-counted
        history between the two sessions.
        """
        self.start()
        if fresh_session:
            try:
                self.new_session()
            except PiBoltError as exc:
                logger.debug("pi-bolt new_session failed (continuing): %s", exc)
        cmd: dict[str, Any] = {"type": "prompt", "message": message}
        if images:
            cmd["images"] = [{"type": "image", "data": img} for img in images]
        cmd_id = self._send(cmd)

        result = PromptResult()
        deadline = time.monotonic() + timeout if timeout else None
        pending_events: list[dict[str, Any]] = []
        while True:
            remaining = None if deadline is None else deadline - time.monotonic()
            if deadline is not None and remaining <= 0:
                raise PiBoltError("pi-bolt: prompt timed out waiting for agent_end")
            line = self._next_line(timeout=remaining if remaining is not None else self.startup_timeout)
            if isinstance(line, dict) and line.get("type") == "response" and line.get("id") == cmd_id:
                if line.get("success") is False:
                    raise PiBoltError(f"pi-bolt rejected prompt: {line.get('error')}")
                continue
            if not isinstance(line, dict):
                continue
            ev_type = line.get("type")
            pending_events.append(line)
            if on_event is not None:
                try:
                    on_event(line)
                except Exception:
                    logger.debug("pi-bolt on_event callback failed", exc_info=True)
            self._buffer_event(line)
            if ev_type == "message_update":
                self._accumulate_update(line, result)
            elif ev_type == "message_end":
                self._accumulate_message_end(line, result)
            elif ev_type == "agent_end":
                result.events = pending_events
                for m in line.get("messages") or []:
                    result.messages.append(m)
                    if isinstance(m, dict) and m.get("role") == "assistant":
                        text = _text_of_content(m.get("content"))
                        if text:
                            result.text = text
                        result.tool_calls = _tool_calls_of_content(m.get("content"))
                        result.stop_reason = m.get("stopReason") or result.stop_reason
                        result.error = m.get("errorMessage")
                        result.usage = _normalize_usage(m.get("usage"))
                break
        return result

    def _accumulate_update(self, event: dict[str, Any], result: PromptResult) -> None:
        ame = event.get("assistantMessageEvent") or {}
        if ame.get("type") == "text_delta":
            result.text += str(ame.get("delta") or "")
        elif ame.get("type") == "thinking_delta":
            pass  # reasoning stays Pi-side; not surfaced as Hermes reasoning
        usage = event.get("usage")
        if isinstance(usage, dict):
            result.usage = _normalize_usage(usage)

    def _accumulate_message_end(self, event: dict[str, Any], result: PromptResult) -> None:
        msg = event.get("message") or {}
        if msg.get("role") != "assistant":
            return
        text = _text_of_content(msg.get("content"))
        if text:
            result.text = text  # message_end is authoritative over streamed deltas
        result.tool_calls = _tool_calls_of_content(msg.get("content")) or result.tool_calls
        result.stop_reason = msg.get("stopReason") or result.stop_reason
        result.error = msg.get("errorMessage") or result.error
        result.usage = _normalize_usage(msg.get("usage")) or result.usage

    # ── OpenAI-shaped adapter ────────────────────────────────────

    def chat_completions_create(
        self,
        *,
        model: str = "",
        messages: list[dict[str, Any]] | None = None,
        stream: bool = False,
        max_tokens: int | None = None,
        temperature: float | None = None,
        **kwargs: Any,
    ) -> Any:
        """``client.chat.completions.create()`` equivalent over the RPC backend.

        The Hermes transcript is rendered as one prompt (Pi-Bolt holds the agent
        loop and its own tools); the result is shaped like an OpenAI chat
        completion — or, with ``stream=True``, an iterator of completion chunks.
        """
        if not messages:
            raise PiBoltError("pi-bolt backend requires at least one message")
        split = _split_model(model)
        if split is not None:
            try:
                self.set_model(split[0], split[1])
            except PiBoltError as exc:
                logger.debug("pi-bolt set_model(%s) failed: %s", model, exc)
        prompt_text = serialize_messages(messages)

        if stream:
            return self._stream_prompt(prompt_text, model=model)
        result = self.prompt(prompt_text)
        if result.error:
            logger.warning("pi-bolt run ended with error: %s", result.error)
        return _response_namespace(result, model or "pi-bolt")

    def _stream_prompt(self, prompt_text: str, *, model: str) -> Iterator[Any]:
        """Yield OpenAI-shaped chunks while the Pi-Bolt run streams, then a finish chunk."""
        event_q: "queue.Queue[Any]" = queue.Queue()

        def on_event(ev: dict[str, Any]) -> None:
            event_q.put(ev)

        def run() -> None:
            try:
                result = self.prompt(prompt_text, on_event=on_event)
                event_q.put(result)
            except Exception as exc:
                event_q.put(exc)

        thread = threading.Thread(target=run, name="pi-bolt-prompt", daemon=True)
        thread.start()
        streamed = ""
        usage = None
        while True:
            item = event_q.get()
            if isinstance(item, PromptResult):
                tail = item.text[len(streamed):] if item.text.startswith(streamed) else item.text
                if tail:
                    yield _chunk_namespace(
                        delta=SimpleNamespace(content=tail), model=model
                    )
                    streamed = item.text
                yield _chunk_namespace(
                    delta=SimpleNamespace(),
                    finish_reason=_STOP_REASON_MAP.get(item.stop_reason, "stop"),
                    usage=_usage_namespace(item.usage) if item.usage else None,
                    model=model,
                )
                return
            if isinstance(item, Exception):
                raise item
            ev = item
            if ev.get("type") == "message_update":
                ame = ev.get("assistantMessageEvent") or {}
                if ame.get("type") == "text_delta":
                    delta = str(ame.get("delta") or "")
                    if delta:
                        streamed += delta
                        yield _chunk_namespace(delta=SimpleNamespace(content=delta), model=model)
                u = ev.get("usage")
                if isinstance(u, dict):
                    usage = _normalize_usage(u)
            elif ev.get("type") == "agent_end":
                # The PromptResult sentinel follows on the queue; loop continues.
                continue


_PROCESS_EXIT = object()


class _Completions:
    """``client.chat.completions`` namespace bound to a backend."""

    def __init__(self, backend: PiBoltBackend) -> None:
        self._backend = backend

    def create(self, **kwargs: Any) -> Any:
        return self._backend.chat_completions_create(**kwargs)


class _Chat:
    def __init__(self, backend: PiBoltBackend) -> None:
        self.completions = _Completions(backend)


class PiBoltClient:
    """OpenAI-shaped client over a :class:`PiBoltBackend`.

    Exposes ``.chat.completions.create(**kwargs)`` exactly as the core expects from
    ``create_client()`` overrides; streaming returns a chunk iterator, non-streaming
    a full completion object. The ``HERMES_SKIP_*`` flags keep the auxiliary
    transport/async wrappers off this native process client.
    """

    HERMES_SKIP_TRANSPORT_WRAP = True
    HERMES_SKIP_ASYNC_WRAP = True

    def __init__(self, backend: PiBoltBackend | None = None, **_: Any) -> None:
        self.backend = backend or PiBoltBackend()
        self.chat = _Chat(self.backend)
        self.base_url = "pi-bolt://rpc"
        self.api_key = os.environ.get("PI_BOLT_API_KEY", "pi-bolt-local")

    def start(self) -> "PiBoltClient":
        self.backend.start()
        return self

    def close(self) -> None:
        self.backend.stop()

    def __enter__(self) -> "PiBoltClient":
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.close()


def discover_models_offline() -> list[dict[str, Any]] | None:
    """Best-effort model rows from a short-lived ``pi-bolt --mode rpc`` run.

    Returns None (never raises) when the binary is missing or the protocol fails —
    callers fall back to the profile's static ``fallback_models``.
    """
    if not binary_available():
        return None
    try:
        with PiBoltBackend() as backend:
            rows = backend.discover_models()
            return rows or None
    except Exception as exc:
        logger.debug("pi-bolt model discovery failed: %s", exc)
        return None
