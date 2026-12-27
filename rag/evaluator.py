import time

from shared.schemas import PolicyQuery, PolicyAdvice, Decision

from rag.retriever import PolicyRetriever
from rag.query_builder import build_search_query
from rag.prompts import build_messages, PURPOSE_POLICY_IDS
from rag.llm import generate_policy_response
from rag.validator import validate_response


class RAGPolicyEvaluator:
    """Backend에 정책 판단 기능을 제공하는 RAG 모듈."""

    def __init__(
        self,
        top_k=2,
        use_reranker=False,
        candidate_k=3
    ):

        self.top_k = top_k
        self.use_reranker = use_reranker
        self.candidate_k = candidate_k

        self.retriever = None
        self.last_metrics = {}

    def _review(self, reason):
        """판단 실패 시 안전하게 REVIEW를 반환한다."""

        self.last_metrics["fallback_reason"] = reason

        return PolicyAdvice(
            decision=Decision.REVIEW,
            policy_ids=[],
            reason=reason
        )

    def evaluate_policy(
        self,
        query: PolicyQuery
    ) -> PolicyAdvice:

        start_time = time.perf_counter()

        self.last_metrics = {
            "retrieved_policy_ids": [],
            "usage": {},
            "finish_reason": None,
            "startup_seconds": 0.0,
            "fallback_reason": None,
            "retrieval_mode": (
                "reranking"
                if self.use_reranker
                else "vector_search"
            )
        }

        stage = "Retriever 초기화"

        try:
            # 1. Retriever 최초 초기화
            if self.retriever is None:

                startup_time = time.perf_counter()

                self.retriever = PolicyRetriever()

                self.last_metrics["startup_seconds"] = (
                    time.perf_counter() - startup_time
                )

            # 2. 정책 버전 확인
            stage = "정책 버전 검증"

            if query.policy_version != self.retriever.version:
                return self._review(
                    "요청과 RAG의 정책 버전이 일치하지 않습니다."
                )

            # 3. 검색 질의 생성
            stage = "검색 질의 생성"

            search_query = build_search_query(query)

            # 4. 관련 정책 검색
            stage = "정책 검색"

            if self.use_reranker:

                retrieved_policies = (
                    self.retriever.search_with_reranker(
                        search_query,
                        top_k=self.top_k,
                        candidate_k=self.candidate_k
                    )
                )

            else:

                retrieved_policies = self.retriever.search(
                    search_query,
                    top_k=self.top_k
                )

            retrieved_ids = [
                policy["policy_id"]
                for policy in retrieved_policies
            ]

            self.last_metrics["retrieved_policy_ids"] = (
                retrieved_ids
            )

            # 5. 필수 정책이 검색되었는지 확인
            stage = "필수 정책 검증"

            required_policy_ids = set(
                self.retriever.common_policy_ids
            )

            required_policy_ids.add(
                PURPOSE_POLICY_IDS[query.action.purpose.value]
            )

            if not required_policy_ids.issubset(retrieved_ids):
                return self._review(
                    "정책 판단에 필요한 필수 정책이 "
                    "검색되지 않았습니다."
                )

            # 6. 프롬프트 생성
            stage = "프롬프트 생성"

            messages = build_messages(
                query,
                retrieved_policies
            )

            # 7. LLM 정책 판단
            stage = "LLM 정책 판단"

            response = generate_policy_response(messages)

            self.last_metrics["usage"] = response.get(
                "usage", {}
            )

            self.last_metrics["finish_reason"] = response.get(
                "finish_reason"
            )

            # 8. 출력 및 정책 근거 검증
            stage = "LLM 출력 검증"

            advice = validate_response(
                response,
                retrieved_policies,
                required_policy_ids
            )

            return advice

        except Exception as error:

            # 오류 종류와 발생 단계 기록
            self.last_metrics["error_type"] = (
                type(error).__name__
            )

            self.last_metrics["error_stage"] = stage

            # 내부 오류나 API 인증 정보가 반환되지 않도록 처리
            return self._review(
                f"{stage} 과정에서 오류가 발생하여 "
                f"정책 판단을 보류합니다."
            )

        finally:

            self.last_metrics["latency_seconds"] = (
                time.perf_counter() - start_time
            )


# 전체 RAG 파이프라인 테스트
if __name__ == "__main__":

    import json
    from copy import deepcopy
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]

    fixture_path = root / "tests" / "fixtures" / "rag.json"

    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # RAG 객체 초기화
    print("RAG 초기화 중...")

    evaluator = RAGPolicyEvaluator(top_k=2)

    print("RAG 초기화 완료!")

    # 테스트 1: 정상 결제
    normal_query = PolicyQuery.model_validate(
        data["query"]
    )

    # 테스트 2: 과도한 개인정보 전송
    risky_data = deepcopy(data["query"])
    risky_data["action"]["data_types"].append("PHONE")

    risky_query = PolicyQuery.model_validate(
        risky_data
    )

    # 테스트 3: 정책 버전 불일치
    invalid_data = deepcopy(data["query"])
    invalid_data["policy_version"] = "invalid-version"

    invalid_query = PolicyQuery.model_validate(
        invalid_data
    )

    test_cases = [
        ("정상 결제 요청", normal_query, "ALLOW"),
        ("과도한 정보 전송", risky_query, "DENY"),
        ("정책 버전 불일치", invalid_query, "REVIEW")
    ]

    for name, query, expected in test_cases:

        print("\n" + "=" * 60)
        print("Test:", name)
        print("=" * 60)

        advice = evaluator.evaluate_policy(query)

        print("\nPolicyAdvice 반환 결과:")
        print(advice.model_dump_json(indent=2))

        print("\n성능 평가 정보:")
        print(evaluator.last_metrics)

        print("\n기대 판단:", expected)
        print("실제 판단:", advice.decision.value)

        if advice.decision.value == expected:
            print("테스트 결과: PASS")
        else:
            print("테스트 결과: FAIL")