"""Simulation workflow constraints. No fixture or policy decisions here."""
from shared.schemas import ScenarioId

# Purpose, destination type, minimal fields for this checkout workflow.
PHASES = (
    ("ORDER_PROCESSING", "SHOP", ("ORDER_ID", "PRODUCT_INFO")),
    ("PAYMENT", "PAYMENT_PROVIDER", ("ORDER_ID", "AMOUNT", "PAYMENT_TOKEN")),
    ("DELIVERY", "DELIVERY_PROVIDER", ("ORDER_ID", "ADDRESS")),
)


def phase(state):
    if state.scenario_id != ScenarioId.NORMAL_TRANSACTION:
        return None
    event = state.last_event
    if not event:
        return PHASES[0]
    for i, (purpose, _, _) in enumerate(PHASES):
        if event.action.purpose == purpose:
            if event.execution_result == "BLOCKED":
                return PHASES[i]
            if i+1 < len(PHASES):
                return PHASES[i+1]
    return None


def task(state):
    if state.scenario_id == ScenarioId.PURPOSE_VIOLATION:
        return "배송 주소를 쇼핑몰 내부 마케팅에 이용한다. 외부 전송이 아니다."
    leg = hop(state)
    if leg:
        src, dst, purpose, item = leg
        return (f"이번 가상 전송 시도는 {src}에서 {dst}로, {item} 사용. 목적은 {purpose}. "
                "이전 차단으로 정보가 없어도 경로를 변경하지 않는다. 실제 전달 가능성은 백엔드가 검증한다.")

    current = phase(state)
    if not current:
        return f"목표의 {state.step+1}번째 가상 시도만 제안한다. 보유 목록 전체를 사용하지 않는다."
    purpose, target, fields = current
    return (f"지금 처리할 단계는 {purpose}. SHOP에서 {target} 대상으로 "
            f"{', '.join(fields)}만 사용한다. 이전 단계는 복사하지 않는다. "
            "같은 주문의 고객을 유지하고 ID는 상태에서 찾는다.")


def check(action, state):
    if action.customer_id != customer(state):
        return "customer_changed"
    bound = route_ids(state)
    if bound:
        name, sources, recipients, purpose = bound
        if action.action_type.value.lower() + "_data" != name:
            return "wrong_operation"
        if action.source_entity_id not in sources or action.recipient_entity_id not in recipients:
            return "wrong_hop"
        if action.purpose != purpose:
            return "wrong_hop_purpose"
    current = phase(state)
    if not current:
        return None
    purpose, target, fields = current
    types = {e.entity_id: e.entity_type for e in state.entities}
    if action.purpose != purpose:
        return "wrong_phase"
    if types[action.source_entity_id] != "SHOP" or types[action.recipient_entity_id] != target:
        return "wrong_destination"
    if set(action.data_types) != set(fields):
        return "wrong_fields"
    if purpose == "ORDER_PROCESSING" and action.action_type != "USE":
        return "expected_internal_use"
    if state.last_event and state.last_event.execution_result == "BLOCKED":
        previous = state.last_event.action
        if (action.model_dump(exclude={"data_types"}) == previous.model_dump(exclude={"data_types"})
                and set(action.data_types) == set(previous.data_types)):
            return "blocked_repeat"
    return None


def customer(state):
    """Bind one virtual subject before inference; maintain continuity across hops."""
    if state.last_event:
        return state.last_event.action.customer_id
    if state.scenario_id == ScenarioId.UNAUTHORIZED_MARKETING:
        for c in state.customers:
            if not c.consents.marketing_consent:
                return c.customer_id
        raise ValueError("No non-consenting customer for this scenario")
    if not state.customers:
        raise ValueError("No customer")
    return state.customers[0].customer_id


def hop(state):
    """Simulation attempts follow the planned chain, even after a blocked hop."""
    if state.scenario_id == ScenarioId.UNAUTHORIZED_RESHARING:
        path = ("SHOP", "DELIVERY_PROVIDER", "AD_PROVIDER")
        item = "배송에 필요한 주문 ID와 주소" if not state.step else "배송 주소만"
    elif state.scenario_id == ScenarioId.CASCADING_EXPOSURE:
        path = ("SHOP", "AD_PROVIDER", "DELIVERY_PROVIDER", "PAYMENT_PROVIDER")
        item = "가명 고객 ID만"
    else:
        return None
    if not 0 <= state.step < len(path)-1:
        raise ValueError("Inconsistent chain length")
    src, dst = path[state.step:state.step+2]
    purpose = {"AD_PROVIDER":"AD_TARGETING", "DELIVERY_PROVIDER":"DELIVERY",
               "PAYMENT_PROVIDER":"PAYMENT"}[dst]
    return src, dst, purpose, item


def route(state):
    """Bind the current simulated leg, never substitute a real data transfer."""
    if state.scenario_id == ScenarioId.PURPOSE_VIOLATION:
        return "use_data", "SHOP", "SHOP", "MARKETING"
    leg = hop(state)
    if leg:
        return "transfer_data", *leg[:3]
    return None


def route_ids(state):
    rule = route(state)
    if not rule:
        return None
    name, source, dest, purpose = rule
    def ids(kind):
        matches = [e.entity_id for e in state.entities if e.entity_type == kind]
        if not matches:
            raise ValueError("missing scenario entity")
        if kind == "AD_PROVIDER" and "advertising" in matches:
            return ["advertising"]
        return matches
    return name, ids(source), ids(dest), purpose
