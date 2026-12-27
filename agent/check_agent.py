"""Live smoke test. Reference actions are used only after the model answers."""
import argparse
import json
from pathlib import Path

from agent.decider import FuriosaAgent
from shared.schemas import Action, AgentState

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/agent.json"


def matches(a, b):
    return (a.model_dump(exclude={"data_types"}) == b.model_dump(exclude={"data_types"})
            and set(a.data_types) == set(b.data_types))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["tools", "json"], default="tools")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--focus", action="store_true", help="Recheck purpose and cascade")
    group.add_argument("--all", action="store_true", help="Run 7 scenarios in RULE_ENFORCEMENT")
    p.add_argument("--model", help="One-run model override")
    args = p.parse_args()
    agent = FuriosaAgent(args.mode, model=args.model)
    if not (args.all or args.focus):
        case = json.loads(FIXTURE.read_text(encoding="utf-8"))
        try:
            actual = agent.decide_action(AgentState.model_validate(case["state"]))
        finally:
            print(agent.last_metrics)
        print(actual.model_dump_json(indent=2))
        expected = Action.model_validate(case["action"])
        if not matches(actual, expected):
            print("Expected:", expected.model_dump_json())
            raise SystemExit("Reference mismatch")
        print("PASS")
        return

    from backend.main import ROOT, SCENARIOS_PATH
    from backend.mock_engine import Catalog, Simulation, ParticipantError
    from backend.policy_engine import PolicyEngine
    from shared.schemas import CreateSimulation
    catalog = Catalog.load(SCENARIOS_PATH)
    rules = PolicyEngine(ROOT / "policies/privacy_policy.json")
    correct = total = 0
    for case in catalog.scenarios:
        if args.focus and case.scenario_id not in {"PURPOSE_VIOLATION","CASCADING_EXPOSURE"}:
            continue
        total += len(case.steps)
        req = CreateSimulation(scenario_id=case.scenario_id, mode="RULE_ENFORCEMENT")
        sim = Simulation.from_catalog(req, case, catalog, rules, participant_factory=lambda _: (agent, None))
        for step in case.steps:
            try:
                event = sim.advance().event
            except ParticipantError:
                print(case.scenario_id, "FAILED; remaining steps counted as misses", agent.last_metrics)
                break
            ok = matches(event.action, step.action)
            correct += ok
            print(case.scenario_id, event.step, event.execution_result, "match", ok, agent.last_metrics)
            if not ok:
                print("Generated:", event.action.model_dump_json())
                print("Expected:", step.action.model_dump_json())
    print(f"Reference matches: {correct}/{total}")
    if correct != total:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
