"""In-process contracts for the independently developed Agent and RAG."""

from typing import Protocol

from shared.schemas import Action, AgentState, PolicyAdvice, PolicyQuery


class ActionDecider(Protocol):
    def decide_action(self, state: AgentState) -> Action: ...


class PolicyEvaluator(Protocol):
    def evaluate_policy(self, query: PolicyQuery) -> PolicyAdvice: ...
