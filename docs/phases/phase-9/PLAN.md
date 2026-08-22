# Phase 9 PLAN — League-kit interop (`reference-v3`)

**Version:** 1.00 · **Updated:** 2026-08-23

> Phase-scoped architecture. Inherits the project [PLAN.md](../../PLAN.md); captures only the
> design specific to this phase. The mechanism-level document is
> [docs/PRD_kit_interop.md](../../PRD_kit_interop.md) — read it first; this plan is the build
> shape, not a second copy of the protocol.

## 1. Shape

One package, `src/pursuit/kit/`, additive to `src/pursuit/network/`. Selection is a config leaf,
not a code branch scattered through the tree: `config/<role>/kit.json` `"protocol"` reads
`pursuit-v1` (shipped) or `reference-v3`. The v1.00 modules are not edited by this phase.

Two role processes stay two processes (rule 2). A stateless **gateway** gives the opponent one
public address and forwards each inbound call to whichever role process owns the current
sub-game; outbound calls never pass through it.

## 2. Components & files

Every file ≤ 150 code lines; splits below are the line gate, not conceptual boundaries.

| Module / file | Responsibility |
|---|---|
| `src/pursuit/kit/canonical.py` | the one canonical form; `commit`, `terms_signature`, `game_uid`, `game_id`, `new_nonce` |
| `src/pursuit/kit/consensus.py` | the spaced second canonical form: consensus scope + signature |
| `src/pursuit/kit/config.py` · `kit_config_fields.py` · `kit_config_read.py` | fail-loud `kit.json` loader, typed blocks, cross-check against `game_params.json` / `scent.json` |
| `src/pursuit/kit/budgets.py` · `deadlines.py` | timing budgets and the only module that knows the time |
| `src/pursuit/kit/scent.py` · `scent_book.py` · `scent_keys.py` | the two registered models and the `"r,c"` grid format |
| `src/pursuit/kit/locks.py` · `locks_docs.py` · `locks_registry.py` | the eight lock docs, their hashes, and the four §7 decisions |
| `src/pursuit/kit/messages.py` · `messages_validate.py` | the four message shapes and their pre-state-change refusals |
| `src/pursuit/kit/inbox.py` | reorder window, duplicate absorption, equivocation |
| `src/pursuit/kit/board.py` · `engine.py` · `engine_terminal.py` · `outcome.py` | the game as the kit plays it — local truth only |
| `src/pursuit/kit/tools.py` · `client.py` | inbound four tools; outbound at-least-once client |
| `src/pursuit/kit/artifacts.py` · `artifact_names.py` · `artifact_schema.py` | the four counted writers, filename grammar, schema prose |
| `src/pursuit/kit/brain_bridge.py` · `bridge_actions.py` · `bridge_physics.py` · `hint_bridge.py` | our strategy and language layer behind the kit's observation |
| `src/pursuit/kit/records.py` · `audit.py` | sealed records and the mutual audit |
| `src/pursuit/kit/negotiate.py` | greeting, verification, the refusal codes |
| `src/pursuit/kit/turn.py` | `SubGamePeer` — one sub-game from this seat |
| `src/pursuit/kit/series.py` · `runtime.py` | the six-sub-game driver and the per-role process wiring |
| `src/pursuit/kit/gateway.py` · `report.py` | the routing proxy; the series report assembly |
| `scripts/kit_gateway.py` · `kit_launch.py` · `kit_report.py` | thin CLI shells over the above |
| `config/police/kit.json` · `config/thief/kit.json` | byte-identical; every leaf cited in `_sources` |
| `tests/unit/kit/**` | one test file per module; `vectors/` and `fixtures/` copied from the kit |

## 3. Interfaces & contracts

**MCP tools exposed (both the role processes and the gateway):** `negotiate(message: dict)`,
`receive_turn(message: dict)`, `submit_audit(payload: dict)`, `receive_control(message: dict)`.
Each validates, enqueues onto one of four `asyncio.Queue`s, and returns `{"ok": True}` without
blocking on a game decision.

**Outbound:** `KitPeerClient(url, net: NetworkParams)` with `negotiate`, `send_turn`,
`send_audit`, `send_control`, using the retry/backoff ladder already configured for the v1.00
client (Table 19: 3 retries minimum, 5 s backoff minimum, 30 s response timeout).

**Wire data shapes:** the four dataclasses of `messages.py`; `TurnMessage.to_wire` emits explicit
nulls, `Negotiation.to_wire` omits `None`; `from_wire` ignores unknown keys in both directions.

**Coordinates:** `[row, col]` lists on the wire, origin top-left, 0-based. Moves are the five
tokens `MOVE:N` / `MOVE:S` / `MOVE:E` / `MOVE:W` / `STAY`. Our internal `Coord` convention is
converted **explicitly** at `bridge_physics.py`, never assumed to match.

**Config contract:** no leaf has a default. `num_games_declared: null` makes kit mode refuse to
start, naming [KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md). Terms that also exist in
`game_params.json` / `scent.json` must be equal, or the loader raises naming the key.

## 4. Build order

Three waves, each importable by the next and none redefining the previous wave's names.

| Wave | Modules |
|---|---|
| 1 — spec-driven, independent | canonical · locks · scent · messages · inbox/deadlines · board/engine/outcome · tools/client · artifacts/consensus · the strategy bridge |
| 2 — depends on wave 1 | records/audit · negotiate · turn · gateway · report |
| 3 — integration | series · runtime · the `scripts/kit_*.py` shells |

## 5. Phase ADRs

Protocol-level decisions live in [PRD_kit_interop.md](../../PRD_kit_interop.md) §5 as D9-1…D9-14
and are not repeated. The build-level decisions are:

| # | Decision | Rationale | Alternative / trade-off |
|---|----------|-----------|-------------------------|
| P9-1 | Port the kit, never vendor or execute it | Third-party code in the tree would run outside our gates and outside the 150-line rule; the clone stays read-only reference | Vendoring `sparring/` — faster, but the grader would be reading someone else's code as ours |
| P9-2 | Additive package, `"protocol"` config leaf, v1.00 untouched | A regression in the wire we already proved is the expensive failure; a config leaf makes the opt-in a human's edit | Refactoring both wires behind one abstraction — cleaner on paper, and it puts phases 2–8 at risk for a wire we may not play |
| P9-3 | Assert against copies of the kit's own vector JSON, not hand-written expectations | A hand-written expectation encodes our *reading*; the fixture encodes the kit's | Transcribing values into tests — shorter, and silently wrong exactly where it matters |
| P9-4 | A stateless gateway rather than a shared role registry | Rule 2 forbids shared runtime state; a proxy that holds a URL holds no game state | One process playing both roles — simpler, and a disqualification |
| P9-5 | Reuse `brain_wiring.build_turn_collaborators` instead of a kit-specific policy | The strategy is the deliverable and must be the same one on both wires | A greedy stand-in — easy, and it would make the interop run evidence of nothing |
| P9-6 | Regime B in the bridge: `BeliefAdapter.decide(..., known_cell=None)`, inbound scent folded in as a likelihood that never zeroes a cell | Under `reference-v3` the rival's cell is structurally off the wire; a zeroed cell is an unrecoverable belief | Passing a placeholder cell through — the brain might read it, which is the rule-8/9 trap |
| P9-7 | Reuse `live_send_core.send_once` and `league_ledger.record_league_game` for the report | The mail path and the rule-52 bounds are already built, gated and audited | A kit-specific sender — a second, ungated path to the lecturer's address |

## 6. Test plan (TDD)

- **Unit:** one test file per module, happy path **and** error case for every public function.
  Every external service mocked — no network, no LLM, no mail in any test.
- **Vectors:** the kit's distributed JSON copied under `tests/unit/kit/vectors/` and
  `fixtures/`, attributed in the tests that read them, asserted case by case including the
  negative cases (divergent commit forms must not match; a mutated bundle must fail validation).
- **Clocks:** `FakeClock` everywhere a deadline is exercised, so a seeded replay stays
  reproducible and no test sleeps.
- **Integration:** a loopback series — our police process against our thief process over the kit
  wire, six sub-games, mutual audits clean, one `game_uid` across four files.
- **Coverage target:** ≥ 85% (`fail_under = 85`), project-wide.
- **Gate:** `uv run pytest tests/unit/kit -q`, `uv run ruff check src/pursuit/kit tests/unit/kit
  scripts`, `sh scripts/check_line_limit.sh`.

## 7. Per-mechanism PRDs written this phase

- [`docs/PRD_kit_interop.md`](../../PRD_kit_interop.md) — the `reference-v3` wire: protocol
  surface, module map, pinned decisions D9-1…D9-14, risks.

## 8. Human-only work this phase produces but does not perform

[KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md) is a deliverable of this phase and an
**instruction for a person**: agreeing terms with an opponent, editing the two config files,
launching the processes, rehearsing against the kit, sending the report and recording the
ledger. No agent performs any of it.
