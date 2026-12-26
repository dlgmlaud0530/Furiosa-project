import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
import requests

from shared.schemas import PolicyQuery, PolicyAdvice, Decision

from rag.loader import load_policy_documents
from rag.query_builder import (
    build_search_query,
    build_policy_context
)
from rag.retriever import (
    cosine_similarity,
    PolicyRetriever
)
from rag.evaluator import RAGPolicyEvaluator


ROOT = Path(__file__).resolve().parents[1]


# 공통 테스트 입력
@pytest.fixture
def sample_query():

    fixture_path = ROOT / "tests" / "fixtures" / "rag.json"

    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    return PolicyQuery.model_validate(data["query"])


# API를 호출하지 않는 테스트용 RAG 객체
@pytest.fixture
def evaluator():

    documents = load_policy_documents()

    policies = [
        p for p in documents["chunks"]
        if p["policy_id"] in ["P01", "P02", "P03"]
    ]

    obj = RAGPolicyEvaluator()

    obj.retriever = SimpleNamespace(
        version=documents["version"],
        common_policy_ids=documents["common_policy_ids"],
        search=Mock(return_value=policies)
    )

    return obj


# 가상의 LLM 응답 생성
def make_response(decision, policy_ids, finish_reason="stop"):

    return {
        "content": json.dumps(
            {
                "decision": decision,
                "policy_ids": policy_ids,
                "reason": "테스트용 정책 판단 근거"
            },
            ensure_ascii=False
        ),
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 30,
            "total_tokens": 130
        },
        "finish_reason": finish_reason
    }


# --------------------------------------------------
# 1. 정책 로딩 테스트
# --------------------------------------------------

def test_policy_loader():

    documents = load_policy_documents()

    assert len(documents["chunks"]) == 5

    assert "P01" in documents["common_policy_ids"]

    assert {
        p["policy_id"] for p in documents["chunks"]
    } == {"P01", "P02", "P03", "P04", "P05"}


# --------------------------------------------------
# 2. Query Builder 테스트
# --------------------------------------------------

def test_query_builder(sample_query):

    search_query = build_search_query(sample_query)
    context = build_policy_context(sample_query)

    assert "결제사" in search_query
    assert "결제 승인" in search_query
    assert "가상 결제 토큰" in search_query

    assert "service_consent" in context
    assert "source_owned_data_types" in context


# --------------------------------------------------
# 3. Cosine Similarity 계산 테스트
# --------------------------------------------------

def test_cosine_similarity():

    query_vector = np.array([1.0, 0.0])

    doc_vectors = np.array([
        [1.0, 0.0],
        [0.0, 1.0],
        [-1.0, 0.0]
    ])

    scores = cosine_similarity(
        query_vector,
        doc_vectors
    )

    np.testing.assert_allclose(
        scores,
        [1.0, 0.0, -1.0]
    )


# --------------------------------------------------
# 4. 공통 정책 포함 및 벡터 재사용 검사
# --------------------------------------------------

def test_retriever_common_policy(monkeypatch):

    # P01의 유사도를 일부러 가장 낮게 설정
    vectors = np.array([
        [-1.0, 0.0],
        [1.0, 0.0],
        [0.8, 0.6],
        [0.0, 1.0],
        [-0.8, 0.6]
    ])

    document_mock = Mock(return_value=vectors)

    query_mock = Mock(
        return_value=np.array([1.0, 0.0])
    )

    monkeypatch.setattr(
        "rag.retriever.embed_documents",
        document_mock
    )

    monkeypatch.setattr(
        "rag.retriever.embed_query",
        query_mock
    )

    retriever = PolicyRetriever()

    results = retriever.search("결제 요청", top_k=2)

    assert [
        p["policy_id"] for p in results
    ] == ["P01", "P02", "P03"]

    retriever.search("다른 요청", top_k=2)

    # 문서 임베딩 1회, 질의 임베딩 2회
    assert document_mock.call_count == 1
    assert query_mock.call_count == 2


# --------------------------------------------------
# 5. 정상적인 판단 결과 반환 검사
# --------------------------------------------------

@pytest.mark.parametrize(
    "decision",
    ["ALLOW", "DENY", "REVIEW"]
)
def test_valid_decisions(
    evaluator,
    sample_query,
    monkeypatch,
    decision
):

    monkeypatch.setattr(
        "rag.evaluator.generate_policy_response",
        Mock(
            return_value=make_response(
                decision,
                ["P01", "P02"]
            )
        )
    )

    advice = evaluator.evaluate_policy(sample_query)

    assert isinstance(advice, PolicyAdvice)
    assert advice.decision.value == decision


# --------------------------------------------------
# 6. 잘못된 LLM 응답 처리 검사
# --------------------------------------------------

@pytest.mark.parametrize(
    "response",
    [
        # 잘못된 JSON
        {
            "content": "not-json",
            "usage": {},
            "finish_reason": "stop"
        },

        # 존재하지 않는 Decision
        make_response("UNKNOWN", ["P01", "P02"]),

        # 존재하지 않는 정책 ID
        make_response("ALLOW", ["P01", "P99"]),

        # 필수 정책 근거 누락
        make_response("ALLOW", ["P01"]),

        # 정책 ID 중복
        make_response("ALLOW", ["P01", "P02", "P02"]),

        # DENY 판단 근거 누락
        make_response("DENY", []),

        # LLM 출력이 중간에 잘린 경우
        make_response(
            "ALLOW",
            ["P01", "P02"],
            finish_reason="length"
        )
    ]
)
def test_invalid_responses(
    evaluator,
    sample_query,
    monkeypatch,
    response
):

    monkeypatch.setattr(
        "rag.evaluator.generate_policy_response",
        Mock(return_value=response)
    )

    advice = evaluator.evaluate_policy(sample_query)

    assert advice.decision == Decision.REVIEW
    assert evaluator.last_metrics["fallback_reason"] is not None


# --------------------------------------------------
# 7. 정책 버전 불일치 검사
# --------------------------------------------------

def test_version_mismatch(
    evaluator,
    sample_query,
    monkeypatch
):

    llm_mock = Mock()

    monkeypatch.setattr(
        "rag.evaluator.generate_policy_response",
        llm_mock
    )

    query = sample_query.model_copy(
        update={"policy_version": "invalid-version"}
    )

    advice = evaluator.evaluate_policy(query)

    assert advice.decision == Decision.REVIEW
    assert "버전" in advice.reason

    llm_mock.assert_not_called()


# --------------------------------------------------
# 8. 필수 정책 검색 실패 검사
# --------------------------------------------------

def test_missing_required_policy(
    evaluator,
    sample_query,
    monkeypatch
):

    evaluator.retriever.search.return_value = [
        p for p in load_policy_documents()["chunks"]
        if p["policy_id"] in ["P01", "P03"]
    ]

    llm_mock = Mock()

    monkeypatch.setattr(
        "rag.evaluator.generate_policy_response",
        llm_mock
    )

    advice = evaluator.evaluate_policy(sample_query)

    assert advice.decision == Decision.REVIEW

    llm_mock.assert_not_called()


# --------------------------------------------------
# 9. LLM API 시간 초과 검사
# --------------------------------------------------

def test_api_timeout(
    evaluator,
    sample_query,
    monkeypatch
):

    monkeypatch.setattr(
        "rag.evaluator.generate_policy_response",
        Mock(side_effect=requests.exceptions.Timeout)
    )

    advice = evaluator.evaluate_policy(sample_query)

    assert advice.decision == Decision.REVIEW

    assert evaluator.last_metrics["error_type"] == "Timeout"


# --------------------------------------------------
# 10. 초기 Embedding 실패 검사
# --------------------------------------------------

def test_initialization_failure(
    sample_query,
    monkeypatch
):

    monkeypatch.setattr(
        "rag.evaluator.PolicyRetriever",
        Mock(side_effect=RuntimeError("API unavailable"))
    )

    evaluator = RAGPolicyEvaluator()

    advice = evaluator.evaluate_policy(sample_query)

    assert advice.decision == Decision.REVIEW

# --------------------------------------------------
# 11. Reranker 응답 매핑 및 순위 변경 검사
# --------------------------------------------------

def test_reranker_response_mapping(monkeypatch):

    from rag.reranker import rerank_candidates

    candidates = [
        {
            "policy_id": "P02",
            "text": "결제 정책",
            "score": 0.8
        },
        {
            "policy_id": "P03",
            "text": "배송 정책",
            "score": 0.7
        }
    ]

    response = {
        "results": [
            {"index": 0, "relevance_score": 0.3},
            {"index": 1, "relevance_score": 0.9}
        ]
    }

    monkeypatch.setattr(
        "rag.reranker.call_api",
        Mock(return_value=response)
    )

    results = rerank_candidates(
        "배송 요청",
        candidates
    )

    # Reranking 이후 P03이 1위로 변경
    assert results[0]["policy_id"] == "P03"
    assert results[1]["policy_id"] == "P02"

    # 기존 Cosine Similarity는 유지
    assert results[0]["score"] == 0.7
    assert results[0]["rerank_score"] == 0.9


# --------------------------------------------------
# 12. Reranker 적용 시 공통 정책 유지 검사
# --------------------------------------------------

def test_reranker_common_policy(monkeypatch):

    documents = load_policy_documents()

    candidates = [
        {
            **policy,
            "score": 0.8,
            "is_common": policy["policy_id"] == "P01"
        }
        for policy in documents["chunks"]
        if policy["policy_id"] in [
            "P01", "P02", "P03", "P04"
        ]
    ]

    # API 호출 없이 Retriever 객체 생성
    retriever = PolicyRetriever.__new__(PolicyRetriever)

    retriever.search = Mock(return_value=candidates)

    # 후보 정책의 순서를 반대로 변경
    rerank_mock = Mock(
        side_effect=lambda query, items: list(reversed(items))
    )

    monkeypatch.setattr(
        "rag.retriever.rerank_candidates",
        rerank_mock
    )

    results = retriever.search_with_reranker(
        "결제 요청",
        top_k=2,
        candidate_k=3
    )

    assert [
        p["policy_id"] for p in results
    ] == ["P01", "P04", "P03"]

    # 최초 검색 후보는 3개
    retriever.search.assert_called_once_with(
        "결제 요청",
        top_k=3
    )

    # 공통 정책 P01은 재정렬 대상에서 제외
    rerank_inputs = rerank_mock.call_args.args[1]

    assert len(rerank_inputs) == 3

    assert all(
        p["policy_id"] != "P01"
        for p in rerank_inputs
    )


# --------------------------------------------------
# 13. RAG Evaluator의 Reranker 모드 검사
# --------------------------------------------------

def test_evaluator_reranking_mode(
    evaluator,
    sample_query,
    monkeypatch
):

    # 생성자에서 Reranker 활성화
    rag = RAGPolicyEvaluator(
        top_k=2,
        use_reranker=True,
        candidate_k=3
    )

    # API 호출 없이 테스트용 Retriever 연결
    rag.retriever = evaluator.retriever

    rag.retriever.search_with_reranker = Mock(
        return_value=rag.retriever.search.return_value
    )

    monkeypatch.setattr(
        "rag.evaluator.generate_policy_response",
        Mock(
            return_value=make_response(
                "ALLOW",
                ["P01", "P02"]
            )
        )
    )

    advice = rag.evaluate_policy(sample_query)

    assert advice.decision == Decision.ALLOW, (
        advice.reason,
        rag.last_metrics
    )

    rag.retriever.search_with_reranker.assert_called_once_with(
        build_search_query(sample_query),
        top_k=2,
        candidate_k=3
    )

    rag.retriever.search.assert_not_called()

    assert (
        rag.last_metrics["retrieval_mode"]
        == "reranking"
    )