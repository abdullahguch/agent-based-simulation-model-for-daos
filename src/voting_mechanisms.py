"""Alternative voting mechanisms for testing H3: inclusive affordances mitigate concentration."""

from typing import Dict
import math


def compute_token_weighted_power(economic_capital: float) -> float:
    """Standard token-weighted voting: 1 token = 1 vote."""
    return economic_capital


def compute_quadratic_voting_power(economic_capital: float, cost_parameter: float = 1.0) -> float:
    """
    Quadratic voting: voting power = sqrt(tokens).
    
    This reduces the influence of large token holders by requiring
    exponentially more tokens for linear increases in voting power.
    
    Args:
        economic_capital: Agent's token holdings
        cost_parameter: Scaling factor (default 1.0)
    
    Returns:
        Voting power under quadratic voting
    
    Reference: Lalley & Weyl (2018)
    """
    if economic_capital <= 0:
        return 0.0
    return math.sqrt(economic_capital * cost_parameter)


def compute_reputation_voting_power(
    symbolic_capital: float,
    cultural_capital: float,
    social_capital: float,
    economic_capital: float,
    weights: Dict[str, float] = None
) -> float:
    """
    Reputation-based voting: voting power based on multiple capital forms.
    
    This mechanism weights symbolic (reputation), cultural (expertise),
    social (connections), and economic (tokens) capital to create a more
    balanced power distribution that doesn't solely favor wealth.
    
    Args:
        symbolic_capital: Reputation score (0-1)
        cultural_capital: Expertise score (0-1)
        social_capital: Network strength (0-1+)
        economic_capital: Token holdings (normalized)
        weights: Relative weights for each capital form
    
    Returns:
        Voting power under reputation-based voting
    """
    if weights is None:
        # Default weights favor non-economic capitals
        weights = {
            "symbolic": 0.4,    # Reputation most important
            "cultural": 0.3,    # Expertise second
            "social": 0.2,      # Network effects
            "economic": 0.1,    # Tokens least important
        }
    
    # Normalize economic capital to 0-1 scale (assuming max around 100)
    normalized_economic = min(economic_capital / 100.0, 1.0)
    
    # Weighted combination
    voting_power = (
        weights["symbolic"] * symbolic_capital +
        weights["cultural"] * cultural_capital +
        weights["social"] * min(social_capital, 1.0) +  # Cap social at 1.0
        weights["economic"] * normalized_economic
    )
    
    return max(0.0, voting_power)


def apply_delegation_cap(
    weights: Dict[int, float],
    cap_fraction: float,
    delegate_ids: set,
) -> Dict[int, float]:
    """
    Redistribute excess delegate power so no single delegate holds more than
    cap_fraction of total delegated power.

    The effective cap is max(cap_fraction, 1/n_delegates) to guarantee
    feasibility regardless of pool size; for pools large enough that
    1/n < cap_fraction (e.g. 368 delegates with 10% cap) the requested
    cap_fraction applies exactly.

    Redistribution is proportional to existing weight among under-cap
    delegates.  Convergence is guaranteed because each pass either
    terminates (no excess) or strictly reduces the number of over-cap
    delegates.  Power is conserved throughout.

    Args:
        weights:      agent_id -> voting weight (modified in place)
        cap_fraction: maximum fraction any delegate may hold (e.g. 0.10)
        delegate_ids: set of agent IDs that are delegates

    Returns:
        The modified weights dict.
    """
    if cap_fraction is None or cap_fraction <= 0:
        return weights

    active = {aid: weights[aid] for aid in delegate_ids if aid in weights and weights[aid] > 0}
    if not active:
        return weights

    n = len(active)
    # Ensure the cap is geometrically achievable for this pool size
    effective_cap_frac = max(cap_fraction, 1.0 / n)

    for _ in range(20):  # safety limit; converges in ≤3 passes in practice
        total = sum(active.values())
        if total <= 0:
            break
        cap_abs = effective_cap_frac * total
        excess = sum(max(0.0, w - cap_abs) for w in active.values())
        if excess < 1e-9:
            break

        # Clamp over-cap delegates
        active = {aid: min(w, cap_abs) for aid, w in active.items()}

        # Distribute excess proportionally to under-cap delegates
        below = {aid: w for aid, w in active.items() if w < cap_abs - 1e-9}
        if not below:
            # All delegates exactly at cap — distribute equally (power conserved)
            per = excess / n
            active = {aid: w + per for aid, w in active.items()}
            break
        below_total = sum(below.values())
        for aid in below:
            active[aid] += excess * (below[aid] / below_total)

    weights.update(active)
    return weights


def compute_voting_weights(
    agents: Dict[int, any],  # Dict of agent_id -> agent
    governance_type: str,
    delegations: Dict[int, int] = None,
    reputation_weights: Dict[str, float] = None,
    delegation_cap_fraction: float = None,
    delegate_ids: set = None,
) -> Dict[int, float]:
    """
    Compute voting weights for all agents based on governance mechanism.

    Args:
        agents: Dictionary of agent_id -> agent objects
        governance_type: "token_weighted", "quadratic", or "reputation"
        delegations: Optional delegation mapping (delegator -> delegate)
        delegation_cap_fraction: If set, no delegate may hold more than this
            fraction of total delegated power (e.g. 0.10 = 10% cap).
        delegate_ids: Set of agent IDs that are formal delegates; required when
            delegation_cap_fraction is not None.

    Returns:
        Dictionary of agent_id -> voting_weight
    """
    weights = {}

    for agent_id, agent in agents.items():
        state = agent.state

        if governance_type == "token_weighted":
            weights[agent_id] = compute_token_weighted_power(state.economic_capital)

        elif governance_type == "quadratic":
            weights[agent_id] = compute_quadratic_voting_power(state.economic_capital)

        elif governance_type == "reputation":
            weights[agent_id] = compute_reputation_voting_power(
                symbolic_capital=state.symbolic_capital,
                cultural_capital=state.cultural_capital,
                social_capital=state.social_capital,
                economic_capital=state.economic_capital,
                weights=reputation_weights,
            )

        else:
            raise ValueError(f"Unknown governance type: {governance_type}")

    # Apply delegations if provided
    if delegations:
        for delegator, delegate in delegations.items():
            if delegator in weights and delegate in weights:
                delegated_power = weights[delegator]
                weights[delegator] = 0.0  # Delegator loses their power
                weights[delegate] += delegated_power  # Delegate gains it

    # Apply soft delegation cap if requested
    if delegation_cap_fraction is not None and delegate_ids:
        apply_delegation_cap(weights, delegation_cap_fraction, delegate_ids)

    return weights


def analyze_power_distribution(weights: Dict[int, float]) -> Dict[str, float]:
    """
    Analyze the distribution of voting power.
    
    Returns metrics like:
    - Gini coefficient of voting power
    - Top 10% power concentration
    - Median voting power
    - etc.
    """
    from .metrics import gini
    
    values = list(weights.values())
    if not values:
        return {"gini": 0.0, "top10_share": 0.0, "median": 0.0}
    
    sorted_values = sorted(values, reverse=True)
    total = sum(values)
    
    # Top 10% concentration
    top10_count = max(1, len(values) // 10)
    top10_sum = sum(sorted_values[:top10_count])
    top10_share = (top10_sum / total) if total > 0 else 0.0
    
    # Median
    mid = len(sorted_values) // 2
    median = sorted_values[mid] if sorted_values else 0.0
    
    return {
        "gini": gini(values),
        "top10_share": top10_share,
        "median": median,
        "mean": total / len(values) if values else 0.0,
    }


__all__ = [
    "compute_token_weighted_power",
    "compute_quadratic_voting_power",
    "compute_reputation_voting_power",
    "apply_delegation_cap",
    "compute_voting_weights",
    "analyze_power_distribution",
]

