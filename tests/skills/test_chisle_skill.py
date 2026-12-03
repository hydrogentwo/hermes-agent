"""Contract tests for the bundled chisle skill (adapted from JayPokale/Chisle)."""

from __future__ import annotations

import re
from pathlib import Path

import hermes_yaml as yaml

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills" / "productivity" / "chisle"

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
    assert fm["name"] == "chisle"
    desc = fm["description"]
    assert len(desc) <= 60 and desc.endswith(".")
    for field in ("version", "author", "license", "platforms"):
        assert fm[field], field
    assert (fm.get("metadata") or {}).get("hermes", {}).get("tags")
    assert "JayPokale" in fm["author"]


def test_modern_section_order():
    _, content = _load()
    assert re.search(r"^# Chisle Skill$", content, re.MULTILINE)
    positions = []
    for section in MODERN_SECTIONS:
        idx = content.find("\n" + section + "\n")
        assert idx != -1, f"missing section {section}"
        positions.append(idx)
    assert positions == sorted(positions)


def test_activation_and_deactivation_phrases():
    _, content = _load()
    for phrase in ("chisle mode", "activate chisle", "no fluff", "yagni", "/chisle"):
        assert phrase in content
    for phrase in ("stop chisle", "normal mode"):
        assert phrase in content


def test_efficiency_ladder_rungs_in_order():
    _, content = _load()
    start = content.find("**Code: the efficiency ladder.**")
    assert start != -1
    ladder = content[start:]
    rungs = [
        "needs to exist at all",
        "already in this codebase",
        "stdlib does it",
        "native platform feature",
        "installed dependency",
        "one line?",
        "minimum code that works",
    ]
    pos = [ladder.find(r) for r in rungs]
    assert all(p != -1 for p in pos), "missing ladder rung"
    assert pos == sorted(pos), "ladder rungs out of order"


def test_never_lazy_boundaries_kept():
    _, content = _load()
    for boundary in ("trust boundaries", "security", "accessibility", "explicitly requested"):
        assert boundary in content


def test_context_diet_names_hermes_tools():
    _, content = _load()
    assert "`search_files`" in content and "`read_file`" in content
    assert "offset" in content and "limit" in content
