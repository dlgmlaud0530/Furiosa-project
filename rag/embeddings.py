import os

import numpy as np

from rag.api_client import call_api
from rag.loader import load_policy_documents


# 사용할 Embedding 모델
EMBEDDING_MODEL = os.getenv(
    "FURIOSA_EMBEDDING_MODEL",
    "furiosa-ai/Qwen3-Embedding-8B"
)


def embed_texts(texts):
    """텍스트 목록을 Embedding 벡터로 변환한다."""

    if not texts or any(not text.strip() for text in texts):
        raise ValueError("Embedding할 텍스트가 비어 있습니다.")

    payload = {
        "model": EMBEDDING_MODEL,
        "input": texts
    }

    response = call_api("/embeddings", payload)

    # 응답을 입력 텍스트 순서대로 정렬
    rows = sorted(
        response["data"],
        key=lambda row: row["index"]
    )

    # 응답 인덱스 검증
    if [row["index"] for row in rows] != list(range(len(texts))):
        raise ValueError("Embedding 응답 순서 또는 개수가 잘못되었습니다.")

    # 벡터를 NumPy 배열로 변환
    vectors = np.array(
        [row["embedding"] for row in rows],
        dtype=np.float32
    )

    if vectors.ndim != 2 or not np.isfinite(vectors).all():
        raise ValueError("유효하지 않은 Embedding 벡터입니다.")

    return vectors


def embed_documents(chunks):
    """정책 Chunk 목록을 문서 벡터로 변환한다."""

    texts = [chunk["text"] for chunk in chunks]

    return embed_texts(texts)


def embed_query(query):
    """하나의 검색 질의를 벡터로 변환한다."""

    return embed_texts([query])[0]


# Embedding 테스트
if __name__ == "__main__":

    documents = load_policy_documents()
    chunks = documents["chunks"]

    print("Document Embedding 실행 중...")

    doc_vectors = embed_documents(chunks)

    print("Document Embedding 성공!")
    print("문서 벡터 Shape:", doc_vectors.shape)

    for i, chunk in enumerate(chunks):
        print(
            chunk["policy_id"],
            "벡터 일부:",
            doc_vectors[i][:5]
        )

    query = "쇼핑몰이 결제사에 주문번호와 전화번호를 전송하려고 한다."

    print("\nQuery Embedding 실행 중...")

    query_vector = embed_query(query)

    print("Query Embedding 성공!")
    print("질의:", query)
    print("질의 벡터 Shape:", query_vector.shape)
    print("질의 벡터 일부:", query_vector[:5])

    if doc_vectors.shape[1] != query_vector.shape[0]:
        raise ValueError("문서와 질의 벡터의 차원이 다릅니다.")