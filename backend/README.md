# PrivacyTrace 백엔드

저장소 루트에서 Python 3.11 이상으로 실행합니다.

```sh
python -m pip install -r backend/requirements-dev.txt
python -m pytest -q
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

[Swagger UI](http://127.0.0.1:8000/docs)에서 시나리오를 선택하고 시뮬레이션을 생성한 뒤, 반환된 UUID로 `/step` 또는 `/run`을 호출합니다. 기본 앱은 [가상 시나리오](../tests/fixtures/scenarios.json)의 행동과 정책 조언을 재생합니다. 외부 서비스나 API 키가 필요하지 않습니다.

## Agent와 RAG 연결

`create_app(participant_factory=...)`에 시뮬레이션마다 한 번 호출할 함수를 넘깁니다. 함수는 초기 `State`의 복사본을 받아 [공통 인터페이스](../shared/interfaces.py)를 구현하는 Agent와 RAG 객체를 순서대로 반환합니다. 아래는 팀에서 제공하는 생성 함수를 연결하는 예시입니다.

```python
from backend.main import create_app
from shared.schemas import SimulationMode


def build_app(make_agent, make_evaluator):
    def participants(state):
        agent = make_agent()
        rag = make_evaluator() if state.mode == SimulationMode.RAG_ENFORCEMENT else None
        return agent, rag

    return create_app(participant_factory=participants)
```

- Agent는 `decide_action(state)`에서 `state.last_event`와 현재 보유 항목을 참고해 `Action`을 반환합니다. 총 단계 수는 선택한 시나리오를 따릅니다.
- RAG는 `evaluate_policy(query)`에서 `PolicyAdvice`를 반환합니다. 근거 ID는 [현재 정책](../policies/privacy_policy.json)에 있어야 합니다. RAG 모드에서 평가기가 누락되면 시뮬레이션 생성을 중단합니다.
- 백엔드는 [v1 명세](../API_SPEC.md)에 따라 전송 가능 여부를 최종 결정합니다. `DENY`와 `REVIEW`는 차단 이벤트로 기록합니다. `AUDIT_ONLY`도 현재 명세의 차단 규칙을 유지합니다.

## 연동 오류와 재시도

참여자 초기화나 호출이 실패하거나 반환값이 잘못되면 연동 앱은 HTTP 502를 반환합니다. 이때 외부 예외 원문을 응답에 포함하지 않습니다. 실패한 단계에서는 이벤트와 보유 항목을 갱신하지 않습니다. `/run` 도중 실패하면 같은 UUID로 다시 호출해 마지막으로 완료된 단계 다음부터 재개합니다. Agent도 다시 호출되므로 진행 상황은 `state.step`과 `state.last_event`로 확인합니다.

같은 UUID의 요청은 순차 처리하며 서로 다른 시뮬레이션은 독립적으로 실행합니다. 외부 호출의 시간 제한은 각 클라이언트에서 설정합니다. 상태는 서버 프로세스의 메모리에 있으므로 단일 워커로 실행합니다.

[연동 테스트](../tests/test_backend_integration.py)에서 정책 검토 후 재요청, 장애 복구, 동시 요청 예제를 확인할 수 있습니다.
