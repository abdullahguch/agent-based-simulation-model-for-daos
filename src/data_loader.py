"""Utilities for loading simulation datasets into structured objects."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List
import copy

import pandas as pd
import yaml

from .agents import AgentState


@dataclass
class SimulationDataset:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        if not self.root.exists():
            raise FileNotFoundError(f"Data folder not found: {self.root}")
        self._tokens = pd.read_csv(self.root / "sim_token_holders.csv")
        self._agents_meta = pd.read_csv(self.root / "sim_agents.csv")
        self._expertise = pd.read_csv(self.root / "sim_expertise.csv")
        self._reputation = pd.read_csv(self.root / "sim_reputation.csv")
        self._delegation = pd.read_csv(self.root / "sim_delegation.csv")
        self._social = pd.read_csv(self.root / "sim_social_network.csv")
        self._voting = pd.read_csv(self.root / "sim_voting_history.csv")
        self._proposals = pd.read_csv(self.root / "sim_proposals.csv")
        self._treasury = pd.read_csv(self.root / "sim_treasury.csv")
        self._core_units = pd.read_csv(self.root / "sim_core_units.csv")
        self._signal_requests = pd.read_csv(self.root / "sim_signal_requests.csv")
        self._governance_polls = pd.read_csv(self.root / "sim_governance_polls.csv")
        self._executive_votes = pd.read_csv(self.root / "sim_executive_votes.csv")
        self._risk_votes = pd.read_csv(self.root / "sim_risk_votes.csv")
        self._delegate_performance = pd.read_csv(self.root / "sim_delegate_performance.csv")
        self._budget_transfers = pd.read_csv(self.root / "sim_budget_transfers.csv")
        self._surplus_buffer = pd.read_csv(self.root / "sim_surplus_buffer.csv")
        with open(self.root / "sim_governance_config.yaml", "r", encoding="utf-8") as fh:
            self._governance = yaml.safe_load(fh)
        self._agent_records: List[AgentState] | None = None

    @property
    def proposals(self) -> List[Dict[str, float]]:
        return self._proposals.to_dict(orient="records")

    @property
    def governance(self) -> Dict:
        return self._governance

    @property
    def delegations(self) -> Dict[int, int]:
        mapping: Dict[int, int] = {}
        for row in self._delegation.itertuples(index=False):
            mapping[int(row.delegator)] = int(row.delegate)
        return mapping

    @property
    def social_edges(self) -> List[tuple[int, int, float]]:
        edges = []
        for row in self._social.itertuples(index=False):
            edges.append((int(row.agent_source), int(row.agent_target), float(row.weight)))
        return edges

    def agent_states(self) -> List[AgentState]:
        if self._agent_records is not None:
            # Return fresh copies for each model init to prevent cross-run mutation leakage.
            return [copy.deepcopy(state) for state in self._agent_records]

        tokens = self._tokens.copy()
        expertise = self._expertise[["agent_id", "score"]].rename(columns={"score": "expertise"})
        reputation = self._reputation.rename(columns={"reputation_score": "reputation"})
        merged = tokens.merge(expertise, on="agent_id", how="left").merge(reputation, on="agent_id", how="left")
        merged = merged.fillna({"expertise": 0.5, "reputation": 50})
        merged["symbolic_norm"] = merged["reputation"] / 100.0

        roles = self._agents_meta.set_index("agent_id")["role"].to_dict()
        states: List[AgentState] = []
        for row in merged.itertuples(index=False):
            role = roles.get(row.agent_id, "holder")
            base_coop = 0.5
            if role == "delegate":
                base_coop = 0.65
            elif role == "core_unit":
                base_coop = 0.55
            states.append(
                AgentState(
                    agent_id=int(row.agent_id),
                    economic_capital=float(row.balance),
                    cultural_capital=float(row.expertise),
                    social_capital=0.2,
                    symbolic_capital=float(row.symbolic_norm),
                    cooperative_probability=base_coop,
                    role=role,
                    age=0,  # Initialize at step 0
                )
            )
        # Cache templates and always return deep copies to isolate runs/scenarios.
        self._agent_records = states
        return [copy.deepcopy(state) for state in self._agent_records]

    @property
    def roles(self) -> Dict[int, str]:
        return self._agents_meta.set_index("agent_id")["role"].to_dict()

    @property
    def core_units(self) -> List[Dict]:
        return self._core_units.to_dict(orient="records")

    @property
    def delegate_ids(self) -> List[int]:
        return self._agents_meta[self._agents_meta["role"] == "delegate"]["agent_id"].tolist()

    def votes_for(self, proposal_id: str) -> pd.DataFrame:
        return self._voting[self._voting["proposal_id"] == proposal_id].copy()

    def signal_for(self, proposal_id: str) -> Dict | None:
        match = self._signal_requests[self._signal_requests["linked_proposal_id"] == proposal_id]
        if match.empty:
            return None
        return match.iloc[0].to_dict()

    def poll_for(self, proposal_id: str) -> Dict | None:
        match = self._governance_polls[self._governance_polls["proposal_id"] == proposal_id]
        if match.empty:
            return None
        return match.iloc[0].to_dict()

    def executive_for(self, proposal_id: str) -> Dict | None:
        match = self._executive_votes[self._executive_votes["proposal_id"] == proposal_id]
        if match.empty:
            return None
        return match.iloc[0].to_dict()

    def budget_transfers_for(self, proposal_id: str) -> List[Dict]:
        match = self._budget_transfers[self._budget_transfers["proposal_id"] == proposal_id]
        return match.to_dict(orient="records") if not match.empty else []

    def risk_for(self, proposal_id: str) -> Dict | None:
        match = self._risk_votes[self._risk_votes["proposal_id"] == proposal_id]
        if match.empty:
            return None
        return match.iloc[0].to_dict()

    @property
    def delegate_performance(self) -> Dict[int, Dict]:
        return self._delegate_performance.set_index("agent_id").to_dict(orient="index")

    @property
    def surplus_buffer(self) -> List[Dict]:
        return self._surplus_buffer.to_dict(orient="records")

