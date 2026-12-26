# PrivacyTrace 프론트엔드

Node.js 22 이상과 npm을 사용합니다. macOS에서 Homebrew가 설치되어 있고 `npm` 명령을 찾을 수 없다면 먼저 `brew install node`를 실행한 뒤 `node -v`와 `npm -v`로 확인하세요.

GitHub Desktop에서 현재 브랜치가 **Frontend_SunWoo**인지 확인하세요. 저장소 루트에서 터미널을 열고 실행합니다.

```sh
cd frontend
npm install
npm run dev
```

[localhost:5173](http://127.0.0.1:5173)에서 시나리오를 선택한 뒤 **비교 실행**을 누릅니다. 기본 목 데이터에는 팀의 가상 시나리오 7종에 대한 모드별 실행 결과가 들어 있어, Python 서버나 API 키 없이 화면을 확인할 수 있습니다. 정책 모드 선택은 위험 지표, 그래프, 실행 로그에 함께 적용됩니다. 그래프의 점선은 차단된 요청입니다. 화살표나 경로 목록을 선택하면 요청 항목과 판단 근거를 확인할 수 있습니다. 모드 비교 표의 RAG 판단은 정책 조언이 포함된 단계 수입니다. 위험 지표는 차단된 전송, 실제 수신 기업 수, 비인가 전송 성공 수로 비교합니다. 현재 목 계약에서 감사 모드와 규칙 적용 모드의 실행 결과는 같습니다.

## 백엔드 연결

다른 터미널을 저장소 루트에서 열고 Python 3.11+ 환경에서 실행합니다.

```sh
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

화면의 **데이터 소스**를 **백엔드 API**로 바꿉니다. 기본 API 경로는 `http://127.0.0.1:8000/api/v1`입니다. 다른 주소를 쓸 경우 `VITE_API_URL`에 `/api/v1`까지 포함한 주소를 지정하고 Vite를 다시 실행합니다.

## 개발 파일

- `src/main.tsx`는 실행 폼, 데이터 소스와 화면 상태를 관리합니다.
- `src/Results.tsx`는 위험 지표, 모드 비교 차트, Agent 로그와 RAG 근거를 구성합니다.
- `src/FlowMap.tsx`는 완료된 전송과 차단된 요청의 경로, 기업별 보유 항목을 그립니다.
- `src/data.ts`는 목 결과와 REST API를 같은 형식으로 화면에 전달합니다.
- `src/mock-results.json`은 목 엔진의 실행 결과입니다. 팀의 목 시나리오나 정책 JSON이 바뀌면 저장소 루트에서 `python frontend/generate_mock.py`로 갱신할 수 있습니다. 이 작업에는 백엔드 Python 의존성이 필요합니다.

`npm run build`로 TypeScript 검사와 배포용 빌드를 실행합니다.
