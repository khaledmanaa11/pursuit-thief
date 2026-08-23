# Opponent exchange packet — everything that crosses to the other team

**Owner:** Phase 9 · **Run by:** a **human**, before any T is named · **Companion to:**
[KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md) (the day itself) and
[../phase-8/LEAGUE-RUNBOOK.md](../phase-8/LEAGUE-RUNBOOK.md) (the rule-35/38/49/52 obligations).

The runbook says *what to agree*. This file is the agreement itself, in two directions: **§2 is
the message I send**, **§2.7 / §3 is the reply I must get back**, and **§4 is where each answer
lands**. Nothing here is a new decision — every value is quoted from `config/`,
`docs/PARAMETERS.md`, `docs/RULES.md`, or a named module. Values in `<angle brackets>` are the
only blanks, and every one of them is a human's to fill.

---

## 1. Before I send anything

| Blank | Where it lives | Who decides |
|---|---|---|
| Member roster | `config/<role>/kit.json` → `members` (ships `[]`) | me — goes into `declaration_<game_id>.json`, PARAMETERS line 165 |
| Our public URL | whatever `PURSUIT_NGROK_DOMAIN` publishes on the day | me — a reserved ngrok domain, so it is stable across reconnects |
| `num_games_declared` | `config/<role>/kit.json` (ships `null`; kit mode **refuses to start** while null) | me, from [../phase-7/GAMES-PLAYED-RECONSTRUCTION.md](../phase-7/GAMES-PLAYED-RECONSTRUCTION.md) — **rule 38, absolute disqualification if wrong**. Not an exchange item; it does not go in the message |

**Never send:** the ngrok authtoken, `ANTHROPIC_API_KEY`, the Gmail OAuth client/token files, or
anything under `config/*/games_played.json`. Rules 39–40. The packet below contains no secret,
which is why it is safe to paste into WhatsApp or mail.

---

## 2. The outbound message — send all of it, in one message, before naming a time

> Copy from here down. It is deliberately long: the kit signs 14 terms, and every one of the
> **nine** things it does **not** sign has burned a real league window for somebody.

---

**Hi — here is our full setup so we can diff it against yours before we book a time.
Please answer point by point; the last section is what I need back from you.**

### 2.1 Who we are

| Field | Value |
|---|---|
| Team code (rule 45, 8 chars, no spaces) | **`khm-mn17`** |
| Members | `<full names>` — the same strings as `kit.json` `members`; names only, no student IDs (they travel to the opponent in every greeting) |
| Cop repository | `https://github.com/khaledmanaa11/pursuit-police` |
| Thief repository | `https://github.com/khaledmanaa11/pursuit-thief` |

Rule 49 wants **four** repo links in both teams' JSON, so I need your two by URL — I will not
guess them.

### 2.2 The wire we play

We speak the **course reference kit's wire**, token **`reference-v3`** — the four MCP tools:

```
negotiate(message)       receive_turn(message)
submit_audit(payload)    receive_control(message)
```

Each validates, enqueues and returns `{"ok": true}` immediately. Nothing blocks on a game
decision inside a tool call.

**We push, and we also read the response body.** MCP pushes one way per session, so a peer that
only listens plays nobody. Both sides must dial. If you only serve and wait, we will both look
perfectly conformant and play zero games.

Canonical form for every hash, exactly:

```python
json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
```

`ensure_ascii=False` is load-bearing. A non-ASCII hint escaped as `\uXXXX` hashes differently,
and since you re-hash our revealed payloads at audit, that mismatch reads as **tampering** and
voids the match for **both** of us. Our hints are English, ≤ 15 words, UTF-8.

### 2.3 The 14 signed terms — our values, verbatim

```
axis_origin_corner:   "top-left"
axis_start_index:     0
barriers_max:         14
board_size:           7
cop_start:            [0, 0]
decay_per_step:       0.1
emit_intensity:       0.9
hint_max_words:       15
max_steps:            35
min_center_intensity: 0.5
num_games:            6
setting:              "Haifa"
smell_grid_size:      5
thief_start:          [3, 3]
```

Coordinates are `[row, col]`, origin top-left, 0-based.

Three that are easy to leave implicit and must not be:

- **`setting: "Haifa"`** — signed, and *negotiable* (PARAMETERS Table 14 row 1). A different
  arena is a different signature. If you want a different one, say so now.
- **`min_center_intensity: 0.5`** — **not in the course book at all**; it is the kit's own value
  (`sparring/config.py:65`). A team that built only from the book will not have it, and its
  absence changes the signature.
- **`num_games: 6`** — fixed by the kit (`sparring/config.py:42`). Six sub-games, roles
  alternating, not "a few games".

Sources for the rest if you want them: `board_size` Table 13 row 1; `smell_grid_size` /
`decay_per_step` / `emit_intensity` Table 16 rows 3/2/1 (**fixed**); `max_steps` Table 15 row 3;
`barriers_max` Table 15 row 2; `hint_max_words` Table 14 row 2; `axis_origin_corner` /
`axis_start_index` / `thief_start` / `cop_start` Table 13 rows 3/4/5/6.

### 2.4 The nine things the signature does NOT cover — please confirm each

**1 — Scent model, by name AND by hash.** We declare the CORE reference model:

```
scent_model    subtractive_chebyshev_v1
               81ebee59640e80eae8ca9ee5f86abd26e7edf5cdbb27d15925cb6ee45ca6ddf4
wire_shape     reference-v3
               229ae6487a418c3fcb6da9be404de2f2533c288ebc228811bff6dedc4164d6f7
info_mode      belief
               020947daeeb3f73494af9b04201326791742c7184085456e3517d21981ee1202
smell_binding  none
               f471af61ad178939e528b1346f996ed52f46fb06c9f420d913bf26dec524c5a6
```

The book's multiplicative kernel `multiplicative_book_v1`
(`934c220d5bf62acaa3297c6c9d723ea954c220260b02292ca17f6d5daef9f4d9`) is implemented on our side
but **not** declared. **Silence never refuses — but both-declare-and-differ REFUSES.** Send me
your hashes, not just your names.

**2 — `survival_threshold: 35`** (Table 15 row 4). Carried by the book's binding table but
**not** one of the signed 14, so two sides can disagree about when the thief has won without
either signature noticing. Ours is 35.

**3 — Turn order.** **The thief moves first, then the police**, sequentially. A `step` is one
such **round**, numbered 1…35. No lock covers this.

**4 — Tie rule: `series_add`.** On a level series each side takes **+2** (Table 17 row 5, tie
score 2, **fixed**). This matters more than it looks: `series_add`, `series_replace` and
`per_subgame` give **27/27, 2/2 and 25/25 on the same 25–25 series**. If we read it differently
our two reports contradict each other and **rule 35 zeroes both teams**.

Scoring table, so there is no doubt: capture **20 cop / 5 thief**, survival **5 cop / 10 thief**,
tie **2/2**, technical loss **0/0** (Table 17, all fixed).

**5 — Role schedule.** The team code that sorts **alphabetically first** (the same sort that
builds `game_id`) is **police in the odd sub-games** — g01, g03, g05 — and thief in the even
ones. Derived from public info, so neither of us has to be told; confirming it anyway.
`game_id = "-vs-".join(sorted([your_code, our_code]))` — **never self-first**, or one match ends
up with two names and two unjoinable reports.

**6 — Topology, and both public URLs.** We run **role-split behind one gateway**: you dial **one
URL for the whole series** and we route it internally to whichever seat owns the current
sub-game.

```
Our public MCP endpoint:  https://perdurable-mireille-nonzoologically.ngrok-free.dev/mcp
```

**What shape do you run?** One address for all six sub-games, or a role-split pair whose address
changes with your role each game? A driver that dials one URL against a role-split opponent is
wrong half the time and burns its whole connect budget before failing. I would rather refuse
loudly now than guess.

**Also: our endpoint takes no authentication header, and our client cannot send one.** If your
endpoint requires a shared-secret header, tell me now — we would have to solve it before the day,
not during it.

**7 — Our timing budgets.** These are **our** waits, not claims about you: `turn_timeout` 180 s,
`connect_timeout` 30 s, `poll_interval` 0.5 s, reorder window 4, audit and negotiation waits
180 s each. 180 s is the kit's own deliberate leniency against the book's 30 s response timeout.
Tell me yours so a slow-but-alive peer is not classified as dead.

**8 — `game_uid`.** We declare the derived `game_uid` at the handshake, computed from the
**negotiated 14 terms** (never from our own config), so a mispairing refuses before a move is
played. Raw 16 digest bytes → `uuid.UUID(bytes=...)`, no RFC version bits.

**9 — The consensus signature key.** Our signed report carries the digest under the Hebrew key
**`חתימת_קונסנזוס_משותפת`** (19 Hebrew characters + two ASCII underscores = 21, bare 64-hex value,
**no** `sha256:` prefix), inserted **last** — so it is **absent** from the preimage — and computed
with the release's **spaced** canonical separators. The English-keyed bundle carries the same
digest at `mutual_agreement.sha256`. Both are conformant and they are **not** interchangeable
byte-for-byte. Which does your report sign?

### 2.5 How the day runs

Once every point above has an agreed answer:

1. **One unscored warm-up series first.** Rule 52 permits it and every remote round in our
   history has needed one. Both sides keep reporting off.
2. Then **exactly one scored series** — rule 52, no rematches for points. Our ledger refuses a
   second scored game against an opponent already scored, so this is enforced, not just intended.
3. **We name a T** — a wall-clock minute **with the timezone written out**. Both sides launch at
   T without waiting for confirmation. At **T+30 s** both sides probe every hostname in play. If
   an edge is not ready, **kill everything and name a new T** — we do not debug inside a window.
4. **We finish all six sub-games even if one fails.** A series that did not fully settle sends
   **nothing**, and rule 35 then zeroes both of us. Totals are **derived** from the six, never
   declared.
5. If the sub-game numbers ever diverge (a failed handshake ends in ~60 s while a real sub-game
   takes minutes, so the side that failed runs ahead), **stop, do not catch up, name a new T**.

A healthy series is fast: the kit's own counted run does six sub-games in **under two minutes**,
8–20 s each. A window showing no handshake ~60 s after its turn is not slow, it is stuck.

### 2.6 Reporting

Each team sends **its own** report to `rmisegal+uoh26finalgame@gmail.com` — JSON as an
**attachment** (`application/json`) plus a summary in the body, carrying the **commit hash** the
series ran on (rule 53) and the total tokens consumed (rule 54). Token ceiling per series: we
have **200,000** (Table 18 row 4, negotiable) — say if the lead team agreed something else.

**If our two reports disagree, we report the disagreement.** We do not edit ours to match yours
and I would ask you not to either — rules 16, 22 and 38 are all absolute disqualifications, and
rule 35 zeroes both of us for a *contradictory* report just as surely as for a missing one.

### 2.7 What I need back from you

1. Your **team code** (8 chars) and **member roster**.
2. Your **two repository URLs** (cop and thief).
3. Your **public MCP URL(s)** — and whether it is one address for the series or a role-split pair.
4. Whether your endpoint **requires an auth header** (ours does not, and ours cannot send one).
5. Your **14 term values**, so I can diff them against the block in §2.3.
6. Your **`survival_threshold`**.
7. Your **four lock hashes** — or an explicit "we declare none".
8. Confirmation of **turn order** (thief first) and that a `step` is a round.
9. Confirmation of the **tie rule** (`series_add`, +2 each).
10. Confirmation of the **role schedule** and the **`game_id`** we both derive.
11. Your **timeouts**, and confirmation that **you push** rather than only listening.
12. Which **consensus signature key** your report signs — Hebrew or `mutual_agreement.sha256`.
13. Your **token ceiling**, if it is not 200,000.
14. A **T** for the unscored warm-up, timezone written out.

---

## 3. Their reply — the diff I run before agreeing to a T

| # | Their answer | Refuse / renegotiate if |
|---|---|---|
| 1 | 14 terms | any value differs — the handshake refuses as a terms mismatch and names the key |
| 2 | `setting` | differs and neither side will move (it is negotiable, so agree one) |
| 3 | `min_center_intensity` | absent from their config — they built from the book only, and the signature will not match |
| 4 | lock hashes | any family where **both** declare and the hashes **differ** — silence is fine, disagreement refuses |
| 5 | topology | unstated. Never guess: refuse loudly |
| 6 | auth header | they require one — our `KitPeerClient` builds `StreamableHttpTransport(url)` with **no headers** (`src/pursuit/kit/client.py:55-65`); this must be solved before T, not in the window |
| 7 | push behaviour | they only serve — two mutually mute conformant peers, zero games |
| 8 | tie rule | any reading other than `series_add`, or left unanswered |
| 9 | `game_id` | their derivation puts themselves first |
| 10 | consensus key | unstated — the two spellings are not byte-interchangeable |

**Three refusals worth keeping apart, because they have three different fixes:** *terms absent*
≠ *terms differing* ≠ *bystander window*.

---

## 4. Where each answer lands — the config edits, all by hand, none during a window

### 4.1 `config/police/kit.json` **and** `config/thief/kit.json` — byte-identical

```bash
diff config/police/kit.json config/thief/kit.json && echo IDENTICAL
```

| Leaf | Ships as | Set to |
|---|---|---|
| `protocol` | `"pursuit-v1"` | `"reference-v3"` — the opt-in. The gateway **exits 2** while this still reads `pursuit-v1` |
| `num_games_declared` | `null` | the honest number (§1) — kit mode refuses to start while null |
| `members` | `[]` | our roster |
| `terms.setting` | `"Haifa"` | whatever §2.3 settled on |

Everything else in that file is already the agreed value with its citation in `_sources`. If a
term must change it changes **here**, never in code — the loader cross-checks the terms against
`game_params.json` / `scent.json` and refuses on disagreement, naming the key.

### 4.2 `config/police/league.json` **and** `config/thief/league.json`

```
league.repo_urls.opponent_cop        <- their cop repo URL
league.repo_urls.opponent_thief      <- their thief repo URL
league.mcp_server_addresses.opponent <- their public MCP URL
league.mcp_server_addresses.own      <- our gateway's public URL
league.token_ceiling                 <- 200000 unless the lead team agreed otherwise
```

`load_league_config` **refuses live reporting while any of the four rule-49 slots is null**. That
refusal is the check — do not work around it.

### 4.3 `config/<role>/reporting.json`

`"mode": "dry_run"` for every rehearsal and the warm-up. `"live"` **only** for the counted
series, flipped back immediately afterwards, confirmed with `git diff config/`.

### 4.4 The launch shell (never committed, never echoed)

```powershell
$env:NGROK_AUTHTOKEN        = "<ngrok token>"
$env:PURSUIT_NGROK_DOMAIN   = "<our reserved domain>"
$env:PURSUIT_OPPONENT_URL   = "https://<their public host>/mcp"
$env:PURSUIT_OPPONENT_GROUP = "<their team code>"
$env:ANTHROPIC_API_KEY      = "<key -- makes the language layer live>"
```

`PURSUIT_OPPONENT_GROUP` is what lets **both** our seats compute the role schedule and declare
the `game_uid` from sub-game 1 instead of sub-game 2. Without it a seat waits to learn the code
from their first greeting — and two implementations that both wait never start.

**`PURSUIT_TUNNEL_SECRET` is a `pursuit-v1` variable and does nothing in kit mode.** No module
under `src/pursuit/kit/` reads it: neither `scripts/kit_gateway.py` nor `pursuit.kit.runtime`
installs `SharedSecretMiddleware`, and `KitPeerClient` sends no headers. So there is no shared
secret to agree for a `reference-v3` series — which is exactly why §2.4 item 6 asks whether
*their* endpoint needs one.

Then the three terminals in order — **gateway first**, so a greeting arriving at T+0 has
somewhere to land — per [KIT-LEAGUE-RUNBOOK.md](KIT-LEAGUE-RUNBOOK.md) §3.

---

## 5. If they do not speak `reference-v3`

Say so **in the first exchange**, not on the day. Two conformant agents on different wires do not
play a bad game; they play **no** game, and rule 35 then zeroes both teams for a missing report.

Our other wire is this project's own v1.00 protocol — **nine** `@mcp.tool` handlers
(`handshake`, `receive_move`, `receive_barrier`, `game_over`, `receive_hint`, `receive_commit`,
`receive_ack`, `receive_reveal`, `receive_final_reveal`), a four-key envelope
`{type, turn, sender, payload}`, four-phase commit-reveal (Commit → Acknowledge → Reveal → Final
Reveal/Audit) with `sha256(canonical_json({state, move, intent, nonce}))`,
`canonical_json = json.dumps(obj, sort_keys=True, separators=(",", ":"))` — note **no**
`ensure_ascii=False` on this wire, unlike the kit's — nonce `secrets.token_hex(16)`, verified
with `secrets.compare_digest`, and a Step-0 declaration whose config digest aborts with
`CONFIG_MISMATCH` before move 1. This wire **does** enforce the tunnel's shared-secret header
`X-Pursuit-Secret`, so a secret would have to be agreed out of band.

Two extra terms belong to this wire only, because the book leaves them undefined and §3.2 makes
the contract negotiable per pair (`config/<role>/resolution.json`):

| Predicate | Our proposal | Why |
|---|---|---|
| `capture_on_barrier_race` | **true** | it only ever fires on a cell the cop legitimately sealed |
| `capture_on_swap` | **false** | measured: making the swap a capture costs the thief seat badly and gains the cop nothing it does not already have |

Absent an agreement both fall back to `BOOK_ONLY` (both `false`), which is exactly what a
book-faithful peer computes. If they propose the swap we can accept it.

Realistically, though, the kit is the common ground: it is the course's own distributed peer, and
matching a bespoke nine-tool wire byte-for-byte is a much longer conversation than matching the
reference.

---

## Done when

- Every item in §2.7 has an answer, and the §3 diff is clean.
- Both `kit.json` files are byte-identical and both `league.json` files carry all four rule-49
  slots plus both MCP addresses.
- One unscored warm-up has completed end to end, recorded in the ledger with `scored=False`.
- A T is named for the counted series, timezone written out, with `reporting.mode` still
  `dry_run` until that window opens.
