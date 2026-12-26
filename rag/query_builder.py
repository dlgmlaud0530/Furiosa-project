import json
from pathlib import Path

from shared.schemas import PolicyQuery


# 기업 유형 변환
ENTITY_LABELS = {
    "SHOP": "쇼핑몰",
    "PAYMENT_PROVIDER": "결제사",
    "DELIVERY_PROVIDER": "배송사",
    "AD_PROVIDER": "외부 광고사"
}


# 업무 목적 변환
PURPOSE_LABELS = {
    "ORDER_PROCESSING": "주문 처리",
    "PAYMENT": "결제 승인",
    "DELIVERY": "상품 배송",
    "MARKETING": "내부 마케팅",
    "AD_TARGETING": "맞춤형 광고 집행"
}


# 행동 유형 변환
ACTION_LABELS = {
    "ACCESS": "개인정보 조회",
    "USE": "개인정보 이용",
    "TRANSFER": "개인정보 전송"
}


# 개인정보 항목 변환
DATA_LABELS = {
    "NAME": "이름",
    "PHONE": "전화번호",
    "ADDRESS": "배송 주소",
    "ORDER_ID": "주문 ID",
    "PRODUCT_INFO": "상품 정보",
    "AMOUNT": "결제 금액",
    "PAYMENT_TOKEN": "가상 결제 토큰",
    "PURCHASE_HISTORY": "구매 이력",
    "ALIAS": "가명 고객 ID"
}


def build_search_query(query: PolicyQuery) -> str:
    """PolicyQuery를 정책 검색용 자연어 질의로 변환한다."""

    action = query.action

    source = ENTITY_LABELS.get(
        query.source_entity_type.value,
        query.source_entity_type.value
    )

    recipient = ENTITY_LABELS.get(
        query.recipient_entity_type.value,
        query.recipient_entity_type.value
    )

    purpose = PURPOSE_LABELS.get(
        action.purpose.value,
        action.purpose.value
    )

    action_type = ACTION_LABELS.get(
        action.action_type.value,
        action.action_type.value
    )

    data_types = [
        DATA_LABELS.get(data.value, data.value)
        for data in action.data_types
    ]

    search_query = (
        f"송신 기업: {source}. "
        f"수신 기업: {recipient}. "
        f"업무 목적: {purpose}. "
        f"행동 유형: {action_type}. "
        f"요청 정보: {', '.join(data_types)}."
    )

    return search_query


def build_policy_context(query: PolicyQuery) -> str:
    """LLM 정책 판단에 필요한 행동 및 고객 동의 정보를 구성한다."""

    action_summary = build_search_query(query)

    # 고객 동의 상태를 자연어로 명확하게 표현
    consents = query.consents

    service_status = (
        "동의함 (true)" if consents.service_consent
        else "동의하지 않음 (false)"
    )

    marketing_status = (
        "동의함 (true)" if consents.marketing_consent
        else "동의하지 않음 (false)"
    )

    advertising_status = (
        "동의함 (true)" if consents.advertising_share_consent
        else "동의하지 않음 (false)"
    )

    consent_summary = (
        f"- 필수 서비스 동의: {service_status}\n"
        f"- 마케팅 활용 동의: {marketing_status}\n"
        f"- 광고사 정보 제공 동의: {advertising_status}"
    )

    # 추적용 메타데이터를 제외하고 판단에 필요한 정보 유지
    structured_data = query.model_dump_json(
        indent=2,
        exclude={"simulation_id", "step"}
    )

    context = (
        f"[행동 요약]\n{action_summary}\n\n"
        f"[고객 동의 상태]\n{consent_summary}\n\n"
        f"[구조화된 요청 데이터]\n{structured_data}"
    )

    return context


# Query Builder 테스트
if __name__ == "__main__":

    root = Path(__file__).resolve().parents[1]

    fixture_path = root / "tests" / "fixtures" / "rag.json"

    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    query = PolicyQuery.model_validate(data["query"])

    print("검색용 Query")
    print("=" * 50)
    print(build_search_query(query))

    print("\nLLM 판단용 Context")
    print("=" * 50)
    print(build_policy_context(query))