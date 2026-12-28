"""Export browser demo data from the team's existing mock simulator."""

import json
import sys
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.mock_engine import Catalog, Simulation
from backend.policy_engine import PolicyEngine
from shared.schemas import CreateSimulation, SimulationMode

catalog = Catalog.load(ROOT / "tests/fixtures/scenarios.json")
rules = PolicyEngine(ROOT / "policies/privacy_policy.json")
results = {}
for scenario in catalog.scenarios:
    results[scenario.scenario_id] = {}
    for mode in SimulationMode:
        request = CreateSimulation(scenario_id=scenario.scenario_id, mode=mode)
        simulation = Simulation.from_catalog(request, scenario, catalog, rules)
        # Use a stable demo ID so regenerating unchanged fixtures produces no diff.
        simulation.state = simulation.state.model_copy(
            update={"simulation_id": uuid5(NAMESPACE_URL, f"privacytrace/{scenario.scenario_id}/{mode}")}
        )
        initial_state = simulation.state.model_dump(mode="json")
        while not simulation.completed:
            simulation.advance()
        results[scenario.scenario_id][mode] = {
            "initialState": initial_state,
            "state": simulation.state.model_dump(mode="json"),
            "events": [event.model_dump(mode="json") for event in simulation.events],
            "analytics": simulation.analytics().model_dump(mode="json"),
        }

target = ROOT / "frontend/src/mock-results.json"
target.write_text(json.dumps(results, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
