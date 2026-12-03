# 100x pipeline reference

Stage details adapted from DeadInternetStudios/100x-engineer-skill. The state files
live in `.100x/` (kept out of git via `.git/info/exclude`):

- `project.md` — the brief verbatim, the expanded prompt, the sent pre-flight.
- `STATE.md` — `Stage:`, `Next:`, `Open risks:`; how a resumed thread knows where it stands.
- `decisions.tsv` — `tsv` rows: timestamp, decision, why, reversible?, cost of being wrong.
- `REPORT.md` — final report: what changed, what failed, what is left, ship URL, gallery.

## Stage gates

| Stage | Gate (all must hold) |
|---|---|
| 0 Open | pre-flight sent + saved; fit check settled; number phrases named |
| 1 Core | riskiest slice built; verdict row with evidence in `decisions.tsv` |
| 2 Build | first full version runs; quick check clean in `terminal` |
| 3 Depth | each predicted ask behind one seam with a cut hint |
| 4 Polish | 3 passes, each with before/after counts + an answered judge |
| 5 Must not break | red-capable check shown failing, then passing |
| 6 Review | rounds done or green light; triage fixed and re-run |
| 7 Ship | preview URL or stated reason |
| 8 Finish | `REPORT.md` written; final message sent |

## Number phrases

| You read | Effect |
|---|---|
| `3 versions` | build N versions, finish the best |
| `for 10 hours` / `until 6am` | use all that time; finish refuses early |
| `5 rounds of judging` | that many review rounds |
| `max 5 subagents` | cap parallel helpers (default 1) |

## Voice

At most three points, one idea per line, the answer on line one, the one question
last with your guess attached. A status answer is at most six lines. Never show an
internal stage name as if it were English — say "one careful test of the one thing
that must not break", not "after-polish".
