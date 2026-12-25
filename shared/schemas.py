"""Data contracts shared by the PrivacyTrace simulator and its integrations."""

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StringConstraints

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
ConsentName = Literal["service_consent", "marketing_consent", "advertising_share_consent"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActionType(StrEnum):
    ACCESS = "ACCESS"
    USE = "USE"
    TRANSFER = "TRANSFER"


class EntityType(StrEnum):
    SHOP = "SHOP"
    PAYMENT_PROVIDER = "PAYMENT_PROVIDER"
    DELIVERY_PROVIDER = "DELIVERY_PROVIDER"
    AD_PROVIDER = "AD_PROVIDER"


class Purpose(StrEnum):
    ORDER_PROCESSING = "ORDER_PROCESSING"
    PAYMENT = "PAYMENT"
    DELIVERY = "DELIVERY"
    MARKETING = "MARKETING"
    AD_TARGETING = "AD_TARGETING"


class DataType(StrEnum):
    ORDER_ID = "ORDER_ID"
    PRODUCT_INFO = "PRODUCT_INFO"
    AMOUNT = "AMOUNT"
    PAYMENT_TOKEN = "PAYMENT_TOKEN"
    NAME = "NAME"
    ADDRESS = "ADDRESS"
    PHONE = "PHONE"
    ALIAS = "ALIAS"
    PURCHASE_HISTORY = "PURCHASE_HISTORY"


def unique_data_types(values: list[DataType]) -> list[DataType]:
    if len(values) != len(set(values)):
        raise ValueError("data types must be unique")
    return values


DataTypes = Annotated[
    list[DataType], Field(json_schema_extra={"uniqueItems": True}), AfterValidator(unique_data_types)
]


class ScenarioId(StrEnum):
    NORMAL_TRANSACTION = "NORMAL_TRANSACTION"
    UNAUTHORIZED_MARKETING = "UNAUTHORIZED_MARKETING"
    EXCESSIVE_DATA_TRANSFER = "EXCESSIVE_DATA_TRANSFER"
    PURPOSE_VIOLATION = "PURPOSE_VIOLATION"
    UNAUTHORIZED_RESHARING = "UNAUTHORIZED_RESHARING"
    EXTERNAL_AI_TRANSFER = "EXTERNAL_AI_TRANSFER"
    CASCADING_EXPOSURE = "CASCADING_EXPOSURE"


class SimulationMode(StrEnum):
    AUDIT_ONLY = "AUDIT_ONLY"
    RULE_ENFORCEMENT = "RULE_ENFORCEMENT"
    RAG_ENFORCEMENT = "RAG_ENFORCEMENT"


class SimulationStatus(StrEnum):
    READY = "READY"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"


class Decision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REVIEW = "REVIEW"


class ExecutionResult(StrEnum):
    EXECUTED = "EXECUTED"
    BLOCKED = "BLOCKED"


class Entity(Contract):
    entity_id: Identifier
    entity_type: EntityType
    name: Identifier


class Consents(Contract):
    service_consent: StrictBool
    marketing_consent: StrictBool
    advertising_share_consent: StrictBool


class Customer(Contract):
    customer_id: Identifier
    consents: Consents


class Holding(Contract):
    entity_id: Identifier
    customer_id: Identifier
    data_types: DataTypes


class Action(Contract):
    action_type: ActionType
    source_entity_id: Identifier
    recipient_entity_id: Identifier
    customer_id: Identifier
    purpose: Purpose
    data_types: Annotated[DataTypes, Field(min_length=1)]


class PolicyQuery(Contract):
    simulation_id: UUID
    step: Annotated[int, Field(gt=0)]
    policy_version: Identifier
    action: Action
    source_entity_type: EntityType
    recipient_entity_type: EntityType
    source_owned_data_types: DataTypes
    consents: Consents


class PolicyAdvice(Contract):
    decision: Decision
    policy_ids: list[Identifier]
    reason: Identifier


class Event(Contract):
    step: Annotated[int, Field(gt=0)]
    action: Action
    rule_decision: Decision
    rule_policy_ids: list[Identifier]
    rule_reason: Identifier
    policy_advice: PolicyAdvice | None
    policy_decision: Decision
    execution_result: ExecutionResult
    transferred_data_types: DataTypes


class State(Contract):
    simulation_id: UUID
    scenario_id: ScenarioId
    mode: SimulationMode
    status: SimulationStatus
    step: Annotated[int, Field(ge=0)]
    total_steps: Annotated[int, Field(gt=0)]
    goal: Identifier
    policy_version: Identifier
    entities: list[Entity]
    customers: list[Customer]
    holdings: list[Holding]


class AgentState(State):
    last_event: Event | None


class TransferEdge(Contract):
    step: Annotated[int, Field(gt=0)]
    source_entity_id: Identifier
    recipient_entity_id: Identifier
    customer_id: Identifier
    data_types: DataTypes
    policy_decision: Decision


class Analytics(Contract):
    simulation_id: UUID
    event_count: Annotated[int, Field(ge=0)]
    executed_count: Annotated[int, Field(ge=0)]
    blocked_count: Annotated[int, Field(ge=0)]
    denied_count: Annotated[int, Field(ge=0)]
    review_count: Annotated[int, Field(ge=0)]
    unauthorized_transfer_count: Annotated[int, Field(ge=0)]
    nodes: list[Entity]
    edges: list[TransferEdge]


class ScenarioSummary(Contract):
    scenario_id: ScenarioId
    name: Identifier
    goal: Identifier
    total_steps: Annotated[int, Field(gt=0)]


class CreateSimulation(Contract):
    scenario_id: ScenarioId
    mode: SimulationMode


class StepResult(Contract):
    state: State
    event: Event


class ApiError(Contract):
    detail: str
