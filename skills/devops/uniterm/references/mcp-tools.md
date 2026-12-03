# uniTerm MCP server — tool reference

From ys-ll/uniterm (`backend/mcp/`). Transport: Streamable HTTP on loopback
(default port `61207`, opt-in remote), bearer-token auth (SHA-256 stored, shown
once at creation). Every exec is gated behind uniTerm's approval policy:

- `confirm_all` — every command needs approval
- `confirm_dangerous` — only dangerous commands
- `bypass` — no dialogs, but dangerous commands still require approval

Dangerous = destructive shell patterns (`rm -rf`, `mkfs*`, `dd of=`, fork bombs,
`shutdown`/`reboot`/`init`/`halt`…) and any write into `/etc/`, `/boot/`, `/sys/`,
`/dev/`, `/proc/sys/`.

## Session tools (`backend/mcp/tools.go`)

| Tool | Key params | Notes |
|---|---|---|
| `list_connections` | — | saved connections: id, name, protocol, host |
| `list_sessions` | — | live terminal sessions |
| `connect` | connection id | opens/reuses a session; approval gate runs before dialing |
| `exec_command` | session/connection, command, cwd? | background exec; returns a job handle |
| `get_command_output` | job handle | poll for output (exit code, stdout/stderr tail) |
| `interrupt_command` | job handle | sends Ctrl-C / kills the running command |

## File tools (`backend/mcp/tools_file.go`)

| Tool | Key params | Notes |
|---|---|---|
| `list_remote_dir` | session, remote path | directory listing (name, size, mtime, type) |
| `upload_file` | session, local path, remote path | SFTP/SCP-style upload on the saved connection |
| `download_file` | session, remote path, local path | download; verify size afterwards |

## Foreground / interactive tools (`backend/mcp/tools_job.go`)

| Tool | Key params | Notes |
|---|---|---|
| `uniterm_exec` | session, command, cwd? | foreground exec in the terminal session |
| `uniterm_exec_result` | run id | result of a foreground exec |
| `uniterm_interrupt` | run id | interrupt a foreground run |
| `uniterm_capture` | session | screenshot of the terminal / remote desktop |
| `uniterm_collect_output` | session, since? | collect terminal output since a marker |
| `uniterm_send_key` | session, key | send a keystroke (drives TUIs, RDP/VNC logins) |

## uniTerm feature map (for routing requests)

- Terminal: SSH / Telnet / Mosh / raw TCP / serial; local PowerShell / CMD / Git Bash / WSL.
- File transfer: SFTP / SCP / FTP / FTPS / SMB / WebDAV / S3 / local / WSL, dual-pane, `rz`/`sz`.
- Remote desktop: RDP, VNC, SPICE, X11.
- Databases: MySQL / PostgreSQL / Oracle / SQL Server / SQLite / ClickHouse / Redis / MongoDB / Elasticsearch / … (30+), natural-language queries, row editing.
- Kubernetes / containers: Kubernetes, Docker, Podman, nerdctl, WSLC — resources, logs, exec terminals, metrics.
- Server monitor: CPU / memory / disk / network / processes / ports / interfaces.
- Network toolbox: scanning, SSH port-forward tunnels, traffic capture, firewall, local temp servers.
- Built-in AI agent: multi-turn shell autonomy with execution modes bypass / dangerous-only / dangerous+write / confirm-all, sidebar chat over Anthropic/OpenAI-compatible APIs, `/`-attached skills and prompt commands.
