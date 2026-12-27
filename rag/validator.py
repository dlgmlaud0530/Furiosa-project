from shared.schemas import PolicyAdvice, Decision


def validate_response(
    response,
    retrieved_policies,
    required_policy_ids
):
    """LLM 응답 및 정책 근거의 유효성을 검증한다."""

    # 1. 모델 응답 정상 종료 여부 확인
    if response.get("finish_reason") != "stop":
        raise ValueError("LLM 응답이 정상적으로 종료되지 않았습니다.")

    # 2. JSON 및 Pydantic 스키마 검증
    advice = PolicyAdvice.model_validate_json(
        response["content"]
    )

    # 검색된 정책 ID 집합
    retrieved_ids = {
        policy["policy_id"]
        for policy in retrieved_policies
    }

    # LLM이 근거로 반환한 정책 ID 집합
    cited_ids = set(advice.policy_ids)

    # 3. 정책 ID 중복 확인
    if len(advice.policy_ids) != len(cited_ids):
        raise ValueError("판단 근거에 중복된 정책 ID가 있습니다.")

    # 4. 검색되지 않은 정책으로 판단했는지 확인
    if not cited_ids.issubset(retrieved_ids):
        raise ValueError("검색되지 않은 정책 ID를 반환했습니다.")

    # 5. ALLOW 판단의 필수 정책 근거 확인
    if advice.decision == Decision.ALLOW:

        if not set(required_policy_ids).issubset(cited_ids):
            raise ValueError("ALLOW 판단에 필요한 정책 근거가 누락되었습니다.")

    # 6. DENY 판단 근거 확인
    if advice.decision == Decision.DENY and not cited_ids:
        raise ValueError("DENY 판단에 정책 근거가 없습니다.")

    return advice