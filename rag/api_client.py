import os
from pathlib import Path

import requests
from dotenv import load_dotenv


# 프로젝트 루트의 .env 파일 읽기
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

BASE_URL = os.getenv("FURIOSA_BASE_URL", "").rstrip("/")
API_KEY = os.getenv("FURIOSA_API_KEY")


def call_api(path, payload=None):
    """Furiosa API를 호출하고 JSON 응답을 반환한다."""

    if not BASE_URL or not API_KEY:
        raise RuntimeError("Furiosa API 환경변수를 확인하세요.")

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    if payload is None:
        response = requests.get(
            BASE_URL + path,
            headers=headers,
            timeout=15,
            allow_redirects=False
        )
    else:
        response = requests.post(
            BASE_URL + path,
            headers=headers,
            json=payload,
            timeout=(8, 65),
            allow_redirects=False
        )

    response.raise_for_status()

    if response.status_code != 200:
        raise RuntimeError(
            f"예상하지 못한 API 응답: {response.status_code}"
        )

    return response.json()


# API 연결 테스트
if __name__ == "__main__":
    result = call_api("/models")

    print("Furiosa API 연결 성공!")
    print("사용 가능한 모델:")

    for model in result["data"]:
        print("-", model["id"])