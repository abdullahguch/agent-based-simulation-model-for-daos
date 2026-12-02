"""
Delegation-cap scenario experiment.

Runs 20 seeds × 60 steps for:
  - token_weighted baseline   (for direct comparison)
  - delegation_capped (10% soft cap)

Outputs a JSON summary and prints a comparison table consistent with Table 1
in the paper.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

# Allow running as `python -m` or directly
_SRC = Path(__file__).resolve().parents[2]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from src.config import DEFAULT_SCENARIOS, ScenarioConfig
from src.model import BlockchainSociety
from src.data_loader import SimulationDataset
from src.metrics import gini
from src.voting_mechanisms import compute_voting_weights


DATA_ROOT = Path(__file__).resolve().parents[2] / "simulation-data"
STEPS = 60
N_SEEDS = 20
SEED_OFFSET = 100   # distinct from the robustness seeds (42-71) and comparison seeds


def run_one(scenario: ScenarioConfig, data_root: Path, steps: int) -> dict:
    dataset = SimulationDataset(data_root)
    model = BlockchainSociety(scenario, dataset=dataset)
    for _ in range(steps):
        model.step()
    return model.data_log


def vp_gini_final(scenario: ScenarioConfig, data_root: Path, steps: int) -> float:
    """Compute voting-power Gini at the final step for one seed."""
    dataset = SimulationDataset(data_root)
    model = BlockchainSociety(scenario, dataset=dataset)
    for _ in range(steps):
        model.step()
    # Compute VP Gini from final weights
    weights = compute_voting_weights(
        agents=model.agent_lookup,
        governance_type=scenario.governance_type,
        delegations=model.delegation_map,
        delegation_cap_fraction=scenario.delegation_cap_fraction,
        delegate_ids=model.delegate_ids,
    )
    return gini(list(weights.values()))


def top10_share_final(scenario: ScenarioConfig, data_root: Path, steps: int) -> float:
    dataset = SimulationDataset(data_root)
    model = BlockchainSociety(scenario, dataset=dataset)
    for _ in range(steps):
        model.step()
    weights = compute_voting_weights(
        agents=model.agent_lookup,
        governance_type=scenario.governance_type,
        delegations=model.delegation_map,
        delegation_cap_fraction=scenario.delegation_cap_fraction,
        delegate_ids=model.delegate_ids,
    )
    vals = sorted(weights.values(), reverse=True)
    total = sum(vals)
    if total <= 0:
        return 0.0
    top10 = max(1, len(vals) // 10)
    return sum(vals[:top10]) / total


def run_scenario_multi(name: str, scenario_template: ScenarioConfig,
                       data_root: Path, steps: int, n_seeds: int, seed_offset: int) -> dict:
    vp_ginis, top10s, participations, exec_successes, coop_changes = [], [], [], [], []

    for i in range(n_seeds):
        import copy, dataclasses
        cfg = dataclasses.replace(scenario_template, seed=seed_offset + i)

        dataset = SimulationDataset(data_root)
        model = BlockchainSociety(cfg, dataset=dataset)
        for _ in range(steps):
            model.step()

        # VP Gini from final weights
        weights = compute_voting_weights(
            agents=model.agent_lookup,
            governance_type=cfg.governance_type,
            delegations=model.delegation_map,
            delegation_cap_fraction=cfg.delegation_cap_fraction,
            delegate_ids=model.delegate_ids,
        )
        vp_ginis.append(gini(list(weights.values())))

        # Top-10% share
        vals = sorted(weights.values(), reverse=True)
        total = sum(vals)
        top10 = max(1, len(vals) // 10)
        top10s.append(sum(vals[:top10]) / total if total > 0 else 0.0)

        # Participation (mean over steps)
        pr = model.data_log["participation_rate"]
        participations.append(statistics.mean(pr) if pr else 0.0)

        # Executive success rate
        es = model.data_log["executive_success"]
        exec_successes.append(statistics.mean(es) if es else 0.0)

        # Cooperation change (final - initial)
        coop = model.data_log["cooperation"]
        if len(coop) >= 2:
            coop_changes.append((coop[-1] - coop[0]) * 100)  # in %
        else:
            coop_changes.append(0.0)

    def fmt(vals):
        m = statistics.mean(vals)
        s = statistics.stdev(vals) if len(vals) > 1 else 0.0
        return {"mean": round(m, 4), "sd": round(s, 4)}

    return {
        "scenario": name,
        "n_seeds": n_seeds,
        "vp_gini": fmt(vp_ginis),
        "top10_share": fmt(top10s),
        "participation": fmt(participations),
        "exec_success": fmt(exec_successes),
        "coop_change_pct": fmt(coop_changes),
    }


def main():
    print(f"Data root: {DATA_ROOT}")
    print(f"Running {N_SEEDS} seeds × {STEPS} steps per scenario\n")

    scenarios_to_run = {
        "token_weighted": DEFAULT_SCENARIOS["makerdao_simulation"],
        "delegation_capped": DEFAULT_SCENARIOS["delegation_capped"],
    }

    results = {}
    for name, scenario in scenarios_to_run.items():
        print(f"Running: {name} ...")
        results[name] = run_scenario_multi(
            name=name,
            scenario_template=scenario,
            data_root=DATA_ROOT,
            steps=STEPS,
            n_seeds=N_SEEDS,
            seed_offset=SEED_OFFSET,
        )
        r = results[name]
        print(f"  VP Gini:       {r['vp_gini']['mean']:.4f}  (SD {r['vp_gini']['sd']:.4f})")
        print(f"  Top-10% share: {r['top10_share']['mean']*100:.1f}%  (SD {r['top10_share']['sd']*100:.1f}%)")
        print(f"  Participation: {r['participation']['mean']*100:.1f}%  (SD {r['participation']['sd']*100:.1f}%)")
        print(f"  Exec success:  {r['exec_success']['mean']*100:.1f}%  (SD {r['exec_success']['sd']*100:.1f}%)")
        print(f"  Coop change:   {r['coop_change_pct']['mean']:+.2f}%  (SD {r['coop_change_pct']['sd']:.2f}%)")
        print()

    # Print comparison table
    print("=" * 80)
    print("Table: Delegation Cap Scenario vs Token-Weighted Baseline")
    print("=" * 80)
    print(f"{'Metric':<28} {'Token-weighted':<20} {'Delegation-capped':<20}")
    print("-" * 68)
    for metric, label in [
        ("vp_gini", "VP Gini"),
        ("top10_share", "Top-10% Share"),
        ("participation", "Participation"),
        ("exec_success", "Exec Success"),
        ("coop_change_pct", "Coop Change (%)"),
    ]:
        bl = results["token_weighted"][metric]
        cp = results["delegation_capped"][metric]
        mult = 100 if metric in ("top10_share", "participation", "exec_success") else 1
        unit = "%" if mult == 100 else ""
        print(
            f"{label:<28} "
            f"{bl['mean']*mult:.3f}{unit} (SD {bl['sd']*mult:.3f}){'':<5}"
            f"{cp['mean']*mult:.3f}{unit} (SD {cp['sd']*mult:.3f})"
        )
    print("=" * 80)

    # Save JSON
    results_dir = DATA_ROOT.parent / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    out_path = results_dir / "delegation_cap_results.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved full results to: {out_path}")


if __name__ == "__main__":
    main()
