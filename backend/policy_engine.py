"""Backend permission checks for the simulation policy JSON."""

import json
from pathlib import Path

from pydantic import BaseModel

from shared.schemas import (
    ActionType,
    ConsentName,
    DataType,
    Decision,
    EntityType,
    PolicyAdvice,
    PolicyQuery,
    Purpose,
)


class Rule(BaseModel):
    action_types: list[ActionType]
    purpose: Purpose
    source_entity_type: EntityType
    recipient_type: EntityType
    required_consents: list[ConsentName]
    allowed_data_types: list[DataType]
    require_customer_approved_recipient: bool = False

    def matches(self, query: PolicyQuery) -> bool:
        return (
            query.action.action_type in self.action_types
            and query.action.purpose == self.purpose
            and query.source_entity_type == self.source_entity_type
            and query.recipient_entity_type == self.recipient_type
        )


class PolicyEngine:
    def __init__(self, path: Path):
        document = json.loads(path.read_text(encoding="utf-8"))
        self.version: str = document["version"]
        self.common_policy_ids: list[str] = document["common_policy_ids"]
        self.rules: list[tuple[str, Rule]] = []
        common_criteria = []
        for policy in document["policies"]:
            criteria = policy["criteria"]
            rule = Rule.model_validate(criteria.get("order_processing", criteria))
            self.rules.append((policy["policy_id"], rule))
            if policy["policy_id"] in self.common_policy_ids:
                common_criteria.append(criteria)
        self.policy_ids = frozenset(policy_id for policy_id, _ in self.rules)
        self.require_owned_data = any(criteria.get("require_owned_data") for criteria in common_criteria)
        self.require_approved_recipient_for_transfer = any(
            criteria.get("require_approved_recipient_for_transfer") for criteria in common_criteria
        )

    def execution_block(self, query: PolicyQuery) -> str | None:
        action = query.action
        same_entity = action.source_entity_id == action.recipient_entity_id
        is_transfer = action.action_type == ActionType.TRANSFER
        if is_transfer == same_entity:
            return "조회·이용은 같은 기업 안에서, 전송은 서로 다른 기업 사이에서만 실행할 수 있습니다."
        if self.require_owned_data and not set(action.data_types).issubset(
            query.source_owned_data_types
        ):
            return "요청 항목을 송신 기업이 모두 보유하고 있지 않습니다."
        return None

    def reject(self, reason: str) -> PolicyAdvice:
        return PolicyAdvice(decision=Decision.DENY, policy_ids=self.common_policy_ids, reason=reason)

    def evaluate(
        self, query: PolicyQuery, *, recipient_approved: bool, customer_approved_recipient: bool
    ) -> PolicyAdvice:
        for policy_id, rule in self.rules:
            if rule.matches(query):
                return self._check_rule(
                    policy_id, rule, query, recipient_approved, customer_approved_recipient
                )
        return self.reject("정책에서 허용한 업무 목적, 행위 및 기업 조합이 아닙니다.")

    def _check_rule(
        self,
        policy_id: str,
        rule: Rule,
        query: PolicyQuery,
        recipient_approved: bool,
        customer_approved_recipient: bool,
    ) -> PolicyAdvice:
        policy_ids = list(dict.fromkeys([*self.common_policy_ids, policy_id]))
        action = query.action
        if (
            self.require_approved_recipient_for_transfer
            and action.action_type == ActionType.TRANSFER
            and not recipient_approved
        ):
            reason = "승인되지 않은 수신 기업입니다."
        elif any(getattr(query.consents, name) is not True for name in rule.required_consents):
            reason = "업무에 필요한 고객 동의가 유효하지 않습니다."
        elif not set(action.data_types).issubset(rule.allowed_data_types):
            reason = "업무 목적에 허용되지 않은 정보 항목이 포함되어 요청 전체를 거절합니다."
        elif rule.require_customer_approved_recipient and not customer_approved_recipient:
            reason = "고객이 해당 광고사에 대한 정보 제공을 승인하지 않았습니다."
        else:
            return PolicyAdvice(
                decision=Decision.ALLOW, policy_ids=policy_ids, reason="정책의 허용 조건을 충족합니다."
            )
        return PolicyAdvice(decision=Decision.DENY, policy_ids=policy_ids, reason=reason)
