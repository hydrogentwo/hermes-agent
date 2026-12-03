"""Contract tests for the bundled uniterm skill (adapted from ys-ll/uniterm)."""

from __future__ import annotations

import re
from pathlib import Path

import hermes_yaml as yaml

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "devops" / "uniterm"

MODERN_SECTIONS = [
    "## When to Use",
    "## Prerequisites",
    "## How to Run",
    "## Quick Reference",
    "## Procedure",
    "## Pitfalls",
    "## Verification",
]

ALL_MCP_TOOLS = [
    "list_connections", "list_sessions", "connect", "exec_command", "get_command_output",
    "interrupt_command", "list_remote_dir", "upload_file", "download_file",
    "uniterm_exec", "uniterm_exec_result", "uniterm_interrupt",
    "uniterm_capture", "uniterm_collect_output", "uniterm_send_key",
]


def _load():
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert content.startswith("---")
    m = re.search(r"\n---\s*\n", content[3:])
    fm = yaml.safe_load(content[3 : m.start() + 3])
    return fm, content


def test_frontmatter_contract():
    fm, _ = _load()
    assert fm["name"] == "uniterm"
    desc = fm["description"]
    assert len(desc) <= 60 and desc.endswith(".")
    for field in ("version", "author", "license", "platforms"):
        assert fm[field], field
    assert fm["license"] == "Apache-2.0"
    assert (fm.get("metadata") or {}).get("hermes", {}).get("tags")
    assert "ys-ll" in fm["author"]


def test_modern_section_order():
    _, content = _load()
    assert re.search(r"^# uniTerm Skill$", content, re.MULTILINE)
    positions = []
    for section in MODERN_SECTIONS:
        idx = content.find("\n" + section + "\n")
        assert idx != -1, f"missing section {section}"
        positions.append(idx)
    assert positions == sorted(positions)


def test_mcp_transport_and_auth_documented():
    _, content = _load()
    assert "61207" in content
    assert "bearer" in content.lower()
    assert "SHA-256" in content


def test_approval_policies_documented():
    _, content = _load()
    for policy in ("confirm_all", "confirm_dangerous", "bypass"):
        assert policy in content
    assert "dangerous" in content


def test_all_mcp_tools_in_quick_reference():
    _, content = _load()
    for tool in ALL_MCP_TOOLS:
        assert f"`{tool}`" in content, tool


def test_references_file_lists_tools_and_feature_map():
    ref = SKILL / "references" / "mcp-tools.md"
    assert ref.is_file()
    text = ref.read_text(encoding="utf-8")
    for tool in ALL_MCP_TOOLS:
        assert tool in text, tool
    for feature in ("SSH", "SFTP", "RDP", "VNC", "Kubernetes", "Docker", "database"):
        assert feature.lower() in text.lower(), feature


def test_credentials_never_leave_uniterm():
    _, content = _load()
    assert "credentials" in content.lower()
    assert "never" in content.lower()
