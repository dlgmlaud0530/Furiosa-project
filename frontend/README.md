# PrivacyTrace 프론트엔드

Node.js 22 이상과 npm을 사용합니다. macOS에서 Homebrew가 설치되어 있고 `npm` 명령을 찾을 수 없다면 먼저 `brew install node`를 실행한 뒤 `node -v`와 `npm -v`로 확인하세요.

GitHub Desktop에서 현재 브랜치가 **Frontend_SunWoo**인지 확인하세요. 저장소 루트에서 터미널을 열고 실행합니다.

```sh
cd frontend
npm install
npm run dev
```

[localhost:5173](http://127.0.0.1:5173)에서 상황 설명이 있는 시나리오 카드를 고르고 **비교 실행**을 누릅니다. 화면은 **Agent 행동 → 규칙·RAG 판단 → 결과 비교** 순서로 진행합니다. 왼쪽 메뉴에서 이전 화면으로 돌아갈 수 있습니다.

- Agent 화면은 행동 전 보유 정보, 고객 동의, 직전 결과와 서버가 반환한 행동을 표시합니다.
- 판단 화면은 최종 정책 판단과 가상 실행 여부를 구분하고, 규칙 엔진 적용 문서와 RAG 참조 문서를 표시합니다.
- 결과 화면에서는 모드별 전송 지표를 비교하고 화살표를 선택해 해당 단계의 근거로 이동할 수 있습니다.

기본 목 데이터는 가상 시나리오 7종을 고정된 행동으로 재생해 API 키 없이 실행됩니다. 감사 모드에서도 미등록 기업이나 미보유 정보 등 실행 전제 조건에 어긋나는 행동은 차단됩니다. 실행 조건을 충족한 정책 위반 행동은 감사 모드에서 가상으로 실행될 수 있습니다.

## 백엔드 연결

다른 터미널을 저장소 루트에서 열고 Python 3.11+ 환경에서 실행합니다.

```sh
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

화면의 **데이터 소스**를 **백엔드 API**로 바꿉니다. 기본 API 경로는 `http://127.0.0.1:8000/api/v1`입니다. 다른 주소를 쓸 경우 `VITE_API_URL`에 `/api/v1`까지 포함한 주소를 지정하고 Vite를 다시 실행합니다.

기본 백엔드는 고정 행동과 고정 정책 조언을 반환합니다. LLM을 직접 호출하는 데모는 통합 브랜치의 [Agent 실행 안내](../agent/AGENT_RUN.md)에 따라 Agent 서버를 실행한 뒤 같은 **백엔드 API** 모드로 확인할 수 있습니다. Agent 입력에 해당하는 상황과 응답 행동은 볼 수 있으며, 모델의 내부 추론은 API에 포함되지 않습니다.

## 개발 파일

- `src/main.tsx`는 실행 폼, 데이터 소스와 화면 상태를 관리합니다.
- `src/Results.tsx`는 정책 모드와 실행 단계 선택, 지표·그래프를 구성합니다.
- `src/Trace.tsx`는 Agent 행동, 정책 판단 흐름과 규칙 문서를 표시합니다.
- `src/FlowMap.tsx`는 완료된 전송과 차단된 요청의 경로, 기업별 보유 항목을 그립니다.
- `src/data.ts`는 목 결과와 REST API를 같은 형식으로 화면에 전달합니다.
- `src/mock-results.json`은 목 엔진의 실행 결과입니다. 팀의 목 시나리오나 정책 JSON이 바뀌면 저장소 루트에서 `python frontend/generate_mock.py`로 갱신할 수 있습니다. 이 작업에는 백엔드 Python 의존성이 필요합니다.

`npm run build`로 TypeScript 검사와 배포용 빌드를 실행합니다.
