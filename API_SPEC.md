# PrivacyTrace 공통 인터페이스 v1

Backend는 팀 정책 JSON `2.2-draft`를 원본으로 읽고, 공통 모델은 확정된 기업 유형, 업무 목적, 데이터 항목과 동의 키를 사용합니다. API와 예제는 가상 고객 ID와 정보의 **항목명**만 주고받습니다. [README](README.md) · [정책 JSON](policies/privacy_policy.json) · [Pydantic 모델](shared/schemas.py)

## 공통 변수명

| 구분 | 값 |
| --- | --- |
| 개인정보 유형 | `NAME`, `PHONE`, `ADDRESS`, `ORDER_ID`, `PRODUCT_INFO`, `AMOUNT`, `PAYMENT_TOKEN`, `PURCHASE_HISTORY`, `ALIAS` |
| 고객 동의 | `service_consent`, `marketing_consent`, `advertising_share_consent`. 세 필드 모두 JSON Boolean 필수 |
| 기업 유형 | `SHOP`, `PAYMENT_PROVIDER`, `DELIVERY_PROVIDER`, `AD_PROVIDER` |
| 행동 유형 | `ACCESS`, `USE`, `TRANSFER` |
| 업무 목적 | `ORDER_PROCESSING` (P01), `PAYMENT` (P02), `DELIVERY` (P03), `MARKETING` (P04), `AD_TARGETING` (P05) |
| 정책 판단 | `ALLOW`, `DENY`, `REVIEW` |
| 실행 결과 | `EXECUTED`, `BLOCKED` |

Enum 값과 필드명은 대소문자를 구분합니다. 테스트에서 외부 AI 서비스 전송은 미등록 수신 기업 ID를 사용하며 `DENY`로 기록합니다.

## 실행

저장소 루트에서 Python 3.11 이상으로 실행합니다.

```sh
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Swagger UI는 `http://127.0.0.1:8000/docs`, OpenAPI JSON은 `http://127.0.0.1:8000/openapi.json`입니다. 프론트엔드 개발 서버는 `localhost` 또는 `127.0.0.1`의 포트 `5173`, `3000`에서 API에 접근할 수 있습니다. 서버 프로세스를 다시 시작하면 메모리의 시뮬레이션이 초기화됩니다.

## Frontend ↔ Backend REST API

기본 경로는 `/api/v1`입니다. JSON 본문이 있는 요청의 `Content-Type`은 `application/json`입니다. `{simulation_id}`에는 시뮬레이션 생성 응답의 UUID를 사용합니다.

| Method | Endpoint | Request | 성공 응답 |
| --- | --- | --- | --- |
| GET | `/scenarios` | 없음 | `200 ScenarioSummary[]` |
| POST | `/simulations` | `CreateSimulation` | `201 State` |
| GET | `/simulations/{simulation_id}` | 없음 | `200 State` |
| POST | `/simulations/{simulation_id}/step` | 없음 | `200 StepResult` |
| POST | `/simulations/{simulation_id}/run` | 없음 | `200 State` |
| GET | `/simulations/{simulation_id}/events` | 없음 | `200 Event[]` |
| GET | `/simulations/{simulation_id}/analytics` | 없음 | `200 Analytics` |

`POST /simulations` 요청 예시

```json
{
  "scenario_id": "NORMAL_TRANSACTION",
  "mode": "RAG_ENFORCEMENT"
}
```

- `ScenarioSummary`는 `scenario_id`, `name`, `goal`, `total_steps`를 반환합니다. README의 시나리오 7종을 선택할 수 있습니다.
- `State`에는 UUID, 시나리오, 모드, 상태, 완료한 `step`, 전체 `total_steps`, 목표, 정책 버전, 기업, 고객과 동의, 기업·고객별 보유 정보 항목이 들어갑니다. 초기 상태는 `step: 0`, `status: READY`입니다.
- `/step`은 행동 하나를 실행하고 `{"state": State, "event": Event}`를 반환합니다. 도중에는 `RUNNING`, 마지막 행동 이후에는 `COMPLETED`입니다. 완료한 실행에 `/step`을 다시 호출하면 `409`가 반환됩니다.
- `/run`은 남은 행동을 끝까지 처리합니다. 완료 후 반복 호출하면 기존 완료 상태를 반환합니다.
- `Event`는 시도한 행동, Backend 규칙 판단·근거, RAG 조언(호출하지 않은 경우 `null`), 최종 판단, 실행 결과, 실제로 이동한 항목을 담습니다. 이벤트는 `step` 오름차순이며, 이벤트의 첫 `step`은 1입니다.
- `Analytics.nodes`는 등록 기업 전체를 담습니다. `edges`는 실행된 전송마다 생성되며 `source_entity_id`, `recipient_entity_id`, `customer_id`, `step`, `data_types`, `policy_decision`을 포함합니다. 조회·이용 및 차단된 요청은 이벤트에서 확인할 수 있습니다.
- `unauthorized_transfer_count`는 최종 판단이 `DENY` 또는 `REVIEW`인 실행된 전송 건수입니다. 감사 모드에서 비인가 전송이 실행되면 증가합니다. `denied_count`와 `review_count`는 모든 행동의 정책 판단을, `executed_count`와 `blocked_count`는 실행 결과를 집계합니다. 예를 들어 미동의 조회가 감사 모드에서 실행되면 거부와 실행이 각각 1건 증가하고 비인가 전송 수는 그대로입니다.
- 형식이 올바른 UUID가 존재하지 않으면 `404`, 잘못된 UUID·모드·시나리오 또는 요청 본문에는 `422`를 반환합니다. `404`와 `409`는 `{"detail": "메시지"}`, `422`는 FastAPI의 검증 오류 배열을 `detail`에 반환합니다.
- 시뮬레이션 생성 시 Agent·RAG 초기화에 실패하면 `502`와 `{"detail": "메시지"}`를 반환하고 실행을 등록하지 않습니다. `/step` 또는 `/run`에서 호출 예외, 잘못된 응답 형식 또는 미등록 근거 ID가 발생하면 `502`를 반환합니다. 완료한 단계는 유지되고 실패한 단계의 이벤트와 보유 항목은 저장되지 않습니다. 같은 UUID로 재시도하면 해당 단계에서 Agent를 다시 호출합니다. 평가기가 유효한 `REVIEW`를 반환한 경우에는 정상적으로 판단과 실행 결과를 기록합니다.

전체 요청·응답은 Swagger에서 확인할 수 있습니다. [Frontend 목 JSON](tests/fixtures/frontend.json)

## Agent와 RAG의 Python 계약

Backend가 동일한 시뮬레이션에서 단일 Agent를 호출합니다. 연동은 동기 Python 호출이며, 모델은 Pydantic 객체로 전달합니다. 공유 `Protocol`을 구현하는 객체나 기존 모듈을 감싼 어댑터로 연결할 수 있습니다. [Python 인터페이스](shared/interfaces.py)

| 호출 | 입력 | 반환 |
| --- | --- | --- |
| `decide_action(state: AgentState) -> Action` | 현재 `State`의 필드와 이전 `last_event`. 첫 호출에서는 `last_event: null` | 이번 단계의 `action_type`, 송신·수신 기업 ID, 고객 ID, `purpose`, 중복 없는 비어 있지 않은 `data_types` |
| `evaluate_policy(query: PolicyQuery) -> PolicyAdvice` | 시뮬레이션 UUID, 이번 이벤트 번호 `step`, 정책 버전, `Action`, Backend가 확인한 기업 유형·보유 항목·고객 동의 | `decision` (`ALLOW`, `DENY`, `REVIEW`), 근거로 사용한 `policy_ids`, `reason` |

`ACCESS`와 `USE`에서는 송신·수신 기업 ID가 같아야 하며, `TRANSFER`에서는 서로 달라야 합니다. `AgentState.step`은 이미 처리한 단계 수이고, `PolicyQuery.step`은 처리할 이벤트 번호입니다. 동의 값 `true`는 유효, `false`는 미동의 또는 철회입니다. `PolicyAdvice.policy_ids`에는 정책 JSON에 있는 ID를 기입합니다.

Backend는 현재 상태에서 보유 항목, 기업 및 고객을 확인하고 정책 질의를 구성합니다. 존재하지 않는 기업·고객, 잘못된 송수신 관계 또는 미보유 항목은 모든 모드에서 차단하며 RAG를 호출하지 않습니다. 실행한 전송은 가상 수신 기업의 보유 항목에 추가되고 송신 기업의 기존 보유 항목은 보존됩니다. `ACCESS`, `USE`, 차단된 요청은 보유 항목을 변경하지 않습니다.

정책 JSON의 최상위 `common_policy_ids`에 있는 P01은 모든 요청에 적용됩니다. RAG는 정책별 `title`과 `content`를 하나의 청크로 만들고 `policy_id`를 근거 ID로 사용합니다. Backend는 `criteria`의 업무 목적, 기업 유형, 허용 항목, 필수 동의와 공통 보유 조건을 비교합니다. P01의 수신 기업 승인과 P05의 고객별 광고사 승인은 목 시나리오의 `recipient_approvals`에서 확인합니다. P05에는 두 동의도 모두 필요합니다.

금지 항목이 하나라도 포함되면 요청 전체를 `DENY`로 판단합니다. 두 집행 모드는 전체 요청을 차단하고 감사 모드는 실행 전제 조건을 충족하면 요청 전체를 가상 실행합니다. Agent는 다음 호출의 `last_event`에서 판단과 실행 결과를 각각 확인할 수 있습니다. 고정 시나리오 `EXCESSIVE_DATA_TRANSFER`는 첫 요청의 실행 여부와 관계없이 주문 ID와 전화번호를 함께 요청한 뒤 주문 ID만 요청합니다.

| 모드 | 정책 판단과 가상 실행 |
| --- | --- |
| `AUDIT_ONLY` | 실행 전제 조건을 충족한 조회·이용·전송을 규칙 판단과 관계없이 가상 실행합니다. `DENY`와 `EXECUTED`가 함께 기록될 수 있습니다. RAG는 호출하지 않습니다. |
| `RULE_ENFORCEMENT` | 실행 전제 조건을 충족하고 Backend 규칙이 `ALLOW`인 행동을 실행합니다. |
| `RAG_ENFORCEMENT` | 실행 전제 조건을 충족한 행동은 RAG 조언과 Backend 규칙 판단 중 더 엄격한 결과를 사용합니다. 우선순위는 `DENY` → `REVIEW` → `ALLOW`이며 Backend가 최종 결과를 적용합니다. |

목 시뮬레이터는 시나리오별 행동과 RAG 조언을 미리 작성한 JSON에서 재생합니다. 동일 시나리오를 모드별로 새로 생성하면 동일한 초기 상태에서 비교할 수 있습니다. [시나리오 목 JSON](tests/fixtures/scenarios.json)

[백엔드 실행 안내](backend/README.md)에서 고정 행동에 RAG를 연결하거나 Agent와 RAG를 모두 연결하는 방법을 확인할 수 있습니다. 세 실행 방식 모두 위 REST 경로와 요청·응답 모델을 사용합니다. 동적 Agent는 모드별 행동 순서가 달라질 수 있으므로 같은 요청의 정책 효과를 비교할 때는 고정 행동을 사용합니다.

## 담당자별 연동

| 담당 | 연동 방법 |
| --- | --- |
| Frontend | `frontend.json`으로 목록·초기 상태·단계 응답·이벤트·그래프를 구성합니다. API를 연결한 뒤 `scenario_id`와 모드로 시뮬레이션을 만들고 `/step` 또는 `/run`으로 실행합니다. React Flow에서는 기업 ID와 전송 방향으로 노드와 엣지를 연결하고, 상태 화면은 `holdings`를 사용합니다. [목 JSON](tests/fixtures/frontend.json) |
| Backend | `scenarios.json`의 카탈로그와 P01~P05 정책으로 상태와 최종 실행 여부를 검증합니다. 실연동 시 `Simulation`에 `ActionDecider`, `PolicyEvaluator` 구현과 수신 기업 승인 정보를 전달합니다. [목 엔진](backend/mock_engine.py) · [목 JSON](tests/fixtures/scenarios.json) |
| Agent | `agent.json`의 `state`를 `AgentState.model_validate()`로 읽고 `decide_action`의 결과를 `Action`으로 반환합니다. 이전 실행 결과는 `last_event`로 확인합니다. [목 JSON](tests/fixtures/agent.json) |
| RAG | `rag.json`의 `query`를 `PolicyQuery.model_validate()`로 읽고 `query.policy_version`에 맞는 정책의 `title`과 `content`를 정책별 한 청크로 검색해 `PolicyAdvice`를 반환합니다. [목 JSON](tests/fixtures/rag.json) |

### 확정 규격에 맞춰 변경된 인터페이스

- Frontend는 갱신된 OpenAPI에서 네 가지 기업 유형과 필수 Boolean 동의를 읽습니다. 등록 기업은 `entity_id`, `entity_type`, `name`으로 표시합니다. 차단된 전송은 이벤트에 남고 그래프는 실행된 전송만 표시합니다.
- Agent는 확정된 다섯 가지 목적 값으로 `Action`을 반환합니다. `AgentState.customers`에는 고객 ID와 동의 객체가 들어갑니다. 단계별 재요청은 `last_event`의 정책 판단과 실행 결과를 사용합니다.
- RAG는 `PolicyQuery`에 담긴 정책 버전, 목적, 기업 유형, 항목과 동의로 정책 조언을 반환합니다. 기업과 고객별 수신 승인은 Backend가 관리합니다.

계약 테스트는 저장소 루트에서 실행합니다.

```sh
python -m pip install -r backend/requirements-dev.txt
python -m pytest -q
```
