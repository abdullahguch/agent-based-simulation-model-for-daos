"""Configuration schemas and scenario definitions for the final simulation."""

from dataclasses import dataclass, field
from typing import Dict, Any


def _default_proposal() -> Dict[str, Any]:
    return {
        "signal_support_threshold": 0.4,
        "signal_participation_min": 0.2,
        "signal_participation_baseline": 0.35,
        "poll_approval_threshold": 0.5,
        "poll_quorum_threshold": 0.12,
        "poll_delegate_threshold": 0.6,
        "poll_participation_baseline": 0.7,
        "executive_support_threshold": 0.6,
        "executive_quorum_threshold": 0.4,
        "executive_delegate_threshold": 0.5,
    }


def _default_treasury() -> Dict[str, Any]:
    return {"balance": 1_000_000.0, "replenishment_rate": 0.9}


def _default_learning() -> Dict[str, Any]:
    return {
        "base_learning_rate": 0.05,
        "role_multipliers": {
            "holder": 1.0,      # Base rate
            "delegate": 0.7,    # Slower learning (more stable habitus)
            "core_unit": 0.5,   # Slowest (professional commitment)
        },
        "age_decay": 0.95,      # Learning rate decreases 5% per year
        "peer_influence_weight": 0.3,
    }


def _default_capital_conversion() -> Dict[str, Any]:
    return {
        "economic_to_social_rate": 0.05,
        "economic_to_social_efficiency": 0.8,
        "social_to_symbolic_rate": 0.03,
        "social_to_symbolic_efficiency": 0.9,
    }


def _default_participation() -> Dict[str, Any]:
    return {
        "enable_campaigning": False,
        "campaign_boost": 0.08,          # Calibrated boost when campaigning active
        "contentious_threshold": 0.3,    # Proposals with <30% or >70% support are contentious
        "contentious_boost": 0.00,       # Disabled by default to avoid participation inflation
        # Optional adaptive delegation behavior (off by default for backward compatibility).
        "enable_adaptive_delegation": False,
        "delegation_review_interval": 1,             # Review every N executive stages
        "delegation_dissatisfaction_threshold": 0.35,
        "delegation_switch_probability": 0.25,       # Base chance once threshold is exceeded
        "delegation_min_quality_improvement": 0.05,  # Require a clearly better delegate
    }


@dataclass
class ScenarioConfig:
    name: str
    description: str
    agent_count: int = 200
    seed: int = 42
    governance_type: str = "token_weighted"  # Options: "token_weighted", "quadratic", "reputation"
    capital_distribution: Dict[str, Any] = field(default_factory=dict)
    habitus: Dict[str, Any] = field(default_factory=dict)
    proposal: Dict[str, Any] = field(default_factory=_default_proposal)
    treasury: Dict[str, Any] = field(default_factory=_default_treasury)
    learning: Dict[str, Any] = field(default_factory=_default_learning)
    capital_conversion: Dict[str, Any] = field(default_factory=_default_capital_conversion)
    participation: Dict[str, Any] = field(default_factory=_default_participation)
    reputation_weights: Dict[str, float] | None = None
    # If True, override dataset token balances using capital_distribution.economic.
    # Keep False for realworld-calibrated replay to preserve empirical initialization.
    apply_capital_distribution: bool = False
    # Soft delegation cap: no single delegate may hold more than this fraction of total
    # delegated power. None = no cap (default, preserves backward compatibility).
    delegation_cap_fraction: float = None

DEFAULT_SCENARIOS = {
    "makerdao_simulation": ScenarioConfig(
        name="makerdao_simulation",
        description="Simulation calibrated with MakerDAO realworld-hybrid data - Token-weighted voting",
        governance_type="token_weighted",
        capital_distribution={"economic": {"type": "pareto", "alpha": 1.5, "scale": 0.1}},
        habitus={"cooperative_mean": 0.5, "variance": 0.1},
    ),
    "quadratic_voting": ScenarioConfig(
        name="quadratic_voting",
        description="Quadratic voting to test H3: reduces large holder influence",
        governance_type="quadratic",
        capital_distribution={"economic": {"type": "pareto", "alpha": 1.5, "scale": 0.1}},
        habitus={"cooperative_mean": 0.5, "variance": 0.1},
    ),
    "reputation_based": ScenarioConfig(
        name="reputation_based",
        description="Reputation-based voting to test H3: symbolic capital determines power",
        governance_type="reputation",
        capital_distribution={"economic": {"type": "pareto", "alpha": 1.5, "scale": 0.1}},
        habitus={"cooperative_mean": 0.5, "variance": 0.1},
    ),
    "with_campaigning": ScenarioConfig(
        name="with_campaigning",
        description="Token-weighted with delegate campaigning to boost participation",
        governance_type="token_weighted",
        capital_distribution={"economic": {"type": "pareto", "alpha": 1.5, "scale": 0.1}},
        habitus={"cooperative_mean": 0.5, "variance": 0.1},
        participation={
            "enable_campaigning": True,
            "campaign_boost": 0.08,
            "contentious_threshold": 0.3,
            "contentious_boost": 0.05,
            "enable_adaptive_delegation": False,
            "delegation_review_interval": 1,
            "delegation_dissatisfaction_threshold": 0.35,
            "delegation_switch_probability": 0.25,
            "delegation_min_quality_improvement": 0.05,
        },
    ),
    "heterogeneous_learning": ScenarioConfig(
        name="heterogeneous_learning",
        description="Token-weighted with role-dependent and age-dependent learning rates",
        governance_type="token_weighted",
        capital_distribution={"economic": {"type": "pareto", "alpha": 1.5, "scale": 0.1}},
        habitus={"cooperative_mean": 0.5, "variance": 0.1},
        learning={"base_learning_rate": 0.05, "role_multipliers": {"holder": 1.0, "delegate": 0.7, "core_unit": 0.5}, "age_decay": 0.95, "peer_influence_weight": 0.3},
    ),
    "adaptive_delegation": ScenarioConfig(
        name="adaptive_delegation",
        description="Token-weighted with adaptive delegation switching by holders",
        governance_type="token_weighted",
        capital_distribution={"economic": {"type": "pareto", "alpha": 1.5, "scale": 0.1}},
        habitus={"cooperative_mean": 0.5, "variance": 0.1},
        participation={
            "enable_campaigning": False,
            "campaign_boost": 0.15,
            "contentious_threshold": 0.3,
            "contentious_boost": 0.20,
            "enable_adaptive_delegation": True,
            "delegation_review_interval": 1,
            "delegation_dissatisfaction_threshold": 0.35,
            "delegation_switch_probability": 0.25,
            "delegation_min_quality_improvement": 0.05,
        },
    ),
    "delegation_capped": ScenarioConfig(
        name="delegation_capped",
        description=(
            "Token-weighted with a 10% soft delegation cap: no single delegate may "
            "accumulate more than 10% of total delegated voting power. Excess is "
            "redistributed proportionally to under-cap delegates. Tests Principle 4."
        ),
        governance_type="token_weighted",
        capital_distribution={"economic": {"type": "pareto", "alpha": 1.5, "scale": 0.1}},
        habitus={"cooperative_mean": 0.5, "variance": 0.1},
        delegation_cap_fraction=0.10,
    ),
}


__all__ = ["ScenarioConfig", "DEFAULT_SCENARIOS"]
