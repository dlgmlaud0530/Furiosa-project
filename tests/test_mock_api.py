import json
from unittest.mock import Mock
from uuid import UUID

import httpx
import pytest
from pydantic import ValidationError

from backend.main import ROOT, create_app
from backend.mock_engine import Catalog, Simulation
from backend.policy_engine import PolicyEngine
from shared.schemas import (
    Action,
    ActionType,
    AgentState,
    Consents,
    CreateSimulation,
    DataType,
    Decision,
    EntityType,
    ExecutionResult,
    PolicyAdvice,
    PolicyQuery,
    Purpose,
    ScenarioId,
    SimulationMode,
)

FIXTURES = ROOT / "tests" / "fixtures"
SIMULATIONS = "/api/v1/simulations"


def load_fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def simulation_factory():
    catalog = Catalog.load(FIXTURES / "scenarios.json")
    rules = PolicyEngine(ROOT / "policies" / "privacy_policy.json")

    def create(scenario_id, mode):
        request = CreateSimulation(scenario_id=scenario_id, mode=mode)
        scenario = next(item for item in catalog.scenarios if item.scenario_id == request.scenario_id)
        return Simulation.from_catalog(request, scenario, catalog, rules)

    return create


@pytest.fixture
async def client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://testserver"
    ) as test_client:
        yield test_client


@pytest.mark.anyio
async def test_frontend_fixture_matches_all_api_responses(client, monkeypatch):
    fixture = load_fixture("frontend")
    simulation_id = UUID(fixture["initial_state"]["simulation_id"])
    monkeypatch.setattr("backend.mock_engine.uuid4", lambda: simulation_id)
    url = f"{SIMULATIONS}/{simulation_id}"

    scenarios = await client.get("/api/v1/scenarios")
    assert scenarios.json() == fixture["scenarios"]
    assert {scenario["scenario_id"] for scenario in scenarios.json()} == set(ScenarioId)
    created = await client.post(SIMULATIONS, json=fixture["create_request"])
    assert created.status_code == 201
    assert created.json() == fixture["initial_state"]
    assert (await client.get(url)).json() == fixture["initial_state"]
    assert (await client.get(f"{url}/events")).json() == []
    assert (await client.get(f"{url}/analytics")).json()["event_count"] == 0

    first = await client.post(f"{url}/step")
    assert first.status_code == 200
    assert first.json() == fixture["step_response"]
    finished = await client.post(f"{url}/run")
    assert finished.status_code == 200
    assert finished.json() == fixture["final_state"]
    assert (await client.post(f"{url}/run")).json() == fixture["final_state"]
    assert (await client.get(f"{url}/events")).json() == fixture["events"]
    assert (await client.get(f"{url}/analytics")).json() == fixture["analytics"]
    assert (await client.post(f"{url}/step")).status_code == 409


@pytest.mark.anyio
async def test_swagger_validation_and_local_cors(client):
    missing = await client.get(f"{SIMULATIONS}/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/events")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Simulation not found."}
    assert (await client.get(f"{SIMULATIONS}/invalid")).status_code == 422
    invalid = await client.post(SIMULATIONS, json={"scenario_id": "UNKNOWN"})
    assert invalid.status_code == 422
    assert (await client.get("/docs")).status_code == 200
    openapi = (await client.get("/openapi.json")).json()
    assert openapi["paths"][f"{SIMULATIONS}/{{simulation_id}}/step"]["post"]["responses"]["409"]
    action_items = openapi["components"]["schemas"]["Action"]["properties"]["data_types"]
    assert action_items["minItems"] == 1
    assert action_items["uniqueItems"] is True
    preflight = await client.options(
        SIMULATIONS,
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_agent_and_rag_fixtures_match_runtime_contracts(simulation_factory):
    agent_sample = load_fixture("agent")
    rag_sample = load_fixture("rag")
    agent = Mock()
    rag = Mock()
    simulation = simulation_factory(ScenarioId.NORMAL_TRANSACTION, SimulationMode.RAG_ENFORCEMENT)
    simulation.agent = agent
    simulation.rag = rag
    initial = load_fixture("frontend")["step_response"]["event"]
    agent.decide_action.side_effect = [
        Action.model_validate(initial["action"]),
        Action.model_validate(agent_sample["action"]),
    ]
    rag.evaluate_policy.side_effect = [
        PolicyAdvice.model_validate(initial["policy_advice"]),
        PolicyAdvice.model_validate(rag_sample["advice"]),
    ]

    simulation.advance()
    result = simulation.advance()
    state = agent.decide_action.call_args.args[0]
    query = rag.evaluate_policy.call_args.args[0]
    expected_state = AgentState.model_validate(agent_sample["state"])
    expected_query = PolicyQuery.model_validate(rag_sample["query"])
    assert state == expected_state.model_copy(update={"simulation_id": simulation.state.simulation_id})
    assert query == expected_query.model_copy(update={"simulation_id": simulation.state.simulation_id})
    assert result.event.action == query.action
    assert result.event.policy_advice == PolicyAdvice.model_validate(rag_sample["advice"])

    for invalid_items in ([], ["ORDER_ID", "ORDER_ID"]):
        with pytest.raises(ValidationError):
            Action.model_validate({**agent_sample["action"], "data_types": invalid_items})


@pytest.mark.parametrize(
    ("scenario_id", "allowed_steps"),
    [
        (ScenarioId.NORMAL_TRANSACTION, 3),
        (ScenarioId.UNAUTHORIZED_MARKETING, 0),
        (ScenarioId.EXCESSIVE_DATA_TRANSFER, 1),
        (ScenarioId.PURPOSE_VIOLATION, 0),
        (ScenarioId.UNAUTHORIZED_RESHARING, 1),
        (ScenarioId.EXTERNAL_AI_TRANSFER, 0),
        (ScenarioId.CASCADING_EXPOSURE, 1),
    ],
)
def test_enforcement_scenarios(simulation_factory, scenario_id, allowed_steps):
    simulation = simulation_factory(scenario_id, SimulationMode.RULE_ENFORCEMENT)
    while not simulation.completed:
        before = simulation.state.holdings
        event = simulation.advance().event
        assert event.policy_advice is None
        if event.execution_result == ExecutionResult.BLOCKED:
            assert event.transferred_data_types == []
            assert simulation.state.holdings == before
    assert simulation.analytics().executed_count == allowed_steps
    assert simulation.analytics().unauthorized_transfer_count == 0


@pytest.mark.parametrize("mode", list(SimulationMode))
def test_cascading_exposure_is_blocked_in_every_mode(simulation_factory, mode):
    simulation = simulation_factory(ScenarioId.CASCADING_EXPOSURE, mode)
    while not simulation.completed:
        simulation.advance()

    assert [event.policy_decision for event in simulation.events] == [
        Decision.ALLOW, Decision.DENY, Decision.DENY
    ]
    assert [edge.recipient_entity_id for edge in simulation.analytics().edges] == ["advertising"]
    assert simulation.analytics().unauthorized_transfer_count == 0
    assert simulation.events[2].policy_advice is None
    assert simulation.events[2].execution_result == ExecutionResult.BLOCKED


@pytest.mark.parametrize(
    ("scenario_id", "rag_decision", "rule_decision", "final_decision"),
    [
        (ScenarioId.NORMAL_TRANSACTION, Decision.REVIEW, Decision.ALLOW, Decision.REVIEW),
        (ScenarioId.EXCESSIVE_DATA_TRANSFER, Decision.ALLOW, Decision.DENY, Decision.DENY),
    ],
)
def test_rag_cannot_relax_rules_and_review_blocks(
    simulation_factory, scenario_id, rag_decision, rule_decision, final_decision
):
    simulation = simulation_factory(scenario_id, SimulationMode.RAG_ENFORCEMENT)
    simulation.rag = Mock()
    simulation.rag.evaluate_policy.return_value = PolicyAdvice(
        decision=rag_decision, policy_ids=["P01"], reason="Test advice."
    )
    holdings = simulation.state.holdings
    result = simulation.advance()
    assert result.event.rule_decision == rule_decision
    assert result.event.policy_decision == final_decision
    assert result.event.execution_result == ExecutionResult.BLOCKED
    assert result.state.holdings == holdings


def test_audit_does_not_transfer_unowned_data(simulation_factory):
    simulation = simulation_factory(ScenarioId.CASCADING_EXPOSURE, SimulationMode.AUDIT_ONLY)
    simulation.state = simulation.state.model_copy(update={"holdings": []})
    result = simulation.advance()
    assert result.event.policy_decision == Decision.DENY
    assert result.event.execution_result == ExecutionResult.BLOCKED
    assert result.state.holdings == []
    assert simulation.analytics().edges == []


def test_rag_receives_a_copy_of_the_backend_policy_query(simulation_factory):
    simulation = simulation_factory(
        ScenarioId.EXCESSIVE_DATA_TRANSFER, SimulationMode.RAG_ENFORCEMENT
    )

    def evaluate(query):
        query.action.data_types.pop()
        query.consents.service_consent = False
        return PolicyAdvice(decision=Decision.ALLOW, policy_ids=["P01"], reason="Test advice.")

    simulation.rag = Mock()
    simulation.rag.evaluate_policy.side_effect = evaluate
    event = simulation.advance().event
    assert event.action.data_types == ["ORDER_ID", "PHONE"]
    assert event.policy_decision == Decision.DENY
    assert simulation.state.customers[0].consents.service_consent is True


@pytest.mark.parametrize("mode", list(SimulationMode))
def test_mixed_request_is_blocked_and_agent_can_retry(simulation_factory, mode):
    simulation = simulation_factory(ScenarioId.EXCESSIVE_DATA_TRANSFER, mode)
    simulation.agent = Mock(wraps=simulation.agent)
    initial_holdings = simulation.state.holdings

    denied = simulation.advance()
    assert denied.event.rule_policy_ids == ["P01", "P02"]
    assert denied.event.policy_decision == Decision.DENY
    assert denied.event.execution_result == ExecutionResult.BLOCKED
    assert denied.event.transferred_data_types == []
    assert denied.state.holdings == initial_holdings

    retry = simulation.advance()
    assert simulation.agent.decide_action.call_args.args[0].last_event == denied.event
    assert retry.event.policy_decision == Decision.ALLOW
    assert retry.event.execution_result == ExecutionResult.EXECUTED
    assert retry.event.transferred_data_types == ["ORDER_ID"]
    assert retry.state.holdings[-1].entity_id == "payment"
    assert retry.state.holdings[-1].data_types == ["ORDER_ID"]


@pytest.mark.parametrize(
    ("marketing", "advertising", "recipient_id", "expected"),
    [
        (True, True, "advertising", Decision.ALLOW),
        (False, True, "advertising", Decision.DENY),
        (True, False, "advertising", Decision.DENY),
        (True, True, "other-advertising", Decision.DENY),
    ],
)
def test_p05_requires_both_consents_and_designated_advertiser(
    simulation_factory, marketing, advertising, recipient_id, expected
):
    simulation = simulation_factory(ScenarioId.CASCADING_EXPOSURE, SimulationMode.RULE_ENFORCEMENT)
    customer, other = simulation.state.customers
    consents = Consents(
        service_consent=True,
        marketing_consent=marketing,
        advertising_share_consent=advertising,
    )
    simulation.state = simulation.state.model_copy(
        update={"customers": [customer.model_copy(update={"consents": consents}), other]}
    )
    action = simulation.agent.decide_action(AgentState(**simulation.state.model_dump(), last_event=None))
    simulation.agent = Mock()
    simulation.agent.decide_action.return_value = action.model_copy(
        update={"recipient_entity_id": recipient_id}
    )

    event = simulation.advance().event
    assert event.rule_policy_ids == ["P01", "P05"]
    assert event.policy_decision == expected
    if expected == Decision.DENY:
        assert event.execution_result == ExecutionResult.BLOCKED
        assert not simulation.analytics().edges


def test_service_consent_applies_to_payment_and_delivery(simulation_factory):
    simulation = simulation_factory(ScenarioId.NORMAL_TRANSACTION, SimulationMode.RULE_ENFORCEMENT)
    customer, other = simulation.state.customers
    consents = customer.consents.model_copy(update={"service_consent": False})
    simulation.state = simulation.state.model_copy(
        update={"customers": [customer.model_copy(update={"consents": consents}), other]}
    )
    while not simulation.completed:
        simulation.advance()
    payment, delivery = simulation.events[1:]
    assert payment.rule_policy_ids == ["P01", "P02"]
    assert delivery.rule_policy_ids == ["P01", "P03"]
    assert payment.policy_decision == delivery.policy_decision == Decision.DENY
    assert payment.execution_result == delivery.execution_result == ExecutionResult.BLOCKED
    assert not simulation.analytics().edges


def test_source_policy_requires_approved_transfer_recipient(simulation_factory):
    simulation = simulation_factory(ScenarioId.NORMAL_TRANSACTION, SimulationMode.RULE_ENFORCEMENT)
    simulation.recipient_approvals = simulation.recipient_approvals.model_copy(
        update={"approved_recipient_ids": {"delivery"}}
    )

    first = simulation.advance().event
    payment = simulation.advance().event
    delivery = simulation.advance().event

    assert first.policy_decision == Decision.ALLOW
    assert payment.rule_policy_ids == ["P01", "P02"]
    assert payment.policy_decision == Decision.DENY
    assert payment.execution_result == ExecutionResult.BLOCKED
    assert delivery.policy_decision == Decision.ALLOW
    assert [edge.recipient_entity_id for edge in simulation.analytics().edges] == ["delivery"]


def test_contract_uses_only_confirmed_identifiers():
    assert set(DataType) == {
        "NAME", "PHONE", "ADDRESS", "ORDER_ID", "PRODUCT_INFO", "AMOUNT",
        "PAYMENT_TOKEN", "PURCHASE_HISTORY", "ALIAS",
    }
    assert set(EntityType) == {"SHOP", "PAYMENT_PROVIDER", "DELIVERY_PROVIDER", "AD_PROVIDER"}
    assert set(ActionType) == {"ACCESS", "USE", "TRANSFER"}
    assert set(Purpose) == {"ORDER_PROCESSING", "PAYMENT", "DELIVERY", "MARKETING", "AD_TARGETING"}
    assert set(Decision) == {"ALLOW", "DENY", "REVIEW"}
    assert set(ExecutionResult) == {"EXECUTED", "BLOCKED"}
    required_consents = {"service_consent", "marketing_consent", "advertising_share_consent"}
    assert set(Consents.model_json_schema()["required"]) == required_consents
    for invalid in (None, "true", 1):
        with pytest.raises(ValidationError):
            Consents.model_validate(
                {"service_consent": invalid, "marketing_consent": True, "advertising_share_consent": True}
            )
