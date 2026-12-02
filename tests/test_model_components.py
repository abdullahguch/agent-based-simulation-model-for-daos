"""Unit tests for model components to ensure validity and correctness."""

import pytest
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agents import AgentState, CapitalDynamics, update_habitus, BlockchainAgent
from src.governance import delegation_transfer, compute_temperature, Proposal
from src.metrics import gini
from src.model import BlockchainSociety


class TestCapitalDynamics:
    """Test capital conversion mechanisms."""
    
    def test_economic_to_social_conversion(self):
        """Test that economic capital converts to social capital correctly."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.2,
            symbolic_capital=0.3,
            cooperative_probability=0.5,
        )
        
        initial_economic = state.economic_capital
        initial_social = state.social_capital
        
        CapitalDynamics.convert_economic_to_social(state, ratio=0.05)
        
        # Economic should decrease
        assert state.economic_capital < initial_economic
        # Social should increase
        assert state.social_capital > initial_social
        # Conversion should not be 1:1 (80% efficiency)
        economic_loss = initial_economic - state.economic_capital
        social_gain = state.social_capital - initial_social
        assert social_gain < economic_loss  # Due to 80% efficiency
    
    def test_social_to_symbolic_conversion(self):
        """Test that social capital converts to symbolic capital correctly."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=1.0,
            symbolic_capital=0.3,
            cooperative_probability=0.5,
        )
        
        initial_social = state.social_capital
        initial_symbolic = state.symbolic_capital
        
        CapitalDynamics.convert_social_to_symbolic(state, ratio=0.03)
        
        # Social should decrease
        assert state.social_capital < initial_social
        # Symbolic should increase
        assert state.symbolic_capital > initial_symbolic
    
    def test_capital_non_negative(self):
        """Test that capital values never go negative."""
        state = AgentState(
            agent_id=1,
            economic_capital=0.01,  # Very low
            cultural_capital=0.5,
            social_capital=0.01,  # Very low
            symbolic_capital=0.3,
            cooperative_probability=0.5,
        )
        
        # Try to convert more than available
        CapitalDynamics.convert_economic_to_social(state, ratio=0.5)
        assert state.economic_capital >= 0.0
        
        CapitalDynamics.convert_social_to_symbolic(state, ratio=0.5)
        assert state.social_capital >= 0.0


class TestHabitusEvolution:
    """Test habitus evolution mechanisms."""
    
    def test_positive_reward_increases_cooperation(self):
        """Test that positive rewards increase cooperative probability."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.5,
            symbolic_capital=0.5,
            cooperative_probability=0.5,
        )
        
        initial_coop = state.cooperative_probability
        
        # Positive reward should increase cooperation
        update_habitus(state, reward=0.1, peer_mean=0.5, learn_rate=0.05)
        
        assert state.cooperative_probability > initial_coop
    
    def test_negative_reward_decreases_cooperation(self):
        """Test that negative rewards decrease cooperative probability."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.5,
            symbolic_capital=0.5,
            cooperative_probability=0.5,
        )
        
        initial_coop = state.cooperative_probability
        
        # Negative reward should decrease cooperation
        update_habitus(state, reward=-0.1, peer_mean=0.5, learn_rate=0.05)
        
        assert state.cooperative_probability < initial_coop
    
    def test_habitus_bounded(self):
        """Test that habitus stays within [0, 1] bounds."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.5,
            symbolic_capital=0.5,
            cooperative_probability=0.9,
        )
        
        # Try to push beyond 1.0
        for _ in range(10):
            update_habitus(state, reward=1.0, peer_mean=1.0, learn_rate=0.1)
        
        assert 0.0 <= state.cooperative_probability <= 1.0
        
        # Try to push below 0.0
        state.cooperative_probability = 0.1
        for _ in range(10):
            update_habitus(state, reward=-1.0, peer_mean=0.0, learn_rate=0.1)
        
        assert 0.0 <= state.cooperative_probability <= 1.0
    
    def test_peer_influence(self):
        """Test that peer mean influences habitus evolution."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.5,
            symbolic_capital=0.5,
            cooperative_probability=0.3,
        )
        
        # High peer cooperation should pull agent upward
        update_habitus(state, reward=0.0, peer_mean=0.8, learn_rate=0.05)
        
        # Should move toward peer mean
        assert state.cooperative_probability > 0.3


class TestDelegation:
    """Test delegation transfer mechanisms."""
    
    def test_delegation_transfer_basic(self):
        """Test basic delegation transfer of voting power."""
        voters = {1: 100.0, 2: 50.0, 3: 75.0}
        delegations = {2: 1}  # Voter 2 delegates to voter 1
        
        result = delegation_transfer(voters, delegations)
        
        # Voter 1 should have their own power plus voter 2's
        assert result[1] == 150.0
        # Voter 2 should have 0 (delegated away)
        assert result[2] == 0.0
        # Voter 3 unchanged
        assert result[3] == 75.0
    
    def test_delegation_multiple_delegators(self):
        """Test multiple agents delegating to same delegate."""
        voters = {1: 100.0, 2: 50.0, 3: 75.0, 4: 25.0}
        delegations = {2: 1, 3: 1}  # Both 2 and 3 delegate to 1
        
        result = delegation_transfer(voters, delegations)
        
        # Voter 1 should have 100 + 50 + 75 = 225
        assert result[1] == 225.0
        assert result[2] == 0.0
        assert result[3] == 0.0
        assert result[4] == 25.0
    
    def test_delegation_preserves_total_power(self):
        """Test that delegation preserves total voting power."""
        voters = {1: 100.0, 2: 50.0, 3: 75.0, 4: 25.0}
        delegations = {2: 1, 4: 3}
        
        initial_total = sum(voters.values())
        result = delegation_transfer(voters, delegations)
        final_total = sum(result.values())
        
        assert abs(initial_total - final_total) < 0.001


class TestGiniCoefficient:
    """Test Gini coefficient calculation."""
    
    def test_gini_perfect_equality(self):
        """Test Gini coefficient for perfect equality."""
        values = [1.0, 1.0, 1.0, 1.0, 1.0]
        g = gini(values)
        assert abs(g - 0.0) < 0.01  # Should be close to 0
    
    def test_gini_perfect_inequality(self):
        """Test Gini coefficient for maximum inequality."""
        values = [0.0, 0.0, 0.0, 0.0, 100.0]
        g = gini(values)
        assert g > 0.8  # Should be high
    
    def test_gini_moderate_inequality(self):
        """Test Gini coefficient for moderate inequality."""
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        g = gini(values)
        assert 0.2 < g < 0.4  # Should be moderate
    
    def test_gini_range(self):
        """Test that Gini coefficient is always in [0, 1]."""
        import random
        for _ in range(100):
            values = [random.random() * 100 for _ in range(20)]
            g = gini(values)
            assert 0.0 <= g <= 1.0


class TestProposalLifecycle:
    """Test proposal lifecycle and temperature checks."""
    
    def test_proposal_creation(self):
        """Test proposal creation with initial state."""
        proposal = Proposal(
            proposal_id="P1",
            creator_id=1,
            proposal_type="governance",
            policy="Increase quorum",
            amount=0.0,
            quality_score=0.8,
        )
        
        assert proposal.stage == "creation"
        assert len(proposal.supporters) == 0
        assert len(proposal.opponents) == 0
    
    def test_proposal_stage_advancement(self):
        """Test proposal advances through stages correctly."""
        proposal = Proposal(
            proposal_id="P1",
            creator_id=1,
            proposal_type="governance",
            policy="Increase quorum",
            amount=0.0,
            quality_score=0.8,
        )
        
        stages = ["creation", "discussion", "temperature_check", "formal_vote", "execution"]
        
        for i, expected_stage in enumerate(stages[:-1]):
            assert proposal.stage == expected_stage
            proposal.advance_stage()
        
        assert proposal.stage == stages[-1]
    
    def test_temperature_calculation(self):
        """Test temperature score calculation."""
        proposal = Proposal(
            proposal_id="P1",
            creator_id=1,
            proposal_type="governance",
            policy="Increase quorum",
            amount=0.0,
            quality_score=0.8,
        )
        
        # No votes yet
        temp = compute_temperature(proposal)
        assert temp == 0.5  # Neutral
        
        # Add supporters
        proposal.supporters = [1, 2, 3]
        proposal.opponents = [4]
        temp = compute_temperature(proposal)
        assert temp == 0.75  # 3/4
        
        # More opponents
        proposal.opponents = [4, 5, 6, 7]
        temp = compute_temperature(proposal)
        assert temp < 0.5  # More opponents


class TestAgentBehavior:
    """Test agent behavior and integration."""
    
    def test_agent_initialization(self):
        """Test that agents initialize correctly."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.5,
            symbolic_capital=0.5,
            cooperative_probability=0.6,
        )
        
        # Create mock model
        class MockModel:
            behavior_signal = 0.0
            average_cooperation = 0.5
        
        agent = BlockchainAgent(MockModel(), state)
        
        assert agent.unique_id == 1
        assert agent.state.economic_capital == 1.0
        assert agent.state.cooperative_probability == 0.6
    
    def test_agent_step_execution(self):
        """Test that agent step executes without errors."""
        state = AgentState(
            agent_id=1,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.5,
            symbolic_capital=0.5,
            cooperative_probability=0.6,
        )
        
        # Create mock model
        class MockModel:
            behavior_signal = 0.05
            average_cooperation = 0.55
        
        agent = BlockchainAgent(MockModel(), state)
        
        # Execute step
        initial_coop = agent.state.cooperative_probability
        agent.step()
        
        # Habitus should change based on signals
        # (direction depends on signals, just check it ran)
        assert agent.state.cooperative_probability >= 0.0
        assert agent.state.cooperative_probability <= 1.0


class TestAdaptiveDelegation:
    """Test adaptive delegation switching helper logic."""

    def _make_agent(self, agent_id: int, role: str, delegation_target: int | None = None):
        state = AgentState(
            agent_id=agent_id,
            economic_capital=1.0,
            cultural_capital=0.5,
            social_capital=0.5,
            symbolic_capital=0.5,
            cooperative_probability=0.5,
            delegation_target=delegation_target,
            role=role,
        )
        return BlockchainAgent(model=None, state=state)

    def test_switch_delegation_updates_maps_and_lists(self):
        model = BlockchainSociety.__new__(BlockchainSociety)
        model.agent_lookup = {
            1: self._make_agent(1, "holder", delegation_target=2),
            2: self._make_agent(2, "delegate"),
            3: self._make_agent(3, "delegate"),
        }
        model.agent_lookup[2].state.delegators = [1]
        model.agent_lookup[3].state.delegators = []
        model.delegation_map = {1: 2}

        model._switch_delegation(holder_id=1, old_delegate_id=2, new_delegate_id=3)

        assert model.agent_lookup[1].state.delegation_target == 3
        assert model.delegation_map[1] == 3
        assert 1 not in model.agent_lookup[2].state.delegators
        assert 1 in model.agent_lookup[3].state.delegators

    def test_top_delegate_share_calculation(self):
        model = BlockchainSociety.__new__(BlockchainSociety)
        model.agent_lookup = {
            1: self._make_agent(1, "holder", delegation_target=2),
            2: self._make_agent(2, "delegate"),
            3: self._make_agent(3, "delegate"),
            4: self._make_agent(4, "holder", delegation_target=2),
        }
        model.delegate_ids = {2, 3}
        model.delegation_map = {1: 2, 4: 2}

        top_share = model._compute_top_delegate_share()
        assert abs(top_share - 1.0) < 1e-9


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v", "--tb=short"])

