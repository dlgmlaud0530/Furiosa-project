"""Run with python -m uvicorn agent.live:create_app --factory."""
import os

from backend.main import create_app as make_api
from shared.schemas import SimulationMode
from agent.decider import FuriosaAgent


def create_app():
    from agent import config  # loads local .env before RAG imports
    def participants(state):
        agent = FuriosaAgent(os.getenv("PRIVACYTRACE_AGENT_MODE", "tools"))
        evaluator = None
        if state.mode == SimulationMode.RAG_ENFORCEMENT:
            from rag.evaluator import RAGPolicyEvaluator
            evaluator = RAGPolicyEvaluator(top_k=2, use_reranker=False)
        return agent, evaluator
    return make_api(participant_factory=participants)
