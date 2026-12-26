# PrivacyTrace 백엔드

저장소 루트에서 Python 3.11 이상으로 실행합니다.

```sh
python -m pip install -r backend/requirements-dev.txt
python -m pytest -q
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

[Swagger UI](http://127.0.0.1:8000/docs)에서 시나리오를 선택하고 시뮬레이션을 생성한 뒤, 반환된 UUID로 `/step` 또는 `/run`을 호출합니다. 기본 앱은 [가상 시나리오](../tests/fixtures/scenarios.json)의 행동과 정책 조언을 재생합니다. 외부 서비스나 API 키가 필요하지 않습니다.

## 정책 집행 전후 비교

프론트에서 **백엔드 API → 연쇄 확산 → 비교 실행**을 선택합니다. 브라우저에 저장된 목 데이터는 별도로 생성한 시점의 결과입니다.

| 연쇄 확산 | 전송 완료 | 전송 차단 | 수신 기업 | 비인가 전송 성공 |
|---|---:|---:|---:|---:|
| 감사 | 3 | 0 | 3 | 2 |
| 규칙 적용 | 1 | 2 | 1 | 0 |
| 규칙 + RAG | 1 | 2 | 1 | 0 |

감사 모드에서 광고사의 재공유는 `policy_decision=DENY`와 `execution_result=EXECUTED`로 기록됩니다. 배송사가 가명 고객 ID를 보유하게 되므로 다음 단계에서 결제사로 전달할 수 있습니다. 미등록 기업·고객, 잘못된 송수신 관계, 미보유 항목은 모든 모드에서 `DENY`와 `BLOCKED`로 기록하며 RAG를 호출하지 않습니다.

- `denied_count`와 `review_count`는 정책 판단을, `executed_count`와 `blocked_count`는 모든 행동의 실행 결과를 셉니다.
- `unauthorized_transfer_count`는 이동 그래프에서 최종 판단이 `DENY` 또는 `REVIEW`인 전송 건수입니다. 조회·이용까지 포함하려면 이벤트에서 `execution_result == "EXECUTED"`이고 `policy_decision != "ALLOW"`인 건을 셉니다.
- 과도한 정보 제공 시나리오는 두 요청을 모든 모드에서 같은 순서로 재생합니다. 감사 모드에서 첫 전송으로 받은 전화번호는 두 번째 요청에서 제외해도 보유 항목에 남습니다.
- 기본 시나리오에서 규칙과 RAG의 집행 결과는 같습니다. RAG의 추가 효과를 평가하려면 판단이 달라질 수 있는 별도 사례와 정답이 필요합니다.

## 실행 방식 선택

기본 서버는 팀의 외부 모듈을 불러오지 않습니다. 아래에서 하나를 선택해 저장소 루트에서 실행합니다. 어떤 서버를 선택해도 프론트의 데이터 소스는 **백엔드 API**로 지정합니다.

| 실행 방식 | 행동 생성 | RAG 적용 모드의 정책 조언 | 실행 명령 |
|---|---|---|---|
| 목 서버 | 고정 시나리오 | 고정 조언 | `python -m uvicorn backend.main:app` |
| RAG 비교 | 고정 시나리오 | RAG 평가기 | `python -m uvicorn backend.live:create_rag_app --factory` |
| Agent 연동 | 단계별 LLM 응답 | RAG 평가기 | `python -m uvicorn backend.live:create_live_app --factory` |

두 연동 서버에는 `rag/evaluator.py`와 관련 모듈이 필요합니다. Agent 연동에는 `agent/llm_client.py`도 필요합니다. 각각 `RAG_Serim`의 `RAGPolicyEvaluator`와 `AI_Agent_Seongwon`의 `create_client`, `generate_response`를 사용합니다. 담당 모듈이 통합된 작업 트리에서 `python -m pip install -r backend/requirements-live.txt`를 실행합니다. 모듈이나 필수 설정이 없으면 연동 서버 시작 시 오류를 표시합니다.

| 환경 변수 | 용도 |
|---|---|
| `FURIOSA_BASE_URL`, `FURIOSA_API_KEY` | 두 연동 서버에 필요한 API 기본 주소와 인증 정보 |
| `FURIOSA_MODEL` | Agent 연동에서 행동을 생성할 모델 |
| `FURIOSA_LLM_MODEL`, `FURIOSA_EMBEDDING_MODEL` | RAG 담당 모듈의 기본 판단 모델과 임베딩 모델을 변경할 때 지정 |

인증 정보는 로컬 환경 변수 또는 팀 모듈이 읽는 저장소 루트의 `.env`에서 관리하며 요청 본문이나 Git에 넣지 않습니다. Agent 연동에서는 가상 상태와 직전 이벤트가 LLM으로 전달됩니다. 두 연동 서버 모두 RAG 적용 모드에서 실행 전제 조건을 충족할 때만 RAG를 호출합니다. 이때 정책 검색과 판단에 외부 API를 사용합니다.

Agent가 생성한 행동은 [공통 모델](../shared/schemas.py)의 `Action` JSON 하나로 검증하고, 정책 판단과 보유 항목 변경은 백엔드에서 처리합니다. 동적 실행에서는 같은 목표라도 모드별 요청이 달라질 수 있습니다. 같은 행동을 기준으로 효과를 비교할 때는 RAG 비교 서버를 선택합니다.

프론트의 요청 시간 제한은 현재 20초입니다. 모델 호출이 길어져 브라우저가 대기를 중단해도 서버에서 실행이 이어질 수 있습니다. 이때 같은 UUID의 상태를 조회하고 남은 단계만 실행합니다.

## 별도 Agent와 RAG 구현 연결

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
- Agent와 RAG를 연결해도 최종 집행은 백엔드가 담당합니다. 규칙 적용 모드는 규칙이 허용할 때, RAG 적용 모드는 규칙과 RAG가 모두 허용할 때 실행합니다.

## 연동 오류와 재시도

참여자 초기화나 호출이 실패하거나 반환값이 잘못되면 연동 앱은 HTTP 502를 반환합니다. 이때 외부 예외 원문을 응답에 포함하지 않습니다. 실패한 단계에서는 이벤트와 보유 항목을 갱신하지 않습니다. `/run` 도중 실패하면 같은 UUID로 다시 호출해 마지막으로 완료된 단계 다음부터 재개합니다. Agent도 다시 호출되므로 진행 상황은 `state.step`과 `state.last_event`로 확인합니다.

같은 UUID의 요청은 순차 처리하며 서로 다른 시뮬레이션은 독립적으로 실행합니다. 외부 호출의 시간 제한은 각 클라이언트에서 설정합니다. 상태는 서버 프로세스의 메모리에 있으므로 단일 워커로 실행합니다.

[연동 테스트](../tests/test_backend_integration.py)에서 정책 검토 후 재요청, 장애 복구, 동시 요청 예제를 확인할 수 있습니다.
