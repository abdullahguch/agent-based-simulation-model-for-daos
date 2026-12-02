"""Agent definitions capturing capital, habitus, and behaviors."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class AgentState:
    agent_id: int
    economic_capital: float
    cultural_capital: float
    social_capital: float
    symbolic_capital: float
    cooperative_probability: float
    delegation_target: int | None = None
    delegators: List[int] = field(default_factory=list)
    role: str = "holder"  # "holder", "delegate", or "core_unit"
    age: int = 0  # Steps since agent joined (for age-dependent learning)


class CapitalDynamics:
    """Utilities for updating and converting capital forms."""

    @staticmethod
    def convert_economic_to_social(state: AgentState, ratio: float = 0.05, efficiency: float = 0.8) -> None:
        delta = min(state.economic_capital * ratio, 0.05)
        state.economic_capital = max(0.0, state.economic_capital - delta)
        state.social_capital += delta * efficiency

    @staticmethod
    def convert_social_to_symbolic(state: AgentState, ratio: float = 0.03, efficiency: float = 0.9) -> None:
        delta = min(state.social_capital * ratio, 0.05)
        state.social_capital = max(0.0, state.social_capital - delta)
        state.symbolic_capital += delta * efficiency


def update_habitus(state: AgentState, reward: float, peer_mean: float, learn_rate: float = 0.05, peer_weight: float = 0.3) -> None:
    """
    Update agent habitus using social learning with peer influence.
    
    Args:
        state: Agent state to update
        reward: Reward signal from governance outcomes (-1 to 1)
        peer_mean: Average cooperation in community (0 to 1)
        learn_rate: Base learning rate (adjusted by role/age in model)
        peer_weight: How much peer influence vs reward (0 to 1)
    """
    # Combine reward-based learning with peer conformity
    reward_signal = learn_rate * reward
    peer_signal = learn_rate * peer_weight * (peer_mean - state.cooperative_probability)
    
    state.cooperative_probability = max(
        0.0,
        min(1.0, state.cooperative_probability + reward_signal + peer_signal),
    )


class BlockchainAgent:
    """Agent encapsulating behavior for simulation runs."""

    def __init__(self, model, state: AgentState):
        self.model = model
        self.unique_id = state.agent_id
        self.state = state

    def step(self) -> None:
        # Capital conversion with configurable rates
        conv_config = self.model.config.capital_conversion
        CapitalDynamics.convert_economic_to_social(
            self.state,
            ratio=conv_config.get("economic_to_social_rate", 0.05),
            efficiency=conv_config.get("economic_to_social_efficiency", 0.8)
        )
        CapitalDynamics.convert_social_to_symbolic(
            self.state,
            ratio=conv_config.get("social_to_symbolic_rate", 0.03),
            efficiency=conv_config.get("social_to_symbolic_efficiency", 0.9)
        )
        
        # Habitus learning with role-dependent and age-dependent rates
        reward = self.model.behavior_signal
        peer_mean = self.model.average_cooperation
        learn_config = self.model.config.learning
        
        # Base learning rate
        base_rate = learn_config.get("base_learning_rate", 0.05)
        
        # Role multiplier (delegates and core units learn slower - more stable habitus)
        role_multipliers = learn_config.get("role_multipliers", {"holder": 1.0, "delegate": 0.7, "core_unit": 0.5})
        role_multiplier = role_multipliers.get(self.state.role, 1.0)
        
        # Age decay (habitus becomes more stable over time)
        age_decay = learn_config.get("age_decay", 0.95)
        age_multiplier = age_decay ** (self.state.age / 12)  # Decay per year (12 steps)
        
        # Combined learning rate
        effective_rate = base_rate * role_multiplier * age_multiplier
        
        # Peer influence weight
        peer_weight = learn_config.get("peer_influence_weight", 0.3)
        
        update_habitus(self.state, reward, peer_mean, learn_rate=effective_rate, peer_weight=peer_weight)
        
        # Increment age
        self.state.age += 1


__all__ = [
    "AgentState",
    "CapitalDynamics",
    "BlockchainAgent",
    "update_habitus",
]
