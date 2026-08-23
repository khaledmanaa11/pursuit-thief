# Kit-league runbook — playing a `reference-v3` series against another team

**Owner:** Phase 9 (written) · **Run by:** a **human**, on league day · **Companion to:**
[../phase-8/LEAGUE-RUNBOOK.md](../phase-8/LEAGUE-RUNBOOK.md), which governs the v1.00 wire and
still owns the rule-35/38/49/52 obligations. This document adds only what the league kit's wire
changes.

> **What no agent may do.** Arrange an opponent, agree terms, enter credentials, click Google's
> OAuth consent screen, send mail, choose the games-played number, or decide that a series was
> scored. Every step below marked **HUMAN** is one of those. Steps marked **CHECK** are local
> commands a human runs and reads.

> **Why this runbook is careful rather than brisk.** Rule 35: a missing **or contradictory**
> report scores **zero for both teams**. Rule 38: a false games-played declaration is an
> **absolute** disqualification. A mistake here costs an innocent opponent as much as us.

---

## 0. The shape of the day

Six sub-games make one series against one opponent team. Roles alternate. Our two seats stay two
processes; the opponent sees one public URL — the **gateway** — which forwards each inbound call
to whichever seat owns the current sub-game.

Healthy tempo, from the kit's own counted run: a whole series in **under two minutes**, sub-games
8–20 s each. *A window that shows no handshake ~60 seconds after its turn is not slow, it is
stuck.*

---

## 1. First contact — HUMAN

**Everything below goes in ONE message, in prose, before any time is named.** The kit signs 14
terms; it does **not** sign turn order, topology, tie rule, or the scent model *by name*. Every
one of those has burned a real window for somebody. Send the list, ask for theirs, and diff them.

### 1.1 The 14 signed terms — verbatim, with our values

> `board_size: 7` · `smell_grid_size: 5` · `decay_per_step: 0.1` · `emit_intensity: 0.9` ·
> `min_center_intensity: 0.5` · `max_steps: 35` · `barriers_max: 14` · `setting: "Haifa"` ·
> `hint_max_words: 15` · `axis_origin_corner: "top-left"` · `axis_start_index: 0` ·
> `thief_start: [3, 3]` · `cop_start: [0, 0]` · `num_games: 6`

Say all fourteen, including the three that are easiest to leave implicit:

- **`setting`** — `"Haifa"`. It is a signed term; a different arena is a different signature.
  (PARAMETERS Table 14 row 1, **negotiable** — so it genuinely may differ, and must be agreed.)
- **`min_center_intensity`** — `0.5`. This one is **not in the course book at all**; it is the
  kit's own value (`sparring/config.py:65`). A team building only from the book will not have it,
  and its absence changes the signature.
- **`num_games`** — `6`. Fixed by the kit (`sparring/config.py:42`). Six sub-games, not "a few".

Sources for the rest, if the opponent asks: `board_size` PARAMETERS Table 13 row 1;
`smell_grid_size` / `decay_per_step` / `emit_intensity` Table 16 rows 3/2/1 (**fixed**);
`max_steps` Table 15 row 3; `barriers_max` Table 15 row 2; `hint_max_words` Table 14 row 2;
`axis_origin_corner` / `axis_start_index` / `thief_start` / `cop_start` Table 13 rows 3/4/5/6.

### 1.2 The nine things the signature does NOT cover — say each one

1. **Scent model, by name and by hash.** We play the CORE reference model
   **`subtractive_chebyshev_v1`**, lock hash
   **`81ebee59640e80eae8ca9ee5f86abd26e7edf5cdbb27d15925cb6ee45ca6ddf4`**.
   The alternative registration, the book's multiplicative kernel
   `multiplicative_book_v1`, hashes to
   `934c220d5bf62acaa3297c6c9d723ea954c220260b02292ca17f6d5daef9f4d9`; we implement it but do
   **not** declare it. Both hashes are reproducible on either side:
   ```bash
   uv run python -c "from pursuit.kit.locks_registry import hash_for; print(hash_for('scent_model','subtractive_chebyshev_v1'))"
   ```
   Ledger burn-cause 4 was a run config still declaring last week's model. **Two peers that both
   declare, and differ, REFUSE.** Get the hash, not just the name.
2. **`survival_threshold: 35`** (PARAMETERS Table 15 row 4). Carried by the App. F binding table
   but **not** one of the signed 14 — so it must be agreed in words or the two sides can disagree
   about when the thief has won without either signature noticing.
3. **Turn order.** **The thief moves first, then the police**, sequentially, and a `step` is one
   such **round**, numbered 1…`max_steps`. Not covered by any lock.
4. **`tie_rule: series_add`** — on a level series each side takes **+2** (PARAMETERS Table 17 row
   5, tie score **2**, **fixed**). WARNINGS §6a: `series_add`, `series_replace` and `per_subgame`
   give **27/27, 2/2 and 25/25 on the same 25–25 series**. Declare the reading before the first
   window or the two reports contradict each other and rule 35 zeroes both teams.
5. **Role schedule.** The group whose id sorts **alphabetically first** (the same sort that builds
   `game_id`) is **police in the odd sub-games** — g01, g03, g05 — and thief in the even ones.
   Derived from public information, so neither side has to be told; say it anyway.
6. **Topology, and both public URLs.** We run **role-split behind one gateway**: one public URL
   for the whole series. Ask which shape they run — one address for six sub-games, or a role-split
   pair whose address changes with their role each game. LEAGUE-OPS §4: *"Refuse loudly rather
   than guess."* A driver that dials one URL against a role-split opponent is wrong half the time
   and burns its entire connect budget before failing.
7. **`turn_timeout: 180 s`** (kit `sparring/deadlines.py:117`). This is **our** wait, not a claim
   about them; tell them anyway so a slow-but-alive peer is not classified. The kit itself calls
   180 s deliberate practice-peer leniency against the book's 30 s response timeout.
8. **Both repository URLs, both team codes.** Ours: team code **`khm-mn17`** (rule 45, 8
   characters, no spaces); cop `https://github.com/khaledmanaa11/pursuit-police`; thief
   `https://github.com/khaledmanaa11/pursuit-thief`. Rule 49 wants **four** links in both teams'
   JSON — ask for their two by URL, never guess them.
9. **The Hebrew consensus key.** The signed report's signature lives under
   **`חתימת_קונסנזוס_משותפת`** — 19 Hebrew characters and two ASCII underscores (21 total), value a bare
   64-hex digest with **no** `sha256:` prefix, inserted **last**, i.e. **absent** from the
   preimage. The English-keyed bundle carries the same digest at `mutual_agreement.sha256`.
   Confirm which spelling their report signs; both are conformant and they are not interchangeable
   byte-for-byte.

Also state: **we push first and we read the response body as well as our queue** (WARNINGS §2b —
a push peer and a request/response peer are each conformant and mutually mute), and **we declare
the derived `game_uid` at the handshake** so a mispairing refuses before a move is played
(WARNINGS §2a). The uid is derived from the **negotiated 14 terms**, never from our config.

### 1.3 Then name a T

Only after every item above has an agreed answer. The T-protocol (LEAGUE-OPS §1):

1. Name a **T** — a wall-clock minute, **with the timezone written out**.
2. **Both sides launch at T**, without waiting for confirmation from the other.
3. **At T+30 s, both sides probe every hostname in play.**
4. **If an edge is not ready, kill everything and name a new T.** Do not debug into the window.

All local gates finish **before** T, never racing it (LEAGUE-OPS §3): every local check answers
HTTP on the series path, and a lax opponent transport can read any HTTP response as a delivery
acknowledgement and negotiate off a phantom. Between the last gate and the real peer binding,
**nothing of ours may answer on that path.**

---

## 2. Config edits — HUMAN, before launch

Three files, and none of them may be edited during a window.

### 2.1 `config/police/kit.json` **and** `config/thief/kit.json`

They are **byte-identical** and must stay so — edit one, copy it over the other, then diff:

```bash
diff config/police/kit.json config/thief/kit.json && echo IDENTICAL
```

| Leaf | Ships as | Set to | Why |
|---|---|---|---|
| `protocol` | `"pursuit-v1"` | `"reference-v3"` | The opt-in to the kit wire. While it reads `pursuit-v1` the seats do not answer the four kit tools at all |
| `num_games_declared` | `null` | the honest number of games this pair has played | **Rule 38.** The loader supplies no default and kit mode **refuses to start** while it is null. Take the number from [../phase-7/GAMES-PLAYED-RECONSTRUCTION.md](../phase-7/GAMES-PLAYED-RECONSTRUCTION.md) and the two `config/<role>/games_played.json` counters — **not** from memory, and never from an agent |
| `members` | `[]` | the roster | Goes into `declaration_<game_id>.json` (PARAMETERS line 165) |
| `terms.setting` | `"Haifa"` | whatever was agreed in §1.1 | Negotiable, and signed — if it changed, it changes here |

Everything else in that file is already the agreed value with its citation in `_sources`. If a
term must change, change it **here** and never in code; the loader cross-checks the terms against
`game_params.json` / `scent.json` and refuses on disagreement, naming the key.

### 2.2 `config/police/league.json` **and** `config/thief/league.json`

```
league.repo_urls.opponent_cop     <- their cop repo URL
league.repo_urls.opponent_thief   <- their thief repo URL
league.mcp_server_addresses.opponent <- their public MCP URL
league.mcp_server_addresses.own      <- our gateway's public URL
league.token_ceiling                 <- 200000 unless the lead team agreed otherwise
```

`load_league_config` **refuses live reporting while any of the four rule-49 slots is null** — that
refusal is the check; do not work around it. Token ceiling is PARAMETERS Table 18 row 4,
~200,000, **negotiable**.

### 2.3 `config/<role>/reporting.json`

Leave `"mode": "dry_run"` for every rehearsal. Flip to `"live"` **only** for the counted series,
and flip it back immediately afterwards, confirming with `git diff config/`.

---

## 3. Launch order — HUMAN

Three processes, in this order. The gateway must be listening before either seat, so that a
greeting arriving at T+0 has somewhere to land.

**Environment** — this project reads `os.environ` only and has **no dotenv loader**, so a key in a
local `.env` is not loaded. Export into the launch shell; never commit, never echo the value.
(Same block as [../phase-5/REMOTE-ROUND-RUNBOOK.md](../phase-5/REMOTE-ROUND-RUNBOOK.md) §4.)

```powershell
$env:NGROK_AUTHTOKEN       = "<ngrok token>"
$env:PURSUIT_NGROK_DOMAIN  = "<our reserved domain>"
$env:PURSUIT_TUNNEL_SECRET = "<the shared secret, agreed out of band>"
$env:PURSUIT_OPPONENT_URL  = "https://<their public host>/mcp"
$env:PURSUIT_OPPONENT_GROUP = "<their team code>"
$env:ANTHROPIC_API_KEY     = "<key — makes the language layer live>"
```

`PURSUIT_OPPONENT_GROUP` is what lets both our seats compute the role schedule (and declare the
`game_uid` from sub-game 1 instead of sub-game 2). If the opponent's team code is not exported,
the schedule is still derived at the handshake — but the uid is declared one sub-game later.

**Terminal 1 — the gateway** (the only process the opponent ever dials):

```powershell
uv run python scripts/kit_gateway.py --config-dir config/police 2>&1 |
    Tee-Object -FilePath kit_gateway.txt
```

It reads the gateway block from `kit.json` (public port **8001**, seats on **8011** police /
**8012** thief) and `security.json` for our team code. With `PURSUIT_NGROK_DOMAIN` exported it
raises the tunnel for the public port and prints the exchange block; without it, it is a plain
loopback listener. **It exits 2 if `kit.json` still reads `"protocol": "pursuit-v1"`** — that
refusal is the check that §2.1 was actually done.

**Terminals 2 and 3 — the two seats.** Launch police first, then thief; each binds its own
internal port and dials the opponent directly (outbound never goes through the gateway):

```powershell
uv run python -m pursuit.main --config-dir config/police 2>&1 | Tee-Object -FilePath kit_police.txt
uv run python -m pursuit.main --config-dir config/thief  2>&1 | Tee-Object -FilePath kit_thief.txt
```

> **`scripts/kit_launch.py` is NOT the league launcher.** It exists, and it only ever plays our
> own two seats against each other over loopback (`--self-play` is required — "this script never
> plays a stranger"). League day is the three commands above. The wire is selected by `kit.json`'s
> `protocol` leaf as edited in §2.1: the seats also honour a `PURSUIT_PROTOCOL=reference-v3`
> environment override, but the **gateway refuses to start unless the file itself says
> `reference-v3`** — so edit the file; the override is for rehearsals only.
>
> **Both seats need `PURSUIT_OPPONENT_GROUP` exported.** A seat decides which sub-games are its
> own from the alphabetical order of the two team codes; without the opponent's code it waits to
> learn it from their first greeting, and two implementations that both wait never start.

**Console capture, both stderr and stdout, for all three processes — learned the hard way, three
times** (phase-5 §4). Two honest notes: PowerShell wraps every stderr line in a
`NativeCommandError` record (harmless — the text is all there), and `Tee-Object` writes **UTF-16**,
so `grep` needs `-a` or a conversion afterwards; pass `-Encoding utf8` if your version supports it.

**Before T, also record:** each machine's UTC clock (`Get-Date -AsUTC -Format o`) — and then
compare timestamps only **within** one machine for the rest of the day; across machines the
ordering evidence is the *content*, a commit hash one side logged as sent and the other as
received. And the commit hash both seats are running.

**Port hygiene.** Use a **connect probe**, never a trial bind — on Windows two binds can both
succeed. An orphaned peer from a previous attempt **will play a game for you** and settle it while
the real peer starves and reports a timeout it did not cause. *Killing a shell does not kill what
it spawned.*

---

## 4. Rehearsal against the kit — HUMAN, and only the human

> **No agent runs the kit.** The kit clone is read-only third-party reference, outside this
> repository; nothing in it is executed, installed or imported by this project. The commands in
> this section are for a **person**, in a shell, from **the kit's own directory**, with its own
> `fastmcp` install. They are quoted verbatim from the kit's `sparring/README.md` and CLI.

Run this **before** naming a T with a real opponent — it is a rule-52 unscored warm-up, and every
remote round in this project's history has needed one.

```bash
# a full six-sub-game series against itself — no dependencies, a few seconds
python -m sparring.cli selfplay

# play a series against YOUR implementation: both sides dial each other
# (MCP pushes one way per session, so serving alone answers tools but plays nothing)
python -m sparring.cli serve --port 8931 --peer http://localhost:<your-port>/mcp --role thief
# and point your peer at http://localhost:8931/mcp
```

- **`--peer` is what makes it PLAY.** Without it the process prints `TOOLS ONLY — no game loop
  runs in this mode` and never answers with a move of its own.
- **`--role`**: the two peers need **complementary** values. Start exactly one side with
  `--role thief`, or both open every sub-game as police and the handshake refuses with
  **SPAR-N07**. `alternate` is an alias for `police`.
- **Point `--peer` at our gateway's URL** (`http://127.0.0.1:8001/mcp` locally), not at a seat.
  That is exactly what a real opponent will dial, so rehearsing against a seat rehearses the wrong
  topology.
- **Our side of the rehearsal, verbatim.** The sparring peer's default group id is
  `sparring-local`, which sorts **after** `khm-mn17`, so we are police in the odd sub-games and
  the sparring peer must be started with `--role thief` (the line above is already right). Export,
  in each seat's shell, before launching gateway → police → thief exactly as in §3:

  ```powershell
  $env:PURSUIT_OPPONENT_URL   = "http://127.0.0.1:8931/mcp"
  $env:PURSUIT_OPPONENT_GROUP = "sparring-local"
  ```
- **The 14 terms must value-equal the sparring peer's, and one of ours does not by default.** The
  kit's `SparConfig` ships `setting: "Haifa"` and its CLI has **no flag to change it**, so for the
  rehearsal set `terms.setting` to `"Haifa"` in **both** `kit.json` files (they stay byte-identical),
  and restore the value agreed with the real opponent afterwards. Every other default already
  matches ours (board 7, grid 5, decay 0.1, emit 0.9, min-centre 0.5, 35/35, quota 14, 15 words,
  top-left, index 0, starts, `num_games` 6) and its default scent model is ours
  (`subtractive_chebyshev_v1`). A mismatch refuses at the handshake as **SPAR-N03** and names
  the differing key.
- Set **`--turn-timeout 30`** to calibrate for a counted game if you want the book's response
  timeout rather than the kit's 180 s leniency.
- Exit codes are distinct on purpose: `0` clean · `1` internal error · `2` usage · `3` preflight
  refused · `4` handshake refused · `5` port already held · `6` played but a sub-game ended in a
  technical loss or tamper forfeit · `7` no opponent ever arrived.

**Probe the edges before blaming anyone's code** (LEAGUE-OPS §2, kit `tools/netcheck.py`):

```bash
python tools/netcheck.py https://peer.example/mcp --expect 406
python tools/netcheck.py https://peer.example/mcp --tool-call
python tools/netcheck.py --loopback 8931 https://cop.example.com https://thief.example.com
```

`--tool-call` also POSTs an MCP `initialize` — *"the probe that catches 421 in seconds"*. The
`--loopback` proof binds a throwaway server on `127.0.0.1:<port>`, fetches each of **our own**
public hostnames and demands a nonce back, proving tunnel + ingress + host-header rewrite in one
shot. It prints `OWN RECEIVING PATH PROVEN end-to-end` — and then: **free the port before the real
peer binds it.** Exit codes: `0` as expected · `1` a probe failed · `2` usage · `3` the loopback
proof failed.

`406` / `502` / `530` / `404+ERR_NGROK_3200` are **four different facts** and only one of them is
about their agent.

**Record every rehearsal in the ledger as unscored**, with `scored=False` — it has no default, and
omitting it raises:

```python
record_league_game(..., scored=False, opponent="<their team code>", game_id=..., outcome=..., commit_hash=...)
```

---

## 5. After the series — HUMAN

**Finish all six sub-games even after one fails.** WARNINGS §1: *a series that did not fully
settle sends **nothing***, and rule 35 then zeroes both teams. **Derive totals, never declare
them.** Our seat for sub-game *N* opens its handshake only after the other seat's
`subgame_{N−1:02d}.json` summary **exists** in the shared series directory — the gate is that
file, not the previous process exiting.

### 5.1 Send the report

```bash
uv run python scripts/kit_report.py --config-dir config/police \
    --game-id <game_id> --recipient mandatory --confirm-live-send --scored
```

**Run `--help` first and take the flag names from it** — the three load-bearing ones are
`--recipient`, `--confirm-live-send` and `--scored`, and their meanings are fixed below; the
argument that selects *which* series (`--config-dir` / `--game-id` above) is whatever the tool
prints. Do not guess a flag.

- **`--recipient` is required and has no default.** The literal token `mandatory` expands to the
  spec's grading address; anything else is taken as typed. This exists because a rehearsal that
  "just used the config" once mailed the lecturer a throwaway self-play report. To rehearse the
  send, type your own address — the banner will say `REHEARSAL` instead of naming the lecturer.
- **`--scored`** is the honest statement about what this series was; it flows straight into the
  ledger and it is never defaulted. Rule 52: **exactly one scoring series per opponent**;
  `league_ledger_bounds.py` refuses an eleventh game and refuses a second scored game against an
  opponent already scored (PARAMETERS Table 18 rows 3 and 5).
- The report **refuses to assemble** unless all `num_games` sub-game summaries are present under
  `game_artifacts/kit/<game_id>/`. That refusal is the settlement guard; do not work around it.
- Distinguish, by exit code, *"I refused to report"* from *"the report did not reach anyone"* —
  they are different faults with different fixes.

### 5.2 Confirm it arrived

- The JSON is an **attachment** (`application/json`) **and** the summary is in the text body.
- The attached JSON carries the **commit hash** the series ran on (rule 53).
- The consensus signature is present under the agreed key (§1.2 item 9), computed with the
  **spaced** canonical form, over a scope that does **not** contain the signature key.
- OAuth refresh tokens in a Testing-mode GCP project **expire after 7 days**, and a send-only
  scope cannot create drafts. Re-authorize before the day, never inside the window.

> **The league-day temptation, named so it can be refused.** If their report and ours disagree,
> the cheap move is to edit ours to match and keep the points. That is rules 16, 22 and 38
> territory, and every one of them is an absolute disqualification. **Report the disagreement.**

### 5.3 Commit the artifacts

Under `game_artifacts/kit/<game_id>/`, per series:

| Artifact | Count | What it is |
|---|---|---|
| `declaration_<game_id>.json` | 1 | both teams' identities, four repo URLs, MCP addresses, hardware spec, model, token ceiling, commit hash |
| `config_<game_id>_g<NN>.json` | 6 | the signed terms and locks for each sub-game |
| `log_<game_id>_g<NN>.json` | 6 | the sealed record chain, ours and theirs, per sub-game |
| `result_<game_id>.json` | 1 | the emailed report, with the consensus signature |
| the ledger | 1 | `config/<role>/league_ledger.json` — **must be committed and must advance** (WARNINGS §5a) |

One `game_uid` across all four kinds. Verify before committing, then commit deliberately, one
directory per series — `game_artifacts/` is otherwise untracked development scratch.

**Archive between attempts, never delete.** A burned attempt and the real series share a
deterministic `game_uid`, *"so they name the same files."* Practice artifacts get a **distinct
group id** so they cannot be mistaken for the counted ones.

Then flip `reporting.mode` back to `dry_run`, set `kit.json`'s `protocol` back to `"pursuit-v1"`,
and confirm with `git diff config/`.

---

## 6. Failure playbook — the top ten, in the kit's own severity order

Things that zero **both** teams come first.

| # | Symptom | What it actually is | Do this |
|---|---|---|---|
| 1 | A sub-game failed and someone suggests reporting the rest | **A series that did not fully settle sends NOTHING.** Rule 35 zeroes both teams for a missing *or contradictory* report | Finish all six sub-games anyway. Derive totals; never declare them. Decide **before** starting that a run which could not deliver a report refuses to begin |
| 2 | All four of our artifacts agree, but the cross-team join fails | **`game_uid` derived from our config instead of the negotiated 14 terms.** Self-consistent everywhere; wrong only cross-team; it stayed silent for a whole six-sub-game series once | Gate with `python tools/check_artifacts.py <our dir> --terms terms.json`, then `python tools/check_artifacts.py <our dir> <their dir>`. Declare the derived uid at the handshake so a mismatch refuses before a move |
| 3 | Every probe passes — `tools/list`, argument names, terms, signatures, HTTP 200 — and no game happens | **Answering a push is not replying to it.** A push peer and a request/response peer are each conformant and mutually mute | Take both defences: read the **response body** as well as your queue, and **push first** without waiting to be spoken to |
| 4 | Their `tools/list` has names we do not recognise | **A dialect, not a corpse** | Log the tool names actually received, both directions, tallied — **names only, never bodies**. Name the mismatch to the opponent instead of retrying the endpoint |
| 5 | Their edge returns an error and the instinct is to blame their agent | `406` / `502` / `530` / `404+ERR_NGROK_3200` are **four different facts**; only one is about their code. A bare `502` check cannot tell a healthy idle tunnel from one with no ingress | Run `netcheck` with `--tool-call`. Put the probe in the launcher and gate on it |
| 6 | A rehearsal is about to use the configured recipient | **Make the lecturer's address unreachable, not merely unconfigured** | `--recipient` has no default; `mandatory` is a word you must type. Practising → mail at yourselves or nothing. Authorize before the match, never inside it. One counted series per opponent |
| 7 | Two sets of filenames for one match | **`game_id` is the sorted pair**, `"-vs-".join(sorted([g_a, g_b]))`. Naming ourselves first yields one match with two names and two unjoinable reports | Never self-first. Diff the derived `game_id` with the opponent before T |
| 8 | A window settles that nobody was watching; our real peer reports a timeout | **Stale state does not announce itself.** An orphaned peer will play a game for you; killing a shell does not kill what it spawned | Connect-probe the port before binding; archive between attempts and never delete; a settled peer stops accepting |
| 9 | Our schema advertises a verdict our code never assigns; or the thief is boxed in and says nothing | **A verdict your schema advertises must be producible by your code**, and **an ending only you can see must be SAID** | For every value the `result` field can carry, find the line that assigns it. The rule-46/47 concession is `claim_response: {"claim": [cell], "caught": true}` — unsaid, you fork the game |
| 10 | An audit passes on a record that was rewritten wholesale | **Audit against the commitment that ARRIVED, not the one in the record.** A record whose position, nonce *and* commitment were all rewritten is perfectly self-consistent — you are verifying a document against itself | Keep an archive of live commitments, bind the disclosure to it, and confirm on a real game that the archive is non-empty |

**Three refusals worth naming apart, because they have three different fixes:** *terms absent* ≠
*terms differing* ≠ *bystander window*.

**And the one that ends a series quietly:** a failed handshake ends in ~60 s while a real
sub-game takes minutes, so **the side that failed runs ahead and never resynchronises** — one side
on sub-game 4 while the other is on sub-game 2. That is the shape rule 35 zeroes for both. If the
sub-game numbers have diverged, stop, do not "catch up", and name a new T.

---

## Done when

- All six sub-games settled; totals **derived** from the six, not declared.
- One `game_uid` across `declaration`, six `config_g<NN>`, six `log_g<NN>` and `result`.
- Both sides' mutual audits clean, or a tamper forfeit is on the record as one.
- The report is confirmed **received**, with the commit hash inside it, signed under the agreed
  consensus key.
- The ledger is committed and has **advanced**, with `scored` set honestly.
- `reporting.mode` is back to `dry_run`, `kit.json` `protocol` is back to `"pursuit-v1"`, and
  `git diff config/` shows it.
- The three console captures and both machines' clock recordings are archived with the artifacts.
