"""Exercise both optional entry points without credentials or live network calls."""

import json
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import httpx
import pytest

from backend.live import create_live_app, create_rag_app
from backend.main import create_app
from shared.schemas import PolicyAdvice, SimulationMode

SIMULATIONS = "/api/v1/simulations"
REQUEST = {"scenario_id": "EXCESSIVE_DATA_TRANSFER", "mode": "RAG_ENFORCEMENT"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def team(monkeypatch):
    agent = MagicMock()
    evaluator = Mock()
    evaluator.return_value.evaluate_policy.return_value = PolicyAdvice(
        decision="ALLOW", policy_ids=["P01", "P02"], reason="Sample advice."
    )
    config = SimpleNamespace(BASE_URL="https://example.invalid", API_KEY="test-only")
    monkeypatch.setitem(sys.modules, "agent.llm_client", agent)
    monkeypatch.setitem(sys.modules, "rag.api_client", config)
    monkeypatch.setitem(sys.modules, "rag.evaluator", SimpleNamespace(RAGPolicyEvaluator=evaluator))
    return agent, evaluator


def client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


def payment(*items, customer="customer-001"):
    return json.dumps({
        "action_type": "TRANSFER",
        "source_entity_id": "shop",
        "recipient_entity_id": "payment",
        "customer_id": customer,
        "purpose": "PAYMENT",
        "data_types": items,
    })


def test_swagger_lists_participant_errors_only_for_mutating_routes(team):
    schema = create_app().openapi()
    for factory in (create_live_app, create_rag_app):
        assert factory().openapi() == schema
    paths = schema["paths"]
    instance = SIMULATIONS + "/{simulation_id}"
    assert set(paths) == {
        "/api/v1/scenarios", SIMULATIONS, instance, instance + "/step",
        instance + "/run", instance + "/events", instance + "/analytics",
    }
    for path, methods in paths.items():
        for method, operation in methods.items():
            if method == "post":
                error = operation["responses"]["502"]["content"]["application/json"]["schema"]
                assert error["$ref"] == "#/components/schemas/ApiError"
            else:
                assert "502" not in operation["responses"]


def test_rag_startup_requires_configuration_and_never_falls_back(team):
    sys.modules["rag.api_client"].API_KEY = None
    with pytest.raises(RuntimeError, match="FURIOSA_API_KEY"):
        create_rag_app()


@pytest.mark.anyio
@pytest.mark.parametrize("mode", list(SimulationMode))
async def test_fixed_actions_use_real_evaluator_only_in_rag_mode(team, mode):
    agent, evaluator = team
    async with client_for(create_rag_app()) as client:
        created = await client.post(SIMULATIONS, json={**REQUEST, "mode": mode})
        url = f"{SIMULATIONS}/{created.json()['simulation_id']}"
        assert (await client.post(f"{url}/run")).status_code == 200
        first, second = (await client.get(f"{url}/events")).json()
    agent.create_client.assert_not_called()
    assert first["policy_decision"] == "DENY"
    assert first["execution_result"] == ("EXECUTED" if mode == "AUDIT_ONLY" else "BLOCKED")
    assert second["execution_result"] == "EXECUTED"
    if mode == SimulationMode.RAG_ENFORCEMENT:
        evaluator.assert_called_once_with()
        assert evaluator.return_value.evaluate_policy.call_count == 2
        assert first["policy_advice"]["decision"] == "ALLOW"
    else:
        evaluator.assert_not_called()
        assert first["policy_advice"] is None


@pytest.mark.anyio
async def test_dynamic_actions_receive_last_event_and_do_not_commit_invalid_output(team):
    agent, evaluator = team
    agent.generate_response.side_effect = [
        payment("ORDER_ID", "PHONE"),
        "invalid model response",
        payment("AMOUNT"),
    ]
    async with client_for(create_live_app()) as client:
        created = await client.post(SIMULATIONS, json=REQUEST)
        url = f"{SIMULATIONS}/{created.json()['simulation_id']}"
        failure = await client.post(f"{url}/run")
        assert failure.status_code == 502
        assert "invalid model response" not in failure.text
        assert (await client.get(url)).json()["step"] == 1
        (first,) = (await client.get(f"{url}/events")).json()
        assert first["execution_result"] == "BLOCKED"
        retry = (await client.post(f"{url}/step")).json()
        assert retry["state"]["status"] == "COMPLETED"
        assert retry["event"]["transferred_data_types"] == ["AMOUNT"]
    states = [
        json.loads(call.args[1].splitlines()[-1])
        for call in agent.generate_response.call_args_list
    ]
    assert [state["step"] for state in states] == [0, 1, 1]
    assert [state["last_event"] for state in states] == [None, first, first]
    assert agent.create_client.return_value.__exit__.call_count == 3
    assert evaluator.return_value.evaluate_policy.call_count == 2


@pytest.mark.anyio
async def test_dynamic_actions_without_rag_or_access_to_unowned_data(team):
    agent, evaluator = team
    agent.generate_response.return_value = payment("ORDER_ID", customer="customer-002")
    async with client_for(create_live_app()) as client:
        created = await client.post(SIMULATIONS, json={**REQUEST, "mode": "AUDIT_ONLY"})
        url = f"{SIMULATIONS}/{created.json()['simulation_id']}"
        result = (await client.post(f"{url}/step")).json()
    assert result["event"]["execution_result"] == "BLOCKED"
    assert result["state"]["holdings"] == created.json()["holdings"]
    evaluator.assert_not_called()


@pytest.mark.anyio
async def test_valid_review_is_a_completed_step_even_without_evidence(team):
    _, evaluator = team
    evaluator.return_value.evaluate_policy.return_value = PolicyAdvice(
        decision="REVIEW", policy_ids=[], reason="Retrieval unavailable."
    )
    async with client_for(create_rag_app()) as client:
        created = await client.post(SIMULATIONS, json={**REQUEST, "scenario_id": "NORMAL_TRANSACTION"})
        url = f"{SIMULATIONS}/{created.json()['simulation_id']}"
        result = await client.post(f"{url}/step")
        assert result.status_code == 200
        assert result.json()["state"]["step"] == 1
        assert result.json()["event"]["policy_decision"] == "REVIEW"
        assert result.json()["event"]["execution_result"] == "BLOCKED"
        assert (await client.get(f"{url}/analytics")).json()["review_count"] == 1
