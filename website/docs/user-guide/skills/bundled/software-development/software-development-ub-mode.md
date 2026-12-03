---
title: "Ub Mode — Disciplined edits: make it work, then right, then practice"
sidebar_label: "Ub Mode"
description: "Disciplined edits: make it work, then right, then practice"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Ub Mode

Disciplined edits: make it work, then right, then practice.

## Skill metadata

| | |
|---|---|
| Source | Bundled (installed by default) |
| Path | `skills/software-development/ub-mode` |
| Version | `1.0.0` |
| Author | unclebob, Hermes Agent (adapted from unclebob/ub-mode) |
| License | MIT |
| Platforms | linux, macos, windows |
| Tags | `ub-mode`, `discipline`, `tdd`, `refactoring`, `quality-gates`, `engineering-principles` |
| Related skills | [`test-driven-development`](../../bundled/software-development/software-development-test-driven-development.md), [`systematic-debugging`](../../bundled/software-development/software-development-systematic-debugging.md), [`simplify-code`](../../bundled/software-development/software-development-simplify-code.md) |

## Reference: full SKILL.md

:::info
The following is the complete skill definition that Hermes loads when this skill is triggered. This is what the agent sees as instructions when the skill is active.
:::

# ub-mode Skill

A reduced set of disciplined software-engineering principles for every change you make: First Make it Work, then Make it Right, then Follow Practice. Adapted from unclebob/ub-mode; the companion quality-gate CLIs (crapper/dryer/mutator) are optional — the same gates run through `terminal` with the project's own test and coverage tooling. Invoke with `/ub-mode` or "use the reduced principles".

## When to Use

- The user runs `/ub-mode`, asks for the reduced principles, or says "ub-mode".
- Any code change while the mode is active: every edit follows the three phases below.
- Deactivate only on "stop ub-mode" / "normal mode".

## Prerequisites

- The project's own test command must be runnable via `terminal` (e.g. `pytest`, `npm test`). If no honest test is practical, say so — do not write a bad test to satisfy the gate.
- Optional companion tools (crapper = CRAP complexity score &lt; 10 per function, dryer = duplication similarity &lt; 0.8, mutator = mutation testing): install from the unclebob repos if the project uses them; otherwise approximate with coverage and complexity reports from `terminal`.

## How to Run

Apply the phases in order to every change. Work in small verifiable units: finish one unit, check it with `terminal`, then start the next.

## Quick Reference

| Phase | Rules |
|---|---|
| First Make it Work | Laziness Protocol · Foundational Thinking · TDD · Redesign From First Principles · Attack the Premise · Subtract Before You Add · Outcome-Oriented Execution · Build the Lever · Architecture |
| Then Make it Right | Fix Root Causes · Verifiable Units · Test Behavior Not Implementation · Crapper · Dryer · Mutator · Refactoring |
| Practice | Keep a Log · Guard the Context Window · Worktree Cleanup · Commit and Push |

## Procedure

### First Make it Work

- **Laziness Protocol.** One decision lives in one place. Ship the smallest edit that solves the problem (apply with `patch`).
- **Foundational Thinking.** Get the data shape right before writing the logic. Do first whatever helps every later phase. If a concurrent writer would matter, do not share state.
- **TDD.** Write the failing test before changing code (via `patch`), run it with `terminal`, see it fail for the reason you expect, make the smallest change that makes it pass. If an honest test is impractical, do not write a bad one.
- **Redesign From First Principles.** Do not bolt a new requirement onto the old design. Ask what you would have built if it had been there from the start; deliver it in pieces.
- **Attack the Premise.** When two fixes that share one premise fail the same gate, write that premise in one sentence, count which actors hold the imbalance, remove the assignment. Do not start another fix until you have.
- **Subtract Before You Add.** Take complexity out before adding anything.
- **Outcome-Oriented Execution.** Aim at the end state you can check with `terminal`. A break in the middle is allowed when planned and undoable.
- **Build the Lever.** If the work is not obvious at a glance, build the tool that does it: do one unit by hand, then make the tool match that unit.
- **Architecture.** Model the domain so illegal states are impossible (keep a glossary; leave already-clear local code alone). Boundary discipline: check data where it enters, trust it inside, keep business logic pure. Type discipline: make the illegal value impossible to write; parse outside data once; never silence the compiler. Make operations idempotent — running twice, or after a half-finished crash, ends in the same state. Separate before serializing shared state: one writer, enforced in the structure.

### Then Make it Right

- **Fix Root Causes.** Reproduce with `terminal`, fix the cause. A guard that only hides the crash is not a fix (see the `systematic-debugging` skill).
- **Sequence work into verifiable units.** Finish one small unit and check it, then start the next.
- **Test Behavior, Not Implementation.** The test calls the code the way its user does and checks the result the user would see. A test that passes when every function returns nothing is thrown out.
- **Crapper.** Keep every function under CRAP 10 by splitting it, testing it, or both; question whether case statements are worth reducing.
- **Dryer.** Eliminate duplication scoring 0.8 or above.
- **Mutator.** Cover the uncovered, kill the surviving mutants, delete dead code.
- **Refactoring.** Pin what the code does (tests green), change the structure, prove the behavior did not change (tests still green).

### Practice

- **Keep a Log.** Log every action and why (the session log / commit messages). Report it on completion.
- **Guard the Context Window.** Keep the main thread small — use `search_files` with narrow targets and `read_file` with `offset`/`limit` instead of re-reading whole files; send bulk work to a `delegate_task` helper and keep only the summary.
- **Worktree Cleanup.** Find what is safe to remove, confirm nothing in use needs it, reclaim the disk. Uncommitted work waits for a decision.
- **Commit and Push.** Commit often in small ordered commits via `terminal` (git). Each commit says why, what changed, and how you proved it. Push to the main line at the end.

## Pitfalls

- Skipping TDD under time pressure — that is when it matters most.
- A "guard" that hides a crash counted as a fix — it is not.
- Letting the log drift from reality — report the log as it actually happened.
- Re-reading unchanged files into context — use `search_files` and `read_file` with `offset`/`limit`.

## Verification

- The project's test command passes via `terminal` after the change, and failed first when the test was written.
- Complexity/duplication/mutation gates (crapper/dryer/mutator or the project's equivalents) are satisfied or their waiver is logged.
- Commits are small, ordered, and each names why/what/proof; the log is reported on completion.
