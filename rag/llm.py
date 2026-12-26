import os

from rag.api_client import call_api


# 정책 판단에 사용할 LLM 모델
LLM_MODEL = os.getenv(
    "FURIOSA_LLM_MODEL",
    "furiosa-ai/Qwen3-30B-A3B-FP8"
)


def generate_policy_response(messages):
    """Furiosa LLM을 호출하여 정책 판단 결과를 생성한다."""

    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": 0,
        "max_tokens": 512,
        "chat_template_kwargs": {
            "enable_thinking": False
        }
    }

    # LLM API 호출
    response = call_api("/chat/completions", payload)

    # 모델 응답 추출
    choice = response["choices"][0]
    content = choice["message"]["content"]

    if not isinstance(content, str) or not content.strip():
        raise ValueError("LLM 응답이 비어 있습니다.")

    return {
        "content": content.strip(),
        "usage": response.get("usage", {}),
        "finish_reason": choice.get("finish_reason")
    }


# LLM 정책 판단 테스트
if __name__ == "__main__":

    import json
    from copy import deepcopy
    from pathlib import Path

    from shared.schemas import PolicyQuery, PolicyAdvice
    from rag.retriever import PolicyRetriever
    from rag.query_builder import build_search_query
    from rag.prompts import build_messages

    root = Path(__file__).resolve().parents[1]

    fixture_path = root / "tests" / "fixtures" / "rag.json"

    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 테스트 1: 정상적인 결제 요청
    normal_query_data = deepcopy(data["query"])

    # 테스트 2: 결제 요청에 전화번호 추가
    risky_query_data = deepcopy(data["query"])
    risky_query_data["action"]["data_types"].append("PHONE")

    test_cases = [
        {
            "name": "정상 결제 요청",
            "query": normal_query_data,
            "expected": "ALLOW"
        },
        {
            "name": "과도한 개인정보 전송 요청",
            "query": risky_query_data,
            "expected": "DENY"
        }
    ]

    # 정책 문서 Embedding은 한 번만 생성
    retriever = PolicyRetriever()

    for case in test_cases:

        print("\n" + "=" * 60)
        print("Test:", case["name"])
        print("=" * 60)

        query = PolicyQuery.model_validate(case["query"])

        # 1. 검색 질의 생성
        search_query = build_search_query(query)

        # 2. 관련 정책 검색
        retrieved_policies = retriever.search(search_query)

        print("검색 질의:", search_query)

        print(
            "검색된 정책:",
            [p["policy_id"] for p in retrieved_policies]
        )

        # 3. 프롬프트 생성
        messages = build_messages(query, retrieved_policies)

        # 4. LLM 호출
        print("LLM 정책 판단 실행 중...")

        response = generate_policy_response(messages)

        print("\nLLM 응답:")
        print(response["content"])

        print("\nToken Usage:", response["usage"])
        print("Finish Reason:", response["finish_reason"])

        # 5. JSON 및 출력 형식 검증
        advice = PolicyAdvice.model_validate_json(
            response["content"]
        )

        # 6. 기대값 비교
        print("\n기대 판단:", case["expected"])
        print("실제 판단:", advice.decision.value)

        if advice.decision.value == case["expected"]:
            print("테스트 결과: PASS")
        else:
            print("테스트 결과: FAIL")