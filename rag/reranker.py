import os
import math

from rag.api_client import call_api


RERANKER_MODEL = os.getenv(
    "FURIOSA_RERANKER_MODEL",
    "furiosa-ai/Qwen3-Reranker-8B"
)


def rerank_candidates(query, candidates):
    """검색 후보 정책을 Reranker로 재정렬한다."""

    if not candidates:
        return []

    # 검색 후보의 정책 본문 추출
    documents = [
        candidate["text"]
        for candidate in candidates
    ]

    # Reranker API 요청 데이터
    payload = {
        "model": RERANKER_MODEL,
        "query": query,
        "documents": documents,
        "top_n": len(documents)
    }

    # Furiosa Reranker 호출
    response = call_api("/rerank", payload)

    ranked_results = []
    seen_indices = set()

    for row in response["results"]:

        index = row["index"]

        # 응답 인덱스 검증
        if (
            not isinstance(index, int)
            or index < 0
            or index >= len(candidates)
            or index in seen_indices
        ):
            raise ValueError(
                "잘못된 Reranker 응답 인덱스입니다."
            )

        seen_indices.add(index)

        score = float(row["relevance_score"])

        if not math.isfinite(score):
            raise ValueError("잘못된 Reranker 점수입니다.")

        # 기존 정책 정보 및 Cosine Similarity 유지
        result = {
            **candidates[index],
            "rerank_score": score
        }

        ranked_results.append(result)

    if len(ranked_results) != len(candidates):
        raise ValueError("Reranker 반환 결과에 누락이 있습니다.")

    # Reranker 점수 기준으로 내림차순 정렬
    ranked_results.sort(
        key=lambda result: result["rerank_score"],
        reverse=True
    )

    return ranked_results

if __name__ == "__main__":

    from rag.retriever import PolicyRetriever

    query = (
        "쇼핑몰이 결제사에 주문번호와 "
        "전화번호를 전송하려고 한다."
    )

    retriever = PolicyRetriever()

    # Reranker 미적용
    before = retriever.search(
        query,
        top_k=2
    )

    print("\n[Reranker 적용 전]")

    for policy in before:
        print(
            policy["policy_id"],
            policy["title"],
            "Cosine:", policy["score"]
        )

    # Reranker 적용
    after = retriever.search_with_reranker(
        query,
        top_k=2,
        candidate_k=3
    )

    print("\n[Reranker 적용 후]")

    for policy in after:
        print(
            policy["policy_id"],
            policy["title"],
            "Cosine:", policy["score"],
            "Rerank:", policy.get(
                "rerank_score",
                "공통 정책"
            )
        )