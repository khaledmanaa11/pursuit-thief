# PRD — League-kit interop (`wire_shape: reference-v3`)

**Version:** 1.00 · **Status:** approved · **Updated:** 2026-08-23

> Per-mechanism PRD required by [CLAUDE.md](../CLAUDE.md) and
> [SEGAL_GUIDELINES.md](SEGAL_GUIDELINES.md) §2.3, mirroring the section order of
> [PRD_mcp_transport.md](PRD_mcp_transport.md) and [PRD_commit_reveal.md](PRD_commit_reveal.md).
> Inherits the project [PRD.md](PRD.md); it covers only the **second** wire this project can
> speak. Every number is either traced to [PARAMETERS.md](PARAMETERS.md), to
> [RULES.md](RULES.md), or to a named file and line of the third-party league kit, and is
> recorded in `config/<role>/kit.json`'s `_sources` block rather than in code.

---

## 1. Mechanism and scope

The league's reference implementation ("the kit", distributed by the course as a read-only
sparring peer plus a SPEC, a vector suite and an example artifact bundle) plays a **different
wire** from the one this project built in phases 2–8. Both wires describe the same game — the
same 7×7 board, the same barrier quota, the same capture families, the same scoring table — but
they differ in message shape, in hashing preimage, in turn order and in what an artifact is
called. Two conformant agents that speak different wires do not play a bad game; they play
**no** game, and rule 35 then zeroes **both** teams for a missing report.

This mechanism is the second wire, implemented additively as `src/pursuit/kit/` and selected
per role process by `config/<role>/kit.json`:

| `kit.json` `"protocol"` | Wire spoken | Code path |
|---|---|---|
| `"pursuit-v1"` (**shipped value**) | this project's v1.00 protocol, phases 2–8 | `src/pursuit/network/` |
| `"reference-v3"` | the league kit's wire | `src/pursuit/kit/` |

**Nothing in the v1.00 protocol is modified.** `src/pursuit/network/tools.py`,
`envelope.py`, `handshake*.py` and `security/commit_pack.py` are untouched by this mechanism;
the kit layer is a parallel surface, and while `"protocol"` reads `pursuit-v1` the presence of
these files changes no behaviour at all. That is deliberate: the opt-in is a human's edit on
league day, not a default.

**In scope:** the kit's canonical form and every id derived from it; the two registered scent
models and the `smell_grid` wire format; the eight locked-model declarations; the four message
shapes and their validation; ordered at-least-once delivery; board/engine/outcome rules as the
kit plays them; the four counted artifacts and the consensus signature; the four MCP tools in
both directions; and the bridge that puts **our** strategy behind the kit's observation.

**Out of scope:** changing our strategy for the kit (the brain is the same brain), any
execution of the kit clone (it is read-only reference — we port, we never run it), and the
league-day decisions themselves — the opponent, the number of games declared, and the send.
Those are [phase-9/KIT-LEAGUE-RUNBOOK.md](phases/phase-9/KIT-LEAGUE-RUNBOOK.md)'s subject and
belong to a human.

---

## 2. The kit's protocol surface

### 2.1 Four MCP tools, in both directions

Every peer is simultaneously server and client, as in v1.00. The kit's four tool names are the
whole public surface; each validates, enqueues and returns immediately (`{"ok": true}`), and
nothing blocks on a game decision inside a tool call.

| Tool | Carries | Answered with |
|---|---|---|
| `negotiate(message)` | the greeting: identity, `terms`, `nonce`, `signature`, `role`, `sub_game_number`, the four lock hashes, optionally `game_uid` | enqueue onto the agreements queue |
| `receive_turn(message)` | one half-turn: `step`, `commit`, `hint`, `smell_grid`, and the claim fields | enqueue onto the turns queue |
| `submit_audit(payload)` | the end-of-sub-game full reveal: every record with its nonce | enqueue onto the audits queue |
| `receive_control(message)` | refusals and out-of-band notes | enqueue onto the controls queue |

**Push, not request/response.** MCP pushes one way per session, so a peer that only listens
plays nobody. Both sides dial. WARNINGS §2b is explicit that answering a push is not replying
to it, and prescribes both defences: read the response body *and* your queue, and push first
without waiting to be spoken to.

### 2.2 One canonical form, and everything hashed from it

```
json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
```

`ensure_ascii=False` is the single most consequential fact in the kit: a Hebrew hint escaped as
`\uXXXX` hashes differently, and since the opponent re-hashes our revealed payloads at audit,
that mismatch reads as **tampering** and voids the match for both sides. A second, **spaced**
canonical form exists and is used for exactly one thing — the consensus signature (§2.6).

Derived from the compact form: `commit(payload, nonce)`, `terms_signature(terms, nonce)`,
`game_uid(terms, group_a, group_b)`, `game_id(group_a, group_b)`. `game_id` is the **sorted**
pair joined by `-vs-`; naming ourselves first yields one match with two names and two
unjoinable reports (WARNINGS §4).

### 2.3 The 14 signed terms

`TERMS_KEYS` is flat and **closed** — a pair cannot record a choice by adding a key without
breaking the signature, which is why the locked-model declarations of §2.5 exist at all. In
canonical (sorted) order, with the value this project signs and its source:

| # | Key | Our value | Source |
|---|---|---|---|
| 1 | `axis_origin_corner` | `"top-left"` | PARAMETERS Table 13 row 3 (negotiable) |
| 2 | `axis_start_index` | `0` | Table 13 row 4 (negotiable) |
| 3 | `barriers_max` | `14` | Table 15 row 2 (minimum) |
| 4 | `board_size` | `7` | Table 13 row 1 (minimum) |
| 5 | `cop_start` | `[0, 0]` | Table 13 row 6 (negotiable) |
| 6 | `decay_per_step` | `0.1` | Table 16 row 2 (**fixed**) |
| 7 | `emit_intensity` | `0.9` | Table 16 row 1 (**fixed**) |
| 8 | `hint_max_words` | `15` | Table 14 row 2 (negotiable) |
| 9 | `max_steps` | `35` | Table 15 row 3 (minimum) |
| 10 | `min_center_intensity` | `0.5` | **kit** `sparring/config.py:65` — signed, but absent from the book's App. F table and from PARAMETERS |
| 11 | `num_games` | `6` | **kit** `sparring/config.py:42` — `('fixed', 6)` |
| 12 | `setting` | `"Haifa"` (agreed with `salareen`, 2026-08-23; shipped `"New York"` until then) | Table 14 row 1 (negotiable) |
| 13 | `smell_grid_size` | `5` | Table 16 row 3 (**fixed**) |
| 14 | `thief_start` | `[3, 3]` | Table 13 row 5 (negotiable) |

`survival_threshold` (35, Table 15 row 4) is carried in `kit.json` for the engine but is **not**
one of the signed 14 — the kit hashes `TERMS_KEYS` only. `config.py` cross-checks every term
that also lives in `game_params.json` / `scent.json` and refuses on disagreement, so the kit
terms cannot drift away from the numbers the v1.00 engine already plays.

### 2.4 The step, and the turn order

A **step** is a round, numbered per peer `1..max_steps`. Inside a step the **thief moves
first**, then the police — sequential, not simultaneous, and **not covered by any lock**, which
is why the runbook makes it an explicit line in the first-contact message. Positions never
cross the wire during play: each half-turn sends a commit, a free-text hint, a `smell_grid`, and
(for the police) an optional `capture_claim`. Everything is revealed at the end via
`submit_audit` and re-hashed by the opponent.

### 2.5 Locked-model declarations

Four `"<family>_sha256"` values ride the greeting beside the terms. Each is the hash of a
registered *doc* describing one modelling choice the flat terms cannot express. The refusal rule
is asymmetric on purpose: **silence never refuses**, but both-declare-and-differ does. The four
this peer declares, with the hash `src/pursuit/kit/locks_registry.py` produces:

| Family | Our name | Declared hash |
|---|---|---|
| `scent_model` | `subtractive_chebyshev_v1` | `81ebee59640e80eae8ca9ee5f86abd26e7edf5cdbb27d15925cb6ee45ca6ddf4` |
| `wire_shape` | `reference-v3` | `229ae6487a418c3fcb6da9be404de2f2533c288ebc228811bff6dedc4164d6f7` |
| `info_mode` | `belief` | `020947daeeb3f73494af9b04201326791742c7184085456e3517d21981ee1202` |
| `smell_binding` | `none` | `f471af61ad178939e528b1346f996ed52f46fb06c9f420d913bf26dec524c5a6` |

The alternative registration `scent_model / multiplicative_book_v1` — the book's Figure-4
multiplicative kernel, which `config/<role>/scent.json` already parameterises — is implemented
and selectable, hash `934c220d5bf62acaa3297c6c9d723ea954c220260b02292ca17f6d5daef9f4d9`. It is
**not** the wire default; §5 records why.

`info_mode: belief` is a declaration this project can make honestly and most cannot: under
`reference-v3` the rival's cell is structurally absent from the wire, so "we play from our own
posterior" is enforced by the shape rather than promised. It is the same local-truth invariant
rules 8–9 already impose on our GUI.

### 2.6 Artifacts, the consensus signature, and the send

Four counted files per series, named by `game_id` and `game_uid`:
`declaration_<game_id>.json`, `config_<game_id>_g<NN>.json`, `log_<game_id>_g<NN>.json`,
`result_<game_id>.json`. The result is the emailed report. Its **consensus signature** is
computed over a scope with the release's *spaced* separators, signed **before** the signature
key is inserted, and stored under the Hebrew key `חתימת_קונסנזוס_משותפת` (21 characters: 19 Hebrew, two
ASCII underscores, bare 64-hex value, no `sha256:` prefix) — or, in the English-keyed bundle, at
`mutual_agreement.sha256`. The key must be **absent** from the preimage; insertion is last.

---

## 3. Module map — `src/pursuit/kit/`, as built

Every module has a test file under `tests/unit/kit/`. The vector fixtures under
`tests/unit/kit/vectors/` are copies of the kit's own `vectors/*.json`, attributed in the tests
that read them, so conformance is asserted against the distributed fixtures rather than against
our reading of them.

### 3.1 Hashing and identity

| Module | Responsibility |
|---|---|
| `canonical.py` | the one canonical form; `commit`, `terms_signature`, `game_uid`, `game_id`, `new_nonce` |
| `consensus.py` | the second, spaced canonical form: the consensus scope and its signature |

### 3.2 Configuration

| Module | Responsibility |
|---|---|
| `config.py` | fail-loud loader for `config/<role>/kit.json`; no defaults for any leaf |
| `kit_config_fields.py` | key names and the three typed sub-blocks (terms, budgets, gateway) |
| `kit_config_read.py` | coordinate/typed-block validation and the cross-check against `game_params.json` / `scent.json` |
| `budgets.py` | the timing budgets, and the reconciliation that refuses a lethal set |

### 3.3 Scent

| Module | Responsibility |
|---|---|
| `scent.py` | the CORE `subtractive_chebyshev_v1` model and the `Trail` object |
| `scent_book.py` | the PROMOTED `multiplicative_book_v1` kernel model |
| `scent_keys.py` | the `{"r,c": intensity}` wire format both models emit and parse |

### 3.4 Locks

| Module | Responsibility |
|---|---|
| `locks.py` | the four §7 handshake decisions; the public surface (import lock things from here) |
| `locks_docs.py` | the doc envelope and the two model-family registrations |
| `locks_registry.py` | the eight registered docs, indexed; `our_locks(...)` produces what we declare |

### 3.5 Messages and delivery

| Module | Responsibility |
|---|---|
| `messages.py` | the four message shapes and their `to_wire` / `from_wire` |
| `messages_validate.py` | shape refusals decided **before** any state change |
| `inbox.py` | the reorder window, duplicate absorption, equivocation detection |
| `deadlines.py` | the only kit module that knows what time it is (`Clock`, `DeadlineTracker`) |

### 3.6 Game rules

| Module | Responsibility |
|---|---|
| `board.py` | geometry, move legality, barrier targets |
| `engine.py` | one peer's own half of a sub-game — **local truth only** |
| `engine_terminal.py` | what ends a sub-game and what this seat may say about it |
| `outcome.py` | roles, outcomes, the scoring table, the role schedule |

### 3.7 Transport

| Module | Responsibility |
|---|---|
| `tools.py` | the inbound half: four FastMCP tools that validate, enqueue, return |
| `client.py` | the outbound half: the four calls, delivered at-least-once |

### 3.8 Artifacts

| Module | Responsibility |
|---|---|
| `artifacts.py` | the four counted writers |
| `artifact_names.py` | the filename grammar and the `links` block |
| `artifact_schema.py` | the `_schema` prose each artifact carries, and the group-block seal |

### 3.9 The bridge to our strategy

| Module | Responsibility |
|---|---|
| `brain_bridge.py` | our brain behind the kit's hidden-position observation (Regime B: no `known_cell`) |
| `bridge_actions.py` | one half-turn's two translations: run the brain, then speak the wire |
| `bridge_physics.py` | pure wire↔internal arithmetic, stateless, shared by both bridge modules |
| `hint_bridge.py` | decode one incoming hint, compose the next, clipped to `hint_max_words` |

The bridge is where rule 25 is preserved: the language model still only **decodes** an incoming
hint and **writes** an outgoing one. The move is chosen by the same algorithm that plays the
v1.00 wire, and the rival's cell is never in the observation it reads.

### 3.10 Still landing

The series driver (`series.py`, `runtime.py`), the sealed-record and audit layer
(`records.py`, `audit.py`), the greeting/refusal layer (`negotiate.py`), the sub-game peer
(`turn.py`), the gateway (`gateway.py`) and the reporting entry point (`report.py`), with their
`scripts/kit_*.py` shells, complete the mechanism. Their contracts are fixed by §2 above; this
document is updated, not rewritten, when they land.

---

## 4. How two processes present one seat

Rule 2 of [CLAUDE.md](../CLAUDE.md) forbids shared runtime state between the cop and the thief,
and a league series alternates roles across six sub-games. The opponent, meanwhile, must be
given **one** address.

The **gateway** resolves this without a shared state object: a stateless proxy on
`gateway.public_port`, exposing the same four tools, forwarding each inbound call to whichever
role process owns the current sub-game and remembering only which one that is. Outbound calls go
from the role process straight to the opponent's URL — the gateway is never in the outbound
path. Neither role process can read the other's game state, because there is no state to read:
the gateway holds a URL, not a board.

The role schedule both processes compute identically, from public information only: `natural =
police` if our `group_id` sorts alphabetically before the opponent's, else `thief`; sub-game *N*
plays `natural` when *N* is odd and the other role when *N* is even. LEAGUE-OPS §4 names this the
**role-split** topology and warns that a driver dialling one URL for a whole series is wrong half
the time against such an opponent — which is why the runbook makes topology an agreed term.

---

## 5. Decisions this design pins

Each row resolves an open question the kit leaves to the pair, or a place where the kit's SPEC
and its own code disagree. They are pinned here so league day is not the first time they are
thought about.

| # | Decision | Why, and what it resolves |
|---|---|---|
| D9-1 | Wire scent model is CORE `subtractive_chebyshev_v1`; the book model is implemented but not default | The kit registers two models and the interop vectors pin the CORE one; a declared-but-differing `scent_model_sha256` **refuses** at the handshake, and ledger burn-cause 4 was exactly a config still declaring last week's model |
| D9-2 | The trail advances once per **own** half-turn inside `take_turn`: emit → merge by max → decay → filter > 0 | Fact sheet B §1.3; the receiver applies **no** decay of its own — an inbound grid replaces the rival field wholesale |
| D9-3 | `smell_grid` keys are **absolute** `"r,c"` board coordinates, cumulative, always present; `{}` means nothing transmitted | Fact sheet B §5; a window-relative reading is self-consistent and silently wrong |
| D9-4 | Turn order: thief first, then police; `step` = a round | Fact sheet D §2.2. Not covered by any lock, so it must be agreed in prose |
| D9-5 | `num_games = 6`, alphabetically-first group is police in **odd** sub-games | `num_games` is fixed at 6 by the kit; the schedule is derived from the `game_id` sort so both sides compute it without exchanging it |
| D9-6 | Series tie rule = `series_add` (+2 each on a level series) | PARAMETERS Table 17 row 5, tie score **2**, fixed. WARNINGS §6a: `series_add` / `series_replace` / `per_subgame` give 27/27, 2/2 and 25/25 on the same 25–25 series, so the reading is declared before the first window |
| D9-7 | Negotiation is a **symmetric push**: each side calls the opponent's `negotiate` unprompted per sub-game, then polls its own queue | WARNINGS §2b — a push peer and a request/response peer are each conformant and mutually mute |
| D9-8 | `game_uid` is declared from sub-game 2 onward (and on sub-game 1 when the opponent group is configured), derived from the **negotiated 14 terms**, never from our config | WARNINGS §2/§2a — a uid derived from the wrong input is self-consistent across all four of our artifacts and wrong only cross-team; it stayed silent for a whole series |
| D9-9 | `game_uid` bytes: raw 16 digest bytes → `uuid.UUID(bytes=...)`, no RFC version bits | Verbatim from the reference; setting version/variant bits changes the uid and unjoins the artifacts |
| D9-10 | Budgets are the kit's own defaults (turn_timeout 180 s, poll 0.5 s, connect 30 s, reorder window 4); audit and negotiation waits are named separately at the same 180 s | Kit `sparring/deadlines.py:117-121`. These are **our** waits, never a claim about the opponent; naming them apart means raising one cannot silently raise the other |
| D9-11 | Control messages are accepted and logged; refusals are **sent** as control messages but never **relied on** | The kit's own peer may ignore them; a protocol that depends on the opponent's courtesy has no failure mode it can prove |
| D9-12 | A settled role process **drains and stops accepting** between sub-games | WARNINGS §5 — an orphaned peer will play a game for you and settle it while your real peer starves and reports a timeout it did not cause |
| D9-13 | `identity.repos` = `{"cop": own_cop, "thief": own_thief}` from `league.json`; `llm_model` is the configured model name, or `"template-fallback (no LLM calls)"` when no key is exported | Rule 49 wants four links on the record; the fallback string is the same honest label the v1.00 Step-0 declaration already uses |
| D9-14 | `num_games_declared` ships as `null` and kit mode **refuses to start** while it is null | Rule 38 — a falsely declared games count is an **absolute** disqualification. The loader supplies no default, so the number can only be entered by a human, from the runbook |

---

## 6. Constraints inherited from the project's rules

| Constraint | Where it binds this mechanism |
|---|---|
| Rule 2 — no shared runtime state between cop and thief | The gateway holds a URL, not a board (§4); `kit.json` is byte-identical in both role directories, which is a shared *file*, not shared state |
| Rules 8–9 — never display true board state | `engine.py` is local truth only; `info_mode: belief` declares this on the wire |
| Rule 25 — the LLM never chooses a move | `hint_bridge.py` decodes and composes text; `brain_bridge.py` chooses moves (§3.9) |
| Rules 16, 22 — never lie in a capture or barrier declaration | The kit catches a lie at the **audit**, not at settlement; a false claim survives one sub-game and forfeits the match |
| Rule 35 — each team sends its own report; non-reporting or contradiction zeroes **both** | A series that did not fully settle sends nothing (WARNINGS §1): totals are derived from all six sub-games, never declared |
| Rule 38 — never misreport games played | D9-14 |
| Rule 45 — 8-character team code | `group_id` is `security.json`'s `team_code`; it is **not** a leaf of `kit.json`, so there is exactly one place it can be changed |
| Rule 52 — one scoring game per opponent | Recorded through `league_ledger.record_league_game(..., scored=...)`, which has no default |
| Table 19 — gatekeeper limits | Outbound kit calls use the same `NetworkParams` retry/backoff ladder as the v1.00 client |

---

## 7. Risks

| # | Risk | Consequence | Mitigation |
|---|---|---|---|
| R1 | Non-ASCII escaped in a hint before hashing | The opponent's re-hash fails at audit; reads as tampering; **both** teams void | `canonical.py` is the single place `ensure_ascii=False` is set, and the kit's own `canonical_json` vectors — including the non-ASCII cases — are asserted as fixtures |
| R2 | `game_uid` derived from our config rather than the negotiated terms | Silent for a whole series; only visible on the cross-team join | D9-8; the uid is declared at the handshake so a mismatch refuses before a move is played |
| R3 | Two mutually mute conformant peers (push vs request/response) | No game; rule 35 zeroes both | D9-7: push first, and read the response body as well as the queue |
| R4 | A stale or orphaned peer holding the port | It plays and settles a game for us while the real peer starves and reports a timeout it did not cause | Connect-probe port guard before binding; archive between attempts, never delete; a settled peer stops accepting (D9-12) |
| R5 | Topology guessed rather than agreed | A driver dialling one URL is wrong half the time against a role-split opponent, and burns the whole connect budget before failing | Topology is an explicit term in the first-contact message; refuse loudly rather than guess |
| R6 | `tie_rule` read differently by the two sides | Two contradictory reports on the same series — rule 35, both teams zero | D9-6, declared before the first window |
| R7 | The opponent declares a different `scent_model` lock | Handshake refusal, window burned | The declared model is read from `kit.json`, and the runbook makes both sides state the model **name and hash** in prose before a T is named |
| R8 | An ending only we can see goes unsaid (rule 46/47 concession) | The two sides fork the game and settle differently | `engine_terminal.py` owns the concession; the thief **says** `claim_response: {"claim": [cell], "caught": true}` |
| R9 | The mandatory address reached during a rehearsal | An unscored practice report mailed to the lecturer | The send goes through `scripts/live_send_core.send_once` with `--recipient` required and no default; `mandatory` is a word that must be typed |
| R10 | The kit clone executed instead of ported | Third-party code running in this tree, none of it under our gates | The clone lives outside the repository, is read-only reference, and every behaviour is re-implemented under `src/pursuit/kit/` with its own tests |

---

## 8. Acceptance

The mechanism is accepted when the kit suite under `tests/unit/kit/` is green with every
distributed vector case reproduced as a fixture, `ruff check` reports zero violations over
`src/pursuit/kit` and `tests/unit/kit`, every file is within the 150-code-line limit, and
`config/<role>/kit.json` still ships `"protocol": "pursuit-v1"` with `num_games_declared: null`
— so that nothing about league day has been decided by an agent.

See [docs/phases/phase-9/PRD.md](phases/phase-9/PRD.md) for the phase gate and
[docs/phases/phase-9/KIT-LEAGUE-RUNBOOK.md](phases/phase-9/KIT-LEAGUE-RUNBOOK.md) for the
human procedure.
