"""PrivacyTrace API with scripted or injected simulation participants."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from uuid import UUID

from fastapi import APIRouter, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.mock_engine import Catalog, ParticipantError, ParticipantFactory, Simulation
from backend.policy_engine import PolicyEngine
from shared.schemas import Analytics, ApiError, CreateSimulation, Event, ScenarioSummary, State, StepResult

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS_PATH = ROOT / "tests" / "fixtures" / "scenarios.json"
NOT_FOUND = {404: {"model": ApiError, "description": "Simulation not found"}}
PARTICIPANT_FAILURE = {
    502: {
        "model": ApiError,
        "description": "Agent 또는 RAG 연동 실패. 실패한 단계의 상태와 이벤트는 저장되지 않습니다.",
    }
}


class SimulationSession:
    def __init__(self, simulation: Simulation):
        self.simulation = simulation
        self.lock = Lock()


def create_app(
    *, participant_factory: ParticipantFactory | None = None, catalog: Catalog | None = None
) -> FastAPI:
    if catalog is None:
        catalog = Catalog.load(SCENARIOS_PATH)
    rules = PolicyEngine(ROOT / "policies" / "privacy_policy.json")
    scenarios = {scenario.scenario_id: scenario for scenario in catalog.scenarios}
    sessions: dict[UUID, SimulationSession] = {}
    registry_lock = Lock()

    app = FastAPI(title="PrivacyTrace API", version="1.0.0")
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

    @app.exception_handler(ParticipantError)
    async def participant_error(request: Request, exc: ParticipantError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_502_BAD_GATEWAY, content={"detail": str(exc)})

    @contextmanager
    def locked_simulation(simulation_id: UUID) -> Iterator[Simulation]:
        with registry_lock:
            session = sessions.get(simulation_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Simulation not found.")
        with session.lock:
            yield session.simulation

    @router.get("/scenarios", tags=["Scenarios"])
    def list_scenarios() -> list[ScenarioSummary]:
        return [scenario.summary() for scenario in scenarios.values()]

    @router.post(
        "/simulations",
        status_code=status.HTTP_201_CREATED,
        responses=PARTICIPANT_FAILURE,
        tags=["Simulations"],
    )
    def create_simulation(request: CreateSimulation) -> State:
        """감사 모드는 실행 전제 조건을 충족하면 정책 위반도 가상으로 실행하고 기록합니다."""
        simulation = Simulation.from_catalog(
            request, scenarios[request.scenario_id], catalog, rules,
            participant_factory=participant_factory,
        )
        initial_state = simulation.state
        with registry_lock:
            sessions[initial_state.simulation_id] = SimulationSession(simulation)
        return initial_state

    @router.get("/simulations/{simulation_id}", responses=NOT_FOUND, tags=["Simulations"])
    def get_state(simulation_id: UUID) -> State:
        with locked_simulation(simulation_id) as simulation:
            return simulation.state

    @router.post(
        "/simulations/{simulation_id}/step",
        responses={
            **NOT_FOUND,
            **PARTICIPANT_FAILURE,
            409: {"model": ApiError, "description": "Simulation already completed"},
        },
        tags=["Simulations"],
    )
    def advance_simulation(simulation_id: UUID) -> StepResult:
        with locked_simulation(simulation_id) as simulation:
            if simulation.completed:
                raise HTTPException(status_code=409, detail="Simulation is already completed.")
            return simulation.advance()

    @router.post(
        "/simulations/{simulation_id}/run",
        responses={**NOT_FOUND, **PARTICIPANT_FAILURE},
        tags=["Simulations"],
    )
    def run_simulation(simulation_id: UUID) -> State:
        """남은 단계를 실행합니다. 502 이후 같은 UUID로 호출하면 실패한 단계부터 재개합니다."""
        with locked_simulation(simulation_id) as simulation:
            while not simulation.completed:
                simulation.advance()
            return simulation.state

    @router.get("/simulations/{simulation_id}/events", responses=NOT_FOUND, tags=["Simulations"])
    def list_events(simulation_id: UUID) -> list[Event]:
        with locked_simulation(simulation_id) as simulation:
            return list(simulation.events)

    @router.get("/simulations/{simulation_id}/analytics", responses=NOT_FOUND, tags=["Simulations"])
    def get_analytics(simulation_id: UUID) -> Analytics:
        """비인가 전송 수는 DENY 또는 REVIEW로 판단했지만 실행한 전송만 집계합니다."""
        with locked_simulation(simulation_id) as simulation:
            return simulation.analytics()

    app.include_router(router)
    return app


app = create_app()
