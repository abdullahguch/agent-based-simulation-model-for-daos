"""
Voting-power decomposition and conversion-rate sweep.

Part A decomposes voting-power concentration into (i) the population-level
metrics reported in the mechanism comparison and (ii) concentration within the
active tier (agents holding non-zero effective weight after delegation), at
initialization and after the full run horizon.

Part B sweeps the economic-to-social conversion rate (r_es) from 2% to 8% for
token-weighted and reputation-based voting and records end-of-run outcomes.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
import argparse
import json

import numpy as np

from ..config import DEFAULT_SCENARIOS
from ..data_loader import SimulationDataset
from ..metrics import gini
from ..model import BlockchainSociety
from ..voting_mechanisms import compute_voting_weights

MECHANISMS = [
    "makerdao_simulation",
    "quadratic_voting",
    "reputation_based",
    "with_campaigning",
    "heterogeneous_learning",
    "delegation_capped",
]
SWEEP_MECHANISMS = ["makerdao_simulation", "reputation_based"]
SWEEP_RATES = [0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08]

_DATASET: SimulationDataset | None = None


def _init_worker(data_root: str) -> None:
    global _DATASET
    _DATASET = SimulationDataset(Path(data_root))


def power_metrics(weights: dict[int, float]) -> dict[str, float]:
    values = np.array(list(weights.values()), dtype=float)
    active = np.sort(values[values > 0])[::-1]
    total = active.sum()
    n_all = len(values)
    top10_count = max(1, n_all // 10)
    return {
        "vp_gini_population": gini(values),
        "vp_gini_floor": 1.0 - len(active) / n_all,
        "top10_share_population": float(active[:top10_count].sum() / total),
        "active_agents": int(len(active)),
        "vp_gini_active": gini(active),
        "nakamoto_coefficient": int(np.searchsorted(np.cumsum(active) / total, 0.5) + 1),
        "top10_share_active": float(active[: max(1, len(active) // 10)].sum() / total),
        "max_agent_share": float(active[0] / total),
    }


def _weights(model: BlockchainSociety) -> dict[int, float]:
    cfg = model.config
    return compute_voting_weights(
        agents=model.agent_lookup,
        governance_type=cfg.governance_type,
        delegations=model.delegation_map,
        reputation_weights=cfg.reputation_weights,
        delegation_cap_fraction=cfg.delegation_cap_fraction,
        delegate_ids=model.delegate_ids,
    )


def run_one(task: tuple[str, int, int, float | None]) -> dict:
    scenario_name, seed, steps, r_es = task
    base = DEFAULT_SCENARIOS[scenario_name]
    conversion = dict(base.capital_conversion)
    if r_es is not None:
        conversion["economic_to_social_rate"] = r_es
    scenario = replace(base, seed=seed, capital_conversion=conversion)

    model = BlockchainSociety(scenario, dataset=_DATASET)
    initial = power_metrics(_weights(model))
    econ = np.array([a.state.economic_capital for a in model.agent_lookup.values()])
    rate = conversion["economic_to_social_rate"]
    cap_binding_share = float(np.mean(econ[econ > 0] * rate >= 0.05))

    for _ in range(steps):
        model.step()

    log = model.data_log
    participation = [v for v in log["participation_rate"] if v > 0]
    coop0, coop1 = log["cooperation"][0], log["cooperation"][-1]
    return {
        "scenario": scenario_name,
        "seed": seed,
        "r_es": rate,
        "initial": initial,
        "final": power_metrics(_weights(model)),
        "economic_gini_final": log["gini"][-1],
        "participation": float(np.mean(participation)) if participation else 0.0,
        "cooperation_change_pct": (coop1 - coop0) / coop0 * 100 if coop0 > 0 else 0.0,
        "executive_success": float(np.mean(log["executive_success"])) if log["executive_success"] else 0.0,
        "cap_binding_share": cap_binding_share,
    }


def summarize(runs: list[dict]) -> dict:
    def stat(values):
        arr = np.array(values, dtype=float)
        return {"mean": float(arr.mean()), "sd": float(arr.std()), "min": float(arr.min()), "max": float(arr.max())}

    out = {}
    for phase in ("initial", "final"):
        keys = runs[0][phase].keys()
        out[phase] = {k: stat([r[phase][k] for r in runs]) for k in keys}
    for k in ("economic_gini_final", "participation", "cooperation_change_pct", "executive_success", "cap_binding_share"):
        out[k] = stat([r[k] for r in runs])
    out["n_runs"] = len(runs)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-root",
        default=Path(__file__).resolve().parents[2] / "simulation-data",
        type=Path,
    )
    parser.add_argument("--steps", type=int, default=60)
    parser.add_argument("--n-runs", type=int, default=20)
    parser.add_argument("--base-seed", type=int, default=100)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    seeds = [args.base_seed + i for i in range(args.n_runs)]
    tasks_a = [(m, s, args.steps, None) for m in MECHANISMS for s in seeds]
    tasks_b = [(m, s, args.steps, r) for m in SWEEP_MECHANISMS for r in SWEEP_RATES for s in seeds]

    with ProcessPoolExecutor(args.workers, initializer=_init_worker, initargs=(str(args.data_root),)) as pool:
        runs_a = list(pool.map(run_one, tasks_a))
        runs_b = list(pool.map(run_one, tasks_b))

    results = {
        "steps": args.steps,
        "seeds": seeds,
        "decomposition": {m: summarize([r for r in runs_a if r["scenario"] == m]) for m in MECHANISMS},
        "conversion_sweep": {
            m: {f"{r:.2f}": summarize([x for x in runs_b if x["scenario"] == m and abs(x["r_es"] - r) < 1e-9])
                for r in SWEEP_RATES}
            for m in SWEEP_MECHANISMS
        },
    }

    output = args.data_root.parent / "results" / "power_decomposition_results.json"
    output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved: {output}")

    for m, s in results["decomposition"].items():
        i, f = s["initial"], s["final"]
        print(f"{m:22s} t0: pop {i['vp_gini_population']['mean']:.4f} floor {i['vp_gini_floor']['mean']:.4f} "
              f"active {i['vp_gini_active']['mean']:.3f} NC {i['nakamoto_coefficient']['mean']:.0f} | "
              f"t{args.steps}: pop {f['vp_gini_population']['mean']:.4f} active {f['vp_gini_active']['mean']:.3f} "
              f"(sd {f['vp_gini_active']['sd']:.3f}) NC {f['nakamoto_coefficient']['mean']:.1f} "
              f"max share t0 {i['max_agent_share']['mean']:.3f} t{args.steps} {f['max_agent_share']['mean']:.3f}")
    for m, sweep in results["conversion_sweep"].items():
        for r, s in sweep.items():
            f = s["final"]
            print(f"{m:22s} r_es={r}: pop {f['vp_gini_population']['mean']:.4f} active {f['vp_gini_active']['mean']:.3f} "
                  f"NC {f['nakamoto_coefficient']['mean']:.1f} econG {s['economic_gini_final']['mean']:.4f} "
                  f"part {s['participation']['mean']:.3f} coop {s['cooperation_change_pct']['mean']:+.2f} "
                  f"exec {s['executive_success']['mean']:.2f} cap {s['cap_binding_share']['mean']:.2f}")


if __name__ == "__main__":
    main()
