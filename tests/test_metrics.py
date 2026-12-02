"""Basic unit tests for metric helpers."""

import math
import sys
from pathlib import Path

# Add simulation-model root to import path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import metrics


def test_gini_uniform():
    assert math.isclose(metrics.gini([1, 1, 1, 1]), 0.0)


def test_gini_extreme():
    value = metrics.gini([0, 0, 0, 10])
    assert value > 0.9
