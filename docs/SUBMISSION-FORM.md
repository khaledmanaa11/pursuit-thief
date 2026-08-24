# Submission form — *Submitting Final Project UOH CS B 2026*

**Team:** `khm-mn17` · **Prepared:** 2026-08-24 · **Status:** form complete · ⚠️ **one scored game short — see §Blocker**

> Every figure below is copied from a committed artifact, not from memory. The sources are named
> per row so a grader — or a future session — can re-derive them. Fields marked ⬜ are the
> owner's to fill and **no agent may fill them**: the self-assessment score (rule 55), the ID
> card number, and the Hebrew name.

---

## Fields 1–13

| # | Field | Value | Source |
|---|---|---|---|
| 1 | Group ID code (8 chars, English, no spaces) | **`khm-mn17`** | `config/<role>/security.json` → `team_code` |
| 2 | Self-scoring recommendation | **95 / 100** | [SELF-ASSESSMENT.md](SELF-ASSESSMENT.md) — rule 55: **code quality only**, never league results. Entered by the owner 2026-08-24 |
| 3 | Cop repository URL | `https://github.com/khaledmanaa11/pursuit-police` | `league.json` → `repo_urls.own_cop`; tag `v1.00` @ `406b9e45…` |
| 4 | Thief repository URL | `https://github.com/khaledmanaa11/pursuit-thief` | `league.json` → `repo_urls.own_thief`; tag `v1.00` @ `e8481e2b…` |
| 5 | AI Agent email that sent results | `khaled.mnaa43@gmail.com` | Gmail message id `1a033cb20cd085a4` |
| 6 | Student 1 | Khaled Manaa · ID `325424240` · ח'אלד מנאע | — |
| 7 | Student 2 | **none — one-person team** | — |
| 8 | Legal games played **and emailed** | **1** | `config/police/league_ledger.json`, one entry, `scored: true` |
| 9 | Maximum points accumulated | **60** | `result_khm-mn17-vs-s82kma9e.json` → `final_result.total_score` |
| 10 | Games won | **1 series** (4 of 6 sub-games) | `final_result.sub_games_won` = 4–2, `winner_group: khm-mn17` |
| 11 | Games lost | **0 series** (2 of 6 sub-games) | same |
| 12 | Games drawn | **0** | `final_result.ties: 0`, `series_tie: false` |
| 13 | Bonus eligibility | first meeting vs `s82kma9e`, **diversity reward claimed** | Table 18 row 2 (+10, win vs an opponent not yet faced) |

**Fields 10–12 read "games" ambiguously.** The rows above answer in **series**, with sub-games
bracketed. On a sub-game reading it is won 4 / lost 2 / drawn 0. Either is defensible; what
matters is not mixing conventions between field 9 (a points total across sub-games) and 10–12.

---

## Field 14 — teams played

| | Game date | Start | End | Opponent team | Score (us) | Score (them) | Their declared games | Their agent email |
|---|---|---|---|---|---|---|---|---|
| 1 | 2026-08-24 | 15:22 | 15:36 | `s82kma9e` | **60** | **40** | **6** | `mhmdabad10@gmail.com` |

One row only. Times are Asia/Jerusalem (UTC+3), taken from the sub-game log mtimes: `g01`
written 15:22, `g06` 15:36. Their declared figure is
`games_played_including_this.s82kma9e = 6`, stated in their pre-match confirmation.

**The `salareen` game is deliberately absent.** It was played 2026-08-23 22:23–22:43 and settled
30–15 to us, but it was **unscored** and no report was emailed. Field 14 asks for games "your
agent emailed the instructor about", so listing it would overstate the count — rule 38 territory.
Its evidence is committed under `game_artifacts/kit/khm-mn17-vs-salareen/` and analysed in
[phases/phase-9/opponents/salareen.md](phases/phase-9/opponents/salareen.md).

---

## Blocker — the minimum is TWO scored games

`docs/PARAMETERS.md` Table 18 row 3: **minimum games = 2**, status **fixed**, against
**different** teams. Rule 31's sanction for falling short is **no passing grade**.

**One scored series exists.** A second, against a team other than `s82kma9e`, is required before
this form is submitted. The unscored friendlies do not count toward it, however cleanly they
settled.

Practical constraint: the Gmail refresh token was written 2026-08-19 and a Testing-mode GCP
project caps refresh tokens at **7 days**, so it expires around **2026-08-26**. A second series
after that date needs re-authorisation first — done **before** the match window, never inside it.

---

## The counted series, for the record

`game_id` `khm-mn17-vs-s82kma9e` · `game_uid` `aefe2544-05e7-8e6a-c338-9b2925d75610` ·
commit `f7057d68453c23f3d6999cefce74e348f58fe120`

| g | our role | outcome | us | them |
|---|---|---|---:|---:|
| 1 | police | capture | 20 | 5 |
| 2 | thief | survival | 10 | 5 |
| 3 | police | survival (theirs) | 5 | 10 |
| 4 | thief | survival | 10 | 5 |
| 5 | police | survival (theirs) | 5 | 10 |
| 6 | thief | survival | 10 | 5 |

Six mutual audits **Verified OK** in both directions; artifact inventory 14/14; bundle
validation PASS. Both teams derived the trimmed-scope settlement digest independently and they
matched byte-for-byte — `3762a0df4f04c0540e46db2fac91b696f1e473473067c92a51b69bc0dc029b5a` —
**before** either side released a report.

**Token spend was 227,043 against the ~200,000 ceiling** (Table 18 row 4, negotiable). The
overspend is real, was disclosed to the opponent before either report was released, and the
reported figure is the true one. Cause: `TokenBudget`'s lifetime is one **sub-game**, not one
series, so at ~41,000 per sub-game the 140,000 degrade rung is unreachable. Recorded here rather
than quietly corrected because the report a grader opens carries the honest number.
