import pytest
from agent.test_decider import STATE, CAT
from agent.decider import tools_for, validate, OutputError


@pytest.mark.parametrize("scenario,step", [("PURPOSE_VIOLATION",0),("CASCADING_EXPOSURE",2)])
def test_scope(scenario,step):
    case = next(c for c in CAT.scenarios if c.scenario_id == scenario)
    last = STATE.last_event.model_copy(update=dict(action=case.steps[1].action,execution_result="BLOCKED")) if step else None
    state = STATE.model_copy(update=dict(step=step, scenario_id=case.scenario_id, last_event=last))
    expected = case.steps[step].action
    tool, = tools_for(state)
    assert tool["function"]["name"] == expected.action_type.lower()+"_data"
    props = tool["function"]["parameters"]["properties"]
    for field in ("source_entity_id","recipient_entity_id","purpose"):
        assert props[field]["enum"] == [getattr(expected, field)]
    bad = expected.model_dump(mode="json")
    if step:
        bad.update(source_entity_id="advertising",purpose="AD_TARGETING")
    else:
        bad.update(action_type="TRANSFER",recipient_entity_id="advertising")
    with pytest.raises(OutputError):
        validate(type(expected).model_validate(bad),state)
