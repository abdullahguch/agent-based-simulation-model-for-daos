"""Metric calculations for the simulation."""

from __future__ import annotations
from typing import Iterable, Dict
import numpy as np


def gini(values: Iterable[float]) -> float:
    arr = np.array(list(values))
    if arr.size == 0 or np.all(arr == 0):
        return 0.0
    arr = np.sort(arr)
    n = arr.size
    cum = np.cumsum(arr)
    return (n + 1 - 2 * np.sum(cum) / cum[-1]) / n


def legitimacy(participation_rates: Iterable[float], success_rates: Iterable[float]) -> float:
    if not participation_rates or not success_rates:
        return 0.0
    return np.mean(participation_rates) * np.mean(success_rates)


def network_density(edge_count: int, node_count: int) -> float:
    if node_count < 2:
        return 0.0
    return (2 * edge_count) / (node_count * (node_count - 1))


def summarize_metrics(records: Dict[str, list]) -> Dict[str, float]:
    return {key: float(np.mean(values)) for key, values in records.items() if values}


__all__ = ["gini", "legitimacy", "network_density", "summarize_metrics"]
