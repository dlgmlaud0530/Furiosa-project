"""FuriosaAI LLM connection settings."""

import os
from pathlib import Path

from dotenv import load_dotenv


# 프로젝트 최상위 폴더 경로
ROOT_DIR = Path(__file__).resolve().parent.parent

# .env 파일 경로
ENV_PATH = ROOT_DIR / ".env"

# 환경변수 불러오기
load_dotenv(ENV_PATH)


# 필수 환경변수 확인
def get_required_env(name: str) -> str:
    value = os.getenv(name, "").strip()

    if not value:
        raise ValueError(
            f"Required environment variable missing: {name}"
        )

    return value


BASE_URL = get_required_env("FURIOSA_BASE_URL")
API_KEY = get_required_env("FURIOSA_API_KEY")
MODEL = get_required_env("FURIOSA_MODEL")