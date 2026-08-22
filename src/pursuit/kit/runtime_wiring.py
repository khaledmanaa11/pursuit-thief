"""Who this process says it is, and how it builds a brain for one sub-game.

Split from `runtime.py` at the Segal Table 5 150-code-line ceiling. Two jobs, both of which
reach OUT of the kit package into the configuration and strategy layers this project already
has -- which is the whole point of the bridge: kit mode plays the SAME brain, belief map,
scent field and language pipeline a v1.00 game plays, wearing the reference wire's clothes.

THE IDENTITY BLOCK IS ASSEMBLED FROM CONFIGURED VALUES OR IT IS ABSENT. `identity.repos` are
rule 49's two own-team repository links, read from `league.json`; an unfilled slot travels as
that file's own stated-absence marker, never as a plausible-looking github.com literal. The
declared model name is `language_wiring.declared_llm_name`, which answers what this process can
ACTUALLY do this game rather than what `language.json` aspires to -- a keyless run declares the
template fallback, because rule 38 is about what happened, not what was configured.

EVERY SUB-GAME GETS ITS OWN BRAIN, ITS OWN HINT BRIDGE AND ITS OWN RANDOM STREAM. Rule 52 says
new engine, new trail, new nonce stream per sub-game, and a belief map carried from the last
sub-game would be a posterior about a board that no longer exists. The streams are seeded from
`belief.json`'s seed and the sub-game number as TEXT, so a replay reproduces without any
arithmetic offset that a second caller could accidentally collide with.
"""

from __future__ import annotations

import random
from pathlib import Path

from pursuit.kit.brain_bridge import BrainBridge
from pursuit.kit.config import KitConfig
from pursuit.kit.hint_bridge import HintBridge
from pursuit.kit.negotiate import build_identity
from pursuit.kit.outcome import Role
from pursuit.network.language_wiring import declared_llm_name
from pursuit.shared.league_config import load_league_config
from pursuit.shared.reporting_config import load_reporting_config

__all__ = ["declared_servers", "greeting_identity", "llm_model_name", "load_league",
           "own_repos", "turn_factories"]

LEAGUE_FILE = "league.json"
REPORTING_FILE = "reporting.json"

#: `league.json`'s own slot names for the two rule-49 links we own, mapped to the kit's
#: `identity.repos` keys. Structural names, and the one place the mapping is stated.
REPO_SLOT_FOR = {"cop": "own_cop", "thief": "own_thief"}


def llm_model_name(agent_cfg) -> str:
    """What this process can actually do this game, for the greeting and the step-0 record."""
    return declared_llm_name(agent_cfg.language.model)


def load_league(config_dir: Path | str):
    """`league.json` read in the mode `reporting.json` declares.

    The mode is the whole gate: a live-mode config with an unfilled rule-49 slot refuses HERE
    rather than putting a hole on the wire, and a dry run is allowed to say "not yet".
    """
    directory = Path(config_dir)
    mode = load_reporting_config(directory / REPORTING_FILE).mode
    return load_league_config(directory / LEAGUE_FILE, mode=mode)


def own_repos(league) -> dict:
    """Rule 49's two own-team repository links, in the kit's `{cop, thief}` spelling.

    An unfilled slot travels as `league.json`'s own stated-absence marker rather than as a
    plausible-looking URL: `build_identity` requires both slots to be PRESENT, and the honest
    way to satisfy that with nothing to say is to say nothing, at length.
    """
    urls = league.declaration_repo_urls()
    return {slot: urls[named] for slot, named in REPO_SLOT_FOR.items()}


def declared_servers(league) -> dict:
    """The MCP addresses we actually have. An unfilled slot is OMITTED, not narrated.

    The repos block cannot drop a slot -- rule 49 counts four links and `build_identity`
    refuses a missing one -- but `mcp_servers` is a free map the kit sends empty, so an
    absent address is best said by absence instead of a paragraph inside every greeting.
    """
    return {slot: url for slot, url in league.mcp_server_addresses.items() if url}


def greeting_identity(config_dir: Path | str, cfg: KitConfig, *, group_id: str,
                      llm_model: str) -> dict:
    """The `identity` block every greeting of this series carries."""
    league = load_league(config_dir)
    return build_identity(
        group_id=group_id, group_name=cfg.group_name, llm_model=llm_model,
        repos=own_repos(league), mcp_servers=declared_servers(league),
        members=list(cfg.members))


def _stream(seed: object, n: int, purpose: str) -> random.Random:
    """One reproducible stream per (sub-game, purpose), seeded as text rather than by offset."""
    return random.Random(f"{seed}:{n}:{purpose}")


def turn_factories(agent_cfg, cfg: KitConfig):
    """`(brain_factory, hint_factory)` -- one fresh pair of bridges per sub-game.

    `brain_factory(role, n)` builds the strategy side and `hint_factory(brain, n)` the language
    side from the runtime the brain already holds, so both halves of one sub-game share ONE
    gatekeeper and one token counter -- which is what makes the reported usage real.
    """
    seed = agent_cfg.belief.belief.seed

    def brain_factory(role: Role | str, n: int) -> BrainBridge:
        return BrainBridge(agent_cfg, Role(role).value, cfg.terms.board_size,
                           _stream(seed, n, "brain"))

    def hint_factory(brain: BrainBridge, n: int) -> HintBridge:
        return HintBridge(brain.language, agent_cfg.net, _stream(seed, n, "hint"),
                          cfg.terms.hint_max_words)

    return brain_factory, hint_factory
