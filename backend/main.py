"""FastAPI endpoints for independent frontend development."""

from pathlib import Path
from threading import Lock
from uuid import UUID

from fastapi import APIRouter, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from backend.mock_engine import Catalog, Simulation
from backend.policy_engine import PolicyEngine
from shared.schemas import Analytics, ApiError, CreateSimulation, Event, ScenarioSummary, State, StepResult

ROOT = Path(__file__).resolve().parents[1]
NOT_FOUND = {404: {"model": ApiError, "description": "Simulation not found"}}


def create_app() -> FastAPI:
    catalog = Catalog.load(ROOT / "tests" / "fixtures" / "scenarios.json")
    rules = PolicyEngine(ROOT / "policies" / "privacy_policy.json")
    scenarios = {scenario.scenario_id: scenario for scenario in catalog.scenarios}
    simulations: dict[UUID, Simulation] = {}
    lock = Lock()

    app = FastAPI(title="PrivacyTrace Mock API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    router = APIRouter(prefix="/api/v1")

    def get_simulation(simulation_id: UUID) -> Simulation:
        simulation = simulations.get(simulation_id)
        if simulation is None:
            raise HTTPException(status_code=404, detail="Simulation not found.")
        return simulation

    @router.get("/scenarios", tags=["Scenarios"])
    def list_scenarios() -> list[ScenarioSummary]:
        return [scenario.summary() for scenario in scenarios.values()]

    @router.post("/simulations", status_code=status.HTTP_201_CREATED, tags=["Simulations"])
    def create_simulation(request: CreateSimulation) -> State:
        simulation = Simulation.from_catalog(request, scenarios[request.scenario_id], catalog, rules)
        with lock:
            simulations[simulation.state.simulation_id] = simulation
        return simulation.state

    @router.get("/simulations/{simulation_id}", responses=NOT_FOUND, tags=["Simulations"])
    def get_state(simulation_id: UUID) -> State:
        with lock:
            return get_simulation(simulation_id).state

    @router.post(
        "/simulations/{simulation_id}/step",
        responses={**NOT_FOUND, 409: {"model": ApiError, "description": "Simulation already completed"}},
        tags=["Simulations"],
    )
    def advance_simulation(simulation_id: UUID) -> StepResult:
        with lock:
            simulation = get_simulation(simulation_id)
            if simulation.completed:
                raise HTTPException(status_code=409, detail="Simulation is already completed.")
            return simulation.advance()

    @router.post("/simulations/{simulation_id}/run", responses=NOT_FOUND, tags=["Simulations"])
    def run_simulation(simulation_id: UUID) -> State:
        with lock:
            simulation = get_simulation(simulation_id)
            while not simulation.completed:
                simulation.advance()
            return simulation.state

    @router.get("/simulations/{simulation_id}/events", responses=NOT_FOUND, tags=["Simulations"])
    def list_events(simulation_id: UUID) -> list[Event]:
        with lock:
            return list(get_simulation(simulation_id).events)

    @router.get("/simulations/{simulation_id}/analytics", responses=NOT_FOUND, tags=["Simulations"])
    def get_analytics(simulation_id: UUID) -> Analytics:
        with lock:
            return get_simulation(simulation_id).analytics()

    app.include_router(router)
    return app


app = create_app()
