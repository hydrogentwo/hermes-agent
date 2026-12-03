---
title: "100X — Run one build brief end-to-end to a verified prototype"
sidebar_label: "100X"
description: "Run one build brief end-to-end to a verified prototype"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# 100X

Run one build brief end-to-end to a verified prototype.

## Skill metadata

| | |
|---|---|
| Source | Bundled (installed by default) |
| Path | `skills/software-development/100x` |
| Version | `1.0.0` |
| Author | DeadInternetStudios, Hermes Agent (adapted from DeadInternetStudios/100x-engineer-skill) |
| License | MIT |
| Platforms | linux, macos, windows |
| Tags | `100x`, `build`, `prototype`, `pipeline`, `verification`, `review`, `polish`, `ship` |
| Related skills | [`test-driven-development`](../../bundled/software-development/software-development-test-driven-development.md), [`systematic-debugging`](../../bundled/software-development/software-development-systematic-debugging.md), [`requesting-code-review`](../../bundled/software-development/software-development-requesting-code-review.md), [`spike`](../../bundled/software-development/software-development-spike.md) |

## Reference: full SKILL.md

:::info
The following is the complete skill definition that Hermes loads when this skill is triggered. This is what the agent sees as instructions when the skill is active.
:::

# 100x Skill

One thread, one run, one prototype worth keeping. Give it one job — a feature or a small app — and it plans the work, builds it, polishes it, proves the one thing that must not break, and gets it reviewed. It does not stop at "kinda works": the last 10% is the point. Adapted from the 100x-engineer-skill project to run on Hermes' native tools.

## When to Use

- The user starts a message with `100x` (with or without a brief), or asks for a prototype worth keeping.
- A small edit does NOT need this skill: make the edit, run the project's check once via `terminal`, commit, reply in three lines, stop.
- A big change to a repo with history gets a branch `100x/<slug>`; stage only your own files and leave the user's uncommitted work untouched.

## Prerequisites

- A writable working directory. An empty folder (or one holding only the brief) is used directly; otherwise create `./<slug>/` (the goal in at most four lowercase hyphenated words) and work there.
- Hermes tools used throughout: `terminal` for builds/tests/git, `read_file` and `search_files` for code, `patch` for edits, `browser_exec` and `vision_analyze` for visual checks, `delegate_task` for a second-opinion review.
- Optional: a second model for review via `delegate_task` (the "judge"). Without one, review your own work in writing from another chair and say so in the report.

## How to Run

1. Read the message before anything is created. A message that is not a brief (a lone unknown word, a question) gets one short question first — build nothing until it is answered. Ask when the brief has two readings that would build different things; never ask about taste forks (build both behind a switch) or cheap reversible choices.
2. Fit check: new project → current folder or `./<slug>/`; big change → branch `100x/<slug>`; small edit → do it and stop (see When to Use).
3. Open the run state in `.100x/`: write `.100x/project.md` (the brief word for word, then the longer prompt you inferred — decide and log inside it, never ask when you can reasonably infer), `.100x/STATE.md` (`Stage:`, `Next:`, `Open risks:`), `.100x/decisions.tsv` (one row per decision: what, why, reversible?). Add `.100x/` to `.git/info/exclude` so run state stays out of the repo.
4. Send the pre-flight (at most 12 lines): goal, the asks, the moment, the riskiest unknown, the one thing that must not break, number phrases in effect (below), time, and at most three assumptions. Paste the sent lines under `## Pre-flight` in `project.md`, then keep working.
5. Run the pipeline below. At the end of every stage: update `.100x/STATE.md`, close the asks that stage satisfied with evidence, commit, and log a row in `decisions.tsv`.

Number phrases in the brief change the run — name them in the pre-flight or say there are none: `3 versions` builds N versions and finishes the best; `for 10 hours` / `until 6am` uses all that time (finish refuses before it is over); `5 rounds of judging` sets review rounds; `max 5 subagents` caps parallel `delegate_task` helpers (default 1).

## Quick Reference

| Stage | You do | Ends when |
|---|---|---|
| 0. Open | pre-flight + `.100x/` state (How to Run) | pre-flight sent and saved |
| 1. Core | build the riskiest slice, score it ready-to-ship / fine / needs work | verdict row with evidence |
| 2. Build | the first full version | it runs; the quick check is clean |
| 3. Depth | top predicted next asks behind seams, each with a cut hint | each has a cut hint |
| 4. Polish | three passes — structure, then craft, then the moment — a judge in every pass | each pass has before/after counts and its judge answered |
| 5. Must not break | prove the one critical thing, after showing it could fail | the check passes |
| 6. Review | code, then UX, then the ship test; up to the rounds phrase (default 5) | all rounds done or green light |
| 7. Ship | preview deploy only | URL or a stated reason |
| 8. Finish | final report | report written |

Modes (pick by asking for them by name in the message): `mockup` (idea as running code, fast, ends UNREVIEWED), `wrapup` (deadline mode: main path works, rest hidden), `overnight` (watchdog on, never ask — decide, infer, log), `report` (what finished, ranked; nothing builds), `continue` (pick up the unfinished run in this folder), `judge` (judge rounds on what is built; nothing new builds), `grind` (judge → fix → judge until ship-ready; stops after 3 fruitless ship tests, 15 rounds, or no clock room), `solo` (whole run in this chat, self-judged, says so), `status` (where we are, at most six lines), `adhd` (short back-and-forth, one question at a time, nothing builds until "go").

## Procedure

**Stance.** Morning test: the user opens it cold — in 60 seconds they feel something, in five minutes they know if it deserves more time. Name the one moment that makes someone want this; everything serves it. Options by default: at every taste fork build both behind a switch, better one default. Founder effort: over-build, then make cutting cheap — each extra feature behind one seam with a cut hint. Prototype first, bugs later: impressive first, then test the one thing that must not break after the third polish pass and before review. Real art: gray boxes, emoji icons and stock placeholders are unfinished work. No rework: the final message ends the work — build or list the likely next asks before finishing. Quiet machine: never play audio; mute browsers you drive with `browser_exec`. Plain words: never show a setting name or stage name as if it were English. Short, never thin: no pasted code dumps — name file and line; keep every error, trade-off and exact number; a short message never hides a failure.

**Stage 1 — Core.** Build the riskiest slice only. Score it: ready to ship / fine / needs work, with evidence (a `terminal` output, a `vision_analyze` screenshot read). Log the verdict row in `decisions.tsv`.

**Stage 2 — Build.** The first full version. It must run: start it with `terminal`, capture the output, fix until the quick check is clean.

**Stage 3 — Depth.** Predict the top next asks and build them behind seams (flags, config, routes) so each can be cut cheaply. One seam per feature, each listed with its cut hint.

**Stage 4 — Polish.** Three passes in order: structure (layout, hierarchy), craft (typography, spacing, motion), the moment (the one thing that makes someone say they want this). Each pass gets a judge (`delegate_task` to a second model, or self-review from another chair) and before/after counts (tokens, lines, screenshot diff via `vision_analyze`).

**Stage 5 — Must not break.** Identify the one thing that must not break (checkout, login, the core save). Write the check that goes red on failure, show it can fail, then make it pass. Run it with `terminal`.

**Stage 6 — Review.** Up to the rounds phrase (default 5): code review (correctness, root causes — see the `systematic-debugging` skill), then UI/UX review, then the ship test. Triage findings with `search_files` + `read_file`, fix, re-run. In `grind` mode, add ship tests until one is green.

**Stage 7 — Ship.** Preview deploy only (e.g. `vercel deploy` preview via `terminal`, or a local server). Record the URL or the stated reason there is none.

**Stage 8 — Finish.** Write `.100x/REPORT.md` and reply: what changed, what failed, what is left, the ship URL, screenshots (captured with `browser_exec`, read back with `vision_analyze`). Keep the reply scannable: answer on line one, at most three points, the one question last with your guess attached.

## Pitfalls

- Skipping Stage 5 ("it kinda works") — the exact failure this skill exists to prevent. No "done" without the must-not-break check green.
- Letting the run state leak into git — `.100x/` belongs in `.git/info/exclude`, not committed.
- Asking instead of deciding when the user is away (overnight / fill clock) — take the most reasonable reading, cheapest reversible choice, log a `decisions.tsv` row.
- Building the taste fork the user did not ask about — build both behind a switch, don't interrogate.
- Hiding a failure in a short message — brevity cuts words, never facts.
- Double-executing tools when the backend already ran them (e.g. the pi-bolt provider runs Pi-Bolt's own tools) — don't re-run what the backend reports as done.

## Verification

- `.100x/STATE.md` shows `Stage: 8. Finish` and `Next:` is empty; `decisions.tsv` has a row per decision.
- The must-not-break check passes in `terminal` output captured during Stage 5.
- Review rounds are answered in the report; in `solo` mode the self-review is written out and labeled.
- The final reply names the ship URL (or the reason there is none), what failed, and what is left.
