"""Contract tests for the bundled ub-mode skill (adapted from unclebob/ub-mode)."""

from __future__ import annotations

import re
from pathlib import Path

import hermes_yaml as yaml

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "software-development" / "ub-mode"

MODERN_SECTIONS = [
    "## When to Use",
    "## Prerequisites",
    "## How to Run",
    "## Quick Reference",
    "## Procedure",
    "## Pitfalls",
    "## Verification",
]


def _load():
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert content.startswith("---")
    m = re.search(r"\n---\s*\n", content[3:])
    fm = yaml.safe_load(content[3 : m.start() + 3])
    return fm, content


def test_frontmatter_contract():
    fm, _ = _load()
    assert fm["name"] == "ub-mode"
    desc = fm["description"]
    assert len(desc) <= 60 and desc.endswith(".")
    for field in ("version", "author", "license", "platforms"):
        assert fm[field], field
    assert (fm.get("metadata") or {}).get("hermes", {}).get("tags")
    assert "unclebob" in fm["author"]


def test_modern_section_order():
    _, content = _load()
    assert re.search(r"^# ub-mode Skill$", content, re.MULTILINE)
    positions = []
    for section in MODERN_SECTIONS:
        idx = content.find("\n" + section + "\n")
        assert idx != -1, f"missing section {section}"
        positions.append(idx)
    assert positions == sorted(positions)


def test_three_phases_all_present():
    _, content = _load()
    assert "First Make it Work" in content
    assert "Then Make it Right" in content
    assert "Practice" in content


def test_reduced_principles_kept():
    _, content = _load()
    for principle in (
        "Laziness Protocol", "TDD", "Attack the Premise", "Subtract Before You Add",
        "Fix Root Causes", "Test Behavior, Not Implementation", "Crapper", "Dryer",
        "Mutator", "Keep a Log", "Guard the Context Window", "Worktree Cleanup",
        "Commit and Push",
    ):
        assert principle in content, principle


def test_tdd_gate_ordered_red_then_green():
    _, content = _load()
    tdd = content[content.find("**TDD.**"):]
    assert "failing test before" in tdd
    assert "fail for the reason you expect" in tdd
    assert "smallest change that makes it pass" in tdd
    assert "do not write a bad one" in tdd


def test_uses_hermes_tools_in_backticks():
    _, content = _load()
    backticked = set(re.findall(r"`([a-z_]+)`", content))
    assert {"terminal", "patch", "read_file", "search_files", "delegate_task"} & backticked
