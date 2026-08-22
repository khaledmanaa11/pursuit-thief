# Phase 9 TODO — League-kit interop (`reference-v3`)

**Owner:** Khaled (solo) · **Updated:** 2026-08-23

> Phase task list. Mirrors [PLAN.md](PLAN.md) §2 one row per module. `/gsd:verify-work 9` marks
> every row `☑` and ticks the matching rows in the root [docs/TODO.md](../../TODO.md).
> **Status:** ☐ not started · ◐ in progress · ☑ done · **Priority:** P0/P1/P2
>
> **DoD, everywhere below,** means all four of: the module's own test file exists with a happy
> path **and** an error case for every public function (externals mocked, no network/LLM/mail);
> `uv run pytest tests/unit/kit -q` green; `uv run ruff check src/pursuit/kit tests/unit/kit
> scripts` clean; `sh scripts/check_line_limit.sh <files>` clean. Rows that name vector cases
> additionally require those cases asserted against a copy of the kit's own JSON.

## Config

| Task | Pri | Status | Owner | Definition of Done |
|------|-----|--------|-------|--------------------|
| 09-01 `config/{police,thief}/kit.json` | P0 | ☐ | Khaled | Byte-identical in both role directories; every leaf cited in `_sources`; `protocol` ships `pursuit-v1`; `num_games_declared` ships `null` |
| 09-02 `kit/config.py` + `kit_config_fields.py` + `kit_config_read.py` | P0 | ☐ | Khaled | DoD; no default for any leaf; refuses on a terms disagreement with `game_params.json` / `scent.json`, naming the key; refuses to start kit mode while `num_games_declared` is null, naming the runbook |

## Wave 1 — spec-driven

| Task | Pri | Status | Owner | Definition of Done |
|------|-----|--------|-------|--------------------|
| 09-03 `kit/canonical.py` | P0 | ☐ | Khaled | DoD; every `canonical_json`, `commit_reveal`, `terms_signature`, `game_uid` case, and the divergent forms assert **non**-match |
| 09-04 `kit/locks.py` + `locks_docs.py` + `locks_registry.py` | P0 | ☐ | Khaled | DoD; all eight registered docs hash to the pinned `locked_model` values; the four decision functions cover every `pairing_declaration` / `uid_declaration` row |
| 09-05 `kit/scent.py` + `scent_book.py` + `scent_keys.py` | P0 | ☐ | Khaled | DoD; every `pheromone` and `scent_book_v3` case; grid keys absolute `"r,c"`; `{}` handled |
| 09-06 `kit/messages.py` + `messages_validate.py` | P0 | ☐ | Khaled | DoD; every `turn_message` validation case; explicit nulls on `TurnMessage.to_wire`, `None` omitted on `Negotiation.to_wire`; unknown keys ignored inbound |
| 09-07 `kit/inbox.py` + `deadlines.py` + `budgets.py` | P0 | ☐ | Khaled | DoD; every `delivery_contract` case; equivocation raised on two commits for one step; deadlines exercised under `FakeClock` only |
| 09-08 `kit/board.py` + `engine.py` + `engine_terminal.py` + `outcome.py` | P0 | ☐ | Khaled | DoD; rule-46 and rule-47 captures; illegal moves raise; the scoring table asserted equal to `game_params.json` |
| 09-09 `kit/tools.py` + `client.py` | P0 | ☐ | Khaled | DoD; in-memory FastMCP client against the four tools; fake transport for the client; a resent identical message is absorbed, not doubled |
| 09-10 `kit/artifacts.py` + `artifact_names.py` + `artifact_schema.py` + `consensus.py` | P0 | ☐ | Khaled | DoD; the example bundle's consensus signature reproduced from its own fields; `report_consensus` cases; bundle validation passes clean and fails on a mutated copy |
| 09-11 `kit/brain_bridge.py` + `bridge_actions.py` + `bridge_physics.py` + `hint_bridge.py` | P0 | ☐ | Khaled | DoD; Regime-B path asserts the rival cell is never read; illegal-brain-move fallback logged; hint clipped to `hint_max_words` |

## Wave 2 — depends on wave 1

| Task | Pri | Status | Owner | Definition of Done |
|------|-----|--------|-------|--------------------|
| 09-12 `kit/records.py` + `audit.py` | P0 | ☐ | Khaled | DoD; tamper detection on a mutated nonce; binding failure; physics failures (diagonal jump, off-board, quota overflow); a clean sealed chain passes; a divergent-form hash does not |
| 09-13 `kit/negotiate.py` | P0 | ☐ | Khaled | DoD; one test per refusal code, plus the accept path, plus omission-never-refuses in **both** directions |
| 09-14 `kit/turn.py` | P0 | ☐ | Khaled | DoD; loopback pair with fake brains finishing by capture, by survival, and by rule-46 concession; the terminal message carries the answer |
| 09-15 `kit/gateway.py` + `scripts/kit_gateway.py` | P0 | ☐ | Khaled | DoD; routing by the role schedule; forwarding; a call before any sub-game is current refuses with a control message and never crashes |
| 09-16 `kit/report.py` + `scripts/kit_report.py` | P0 | ☐ | Khaled | DoD; an incomplete series **refuses** to report; totals derived not declared; `series_add` tie applied; fake transport for the send; ledger `scored` flag never defaulted |

## Wave 3 — integration

| Task | Pri | Status | Owner | Definition of Done |
|------|-----|--------|-------|--------------------|
| 09-17 `kit/series.py` + `runtime.py` + `main.py` dispatch | P0 | ☐ | Khaled | DoD; per-role process wiring; both-reveal-then-both-verify audit; `subgame_NN.json` plus `config_gNN` / `log_gNN` written per sub-game |
| 09-18 `scripts/kit_launch.py` — loopback launcher | P1 | ☐ | Khaled | DoD; starts police and thief against each other with distinct group ids and no gateway |
| 09-19 Loopback series gate (acceptance criterion 2) | P0 | ☐ | Khaled | Six sub-games settle; mutual audits clean; one `game_uid` across all four files; `validate_bundle` clean |

## Documentation

| Task | Pri | Status | Owner | Definition of Done |
|------|-----|--------|-------|--------------------|
| 09-04d Write the per-mechanism PRD for this phase | P1 | ☑ | Khaled | [`docs/PRD_kit_interop.md`](../../PRD_kit_interop.md) committed (DOC-02) |
| 09-20 Phase triplet | P1 | ☑ | Khaled | [PRD.md](PRD.md), [PLAN.md](PLAN.md), this file, from `docs/phases/_TEMPLATE/` |
| 09-21 [KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md) — the Monday procedure | P0 | ☑ | Khaled | Every human-only step named: terms, config edits, launch order, rehearsal, report, failure playbook |
| 09-22 ROADMAP Phase 9 row + README "League-kit interop (Phase 9)" section | P1 | ☑ | Khaled | `.planning/ROADMAP.md` phase table and detail block; README section between Quality gates and Companion repository |
| 09-96 Refresh the graphify graph after the code lands | P2 | ☐ | Khaled | `.planning/graphs/` regenerated and `GRAPH_REPORT.md` committed |
| 09-99 On verify-work: mark all rows ☑ + tick root `docs/TODO.md` | P1 | ☐ | Khaled | Phase gate met; all TODOs checked (DOC-01) |

## Human-only — NOT tasks for any agent

These belong to [KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md) and are listed so their absence
from the rows above is deliberate rather than an oversight.

- [ ] Agree the 14 terms and the six out-of-band conventions with an opponent team (HUMAN)
- [ ] Enter `num_games_declared`, the opponent's repo URLs and MCP address (HUMAN — rules 38, 49)
- [ ] Run the sparring rehearsal against the kit (HUMAN)
- [ ] Play the counted series and send the report (HUMAN — rules 35, 52)

## Phase gate (§10.4)

- [ ] **Criterion 1** — every distributed vector case reproduced as a passing fixture test
- [ ] **Criterion 2** — a loopback six-sub-game series settles with clean mutual audits and a
      validated four-file bundle
- [ ] **Criterion 3** — `kit.json` still ships `"protocol": "pursuit-v1"` and
      `"num_games_declared": null`; the opponent slots in `league.json` are still `null`; no
      send, no opponent and no games-played number was chosen by an agent
