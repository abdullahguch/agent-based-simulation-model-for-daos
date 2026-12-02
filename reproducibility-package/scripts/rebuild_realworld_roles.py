"""Rebuild simulation-data role labels deterministically.

Role assignment rules:
- core_unit: agent_id in core_units.csv
- delegate: agent_id in delegate_performance.csv and not core_unit
- holder: all remaining agent_id values in sim_agents.csv universe
"""

from __future__ import annotations

from pathlib import Path
import argparse
import pandas as pd
import yaml


def rebuild_roles(data_root: Path) -> None:
    agents_path = data_root / "sim_agents.csv"
    delegate_perf_path = data_root / "delegate_performance.csv"
    core_units_path = data_root / "core_units.csv"
    governance_cfg_path = data_root / "sim_governance_config.yaml"

    agents = pd.read_csv(agents_path)
    delegate_perf = pd.read_csv(delegate_perf_path)
    core_units = pd.read_csv(core_units_path)

    all_ids = set(agents["agent_id"].astype(int))
    core_ids = set(core_units["agent_id"].astype(int))
    delegate_candidates = set(delegate_perf["agent_id"].astype(int))

    # Keep role labels mutually exclusive.
    delegate_ids = delegate_candidates - core_ids
    holder_ids = all_ids - delegate_ids - core_ids

    rebuilt = []
    for agent_id in sorted(all_ids):
        if agent_id in core_ids:
            role = "core_unit"
        elif agent_id in delegate_ids:
            role = "delegate"
        else:
            role = "holder"
        rebuilt.append({"agent_id": agent_id, "role": role})

    rebuilt_df = pd.DataFrame(rebuilt)
    rebuilt_df.to_csv(agents_path, index=False)

    with governance_cfg_path.open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    delegates_cfg = cfg.setdefault("delegates", {})
    delegates_cfg["addresses"] = sorted(delegate_ids)
    delegates_cfg["count"] = int(len(delegate_ids))
    delegates_cfg["coverage_pct"] = float(len(delegate_ids) / len(all_ids)) if all_ids else 0.0

    with governance_cfg_path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True)

    print("Rebuilt roles in sim_agents.csv")
    print(
        f"Counts -> holder: {len(holder_ids)}, delegate: {len(delegate_ids)}, core_unit: {len(core_ids)}, total: {len(all_ids)}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild role labels for simulation-data sim_agents.csv.")
    parser.add_argument(
        "--data-root",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "simulation-data",
        help="Path to simulation-model/simulation-data",
    )
    args = parser.parse_args()
    rebuild_roles(args.data_root)


if __name__ == "__main__":
    main()

