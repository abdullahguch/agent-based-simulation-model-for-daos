"""Governance-specific utilities: delegation, proposals, lifecycle transitions."""

from dataclasses import dataclass, field
from typing import List, Dict

@dataclass
class Proposal:
    proposal_id: str
    creator_id: int
    proposal_type: str
    policy: str
    amount: float
    quality_score: float
    stage: str = "creation"
    supporters: List[int] = field(default_factory=list)
    opponents: List[int] = field(default_factory=list)
    discussion_participants: List[int] = field(default_factory=list)
    temperature_score: float = 0.0

    def advance_stage(self) -> None:
        order = ["creation", "discussion", "temperature_check", "formal_vote", "execution"]
        idx = order.index(self.stage)
        if idx < len(order) - 1:
            self.stage = order[idx + 1]


def compute_temperature(proposal: Proposal) -> float:
    total = len(proposal.supporters) + len(proposal.opponents)
    if total == 0:
        return 0.5
    return len(proposal.supporters) / total


def delegation_transfer(voters: Dict[int, float], delegations: Dict[int, int]) -> Dict[int, float]:
    """Aggregate delegated voting power to delegates."""
    aggregated = voters.copy()
    for delegator, delegate in delegations.items():
        power = aggregated.get(delegator, 0.0)
        aggregated[delegator] = 0.0
        aggregated[delegate] = aggregated.get(delegate, 0.0) + power
    return aggregated


__all__ = ["Proposal", "compute_temperature", "delegation_transfer"]
