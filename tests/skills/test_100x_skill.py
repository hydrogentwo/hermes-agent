"""Contract tests for the bundled 100x skill (adapted from DeadInternetStudios/100x-engineer-skill)."""

from __future__ import annotations

import re
from pathlib import Path

import hermes_yaml as yaml

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "software-development" / "100x"

MODERN_SECTIONS = [
    "## When to Use",
    "## Prerequisites",
    "## How to Run",
    "## Quick Reference",
    "## Procedure",
    "## Pitfalls",
    "## Verification",
]

HERMES_TOOLS = {"terminal", "read_file", "search_files", "patch", "browser_exec", "vision_analyze", "delegate_task"}


def _load():
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert content.startswith("---")
    m = re.search(r"\n---\s*\n", content[3:])
    fm = yaml.safe_load(content[3 : m.start() + 3])
    return fm, content


def test_frontmatter_contract():
    fm, _ = _load()
    assert fm["name"] == "100x"
    desc = fm["description"]
    assert len(desc) <= 60 and desc.endswith(".")
    for field in ("version", "author", "license", "platforms"):
        assert fm[field], field
    tags = (fm.get("metadata") or {}).get("hermes", {}).get("tags")
    assert tags
    # attribution: upstream author first
    assert "DeadInternetStudios" in fm["author"]


def test_modern_section_order():
    _, content = _load()
    assert re.search(r"^# 100x Skill$", content, re.MULTILINE)
    positions = []
    for section in MODERN_SECTIONS:
        idx = content.find("\n" + section + "\n")
        assert idx != -1, f"missing section {section}"
        positions.append(idx)
    assert positions == sorted(positions), "sections out of the modern order"


def test_references_native_hermes_tools_in_backticks():
    _, content = _load()
    backticked = set(re.findall(r"`([a-z_]+)`", content))
    assert HERMES_TOOLS & backticked, "skill must reference native Hermes tools in backticks"


def test_pipeline_stages_and_modes_present():
    _, content = _load()
    for stage in ("Stage 1", "Stage 4", "Stage 5", "Stage 6", "Stage 8"):
        assert stage in content
    for phrase in ("3 versions", "5 rounds of judging", "max 5 subagents"):
        assert phrase in content
    for mode in ("mockup", "wrapup", "overnight", "grind", "solo", "status"):
        assert mode in content


def test_references_file_exists_and_documents_state_files():
    ref = SKILL / "references" / "pipeline.md"
    assert ref.is_file()
    text = ref.read_text(encoding="utf-8")
    for artifact in ("project.md", "STATE.md", "decisions.tsv", "REPORT.md"):
        assert artifact in text


def test_must_not_break_gate_is_real():
    _, content = _load()
    assert "must not break" in content.lower()
    # the gate must show the check failing first, not just passing
    assert "could fail" in content or "goes red" in content or "failing" in content.lower()
