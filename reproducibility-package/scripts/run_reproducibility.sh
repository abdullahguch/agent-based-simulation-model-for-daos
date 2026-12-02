#!/usr/bin/env bash
set -euo pipefail

# Run from simulation-model root.
python -m src.experiments.run_robustness \
  --data-root simulation-data \
  --steps 60 \
  --n-runs 30 \
  --base-seed 42

python -m src.experiments.run_governance_comparison \
  --data-root simulation-data \
  --steps 60 \
  --n-runs 20 \
  --base-seed 100

python -m src.experiments.run_power_decomposition \
  --data-root simulation-data \
  --steps 60 \
  --n-runs 20 \
  --base-seed 100

echo "Reproducibility run complete."
