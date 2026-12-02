"""Sensitivity analysis: systematic parameter variation to assess robustness."""

from __future__ import annotations

from pathlib import Path
import json
import argparse
import numpy as np
from typing import Dict, List, Any, Tuple
from scipy import stats

from ..config import DEFAULT_SCENARIOS, ScenarioConfig
from ..model import BlockchainSociety
from ..data_loader import SimulationDataset


def create_parameter_variation(
    scenario: ScenarioConfig,
    param_category: str,
    param_name: str,
    variation_pct: float
) -> ScenarioConfig:
    """
    Create a scenario with a parameter variation.
    
    Args:
        scenario: Base scenario
        param_category: Category of parameter ('learning', 'capital_conversion', 'proposal', 'treasury', 'participation', 'capital_distribution')
        param_name: Name of parameter to vary
        variation_pct: Percentage change (-0.10 for -10%, +0.10 for +10%, etc.)
    
    Returns:
        New ScenarioConfig with modified parameter
    """
    # Deep copy scenario configuration
    new_scenario = ScenarioConfig(
        name=f"{scenario.name}_sensitivity_{param_category}_{param_name}_{variation_pct:+.0%}",
        description=f"{scenario.description} (sensitivity: {param_name} {variation_pct:+.0%})",
        agent_count=scenario.agent_count,
        seed=scenario.seed,
        governance_type=scenario.governance_type,
        capital_distribution=dict(scenario.capital_distribution) if scenario.capital_distribution else {},
        habitus=dict(scenario.habitus) if scenario.habitus else {},
        proposal=dict(scenario.proposal) if scenario.proposal else {},
        treasury=dict(scenario.treasury) if scenario.treasury else {},
        learning=dict(scenario.learning) if scenario.learning else {},
        capital_conversion=dict(scenario.capital_conversion) if scenario.capital_conversion else {},
        participation=dict(scenario.participation) if scenario.participation else {},
        reputation_weights=dict(scenario.reputation_weights) if scenario.reputation_weights else None,
        apply_capital_distribution=scenario.apply_capital_distribution,
        delegation_cap_fraction=scenario.delegation_cap_fraction,
    )
    
    # Apply variation based on category
    if param_category == "learning":
        if param_name in new_scenario.learning:
            baseline = new_scenario.learning[param_name]
            new_scenario.learning[param_name] = baseline * (1 + variation_pct)
    
    elif param_category == "capital_conversion":
        if param_name in new_scenario.capital_conversion:
            baseline = new_scenario.capital_conversion[param_name]
            new_scenario.capital_conversion[param_name] = baseline * (1 + variation_pct)
    
    elif param_category == "proposal":
        if param_name in new_scenario.proposal:
            baseline = new_scenario.proposal[param_name]
            new_scenario.proposal[param_name] = baseline * (1 + variation_pct)
    
    elif param_category == "treasury":
        if param_name in new_scenario.treasury:
            baseline = new_scenario.treasury[param_name]
            new_scenario.treasury[param_name] = baseline * (1 + variation_pct)
    
    elif param_category == "participation":
        if param_name in new_scenario.participation:
            baseline = new_scenario.participation[param_name]
            new_scenario.participation[param_name] = baseline * (1 + variation_pct)
    
    elif param_category == "capital_distribution":
        if param_name in new_scenario.capital_distribution.get("economic", {}):
            baseline = new_scenario.capital_distribution["economic"][param_name]
            new_scenario.capital_distribution["economic"][param_name] = baseline * (1 + variation_pct)
            new_scenario.apply_capital_distribution = True
    
    return new_scenario


def run_sensitivity_test(
    scenario: ScenarioConfig,
    dataset: SimulationDataset,
    param_category: str,
    param_name: str,
    variations: List[float],
    steps: int = 60,
    n_runs: int = 30,
    base_seed: int = 42
) -> Dict[str, Any]:
    """
    Run sensitivity test for a single parameter.
    
    Args:
        scenario: Base scenario configuration
        dataset: Dataset for initialization
        param_category: Category of parameter
        param_name: Name of parameter to vary
        variations: List of variation percentages (e.g., [-0.10, -0.05, 0.0, 0.05, 0.10])
        steps: Number of simulation steps per run
        n_runs: Number of independent runs per variation
        base_seed: Base seed for reproducibility
    
    Returns:
        Dictionary with results for all variations
    """
    print(f"\n{'='*70}")
    print(f"Sensitivity Test: {param_category}.{param_name}")
    print(f"{'='*70}")
    
    results = {}
    
    for variation in variations:
        var_key = f"{variation:+.0%}"
        print(f"\n  Testing variation: {var_key}")
        
        # Create scenario with variation
        if variation == 0.0:
            test_scenario = scenario
            if param_category == "capital_distribution":
                test_scenario = ScenarioConfig(
                    name=scenario.name,
                    description=scenario.description,
                    agent_count=scenario.agent_count,
                    seed=scenario.seed,
                    governance_type=scenario.governance_type,
                    capital_distribution=dict(scenario.capital_distribution) if scenario.capital_distribution else {},
                    habitus=dict(scenario.habitus) if scenario.habitus else {},
                    proposal=dict(scenario.proposal) if scenario.proposal else {},
                    treasury=dict(scenario.treasury) if scenario.treasury else {},
                    learning=dict(scenario.learning) if scenario.learning else {},
                    capital_conversion=dict(scenario.capital_conversion) if scenario.capital_conversion else {},
                    participation=dict(scenario.participation) if scenario.participation else {},
                    reputation_weights=dict(scenario.reputation_weights) if scenario.reputation_weights else None,
                    apply_capital_distribution=True,
                    delegation_cap_fraction=scenario.delegation_cap_fraction,
                )
        else:
            test_scenario = create_parameter_variation(scenario, param_category, param_name, variation)
        
        # Run multiple seeds
        variation_results = {
            "gini_final": [],
            "gini_initial": [],
            "gini_change_pct": [],
            "cooperation_final": [],
            "cooperation_initial": [],
            "cooperation_change_pct": [],
            "avg_vote_success": [],
            "avg_participation": [],
            "executive_success_rate": [],
        }
        
        for run in range(n_runs):
            # Create new scenario with different seed
            run_scenario = ScenarioConfig(
                name=test_scenario.name,
                description=test_scenario.description,
                agent_count=test_scenario.agent_count,
                seed=base_seed + run,
                governance_type=test_scenario.governance_type,
                capital_distribution=test_scenario.capital_distribution,
                habitus=test_scenario.habitus,
                proposal=test_scenario.proposal,
                treasury=test_scenario.treasury,
                learning=test_scenario.learning,
                capital_conversion=test_scenario.capital_conversion,
                participation=test_scenario.participation,
                reputation_weights=test_scenario.reputation_weights,
                apply_capital_distribution=test_scenario.apply_capital_distribution,
                delegation_cap_fraction=test_scenario.delegation_cap_fraction,
            )
            
            # Run simulation
            model = BlockchainSociety(run_scenario, dataset=dataset)
            for _ in range(steps):
                model.step()
            
            # Collect metrics
            log = model.data_log
            
            gini_initial = log["gini"][0]
            gini_final = log["gini"][-1]
            gini_change_pct = ((gini_final - gini_initial) / gini_initial) * 100 if gini_initial > 0 else 0.0
            
            coop_initial = log["cooperation"][0]
            coop_final = log["cooperation"][-1]
            coop_change_pct = ((coop_final - coop_initial) / coop_initial) * 100 if coop_initial > 0 else 0.0
            
            vote_success_values = [v for v in log["vote_success"] if v > 0]
            avg_vote_success = np.mean(vote_success_values) if vote_success_values else 0.0
            
            participation_values = [v for v in log["participation_rate"] if v > 0]
            avg_participation = np.mean(participation_values) if participation_values else 0.0
            
            exec_successes = sum(log["executive_success"])
            exec_total = len(log["executive_success"])
            exec_success_rate = (exec_successes / exec_total * 100) if exec_total > 0 else 0.0
            
            variation_results["gini_final"].append(gini_final)
            variation_results["gini_initial"].append(gini_initial)
            variation_results["gini_change_pct"].append(gini_change_pct)
            variation_results["cooperation_final"].append(coop_final)
            variation_results["cooperation_initial"].append(coop_initial)
            variation_results["cooperation_change_pct"].append(coop_change_pct)
            variation_results["avg_vote_success"].append(avg_vote_success)
            variation_results["avg_participation"].append(avg_participation)
            variation_results["executive_success_rate"].append(exec_success_rate)
            
            if (run + 1) % 10 == 0:
                print(f"    Completed {run + 1}/{n_runs} runs")
        
        # Calculate statistics for this variation
        stats_dict = {}
        for key, values in variation_results.items():
            arr = np.array(values)
            stats_dict[key] = {
                "mean": float(np.mean(arr)),
                "std": float(np.std(arr)),
                "min": float(np.min(arr)),
                "max": float(np.max(arr)),
                "ci_95_lower": float(np.percentile(arr, 2.5)),
                "ci_95_upper": float(np.percentile(arr, 97.5)),
            }
        
        results[var_key] = {
            "variation_pct": variation,
            "statistics": stats_dict,
            "raw_data": variation_results,  # Keep raw data for sensitivity calculations
        }
    
    return results


def calculate_sensitivity_coefficients(
    baseline_results: Dict[str, List[float]],
    variation_results: Dict[str, List[float]],
    param_variation_pct: float
) -> Dict[str, float]:
    """
    Calculate sensitivity coefficients for each outcome metric.
    
    Sensitivity coefficient = (ΔOutcome / Outcome_baseline) / (ΔParameter / Parameter_baseline)
    
    Args:
        baseline_results: Dictionary of outcome lists for baseline (variation = 0%)
        variation_results: Dictionary of outcome lists for variation
        param_variation_pct: Parameter variation percentage (e.g., 0.10 for +10%)
    
    Returns:
        Dictionary of sensitivity coefficients for each outcome
    """
    sensitivity = {}
    
    for outcome_key in baseline_results.keys():
        baseline_mean = np.mean(baseline_results[outcome_key])
        variation_mean = np.mean(variation_results[outcome_key])
        
        if baseline_mean == 0:
            sensitivity[outcome_key] = 0.0
        else:
            outcome_change_pct = (variation_mean - baseline_mean) / baseline_mean
            param_change_pct = abs(param_variation_pct)
            
            if param_change_pct == 0:
                sensitivity[outcome_key] = 0.0
            else:
                sensitivity[outcome_key] = outcome_change_pct / param_change_pct
    
    return sensitivity


def run_full_sensitivity_analysis(
    scenario: ScenarioConfig,
    dataset: SimulationDataset,
    steps: int = 60,
    n_runs: int = 30,
    base_seed: int = 42
) -> Dict[str, Any]:
    """
    Run complete sensitivity analysis across all three perspectives.
    
    Returns:
        Complete sensitivity analysis results
    """
    variations = [-0.10, -0.05, 0.0, 0.05, 0.10]  # -10%, -5%, baseline, +5%, +10%
    
    # Define all parameters to test
    parameters = [
        # Perspective 1: Social Dynamics
        ("learning", "base_learning_rate"),
        ("learning", "peer_influence_weight"),
        ("capital_conversion", "economic_to_social_rate"),
        ("capital_conversion", "social_to_symbolic_rate"),
        ("capital_conversion", "economic_to_social_efficiency"),
        ("capital_conversion", "social_to_symbolic_efficiency"),
        
        # Perspective 2: Technical Mechanisms
        ("proposal", "poll_approval_threshold"),
        ("proposal", "poll_quorum_threshold"),
        ("proposal", "poll_delegate_threshold"),
        ("proposal", "executive_support_threshold"),
        ("proposal", "executive_quorum_threshold"),
        ("proposal", "signal_support_threshold"),
        
        # Perspective 3: Economic Structures
        ("capital_distribution", "alpha"),  # Pareto alpha
        ("treasury", "replenishment_rate"),
        ("treasury", "balance"),
        ("participation", "campaign_boost"),
        ("participation", "contentious_boost"),
    ]
    
    all_results = {}
    sensitivity_summary = {}
    
    total_tests = len(parameters)
    current_test = 0
    
    for param_category, param_name in parameters:
        current_test += 1
        print(f"\n\n{'#'*70}")
        print(f"Progress: {current_test}/{total_tests}")
        print(f"{'#'*70}")
        
        try:
            # Run sensitivity test
            param_results = run_sensitivity_test(
                scenario, dataset, param_category, param_name,
                variations, steps, n_runs, base_seed
            )
            
            # Calculate sensitivity coefficients
            baseline_key = "+0%"
            baseline_data = param_results[baseline_key]["raw_data"]
            
            sensitivity_coeffs = {}
            for var_key in ["-10%", "-5%", "+5%", "+10%"]:
                if var_key in param_results:
                    var_data = param_results[var_key]["raw_data"]
                    var_pct = param_results[var_key]["variation_pct"]
                    
                    coeffs = calculate_sensitivity_coefficients(
                        baseline_data, var_data, abs(var_pct)
                    )
                    sensitivity_coeffs[var_key] = coeffs
            
            # Average sensitivity coefficients across variations
            avg_sensitivity = {}
            for outcome_key in baseline_data.keys():
                coeffs = [sensitivity_coeffs[v][outcome_key] for v in sensitivity_coeffs.keys()]
                avg_sensitivity[outcome_key] = float(np.mean([abs(c) for c in coeffs]))
            
            all_results[f"{param_category}.{param_name}"] = {
                "parameter": {
                    "category": param_category,
                    "name": param_name,
                },
                "variations": param_results,
                "sensitivity_coefficients": avg_sensitivity,
            }
            
            sensitivity_summary[f"{param_category}.{param_name}"] = avg_sensitivity
            
            print(f"\n  ✓ Completed: {param_category}.{param_name}")
            print(f"    Average sensitivity coefficients:")
            for outcome, coeff in sorted(avg_sensitivity.items(), key=lambda x: x[1], reverse=True)[:3]:
                print(f"      {outcome}: {coeff:.3f}")
        
        except Exception as e:
            print(f"\n  ✗ Error testing {param_category}.{param_name}: {e}")
            import traceback
            traceback.print_exc()
            continue
    
    return {
        "baseline_scenario": scenario.name,
        "n_runs_per_variation": n_runs,
        "n_steps": steps,
        "variations_tested": variations,
        "parameters_tested": len(parameters),
        "detailed_results": all_results,
        "sensitivity_summary": sensitivity_summary,
    }


def main():
    parser = argparse.ArgumentParser(description="Run sensitivity analysis for simulation model")
    parser.add_argument(
        "--scenario",
        type=str,
        default="makerdao_simulation",
        help="Scenario name (default: makerdao_simulation)"
    )
    parser.add_argument(
        "--steps",
        type=int,
        default=60,
        help="Number of simulation steps (default: 60)"
    )
    parser.add_argument(
        "--n-runs",
        type=int,
        default=30,
        help="Number of runs per variation (default: 30)"
    )
    parser.add_argument(
        "--output",
        type=str,
        default="results/sensitivity_results.json",
        help="Output path under simulation-model root (default: results/sensitivity_results.json)"
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default="simulation-data",
        help="Data directory (default: simulation-data)"
    )
    
    args = parser.parse_args()
    
    # Load scenario
    if args.scenario not in DEFAULT_SCENARIOS:
        print(f"Error: Scenario '{args.scenario}' not found.")
        print(f"Available scenarios: {list(DEFAULT_SCENARIOS.keys())}")
        return
    
    scenario = DEFAULT_SCENARIOS[args.scenario]
    
    # Load dataset
    data_dir = Path(__file__).parent.parent.parent / args.data_dir
    if not data_dir.exists():
        print(f"Error: Data directory '{data_dir}' not found.")
        return
    
    print(f"Loading dataset from: {data_dir}")
    dataset = SimulationDataset(data_dir)
    
    print(f"\n{'='*70}")
    print(f"SENSITIVITY ANALYSIS")
    print(f"{'='*70}")
    print(f"Scenario: {scenario.name}")
    print(f"Steps per run: {args.steps}")
    print(f"Runs per variation: {args.n_runs}")
    print(f"Total variations per parameter: 5 (-10%, -5%, 0%, +5%, +10%)")
    print(f"Estimated total runs: ~2,250 (15 parameters × 5 variations × 30 runs)")
    print(f"{'='*70}")
    
    # Run sensitivity analysis
    results = run_full_sensitivity_analysis(
        scenario, dataset, args.steps, args.n_runs
    )
    
    # Save results
    output_path = Path(__file__).parent.parent.parent / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"\nSaving results to: {output_path}")
    
    # Convert numpy types to native Python types for JSON serialization
    def convert_to_serializable(obj):
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, dict):
            return {k: convert_to_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [convert_to_serializable(item) for item in obj]
        return obj
    
    serializable_results = convert_to_serializable(results)
    
    with open(output_path, 'w') as f:
        json.dump(serializable_results, f, indent=2)
    
    print(f"✓ Results saved successfully!")
    print(f"\nSummary:")
    print(f"  Parameters tested: {results['parameters_tested']}")
    print(f"  Total variations: {results['parameters_tested'] * 5}")
    print(f"  Total runs: {results['parameters_tested'] * 5 * results['n_runs_per_variation']}")


if __name__ == "__main__":
    main()
