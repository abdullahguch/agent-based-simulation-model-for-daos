"""Simple random activation scheduler to avoid direct Mesa dependency."""

from __future__ import annotations

import random
from typing import List


class RandomActivation:
    def __init__(self, model):
        self.model = model
        self._agents: List = []
        self.steps: int = 0

    def add(self, agent) -> None:
        self._agents.append(agent)

    @property
    def agents(self) -> List:
        return list(self._agents)

    def step(self) -> None:
        random.shuffle(self._agents)
        for agent in list(self._agents):
            agent.step()
        self.steps += 1

