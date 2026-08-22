# Phase 9 PRD — League-kit interop (`reference-v3`)

**Version:** 1.00 · **Status:** ◐ approved · **Updated:** 2026-08-23

> Phase-scoped PRD. Inherits the project [PRD.md](../../PRD.md); do not restate it — capture
> only what is specific to this phase. Numbers come from [PARAMETERS.md](../../PARAMETERS.md)
> and, where the league kit pins a value the book does not carry, from the kit file and line
> cited in `config/<role>/kit.json`'s `_sources` block.

## Goal

Speak the league's reference wire (`wire_shape: reference-v3`) as a **second, additive**
protocol, so that a series against a kit-conformant opponent is playable, settleable and
reportable — without changing the v1.00 protocol phases 2–8 delivered, and without any agent
deciding anything that belongs to a human on league day.

## Why this phase exists

Phases 1–8 built a complete agent pair against the **book**. The league's distributed kit plays
the same game over a different wire: different message shapes, a different hashing preimage, a
sequential thief-first turn order, and a different artifact grammar. Two conformant agents
speaking different wires play **no** game, and [RULES.md](../../RULES.md) rule 35 then scores
**zero for both teams** on the missing report. Phase 9 removes that failure mode.

## Requirements covered

Phase 9 is an interop layer, not a new requirement family; it re-satisfies existing REQ-IDs
across a second wire. The rows it must not break:

| REQ family | What this phase must preserve on the new wire |
|---|---|
| BASE-* | board, movement, barrier quota, capture families (`board.py`, `engine.py`, `outcome.py`) |
| NET-* | two processes, no shared runtime state (rule 2) — see [PRD_kit_interop.md](../../PRD_kit_interop.md) §4 |
| STRAT-* | the algorithm chooses the move; the LLM never does (rule 25) |
| LANG-* | hints decoded and composed by the language layer, within `hint_max_words` |
| SEC-* | commit-reveal with `secrets`-generated nonces, verified with `compare_digest` |
| SUB-* | the four counted artifacts, the report, the ledger, rules 35/38/49/52 |

## Acceptance criteria (= §10.4 milestone gate)

1. **The distributed vectors pass.** Every case of the kit's `canonical_json`,
   `commit_reveal` (including the divergent forms, which must **not** match), `terms_signature`,
   `game_uid`, `pheromone`, `scent_book_v3`, `locked_model`, `smell_binding`, `turn_message`,
   `delivery_contract`, `pairing_declaration`, `uid_declaration` and `report_consensus` fixtures
   is reproduced as a test under `tests/unit/kit/`, asserted against a copy of the kit's own
   JSON rather than against our reading of it.
2. **A loopback series settles.** Our police process and our thief process play a full
   `num_games` = 6 sub-game series against each other over the kit wire, both sides audit each
   other's records clean, and a validated four-file artifact bundle is written under
   `game_artifacts/kit/<game_id>/`.
3. **Nothing about league day is decided by an agent.** `config/<role>/kit.json` ships
   `"protocol": "pursuit-v1"` and `"num_games_declared": null`; kit mode refuses to start while
   the declaration is null, naming [KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md); the opponent
   slots in `league.json` stay `null`; and no send, no opponent and no games-played number is
   chosen anywhere in this phase's output.

## In scope / Out of scope (this phase)

- **In:** `src/pursuit/kit/` (the whole `reference-v3` surface — hashing, config, scent, locks,
  messages, delivery, rules, transport, artifacts, the strategy bridge, the series driver, the
  gateway and reporting); `config/<role>/kit.json`; `tests/unit/kit/`; the `scripts/kit_*.py`
  shells; this triplet, [PRD_kit_interop.md](../../PRD_kit_interop.md) and
  [KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md).
- **Out:** any change to the v1.00 protocol (`src/pursuit/network/tools.py`, `envelope.py`,
  `handshake*.py`, `security/commit_pack.py`); any change to the strategy itself; executing the
  kit clone or vendoring its code; playing a scored game, sending mail, arranging an opponent, or
  choosing the games-played value — all four are human-only and live in the runbook.

## Dependencies

- Depends on: Phase 8 (published repos, submission machinery), Phase 7 (the mail path and the
  ledger), Phase 6 (commit-reveal discipline), Phase 4 (the language layer the bridge reuses).
- External: the course-distributed league kit, as a **read-only reference clone outside this
  repository**. Nothing under it is executed, installed or copied into the tree except the
  vector JSON fixtures, which are attributed in the tests that read them.
- New libraries: none. The kit's sole dependency (`fastmcp`) is already ours.

## Success metrics & test scenarios

| Scenario | How it is checked |
|---|---|
| Vector conformance | `uv run pytest tests/unit/kit -q` — every distributed case as a fixture |
| Divergent forms | The three published commit constructions and the spaced canonical form must produce hashes that do **not** match ours |
| Ordered delivery | `inbox.py` under a fake clock: reorder window, duplicate absorption, equivocation raised when two different commits arrive for one step |
| Rule 46 / 47 endings | A barrier placed on the thief's cell and a boxed-in thief both settle as captures, and the thief **says** the concession |
| Illegal-move fallback | A brain move that is illegal under kit physics falls back to the nearest legal token and is logged, never silently dropped |
| Regime B | The bridge calls the belief adapter with `known_cell=None`; a test asserts the rival cell is never read |
| Loopback series | Six sub-games, mutual audits clean, one `game_uid` across all four files, `validate_bundle` clean |
| Settlement guard | An incomplete series **refuses** to produce a report (WARNINGS §1) |
| Gate | `ruff check` 0 violations; `sh scripts/check_line_limit.sh` 0 violations; project coverage floor ≥ 85% |
