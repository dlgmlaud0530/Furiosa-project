import pytest
from agent.test_decider import CAT, STATE
from agent.decider import tools_for, validate, OutputError
from shared.schemas import AgentState


@pytest.mark.parametrize("scenario,step", [
    ("PURPOSE_VIOLATION",0), ("EXTERNAL_AI_TRANSFER",0),
    ("UNAUTHORIZED_RESHARING",0), ("UNAUTHORIZED_RESHARING",1),
    ("CASCADING_EXPOSURE",2)])
def test_observed_mismatches(scenario, step):
    case = next(c for c in CAT.scenarios if c.scenario_id == scenario)
    event = STATE.last_event.model_copy(update={"action":case.steps[step-1].action,
        "execution_result":"BLOCKED" if step == 2 else "EXECUTED"}) if step else None
    state = STATE.model_copy(update=dict(scenario_id=case.scenario_id, last_event=event,
                                          step=step,total_steps=len(case.steps)))
    correct = case.steps[step].action
    assert validate(correct,state) == correct
    for tool in tools_for(state):
        assert tool["function"]["parameters"]["properties"]["customer_id"]["enum"] == ["customer-001"]
    bad = correct.model_dump(mode="json")
    if scenario == "CASCADING_EXPOSURE":
        bad.update(source_entity_id="advertising",purpose="AD_TARGETING")
    else:
        bad.update(customer_id="customer-002")
        if scenario == "UNAUTHORIZED_RESHARING":
            bad.update(source_entity_id="delivery",recipient_entity_id="advertising",
                       purpose="DELIVERY",data_types=["ORDER_ID","ADDRESS"])
    with pytest.raises(OutputError):
        validate(type(correct).model_validate(bad),state)
