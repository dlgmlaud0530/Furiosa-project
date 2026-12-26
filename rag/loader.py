import json
from pathlib import Path


# 프로젝트 루트 경로
ROOT = Path(__file__).resolve().parents[1]

# 정책 JSON 파일 경로
POLICY_PATH = ROOT / "policies" / "privacy_policy.json"


def load_policies():
    """개인정보 정책 JSON 파일을 불러온다."""

    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    return data


def create_chunks(data):
    """정책별 title과 content를 하나의 청크로 변환한다."""

    chunks = []

    for policy in data["policies"]:
        chunk = {
            "policy_id": policy["policy_id"],
            "title": policy["title"],
            "text": policy["title"] + "\n" + policy["content"],
            "version": data["version"]
        }

        chunks.append(chunk)

    return chunks


def load_policy_documents():
    """정책 로딩, 청크 생성 및 정책 ID 검증을 수행한다."""

    data = load_policies()
    chunks = create_chunks(data)

    policy_ids = [chunk["policy_id"] for chunk in chunks]
    common_policy_ids = data["common_policy_ids"]

    # 정책 ID 중복 검사
    if len(policy_ids) != len(set(policy_ids)):
        raise ValueError("정책 ID가 중복되었습니다.")

    # 공통 정책이 존재하는지 확인
    if not set(common_policy_ids).issubset(policy_ids):
        raise ValueError("공통 정책이 누락되었습니다.")

    return {
        "version": data["version"],
        "common_policy_ids": common_policy_ids,
        "chunks": chunks
    }


# 정책 로딩 및 Chunking 테스트
if __name__ == "__main__":
    documents = load_policy_documents()

    print("정책 로딩 성공!")
    print("정책 버전:", documents["version"])
    print("공통 정책:", documents["common_policy_ids"])
    print("총 Chunk 개수:", len(documents["chunks"]))

    for chunk in documents["chunks"]:
        print("\n" + "=" * 50)
        print("Policy ID:", chunk["policy_id"])
        print("Title:", chunk["title"])
        print("Text:", chunk["text"])