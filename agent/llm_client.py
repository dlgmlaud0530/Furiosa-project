"""FuriosaAI LLM client and connection test."""
import time

from openai import (
    OpenAI,
    APIConnectionError,
    APITimeoutError,
    APIStatusError,
)

from agent.config import BASE_URL, API_KEY, MODEL


def create_client() -> OpenAI:
    """FuriosaAI 서버에 요청을 보낼 클라이언트 생성."""

    return OpenAI(
        base_url=BASE_URL,
        api_key=API_KEY,
        timeout=60.0,
        max_retries=1,
    )


def get_models(client: OpenAI) -> list[str]:
    """서버에서 사용 가능한 모델 목록 조회."""

    return [model.id for model in client.models.list()]


def generate_response(
    client: OpenAI,
    question: str,
) -> str:
    """사용자 질문에 대한 LLM 응답 생성."""

    # 추론 요청 시작 시간
    start_time = time.perf_counter()

    response = client.chat.completions.create(
    model=MODEL,
    messages=[
        {
            "role": "system",
            "content": (
                "당신은 온라인 쇼핑몰의 업무를 "
                "지원하는 AI Agent입니다. "
                "한국어로 간결하게 답변하세요."
            ),
        },
        {
            "role": "user",
            "content": question,
        },
    ],
    max_completion_tokens=2000,

    # EXAONE-4.5 Reasoning Mode 비활성화
    extra_body={
        "chat_template_kwargs": {
            "enable_thinking": False,
        }
    },
)

    # API 응답 소요 시간
    elapsed_time = time.perf_counter() - start_time

    # 응답 정보 추출
    choice = response.choices[0]
    message = choice.message
    usage = response.usage

    # 추론 결과 출력
    print("\n[Inference Information]")
    print("Model:", response.model)
    print("Finish reason:", choice.finish_reason)
    print(f"Response time: {elapsed_time:.3f} seconds")

    # 토큰 사용량 확인
    if usage is not None:
        print("\n[Token Usage]")
        print("Prompt tokens:", usage.prompt_tokens)
        print("Completion tokens:", usage.completion_tokens)
        print("Total tokens:", usage.total_tokens)

        details = getattr(
            usage,
            "completion_tokens_details",
            None,
        )

        if details is not None:
            reasoning_tokens = getattr(
                details,
                "reasoning_tokens",
                None,
            )

            if reasoning_tokens is not None:
                print("Reasoning tokens:", reasoning_tokens)

    # 최종 답변 추출
    content = message.content or ""

    print("\n[Response Information]")
    print("Content length:", len(content))

    if choice.finish_reason == "length":
        print("Warning: Token limit reached.")

    return content


def main() -> None:
    """LLM 서버 연결 및 추론 테스트."""

    client = create_client()

    try:
        print("\n[1] Available models")

        models = get_models(client)

        for model in models:
            print("-", model)

        if MODEL not in models:
            print("\nConfigured model not found:", MODEL)
            return

        print("\n[2] Inference test")

        question = (
            "고객이 온라인 쇼핑몰에서 무선 이어폰을 "
            "구매했습니다. 주문 접수 이후 수행해야 하는 "
            "업무를 순서대로 간단히 설명하세요."
        )

        answer = generate_response(client, question)

        print("\n[3] LLM response")
        print(answer or "Empty response")

    except APITimeoutError:
        print("Error: Request timed out.")

    except APIConnectionError:
        print("Error: Cannot connect to the server.")

    except APIStatusError as error:
        print("HTTP status:", error.status_code)

    finally:
        client.close()


if __name__ == "__main__":
    main()