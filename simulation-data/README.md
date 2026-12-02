# MakerDAO Real Data Collection Guide (Executable v2)

This file is **`simulation-model/simulation-data/README.md`**. It is aligned with the current `simulation-model` file structure and schemas, and is the **single** place for collection procedures, schemas, workflow commands, and the REAL vs PROXY distinction (formerly a separate cheat sheet).

## Scope

- Primary purpose: collect real MakerDAO-style data for **empirical validation**.
- Current model runtime uses `simulation-data/` by default.
- Real-world and hybrid calibration data are stored in `simulation-model/simulation-data/` and consumed directly by the simulation runtime.
- Important: some runtime fields are documented proxies because certain governance variables are not published as complete machine-readable historical series. Where direct retrieval is not possible, proxy construction logic is explicitly documented.

---

## REAL vs PROXY (quick reference)

Column-level breakdowns for every file are in **§3.5**. This section is the short version.

### Definitions

- **REAL:** directly pulled or parsing-stable fields from external sources (Maker voting APIs, forum metadata, executive markdown records).
- **PROXY:** derived, mapped, normalized, imputed, or synthesized fields added for simulation compatibility.

### How to use this in writing

- Rely on **`raw_makerdao_*`** artifacts for **empirical grounding** (what the sources actually show, plus documented transforms).
- Treat **`sim_*`** artifacts as **hybrid calibration inputs** (real signals plus simulation-facing remaps and fillers).
- Do **not** imply a full historical replay driven only from runtime `sim_*` proxies.

### Citation-ready sentence

> The simulation-data package combines direct MakerDAO observations with documented proxy reconstruction for simulation compatibility; empirical validation claims rely on source-linked `raw_makerdao_*` fields, while runtime counterfactual experiments rely on the hybrid calibration layer.

---

## 1) Folder Contract (Must Follow)

Use this exact path for simulation-ready inputs:

- Data folder: `simulation-model/simulation-data/`

Do not rename files; the simulation loader expects exact filenames.

---

## 2) Required Raw Files and Exact Schemas

Create the following files in `simulation-model/simulation-data/` with these exact columns.

### 2.1 Governance Polls

**File:** `raw_makerdao_governance_polls.csv`  
**Required columns:**

- `poll_id` (string)
- `proposal_id` (string)
- `support_ratio` (float, 0-1)
- `participation_rate` (float, 0-1)
- `delegate_support_ratio` (float, 0-1, optional but recommended)
- `delegate_support_ratio_confidence` (string: `high`/`low`/`unknown`, recommended)

### 2.2 Executive Votes

**File:** `raw_makerdao_executive_votes.csv`  
**Required columns:**

- `exec_id` (string)
- `proposal_id` (string)
- `delay_days` (int)
- `executed` (0 or 1)

### 2.3 Signal Requests

**File:** `raw_makerdao_signal_requests.csv`  
**Required columns:**

- `signal_id` (string)
- `topic` (string)
- `support_ratio` (float, 0-1)
- `status` (string)
- `linked_proposal_id` (string)

### 2.4 Delegate Performance

**File:** `raw_makerdao_delegate_performance.csv`  
**Required columns:**

- `agent_id` (int; internal mapped ID)
- `participation_rate` (float, 0-1)
- `missed_votes` (int)
- `reputation_delta` (float, usually -0.1 to 0.1 proxy scale)

### 2.5 Budget Transfers

**File:** `raw_makerdao_budget_transfers.csv`  
**Required columns:**

- `proposal_id` (string)
- `recipient_role` (`delegate` or `core_unit`)
- `amount_dai` (float)

### 2.6 Risk Votes

**File:** `raw_makerdao_risk_votes.csv`  
**Required columns:**

- `vote_id` (string)
- `proposal_id` (string)
- `parameter` (string)
- `old_value` (float)
- `new_value` (float)
- `result` (string)

### 2.7 Surplus Buffer

**File:** `raw_makerdao_surplus_buffer.csv`  
**Required columns:**

- `date` (ISO date string)
- `buffer_dai` (float)

---

## 3) Where to Actually Get the Data

Collect a fixed window first (recommended: last 12 months for governance files), then populate the raw CSVs.

### 3.1 Primary source map (manual + export friendly)

| Raw file                            | Primary source URL                                                                                                      | What to extract                                                                                                  |
| ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `raw_makerdao_governance_polls.csv`     | [https://vote.makerdao.com/polling](https://vote.makerdao.com/polling)                                                  | Poll id, linked proposal id (or create stable local id), support %, participation %, delegate support % if shown |
| `raw_makerdao_executive_votes.csv`      | [https://vote.makerdao.com/executive](https://vote.makerdao.com/executive)                                              | Executive id, linked proposal id, delay days, executed flag                                                      |
| `raw_makerdao_signal_requests.csv`      | [https://forum.makerdao.com](https://forum.makerdao.com) (search tags/categories for signal requests)                   | Signal id, topic, support %, status, linked proposal id                                                          |
| `raw_makerdao_delegate_performance.csv` | [https://vote.makerdao.com/delegates](https://vote.makerdao.com/delegates)                                              | Delegate participation %, missed votes (if available), and a reputation delta proxy you define consistently      |
| `raw_makerdao_budget_transfers.csv`     | [https://forum.makerdao.com/c/core-units/41](https://forum.makerdao.com/c/core-units/41) plus approved budget proposals | Proposal id, recipient role (`delegate`/`core_unit`), approved DAI amount                                        |
| `raw_makerdao_risk_votes.csv`           | [https://vote.makerdao.com/polling](https://vote.makerdao.com/polling) (risk-related polls)                             | Vote id, proposal id, parameter, old value, new value, result                                                    |
| `raw_makerdao_surplus_buffer.csv`       | [https://makerburn.com/](https://makerburn.com/) (surplus/treasury charts)                                              | Date and surplus buffer (DAI) time series                                                                        |
| `raw_makerdao_mkr_holder_balances.csv`  | [https://api.covalenthq.com/](https://api.covalenthq.com/) token-holders endpoint (`token_holders_v2`)                 | Address-level MKR balances at monthly block snapshots (60-month series)                                          |
| `raw_makerdao_mkr_distribution_summary.json` | derived from `raw_makerdao_mkr_holder_balances.csv`                                                                       | Monthly holder count, Gini, top-share metrics, and latest snapshot summary                                       |

### Practical collection method by file

#### `raw_makerdao_governance_polls.csv`

1. Open [Maker Governance - Polling](https://vote.makerdao.com/polling) and click **Load More Polls** until your date window is covered.
2. For each poll card, capture `poll_id`, title/topic, posted date; click **View Details**.
3. From details, record support/participation/delegate support (if displayed).
4. Convert percentages to ratios in `[0,1]`; save with required columns.

##### Automated extraction log (how current file was generated)

The current `simulation-model/simulation-data/raw_makerdao_governance_polls.csv` was generated by API-based extraction with this pipeline:

1. Poll list source (pagination):
    - `https://vote.makerdao.com/api/sky/polls?pageSize=5&page={page}`
    - Use `paginationInfo.numPages` to iterate all pages.
2. Date filter:
    - Keep polls with `startDate >= now_utc - 365 days` (rolling 12-month window).
3. Poll tally source (per poll):
    - `https://vote.makerdao.com/api/sky/polls/tally/{poll_id}?network=mainnet`
4. Delegate registry source:
    - `https://vote.makerdao.com/api/delegates/v2?network=mainnet&pageSize=200&page={page}&includeExpired=true&orderBy=randomScore&orderDirection=desc&delegateType=all`
    - Build candidate delegate address set from both `address` and `voteDelegateAddress`.
5. Column computation rules used:
    - `poll_id`: API `pollId`
    - `proposal_id`: `POLL_{poll_id}` (stable local ID)
    - `support_ratio`: winner support / total support from `results` and `totalSkyParticipation`
    - `participation_rate`: proxy used in current file = `numVoters / max(numVoters in selected 12-month window)`
    - `delegate_support_ratio`: among matched delegate addresses only:
        - numerator = matched delegate weight voting for winner option
        - denominator = total matched delegate weight in poll
    - `delegate_support_ratio_confidence`:
        - `low`: non-empty ratio from heuristic address matching
        - `unknown`: no reliable delegate mapping
6. Output sort:
    - Descending by `poll_id`.
7. Verification artifact:
    - `simulation-model/simulation-data/RAW_DATA_QUALITY_SNAPSHOT.md`
    - Contains row-level validation decisions for non-`unknown` entries.

##### Re-run checklist for reproducible backfill

1. Fix a run date and write it to notes (because 12-month rolling window changes over time).
2. Re-run extraction using the same endpoints and formulas listed above.
3. Record:
    - total rows written
    - count of non-empty `delegate_support_ratio`
    - confidence counts (`low`/`unknown`)
4. Save or update `raw_makerdao_governance_polls_validation_notes.md` with any confidence reclassification.

##### Why `delegate_support_ratio` is often missing in automated pulls

- Public poll tally endpoints usually expose voter addresses and vote weights, but they do not always expose a stable delegate label for each voter.
- Delegate directory endpoints may use different address fields over time, and one-to-one linkage can be incomplete for older polls.
- Because of this, automatic extraction can leave many rows blank for `delegate_support_ratio`.

##### Gold-standard extraction for `delegate_support_ratio`

1. Fetch poll-level vote records (`voter`, `skySupport`, `ballot`) for each `poll_id`.
2. Build a time-aware delegate registry snapshot around each poll date (delegate profile address + vote delegate address).
3. Match voters to delegates using deterministic address normalization.
4. Compute:
    - numerator = delegate vote weight supporting winning option
    - denominator = total delegate vote weight in that poll
    - `delegate_support_ratio = numerator / denominator`
5. Set `delegate_support_ratio_confidence`:
    - `high`: direct, date-consistent delegate mapping verified
    - `low`: heuristic mapping used (partial or ambiguous linkage)
    - `unknown`: no reliable mapping

#### `raw_makerdao_executive_votes.csv`

1. Open [Maker Governance - Executive](https://vote.makerdao.com/executive).
2. List executive proposals in your date window and open details.
3. Record `exec_id`, linked `proposal_id`, delay (days), and whether it executed (`1`) or not (`0`).
4. Save using the template schema.

##### Automated extraction log (how current file was generated)

The current `simulation-model/simulation-data/raw_makerdao_executive_votes.csv` is generated from a combined executive pull (Sky + legacy API) with deterministic mapping:

1. Executive list sources:
    - `https://vote.makerdao.com/api/sky/executives?pageSize=5&page={page}` (primary recent history)
    - `https://vote.makerdao.com/api/executive?pageSize=20&page={page}` (supplemental older history)
2. Pagination:
    - Iterate pages until empty response for both endpoints.
3. Date window rule:
    - Prefer rolling 12 months (`365d`), but expand window (`540d`, `730d`, `1095d`) if needed to satisfy minimum sample size.
4. Field mapping rules used:
    - `exec_id` <- `key`
    - `proposal_id` <- `spellData.executiveHash` (fallback: `address`, then `key`)
    - `delay_days` <- `round((spellData.eta - date) / 86400)`
    - `executed` <- `1` if `spellData.hasBeenCast == true`, else `0`
5. Output order:
    - Descending by `date` (most recent first).

##### Re-run checklist for reproducible backfill

1. Fix and note run date/time (rolling window is time-dependent).
2. Pull from both endpoints above with pagination until empty.
3. If rows are below minimum sample size, expand window beyond 12 months as documented.
4. Validate:
    - no blank cells in `exec_id`, `proposal_id`, `delay_days`, `executed`
    - `executed` values are only `0` or `1`
    - `delay_days` is non-negative integer
5. Save in `simulation-model/simulation-data/raw_makerdao_executive_votes.csv`.

#### `raw_makerdao_signal_requests.csv`

1. Open [Maker Governance Forum](https://forum.makerdao.com/) and filter signal-request/governance-intent threads.
2. For each signal item in scope, record `signal_id`, `topic`, `status`, and linked `proposal_id`.
3. If support is shown as percent, convert to ratio and store as `support_ratio`.
4. Keep status labels consistent (for example, `Accepted`/`Rejected`).

##### Automated extraction log (how current file was generated)

The current `simulation-model/simulation-data/raw_makerdao_signal_requests.csv` was generated from forum latest-topic JSON with heuristic keyword filtering:

1. Source endpoint:
    - `https://forum.makerdao.com/latest.json?page={page}`
2. Date filter:
    - Keep topics with `created_at >= now_utc - 365 days`.
3. Signal/RFC candidate filter (title or tags, case-insensitive):
    - `temperature check`
    - `signal request`
    - `executive inclusion`
    - `request for comment`
    - `rfc`
4. Field mapping rules used:
    - `signal_id` <- `SIGNAL_{topic_id}`
    - `topic` <- forum topic title
    - `status` <- `Closed` if `closed=true`, else `Open`
    - `linked_proposal_id` <- `FORUM_TOPIC_{topic_id}` (stable local link ID when direct governance proposal mapping is unavailable)
    - `support_ratio` <- left blank when no reliable machine-readable poll/result ratio is available from accessible endpoints

##### Important limitation for `support_ratio`

- In this environment, many forum detail endpoints (`/t/{id}.json`, search/tag APIs) are intermittently restricted (HTTP 403), so poll-result extraction for support percentages is not consistently available.
- Therefore, `support_ratio` can remain empty unless manually verified from visible forum poll widgets or an alternative export source.

##### Re-run checklist for reproducible backfill

1. Re-run latest-topic crawl with the same keyword list and 12-month cutoff.
2. Record:
    - total matched topic count
    - count of blank `support_ratio`
3. If manual support percentages are added later, document source links and conversion rule (`%` to `[0,1]`) in validation notes.

#### `raw_makerdao_delegate_performance.csv`

1. Open [Maker Governance - Delegates](https://vote.makerdao.com/delegates).
2. Capture active delegates in your window and collect participation-related metrics.
3. Map each delegate to internal `agent_id` (stable mapping file or index map).
4. Populate `participation_rate`, `missed_votes` (or consistent proxy), and a documented `reputation_delta` proxy.

##### Automated extraction log (how current file was generated)

The current `simulation-model/simulation-data/raw_makerdao_delegate_performance.csv` was generated from the delegates API:

1. Source endpoint:
    - `https://vote.makerdao.com/api/delegates/v2?network=mainnet&pageSize=200&page=1&includeExpired=true&orderBy=randomScore&orderDirection=desc&delegateType=all`
2. Delegate set:
    - Iterate pages (`page=1,2,...`) while `hasNextPage=true`; aggregate all returned `delegates`.
    - Deterministic ordering by `voteDelegateAddress` (then `name`) before assigning IDs.
3. Field mapping and proxy rules:
    - `agent_id` <- sequential integer starting at 1 (after deterministic sort)
    - `participation_rate` <- parse `combinedParticipation` percent to ratio in `[0,1]`
        - fallback: if combined is not available, use average of available `pollParticipation` and `executiveParticipation`
    - `missed_votes` (proxy) <- `round((1 - participation_rate) * 100)`
    - `reputation_delta` (proxy, documented scale) <-
        - base: `(participation_rate - 0.5) * 0.16`
        - status bias: `+0.02` if `status == aligned`, else `-0.02`
        - clamp to `[-0.1, 0.1]`
4. Output:
    - Save `agent_id,participation_rate,missed_votes,reputation_delta` only.

##### Re-run checklist for reproducible backfill

1. Pull delegates from the same endpoint and keep deterministic sort rule unchanged.
2. Recompute all proxy columns with the same formulas.
3. Validate:
    - no blank cells
    - `participation_rate` in `[0,1]`
    - `missed_votes` integer and non-negative
    - `reputation_delta` in `[-0.1,0.1]`

#### `raw_makerdao_budget_transfers.csv`

1. Use [Core Units forum category](https://forum.makerdao.com/c/core-units/41) and approved governance records.
2. Identify proposals with explicit budget/transfer decisions.
3. Record `proposal_id`, `recipient_role` (`delegate` or `core_unit`), and approved `amount_dai`.
4. Exclude rows where approved amount is unknown.

##### Automated extraction log (how current file was generated)

The current `simulation-model/simulation-data/raw_makerdao_budget_transfers.csv` was generated by parsing approved executive markdown sources:

1. Executive metadata source:
    - `https://vote.makerdao.com/api/sky/executives?pageSize=20&page=1`
2. Proposal document source:
    - For each executive, fetch `proposalLink` (raw markdown in `sky-ecosystem/executive-votes` repository).
3. Date scope:
    - Keep executives in the last 12 months (`date >= now_utc - 365 days`).
4. Extraction scope:
    - Parse `## Executive Summary` bullet lines.
    - Extract amounts using `USDS`/`DAI` regex (including `million`/`billion` scales).
5. Classification rules:
    - `recipient_role = delegate` if bullet contains terms such as:
        - `delegate compensation`, `aligned delegate`, `ranked delegate`, `ad compensation`
    - `recipient_role = core_unit` if bullet contains terms such as:
        - `atlas core development`, `core atlas development`, `core council`, `core development`
        - `project funding`, `foundation grant`, `budget transfer`, `integration boost multisig`
6. Field mapping:
    - `proposal_id` <- `spellData.executiveHash`
    - `recipient_role` <- rule-based classification above
    - `amount_dai` <- extracted USDS/DAI numeric amount (USDS treated as DAI-denominated for this dataset)
7. De-duplication:
    - Remove exact duplicates on (`proposal_id`, `recipient_role`, `amount_dai`).

##### Re-run checklist for reproducible backfill

1. Pull current executive list and linked markdowns with the same date window.
2. Re-run the same regex and keyword classification rules.
3. Validate:
    - `recipient_role` only in `{delegate, core_unit}`
    - `amount_dai` positive numeric
    - no blank cells
4. If classification is ambiguous, keep row out and document exclusion in notes.

#### `raw_makerdao_risk_votes.csv`

1. In [Polling](https://vote.makerdao.com/polling), filter risk-parameter related polls.
2. Open each risk poll details and note parameter change values.
3. Record `vote_id`, `proposal_id`, `parameter`, `old_value`, `new_value`, and `result`.
4. Keep numeric units consistent across all rows for each parameter.

##### Automated extraction log (how current file was generated)

The current `simulation-model/simulation-data/raw_makerdao_risk_votes.csv` was generated from executive proposal markdowns, not directly from poll pages, because poll endpoints usually expose only binary options (`Yes/No/Abstain`) without machine-readable old/new parameter values.

1. Executive metadata source:
    - `https://vote.makerdao.com/api/sky/executives?pageSize=20&page=1`
2. Proposal text source:
    - Per executive `proposalLink` (raw markdown files in `sky-ecosystem/executive-votes`).
3. Date filter:
    - Keep executives in the last 12 months (`date >= now_utc - 365 days`).
4. Extraction rule:
    - Parse markdown lines containing `from <old> to <new>` numeric patterns.
    - Extract `old_value` and `new_value` (percent signs removed; comma separators normalized).
5. Parameter labeling:
    - Use keyword mapping (for example: stability fee, liquidation ratio, liquidation penalty, surplus buffer splitter, debt ceiling, vault fee, threshold).
    - Fallback to local section heading text when no specific keyword match exists.
6. Output mapping:
    - `vote_id`: deterministic local ID (`RISK_0001`, ...)
    - `proposal_id`: `spellData.executiveHash`
    - `result`: `Passed` if `hasBeenCast=true`, else `Failed`

##### Important limitation

- This dataset represents risk-relevant **parameter-change records in approved executive spells**.
- It is not a full replay of all poll-stage risk discussions, because old/new values are typically not published as structured fields in polling API responses.

##### Re-run checklist for reproducible backfill

1. Pull current executive list and markdown links with the same 12-month filter.
2. Re-run `from <old> to <new>` extraction and the same parameter keyword map.
3. Validate:
    - all numeric fields parse correctly
    - no blank required columns
    - `result` in `{Passed, Failed}`
4. Keep unit conventions consistent per parameter family (percentage-point style values in current file).

#### `raw_makerdao_surplus_buffer.csv`

1. Open [MakerBurn](https://makerburn.com/) and locate surplus buffer / treasury history charts.
2. Export data if available; otherwise sample consistent periodic points (recommended weekly).
3. Record ISO `date` and `buffer_dai`.
4. Ensure at least 26 points for one-year weekly coverage.

##### Automated extraction log (how current file was generated)

The current `simulation-model/simulation-data/raw_makerdao_surplus_buffer.csv` was generated as a weekly time series of the **Surplus Buffer parameter (`vow.hump`)**, reconstructed from executed executive proposals:

1. Executive metadata source:
    - `https://vote.makerdao.com/api/sky/executives?pageSize=20&page=1`
2. Proposal text source:
    - Per executive `proposalLink` markdown from `sky-ecosystem/executive-votes`.
3. Date scope:
    - Last 12 months (`date >= now_utc - 365 days`), only executed proposals (`hasBeenCast=true`).
4. Change extraction rule:
    - Parse lines referencing `vow.hump` / `Surplus Buffer` with explicit `from X ... to Y ...` pattern.
    - Normalize `million`/`billion` units into raw DAI values.
5. Weekly series construction:
    - Use earliest parsed `old` value as baseline at window start.
    - Apply parsed changes on their proposal dates.
    - Forward-fill stepwise value at 7-day intervals through window end.
6. Output:
    - `date` (ISO)
    - `buffer_dai` (numeric DAI-denominated parameter value)

##### Important interpretation note

- This file currently tracks the **configured Surplus Buffer threshold parameter** (`vow.hump`) over time, not the continuously fluctuating real-time system surplus balance.
- If balance-level history is required, use a dedicated on-chain analytics source and document the endpoint/query used.

##### Re-run checklist for reproducible backfill

1. Re-pull executive metadata and markdown links with the same 12-month filter.
2. Re-run the same `from -> to` parsing and unit normalization logic.
3. Rebuild weekly forward-filled series with unchanged baseline rule.
4. Validate:
    - no blank cells
    - at least 26 points
    - monotonically increasing dates

### 3.2 If portal pages are incomplete

Use Dune and public dashboards as fallback:

1. Open [https://dune.com/](https://dune.com/)
2. Search terms:
    - `"maker governance polls"`
    - `"maker executive"`
    - `"mkr holders"`
    - `"maker surplus buffer"`
3. Export CSV from a query that clearly matches your selected date window.
4. Record the query URL in your notes for reproducibility.

### 3.3 Exact transformation rules before saving

- Convert percentages from `[0,100]` to ratios `[0,1]` for:
    - `support_ratio`
    - `participation_rate`
    - `delegate_support_ratio`
- For API extraction, document the `participation_rate` denominator explicitly (current file uses `numVoters / max(numVoters in-window)` proxy).
- If `delegate_support_ratio` is empty, set `delegate_support_ratio_confidence` to `unknown`.
- Set `executed` strictly to `0/1`.
- Keep `proposal_id` formatting consistent across all files.
- Keep dates in ISO format (`YYYY-MM-DD`) for `raw_makerdao_surplus_buffer.csv`.

### 3.4 Minimum per-file sample size (recommended)

- `raw_makerdao_governance_polls.csv`: >=30 rows
- `raw_makerdao_executive_votes.csv`: >=20 rows
- `raw_makerdao_signal_requests.csv`: >=20 rows
- `raw_makerdao_delegate_performance.csv`: >=25 delegates
- `raw_makerdao_budget_transfers.csv`: >=15 rows
- `raw_makerdao_risk_votes.csv`: >=10 rows
- `raw_makerdao_surplus_buffer.csv`: >=26 weekly points

### 3.5 Simulation-compatible supplemental files (generated for runtime)

The following `sim_*` files were additionally generated in `simulation-model/simulation-data/` to satisfy full simulation runtime requirements (consumed by `SimulationDataset` alongside `sim_governance_config.yaml`).

These files are not direct one-to-one downloads from a single endpoint; they are built from a mix of online sources and documented proxy rules.

#### `sim_agents.csv`
- **Primary sources:** delegate addresses from `https://vote.makerdao.com/api/delegates/v2?...`, poll-voter addresses from `/api/sky/polls/tally/{poll_id}`, and latest-month addresses from `raw_makerdao_mkr_holder_balances.csv`.
- **Construction rule:** unique address universe -> deterministic `agent_id`; role assignment:
  - `core_unit`: selected top addresses used for core-unit proxy set
  - `delegate`: addresses present in delegate registry
  - `holder`: remaining addresses

#### `sim_token_holders.csv`
- **Primary sources:** latest monthly MKR holder snapshot (`raw_makerdao_mkr_holder_balances.csv`) for balances.
- **Construction rule:** `balance` is taken directly from snapshot for addresses present in holder data; addresses absent from holder snapshot use runtime fallback proxy; `delegate` field populated from generated delegation mapping.

#### `sim_expertise.csv`
- **Primary sources:** activity intensity from poll voting frequency + role from `sim_agents.csv`.
- **Construction rule:** score proxy in `[0,1]` computed from role and vote activity; `expertise_level` bucketed as `low`/`medium`/`high`.

#### `sim_reputation.csv`
- **Primary sources:** vote activity + role (delegate/core/holder).
- **Construction rule:** `reputation_score` proxy mapped to `[0,100]` with higher baseline for governance-active and delegate/core-unit actors.

#### `sim_delegation.csv`
- **Primary sources:** delegate registry `delegatorCount` and generated holder set.
- **Construction rule:** holders assigned to delegates deterministically using `delegatorCount` quotas; `amount` set as balance-based proxy share.

#### `sim_social_network.csv`
- **Primary sources:** generated delegation links + co-voting behavior from poll tallies.
- **Construction rule:** weighted undirected edges from:
  - delegation relationships (high weight baseline)
  - repeated co-participation/co-voting pairs (activity-based weights)

#### `sim_voting_history.csv`
- **Primary sources:** `votesByAddress` from `https://vote.makerdao.com/api/sky/polls/tally/{poll_id}?network=mainnet`.
- **Construction rule:** each vote mapped to `proposal_id`, `agent_id`, `choice` (`for`/`against`/`abstain`), and `weight`.

#### `sim_proposals.csv`
- **Primary sources:** `sim_governance_polls.csv` (real), plus linkage to `sim_risk_votes.csv` and `sim_budget_transfers.csv`.
- **Construction rule:** one proposal per poll (`proposal_id = POLL_{poll_id}`); `type` inferred (`risk`/`treasury`/`governance`) from linked datasets + title keywords; `quality` and some fields are deterministic proxies.

#### `sim_core_units.csv`
- **Primary sources:** delegate/address universe and budget context.
- **Construction rule:** small deterministic core-unit subset with normalized proxy `weight` for treasury distribution logic.

#### `sim_treasury.csv`
- **Primary sources:** `sim_surplus_buffer.csv`.
- **Construction rule:** weekly `balance` derived from buffer series; `inflow`/`outflow` from period-to-period delta decomposition.

#### `sim_governance_config.yaml`
- **Primary sources:** participation statistics from `sim_governance_polls.csv` + generated delegate coverage.
- **Construction rule:** runtime config with calibrated references (`participation_reference.mean/std`) and delegate support threshold preserved for model compatibility.

##### Important limitation (supplemental files)
- These supplemental runtime files are **hybrid reconstructions** (real + proxy), not pure archival exports.
- Keep this distinction explicit in manuscript wording and validation notes.

##### Explicit REAL vs PROXY mapping (supplemental runtime files)

`REAL` = directly pulled/parsed from external source fields.  
`PROXY` = derived, inferred, mapped, or imputed for simulation compatibility.

| File | REAL fields | PROXY fields |
| --- | --- | --- |
| `sim_agents.csv` | none (address universe comes from real endpoints) | `agent_id`, `role` assignment (`holder`/`delegate`/`core_unit`) |
| `sim_token_holders.csv` | address-level MKR balances from latest holder snapshot (`raw_makerdao_mkr_holder_balances.csv`) | `agent_id`, `delegate` mapping, fallback balance for non-holder snapshot addresses |
| `sim_expertise.csv` | none | `expertise_level`, `score` |
| `sim_reputation.csv` | none | `reputation_score` |
| `sim_delegation.csv` | delegate-side `delegatorCount` signal | `delegator`, `delegate`, `amount` (quota + balance-based assignment) |
| `sim_governance_polls.csv` | poll-level tallies carried from `raw_makerdao_governance_polls.csv` | runtime copy aligned to loader; `delegate_support_ratio_confidence` omitted when written for runtime |
| `sim_signal_requests.csv` | signal-stage metadata from raw layer | `linked_proposal_id` remapped into shared runtime `POLL_*` proposal keyspace |
| `sim_executive_votes.csv` | executive metadata from raw layer | `proposal_id` remapped into shared runtime proposal keyspace |
| `sim_risk_votes.csv` | risk vote records from raw layer | `proposal_id` remapped into shared runtime proposal keyspace |
| `sim_budget_transfers.csv` | payout lines derived from executive docs (raw layer) | `proposal_id` remapped into shared runtime proposal keyspace |
| `sim_delegate_performance.csv` | delegate dashboard signals from raw layer | copied/realigned for runtime consumption (no separate proxy column set) |
| `sim_surplus_buffer.csv` | surplus buffer parameter series from raw layer | copied for runtime consumption (same weekly reconstruction as raw) |
| `sim_social_network.csv` | none | `agent_source`, `agent_target`, `weight` (delegation + co-voting graph synthesis) |
| `sim_voting_history.csv` | vote-level `voter`, `ballot`, `skySupport` from tally endpoint | `agent_id` remap, `choice` label mapping (`for`/`against`/`abstain`) |
| `sim_proposals.csv` | `proposal_id` (from real polls), `support_ratio` baseline | `type`, `policy`, `amount`, `outcome`, `quality` |
| `sim_core_units.csv` | none | `unit_id`, `agent_id` subset choice, `weight` |
| `sim_treasury.csv` | `date` and base level from surplus buffer series | `inflow`, `outflow` (delta decomposition), runtime `balance` shaping |
| `sim_governance_config.yaml` | participation moments from real poll distribution | delegate list truncation, some runtime constants/calibration values |

##### Explicit REAL vs PROXY mapping (already-collected MakerDAO files)

| File | REAL fields | PROXY fields |
| --- | --- | --- |
| `raw_makerdao_governance_polls.csv` | `poll_id`, `proposal_id`, `support_ratio`, `numVoters`-based participation signal | `participation_rate` normalization, most `delegate_support_ratio`, `delegate_support_ratio_confidence` |
| `raw_makerdao_executive_votes.csv` | `exec_id`, `proposal_id`, `delay_days`, `executed` | none |
| `raw_makerdao_signal_requests.csv` | `signal_id`, `topic`, `status`, `linked_proposal_id` | often-missing `support_ratio` (blank unless manually enriched) |
| `raw_makerdao_delegate_performance.csv` | participation-related delegate fields from endpoint | `agent_id` remap, `missed_votes`, `reputation_delta` |
| `raw_makerdao_budget_transfers.csv` | `proposal_id`, extracted transfer amounts from approved executive docs | `recipient_role` text-classification rules |
| `raw_makerdao_risk_votes.csv` | `proposal_id`, parsed old/new values from approved executive docs, `result` from cast status | `vote_id` local ID, `parameter` label fallback in ambiguous lines |
| `raw_makerdao_surplus_buffer.csv` | dated parameter-change points from executed docs (`vow.hump`) | weekly forward-fill time series construction |

---

## 4) Minimum Executable Workflow

Run from repo root:

```bash
python3 "simulation-model/simulation-data/refresh_realworld_data.py"

cd "simulation-model"
python3 -m src.experiments.run_scenarios \
  --data-root "simulation-data" \
  --steps 5
```

This directly loads `simulation-data` through `SimulationDataset` and runs simulation steps.

### 4.1 One-time heavy step vs iterative reruns (recommended)

If MKR holder snapshots were already fetched once, do **not** fetch them again every refresh.

- One-time heavy holder fetch:

```bash
python3 "simulation-model/simulation-data/refresh_realworld_data.py" --only-mkr-fetch
```

- Regular refresh reusing existing holder artifacts:

```bash
python3 "simulation-model/simulation-data/refresh_realworld_data.py" --skip-mkr-fetch
```

- Equivalent dedicated shortcut script:

```bash
python3 "simulation-model/simulation-data/refresh_realworld_without_mkr_fetch.py"
```

---

## 5) Quality Checks Before Use

Perform these checks before simulation runs:

1. `proposal_id` keys are non-empty and consistently formatted.
2. Ratio columns are bounded in `[0,1]`.
3. `executed` contains only `0/1`.
4. `amount_dai` and `buffer_dai` are non-negative.
5. No required file is empty.
6. Runtime linkage check: every `proposal_id`/`linked_proposal_id` in runtime files must belong to `sim_governance_polls.csv` proposal universe.

Suggested quick checks (Python):

```python
import pandas as pd
from pathlib import Path

root = Path("simulation-model/simulation-data")
required = [
    "raw_makerdao_governance_polls.csv",
    "raw_makerdao_executive_votes.csv",
    "raw_makerdao_signal_requests.csv",
    "raw_makerdao_delegate_performance.csv",
    "raw_makerdao_budget_transfers.csv",
    "raw_makerdao_risk_votes.csv",
    "raw_makerdao_surplus_buffer.csv",
]
for f in required:
    df = pd.read_csv(root / f)
    assert len(df) > 0, f"{f} is empty"
print("Raw files are non-empty and simulation-ready.")
```

---

## 6) Validation Against Synthetic Baseline (Reviewer-Facing)

Use real data for validation comparisons, not full model replacement.

Minimum set to report:

- Participation mean: empirical polls vs simulation runtime polls (`simulation-data/sim_governance_polls.csv`)
- Support mean/range: empirical polls vs simulation runtime poll distribution
- Executive execution rate: empirical executive history vs simulation runtime executive outcomes
- Surplus buffer trend shape: empirical series vs runtime series directionality

This is sufficient for an appendix-style “external plausibility” check.

---

## 7) Important Clarification for Manuscript

Use this wording style:

> “The model is structurally grounded in MakerDAO governance design and validated against real-world stylized indicators; simulation experiments use a documented hybrid runtime dataset (real observations plus explicit proxy reconstruction where direct fields are unavailable) to enable controlled counterfactual institutional comparisons.”

This avoids over-claiming direct empirical replay.

---

## 8) Common Failure Modes

- Wrong file names (simulation loader will fail).
- Missing `proposal_id`/`linked_proposal_id` consistency.
- Ratio columns left in percentages `[0,100]`.
- Empty placeholder CSVs accidentally treated as data.
- Attempting one-to-one forecasting claims from partially observed raw data.

---

## 9) What This Guide Does Not Do

- It does not convert real-world raw files into a pure historical replay dataset for every latent variable.
- It does not eliminate the need for counterfactual simulation assumptions.
- It does not guarantee API stability of third-party sources.

For your current paper, this guide is designed for **credible empirical validation**, not full empirical simulation replay.
