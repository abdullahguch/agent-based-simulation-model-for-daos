"""
Pareto-alpha × mechanism-type interaction analysis.

Tests at which initial distributional concentration level quadratic voting
begins to meaningfully reduce governance power concentration, addressing
the reviewer concern that the near-zero effect of quadratic voting under
alpha=1.5 is trivially predictable and not a simulation discovery.

Four Pareto alpha values are tested × two mechanisms (token-weighted baseline
and quadratic voting), with 20 seeds each. Results identify the distributional
threshold at which quadratic voting transitions from ineffective to effective.
"""

from __future__ import annotations
import json, sys
from pathlib import Path
from typing import Dict, List, Any
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.config import DEFAULT_SCENARIOS, ScenarioConfig
from src.model import BlockchainSociety
from src.data_loader import SimulationDataset
from src.voting_mechanisms import compute_voting_weights, analyze_power_distribution

ALPHA_VALUES = [1.5, 2.0, 3.0, 5.0]   # 1.5=current (very concentrated) → 5.0 (moderate)
MECHANISMS   = ["token_weighted", "quadratic"]
N_RUNS = 20
BASE_SEED = 300
STEPS = 60


def run_alpha_mechanism_grid(dataset):
    results = {}
    for alpha in ALPHA_VALUES:
        for mech in MECHANISMS:
            label = f"alpha_{alpha}_{mech}"
            print(f"\n{'='*60}")
            print(f"  alpha={alpha}  mechanism={mech}")
            print(f"{'='*60}")

            base_scenario = DEFAULT_SCENARIOS["makerdao_simulation"] if mech == "token_weighted" else DEFAULT_SCENARIOS["quadratic_voting"]

            run_metrics = {"vp_gini": [], "vp_top10": [], "participation": [], "exec_success": []}

            for run in range(N_RUNS):
                import copy
                cap_dist = copy.deepcopy(base_scenario.capital_distribution)
                cap_dist["economic"]["alpha"] = alpha  # override Pareto alpha

                run_cfg = ScenarioConfig(
                    name=base_scenario.name,
                    description=base_scenario.description,
                    agent_count=base_scenario.agent_count,
                    seed=BASE_SEED + run,
                    governance_type=mech,
                    capital_distribution=cap_dist,
                    habitus=base_scenario.habitus,
                    proposal=base_scenario.proposal,
                    treasury=base_scenario.treasury,
                    learning=base_scenario.learning,
                    capital_conversion=base_scenario.capital_conversion,
                    participation=base_scenario.participation,
                    reputation_weights=base_scenario.reputation_weights,
                    apply_capital_distribution=True,
                    delegation_cap_fraction=base_scenario.delegation_cap_fraction,
                )

                model = BlockchainSociety(run_cfg, dataset=dataset)

                init_w = compute_voting_weights(
                    agents=model.agent_lookup,
                    governance_type=mech,
                    delegations=model.delegation_map,
                    reputation_weights=run_cfg.reputation_weights,
                    delegation_cap_fraction=run_cfg.delegation_cap_fraction,
                    delegate_ids=model.delegate_ids,
                )
                pd = analyze_power_distribution(init_w)
                run_metrics["vp_gini"].append(pd["gini"])
                run_metrics["vp_top10"].append(pd["top10_share"])

                for _ in range(STEPS):
                    model.step()

                log = model.data_log
                part = np.mean([v for v in log["participation_rate"] if v > 0] or [0])
                exec_r = sum(log["executive_success"]) / len(log["executive_success"]) * 100 if log["executive_success"] else 0

                run_metrics["participation"].append(part * 100)
                run_metrics["exec_success"].append(exec_r)

                if (run + 1) % 10 == 0:
                    print(f"    {run+1}/{N_RUNS} done")

            stats = {k: {"mean": float(np.mean(v)), "std": float(np.std(v))} for k, v in run_metrics.items()}
            results[label] = stats
            print(f"  VP Gini: {stats['vp_gini']['mean']:.4f} (SD {stats['vp_gini']['std']:.4f})")
            print(f"  Top-10%: {stats['vp_top10']['mean']*100:.1f}% (SD {stats['vp_top10']['std']*100:.1f}%)")
            print(f"  Exec:    {stats['exec_success']['mean']:.1f}%")

    return results


def generate_table(results):
    lines = [
        "**Table P1. Pareto-alpha × mechanism interaction: quadratic voting effectiveness threshold (n=20 runs)**",
        "",
        "| Pareto alpha | Mechanism | VP Gini | Top-10% Share | Exec Success | Delta Gini vs token-weighted |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for alpha in ALPHA_VALUES:
        tw_gini = results.get(f"alpha_{alpha}_token_weighted", {}).get("vp_gini", {}).get("mean", float("nan"))
        qv_gini = results.get(f"alpha_{alpha}_quadratic",      {}).get("vp_gini", {}).get("mean", float("nan"))
        tw_top10 = results.get(f"alpha_{alpha}_token_weighted", {}).get("vp_top10", {}).get("mean", float("nan")) * 100
        qv_top10 = results.get(f"alpha_{alpha}_quadratic",      {}).get("vp_top10", {}).get("mean", float("nan")) * 100
        tw_exec  = results.get(f"alpha_{alpha}_token_weighted", {}).get("exec_success", {}).get("mean", float("nan"))
        qv_exec  = results.get(f"alpha_{alpha}_quadratic",      {}).get("exec_success", {}).get("mean", float("nan"))
        delta    = qv_gini - tw_gini if not (np.isnan(qv_gini) or np.isnan(tw_gini)) else float("nan")
        tw_gini_std = results.get(f"alpha_{alpha}_token_weighted", {}).get("vp_gini", {}).get("std", float("nan"))
        qv_gini_std = results.get(f"alpha_{alpha}_quadratic",      {}).get("vp_gini", {}).get("std", float("nan"))
        lines.append(f"| {alpha} | Token-weighted | {tw_gini:.3f} (SD {tw_gini_std:.3f}) | {tw_top10:.1f}% | {tw_exec:.1f}% | — |")
        lines.append(f"| {alpha} | Quadratic | {qv_gini:.3f} (SD {qv_gini_std:.3f}) | {qv_top10:.1f}% | {qv_exec:.1f}% | {delta:+.3f} |")
    return "\n".join(lines)


def main():
    data_root = ROOT / "simulation-data"
    print(f"Data: {data_root}")
    dataset = SimulationDataset(data_root)

    results = run_alpha_mechanism_grid(dataset)

    results_dir = data_root.parent / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    out_json = results_dir / "pareto_alpha_quadratic_results.json"
    with out_json.open("w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved: {out_json}")

    table = generate_table(results)
    out_md = results_dir / "pareto_alpha_quadratic_table.md"
    with out_md.open("w") as f:
        f.write(table)
    print(f"Saved: {out_md}")
    print("\n" + "="*60)
    print(table)


if __name__ == "__main__":
    main()
