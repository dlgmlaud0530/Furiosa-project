from shared.schemas import DataType
import json
import httpx
import pytest
from openai import APIStatusError
from agent.test_output import reply
from agent.test_decider import STATE, EXPECTED, response
from agent.decider import FuriosaAgent, OutputError


def test_previous_step_rejected():
    wrong = STATE.last_event.action.model_dump(mode="json")
    wrong["data_types"] += ["AMOUNT","PAYMENT_TOKEN","NAME","ADDRESS","PHONE"]
    replies = iter([reply(content=json.dumps(wrong)), reply(content=EXPECTED.model_dump_json())])
    a = FuriosaAgent("json", completion=lambda **k: next(replies))
    assert a.decide_action(STATE) == EXPECTED
    assert a.last_metrics["diagnostics"][0]["error"] == "wrong_phase"


def test_no_fake_tool():
    a = FuriosaAgent(completion=lambda **kw: reply(content=EXPECTED.model_dump_json()))
    with pytest.raises(OutputError, match="no_tool_call"):
        a.decide_action(STATE)
    assert [d["selection"] for d in a.last_metrics["diagnostics"]] == ["required", "auto"]


def test_required_unsupported():
    def call(**kwargs):
        if kwargs["tool_choice"] == "required":
            r = httpx.Response(400, request=httpx.Request("POST","https://mock.invalid"))
            raise APIStatusError("invalid", response=r, body=None)
        return reply(response(EXPECTED))
    assert FuriosaAgent(completion=call).decide_action(STATE) == EXPECTED


def test_extra_data():
    a = EXPECTED.model_copy(update={"data_types": EXPECTED.data_types + [DataType.PHONE]})
    agent = FuriosaAgent(completion=lambda **k: reply(response(a)))
    with pytest.raises(OutputError, match="wrong_fields"):
        agent.decide_action(STATE)
