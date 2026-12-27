from types import SimpleNamespace as NS
import json
import pytest
from agent.test_decider import STATE, EXPECTED, response
from agent.decider import FuriosaAgent, OutputError


def reply(call=None, content="", finish="stop"):
    calls = [NS(function=NS(**call["function"]))] if call else []
    msg = NS(tool_calls=calls, content=content)
    return NS(choices=[NS(message=msg, finish_reason=finish)])


def test_retry_diagnosis():
    replies = iter([reply(content="private"), reply(response(EXPECTED))])
    agent = FuriosaAgent(completion=lambda **kw: next(replies))
    assert agent.decide_action(STATE) == EXPECTED
    assert agent.last_metrics["diagnostics"][0]["error"] == "no_tool_call"
    assert "private" not in str(agent.last_metrics)


@pytest.mark.parametrize("key,value,err", [
    ("action_type","TRANSFER",None), ("action_type","USE","action_type_conflict"),
    ("purpose","private","purpose.enum"), ("recipient_entity_id","private","unknown recipient")])
def test_contract(key,value,err):
    call = response(EXPECTED)
    args = EXPECTED.model_dump(mode="json")
    args[key] = value
    call["function"]["arguments"] = json.dumps(args)
    agent = FuriosaAgent(completion=lambda **kw: reply(call))
    if err is None:
        assert agent.decide_action(STATE) == EXPECTED
    else:
        with pytest.raises(OutputError, match=err):
            agent.decide_action(STATE)
        assert "private" not in str(agent.last_metrics)


def test_fenced_json():
    text = "```json\n" + EXPECTED.model_dump_json() + "\n```"
    assert FuriosaAgent("json", completion=lambda **kw: reply(content=text)).decide_action(STATE) == EXPECTED
