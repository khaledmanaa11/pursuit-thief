"""The scalar half of the kit's book-model fixture: one cell, and the two probes.

`ordering_probe` is why `book_update` is written as `(1 - rho) * tau + delta` and not
as the algebraically identical `tau - rho * tau + delta`: the model rounds nothing and
each side RECOMPUTES the rival's field rather than receiving it, so a last-bit
difference is a real disagreement between two honest peers. The three pinned cases
below each differ in the last bit, and the test asserts BOTH orders reproduce their
own pinned value -- an implementation that quietly uses the other one fails here.

`closed_form_probe` is RECOMPUTED, never read back from the fixture's own booleans:
each probe sigma is re-expanded into a 5x5 Gaussian, quantized under its own rule, and
required to match the printed kernel AND to FAIL under the other rule. That is what
"the two windows are disjoint" actually claims, and it is the reason the kernel is a
transcribed table in source rather than a fitted curve.
"""

from __future__ import annotations

import json
import math
import pathlib

import pytest

from pursuit.kit.scent_book import book_update

VECTORS = pathlib.Path(__file__).parent / "vectors"
BOOK = json.loads((VECTORS / "scent_book_v3.json").read_text(encoding="utf-8"))
TRACES, PROBE = BOOK["scalar_traces"], BOOK["closed_form_probe"]
RHO, PEAK = BOOK["field_walk"]["rho"], BOOK["field_walk"]["center_intensity"]


def _quantized(sigma_squared: float, mode: str) -> list[list[float]]:
    rows = []
    for i in range(5):
        row = []
        for j in range(5):
            value = 0.9 * math.exp(-((i - 2) ** 2 + (j - 2) ** 2) / (2 * sigma_squared))
            row.append(round(value, 2) if mode == "round" else math.floor(value * 100) / 100)
        rows.append(row)
    return rows


@pytest.mark.parametrize("name", ["pure_decay", "clamp"])
def test_scalar_trace_matches_the_pinned_vector(name: str) -> None:
    case = TRACES[name]
    assert book_update(case["tau"], case["delta"], RHO, PEAK) == case["after"]


def test_the_upper_clamp_is_what_holds_the_saturated_cell_down() -> None:
    """Without it the printed `max(0, .)` alone leaves 1.43, outside the book's [0, 0.9]."""
    case = TRACES["clamp"]
    assert (1 - RHO) * case["tau"] + case["delta"] == case["raw"]
    assert case["raw"] > PEAK and book_update(case["tau"], case["delta"], RHO, PEAK) == PEAK


def test_chain_of_three_full_turns_from_an_empty_cell() -> None:
    tau = 0.0
    for index, step in enumerate(TRACES["chain"]["steps"], start=1):
        tau = book_update(tau, step["delta"], RHO, PEAK)
        assert tau == step["tau"], f"turn {index}"


def test_chain_forks_exactly_on_a_smaller_deposit() -> None:
    predecessor = TRACES["chain"]["steps"][1]["tau"]
    assert book_update(predecessor, 0.14, RHO, PEAK) == \
        TRACES["chain"]["fork_at_turn_3_with_delta_0_14"]


@pytest.mark.parametrize("case", BOOK["ordering_probe"]["cases"],
                         ids=lambda c: f"tau{c['tau']}-delta{c['delta']}")
def test_evaluation_order_is_the_pinned_one(case: dict) -> None:
    tau, delta = case["tau"], case["delta"]
    assert (1 - RHO) * tau + delta == case["pinned_order"]
    assert tau - RHO * tau + delta == case["alternative_order"]
    assert (case["pinned_order"] == case["alternative_order"]) is case["equal"]
    assert book_update(tau, delta, RHO, PEAK) == case["pinned_order"]


def test_at_least_one_probe_case_actually_differs() -> None:
    assert any(case["equal"] is False for case in BOOK["ordering_probe"]["cases"])


@pytest.mark.parametrize("mode", ["round", "trunc"])
def test_each_probe_sigma_reproduces_the_printed_kernel_under_its_own_rule(mode: str) -> None:
    assert _quantized(PROBE[mode]["sigma_squared"], mode) == BOOK["kernel"]
    assert PROBE[mode]["reproduces_printed_kernel"] is True


@pytest.mark.parametrize("mode,other", [("round", "trunc"), ("trunc", "round")])
def test_each_probe_sigma_fails_under_the_other_rule(mode: str, other: str) -> None:
    assert _quantized(PROBE[mode]["sigma_squared"], other) != BOOK["kernel"]


def test_the_two_sigma_windows_do_not_overlap() -> None:
    """Disjoint windows: two teams fitting a Gaussian in good faith get different fields."""
    windows = PROBE["windows"]
    assert windows["round"][1] < windows["trunc"][0]
