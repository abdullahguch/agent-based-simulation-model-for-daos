# Model specification and calibration

This document is the **authoritative technical specification** for the MakerDAO-style agent-based governance model: state variables, voting weights, capital and habitus dynamics, staged governance, output metrics, statistical reporting, and calibration logic. **§1** (below) is the full model specification; **§2** is parameter provenance and fitting.

- Execution overview: [`README.md`](README.md)
- Data inputs: [`simulation-data/README.md`](simulation-data/README.md)
- Replication tables (`parameter_table.csv`, seeds): [`reproducibility-package/README.md`](reproducibility-package/README.md)

---

## 1. Full model specification

### 1.1 State Variables

Each agent _i_ has:

- Economic capital: `E_i`
- Cultural capital: `C_i`
- Social capital: `S_i`
- Symbolic capital: `Y_i`
- Cooperative orientation (habitus proxy): `H_i in [0,1]`
- Role: holder / delegate / core unit
- Delegation links: outgoing target and incoming delegators

System-level state includes treasury balance, proposal-stage variables, delegation map, and logged outcome series.

### 1.2 Initialization and Population

- Population size: `N=68,008`
- Role composition: 67,252 holders, 746 delegates, 10 core-unit leads
- Baseline economic distribution: Pareto (`alpha=1.5`, `scale=0.1`)
- Baseline governance type: token-weighted
- Treasury initialization: balance `1,000,000`, replenishment rate `0.9`
- Horizon: 60 steps per run

### 1.3 Voting-Weight Functions

For poll/executive stages:

- **Token-weighted:** `w_i = E_i`
- **Quadratic:** `w_i = sqrt(E_i)`
- **Reputation-based:** `w_i = 0.4*Y_i + 0.3*C_i + 0.2*min(S_i,1) + 0.1*min(E_i/100,1)`

**Implementation order: individual weighting before delegation aggregation.** All formulas are applied to each agent before delegation. For quadratic voting: (1) each agent receives `w_i = sqrt(E_i)`; (2) delegation transfers this already-dampened weight to the delegate, so final delegate weight is `sqrt(E_delegate) + Σ sqrt(E_j)` over delegators j. This order is confirmed in the voting-mechanism implementation module (`compute_voting_weights` computes individual weights before the delegation-transfer loop). The implication for interpretation is central: square-root damping reduces individual token-to-vote disproportionality, but delegates aggregating many delegators still accumulate very large total weight relative to non-delegating holders. Concentration is therefore delegation-architecture-driven rather than token-distribution-driven, explaining why changing weight formulas without changing delegation structure does not materially reduce VP Gini. This is the mechanistic basis for Section 5.8’s finding that VP Gini is invariant to Pareto-alpha variation under both token-weighted and quadratic mechanisms.

The weight vector `(0.4, 0.3, 0.2, 0.1)` encodes a deliberate normative design test: whether substantially reducing the direct influence of economic capital — assigned a 10% weight and capped at `min(E_i/100, 1)` — while elevating symbolic and cultural capital reduces governance concentration without execution-reliability loss. This is a researcher-specified choice, not a neutral default. The sensitivity of the headline concentration-reduction result to variation in this weight vector is reported in Section 5.6b, which tests five configurations ranging from E weight = 0.10 to E weight = 0.70. The finding persists across all configurations; the cap on the economic component is the primary structural mechanism.

Delegation transfers delegated weight from delegator to delegate before aggregation.

### 1.4 Capital Conversion and Learning Equations

Per-step conversion:

- `Delta(E->S)_i = min(E_i * r_es, 0.05)`, with `r_es=0.05`, efficiency `eta_es=0.8`
- `E_i(t+1) = E_i(t) - Delta(E->S)_i`
- `S_i(t+1) = S_i(t) + eta_es * Delta(E->S)_i - Delta(S->Y)_i`
- `Delta(S->Y)_i = min(S_i * r_sy, 0.05)`, with `r_sy=0.03`, efficiency `eta_sy=0.9`
- `Y_i(t+1) = Y_i(t) + eta_sy * Delta(S->Y)_i`

Habitus update:

- Effective learning rate:
  `lambda_i = lambda_0 * m_role(i) * age_decay^(age_i/12)`
  where `lambda_0=0.05`, role multipliers `{holder:1.0, delegate:0.7, core_unit:0.5}`, `age_decay=0.95`
- Update rule:
  `H_i(t+1) = clip(H_i(t) + lambda_i*reward_t + lambda_i*peer_weight*(H_bar_t - H_i(t)), 0, 1)`
  with `peer_weight=0.3`

### 1.5 Governance Pipeline and Update Order

Within each model step:

1. Determine stage (`signal`, `poll`, `executive`) by cyclical stage index.
2. Collect stage votes with baseline support/participation anchors and behavior-conditioned perturbations.
3. Apply stage thresholds:
    - Signal: support >=0.40 and participation >=0.20
    - Poll: approval >=0.50, quorum >=0.12, delegate support >=0.60
    - Executive: support >=0.60, quorum >=0.40, delegate support >=0.50
4. If executive passes, execute treasury allocation and update policy/economic state.
5. Apply agent updates (capital conversion + cooperative propensity learning) under random activation.
6. Record metrics (`Gini`, participation, vote success, executive success, cooperation).

### 1.6 Parameter Values and Sensitivity Ranges

Baseline parameter values are those listed above and in Section 4. Sensitivity tests perturb key parameters by plus/minus 5% and plus/minus 10% around baseline for:

- Learning parameters (`base_learning_rate`, `peer_influence_weight`)
- Conversion parameters (`economic_to_social_rate`, `social_to_symbolic_rate`, efficiencies)
- Governance thresholds (signal/poll/executive thresholds and quorum)
- Treasury and participation boost parameters
- Initial distribution shape (`Pareto alpha`)

### 1.7 Statistical Reporting Protocol

- Baseline robustness: 30 runs (multi-seed), report mean/SD/median/IQR/95% CI.
- Mechanism comparison: 20 runs per scenario, pairwise versus baseline.
- Inference: Welch t-test + Mann-Whitney U, Bonferroni-adjusted alpha 0.0125.
- Effect sizes: Cohen's d and Cliff's delta.

### 1.8 Verification and Validation Checklist

- **Verification:** bounded-state invariants, capital non-negativity, delegation conservation, seed-logged reproducibility, stage transition consistency.
- **Validation:** qualitative/quantitative fit to Maker-like stylized facts (concentration, participation stratification, post-filter execution reliability), with explicit gap reporting.

---

## 2. Calibration: parameter provenance and fitting logic

### 2.1 Calibration Objectives and Hierarchy

Calibration follows a two-layer objective:

1. **Structural alignment:** reproduce institutional structure visible in Maker-like governance (role composition, staged voting pipeline, delegation transfer, treasury payout channels).
2. **Behavioral plausibility:** reproduce stylized output patterns (concentrated influence, role-stratified participation, high executive pass rates conditional on upstream filtering).

Parameter assignment follows a documented hierarchy:

- **Tier A (directly anchored):** role counts, governance stage thresholds, delegation mechanics, treasury initialization.
- **Tier B (empirically patterned):** initial capital distributions and participation anchors derived from observed MakerDAO-like distributions.
- **Tier C (latent/theory-informed):** learning, conversion, and multi-capital weighting coefficients, tuned to remain within plausibility envelopes and then stress-tested.

### 2.2 Parameter Provenance Table

The full machine-readable table is provided in `parameter_table.csv` in the replication package. Each row records:

- parameter name and symbol
- baseline value and tested range
- unit/domain constraints
- code location (file/function)
- provenance class (A/B/C)
- empirical source(s) or theoretical rationale
- fitting target and acceptance criterion

### 2.3 Fitting Logic by Parameter Family

**(a) Structural governance parameters**

- Signal/poll/executive thresholds are set from observed Maker-like governance rule structure and then verified by stage-transition consistency checks.
- Acceptance logic: preserve high executive pass rates only after filtering, not through unconditional permissiveness.

**(b) Capital distribution and role initialization**

- Economic capital is initialized via Pareto-distributed token holdings (`alpha=1.5`, `scale=0.1`) to match concentrated-holder stylized facts.
- Role shares (67,252 holders / 746 delegates / 10 core unit leads; N=68,008) are loaded directly from `agents.csv` in the replication package, where roles are assigned deterministically from the refreshed delegate registry and the core-unit mapping. All results reported in this paper use the real-world-calibrated population.
- Acceptance logic: baseline runs should reproduce persistent inequality and role-stratified participation.

**(c) Conversion and learning dynamics (latent)**

- Economic-to-social and social-to-symbolic rates/efficiencies are set to produce gradual, not explosive, trajectory shifts over 60 cycles.
- Habitus learning parameters (`lambda_0`, role multipliers, age decay, peer influence) are calibrated for bounded adaptation with heterogeneity across roles.
- Acceptance logic: cooperation shifts remain moderate and sensitive to learning-rate perturbation rather than dominating all outcomes.

**(d) Reputation-mechanism coefficients**

- Reputation voting weights `(0.4, 0.3, 0.2, 0.1)` for symbolic/cultural/social/economic capital encode the intended normative design test: whether reducing direct token primacy lowers governance concentration while preserving reliability.
- Acceptance logic: inequality metrics must improve materially relative to token baseline without violating execution-reliability threshold.

### 2.4 Justification of Latent-Construct Coefficients

Because symbolic capital, social conversion, and cooperative orientation are latent constructs, coefficients are justified on three grounds:

1. **Theoretical consistency:** coefficients preserve the ordinal expectations that Bourdieu’s framework motivates — specifically, that conversion pathways run from economic toward social toward symbolic capital, that each conversion incurs efficiency costs, and that non-economic capital can mediate governance influence without fully erasing economic advantages. This does not claim to replicate Bourdieu’s field-mediated conversion process; it claims to preserve its directional and hierarchical logic in a computationally tractable form.
2. **Behavioral plausibility:** coefficients avoid unrealistic one-step convergence or collapse.
3. **Robustness discipline:** directional findings must persist under plus/minus perturbation bands; coefficients are not accepted solely on single-run fit.

### 2.5 Residual Calibration Uncertainty

Calibration uncertainty is explicitly retained rather than hidden. The model therefore supports comparative institutional reasoning (direction and magnitude classes under bounded assumptions), not point-forecast claims about all DAOs or all blockchain-mediated societies.
