#!/usr/bin/env bash
# ============================================================================
# macOS one-command setup: hermes-agent + the Pi-Bolt backend.
#
#   curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install-macos.sh | bash
#   # or from a checkout:
#   ./scripts/install-macos.sh
#
# What it does (idempotent, no sudo):
#   1. Ensures the `hermes` CLI is installed (official install.sh one-liner
#      when missing; `--hermes-from DIR` uses an existing checkout instead).
#   2. Installs Pi-Bolt — Homebrew first (`brew install opensec-git/tap/pi-bolt`,
#      the supported macOS path on Apple silicon), npm as fallback.
#   3. Points ~/.hermes/config.yaml at the pi-bolt provider — only when the
#      config has no `model:` block yet; an existing block is never rewritten,
#      the snippet is printed instead.
#
# Flags: --yes (no prompts)  --dry-run (print the plan, change nothing)
#        --no-pi-bolt (hermes only)  --configure (write the pi-bolt model block
#        even if a model block exists is NOT done — pass --force-config to
#        append a commented snippet)  --hermes-from DIR  --any-arch (skip the
#        Apple-silicon check)  -h|--help
# ============================================================================
set -u

GREEN='\033[0;32m'; YELLOW='\033[0;33m'; CYAN='\033[0;36m'; RED='\033[0;31m'; NC='\033[0m'
say()  { printf '%b\n' "$*"; }
ok()   { printf '%b %b\n' "${GREEN}✓${NC}" "$*"; }
warn() { printf '%b %b\n' "${YELLOW}!${NC}" "$*" >&2; }
die()  { printf '%b %b\n' "${RED}✗${NC}" "$*" >&2; exit 1; }

YES=false
DRY_RUN=false
WANT_PI_BOLT=true
FORCE_CONFIG=false
HERMES_FROM=""
ANY_ARCH=false

while [ $# -gt 0 ]; do
    case "$1" in
        --yes|-y) YES=true; shift ;;
        --dry-run) DRY_RUN=true; shift ;;
        --no-pi-bolt) WANT_PI_BOLT=false; shift ;;
        --force-config) FORCE_CONFIG=true; shift ;;
        --hermes-from) [ $# -ge 2 ] || die "--hermes-from needs a path"; HERMES_FROM="$2"; shift 2 ;;
        --any-arch) ANY_ARCH=true; shift ;;
        -h|--help)
            sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) die "unknown option: $1 (try --help)" ;;
    esac
done

run() {  # run a command unless --dry-run
    if [ "$DRY_RUN" = true ]; then
        printf '%s would run: %s\n' "${CYAN}→${NC}" "$*"
    else
        "$@"
    fi
}

ask() {  # ask "question" — auto-yes under --yes or non-TTY
    if [ "$YES" = true ] || [ ! -t 0 ]; then return 0; fi
    printf '%s [y/N] ' "$1"
    read -r answer
    case "$answer" in y|Y|yes|YES) return 0 ;; *) return 1 ;; esac
}

say ""
say "${CYAN}☤ Hermes Agent + Pi-Bolt — macOS setup${NC}"
say ""

# ── 0. Platform guard ────────────────────────────────────────────────
if [ "$(uname -s 2>/dev/null)" != "Darwin" ]; then
    say "This script only runs on macOS (it detected: $(uname -s 2>/dev/null || echo unknown))."
    say "On Linux/WSL use:  curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash"
    exit 0
fi
ARCH="$(uname -m)"
if [ "$ANY_ARCH" = false ] && [ "$ARCH" != "arm64" ]; then
    warn "Pi-Bolt ships a native macOS build for Apple silicon (arm64) only; this Mac is $ARCH."
    if ask "Continue anyway (npm fallback may still work)?"; then :; else exit 0; fi
fi
ok "macOS $(sw_vers -productVersion 2>/dev/null || echo '?') on $ARCH"

# ── 1. hermes CLI ────────────────────────────────────────────────────
if [ -n "$HERMES_FROM" ]; then
    [ -d "$HERMES_FROM" ] || die "--hermes-from: $HERMES_FROM is not a directory"
    say "Using existing checkout: $HERMES_FROM"
elif command -v hermes >/dev/null 2>&1; then
    ok "hermes already installed: $(command -v hermes) ($(hermes --version 2>/dev/null || echo version unknown))"
else
    if ask "Install the hermes CLI now via the official installer?"; then
        run bash -c 'curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash'
        if [ "$DRY_RUN" = false ] && command -v hermes >/dev/null 2>&1; then
            ok "hermes installed: $(command -v hermes)"
        elif [ "$DRY_RUN" = false ]; then
            warn "hermes is not on PATH yet — the installer may have added it to a profile; run 'hermes --version' in a new shell."
        fi
    else
        warn "Skipping hermes CLI install — rerun this script once 'hermes' is on PATH."
    fi
fi

# ── 2. Pi-Bolt ───────────────────────────────────────────────────────
if [ "$WANT_PI_BOLT" = false ]; then
    say "Skipping Pi-Bolt (--no-pi-bolt)."
else
    if command -v pi-bolt >/dev/null 2>&1; then
        ok "pi-bolt already installed: $(command -v pi-bolt) ($(pi-bolt --version 2>/dev/null || echo '?'))"
    elif command -v brew >/dev/null 2>&1; then
        say "Installing Pi-Bolt with Homebrew (opensec-git/tap/pi-bolt)..."
        run env HOMEBREW_NO_AUTO_UPDATE=1 brew tap opensec-git/tap
        run env HOMEBREW_NO_AUTO_UPDATE=1 brew install opensec-git/tap/pi-bolt
        if [ "$DRY_RUN" = false ] && command -v pi-bolt >/dev/null 2>&1; then
            ok "pi-bolt installed: $(pi-bolt --version 2>/dev/null || command -v pi-bolt)"
        elif [ "$DRY_RUN" = false ]; then
            warn "brew finished but pi-bolt is not on PATH — check 'brew info pi-bolt'."
        fi
    elif command -v npm >/dev/null 2>&1; then
        warn "Homebrew not found; falling back to npm."
        run npm install -g --allow-scripts=pi-bolt pi-bolt
    else
        warn "Neither Homebrew nor npm found. Install one of:"
        say "    /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
        say "    then: brew install opensec-git/tap/pi-bolt"
        say "  or with Node.js: npm install -g --allow-scripts=pi-bolt pi-bolt"
    fi

    if [ "$DRY_RUN" = false ] && command -v pi-bolt >/dev/null 2>&1 && ! pi-bolt --help >/dev/null 2>&1; then
        warn "pi-bolt runs but did not answer --help; is it signed/quarantine-cleared?"
    fi
fi

# ── 3. Point config.yaml at the pi-bolt provider ─────────────────────
CONFIG="${HERMES_HOME:-$HOME/.hermes}/config.yaml"
SNIPPET='# Pi-Bolt backend (native pi-bolt --mode rpc agent as the engine)
model:
  default: anthropic/claude-sonnet-4.5
  provider: pi-bolt'
if [ "$WANT_PI_BOLT" = false ]; then
    say "Skipping config (--no-pi-bolt)."
elif [ "$DRY_RUN" = true ]; then
    say "${CYAN}→${NC} would ensure $CONFIG selects provider pi-bolt (no changes made, --dry-run)"
else
    mkdir -p "$(dirname "$CONFIG")"
    if [ ! -f "$CONFIG" ]; then
        printf '%s\n' "$SNIPPET" > "$CONFIG"
        ok "wrote $CONFIG with provider pi-bolt"
    elif grep -q '^model:' "$CONFIG"; then
        if grep -q 'provider:[[:space:]]*pi-bolt' "$CONFIG"; then
            ok "$CONFIG already uses provider pi-bolt"
        else
            warn "$CONFIG already has a model: block — not touching it. To switch, set:"
            say "    model:"
            say "      provider: pi-bolt"
            say "      default: anthropic/claude-sonnet-4.5   # any Pi-Bolt-catalog model (provider/model-id)"
            if [ "$FORCE_CONFIG" = true ]; then
                printf '\n%s\n' "$SNIPPET" >> "$CONFIG"
                ok "appended the pi-bolt block to $CONFIG (--force-config) — comment out the old model: block"
            fi
        fi
    else
        printf '\n%s\n' "$SNIPPET" >> "$CONFIG"
        ok "appended the pi-bolt model block to $CONFIG"
    fi
fi

# ── 4. Next steps ────────────────────────────────────────────────────
say ""
say "${GREEN}Done. Next steps:${NC}"
say "  1. pi-bolt login                 # Pi-Bolt keeps its own provider auth in ~/.pi/agent"
say "  2. hermes                        # starts with the pi-bolt backend if configured above"
say "     — or one-shot:  hermes -z \"your task\" --provider pi-bolt -m anthropic/claude-sonnet-4.5"
say "  3. In chat, the baked-in skills are ready: /100x, /ub-mode, /chisle, /uniterm"
say "  4. Local models instead? point model.base_url at Atomic Chat (http://localhost:1337/v1)"
say "     or Unsloth/llama.cpp/vLLM (http://localhost:8080/v1, :8000/v1) with provider: custom."
if [ "$DRY_RUN" = true ]; then
    say ""
    warn "dry run — nothing was installed or written."
fi
