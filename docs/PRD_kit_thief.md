# PRD — the kit search brains (`KitEvader`, `KitChaser`)

**Mechanism:** how the agent chooses its action under the **league kit's** rules (`wire_shape:
reference-v3`), as opposed to the v1.00 simultaneous-move protocol.
**Status:** implemented (Phase 9) · **Companion:** [`PRD_kit_interop.md`](PRD_kit_interop.md) (the wire)
**Segal §2.3:** every algorithm or central mechanism carries its own PRD. This is that document.

> [`PRD_matrix_mover.md`](PRD_matrix_mover.md) specifies the mover for the **v1.00** protocol and
> is not superseded by this one. The two protocols have different rules, so they have different
> movers; §7 records why one brain cannot serve both.

---

## 1. The problem this mechanism solves

The v1.00 mover ([`PRD_matrix_mover.md`](PRD_matrix_mover.md)) solves a **simultaneous** zero-sum
matrix game: both agents choose from the same pre-turn state, and the unexploitable play at a
contact square is mixed. That is the right model for the book's Commit-Reveal turn (book §5.3.2
p.35), and it is the wrong model for the league kit.

Under `reference-v3` the kit plays a **sequential** game, and both cells are public in practice.
Three facts, each verified against the kit's own source rather than its prose:

| Fact | Where it is fixed |
|---|---|
| **The thief moves first**, then the cop — one full round per `step` | `sparring/netplay.py::_play_one` (`our_move_first = role is Role.THIEF`); fact sheet D §2.2 |
| The cop's `capture_claim` carries **its own current cell on every police turn** | `sparring/turnloop.py` (`claim = list(self.engine.position) if … POLICE else None`); fact sheet D §3.2 |
| Every side must transmit its `smell_grid`, whose maximum sits on the **sender's own cell** | `sparring/rules/scent.py` `Trail.full_turn`; fact sheet D §7 |

The consequence is the design premise of this mechanism:

> **This is a full-information pursuit–evasion game with a wall-building pursuer.** `info_mode:
> belief` is structurally true of the *wire* — the rival's position is never a field — and
> practically false of the *game*, because each side broadcasts its own cell every turn by two
> independent routes. A brain that treats the opponent's cell as unknown is discarding a fact the
> opponent handed it.

Our first kit-mode brain did exactly that. It folded the smell grid in as a soft Bayesian
likelihood ("Regime B") and sampled the cop's cell from the posterior, so its thief was
**captured in 5–6 steps in every loopback sub-game**. §5 is the fix.

### Why the capture rule makes this sharp

The three capture families (SPEC §3.1; `kit/engine_terminal.py`) are co-location, a barrier on
the thief's cell (rule 46), and a thief with no legal move (rule 47). Families 2 and 3 are why
distance alone is the wrong objective: a cop that reaches the thief's neighbourhood **with quota
in hand simply wins**, because it can wall the cell the thief stands on. So the thief's real
constraint is not "stay far" but **"never end a move where the cop can reach or wall me next
action"**, and its real objective is the room it keeps afterwards.

## 2. What it does

Per turn, for either seat:

```
1. build the search root from the wire observation                (strategy/kitbrains.position_from)
2. expand the kit's sequential successors, thief-first             (strategy/kitgame.py)
3. alpha-beta minimax, iteratively deepened against a clock        (strategy/kitsearch.py)
4. static evaluation at the horizon, thief-perspective             (strategy/kitvalue.py)
5. return the chosen child as a Decision (move, or STAY + barrier) (strategy/kitbrains.py)
```

**Inputs:** `GameState`, `GameParams`, a per-turn millisecond budget, a seeded `Random`.
**Output:** a `Decision` (move, provenance `MoveSource.SEARCH`, optional barrier).
**No language model is reachable from this module** (rule 25 — the algorithm chooses every move;
the LLM only decodes inbound hints and writes outgoing bluff text).

### 2.1 `kitgame.py` — the physics, stated once

`KitPosition` is one node: both cells, the shared barrier set, the cop's **remaining** quota, the
thief's completed-move count, and which seat is to move. `thief_successors` / `cop_successors` are
the only statement of the kit's sequential rules that anything reasoning ahead uses — the search,
both brains and the training arena all expand through them, so "what we search" and "what the wire
adjudicates" have exactly one place to disagree, and it is under test.

Two subtleties are encoded rather than commented:

- **Only rule 47 can end the game on the thief's own move.** Stepping onto the cop is *not* a
  capture in `thief_successors`: co-location is adjudicated from the cop's claim, which names the
  cop's cell *after its own action*, so it is the cop's STAY one ply later that captures. A search
  that marked it early would refuse safe moves.
- **Survival is checked after the thief's own move**, `step >= survival_threshold` — the thief that
  completes move 35 has won before the cop takes its 35th action (fact sheet D §3.7, §8-H).

### 2.2 `kitsearch.py` — alpha-beta, iteratively deepened

One searcher serves both seats: the thief maximises `kitvalue.evaluate` and the cop minimises the
same zero-sum number. **So the cop our thief defends against in the arena is the cop we ship** — a
thief that survives it has survived a worst-case reply inside the horizon, not a heuristic one.

Iterative deepening rather than a fixed depth, because the per-turn allowance is real: a fixed
depth either wastes a quiet position's budget or blows a crowded one's. Depth 1 always completes,
so there is always an answer, and only the last **completed** depth is returned — never a
half-searched ply. The deadline is read every `CLOCK_EVERY = 256` nodes rather than per node.

Move ordering is deliberately cheap (endings first for whoever benefits, then the Manhattan gap):
a static evaluation per child would cost more than the ordering saves.

### 2.3 `kitvalue.py` — what the horizon cannot see

Pursuit theory on grids fixes the shape of this: **a single cop never corners a perfect evader on
an open grid** — the grid's cop number is two — so the cop's only route to a capture is
*structural*: wall the thief's component down until it is a tree, then herd along it. The thief's
value is therefore mostly about **room**, and distance is a tactical margin the search already
enforces rather than the objective.

| Feature | Weight | Why it is in |
|---|---|---|
| `distance` (BFS thief→cop, capped at 6) | `1.0` | the tactical margin; capped so a far cop stops paying more |
| `territory` (cells strictly nearer the thief) | `0.35` | Voronoi room — what the thief actually gets to use |
| `cop_territory` (cells strictly nearer the cop) | `−0.10` | the same board seen from the other side |
| `exits` (free orthogonal neighbours) | `1.5` | the direct rule-47 guard |
| `ring` (rings of board to the nearest edge) | `1.0` | edges and corners need two or three barriers to finish |
| `cycles` (cycle rank of the component, capped at 12) | `0.6` | a component with no cycle is a tree, and a tree is losable |
| `sealed_off` + `region` | `40.0`, `0.25` | the cop cannot reach the thief's component at all |

The weights are an **engineering prior** on the same footing as `strategy/weights.PRIOR`:
hand-set, documented, overridable through `EvalWeights`, and **never a game parameter** (rule 1).
The two terminal magnitudes (`±TERMINAL = 10 000`) are ordering devices, larger than any feature
sum a 7×7 board can produce; a capture counts the step so the search prefers a *later* capture and
an *earlier* survival.

Every graph quantity is read through `strategy/graphcache`, which memoises on the barrier set — the
dozens of leaves one decision expands share a handful of distinct boards.

## 3. The two brains

| Brain | Seat | Registry name | What it returns |
|---|---|---|---|
| `KitEvader` | thief | `kit_evader` | the chosen child's thief cell; never a barrier (STRAT-05) |
| `KitChaser` | cop | `kit_chaser` | a move, or `move == own cell` + the walled cell, which is the shape `kit/bridge_actions.to_wire` turns into `STAY` + `barrier_placed` |

Both are `BrainBase` movers, so they plug into `registry.build_brain` by name and ride the same
`Observation`/`GameState` seam every other brain uses. The per-turn allowance is `strategy.json`'s
`max_decision_ms` — the leaf that file already carries for exactly this purpose.

## 4. Cost — measured, not estimated

Wall-clock per decision is whatever `max_decision_ms` allows, by construction; what varies is the
depth reached. The league allowance is **1 000 ms** (`config/<role>/strategy.json`), which is
1 s × 35 moves ≈ 35 s of thinking per sub-game against a **180 s per-message** budget
(`kit.json` `budgets.turn_timeout`) and the book's 30 s response timeout — comfortable on both.

The arena measures at a smaller allowance so 500-game matchups finish, and reports which one it
used (`training/kit_eval.py --budget-ms`). See [`STRATEGY.md`](STRATEGY.md) for the measured table.

## 5. Regime A — reading the cell the wire gives away

This is the change that turned a thief captured in 5–6 steps into one that survives. Three pieces:

**`bridge_physics.fresh_argmax(smell, fresh)`** — under the reference model the emitting cell
carries exactly `emit − decay` after the one decay that precedes transmission (`0.9 → 0.8` under
the signed terms), and every cell emitted on an earlier turn has decayed at least once more. So
the grid's maximum equals `fresh` **iff** the sender emitted this turn, and it sits on the
sender's current cell. A lower maximum means an absent or foreign model, and the caller stays in
Regime B. Nothing is inferred that the opponent did not transmit.

**`bridge_physics.rival_cell(role, claim, smell, fresh)`** — the thief reads the cop's
`capture_claim`, cross-checked against the cop's fresh smell argmax (a disagreement is logged: a
cop whose claim and trail differ is lying about one of them). The cop reads the thief's fresh
smell argmax. `turn_adjudicate.observe_claim` is what remembers the claim, and it treats an
off-board claim as evidence to ignore rather than a violation to refuse — answering it honestly
costs nothing, and ending the sub-game over it would be a technical loss the opponent could
dispute.

**`bridge_actions.run_brain(..., rival_cell=…)`** — **Regime A is exact here, not sampled.** The
kit's order is sequential, so the rival has *already acted* when we decide; the adapter's Regime-A
pipeline, which predicts the rival one joint turn ahead and then samples, would blur a fact into a
guess. Instead the belief map is collapsed onto the cell with `observe_exact` (so the hint planner
still reads the truth) and the wrapped brain is handed the exact state directly. Regime B is
unchanged and still the fallback whenever the wire yields nothing.

**Rules 2 and 9 are untouched by this.** Every cell read here arrived on the wire *from the
opponent itself*; no state is shared between our two processes, and what a view may display is
still `strategy/display_belief.py`'s question, not this path's.

## 6. Honesty — what this mechanism must never do

The kit's incentive table (SPEC §3.1) makes a false `caught: true` worth 5 points to the thief and
20 to the cop, so **neither peer can be left to catch it** — and both are corroborated at the
audit against the *cop's own* barrier record. This mechanism therefore:

- never fabricates a capture, a concession or a survival claim — those come from
  `kit/engine_terminal.py`, from our own position, and are answered honestly (rules 21–22);
- never places a barrier outside the signed quota or outside the offered targets — the kit engine
  is the physics authority and `to_wire` drops anything it did not offer, counted;
- never lets the language model choose a move (rule 25).

Play honestly and win on the board.

## 7. Alternatives considered and rejected

**Reuse `ValueSearchBrain` for both protocols.** Rejected on measurement, not taste: under the
kit's rules it is captured by our own `kit_chaser` in the large majority of games (§4's table in
[`STRATEGY.md`](STRATEGY.md)). Its matrix is built from `sdk/resolve.resolve_turn`, which resolves
a *simultaneous* turn — the wrong transition function for a sequential game, and no weight vector
fixes a wrong transition.

**Keep Regime B and improve the belief model.** Rejected: the opponent's exact cell is on the
wire. A better posterior over a known quantity is strictly worse than reading it, and the
measurement gap (5–6 step captures) was not a tuning gap.

**Learn the evaluation weights by self-play.** Not rejected — **not yet done**, and the honest
status is that §2.3's weights are a hand-set prior. `EvalWeights` is the seam for it. The measured
survival rates left no headroom worth spending the remaining time on.

## 8. Known limits — stated, not hidden

Two imprecisions are known and left in deliberately, because the remaining time did not allow
re-measuring a search change at n = 500 and an unmeasured change is not an improvement.

**Root tie-breaking is not exact under alpha-beta.** `kitsearch._root_ply` raises `alpha` as it
goes, so a root child that fails low can return a bound equal to `best_value` and join the tie
pool that `rng.choice` draws from. The error is one-sided — such a child's true value is at most
the best, never better — so the search can pick an equal-or-slightly-worse move among apparent
ties, and can never pick one it knows to be worse than the best. The fix is a full window at the
root (or principal-variation search); the cost is root-level pruning.

**The thief models the cop's remaining quota conservatively at the horizon.** Closed on the wire
(§5's `choose_action` now passes the *cop's* count whichever seat we are), so the played policy
and the measured policy agree. What remains is that neither side models the *opponent's* future
quota spend beyond the search horizon.

## 9. Compliance

| Rule | How |
|---|---|
| **1 — no invented numeric value** | Board, ceilings, quota and scent terms all arrive from `game_params.json` / `kit.json`; the evaluation weights and `MAX_DEPTH`/`CLOCK_EVERY` are engineering constants, declared as such here and in the modules |
| **2 — no shared runtime state** | Both brains are constructed per process and per sub-game; `graphcache` memoises **pure functions**, so the same inputs give the same answer whichever process asks |
| **9 — no true board state displayed** | Untouched: `strategy/display_belief.py` still owns what a view may publish |
| **25 — the LLM never chooses a move** | No `pursuit.services` import is reachable from `strategy/kit*.py` (`scripts/check_no_llm_in_strategy.sh`) |
| **52 — fresh state per sub-game** | `runtime_wiring.turn_factories` builds a new `BrainBridge`, and therefore a new searcher and stream, per sub-game |
| **Table 5 — ≤ 150 code lines** | Five modules rather than one; `scripts/check_line_limit.sh` clean |
