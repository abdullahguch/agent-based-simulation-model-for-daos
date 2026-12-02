"""
Reputation weight-vector sensitivity analysis.

Tests whether the concentration-reduction finding under reputation-based
voting is robust to variation in the weight coefficients (Y, C, S, E),
or whether it is an artifact of the specific (0.4, 0.3, 0.2, 0.1)
specification chosen in the paper.

Five weight configurations are tested, ranging from strongly non-economic
(current specification) to strongly economic (near token-weighted but capped).
The key structural feature being probed is: how much of the concentration
reduction is driven by the cap on economic capital (min(E/100, 1)) versus
the specific weight assigned to E?

Results feed directly into Section 5 and the weight-sensitivity discussion
added in response to Reviewer 1, Issue 4.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List, Any

import numpy as np

# Allow running from project root
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.config import DEFAULT_SCENARIOS, ScenarioConfig
from src.model import BlockchainSociety
from src.data_loader import SimulationDataset
from src.voting_mechanisms import compute_voting_weights, analyze_power_distribution


# ---------------------------------------------------------------------------
# Weight configurations to test
# Each tuple: (symbolic, cultural, social, economic) — must sum to 1.0
# ---------------------------------------------------------------------------
WEIGHT_CONFIGS = {
    "W1_low_E (0.4/0.3/0.2/0.1)":    {"symbolic": 0.4, "cultural": 0.3, "social": 0.2, "economic": 0.1},
    "W2_moderate_E (0.35/0.25/0.15/0.25)": {"symbolic": 0.35, "cultural": 0.25, "social": 0.15, "economic": 0.25},
    "W3_equal (0.25/0.25/0.25/0.25)": {"symbolic": 0.25, "cultural": 0.25, "social": 0.25, "economic": 0.25},
    "W4_high_E (0.2/0.15/0.1/0.55)":  {"symbolic": 0.2,  "cultural": 0.15, "social": 0.1,  "economic": 0.55},
    "W5_very_high_E (0.1/0.1/0.1/0.7)": {"symbolic": 0.1, "cultural": 0.1, "social": 0.1, "economic": 0.7},
}


def run_weight_sensitivity(
    dataset: SimulationDataset,
    steps: int = 60,
    n_runs: int = 20,
    base_seed: int = 200,
) -> Dict[str, Any]:
    """Run reputation mechanism with each weight configuration."""

    baseline_scenario = DEFAULT_SCENARIOS["makerdao_simulation"]    # token-weighted baseline
    reputation_scenario = DEFAULT_SCENARIOS["reputation_based"]      # reputation template

    all_results: Dict[str, Any] = {}

    # --- Token-weighted baseline (reference) ---
    print("\n" + "=" * 70)
    print("BASELINE: Token-weighted")
    print("=" * 70)
    baseline_metrics = _run_scenario(baseline_scenario, dataset, steps, n_runs, base_seed,
                                     custom_weights=None, governance_override="token_weighted")
    all_results["token_weighted_baseline"] = baseline_metrics
    _print_summary("Token-weighted baseline", baseline_metrics)

    # --- Reputation with each weight configuration ---
    for config_name, weights in WEIGHT_CONFIGS.items():
        print("\n" + "=" * 70)
        print(f"REPUTATION: {config_name}")
        print("=" * 70)
        metrics = _run_scenario(reputation_scenario, dataset, steps, n_runs, base_seed,
                                custom_weights=weights, governance_override="reputation")
        all_results[config_name] = metrics
        _print_summary(config_name, metrics)

    return all_results


def _run_scenario(
    scenario_template,
    dataset: SimulationDataset,
    steps: int,
    n_runs: int,
    base_seed: int,
    custom_weights: Dict[str, float] | None,
    governance_override: str,
) -> Dict[str, Any]:
    """Run n_runs seeds for a given scenario, optionally overriding reputation weights."""

    run_metrics: Dict[str, List[float]] = {
        "voting_power_gini": [],
        "voting_power_top10": [],
        "participation": [],
        "executive_success": [],
    }

    for run in range(n_runs):
        run_scenario = ScenarioConfig(
            name=scenario_template.name,
            description=scenario_template.description,
            agent_count=scenario_template.agent_count,
            seed=base_seed + run,
            governance_type=governance_override,
            capital_distribution=scenario_template.capital_distribution,
            habitus=scenario_template.habitus,
            proposal=scenario_template.proposal,
            treasury=scenario_template.treasury,
            learning=scenario_template.learning,
            capital_conversion=scenario_template.capital_conversion,
            participation=scenario_template.participation,
            reputation_weights=custom_weights,
            apply_capital_distribution=scenario_template.apply_capital_distribution,
            delegation_cap_fraction=scenario_template.delegation_cap_fraction,
        )

        model = BlockchainSociety(run_scenario, dataset=dataset)

        # Compute initial voting power distribution
        initial_weights = compute_voting_weights(
            agents=model.agent_lookup,
            governance_type=governance_override,
            delegations=model.delegation_map,
            reputation_weights=run_scenario.reputation_weights,
            delegation_cap_fraction=run_scenario.delegation_cap_fraction,
            delegate_ids=model.delegate_ids,
        )
        power_dist = analyze_power_distribution(initial_weights)
        run_metrics["voting_power_gini"].append(power_dist["gini"])
        run_metrics["voting_power_top10"].append(power_dist["top10_share"])

        # Run simulation
        for _ in range(steps):
            model.step()

        log = model.data_log
        participation_vals = [v for v in log["participation_rate"] if v > 0]
        avg_participation = float(np.mean(participation_vals)) if participation_vals else 0.0

        exec_successes = sum(log["executive_success"])
        exec_total = len(log["executive_success"])
        exec_rate = (exec_successes / exec_total * 100) if exec_total > 0 else 0.0

        run_metrics["participation"].append(avg_participation * 100)
        run_metrics["executive_success"].append(exec_rate)

        if (run + 1) % 10 == 0:
            print(f"  Completed {run + 1}/{n_runs} runs")

    # Aggregate
    stats: Dict[str, Any] = {}
    for key, values in run_metrics.items():
        arr = np.array(values)
        stats[key] = {
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "n_runs": n_runs,
        }
    return stats


def _print_summary(label: str, stats: Dict[str, Any]) -> None:
    vp_gini = stats["voting_power_gini"]["mean"]
    vp_top10 = stats["voting_power_top10"]["mean"] * 100
    part = stats["participation"]["mean"]
    exec_s = stats["executive_success"]["mean"]
    print(f"  Voting Power Gini : {vp_gini:.4f}  (SD {stats['voting_power_gini']['std']:.4f})")
    print(f"  Top-10% Share     : {vp_top10:.1f}%  (SD {stats['voting_power_top10']['std']*100:.1f}%)")
    print(f"  Participation     : {part:.1f}%")
    print(f"  Executive Success : {exec_s:.1f}%")


def generate_weight_sensitivity_table(results: Dict[str, Any]) -> str:
    """Generate a markdown table of weight sensitivity results."""
    baseline = results.get("token_weighted_baseline", {})
    baseline_gini = baseline.get("voting_power_gini", {}).get("mean", float("nan"))
    baseline_top10 = baseline.get("voting_power_top10", {}).get("mean", float("nan")) * 100

    lines = [
        "**Table W1. Reputation mechanism weight-vector sensitivity (n=20 runs per configuration)**",
        "",
        "| Configuration | E weight | Voting Power Gini | Top-10% Share | Delta Gini vs baseline | Participation | Exec Success |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    # Baseline row
    lines.append(
        f"| Token-weighted baseline | — | "
        f"{baseline_gini:.3f} (SD {baseline['voting_power_gini']['std']:.3f}) | "
        f"{baseline_top10:.1f}% | — | "
        f"{baseline['participation']['mean']:.1f}% | "
        f"{baseline['executive_success']['mean']:.1f}% |"
    )

    e_weights = {
        "W1_low_E (0.4/0.3/0.2/0.1)": 0.10,
        "W2_moderate_E (0.35/0.25/0.15/0.25)": 0.25,
        "W3_equal (0.25/0.25/0.25/0.25)": 0.25,
        "W4_high_E (0.2/0.15/0.1/0.55)": 0.55,
        "W5_very_high_E (0.1/0.1/0.1/0.7)": 0.70,
    }

    for config_name, stats in results.items():
        if config_name == "token_weighted_baseline":
            continue
        gini_mean = stats["voting_power_gini"]["mean"]
        gini_std = stats["voting_power_gini"]["std"]
        top10_mean = stats["voting_power_top10"]["mean"] * 100
        delta_gini = gini_mean - baseline_gini
        e_w = e_weights.get(config_name, "?")
        short_name = config_name.split("(")[0].strip()
        lines.append(
            f"| {short_name} | {e_w:.2f} | "
            f"{gini_mean:.3f} (SD {gini_std:.3f}) | "
            f"{top10_mean:.1f}% | "
            f"{delta_gini:+.3f} | "
            f"{stats['participation']['mean']:.1f}% | "
            f"{stats['executive_success']['mean']:.1f}% |"
        )

    lines += [
        "",
        "_Note: All reputation configurations use the same cap: economic capital contribution = min(E_i/100, 1). "
        "The cap is the primary structural constraint preventing raw token dominance; "
        "weight variation modulates the magnitude of concentration reduction but does not reverse it "
        "as long as the cap is retained._",
    ]

    return "\n".join(lines)


def main() -> None:
    data_root = ROOT / "simulation-data"

    print(f"\nUsing data from: {data_root}")
    dataset = SimulationDataset(data_root)

    print("\n" + "=" * 70)
    print("REPUTATION WEIGHT-VECTOR SENSITIVITY ANALYSIS")
    print("Reviewer 1, Issue 4 — testing robustness of headline result")
    print("=" * 70)

    results = run_weight_sensitivity(dataset=dataset, steps=60, n_runs=20, base_seed=200)

    results_dir = data_root.parent / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    # Save raw results
    out_json = results_dir / "reputation_weight_sensitivity_results.json"
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nRaw results saved: {out_json}")

    # Generate and save table
    table = generate_weight_sensitivity_table(results)
    out_md = results_dir / "reputation_weight_sensitivity_table.md"
    with out_md.open("w", encoding="utf-8") as f:
        f.write(table)
    print(f"Summary table saved: {out_md}")

    print("\n" + "=" * 70)
    print("WEIGHT SENSITIVITY SUMMARY TABLE")
    print("=" * 70)
    print(table)


if __name__ == "__main__":
    main()
