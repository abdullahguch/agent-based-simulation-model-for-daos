"""Environmental processes such as treasury management and exogenous shocks."""

from dataclasses import dataclass

@dataclass
class Treasury:
    balance: float = 1_000_000.0
    replenishment_rate: float = 0.9

    def allocate(self, amount: float) -> float:
        granted = min(self.balance, amount)
        self.balance -= granted
        return granted

    def replenish(self) -> None:
        self.balance *= self.replenishment_rate


class MarketEnvironment:
    """Applies market/regulatory events to agents or treasury."""

    def __init__(self, volatility: float = 0.1):
        self.volatility = volatility

    def apply_shock(self, value: float) -> float:
        return max(0.0, value * (1 + self.volatility))


__all__ = ["Treasury", "MarketEnvironment"]
