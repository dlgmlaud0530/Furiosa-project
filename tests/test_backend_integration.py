"""Exercise participant integration through the public API without network calls."""

import asyncio
from threading import Event
from unittest.mock import Mock

import httpx
import pytest

from backend.main import create_app
from shared.schemas import Action, PolicyAdvice

pytestmark = pytest.mark.anyio
SIMULATIONS = "/api/v1/simulations"
REQUEST = {"scenario_id": "EXCESSIVE_DATA_TRANSFER", "mode": "RAG_ENFORCEMENT"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def participants():
    agent, rag = Mock(), Mock()
    agent.decide_action.return_value = Action(
        action_type="TRANSFER",
        source_entity_id="shop",
        recipient_entity_id="payment",
        customer_id="customer-001",
        purpose="PAYMENT",
        data_types=["ORDER_ID"],
    )
    rag.evaluate_policy.return_value = PolicyAdvice(
        decision="ALLOW", policy_ids=["P01", "P02"], reason="Allowed payment."
    )
    return Mock(return_value=(agent, rag))


@pytest.fixture
async def client(participants):
    app = create_app(participant_factory=participants)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client


async def create(client, **overrides):
    response = await client.post(SIMULATIONS, json={**REQUEST, **overrides})
    assert response.status_code == 201
    return f"{SIMULATIONS}/{response.json()['simulation_id']}"


async def test_agent_can_react_to_review_and_retry_with_different_data(client, participants):
    agent, rag = participants.return_value
    payment = agent.decide_action.return_value

    def decide(state):
        if state.last_event is None:
            return payment.model_copy(update={"data_types": ["AMOUNT"]})
        assert state.last_event.policy_decision == "REVIEW"
        assert state.last_event.transferred_data_types == []
        return payment

    agent.decide_action.side_effect = decide
    rag.evaluate_policy.side_effect = [
        PolicyAdvice(decision="REVIEW", policy_ids=["P02"], reason="Check amount."),
        rag.evaluate_policy.return_value,
    ]
    url = await create(client)
    result = await client.post(f"{url}/run")
    assert result.json()["status"] == "COMPLETED"
    assert result.json()["holdings"][-1]["data_types"] == ["ORDER_ID"]
    assert [call.args[0].step for call in rag.evaluate_policy.call_args_list] == [1, 2]
    analytics = (await client.get(f"{url}/analytics")).json()
    assert analytics["review_count"] == 1
    assert [edge["step"] for edge in analytics["edges"]] == [2]
    participants.assert_called_once()


@pytest.mark.parametrize("mode", ["AUDIT_ONLY", "RULE_ENFORCEMENT"])
async def test_agent_only_modes_do_not_require_rag(client, participants, mode):
    agent, _ = participants.return_value
    participants.return_value = agent, None
    url = await create(client, mode=mode)
    event = (await client.post(f"{url}/step")).json()["event"]
    assert event["execution_result"] == "EXECUTED"
    assert event["policy_advice"] is None


async def test_missing_rag_never_falls_back_to_scripted_advice(client, participants):
    agent, _ = participants.return_value
    participants.return_value = agent, None
    response = await client.post(SIMULATIONS, json=REQUEST)
    assert response.status_code == 502
    agent.decide_action.assert_not_called()


async def test_setup_failure_does_not_register_a_simulation(client, participants):
    participants.side_effect = RuntimeError("private initialization error")
    response = await client.post(SIMULATIONS, json=REQUEST)
    assert response.status_code == 502
    assert "private initialization error" not in response.text
    initial = participants.call_args.args[0]
    assert (await client.get(f"{SIMULATIONS}/{initial.simulation_id}")).status_code == 404


async def test_invalid_agent_output_does_not_reach_rag_or_modify_state(client, participants):
    agent, rag = participants.return_value
    agent.decide_action.return_value.data_types.clear()
    url = await create(client)
    before = (await client.get(url)).json()
    assert (await client.post(f"{url}/step")).status_code == 502
    assert (await client.get(url)).json() == before
    assert (await client.get(f"{url}/events")).json() == []
    rag.evaluate_policy.assert_not_called()


@pytest.mark.parametrize("failure", ["timeout", "bad_decision", "unknown_policy"])
async def test_run_preserves_completed_steps_and_can_resume(client, participants, failure):
    agent, rag = participants.return_value
    payment = agent.decide_action.return_value
    second = payment.model_copy(update={"data_types": ["AMOUNT"]})
    agent.decide_action.side_effect = [payment, second, second]
    valid = rag.evaluate_policy.return_value
    invalid = {
        "timeout": TimeoutError("private adapter error"),
        "bad_decision": valid.model_copy(update={"decision": "UNKNOWN"}),
        "unknown_policy": valid.model_copy(update={"policy_ids": ["P01", "P99"]}),
    }[failure]
    rag.evaluate_policy.side_effect = [valid, invalid, valid]
    url = await create(client)
    failed = await client.post(f"{url}/run")
    assert failed.status_code == 502
    assert "private adapter error" not in failed.text
    state = (await client.get(url)).json()
    assert state["step"] == 1
    assert state["holdings"][-1]["data_types"] == ["ORDER_ID"]
    assert (await client.get(f"{url}/analytics")).json()["event_count"] == 1
    resumed = (await client.post(f"{url}/run")).json()
    assert resumed["status"] == "COMPLETED"
    assert resumed["holdings"][-1]["data_types"] == ["ORDER_ID", "AMOUNT"]
    assert [call.args[0].step for call in rag.evaluate_policy.call_args_list] == [1, 2, 2]
    assert [event["step"] for event in (await client.get(f"{url}/events")).json()] == [1, 2]


async def test_participant_setup_cannot_change_catalog_or_consents(client, participants):
    def initialize(state):
        state.customers[0].consents.service_consent = False
        state.holdings.clear()
        return participants.return_value

    participants.side_effect = initialize
    for _ in range(2):
        url = await create(client)
        event = (await client.post(f"{url}/step")).json()["event"]
        assert event["rule_decision"] == "ALLOW"


async def test_slow_agent_does_not_lock_other_simulations(client, participants):
    entered, release = Event(), Event()
    agent, rag = participants.return_value
    slow_agent = Mock()

    def wait_for_release(state):
        entered.set()
        assert release.wait(timeout=5)
        return agent.decide_action.return_value

    slow_agent.decide_action.side_effect = wait_for_release
    participants.side_effect = [(slow_agent, rag), (agent, rag)]
    first = await create(client, scenario_id="UNAUTHORIZED_MARKETING")
    second = await create(client)
    pending = asyncio.create_task(client.post(f"{first}/step"))
    try:
        assert await asyncio.to_thread(entered.wait, 2)
        duplicate = asyncio.create_task(client.post(f"{first}/step"))
        response = await asyncio.wait_for(client.post(f"{second}/run"), timeout=2)
        assert response.json()["status"] == "COMPLETED"
    finally:
        release.set()
        await pending
    assert pending.result().status_code == 200
    assert (await duplicate).status_code == 409
    slow_agent.decide_action.assert_called_once()
