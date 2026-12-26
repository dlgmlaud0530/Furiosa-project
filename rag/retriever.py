import numpy as np

from rag.loader import load_policy_documents
from rag.embeddings import embed_documents, embed_query
from rag.reranker import rerank_candidates

def cosine_similarity(query_vector, doc_vectors):
    """질의 벡터와 문서 벡터의 Cosine Similarity를 계산한다."""

    # 각 문서와 질의 벡터 간 내적
    dot_products = doc_vectors @ query_vector

    # 벡터의 크기 계산
    doc_norms = np.linalg.norm(doc_vectors, axis=1)
    query_norm = np.linalg.norm(query_vector)

    denominators = doc_norms * query_norm

    if np.any(denominators == 0):
        raise ValueError("크기가 0인 벡터가 존재합니다.")

    # Cosine Similarity 계산
    scores = dot_products / denominators

    return scores


class PolicyRetriever:
    """관련 개인정보 정책을 검색하는 Retriever."""

    def __init__(self):

        # 정책 문서 로딩
        documents = load_policy_documents()

        self.version = documents["version"]
        self.common_policy_ids = documents["common_policy_ids"]
        self.chunks = documents["chunks"]

        # 정책 문서 Embedding (초기화 시 한 번만 생성)
        self.doc_vectors = embed_documents(self.chunks)

    def search(self, query, top_k=2):
        """공통 정책과 유사도가 높은 정책을 반환한다."""

        if top_k < 1:
            raise ValueError("top_k는 1 이상이어야 합니다.")

        # Query Embedding
        query_vector = embed_query(query)

        # Cosine Similarity 계산
        scores = cosine_similarity(
            query_vector,
            self.doc_vectors
        )

        # 유사도 내림차순 정렬
        ranked_indices = np.argsort(-scores, kind="stable")

        common_results = []
        ranked_results = []

        for index in ranked_indices:

            chunk = self.chunks[index]

            result = {
                **chunk,
                "score": float(scores[index]),
                "is_common": (
                    chunk["policy_id"] in self.common_policy_ids
                )
            }

            if result["is_common"]:
                common_results.append(result)
            else:
                ranked_results.append(result)

        # 공통 정책 + 유사도 상위 k개 정책
        results = common_results + ranked_results[:top_k]

        return results
    def search_with_reranker(
        self,
        query,
        top_k=2,
        candidate_k=3
    ):
        """벡터 검색 후 Reranker를 이용해 후보를 재정렬한다."""

        if candidate_k < top_k:
            raise ValueError(
                "candidate_k는 top_k 이상이어야 합니다."
            )

        # 1. 벡터 검색으로 후보 정책 확보
        candidates = self.search(
            query,
            top_k=candidate_k
        )

        # 2. 공통 정책과 일반 정책 분리
        common_results = [
            p for p in candidates
            if p["is_common"]
        ]

        ranked_candidates = [
            p for p in candidates
            if not p["is_common"]
        ]

        # 3. 일반 정책 후보에 대해서만 Reranking
        reranked = rerank_candidates(
            query,
            ranked_candidates
        )

        # 4. P01 + 재정렬된 상위 k개 정책 반환
        return common_results + reranked[:top_k]


# Retriever 실행 테스트
if __name__ == "__main__":

    print("Retriever 초기화 중...")

    retriever = PolicyRetriever()

    print("Retriever 초기화 완료!")

    query = (
        "쇼핑몰이 결제사에 주문번호와 "
        "전화번호를 전송하려고 한다."
    )

    results = retriever.search(query, top_k=2)

    print("\n검색 질의:", query)
    print("검색된 정책 수:", len(results))

    for result in results:

        print("\n" + "=" * 50)
        print("Policy ID:", result["policy_id"])
        print("Title:", result["title"])
        print("Cosine Similarity:", result["score"])
        print("공통 정책 여부:", result["is_common"])
        print("Text:", result["text"])

    retrieved_ids = [
        result["policy_id"]
        for result in results
    ]

    print("\n최종 검색 정책:", retrieved_ids)