---
title: "Uniterm — Drive uniTerm terminals, files, and MCP tools remotely"
sidebar_label: "Uniterm"
description: "Drive uniTerm terminals, files, and MCP tools remotely"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Uniterm

Drive uniTerm terminals, files, and MCP tools remotely.

## Skill metadata

| | |
|---|---|
| Source | Bundled (installed by default) |
| Path | `skills/devops/uniterm` |
| Version | `1.0.0` |
| Author | ys-ll, Hermes Agent (adapted from ys-ll/uniterm) |
| License | Apache-2.0 |
| Platforms | linux, macos, windows |
| Tags | `uniterm`, `terminal`, `ssh`, `sftp`, `rdp`, `mcp`, `remote`, `database`, `kubernetes`, `docker` |
| Related skills | [`docker-management`](../../optional/devops/devops-docker-management.md), [`sdlc-review`](../../bundled/devops/devops-sdlc-review.md) |

## Reference: full SKILL.md

:::info
The following is the complete skill definition that Hermes loads when this skill is triggered. This is what the agent sees as instructions when the skill is active.
:::

# uniTerm Skill

uniTerm (https://github.com/ys-ll/uniterm) is an all-in-one terminal — SSH/Telnet/Mosh/serial, SFTP/SCP/SMB/S3 file transfer, RDP/VNC remote desktop, 30+ database clients, Kubernetes/Docker, server monitoring — with a built-in AI agent and a built-in MCP server that lets external agents like Hermes run commands and transfer files on saved connections without credentials ever leaving the app. Use this skill to drive a running uniTerm instance through its MCP endpoint. Adapted from ys-ll/uniterm.

## When to Use

- The user asks to run commands on a machine that is saved as a uniTerm connection, or to move files to/from it.
- The user wants remote desktop (RDP/VNC), database queries, or Kubernetes/Docker actions on a host managed in uniTerm.
- uniTerm's MCP server is enabled and Hermes is configured as an MCP client of it (see Prerequisites).

## Prerequisites

- uniTerm installed and running (https://uniterm.net), with the MCP server switched on. It listens as Streamable HTTP on loopback, default port `61207` (remote access is opt-in), authenticated with a per-client bearer token (stored as SHA-256, shown once at creation in uniTerm's MCP settings).
- Hermes configured to reach it: add the endpoint `http://127.0.0.1:61207/mcp` with the bearer token under the MCP servers section of `config.yaml` (env var interpolation supported), so its tools appear as callable MCP tools.
- The target connection must already exist in uniTerm's connection manager — the MCP server dials saved connections; it never receives passwords.
- Approval policy is active (`confirm_all`, `confirm_dangerous`, or `bypass` where dangerous commands still require approval): expect an approval dialog in uniTerm for gated commands; do not retry-loop while one is pending.

## How to Run

1. `list_connections` to see saved connections (id, name, protocol, host); `list_sessions` for live terminal sessions.
2. `connect` to open (or reuse) a session on a connection id.
3. Run commands with `exec_command` (background) and read results with `get_command_output`; interrupt a runaway with `interrupt_command`. For interactive/foreground work use `uniterm_exec` / `uniterm_exec_result` / `uniterm_interrupt` (terminal sessions), plus `uniterm_capture` / `uniterm_collect_output` / `uniterm_send_key` for screen capture and keystrokes (e.g. driving remote desktop).
4. Move files with `list_remote_dir`, `upload_file`, `download_file`.
5. Prefer Hermes' own `terminal` for local work; use uniTerm's tools only for hosts that live in its connection manager.

## Quick Reference

| Tool | Purpose |
|---|---|
| `list_connections` / `list_sessions` | saved connections / live sessions |
| `connect` | open a session on a connection |
| `exec_command` → `get_command_output`, `interrupt_command` | background command run + polling |
| `uniterm_exec` / `uniterm_exec_result` / `uniterm_interrupt` | foreground terminal exec on a session |
| `uniterm_capture` / `uniterm_collect_output` / `uniterm_send_key` | screen capture, output collection, keystrokes (RDP/VNC) |
| `list_remote_dir` / `upload_file` / `download_file` | remote file browsing and transfer |

Full parameter schemas: `references/mcp-tools.md` in this skill directory.

## Procedure

- Always `list_connections` first; never guess a connection id — match on name/host the user gave.
- Keep commands non-interactive where possible (`exec_command`); for TUIs or remote desktop use the `uniterm_*` foreground tools and confirm each step in uniTerm's approval dialog.
- Dangerous commands (destructive shell patterns, writes under `/etc/`, `/boot/`, `/sys/`, `/dev/`, `/proc/sys/`) are gated as dangerous regardless of policy — surface them to the user instead of working around the gate.
- After file transfers, verify with `list_remote_dir` that the file landed with the expected size.
- Record what you ran (connection, command summary, result) in your final reply; credentials stay inside uniTerm — never copy them into commands, files, or logs.

## Pitfalls
- Pointing Hermes at uniTerm for localhost work — use `terminal` locally; uniTerm's MCP tools are for its saved remote connections.
- Pasting secrets into commands — uniTerm resolves credentials from its own store; the MCP layer never exposes them.
- Hammering `get_command_output` in a tight loop — poll with a pause; long runs are interruptible via `interrupt_command`.
- Assuming `bypass` means ungated — dangerous commands still require approval.

## Verification

- The command's output was read back via `get_command_output` (or `uniterm_exec_result`) and quoted in the reply.
- File transfers verified with `list_remote_dir` (name + size).
- Any approval dialog the run triggered was answered in uniTerm, and the final state of the session is reported.
