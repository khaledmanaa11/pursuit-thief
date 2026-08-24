# Session handoff — league day, 2026-08-24

Paste the block below into a new session. It is written to be self-contained: everything a
fresh session needs to continue without re-deriving today's decisions.

---

## THE PROMPT — copy from here

I am Khaled Manaa, team `khm-mn17`, one-person team, finishing the *Orchestration of AI Agents*
final project (University of Haifa). Read `CLAUDE.md` first — its standing rules bind you.
Repo: `C:\Users\Hp\OneDrive\Desktop\Semester6\ORCHISTRATION_AI\final_project`, branch `main`,
HEAD `511c725`.

### Where we are

The project is built and submitted-ready except for **one blocker**: I have played **one**
scored league series and the minimum is **two, against different teams**
(`docs/PARAMETERS.md` Table 18 row 3, status **fixed**; rule 31's sanction is *no passing
grade*). A second counted series against a NEW opponent is the only thing gating my grade.

### What happened today, in order

1. **Unscored friendly vs `salareen`** (2026-08-23, 22:23–22:43). Settled 30–15 to us. Raw was
   90–30, but our audit correctly refused three sub-games as **tamper forfeits**: their thief
   answered `caught: true` on cells its own sealed `position` contradicted, one diagonal step
   out, three times. Diagnosis and evidence in
   `docs/phases/phase-9/opponents/salareen.md`. Our own chains were clean in all six.
2. **Unscored friendly vs `s82kma9e`** (2026-08-24, ~13:40). Settled 75–35 to us, six mutual
   audits clean both directions, raw == settled. Their implementation is correct.
3. **COUNTED series vs `s82kma9e`** (2026-08-24, 15:22–15:36). **Won 60–40**, sub-games 4–2.
   Six mutual audits Verified OK both ways, artifact inventory 14/14, bundle validation PASS.
   `game_id` `khm-mn17-vs-s82kma9e`, `game_uid` `aefe2544-05e7-8e6a-c338-9b2925d75610`,
   ran on commit `f7057d68`.
4. **Report delivered** to `rmisegal+uoh26finalgame@gmail.com`, Gmail message id
   **`1a033cb20cd085a4`**, `result_khm-mn17-vs-s82kma9e.json` attached. Ledger at
   `config/police/league_ledger.json` records it `scored: true`.
5. **Submission form filled** — `docs/SUBMISSION-FORM.md` (repo record) and
   `C:\Users\Hp\Downloads\uoh-rl07-final-project-2026-FILLED-khm-mn17.docx` (the real form).
   Self-assessment **95/100**, recorded in `docs/SELF-ASSESSMENT.md`.

### Current config state — SHIPPED, do not assume otherwise

`protocol: pursuit-v1` · `num_games_declared: null` · `team_code: khm-mn17` ·
`reporting.mode: dry_run` · `setting: "Haifa"` · `members: ["Khaled Manaa"]` ·
both `kit.json` byte-identical. `league.json` still carries `s82kma9e`'s links — **replace the
opponent slots when a new opponent is agreed**; `load_league_config` refuses live mode while
any of the four rule-49 slots is null.

### To play the second counted series

Three launch leaves, set by hand, reverted after: `protocol` → `reference-v3`,
`num_games_declared` → **1** (one prior counted series, so
`games_played_including_this = 2`), and the opponent's two repo URLs + MCP address into BOTH
`league.json` files. `reporting.mode` stays `dry_run` — the reporter LIFTS it in memory and
**refuses to run if the config on disk is already `live`**.

Launch is three terminals, all from the project directory, gateway FIRST:

    # T1 gateway
    $env:NGROK_AUTHTOKEN      = (Get-Content .env | Select-String '^NGROK_AUTHTOKEN=').ToString().Split('=',2)[1].Trim()
    $env:PURSUIT_NGROK_DOMAIN = (Get-Content .env | Select-String '^PURSUIT_NGROK_DOMAIN=').ToString().Split('=',2)[1].Trim()
    uv run python scripts/kit_gateway.py --config-dir config/police 2>&1 | Tee-Object -FilePath kit_gateway_X.txt

    # T2 police, T3 thief -- BOTH need all three env vars or the seat serves MCP and never plays
    $env:PURSUIT_OPPONENT_URL   = "https://THEIR-HOST/mcp"
    $env:PURSUIT_OPPONENT_GROUP = "<their team code>"
    $env:ANTHROPIC_API_KEY      = (Get-Content .env | Select-String '^ANTHROPIC_API_KEY=').ToString().Split('=',2)[1].Trim()
    uv run python -m pursuit.main --config-dir config/police 2>&1 | Tee-Object -FilePath kit_police_X.txt
    uv run python -m pursuit.main --config-dir config/thief  2>&1 | Tee-Object -FilePath kit_thief_X.txt

Then report (I run it, never an agent — the runbook forbids agents sending mail):

    uv run python scripts/kit_report.py --series-dir game_artifacts/kit/<game_id> --config-dir config/police --recipient mandatory --opponent-code <their code> --confirm-live-send --scored

`PURSUIT_GMAIL_CREDENTIALS_PATH` = `C:\Users\Hp\gmail-oauth\client_secret.json` and
`PURSUIT_GMAIL_TOKEN_PATH` = `C:\Users\Hp\gmail-oauth\pursuit_token.json` must be exported in
that terminal or the send dies building the transport.

### Every way today's launches actually failed — do not repeat them

* **Seat launched without `PURSUIT_OPPONENT_URL`/`GROUP`.** It serves MCP and never opens
  sub-game 1. The tell: no `sub-game 1: we are police against <them>` line. Happened twice.
* **Seat launched from the wrong directory** (`C:\Users\Hp`) → `No module named 'pursuit'`.
* **Stale gateway reused between matches.** It carries the previous series' routing state and
  the OLD `team_code` it read at startup. Restart it for every match.
* **One side up before the other.** Their runner was live 3 minutes before our seats existed;
  their greeting hit nothing, our gateway dropped it after its retry ladder, our seat waited
  out 180s, hit `SPAR-N09`, and ran ahead to sub-game 3 while they sat on 1. Both sides launch
  AT an agreed wall-clock minute, neither early. If sub-game numbers diverge, stop and re-agree
  a T — never try to catch up.
* Probe both endpoints right before T. **406 = healthy MCP. 502 = tunnel up, runner down.
  404+ERR_NGROK_3200 = tunnel not up.** Three different facts.

### What to tell a new opponent

Send `docs/phases/phase-9/KIT-EXCHANGE-PACKET.md` §2. Insist on three things learned the hard
way: (1) their thief's `caught: true` must match its own sealed `position` or our audit records
a tamper forfeit and mismatched reports zero BOTH teams under rule 35; (2) artifact-first
settlement — both write result artifacts, exchange and compare trimmed-scope digests, and only
then send one report each; (3) both launch at an agreed minute.

### Open defects, honestly recorded, NOT fixed

* **Token ceiling breached: 227,043 against ~200,000.** `TokenBudget`'s lifetime is one
  **sub-game**, not one series, so at ~41,000 per sub-game the 140,000 degrade rung is
  unreachable. Halving the thresholds does NOT work and was reverted. Disclosed to the opponent
  before either report was released; the reported figure is the true one.
* **Our cop under-uses its barrier quota.** In the sub-games their thief survived it spent 8
  and 11 of 14, closed to distance 2, then lost contact. The fix is to tie barrier spend to
  proximity in `kitsearch`/`kitbrains` — not attempted.
* `docs/phases/phase-8/gate8_measurement_evidence.json` G6-08 reports the rule-41 Git tag as a
  GAP. It is a **false negative**: the gate runs `git tag -l` in the dev repo, while `v1.00`
  lives on both submission repos.

### The last step, AFTER the second series — do not do it before

Three commits (`82b07f4`, `783e97c`, `511c725`) are **not in the published repos**, which sit at
the `f7057d6` build (`406b9e45` police / `e8481e2b` thief, both tagged `v1.00`, CI green). Do
ONE rebuild+republish at the end covering both games' evidence:

    uv run python scripts/build_split_repos.py --dest C:/Users/Hp/pursuit-split-repos --replace --gates --with-history --json docs/phases/phase-8/split_build_evidence.json

Run it from a shell with `sh` on PATH (Git Bash, or prepend `C:\Program Files\Git\bin`) —
`split_verify.py` shells out to `sh` and PowerShell alone fails with `WinError 2`. `--replace`
DESTROYS each output's remote and tag: re-add `origin` and re-cut annotated `v1.00` afterwards,
then `git push --force origin main` and `git push --force origin v1.00` from **inside the
split-repo directories only**. Verify with `uv run python scripts/measure_gate8.py` →
criterion 1 must read `PUBLISHED PASS`. If a build fails oddly, delete both output directories
first — a stale `.venv` inside one caused `ModuleNotFoundError: No module named '_pytest'`.

### Hard constraints

* **My Gmail refresh token expires ~2026-08-26** (Testing-mode GCP caps refresh tokens at 7
  days; written 08-19). Re-authorise BEFORE a match window, never inside one.
* Rule 52: **exactly one scored series per opponent** — `s82kma9e` is spent.
* Rule 38: the games-played declaration is mine alone; friendlies do not count toward it.
* No agent sends mail, enters credentials, arranges an opponent, or chooses the games-played
  number.

### What I want you to do

Ask me who the new opponent is and what they have sent. Then verify their terms digest, seating
and lock hashes against ours BEFORE agreeing a T, set the launch leaves, and hand me the exact
terminal commands. Do not spawn subagents or workflows — I am paying per token and this work is
better done directly.

## END OF PROMPT
