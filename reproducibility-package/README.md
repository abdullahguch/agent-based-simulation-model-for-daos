# Reproducibility Package

This package documents and executes the simulation workflow used in `Paper_Draft.md`.

## Contents

- `parameter_table.csv`: Full parameter inventory with provenance and fitting logic.
- `data_sources.csv`: Input dataset registry and source mapping.
- `seed_log.csv`: Random seeds and run schedules for reported experiments.
- `code_manifest.csv`: Code files used to generate reported outputs.
- `scripts/preprocess_makerdao_inputs.py`: Deterministic preprocessing script scaffold.
- `scripts/run_reproducibility.sh`: End-to-end command sequence for rerunning experiments.

## Reproduction Steps

1. Install dependencies:
   - `pip install -r ../requirements.txt`
2. Ensure simulation inputs exist in:
   - `../simulation-data/`
3. Run robustness experiment:
   - `python -m src.experiments.run_robustness --data-root ../simulation-data --steps 60 --n-runs 30 --base-seed 42`
4. Run governance comparison:
   - `python -m src.experiments.run_governance_comparison --data-root ../simulation-data --steps 60 --n-runs 20 --base-seed 100`

## Notes

- Seeds in `seed_log.csv` are fixed and should not be altered when reproducing manuscript results.
- For blinded review, this package contains file-level provenance and deterministic scripts, but no private credentials.
