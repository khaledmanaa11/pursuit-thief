# Opponent: `salareen` — compatibility exchange

**Status:** UNSCORED FRIENDLY PLAYED 2026-08-23 (see §Result) · **Opened:** 2026-08-23 ·
**Packet this answers:** [../KIT-EXCHANGE-PACKET.md](../KIT-EXCHANGE-PACKET.md)

## What they sent

| Field | Value |
|---|---|
| group_id | `salareen` |
| Members | Areen Tarabeh, Saleh Hammam |
| Police repo | `https://github.com/SalehHammam25/salareen-cop` · branch `feat/strategy-pursuit-lite` · SHA **`1009fe1e526e32e43609438c84c808baf367101e`** (updated 2026-08-23: they fixed their role scheduling to the alphabetical group-id rule; superseded `3b6beb07…`) |
| Thief repo | `https://github.com/SalehHammam25/salareen-thief` · branch `feat/strategy-evasion-lite` · SHA `70b26233b5d19d5146cd94b18414216761203e5b` |
| Terms SHA-256 | `ad9e1bfd724e9debcde523833381cb7982a5d619d693d3738b59e0da61f4d81a` |
| Tools | `negotiate(message)` `receive_turn(message)` `submit_audit(payload)` `receive_control(message)` |

**Verified on our side:** their terms hash is **exactly** our 14 signed terms with
`setting: "Haifa"` (the kit default) instead of `"New York"` — every other value, the key set,
`sort_keys`, compact separators, all identical. Reproduce:

```bash
uv run python -c "from pursuit.kit.canonical import canonical_hash; import json; t=json.load(open('config/police/kit.json'))['terms']; t={k:t[k] for k in t if k!='survival_threshold'}; t['setting']='Haifa'; print(canonical_hash(t))"
```

Derived for this pairing (`khm-mn17` sorts before `salareen`):

| | value |
|---|---|
| `game_id` | `khm-mn17-vs-salareen` |
| `game_uid` with `setting: "Haifa"` | `f5e8118d-dbd5-7520-075f-8839b7bf1e11` |
| `game_uid` with `setting: "New York"` | `8126f751-e9ee-72a8-830e-1b96e4e8d97c` |
| our seat | police in g01 g03 g05 · thief in g02 g04 g06 |

## Role schedule — CONFIRMED COMPLEMENTARY 2026-08-23

They derive `g1 thief, g2 police, g3 thief, g4 police, g5 thief, g6 police`. We derive
`khm-mn17 < salareen` -> natural police -> police in the odd sub-games. Checked against
`pursuit.kit.outcome.role_for` for all six: **exact complement, no `SPAR-N07` role collision.**


## Result — unscored friendly, 2026-08-23

Six sub-games, all settled. `game_id` `khm-mn17-vs-salareen`, `game_uid`
`f5e8118d-dbd5-7520-075f-8839b7bf1e11`. Reporting stayed `dry_run`; nothing was sent and the
ledger carries no row. Token spend 68,351 of the 200,000 ceiling.

| g | our role | outcome | raw | settled |
|---|---|---|---|---|
| 1 | police | capture, 22 steps | 20-5 | **0-0 tamper forfeit** |
| 2 | thief | survival, 35 steps | 10-5 | 10-5 |
| 3 | police | capture, 20 steps | 20-5 | **0-0 tamper forfeit** |
| 4 | thief | survival, 35 steps | 10-5 | 10-5 |
| 5 | police | capture, 32 steps | 20-5 | **0-0 tamper forfeit** |
| 6 | thief | survival, 35 steps | 10-5 | 10-5 |

**Settled series: 30-15 to khm-mn17.** Raw would be 90-30; the three police sub-games are
tamper forfeits because our audit of the opponent's revealed chain failed.

### The audit failures are THEIRS, and the diagnosis is exact

Every one of the three failures is the opponent's FINAL record, in the sub-game we played
police. Layer by layer, on their own bytes:

* their final record **re-hashes correctly** under our canonical form -- so this is not an
  encoding, separator or `ensure_ascii` divergence;
* their chain passes **integrity and physics** in full;
* it fails the **capture-answer** layer (`audit_capture.check_answer`): their thief answered
  `caught: true` for the cell we claimed, while its own sealed `position` in that same record
  is a different cell -- `[1,1]` vs `[0,0]`, `[5,5]` vs `[6,6]`, `[5,5]` vs `[6,6]`. One
  diagonal step out, all three times.

So their thief conceded captures that its own reveal says never happened. We did not earn
those three captures and our audit correctly refused to bank them.

**Our own chains are clean in all six sub-games** -- every record re-hashes against its own
commit and passes integrity and physics, so an honest opponent auditing us passes.

### What this means for a counted series

A false concession pays the conceding side 5 over the 0 a forfeit gives it, so the kit checks
it. If this had been scored: our report says 0-0 for those three, theirs would likely say
capture -- **contradictory reports, rule 35, both teams zero.** Any opponent whose thief
concedes off-cell must fix it before a counted game, and it is worth saying so in first
contact.

## Before sending — the blanks and the two decisions

| Item | Who | Note |
|---|---|---|
| Members + contact | done | Khaled Manaa (solo); 054-535-6863; khaled.mnaa43@gmail.com |
| `setting` | done | **Adopted `"Haifa"`** — negotiable term (PARAMETERS Table 14 row 1), matches their hash byte-for-byte, affects only hint prose. Edit `terms.setting` in **both** `kit.json` and `model.game_arena` in **both** `language.json` |
| The SHA we run | pending | The public repos are split exports of monorepo `63b67f7` and carry the kit package. This working tree has uncommitted kit edits; for the **counted** series either run the published build or commit → rebuild → republish → send the new SHAs **before** T. Rule 53 |
| Availability | done | now — 2026-08-23, Israel time (UTC+3) |

---

## The reply — copy from here

Hi Areen, Saleh — thanks, this is exactly the right way to start. Good news first: **your
terms hash is ours.** `ad9e1bfd…` is byte-for-byte the 14 signed terms we play, with one
difference — you sign `setting: "Haifa"`, our config currently says `"New York"`. That is a
negotiable term and only feeds hint text, so **we will switch to Haifa** and our signature
will equal yours. Everything else (board 7, grid 5, decay 0.1, emit 0.9, min_center 0.5,
max_steps 35, barriers 14, 15-word hints, top-left, 0-indexed, thief `[3,3]`, cop `[0,0]`,
`num_games` 6) is identical, and our canonical form reproduces your exact digest.

Here is our side, in your numbering.

**1. group_id** — `khm-mn17` (lowercase, ASCII hyphen, 8 characters). Case-sensitive.

**2. Members + contact** — Khaled Manaa (one-person team). Live contact: WhatsApp / phone
054-535-6863, email khaled.mnaa43@gmail.com.

**3. Police repo** — `https://github.com/khaledmanaa11/pursuit-police`, branch `main`,
SHA `a1a991bbff24131e6600cfb1cd4513fbafc44095` (tag `v1.00`).

**4. Thief repo** — `https://github.com/khaledmanaa11/pursuit-thief`, branch `main`,
SHA `8fcdf40727442dfd3843e4e0b7f4b1963eb2c2b4` (tag `v1.00`).
Both are exports of one codebase; the kit wire is the same code in both. If we ship an update
before the counted series we will send you the new SHAs before we name a time.

**5. MCP tools — exact** (FastMCP, streamable-HTTP, path `/mcp`):

```
negotiate(message: object)        -> {"ok": true}
receive_turn(message: object)     -> {"ok": true}
submit_audit(payload: object)     -> {"ok": true}
receive_control(message: object)  -> {"ok": true}
```

Every tool type-checks (must be a JSON object), enqueues, and returns `{"ok": true}`
immediately — nothing blocks on a game decision inside a tool call, and **a refusal is never a
return value**; refusals travel as `receive_control` messages. Unknown keys are tolerated;
missing required keys are refused with every problem named, joined by `"; "`.

Required / optional fields per shape:

- `negotiate` → required `terms` (object), `nonce` (str), `signature` (str), `group_id` (str).
  Optional: `role` (`"police"|"thief"`), `sub_game_number` (int ≥ 1), `identity` (object),
  `scent_model_sha256`, `wire_shape_sha256`, `info_mode_sha256`, `smell_binding_sha256`,
  `info_mode`, `game_uid`. **We omit absent optionals** (silence), never send `null` for them.
- `receive_turn` → required `step` (int ≥ 1), `sender` (`"police"|"thief"`), `hint` (str,
  may be empty), `smell_grid` (object `"r,c"` → number), `commit` (64 lowercase hex),
  `timestamp` (non-empty str; ours is ISO-8601 UTC). Optional: `barrier_placed` `[r,c]|null`,
  `capture_claim` `[r,c]|null`, `claim_response` object|null, `win_claim` object|null.
  **We emit explicit `null`s** for absent optionals on this shape (the reference's own wire).
- `submit_audit` → `sender`, `records` (list of objects), `result_claim`
  (`"capture"|"survival"|"timeout"`).
- `receive_control` → `kind` (`"enable"|"status"|"restart"|"quit"`), `sender`,
  `sub_game_number`, `status`, `step_budget`, `payload`.

**6. Endpoint** — **one unified URL** for the whole series, both roles, all six sub-games. We
route internally to whichever seat owns the current sub-game. **Both directions push**: we call
your four tools, you call ours; we never wait to be spoken to first. Endpoint exchanged at the
connection step, as you proposed.

**7. Canonical terms + SHA-256** — canonical form for every hash on this wire:

```python
json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
```

Terms, sorted:
```
{"axis_origin_corner":"top-left","axis_start_index":0,"barriers_max":14,"board_size":7,"cop_start":[0,0],"decay_per_step":0.1,"emit_intensity":0.9,"hint_max_words":15,"max_steps":35,"min_center_intensity":0.5,"num_games":6,"setting":"Haifa","smell_grid_size":5,"thief_start":[3,3]}
```
SHA-256 = `ad9e1bfd724e9debcde523833381cb7982a5d619d693d3738b59e0da61f4d81a` — yours.
`survival_threshold` is **35** on our side; it is not one of the signed 14, so please confirm
yours in words.

Terms signature in the greeting = `SHA256(canonical(terms) + "|" + nonce)`; greeting nonce =
the sub-game number as 32 hex digits, `f"{n:032x}"`.

**8. Authentication** — **none.** No headers, no tokens, no certificate pinning; plain HTTPS
through an ngrok reserved domain. Our client sends no headers at all — if your endpoint
requires one, tell us now, not on the day.

**9. Nonce + commit** — move nonce: `secrets.token_hex(16)` → 32 lowercase hex (128 bits), one
fresh nonce per sealed record, a fresh stream per sub-game.
`commit = SHA256( canonical(payload) + "|" + nonce )` → 64 lowercase hex. Single `|`
(U+007C); the nonce is **never** a key inside the hashed object. Only `commit` crosses the wire
during play; payload + nonce are revealed in `submit_audit`.

**10. game_uid** —
```
seed   = canonical(terms14) + "|" + lo + "|" + hi          # lo, hi = sorted([group_a, group_b])
uid    = uuid.UUID(bytes = sha256(seed.encode()).digest()[:16])   # raw bytes, NO version/variant bits
```
For us with Haifa: **`f5e8118d-dbd5-7520-075f-8839b7bf1e11`**. `game_id` =
`"-vs-".join(sorted(ids))` = **`khm-mn17-vs-salareen`**. We declare `game_uid` in the greeting
(from sub-game 1 once we know your id); both-declare-and-differ refuses, silence never does.

**11. Greeting fields** — `terms`, `nonce`, `signature`, `group_id`, `role`, `sub_game_number`,
`identity: {group_id, group_name, llm_model, mcp_servers, members, repos: {cop, thief}}`,
the four lock hashes, `info_mode`, `game_uid`. Our locks:
```
scent_model_sha256    81ebee59640e80eae8ca9ee5f86abd26e7edf5cdbb27d15925cb6ee45ca6ddf4  (subtractive_chebyshev_v1)
wire_shape_sha256     229ae6487a418c3fcb6da9be404de2f2533c288ebc228811bff6dedc4164d6f7  (reference-v3)
info_mode_sha256      020947daeeb3f73494af9b04201326791742c7184085456e3517d21981ee1202  (belief)
smell_binding_sha256  f471af61ad178939e528b1346f996ed52f46fb06c9f420d913bf26dec524c5a6  (none)
```
Our verification order (kit codes): N00 not-an-object → N01 terms absent → N02 terms
incomplete → N03 terms differ → N04 signature → N05 locks → N06 sub_game mismatch → N07 role
collision → N08 no group_id → N10 uid mismatch. **N06/N07 are tolerated** (logged, we keep
waiting in the same budget); every other code ends the series. Handshake runs **once per
sub-game**, all six.

**12. Per-role SHA attestation** — both our seats run one commit. Each sub-game's sealed chain
opens with a step-0 record (never sent as a turn; disclosed inside `submit_audit`):
```
{"step":0,"type":"system_spec","sub_game_number":n,"group_name":"khm-mn17","model":"<llm>","code_version":"1.00","num_games_declared":<int>,"spec":{"os","cpu_type","cpu_cores","ram_gb","gpu_type","vram_gb"}}
```
The declaration artifact's group block carries `github_commit` = `git rev-parse HEAD` of the
running tree, the hardware spec and its `hardware_spec_sha256`, sealed as
`signature: "sha256:" + canonical_hash(block)` computed before the signature key is inserted.

**13. Turn envelope** — the ten keys in §5. The **sealed payload** (what `commit` covers) has
nine keys:
```
{"step":int,"role":"police"|"thief","sub_game":int,"state":str,"position":[r,c],"move":str,"intent":"truth"|"lie","hint":str,"verdict":"moved"|"placed_barrier"|"settled"}
state = "grid=7x7;self=[r, c];barriers=[[r, c], ...]"     # Python list repr, space after comma, barriers sorted
move  ∈ {"MOVE:N","MOVE:S","MOVE:W","MOVE:E","STAY"}       # N = row-1, S = row+1, W = col-1, E = col+1
```
Barrier first, then move, so the sealed `state` of that step already lists the new barrier. A
barrier is only placed in a `STAY` turn.

**14. Scent grid** — model `subtractive_chebyshev_v1`. Per own half-turn, on the **post-move**
cell: emit a 5×5 field by **Chebyshev** ring, `falloff = 0.9/3 = 0.3` → `0.9 / 0.6 / 0.3`,
off-board cells dropped, zero cells omitted; **merge into our cumulative trail by max**; then
**subtractive decay 0.1** on the whole trail, floored at 0, rounded to 3 dp, cells not > 0
dropped. What crosses the wire is the **post-decay trail** — first turn is `0.8 / 0.5 / 0.2`,
not `0.9 / 0.6 / 0.3`. Keys are **absolute** `"r,c"`, the whole surviving trail (can exceed 25
cells). Receiver **replaces** the rival field wholesale, no receiver-side decay. `{}` means
"nothing transmitted". Emission is gated by `emit ≥ min_center` (0.9 ≥ 0.5 → always on).

**15. capture_claim** — the police sends `capture_claim = [its own post-move cell]` on
**every** police turn. The thief answers on its next message with
`claim_response: {"claim":[r,c], "caught": bool}`, truthful against its own sealed `state`.
- `caught: true` echoing the claimed cell = **answered capture** → CAPTURE (20/5).
- `caught: true` naming a *different* cell = **concession** (rule 46 barrier on the thief's
  cell, or rule 47 boxed in — endings only the thief can see) → CAPTURE; corroborated at audit
  against our own barrier record.
- Thief survival: `win_claim: {"type":"survival"}` once its step ≥ 35 → SURVIVAL (5/10).
- Adjudication priority: own self-capture → our own truthful `caught` → their `caught: true`
  → their survival claim → own survival → thief at the step ceiling.
- Barriers: police only, `barrier_placed: [r,c]`, quota 14, must be a cell the rules offer;
  a barrier from the thief = technical loss for that sub-game.

**16. Audit record shape** —
```
submit_audit payload = {"sender":"police"|"thief","records":[{"payload":{...},"nonce":"<32hex>","commit":"<64hex>"}, ...],"result_claim":"capture"|"survival"|"timeout"}
```
`records[0]` is the step-0 record, then one per own half-turn, in step order. We verify in four
layers: (1) re-hash every record with **our** serializer; (2) **binding** — each revealed commit
must equal the commit we received on the wire for that step, and every received step must be
revealed; (3) **physics** — legal moves from the trail, barrier quota, board bounds, step
ceiling; (4) the settling `caught: true` corroborated. Any failure → `tamper_forfeit` (0/0).
Audits present and clean → played outcome stands; no audit on a played outcome → **not
settled** → no result artifact at all.

**17. Sub-game tagging** — six sub-games, not two. Identified by `game_id`
(`khm-mn17-vs-salareen`), `game_uid` (above), and `sub_game_number` 1…6 carried in the
greeting, in control messages, in the sealed payload (`sub_game`) and in step-0. Artifacts:
`declaration_<game_id>.json`, `config_<game_id>_g01…g06.json`, `log_<game_id>_g01…g06.json`
(zero-padded), `result_<game_id>.json`.

**18. Stale audits + duplicates** — inbound turns are keyed by **commit**, reorder window 4:
- same step, same commit → **absorb** (counted, never re-applied, never renews a deadline)
- same step, **different** commit → **equivocation** → technical loss
- `step == next` → apply; `step < next` and never played → discard
- 1–4 ahead → buffer; > 4 ahead → protocol violation → technical loss

Inboxes are **per sub-game** and drained between sub-games, so a stale audit from g(N−1)
cannot reach g(N). A reveal that is not an audit payload is refused on shape and recorded as
"no reveal", never crashed. A greeting for the wrong `sub_game_number`/role is tolerated and we
keep waiting.

**19. Resend on lost ACK** — there is no application-level ACK; the `{"ok": true}` tool reply
**is** the delivery acknowledgement. Transport is **at-least-once**: on any call failure
(connection error, timeout) we drop the session and retry after **5 s** backoff, **3 retries**
(4 attempts), **30 s** per-call timeout; then `PeerUnreachable`. A failed greeting push is
re-offered on each poll lap inside the same 180 s budget. Consequence for you: if your ack is
lost you **will** receive the same commit twice — absorb it.

**20. Final consensus** — preimage is the trimmed scope:
```
{"game_id":..., "aggregate":{"total_score","sub_games_won","ties","winner_group","series_tie"}, "sub_games":[{"sub_game_number","roles","result","winner_group","score"} × 6]}
```
serialized **spaced**: `json.dumps(scope, sort_keys=True, ensure_ascii=False)` (default
separators `", "` / `": "`), SHA-256 hex. Computed **before** the signature key is inserted;
inserted **last** under **`חתימת_קונסנזוס_משותפת`** (bare 64-hex, no `sha256:` prefix) —
and the same digest at `mutual_agreement.sha256` in the English-keyed result. Compared with
`secrets.compare_digest`. Tie rule: **`series_add`**, +2 each on a level series. Scoring:
capture 20/5, survival 5/10, timeout / technical loss / tamper 0/0.

**21. SG1 roles** — derived, not chosen: the alphabetically-first group is police in the odd
sub-games. `khm-mn17` < `salareen`, so **we are police in g01, g03, g05; you are thief in g01**.
**The thief moves first** in every round; a `step` is one round, 1…35.

**22. Per-turn timeout** — **180 s** per expected message (one deadline per owed message,
never renewed by duplicates), 30 s per call, 0.5 s poll, 180 s handshake, 180 s audit wait. A
timeout settles 0/0 for both with the audit skipped. These are our waits, not claims about you.

**23. Availability** — yes to an unscored friendly first, and **we are available right now**
(today 2026-08-23, Israel time, UTC+3) — say when you can be at your machines. Proposal for the day: we name a T; both launch at T; at T+30 s both probe every
hostname; if an edge is not ready we kill everything and name a new T. We **finish all six
sub-games even if one fails** — a series that did not fully settle sends nothing, and rule 35
zeroes both teams. Then exactly one scored series (rule 52). Each team mails its own report to
the lecturer with its commit hash and token total; if the two reports disagree we report the
disagreement.

**A few things back from you:**
1. Your **four lock hashes** (or "we declare none") — especially `scent_model_sha256`.
2. Which consensus key your result signs — the Hebrew key or `mutual_agreement.sha256`.
3. **Do you push?** Both sides must call each other's tools; a serve-only peer plays nobody.
4. Unified endpoint or one per role? Any auth header?
5. `survival_threshold` and your timeouts.
6. Hint language — we send English, ≤ 15 words. If you send Hebrew, `ensure_ascii=False` is the
   byte that decides whether the audit passes.
7. Do you emit explicit `null`s on `receive_turn` optionals, and omit absent negotiate optionals?
8. Confirm: six sub-games, roles alternating, thief first, `step` = round.

— Khaled, `khm-mn17`

---

## 5. Launch-day edits and commands (this opponent)

**Uncommitted, launch-time only — revert before any commit** (the shipped file must read
`pursuit-v1` / `null`, and `tests/unit/test_league_config.py` requires the opponent slots
`null`):

| File (both roles, byte-identical) | Leaf | Launch value |
|---|---|---|
| `kit.json` | `protocol` | `"reference-v3"` (the gateway exits 2 otherwise) |
| `kit.json` | `num_games_declared` | **4** — Option B (real two-machine rounds), chosen by the human 2026-08-23. The floor both seats' retained evidence supports: police 4 (rounds 1,3,4,5), thief 4-or-5 (GAMES-PLAYED-RECONSTRUCTION Sec4). Declared as a floor, not a count |
| `league.json` (counted series only, `reporting.mode: live`) | `repo_urls.opponent_cop` | `https://github.com/SalehHammam25/salareen-cop` |
| `league.json` | `repo_urls.opponent_thief` | `https://github.com/SalehHammam25/salareen-thief` |
| `league.json` | `mcp_server_addresses.own` | `https://perdurable-mireille-nonzoologically.ngrok-free.dev/mcp` |
| `league.json` | `mcp_server_addresses.opponent` | their URL, when they send it |

**Env** — the kit seats read only `PURSUIT_OPPONENT_URL`, `PURSUIT_OPPONENT_GROUP`
(`salareen`) and, for the language layer, `ANTHROPIC_API_KEY`; they never touch the tunnel.
Only the gateway shell needs `NGROK_AUTHTOKEN` + `PURSUIT_NGROK_DOMAIN`. `PURSUIT_TUNNEL_SECRET`
is unused on this wire.

**Order:** gateway → police seat → thief seat, three terminals, stdout+stderr captured. Probe
both hosts at T+30 s: an MCP endpoint answers a bare GET with **406**; `404 + ERR_NGROK_3200`
means that side's tunnel is not up.

## 6. Publish (after the other session's commit is green)

Run from the monorepo; `--replace` wipes the two output trees (remote + tag included), so both
are re-added, and the new import commit does not descend from the published one, so the push is
forced. Send salareen the two `git rev-parse HEAD` values afterwards.
