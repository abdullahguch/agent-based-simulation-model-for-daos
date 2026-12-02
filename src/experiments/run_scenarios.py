"""Batch runner for predefined scenarios."""

from __future__ import annotations

from pathlib import Path
import json
import argparse

from ..config import DEFAULT_SCENARIOS
from ..model import BlockchainSociety
from ..data_loader import SimulationDataset


def run_all(data_root: Path, steps: int = 100) -> None:
    dataset = SimulationDataset(data_root)
    results = {}
    for name, scenario in DEFAULT_SCENARIOS.items():
        model = BlockchainSociety(scenario, dataset=dataset)
        for _ in range(steps):
            model.step()
        results[name] = model.data_log
    results_dir = data_root.parent / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    output = results_dir / "results.json"
    with output.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"Saved results to {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run blockchain simulation scenarios.")
    parser.add_argument(
        "--data-root",
        default=Path(__file__).resolve().parents[2] / "simulation-data",
        type=Path,
        help="Path to simulation data directory.",
    )
    parser.add_argument("--steps", type=int, default=50)
    args = parser.parse_args()
    run_all(args.data_root, steps=args.steps)


if __name__ == "__main__":
    main()
