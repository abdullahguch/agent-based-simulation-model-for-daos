"""Mesa model wiring refined simulation components together."""

from __future__ import annotations

import random
from typing import Any, Dict, List, Tuple
import numpy as np

from .config import ScenarioConfig
from .agents import BlockchainAgent
from .environment import Treasury
from .metrics import gini
from .data_loader import SimulationDataset
from .scheduler import RandomActivation
from .voting_mechanisms import compute_voting_weights


class BlockchainSociety:
    def __init__(self, config: ScenarioConfig, dataset: SimulationDataset | None = None):
        if dataset is None:
            raise ValueError("BlockchainSociety requires a dataset for initialization.")

        self.config = config
        self.dataset = dataset
        random.seed(config.seed)

        self.schedule = RandomActivation(self)

        treasury_cfg = dict(config.treasury or {})
        balance = float(treasury_cfg.get("balance", 1_000_000.0))
        replenishment = float(treasury_cfg.get("replenishment_rate", 0.9))
        self.treasury = Treasury(balance=balance, replenishment_rate=replenishment)

        self.proposal_settings = dict(config.proposal or {})
        self.governance_config = dict(self.dataset.governance or {})
        self.delegation_map = dict(self.dataset.delegations)

        self.data_log: Dict[str, List[float]] = {
            "gini": [],
            "vote_success": [],
            "participation_rate": [],
            "cooperation": [],
            "executive_success": [],
            "delegation_switches": [],
            "top_delegate_share": [],
        }

        self.agent_lookup: Dict[int, BlockchainAgent] = {}
        self.delegate_ids = set(self.dataset.delegate_ids)
        self.core_units = self.dataset.core_units

        self.current_proposal: Dict[str, Any] | None = None
        self.current_poll_results: Dict[str, float] | None = None
        self.current_signal: Dict[str, Any] | None = None
        self.current_poll: Dict[str, Any] | None = None
        self.current_exec: Dict[str, Any] | None = None
        self.current_budget_transfers: List[Dict[str, Any]] = []
        self.current_risk_vote: Dict[str, Any] | None = None
        self.signal_metrics: Dict[str, float] | None = None

        self.behavior_signal = 0.0
        self.average_cooperation = 0.5
        self.stage_names = ["signal", "poll", "executive"]
        self.stage_index = 0

        self.mkr_price = float(self.governance_config.get("mkr_price", 1200.0))
        self.signal_passed: bool | None = None
        self.poll_passed: bool = False
        self.current_step_switches: int = 0
        self.executive_rounds: int = 0

        self.surplus_series = self.dataset.surplus_buffer
        self.surplus_index = 0
        self.prev_buffer = (
            self.surplus_series[0]["buffer_dai"] if self.surplus_series else 120_000_000.0
        )

        self._proposal_index = 0

        self._init_agents()
        self._init_proposals()

    def _init_agents(self) -> None:
        states = self.dataset.agent_states()
        self._apply_capital_distribution_override(states)
        for state in states:
            agent = BlockchainAgent(self, state)
            self.schedule.add(agent)
            self.agent_lookup[state.agent_id] = agent

        for delegator, delegate in self.delegation_map.items():
            if delegator in self.agent_lookup and delegate in self.agent_lookup:
                self.agent_lookup[delegator].state.delegation_target = delegate
                self.agent_lookup[delegate].state.delegators.append(delegator)

    def _init_proposals(self) -> None:
        self.proposals = self.dataset.proposals

    def _activate_next_proposal(self) -> None:
        if not self.proposals:
            self._clear_active_proposal()
            return

        proposal = self.proposals[self._proposal_index % len(self.proposals)]
        self._proposal_index += 1
        self.current_proposal = {
            "proposal_id": proposal["proposal_id"],
            "quality": float(proposal["quality"]),
            "type": proposal.get("type", "governance"),
            "amount": float(proposal.get("amount", 0.0)),
            "support_ratio": float(proposal.get("support_ratio", 0.6)),
        }

        pid = self.current_proposal["proposal_id"]
        self.current_signal = self.dataset.signal_for(pid)
        self.current_poll = self.dataset.poll_for(pid)
        self.current_exec = self.dataset.executive_for(pid)
        self.current_budget_transfers = self.dataset.budget_transfers_for(pid)
        self.current_risk_vote = self.dataset.risk_for(pid)
        self.signal_passed = None
        self.poll_passed = False
        self.current_poll_results = None
        self.signal_metrics = None

    def step(self) -> None:
        self.current_step_switches = 0
        stage = self.stage_names[self.stage_index % len(self.stage_names)]
        if stage == "signal":
            if self.current_proposal is None:
                self._activate_next_proposal()
            self._run_signal_stage()
        elif stage == "poll":
            self._run_poll_stage()
        else:
            self._run_executive_stage()

        self.schedule.step()
        self._record_metrics()
        self.stage_index += 1

    def _run_signal_stage(self) -> None:
        if self.current_proposal is None:
            self.behavior_signal = 0.0
            return

        baseline_support = 0.55
        if self.current_signal:
            baseline_support = float(self.current_signal.get("support_ratio", baseline_support))
        else:
            baseline_support = float(self.current_proposal.get("support_ratio", baseline_support))

        baseline_participation = self.proposal_settings.get("signal_participation_baseline", 0.35)
        support_ratio, participation_rate, _ = self._collect_votes(
            stage="signal",
            baseline_support=baseline_support,
            baseline_participation=baseline_participation,
        )

        support_threshold = self.proposal_settings.get("signal_support_threshold", 0.4)
        participation_min = self.proposal_settings.get("signal_participation_min", 0.2)
        self.signal_passed = (
            support_ratio >= support_threshold and participation_rate >= participation_min
        )
        self.signal_metrics = {
            "support_ratio": support_ratio,
            "participation_rate": participation_rate,
        }
        self.behavior_signal = (support_ratio - support_threshold) * 0.05

        if not self.signal_passed:
            self.behavior_signal = min(self.behavior_signal, -0.05)
            self._clear_active_proposal()

    def _run_poll_stage(self) -> None:
        if self.current_proposal is None or not self.signal_passed:
            self.behavior_signal = -0.02 if self.signal_passed is False else 0.0
            self.current_poll_results = None
            self.poll_passed = False
            self.data_log["vote_success"].append(0.0)
            self.data_log["participation_rate"].append(0.0)
            return

        baseline_support = float(self.current_proposal.get("support_ratio", 0.55))
        # Prefer empirically grounded participation reference from the dataset config,
        # then fall back to scenario-level overrides if provided.
        baseline_participation = self.governance_config.get(
            "participation_reference", {}
        ).get("mean", self.proposal_settings.get("poll_participation_baseline", 0.7))

        if self.current_poll:
            baseline_support = float(self.current_poll.get("support_ratio", baseline_support))
            baseline_participation = float(
                self.current_poll.get("participation_rate", baseline_participation)
            )

        support_ratio, participation_rate, delegate_support = self._collect_votes(
            stage="poll",
            baseline_support=baseline_support,
            baseline_participation=baseline_participation,
        )

        self.current_poll_results = {
            "support_ratio": support_ratio,
            "participation_rate": participation_rate,
            "delegate_support_ratio": delegate_support,
        }

        self.data_log["vote_success"].append(support_ratio)
        self.data_log["participation_rate"].append(participation_rate)
        self.behavior_signal = (
            support_ratio - self.governance_config.get("approval_threshold", 0.5)
        ) * 0.1

        approval_threshold = self.governance_config.get(
            "approval_threshold", self.proposal_settings.get("poll_approval_threshold", 0.5)
        )
        quorum_requirement = self.governance_config.get(
            "quorum_requirement", self.proposal_settings.get("poll_quorum_threshold", 0.12)
        )
        delegate_threshold = (
            self.governance_config.get("delegates", {}).get("delegate_support_threshold")
            or self.proposal_settings.get("poll_delegate_threshold", 0.6)
        )
        self.poll_passed = (
            support_ratio >= approval_threshold
            and participation_rate >= quorum_requirement
            and delegate_support >= delegate_threshold
        )

    def _run_executive_stage(self) -> None:
        self.executive_rounds += 1
        if self.current_proposal is None:
            self.behavior_signal = 0.0
            self.data_log["executive_success"].append(0)
            self._adaptive_delegation_switching()
            return

        if not self.poll_passed or not self.current_poll_results:
            self.behavior_signal = -0.03
            self.data_log["executive_success"].append(0)
            self._apply_delegate_penalties()
            self._adaptive_delegation_switching()
            self._update_surplus_reference()
            self._clear_active_proposal()
            return

        baseline_support = self.current_poll_results["support_ratio"]
        baseline_participation = self.current_poll_results["participation_rate"]
        if self.current_exec is not None:
            executed_flag = bool(self.current_exec.get("executed", 0))
            baseline_support += 0.05 if executed_flag else -0.05

        support_ratio, participation_rate, delegate_support = self._collect_votes(
            stage="executive",
            baseline_support=baseline_support,
            baseline_participation=baseline_participation,
        )

        exec_support_threshold = self.proposal_settings.get("executive_support_threshold", 0.6)
        exec_quorum_threshold = self.proposal_settings.get("executive_quorum_threshold", 0.4)
        exec_delegate_threshold = self.proposal_settings.get("executive_delegate_threshold", 0.5)

        passed = (
            support_ratio >= exec_support_threshold
            and participation_rate >= exec_quorum_threshold
            and delegate_support >= exec_delegate_threshold
        )

        if self.current_exec is not None:
            executed_flag = bool(self.current_exec.get("executed", 0))
            # Blend dataset outcome with simulated threshold to allow divergence while respecting history.
            if executed_flag and not passed:
                passed = support_ratio >= exec_support_threshold * 0.95
            elif not executed_flag and passed:
                passed = support_ratio >= exec_support_threshold

        if passed:
            self._execute_current_proposal()
            self.behavior_signal = 0.04
            self.data_log["executive_success"].append(1)
        else:
            self.behavior_signal = -0.03
            self.data_log["executive_success"].append(0)

        self._apply_delegate_penalties()
        self._adaptive_delegation_switching()
        self._update_surplus_reference()
        self._clear_active_proposal()

    def _record_metrics(self) -> None:
        econ = [agent.state.economic_capital for agent in self.agent_lookup.values()]
        self.data_log["gini"].append(gini(econ))
        coop = [agent.state.cooperative_probability for agent in self.agent_lookup.values()]
        self.average_cooperation = sum(coop) / len(coop)
        self.data_log["cooperation"].append(self.average_cooperation)
        self.data_log["delegation_switches"].append(float(self.current_step_switches))
        self.data_log["top_delegate_share"].append(self._compute_top_delegate_share())

    def _execute_current_proposal(self) -> None:
        if self.current_proposal is None:
            return

        proposal_type = self.current_proposal.get("type", "governance")
        requested_dai = float(self.current_proposal.get("amount", 0.0))
        if requested_dai <= 0:
            requested_dai = sum(
                entry.get("amount_dai", 0.0) for entry in self.current_budget_transfers
            )

        if requested_dai <= 0 or self.mkr_price <= 0:
            return

        if self.current_budget_transfers:
            total_allocated = 0.0
            for entry in self.current_budget_transfers:
                request = float(entry.get("amount_dai", 0.0))
                if request <= 0:
                    continue
                granted = self.treasury.allocate(request)
                if granted <= 0 or self.mkr_price <= 0:
                    continue
                minted = granted / self.mkr_price
                role = entry.get("recipient_role", "delegate")
                if role == "core_unit":
                    self._distribute_to_core_units(minted)
                elif role == "delegate":
                    self._distribute_to_delegates(minted)
                else:
                    self._distribute_to_delegates(minted * 0.5)
                total_allocated += granted
            if total_allocated <= 0:
                return
        else:
            granted = self.treasury.allocate(requested_dai)
            if granted <= 0 or self.mkr_price <= 0:
                return
            minted = granted / self.mkr_price
            if proposal_type == "core_unit":
                self._distribute_to_core_units(minted)
            elif proposal_type == "treasury":
                self._distribute_to_core_units(minted * 0.7)
                self._distribute_to_delegates(minted * 0.3)
            else:
                self._distribute_to_delegates(minted * 0.2)

        if proposal_type == "risk" and self.current_risk_vote:
            adjustment = float(self.current_risk_vote.get("new_value", 3.0)) - float(
                self.current_risk_vote.get("old_value", 3.0)
            )
            self.mkr_price = max(200.0, self.mkr_price * (1 + 0.02 * adjustment))

    def _distribute_to_core_units(self, share: float) -> None:
        if not self.core_units or share <= 0:
            return

        total = sum(entry.get("weight", 1.0) for entry in self.core_units)
        if total <= 0:
            return

        for entry in self.core_units:
            agent = self.agent_lookup.get(int(entry["agent_id"]))
            if not agent:
                continue
            weight = entry.get("weight", 1.0)
            agent.state.economic_capital += share * (weight / total)

    def _distribute_to_delegates(self, share: float) -> None:
        if not self.delegate_ids or share <= 0:
            return

        balances = [
            self.agent_lookup[aid].state.economic_capital
            for aid in self.delegate_ids
            if aid in self.agent_lookup
        ]
        total = sum(balances)
        if total <= 0:
            equal_share = share / len(self.delegate_ids)
            for aid in self.delegate_ids:
                agent = self.agent_lookup.get(aid)
                if agent:
                    agent.state.economic_capital += equal_share
            return

        for aid in self.delegate_ids:
            agent = self.agent_lookup.get(aid)
            if not agent:
                continue
            agent.state.economic_capital += share * (agent.state.economic_capital / total)

    def _apply_delegate_penalties(self) -> None:
        perf = self.dataset.delegate_performance
        for agent_id, metrics in perf.items():
            agent = self.agent_lookup.get(agent_id)
            if not agent:
                continue
            participation = float(metrics.get("participation_rate", 0.7))
            missed = float(metrics.get("missed_votes", 0))
            reputation_delta = float(metrics.get("reputation_delta", 0))
            if participation < 0.6:
                penalty = 1 - min(0.05, 0.01 * (missed + 1))
                agent.state.economic_capital *= penalty
            agent.state.cooperative_probability = max(
                0.0, min(1.0, agent.state.cooperative_probability + reputation_delta)
            )

    def _adaptive_delegation_switching(self) -> None:
        participation_cfg = self.config.participation or {}
        if not participation_cfg.get("enable_adaptive_delegation", False):
            return
        if not self.delegate_ids:
            return

        review_interval = int(participation_cfg.get("delegation_review_interval", 1))
        if review_interval < 1:
            review_interval = 1
        if self.executive_rounds % review_interval != 0:
            return

        dissatisfaction_threshold = float(
            participation_cfg.get("delegation_dissatisfaction_threshold", 0.35)
        )
        base_switch_probability = float(
            participation_cfg.get("delegation_switch_probability", 0.25)
        )
        min_improvement = float(
            participation_cfg.get("delegation_min_quality_improvement", 0.05)
        )

        holder_ids = [
            agent_id
            for agent_id, agent in self.agent_lookup.items()
            if agent.state.role == "holder" and agent.state.delegation_target is not None
        ]
        random.shuffle(holder_ids)

        for holder_id in holder_ids:
            holder = self.agent_lookup.get(holder_id)
            if holder is None:
                continue
            current_delegate = holder.state.delegation_target
            if current_delegate is None or current_delegate not in self.delegate_ids:
                continue

            current_quality = self._delegate_quality_score(current_delegate)
            dissatisfaction = 1.0 - current_quality
            if dissatisfaction < dissatisfaction_threshold:
                continue

            probability_scale = (dissatisfaction - dissatisfaction_threshold) / max(
                1e-9, 1.0 - dissatisfaction_threshold
            )
            switch_probability = self._clamp(
                base_switch_probability * probability_scale, 0.0, 1.0
            )
            if random.random() > switch_probability:
                continue

            candidate_scores: List[Tuple[int, float]] = []
            for delegate_id in self.delegate_ids:
                if delegate_id == current_delegate:
                    continue
                candidate_quality = self._delegate_quality_score(delegate_id)
                quality_improvement = candidate_quality - current_quality
                if quality_improvement < min_improvement:
                    continue
                # Prefer clearly better delegates while preserving stochasticity.
                candidate_scores.append((delegate_id, max(quality_improvement, 1e-6)))

            if not candidate_scores:
                continue

            delegates, weights = zip(*candidate_scores)
            new_delegate = random.choices(list(delegates), weights=list(weights), k=1)[0]
            self._switch_delegation(holder_id, current_delegate, new_delegate)
            self.current_step_switches += 1

    def _delegate_quality_score(self, delegate_id: int) -> float:
        quality = 0.5
        perf = self.dataset.delegate_performance.get(delegate_id, {})
        if perf:
            participation = float(perf.get("participation_rate", 0.7))
            missed_votes = float(perf.get("missed_votes", 0.0))
            missed_penalty = 1.0 - self._clamp(missed_votes / 10.0, 0.0, 1.0)
            quality = 0.7 * self._clamp(participation, 0.0, 1.0) + 0.3 * missed_penalty

        delegate = self.agent_lookup.get(delegate_id)
        if delegate is not None:
            symbolic_bonus = 0.2 * self._clamp(delegate.state.symbolic_capital, 0.0, 1.0)
            quality = 0.8 * quality + symbolic_bonus
        return self._clamp(quality, 0.0, 1.0)

    def _switch_delegation(
        self, holder_id: int, old_delegate_id: int, new_delegate_id: int
    ) -> None:
        if old_delegate_id == new_delegate_id:
            return
        holder = self.agent_lookup.get(holder_id)
        old_delegate = self.agent_lookup.get(old_delegate_id)
        new_delegate = self.agent_lookup.get(new_delegate_id)
        if holder is None or old_delegate is None or new_delegate is None:
            return

        if holder_id in old_delegate.state.delegators:
            old_delegate.state.delegators.remove(holder_id)
        if holder_id not in new_delegate.state.delegators:
            new_delegate.state.delegators.append(holder_id)

        holder.state.delegation_target = new_delegate_id
        self.delegation_map[holder_id] = new_delegate_id

    def _compute_top_delegate_share(self) -> float:
        if not self.delegate_ids:
            return 0.0
        delegated_counts = {
            delegate_id: 0 for delegate_id in self.delegate_ids if delegate_id in self.agent_lookup
        }
        for delegate_id in self.delegation_map.values():
            if delegate_id in delegated_counts:
                delegated_counts[delegate_id] += 1

        total_delegations = sum(delegated_counts.values())
        if total_delegations <= 0:
            return 0.0
        top_delegate_count = max(delegated_counts.values()) if delegated_counts else 0
        return top_delegate_count / total_delegations

    def _update_surplus_reference(self) -> None:
        if not self.surplus_series:
            return

        entry = self.surplus_series[self.surplus_index % len(self.surplus_series)]
        buffer = float(entry.get("buffer_dai", self.prev_buffer))
        delta = buffer - self.prev_buffer
        if delta != 0:
            self.treasury.balance = max(0.0, self.treasury.balance + delta)

        if self.prev_buffer > 0:
            delta_ratio = delta / self.prev_buffer
            self.mkr_price = max(200.0, self.mkr_price * (1 + 0.05 * delta_ratio))

        self.prev_buffer = buffer
        self.surplus_index += 1

    def _collect_votes(
        self,
        stage: str,
        baseline_support: float,
        baseline_participation: float,
    ) -> Tuple[float, float, float]:
        baseline_support = self._clamp(baseline_support)
        baseline_participation = self._clamp(baseline_participation)

        if stage == "signal":
            weights = self._compute_social_weights()
        else:
            weights = self._compute_voter_weights()

        # Calculate participation boosts
        participation_config = self.config.participation
        participation_boost = 0.0
        
        # Campaigning boost (delegates actively mobilize voters)
        if participation_config.get("enable_campaigning", False):
            campaign_boost = participation_config.get("campaign_boost", 0.15)
            participation_boost += campaign_boost
        
        # Contentious proposal boost (extreme positions drive turnout)
        contentious_threshold = participation_config.get("contentious_threshold", 0.3)
        if baseline_support < contentious_threshold or baseline_support > (1.0 - contentious_threshold):
            contentious_boost = participation_config.get("contentious_boost", 0.20)
            participation_boost += contentious_boost

        participants = 0
        eligible_agents = 0
        support_weight = 0.0
        delegate_support_weight = 0.0
        delegate_total_weight = 0.0
        total_weight = 0.0

        for agent_id, agent in self.agent_lookup.items():
            weight = weights.get(agent_id, 0.0)
            if weight <= 0:
                continue
            eligible_agents += 1

            participate_bias = 0.2 * (agent.state.cooperative_probability - 0.5)
            participation_prob = self._clamp(
                baseline_participation + participate_bias + participation_boost, 0.05, 0.98
            )
            if random.random() > participation_prob:
                continue

            participants += 1
            total_weight += weight

            support_bias = 0.3 * (agent.state.cooperative_probability - 0.5) + 0.1 * (
                agent.state.symbolic_capital - 0.5
            )
            if stage != "signal":
                support_bias += 0.02 * len(agent.state.delegators)
            support_prob = self._clamp(baseline_support + support_bias, 0.05, 0.95)

            supported = random.random() < support_prob
            if agent_id in self.delegate_ids:
                delegate_total_weight += weight
                if supported:
                    delegate_support_weight += weight
            if supported:
                support_weight += weight

        if total_weight <= 0:
            return baseline_support, baseline_participation, baseline_support

        support_ratio = support_weight / total_weight
        # Participation is defined over stage-eligible voters (non-zero effective weight),
        # not the full agent population, to align quorum checks with delegated-voting reality.
        participation_rate = participants / max(1, eligible_agents)
        delegate_support_ratio = (
            delegate_support_weight / delegate_total_weight
            if delegate_total_weight > 0
            else support_ratio
        )
        return (
            self._clamp(support_ratio),
            self._clamp(participation_rate),
            self._clamp(delegate_support_ratio),
        )

    def _compute_social_weights(self) -> Dict[int, float]:
        return {
            agent_id: agent.state.social_capital + agent.state.symbolic_capital + 0.1
            for agent_id, agent in self.agent_lookup.items()
        }

    def _compute_voter_weights(self) -> Dict[int, float]:
        """
        Compute voting weights based on governance type.
        Supports: token_weighted, quadratic, reputation.
        If config.delegation_cap_fraction is set, applies a soft cap so that
        no single delegate may hold more than that fraction of total delegated power.
        """
        return compute_voting_weights(
            agents=self.agent_lookup,
            governance_type=self.config.governance_type,
            delegations=self.delegation_map,
            reputation_weights=self.config.reputation_weights,
            delegation_cap_fraction=self.config.delegation_cap_fraction,
            delegate_ids=self.delegate_ids,
        )

    def _apply_capital_distribution_override(self, states: List[Any]) -> None:
        """
        Optionally override dataset economic capital with configured distribution.
        This is used for counterfactual distribution experiments (e.g., Pareto-alpha tests)
        and is disabled by default for realworld-calibrated replay.
        """
        if not self.config.apply_capital_distribution:
            return
        economic_cfg = (self.config.capital_distribution or {}).get("economic", {})
        if economic_cfg.get("type") != "pareto":
            return

        alpha = float(economic_cfg.get("alpha", 1.5))
        scale = float(economic_cfg.get("scale", 1.0))
        if alpha <= 0 or scale <= 0:
            return

        n = len(states)
        if n == 0:
            return
        current_total = sum(state.economic_capital for state in states)
        if current_total <= 0:
            return

        rng = np.random.default_rng(self.config.seed)
        draws = (rng.pareto(alpha, size=n) + 1.0) * scale
        draws = draws / max(draws.sum(), 1e-12) * current_total

        for state, new_capital in zip(states, draws):
            state.economic_capital = float(max(new_capital, 1e-9))

    @staticmethod
    def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
        return max(low, min(high, value))

    def _clear_active_proposal(self) -> None:
        self.current_proposal = None
        self.current_signal = None
        self.current_poll = None
        self.current_exec = None
        self.current_budget_transfers = []
        self.current_risk_vote = None
        self.current_poll_results = None
        self.signal_passed = None
        self.poll_passed = False
        self.signal_metrics = None


__all__ = ["BlockchainSociety"]
