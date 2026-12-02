"""Robustness testing: multiple runs with different seeds and statistical analysis."""

from __future__ import annotations

from pathlib import Path
import json
import argparse
import numpy as np
from typing import Dict, List, Any

from ..config import DEFAULT_SCENARIOS, ScenarioConfig
from ..model import BlockchainSociety
from ..data_loader import SimulationDataset


def run_multiple_seeds(
    scenario: ScenarioConfig,
    dataset: SimulationDataset,
    steps: int = 60,
    n_runs: int = 30,
    base_seed: int = 42
) -> Dict[str, Any]:
    """
    Run simulation multiple times with different seeds and collect statistics.
    
    Args:
        scenario: Scenario configuration
        dataset: Dataset for initialization
        steps: Number of simulation steps per run
        n_runs: Number of independent runs
        base_seed: Base seed for reproducibility
    
    Returns:
        Dictionary with mean, std, min, max, and confidence intervals for each metric
    """
    print(f"Running {n_runs} simulations with different seeds...")
    
    # Collect results from all runs
    all_results = {
        "gini_final": [],
        "gini_initial": [],
        "gini_change_pct": [],
        "cooperation_final": [],
        "cooperation_initial": [],
        "cooperation_change_pct": [],
        "avg_vote_success": [],
        "avg_participation": [],
        "executive_success_rate": [],
        # Full time series for visualization
        "gini_series": [],
        "cooperation_series": [],
        "participation_series": [],
        "vote_success_series": [],
    }
    
    for run in range(n_runs):
        # Create new scenario with different seed
        run_scenario = ScenarioConfig(
            name=scenario.name,
            description=scenario.description,
            agent_count=scenario.agent_count,
            seed=base_seed + run,  # Different seed for each run
            governance_type=scenario.governance_type,
            capital_distribution=scenario.capital_distribution,
            habitus=scenario.habitus,
            proposal=scenario.proposal,
            treasury=scenario.treasury,
            learning=scenario.learning,
            capital_conversion=scenario.capital_conversion,
            participation=scenario.participation,
            reputation_weights=scenario.reputation_weights,
            apply_capital_distribution=scenario.apply_capital_distribution,
            delegation_cap_fraction=scenario.delegation_cap_fraction,
        )
        
        # Run simulation
        model = BlockchainSociety(run_scenario, dataset=dataset)
        for _ in range(steps):
            model.step()
        
        # Collect final metrics
        log = model.data_log
        
        gini_initial = log["gini"][0]
        gini_final = log["gini"][-1]
        gini_change_pct = ((gini_final - gini_initial) / gini_initial) * 100
        
        coop_initial = log["cooperation"][0]
        coop_final = log["cooperation"][-1]
        coop_change_pct = ((coop_final - coop_initial) / coop_initial) * 100
        
        # Calculate average vote success (excluding zeros where no poll occurred)
        vote_success_values = [v for v in log["vote_success"] if v > 0]
        avg_vote_success = np.mean(vote_success_values) if vote_success_values else 0.0
        
        # Calculate average participation (excluding zeros)
        participation_values = [v for v in log["participation_rate"] if v > 0]
        avg_participation = np.mean(participation_values) if participation_values else 0.0
        
        # Calculate executive success rate
        exec_successes = sum(log["executive_success"])
        exec_total = len(log["executive_success"])
        exec_success_rate = (exec_successes / exec_total * 100) if exec_total > 0 else 0.0
        
        all_results["gini_final"].append(gini_final)
        all_results["gini_initial"].append(gini_initial)
        all_results["gini_change_pct"].append(gini_change_pct)
        all_results["cooperation_final"].append(coop_final)
        all_results["cooperation_initial"].append(coop_initial)
        all_results["cooperation_change_pct"].append(coop_change_pct)
        all_results["avg_vote_success"].append(avg_vote_success)
        all_results["avg_participation"].append(avg_participation)
        all_results["executive_success_rate"].append(exec_success_rate)
        
        # Store full time series
        all_results["gini_series"].append(log["gini"])
        all_results["cooperation_series"].append(log["cooperation"])
        all_results["participation_series"].append(log["participation_rate"])
        all_results["vote_success_series"].append(log["vote_success"])
        
        if (run + 1) % 10 == 0:
            print(f"  Completed {run + 1}/{n_runs} runs")
    
    # Calculate statistics
    stats = {}
    for key, values in all_results.items():
        # Skip time series arrays - they're stored separately
        if key.endswith("_series"):
            stats[key] = values  # Store full arrays
            continue
            
        arr = np.array(values)
        stats[key] = {
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "min": float(np.min(arr)),
            "max": float(np.max(arr)),
            "median": float(np.median(arr)),
            "ci_95_lower": float(np.percentile(arr, 2.5)),
            "ci_95_upper": float(np.percentile(arr, 97.5)),
            "n_runs": n_runs,
        }
    
    return stats


def sensitivity_analysis(
    scenario: ScenarioConfig,
    dataset: SimulationDataset,
    steps: int = 60,
    parameter: str = "learning_rate",
    values: List[float] = None
) -> Dict[str, Any]:
    """
    Perform sensitivity analysis by varying a single parameter.
    
    Args:
        scenario: Base scenario configuration
        dataset: Dataset for initialization
        steps: Number of simulation steps
        parameter: Parameter to vary ('learning_rate', 'conversion_rate', etc.)
        values: List of values to test for the parameter
    
    Returns:
        Dictionary mapping parameter values to simulation results
    """
    if values is None:
        if parameter == "learning_rate":
            values = [0.01, 0.02, 0.05, 0.10, 0.15]
        elif parameter == "conversion_rate":
            values = [0.01, 0.03, 0.05, 0.08, 0.10]
        else:
            values = [0.5, 0.75, 1.0, 1.25, 1.5]
    
    print(f"\nSensitivity Analysis: {parameter}")
    print(f"Testing values: {values}")
    
    results = {}
    
    for value in values:
        print(f"\n  Testing {parameter} = {value}...")
        
        # Note: This is a placeholder. Actual implementation would need to modify
        # the model code to accept these parameters. For now, we run with default.
        model = BlockchainSociety(scenario, dataset=dataset)
        
        # If we could modify parameters, we would do it here
        # For learning_rate: model.learning_rate = value
        # For conversion_rate: model.conversion_rate = value
        
        for _ in range(steps):
            model.step()
        
        log = model.data_log
        
        results[str(value)] = {
            "gini_initial": log["gini"][0],
            "gini_final": log["gini"][-1],
            "gini_change_pct": ((log["gini"][-1] - log["gini"][0]) / log["gini"][0]) * 100,
            "cooperation_initial": log["cooperation"][0],
            "cooperation_final": log["cooperation"][-1],
            "cooperation_change_pct": ((log["cooperation"][-1] - log["cooperation"][0]) / log["cooperation"][0]) * 100,
            "avg_vote_success": np.mean([v for v in log["vote_success"] if v > 0]),
            "avg_participation": np.mean([v for v in log["participation_rate"] if v > 0]),
        }
    
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run robustness tests with multiple seeds and sensitivity analysis."
    )
    parser.add_argument(
        "--data-root",
        default=Path(__file__).resolve().parents[2] / "simulation-data",
        type=Path,
        help="Path to simulation data directory.",
    )
    parser.add_argument("--steps", type=int, default=60, help="Simulation steps per run")
    parser.add_argument("--n-runs", type=int, default=30, help="Number of independent runs")
    parser.add_argument(
        "--base-seed", type=int, default=42, help="Base seed for reproducibility"
    )
    parser.add_argument(
        "--sensitivity",
        action="store_true",
        help="Also run sensitivity analysis (adds significant time)",
    )
    
    args = parser.parse_args()
    
    # Load dataset
    dataset = SimulationDataset(args.data_root)
    
    # Get scenario
    scenario = DEFAULT_SCENARIOS["makerdao_simulation"]
    
    # Run multiple seeds for robustness
    print("\n" + "="*80)
    print("ROBUSTNESS TESTING: Multiple Random Seeds")
    print("="*80)
    stats = run_multiple_seeds(
        scenario=scenario,
        dataset=dataset,
        steps=args.steps,
        n_runs=args.n_runs,
        base_seed=args.base_seed,
    )
    
    # Print results
    print("\n" + "="*80)
    print("STATISTICAL SUMMARY")
    print("="*80)
    
    print("\n📊 ECONOMIC INEQUALITY (Gini Coefficient):")
    print(f"  Initial: {stats['gini_initial']['mean']:.4f} (SD={stats['gini_initial']['std']:.4f})")
    print(f"  Final:   {stats['gini_final']['mean']:.4f} (SD={stats['gini_final']['std']:.4f})")
    print(f"  Change:  {stats['gini_change_pct']['mean']:+.2f}% (SD={stats['gini_change_pct']['std']:.2f}%)")
    print(f"  95% CI:  [{stats['gini_final']['ci_95_lower']:.4f}, {stats['gini_final']['ci_95_upper']:.4f}]")
    
    print("\n🤝 COOPERATIVE HABITUS:")
    print(f"  Initial: {stats['cooperation_initial']['mean']:.4f} (SD={stats['cooperation_initial']['std']:.4f})")
    print(f"  Final:   {stats['cooperation_final']['mean']:.4f} (SD={stats['cooperation_final']['std']:.4f})")
    print(f"  Change:  {stats['cooperation_change_pct']['mean']:+.2f}% (SD={stats['cooperation_change_pct']['std']:.2f}%)")
    print(f"  95% CI:  [{stats['cooperation_final']['ci_95_lower']:.4f}, {stats['cooperation_final']['ci_95_upper']:.4f}]")
    
    print("\n🗳️  GOVERNANCE EFFECTIVENESS:")
    print(f"  Vote Success:        {stats['avg_vote_success']['mean']*100:.1f}% (SD={stats['avg_vote_success']['std']*100:.1f}%)")
    print(f"  95% CI:              [{stats['avg_vote_success']['ci_95_lower']*100:.1f}%, {stats['avg_vote_success']['ci_95_upper']*100:.1f}%]")
    print(f"  Participation Rate:  {stats['avg_participation']['mean']*100:.1f}% (SD={stats['avg_participation']['std']*100:.1f}%)")
    print(f"  95% CI:              [{stats['avg_participation']['ci_95_lower']*100:.1f}%, {stats['avg_participation']['ci_95_upper']*100:.1f}%]")
    print(f"  Executive Success:   {stats['executive_success_rate']['mean']:.1f}% (SD={stats['executive_success_rate']['std']:.1f}%)")
    print(f"  95% CI:              [{stats['executive_success_rate']['ci_95_lower']:.1f}%, {stats['executive_success_rate']['ci_95_upper']:.1f}%]")
    
    # Save results
    results_dir = args.data_root.parent / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    output_file = results_dir / "robustness_results.json"
    with output_file.open("w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    print(f"\n💾 Results saved to: {output_file}")
    
    # Sensitivity analysis (optional)
    if args.sensitivity:
        print("\n" + "="*80)
        print("SENSITIVITY ANALYSIS")
        print("="*80)
        print("\n⚠️  Note: Sensitivity analysis requires model code modifications")
        print("    to expose parameters. This is a placeholder implementation.")
        
        # sensitivity_results = sensitivity_analysis(
        #     scenario=scenario,
        #     dataset=dataset,
        #     steps=args.steps,
        #     parameter="learning_rate",
        # )
        # 
        # sens_output = results_dir / "sensitivity_results.json"
        # with sens_output.open("w", encoding="utf-8") as f:
        #     json.dump(sensitivity_results, f, indent=2)
        # print(f"\n💾 Sensitivity results saved to: {sens_output}")
    
    print("\n✅ Robustness testing complete!")


if __name__ == "__main__":
    main()

