# Simulation model (`simulation-model/`)

Agent-based model of a MakerDAO-style governance pipeline: agents hold multiple “capitals,” vote through staged governance (signal → poll → executive), and interact with a treasury. The default calibration loads a **hybrid real-world dataset** from `simulation-data/` (see that folder’s `README.md` for data provenance and collection).

**Full model specification and calibration** (§1 model, §2 calibration): [`MODEL_SPECIFICATION_AND_CALIBRATION.md`](MODEL_SPECIFICATION_AND_CALIBRATION.md).

---

## What each folder is for

| Path | Role |
| --- | --- |
| **`src/`** | All Python code: `BlockchainSociety` model, agents, voting mechanisms, data loader, metrics, treasury, and experiment runners under `src/experiments/`. |
| **`simulation-data/`** | Inputs and refresh tooling. **`raw_makerdao_*`** files are source-aligned exports; **`sim_*`** CSVs plus **`sim_governance_config.yaml`** are what `SimulationDataset` loads. Scripts: `refresh_realworld_data.py`, `refresh_realworld_without_mkr_fetch.py`. Documentation: **`simulation-data/README.md`** (data contract, REAL vs PROXY, workflow). |
| **`reproducibility-package/`** | Tables and scripts tied to manuscript reproducibility (`data_sources.csv`, `parameter_table.csv`, `seed_log.csv`, preprocess/rebuild scripts). See **`reproducibility-package/README.md`**. |
| **`results/`** | Default output location for batch experiments (JSON/Markdown tables from robustness, comparisons, sensitivity, etc.). `run_scenarios` also writes here. |
| **`tests/`** | `pytest` tests for model components and metrics. |
| **`MODEL_SPECIFICATION_AND_CALIBRATION.md`** | Authoritative model and calibration write-up (state variables, equations, pipeline, reporting protocol, provenance); **§1** = model, **§2** = calibration. |
| **`requirements.txt`** | Python dependencies for this package. |

Caches such as `.pytest_cache/` or `.cache/` may appear locally; they are not part of the model specification.

---

## How the simulation works (execution model)

### 1) Configuration and data

- A run is defined by a **`ScenarioConfig`** (`src/config.py`): governance mechanism, seed, treasury and learning parameters, optional participation tweaks (campaigning, adaptive delegation), optional **`delegation_cap_fraction`**, optional Pareto override of token balances (`apply_capital_distribution`), etc.
- **`SimulationDataset`** (`src/data_loader.py`) reads **`simulation-data/sim_*.csv`** and **`sim_governance_config.yaml`**. It exposes proposals, delegations, governance YAML, per-proposal signal/poll/executive/risk/budget slices, delegate performance, surplus buffer series, and methods to build **`AgentState`** rows for all agents.

### 2) World object: `BlockchainSociety`

- **`BlockchainSociety`** (`src/model.py`) ties everything together:
  - Builds **`Treasury`** from scenario config.
  - Instantiates **`BlockchainAgent`** wrappers from dataset agent states; applies **delegation_map** so holders point at delegates and delegates know their delegators.
  - Cycles through **`sim_proposals.csv`** in order (with wrap-around).
  - For each active proposal, attaches **dataset rows** matching that `proposal_id`: signal request, governance poll, executive vote, risk vote, budget transfers.

### 3) Discrete time: one `step()` = one governance stage

The model does **not** advance “one full proposal” per step. Each call to **`step()`** runs **exactly one** of three stages, in fixed rotation:

1. **`signal`** — temperature-check style gate (optional dataset row `sim_signal_requests.csv`).
2. **`poll`** — main poll logic using `sim_governance_polls.csv` when present.
3. **`executive`** — final stage; may execute spending / risk effects using `sim_executive_votes.csv` and related rows.

So **three consecutive `step()` calls** complete one full **signal → poll → executive** lap for the **same** proposal (until it clears or fails).

**Stage behavior (summary):**

- **Signal:** draws stochastic votes using **social-weighted** influence (`social_capital` + `symbolic_capital`), compares support and participation to thresholds from **`proposal` settings** in `ScenarioConfig`. If the signal fails, the active proposal is cleared; poll/executive are skipped until the next proposal is activated at the next signal stage.
- **Poll:** uses **token / quadratic / reputation** weights via **`compute_voting_weights`** (`src/voting_mechanisms.py`), with optional **delegation cap**. Baselines come from the proposal and poll row and from **`participation_reference`** inside **`sim_governance_config.yaml`**. Pass requires support, participation (quorum), and **delegate support** thresholds.
- **Executive:** reuses poll outcomes as baselines, nudged by historical **`executed`** flag from data; passing leads to **`_execute_current_proposal()`**: treasury payouts, MKR minting into delegate/core-unit balances (via **`mkr_price`**), and optional **risk** adjustment to price. Then **delegate penalties** may apply using **`sim_delegate_performance`**, **adaptive delegation** may run if enabled, **surplus buffer** series can nudge treasury and price, and the active proposal is cleared.

### 4) Agents every step

After the governance stage logic, **`RandomActivation`** (`src/scheduler.py`) shuffles agents and each **`BlockchainAgent.step()`** (`src/agents.py`) runs: **economic → social → symbolic** capital conversion, then **habitus / cooperation** updates driven by **`behavior_signal`** (set from the latest vote outcome) and peer cooperation, with role- and age-dependent learning rates.

### 5) Metrics

Each `step()` appends to **`data_log`**: economic **Gini**, vote support and participation (on poll stages), **cooperation** mean, **executive_success**, **delegation_switches**, **top_delegate_share**, etc. Experiment scripts aggregate these over many runs/seeds and write JSON/Markdown under **`results/`**.

### 6) Scenarios and experiments

- **`DEFAULT_SCENARIOS`** in `src/config.py` names baseline setups (e.g. token-weighted vs quadratic vs reputation, campaigning variant).
- **`src/experiments/run_scenarios.py`** runs all default scenarios for a fixed number of steps.
- Other modules (`run_robustness.py`, `run_governance_comparison.py`, `run_sensitivity.py`, …) vary seeds, parameters, or mechanisms and save outputs to **`results/`**.

---

## Quick start

From the **`simulation-model`** directory (after `pip install -r requirements.txt`):

```bash
# Load data and run all default scenarios for 5 steps per scenario
python3 -m src.experiments.run_scenarios --data-root simulation-data --steps 5
```

For data refresh and REAL vs PROXY documentation, use **`simulation-data/README.md`**. For manuscript replay commands, use **`reproducibility-package/README.md`**.
