"""Network-free API tests with injected model responses."""
import json
import httpx2
import pytest
from openai import OpenAI
from fastapi.testclient import TestClient

from agent.decider import FuriosaAgent
from agent.check_agent import FIXTURE
from backend.main import SCENARIOS_PATH, create_app
from backend.mock_engine import Catalog, ScriptedParticipants
from shared.schemas import AgentState, Action, SimulationMode

CAT = Catalog.load(SCENARIOS_PATH)
CASE = json.loads(FIXTURE.read_text(encoding="utf-8"))
STATE = AgentState.model_validate(CASE["state"])
EXPECTED = Action.model_validate(CASE["action"])


def response(action):
    args = action.model_dump(mode="json")
    name = args.pop("action_type").lower() + "_data"
    return {"id": "mock", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


def client_with(calls, mode="tools"):
    def respond(request):
        body = json.loads(request.content)
        assert body["chat_template_kwargs"]["enable_thinking"] is False
        state = json.loads(body["messages"][-1]["content"].split("\n")[0])
        scoped = state["scenario_id"] in {"UNAUTHORIZED_RESHARING", "CASCADING_EXPOSURE", "PURPOSE_VIOLATION"}
        assert len(body.get("tools", [])) == ((1 if scoped else 3) if mode == "tools" else 0)
        msg = {"role": "assistant", "content": None}
        if mode == "tools":
            msg["tool_calls"] = calls()
        else:
            msg["content"] = EXPECTED.model_dump_json()
        choice = dict(index=0, message=msg, finish_reason="tool_calls" if mode == "tools" else "stop")
        return httpx2.Response(200, json=dict(id="x", created=1, object="chat.completion",
                                             model="mock", choices=[choice]))
    # SDK builds the real request, MockTransport replaces only the network.
    return OpenAI(api_key="mock", base_url="https://test.invalid/v1", max_retries=0,
                  http_client=httpx2.Client(transport=httpx2.MockTransport(respond)))


@pytest.mark.parametrize("mode", ["tools", "json"])
def test_sdk(mode):
    with client_with(lambda: [response(EXPECTED)], mode) as client:
        agent = FuriosaAgent(mode, completion=client.chat.completions.create)
        assert agent.decide_action(STATE) == EXPECTED


@pytest.mark.parametrize("case", CAT.scenarios, ids=lambda c: c.scenario_id.value)
@pytest.mark.parametrize("mode", list(SimulationMode))
def test_backend(case, mode):
    steps = iter(case.steps)
    with client_with(lambda: [response(next(steps).action)]) as client:
        agent = FuriosaAgent(completion=client.chat.completions.create)
        app = create_app(participant_factory=lambda _: (agent, ScriptedParticipants(case.steps)))
        with TestClient(app) as api:
            path = "/api/v1/simulations"
            created = api.post(path, json=dict(scenario_id=case.scenario_id, mode=mode))
            url = path + "/" + created.json()["simulation_id"]
            assert api.post(url + "/run").status_code == 200
            events = api.get(url + "/events").json()
            assert [e["action"] for e in events] == [s.action.model_dump(mode="json") for s in case.steps]
            if case.scenario_id == "EXCESSIVE_DATA_TRANSFER":
                assert events[0]["policy_decision"] == "DENY"
                assert events[0]["execution_result"] == ("EXECUTED" if mode == "AUDIT_ONLY" else "BLOCKED")


@pytest.mark.parametrize("bad", ["multiple","empty","malformed","customer","duplicate","source","name"])
def test_invalid(bad):
    call = response(EXPECTED)
    fn = call["function"]
    args = json.loads(fn["arguments"])
    if bad == "customer":
        args["customer_id"] = "unknown"
    if bad == "source":
        args["source_entity_id"] = args["recipient_entity_id"]
    if bad == "duplicate":
        args["data_types"] *= 2
    if bad == "name":
        fn["name"] = "unknown"
    fn["arguments"] = "{" if bad == "malformed" else json.dumps(args)
    calls = [call] * {"multiple": 2, "empty": 0}.get(bad, 1)
    with client_with(lambda: calls) as client:
        agent = FuriosaAgent(completion=client.chat.completions.create)
        with pytest.raises(ValueError):
            agent.decide_action(STATE)
        assert agent.last_metrics["attempts"] == 2


def test_live_factory(monkeypatch):
    from agent.live import create_app as factory
    import importlib.util
    monkeypatch.setenv("FURIOSA_MODEL", "mock")
    monkeypatch.setenv("FURIOSA_BASE_URL", "https://test.invalid/v1")
    monkeypatch.setenv("FURIOSA_API_KEY", "mock")
    monkeypatch.setenv("PRIVACYTRACE_AGENT_MODE", "tools")
    case = CAT.scenarios[0]
    monkeypatch.setattr("agent.llm_client.create_client",
                        lambda: client_with(lambda: [response(case.steps[0].action)]))
    modes = ["RULE_ENFORCEMENT"]
    if importlib.util.find_spec("rag.evaluator"):
        modes.append("RAG_ENFORCEMENT")
        def offline(*args, **kwargs):
            raise TimeoutError("offline test")
        monkeypatch.setattr("rag.retriever.embed_documents", offline)
    with TestClient(factory()) as api:
        for mode in modes:
            path = "/api/v1/simulations"
            created = api.post(path, json=dict(scenario_id=case.scenario_id, mode=mode))
            step = api.post(path + "/" + created.json()["simulation_id"] + "/step")
            event = step.json()["event"]
            if mode == "RAG_ENFORCEMENT":
                assert event["policy_advice"]["decision"] == "REVIEW"
                assert event["execution_result"] == "BLOCKED"
            else:
                assert event["execution_result"] == "EXECUTED"
