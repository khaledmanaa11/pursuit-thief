# Session prompt — post-league strategy review

Paste everything below the line into a fresh session.

---

I am Khaled Manaa, team `khm-mn17`, one-person team, *Orchestration of AI Agents* final
project (University of Haifa). Read `CLAUDE.md` first — its standing rules bind you. Repo:
`C:\Users\Hp\OneDrive\Desktop\Semester6\ORCHISTRATION_AI\final_project`, branch `main`.

**This is offline analysis. No live game is running. Do not touch `config/` launch leaves,
do not start a gateway, do not send mail.**

## What I want

On 2026-08-24 I played five complete six-sub-game series against three opponents, plus a
counted series. My cop lost sub-games I do not accept losing. I want you to find out **why**,
from the data, and propose changes to the cop and thief strategy that are justified by
measurement rather than by intuition.

I do not accept losing a sub-game to any opponent. Treat that as the goal even if it is not
fully reachable — I would rather have three well-evidenced improvements than a list of twenty
guesses.

## The data — this is the asset, use it before you read any code

Every directory below holds six `subgame_NN.json` (our sealed chain, outcome, steps, audit,
tokens) and six `log_*_gNN.json` (**both** chains — ours as `records`, the opponent's as
`opponent_records`, exactly as they revealed them).

```
game_artifacts/kit/khm-mn17-vs-salareen/          vs salareen   (3 sub-games were tamper forfeits)
game_artifacts/kit/_friendly-s82kma9e-settled/    vs s82kma9e   friendly
game_artifacts/kit/khm-mn17-vs-s82kma9e/          vs s82kma9e   COUNTED, won 60-40
game_artifacts/kit/_friendly-uoh-mh01-settled/    vs uoh-mh01   friendly, we swept 3/3 as police
game_artifacts/kit/_friendly-uoh-mh01-2-settled/  vs uoh-mh01   friendly, 60-40, only 1 capture in 3
game_artifacts/kit/khm-mn17-vs-uoh-mh01/          vs uoh-mh01   COUNTED
```

The opponent's chain gives you their **actual positions per step** (`state` field,
`self=[r, c]`), so you can reconstruct every sub-game as a full two-sided trajectory and see
exactly where our cop lost contact. Do that before theorising.

**The central question:** the same cop code swept 3/3 as police against `uoh-mh01` in one
friendly and captured only 1 of 3 against the same opponent an hour later. What distinguishes
the sub-games where it captured from the ones where it did not? Distance over time, barrier
spend, belief entropy, hint quality — measure, do not assume.

## Known defects, already diagnosed, NOT fixed

1. **The cop under-uses its barrier quota.** In sub-games where the thief survived it spent 8
   and 11 of 14 barriers, closed to Chebyshev distance 2, then lost contact. The suspected fix
   is tying barrier spend to proximity in `src/pursuit/strategy/kitsearch.py` /
   `kitbrains.py`. Never attempted, never measured.

2. **The book scent model saturates.** We play `multiplicative_book_v1` (agreed with
   `uoh-mh01`; the shipped default is `subtractive_chebyshev_v1`). Its kernel peaks at 0.9 and
   clamps at 0.9, so within two turns a large block of cells sits at max. Measured on a
   12-turn walk: the field's argmax identifies the emitter's true cell **12/12 turns under
   subtractive, 1/12 under the book model**. Consumers normalise (`smell_likelihood`) and take
   argmax (`hottest`), so the channel degrades from a point estimate to a region estimate.
   `config/*/belief.json` → `scent_likelihood.weight` (currently `4.0`) is a config-only lever
   worth testing against the archived games.

3. **`TokenBudget`'s lifetime is one sub-game, not one series**, so the 140,000 degrade rung is
   unreachable. One series hit 227,043 against a ~200,000 ceiling; a later one used 79,370.
   Halving the thresholds was tried and reverted.

## Where the code lives

```
src/pursuit/strategy/kitbrains.py    the cop/thief decision entry points
src/pursuit/strategy/kitsearch.py    search / move selection
src/pursuit/strategy/kitvalue.py     valuation
src/pursuit/strategy/belief*.py      the posterior and its updates
src/pursuit/strategy/scent*.py       scent field handling
src/pursuit/strategy/deception*.py   hint generation and bluffing
docs/STRATEGY.md, docs/PRD_*.md      the design intent
```

## Hard constraints — violating any of these is worse than losing a sub-game

- **Rule 25: the algorithm decides moves, never the language model.** The LLM only decodes
  incoming hints and writes outgoing bluff text. Any proposal that has an LLM choose a move is
  disqualifying.
- **Never invent a numeric value.** Every game number comes from `docs/PARAMETERS.md`. Tuning
  constants that are ours to choose go in `config/`, never hardcoded in `src/`.
- **Never share state between the cop and thief processes** (standing rule 2), and never
  display true board state in the GUI (rules 8–9).
- **Do not touch conformance or anti-cheat paths** to gain strategy: `natural_role`,
  `hottest()`'s lexicographic tie-break, `rival_cell()`'s claim/trail cross-check, the
  commit-reveal canonical form, or the step-0 payload shape. These are interop contracts and
  two of them were negotiated with an opponent today.
- **Gates:** `ruff check` → 0, `pytest --cov` → ≥85%, every file ≤150 code lines,
  `uv` only — never bare `pip`/`python`. Never weaken or delete a test to make something pass.
- **The suite is currently NOT green at HEAD**: ~15 tests fail on a clean checkout (self-assessment
  score field, league-config shipped-slot tests, artifact-dir hygiene). Establish that baseline
  first so you can tell your regressions from the pre-existing ones.

## What "done" looks like

A short written analysis backed by numbers extracted from the artifacts, then **at most three**
proposed changes, each with: the evidence that motivates it, the file it touches, and a way to
measure whether it actually helps — ideally replayed against the archived games rather than
asserted. Land them one at a time with gates green between each.

Do not spawn subagents or workflows unless I ask; I am paying per token.
