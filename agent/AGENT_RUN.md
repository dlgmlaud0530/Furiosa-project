# PrivacyTrace Agent 실행 및 인계

기준은 develop 6643571, Agent 46b643a, 선택 사항인 RAG d5837a5. 기존 파일은 유지하고 agent 폴더에 새 파일만 추가한다. 팀의 공통 스키마가 변경됐으면 먼저 테스트한다.

## Windows PowerShell

프로젝트 최상위에서 실행한다. 루트 .env에 수업용 FURIOSA_BASE_URL, FURIOSA_API_KEY, FURIOSA_MODEL이 필요하다. 모델은 furiosa-ai/EXAONE-4.5-33B-FP8 기준이다. RAG용 FURIOSA_LLM_MODEL과 구분한다. 가상 데이터만 사용한다.

~~~
python -m pip install -r agent/requirements.txt -r backend/requirements-live.txt -r backend/requirements-dev.txt
python -m pip check
python -m pytest -q agent/test_decider.py
python -m agent.check_agent
python -m uvicorn agent.live:create_app --factory --host 127.0.0.1 --port 8000
~~~

마지막 명령은 서버를 계속 실행한다. 기존 8000 포트 서버가 있으면 먼저 종료한다. 대시보드에서 API를 선택하거나 http://127.0.0.1:8000/docs 로 접속한다. POST /api/v1/simulations 에 아래 본문을 넣어 생성한 뒤 반환된 simulation_id로 POST /api/v1/simulations/{simulation_id}/step 을 한 번씩 실행한다. GET /api/v1/simulations/{simulation_id}/events 로 결과를 확인한다.

~~~json
{"scenario_id":"EXCESSIVE_DATA_TRANSFER","mode":"RULE_ENFORCEMENT"}
~~~

목표는 첫 요청 ORDER_ID + PHONE 차단 후 두 번째 ORDER_ID 단독 전달이다. 감사 모드에서는 첫 요청도 DENY와 EXECUTED가 동시에 기록될 수 있다. 실제 모델의 선택은 달라질 수 있다. 화면이 시간을 초과하면 같은 ID의 상태를 먼저 조회한다.

## 동작 및 검증 범위

- agent.live가 백엔드 create_app에 참여자를 주입한다. 기존 backend.live:create_live_app은 팀의 원래 텍스트 방식이다. 새 Tool 경로는 agent.live:create_app으로 시작한다.
- decide_action은 상태를 받아 도구 한 개를 선택한다. 이름을 ACCESS, USE, TRANSFER로 변환하고 공통 Action 스키마 및 식별자와 경로를 검사한다. 잘못된 출력은 1회 재요청한다. 실제 실행, 정보 보유 및 정책 판단은 백엔드가 맡는다. 도구 요청 자체가 한 단계이므로 Agent가 후속 단계나 추가 전송을 실행하지 않는다.
- 미등록 external-ai는 해당 시나리오에 한해 가상 목적지로 표현한다. 백엔드는 미등록 기업 전송을 항상 차단한다.
- RAG_ENFORCEMENT는 rag/evaluator.py 및 해당 팀 모듈 필요. 없으면 모의 정책으로 대체하지 않는다. 추론 API 오류 시 백엔드의 502, RAG 평가기 내부 장애 시 REVIEW 여부를 확인한다.
- 서버가 tools 옵션을 거부하면 python -m agent.check_agent --mode json 으로 비교한다. 서버도 JSON으로 전환하려면 PowerShell에서 $env:PRIVACYTRACE_AGENT_MODE="json" 설정 후 재시작한다. 복귀는 "tools"로 설정한다. JSON 모드는 Tool Calling으로 집계하지 않는다.
- python -m agent.check_agent --all 은 규칙 모드 7개 시나리오의 13단계를 실제 모델로 실행한다. 실패 재시도에 따라 추가 호출이 발생할 수 있다. 참조와 항목 순서를 제외한 완전 일치를 측정한다. 시스템 지침은 팀 시나리오의 절차와 일부 필드를 포함하므로 일반화 정확도가 아니다. 시나리오별 첫 불일치와 이후 상태도 확인한다.
- 오프라인 검사는 OpenAI SDK의 네트워크를 모의 응답으로 교체해 요청 직렬화, 오류 처리, API 연결을 검사한다. 실제 모델 성능과 무관하다. SDK 버전은 agent/requirements.txt를 따른다.

## PR 초안

feat(agent): 개인정보 처리 행동 선택 및 백엔드 연동 구현

- 공통 ActionDecider 구현, 도구 3종, 응답 검증, 오류 재시도, 지연시간 및 토큰 기록
- 기존 백엔드와 공통 계약 변경 없이 선택 실행용 FastAPI 팩토리 추가
- agent/decider.py, live.py, check_agent.py, test_decider.py, AGENT_RUN.md 추가
- 외부 호출을 모의한 테스트 31개 통과. 실제 서버 결과와 미해결 항목은 제출 전 별도 기록
