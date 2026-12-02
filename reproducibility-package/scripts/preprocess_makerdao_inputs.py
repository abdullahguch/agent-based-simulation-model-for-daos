"""Deterministic preprocessing scaffold for MakerDAO-style inputs.

This script standardizes raw CSV files into a reproducible schema.
It is intentionally conservative: no stochastic operations, explicit
column mapping, and stable sorting before write.
"""

from __future__ import annotations

from pathlib import Path
import argparse
import pandas as pd


REQUIRED_RAW = [
    "raw_makerdao_governance_polls.csv",
    "raw_makerdao_executive_votes.csv",
    "raw_makerdao_signal_requests.csv",
    "raw_makerdao_delegate_performance.csv",
    "raw_makerdao_budget_transfers.csv",
    "raw_makerdao_risk_votes.csv",
    "raw_makerdao_surplus_buffer.csv",
]


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Missing required raw file: {path}")
    return pd.read_csv(path)


def _safe_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def preprocess(raw_dir: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    for filename in REQUIRED_RAW:
        df = _read_csv(raw_dir / filename)

        if "proposal_id" in df.columns:
            df["proposal_id"] = df["proposal_id"].astype(str).str.strip()
        if "agent_id" in df.columns:
            df["agent_id"] = pd.to_numeric(df["agent_id"], errors="coerce").astype("Int64")

        numeric_candidates = [
            "support_ratio",
            "participation_rate",
            "delegate_support_ratio",
            "executed",
            "amount_dai",
            "old_value",
            "new_value",
            "buffer_dai",
            "missed_votes",
            "reputation_delta",
        ]
        df = _safe_numeric(df, numeric_candidates)

        sort_cols = [c for c in ["proposal_id", "agent_id"] if c in df.columns]
        if sort_cols:
            df = df.sort_values(sort_cols, kind="mergesort")

        out_path = out_dir / filename
        df.to_csv(out_path, index=False)
        print(f"Wrote {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Preprocess MakerDAO raw inputs deterministically.")
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "simulation-data",
        help="Directory containing MakerDAO CSV files.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "simulation-data",
        help="Directory for normalized output files.",
    )
    args = parser.parse_args()
    preprocess(args.raw_dir, args.out_dir)


if __name__ == "__main__":
    main()
