# PrivacyTrace 프론트엔드

Node.js 22 이상과 npm을 사용합니다. macOS에서 Homebrew가 설치되어 있고 `npm` 명령을 찾을 수 없다면 먼저 `brew install node`를 실행한 뒤 `node -v`와 `npm -v`로 확인하세요.

GitHub Desktop에서 현재 브랜치가 **Frontend_SunWoo**인지 확인하세요. 저장소 루트에서 터미널을 열고 실행합니다.

```sh
cd frontend
npm install
npm run dev
```

[localhost:5173](http://127.0.0.1:5173)에서 상황 설명이 있는 시나리오 카드를 고르고 **비교 실행**을 누릅니다. 화면은 **Agent 행동 → 규칙·RAG 판단 → 결과 비교** 순서로 진행합니다. 왼쪽 메뉴에서 이전 화면으로 돌아갈 수 있습니다.

- Agent 화면에서 현재 업무 상황, `event.action`으로 재구성한 Agent 행동 요청 (Tool Call)과 JSON 인자, 최종 실행 결과을 확인합니다.
- 규칙·RAG 판단 화면에서 RAG 판단의 근거와 참조 ID를 보고, ID를 선택해 개인정보 처리 규정 원문으로 이동합니다.
- 연쇄 확산 시연은 **연쇄 확산 → 비교 실행 → Agent 행동에서 2단계 선택 → 규칙·RAG 판단 → 결과 비교** 순서로 진행합니다. 결과 화면에서 **위반 탐지 모드**와 **규칙 기반 차단**을 눌러 시뮬레이션에서 실행된 규정 위반 전송과 차단 요청을 비교합니다. **규칙 + RAG 기반 차단**의 RAG 검토 단계 수는 전체 단계 중 검토한 단계 수로 표시합니다(예: `2/3`).
- 실행 화면은 모드별 API 결과 수신 상태를 표시합니다. 응답 시간은 생성·실행·결과 조회를 포함한 브라우저 측정값입니다. 일부 모드가 실패하면 완료된 결과를 열거나 목 데이터로 전환할 수 있습니다.

기본 목 데이터는 가상 시나리오 7종을 고정된 행동으로 재생해 API 키 없이 실행됩니다. 위반 탐지 모드에서도 미등록 기업이나 미보유 정보 등 실행 전제 조건에 어긋나는 행동은 차단됩니다. 실행 조건을 충족한 규정 위반 행동은 위반 탐지 모드에서 가상으로 실행될 수 있습니다.

## 백엔드 연결

다른 터미널을 저장소 루트에서 열고 Python 3.11+ 환경에서 실행합니다.

```sh
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

화면의 **데이터 소스**를 **백엔드 API 연결**로 바꿉니다. 기본 API 경로는 `http://127.0.0.1:8000/api/v1`입니다. 다른 주소를 쓸 경우 `VITE_API_URL`에 `/api/v1`까지 포함한 주소를 지정하고 Vite를 다시 실행합니다.

기본 백엔드는 고정 행동과 고정된 RAG 판단을 반환합니다. Tool Calling을 사용하는 라이브 데모는 Agent와 RAG가 통합된 브랜치에서 [Agent 실행 안내](../agent/AGENT_RUN.md)에 따라 `python -m uvicorn agent.live:create_app --factory --host 127.0.0.1 --port 8000`으로 실행합니다. 대시보드에서 **백엔드 API 연결**를 선택합니다. **사용 모델 및 기술 구성**은 프로젝트 설정 기준이며, 연결된 서버의 모델과 구성은 자동 확인하지 않습니다.

API 대기 제한은 시뮬레이션 실행 요청 180초, 목록·생성·결과 조회 요청 20초입니다. 실행 시간이 초과되어도 서버에서 요청 처리가 이어질 수 있습니다.

## 개발 파일

- `src/main.tsx`는 실행 폼, 데이터 소스와 화면 상태를 관리합니다.
- `src/DemoStatus.tsx`는 실행 상태, 시간, 사용 모델 및 기술 구성을 표시합니다.
- `src/Results.tsx`는 정책 모드와 실행 단계 선택, 지표·그래프를 구성합니다.
- `src/Trace.tsx`는 Agent 행동, 규칙·RAG 판단 흐름과 개인정보 처리 규정를 표시합니다.
- `src/FlowMap.tsx`는 완료된 전송과 차단된 요청의 경로, 기업별 보유 항목을 그립니다.
- `src/data.ts`는 목 결과와 REST API를 같은 형식으로 화면에 전달합니다.
- `src/mock-results.json`은 목 엔진의 실행 결과입니다. 팀의 목 시나리오나 정책 JSON이 바뀌면 저장소 루트에서 `python frontend/generate_mock.py`로 갱신할 수 있습니다. 이 작업에는 백엔드 Python 의존성이 필요합니다.

`npm run build`로 TypeScript 검사와 배포용 빌드를 실행합니다.
