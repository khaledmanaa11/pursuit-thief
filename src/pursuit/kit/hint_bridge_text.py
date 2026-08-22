"""Making one composed sentence legal on the kit's hint channel.

Split out of `hint_bridge.py` at the Segal Table 5 150-code-line ceiling.
The division is deliberate rather than arithmetic: everything here is a
STRING function -- no runtime, no provider, no `await` -- so the two rules
the kit's channel adds can be tested against literal text, with no fake
language object anywhere in sight.

THE TWO RULES, AND WHY NEITHER IS ALREADY ENFORCED UPSTREAM.

1. **The word cap is the SIGNED one.** `compose_outgoing` enforces
   `language.json`'s own `hint_word_limit`; the kit's `terms.hint_max_words`
   is a separately negotiated number and is the one an opponent scores us
   against. The text is therefore re-cut here with
   `services/llm/wordcount.truncate` -- the same counter the validator and
   the retry already share, never a second word rule.
2. **No digits survive (rule 27).** `shared/hint_guard.assert_no_coordinates`
   catches a coordinate PAIR, which is what our own protocol needs; on a 7x7
   board a lone "3" still names a row. Any whitespace token carrying a digit
   is therefore stripped before the text leaves, and the shared guard runs
   afterwards as the belt.

`legalise` never returns nothing. A turn always carries a hint (LANG-01), so
a sentence that cannot be made legal is replaced by the template bank, which
is coordinate-free by construction -- exactly `bluff.compose` step 4.
"""

from __future__ import annotations

import logging

from pursuit.services.llm.wordcount import truncate
from pursuit.shared.deception_types import DeceptionPlan
from pursuit.shared.hint_guard import assert_no_coordinates

_log = logging.getLogger(__name__)


def strip_digits(text: str) -> str:
    """`text` with every digit-bearing whitespace token removed (rule 27).

    Whitespace tokens, because `wordcount.count` counts the same way:
    dropping a token can only lower the word count, never raise it, so
    stripping can never push a legal hint back over the cap. Never raises --
    an all-digit sentence legitimately reduces to the empty string, and
    `legalise` is what decides what to do about that.
    """
    kept = [word for word in text.split() if not any(char.isdigit() for char in word)]
    return " ".join(kept)


def legalise(text: str, plan: DeceptionPlan, context, *, hint_max_words: int) -> str:
    """`text` stripped of digits and cut to `hint_max_words`, or a banked hint.

    `context` is the `BluffContext` whose `hint_bank`/`arena` supply the
    fallback, and `plan` selects which banked line fits the claim already
    decided -- the bank is asked for the SAME claim, so falling back changes
    the wording and never the intent (rule 25 / LANG-03).

    Raises
    ------
    ValueError
        If `hint_max_words` is not a positive int. The cap is a signed term;
        there is no sane default to quietly substitute for it.
    """
    whole = isinstance(hint_max_words, int) and not isinstance(hint_max_words, bool)
    if not whole or hint_max_words <= 0:
        raise ValueError(
            f"legalise: hint_max_words must be a positive int, got {hint_max_words!r}"
        )
    clean = truncate(strip_digits(text), hint_max_words)
    if clean.strip() != text.strip():
        _log.warning("HintBridge: rewrote an outgoing hint for rule 27 / the word cap")
    try:
        assert_no_coordinates(clean)
    except ValueError:
        clean = ""
    if clean.strip():
        return clean
    banked = context.hint_bank.select(plan, arena=context.arena)
    return truncate(strip_digits(banked), hint_max_words)
