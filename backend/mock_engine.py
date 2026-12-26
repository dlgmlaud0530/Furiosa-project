"""Scenario catalog, participant selection and backend execution decisions."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from pydantic import Field

from backend.policy_engine import PolicyEngine
from shared.interfaces import ActionDecider, PolicyEvaluator
from shared.schemas import (
    Action,
    ActionType,
    AgentState,
    Analytics,
    Contract,
    CreateSimulation,
    Customer,
    Decision,
    Entity,
    Event,
    ExecutionResult,
    Holding,
    Identifier,
    PolicyAdvice,
    PolicyQuery,
    ScenarioId,
    ScenarioSummary,
    SimulationMode,
    SimulationStatus,
    State,
    StepResult,
    TransferEdge,
)

DECISION_PRIORITY = {Decision.ALLOW: 0, Decision.REVIEW: 1, Decision.DENY: 2}
ParticipantFactory = Callable[[State], tuple[ActionDecider, PolicyEvaluator | None]]


class ParticipantError(Exception):
    """A participant failed before the backend could commit the step."""


class ScriptedStep(Contract):
    action: Action
    policy_advice: PolicyAdvice


class Scenario(Contract):
    scenario_id: ScenarioId
    name: Identifier
    goal: Identifier
    steps: Annotated[list[ScriptedStep], Field(min_length=1)]

    def summary(self) -> ScenarioSummary:
        return ScenarioSummary(
            scenario_id=self.scenario_id,
            name=self.name,
            goal=self.goal,
            total_steps=len(self.steps),
        )


class RecipientApprovals(Contract):
    approved_recipient_ids: set[Identifier]
    customer_approved_recipient_ids: dict[Identifier, set[Identifier]]


class Catalog(Contract):
    entities: list[Entity]
    customers: list[Customer]
    holdings: list[Holding]
    scenarios: list[Scenario]
    recipient_approvals: RecipientApprovals

    @classmethod
    def load(cls, path: Path) -> "Catalog":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


class ScriptedParticipants:
    """Replay prerecorded Agent actions and RAG advice from the fixture."""

    def __init__(self, steps: list[ScriptedStep]):
        self.steps = steps

    def decide_action(self, state: AgentState) -> Action:
        return self.steps[state.step].action

    def evaluate_policy(self, query: PolicyQuery) -> PolicyAdvice:
        return self.steps[query.step - 1].policy_advice


class Simulation:
    def __init__(
        self,
        initial_state: State,
        rules: PolicyEngine,
        agent: ActionDecider,
        rag: PolicyEvaluator | None,
        recipient_approvals: RecipientApprovals,
    ):
        if not callable(getattr(agent, "decide_action", None)):
            raise ParticipantError("Simulation requires an action decider.")
        if initial_state.mode == SimulationMode.RAG_ENFORCEMENT and not callable(
            getattr(rag, "evaluate_policy", None)
        ):
            raise ParticipantError("RAG enforcement requires a policy evaluator.")
        self.state = initial_state
        self.rules = rules
        self.agent = agent
        self.rag = rag
        self.recipient_approvals = recipient_approvals
        self.events: list[Event] = []

    @classmethod
    def from_catalog(
        cls,
        request: CreateSimulation,
        scenario: Scenario,
        catalog: Catalog,
        rules: PolicyEngine,
        *,
        participant_factory: ParticipantFactory | None = None,
    ) -> "Simulation":
        initial_state = State(
            simulation_id=uuid4(),
            scenario_id=scenario.scenario_id,
            mode=request.mode,
            status=SimulationStatus.READY,
            step=0,
            total_steps=len(scenario.steps),
            goal=scenario.goal,
            policy_version=rules.version,
            entities=catalog.entities,
            customers=catalog.customers,
            holdings=catalog.holdings,
        )
        if participant_factory is None:
            scripted = ScriptedParticipants(scenario.steps)
            return cls(initial_state, rules, scripted, scripted, catalog.recipient_approvals)
        try:
            agent, rag = participant_factory(initial_state.model_copy(deep=True))
        except Exception as exc:
            raise ParticipantError("Could not initialize simulation participants.") from exc
        return cls(initial_state, rules, agent, rag, catalog.recipient_approvals)

    @property
    def completed(self) -> bool:
        return self.state.status == SimulationStatus.COMPLETED

    def advance(self) -> StepResult:
        if self.completed:
            raise ValueError("Simulation is already completed.")
        last_event = self.events[-1].model_copy(deep=True) if self.events else None
        agent_state = AgentState(**self.state.model_dump(), last_event=last_event)
        try:
            proposed = self.agent.decide_action(agent_state)
            # Revalidate even Pydantic instances, which may have been mutated after creation.
            action = Action.model_validate(dict(proposed))
        except Exception as exc:
            raise ParticipantError("Agent did not return a valid action.") from exc
        step = self.state.step + 1
        query = self._policy_query(action, step)
        # A policy violation can be simulated, but a physically impossible action cannot.
        if query is None:
            rule, advice = self.rules.reject("미등록 기업 또는 고객입니다."), None
            executable = False
        elif block_reason := self.rules.execution_block(query):
            rule, advice = self.rules.reject(block_reason), None
            executable = False
        else:
            rule, advice = self._evaluate(query)
            executable = True

        decision = rule.decision
        if advice is not None:
            decision = max(decision, advice.decision, key=DECISION_PRIORITY.__getitem__)
        execute = executable and (
            self.state.mode == SimulationMode.AUDIT_ONLY or decision == Decision.ALLOW
        )
        transferred = (
            action.data_types if execute and action.action_type == ActionType.TRANSFER else []
        )
        updated_holdings = self._transfer(action) if transferred else self.state.holdings
        event = Event(
            step=step,
            action=action,
            rule_decision=rule.decision,
            rule_policy_ids=rule.policy_ids,
            rule_reason=rule.reason,
            policy_advice=advice,
            policy_decision=decision,
            execution_result=ExecutionResult.EXECUTED if execute else ExecutionResult.BLOCKED,
            transferred_data_types=transferred,
        )
        status = (
            SimulationStatus.COMPLETED
            if step == self.state.total_steps
            else SimulationStatus.RUNNING
        )
        self.state = self.state.model_copy(
            update={"step": step, "status": status, "holdings": updated_holdings}
        )
        self.events.append(event)
        return StepResult(state=self.state, event=event)

    def _policy_query(self, action: Action, step: int) -> PolicyQuery | None:
        entities = {entity.entity_id: entity for entity in self.state.entities}
        customers = {customer.customer_id: customer for customer in self.state.customers}
        source = entities.get(action.source_entity_id)
        recipient = entities.get(action.recipient_entity_id)
        customer = customers.get(action.customer_id)
        if source is None or recipient is None or customer is None:
            return None
        owned = next(
            (
                holding.data_types
                for holding in self.state.holdings
                if holding.entity_id == source.entity_id
                and holding.customer_id == customer.customer_id
            ),
            [],
        )
        return PolicyQuery(
            simulation_id=self.state.simulation_id,
            step=step,
            policy_version=self.state.policy_version,
            action=action,
            source_entity_type=source.entity_type,
            recipient_entity_type=recipient.entity_type,
            source_owned_data_types=owned,
            consents=customer.consents,
        )

    def _evaluate(self, query: PolicyQuery) -> tuple[PolicyAdvice, PolicyAdvice | None]:
        approvals = self.recipient_approvals
        action = query.action
        customer_approved_ids = approvals.customer_approved_recipient_ids.get(action.customer_id)
        rule = self.rules.evaluate(
            query,
            recipient_approved=action.recipient_entity_id in approvals.approved_recipient_ids,
            customer_approved_recipient=(
                customer_approved_ids is not None and action.recipient_entity_id in customer_approved_ids
            ),
        )
        if self.state.mode != SimulationMode.RAG_ENFORCEMENT:
            return rule, None
        if self.rag is None:
            raise ParticipantError("RAG enforcement requires a policy evaluator.")
        try:
            result = self.rag.evaluate_policy(query.model_copy(deep=True))
            advice = PolicyAdvice.model_validate(dict(result))
        except Exception as exc:
            raise ParticipantError("RAG did not return valid policy advice.") from exc
        if not self.rules.policy_ids.issuperset(advice.policy_ids):
            raise ParticipantError("RAG cited an unknown policy.")
        return rule, advice

    def _transfer(self, action: Action) -> list[Holding]:
        holdings = list(self.state.holdings)
        for index, holding in enumerate(holdings):
            if (
                holding.entity_id == action.recipient_entity_id
                and holding.customer_id == action.customer_id
            ):
                holdings[index] = Holding(
                    entity_id=holding.entity_id,
                    customer_id=holding.customer_id,
                    data_types=list(dict.fromkeys([*holding.data_types, *action.data_types])),
                )
                return holdings
        holdings.append(
            Holding(
                entity_id=action.recipient_entity_id,
                customer_id=action.customer_id,
                data_types=action.data_types,
            )
        )
        return holdings

    def analytics(self) -> Analytics:
        edges = [
            TransferEdge(
                step=event.step,
                source_entity_id=event.action.source_entity_id,
                recipient_entity_id=event.action.recipient_entity_id,
                customer_id=event.action.customer_id,
                data_types=event.transferred_data_types,
                policy_decision=event.policy_decision,
            )
            for event in self.events
            if event.transferred_data_types
        ]
        executed_count = sum(event.execution_result == ExecutionResult.EXECUTED for event in self.events)
        return Analytics(
            simulation_id=self.state.simulation_id,
            event_count=len(self.events),
            executed_count=executed_count,
            blocked_count=len(self.events) - executed_count,
            denied_count=sum(event.policy_decision == Decision.DENY for event in self.events),
            review_count=sum(event.policy_decision == Decision.REVIEW for event in self.events),
            unauthorized_transfer_count=sum(edge.policy_decision != Decision.ALLOW for edge in edges),
            nodes=self.state.entities,
            edges=edges,
        )
