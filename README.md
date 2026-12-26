# Furiosa-project

> 정책 기반 개인정보 이동 추적 및 위험 분석 AI Agent

## 프로젝트 개요

PrivacyTrace는 기업 간 개인정보의 이동 및 활용 과정을 AI Agent로 시뮬레이션하고, 정책에 따른 개인정보 확산 경로와 잠재적 유출 위험을 분석하는 시스템입니다.

온라인 쇼핑몰의 업무 환경을 기반으로 하나의 AI Agent가 상황에 따른 업무 행동을 결정하며, RAG 기반 정책 분석과 권한 검증을 통해 개인정보의 이동 과정을 추적합니다.

## 개발 배경

기존에도 외부 해킹, 내부자의 정보 반출, 관리 소홀 등으로 인한 개인정보 유출 사고는 지속적으로 발생해 왔습니다.

최근 생성형 AI의 발전과 기업의 데이터 활용 확대에 따라 개인정보의 이동 경로가 복잡해지고 있으며, 외부 AI 서비스로의 정보 반출, 최초 수집 목적을 벗어난 정보 활용, 비인가 재공유 등의 위험이 발생할 수 있습니다.

본 프로젝트는 이러한 개인정보 이동 과정을 시뮬레이션하고, 보안 정책에 따른 정보 확산 범위와 위험 발생 지점을 분석하는 것을 목표로 합니다.

## 주요 기능

- AI Agent 기반 동적 업무 시뮬레이션
- 정책 및 초기 조건에 따른 시나리오 생성
- 개인정보 항목별 이동 경로 추적
- RAG 기반 개인정보 정책 검색 및 위험 판단
- 개인정보 접근 권한 및 전송 가능 여부 검증
- 기업별 개인정보 보유 현황 및 이동 그래프 시각화
- 보안 정책 적용 전후 비교 및 성능 평가

## 시스템 아키텍처

```mermaid
flowchart TD
    U[User] --> F[Frontend]
    F <--> B[Backend / API]
    B <--> A[Single AI Agent]
    B <--> R[RAG Policy Analysis]
    R <--> P[Policy Documents]
    B --> V[Policy Engine]
    V --> E[Data Transfer / Block]
    E --> S[State Management]
    E --> L[Event Log]
    S --> B
    L --> G[Privacy Flow Analytics]
    G --> F
```

## 시뮬레이션 환경

온라인 쇼핑몰을 중심으로 가상의 기업 및 외부 서비스를 구성합니다.

| Entity | Description |
|---|---|
| Shopping Mall | 고객 정보 관리 및 주문 처리 |
| Payment Company | 결제 처리 |
| Delivery Company | 상품 배송 |
| Marketing Company | 고객 정보 기반 마케팅 |
| Advertising Company | 광고 대상 분석 및 광고 진행 |
| External AI Service | 문서 요약 및 데이터 분석을 위한 가상 외부 서비스 |

각 기업은 독립적인 객체로 구현하며, 단일 AI Agent가 현재 업무 상황과 기업의 상태를 기반으로 다음 행동을 결정합니다.

## 동작 방식

```mermaid
flowchart TD
    A[초기 환경 및 정책 설정] --> B[현재 업무 및 상태 확인]
    B --> C[AI Agent 행동 결정]
    C --> D[Tool Calling]
    D --> E{기업·고객·송수신 관계·보유 항목 유효}
    E -->|아니요| I[실행 차단]
    E -->|예| F[규칙 판단]
    F -->|감사| H[가상 행동 실행]
    F -->|규칙 적용| G{최종 판단}
    F -->|규칙과 RAG 적용| R[RAG 조언과 더 엄격한 판단 선택]
    R --> G
    G -->|ALLOW| H
    G -->|DENY / REVIEW| I
    H --> J[이벤트 로그 및 상태 갱신]
    I --> J
    J --> K{시뮬레이션 종료}
    K -->|No| B
    K -->|Yes| L[개인정보 이동 경로 분석]
```

### 실행 과정

1. 사용자가 시뮬레이션 환경과 개인정보 공유 정책을 설정합니다.
2. AI Agent가 업무 목표와 현재 상태를 기반으로 행동을 결정합니다.
3. Tool Calling을 통해 개인정보 조회, 이용 또는 전송을 요청합니다.
4. 백엔드는 기업과 고객 등록 여부, 송수신 관계, 송신 기업의 고객별 보유 항목을 확인합니다. 전제 조건을 충족하지 못한 요청은 모든 모드에서 차단합니다.
5. Policy Engine이 규칙을 평가합니다. RAG 적용 모드에서만 정책 조언을 추가로 받아 더 엄격한 판단을 채택합니다.
6. 정책 판단과 실제 실행 결과를 구분해 기록합니다. 실행된 가상 전송만 수신 기업의 보유 항목과 이동 그래프에 반영합니다.
7. AI Agent는 실행 결과를 전달받아 다음 행동을 결정합니다.
8. 시뮬레이션 종료 후 개인정보 이동 경로 및 위험 범위를 시각화합니다.

## AI 및 핵심 기술 활용

| Technology | Usage |
|---|---|
| Furiosa LLM API | 업무 행동 생성 및 정책 분석 |
| AI Agent | 상황에 따른 동적 행동 결정 |
| Prompt Engineering | 업무 목표 및 행동 범위 설정 |
| Tool Calling | 개인정보 조회 및 전송 요청 |
| Agent Harness | Agent 실행 및 시뮬레이션 상태 관리 |
| Embedding | 개인정보 정책 문서 벡터화 |
| RAG | 관련 정책 검색 및 위험 판단 근거 제공 |
| Policy Engine | 규칙 기반 권한 검증 및 실행 제어 |
| Graph | 개인정보 이동 경로 및 확산 범위 추적 |

## 시뮬레이션 모드

| Mode | Description |
|---|---|
| `AUDIT_ONLY` | 실행 전제 조건을 충족한 조회·이용·전송을 가상으로 실행하고 규칙 위반도 기록 |
| `RULE_ENFORCEMENT` | 규칙 판단이 `ALLOW`인 행동만 실행 |
| `RAG_ENFORCEMENT` | 규칙과 RAG가 모두 `ALLOW`인 행동만 실행 |

기본 시뮬레이터는 동일한 초기 상태와 요청 순서를 사용해 정책 집행 전후를 비교합니다. 예를 들어 **연쇄 확산**에서 감사 모드는 광고사 → 배송사 → 결제사로 이어지는 비인가 전송 2건을 기록합니다. 두 집행 모드는 광고사의 재공유를 차단하고, 배송사는 해당 항목을 보유하지 않아 후속 전송도 차단됩니다.

비교 방법과 지표 해석은 [백엔드 실행 안내](backend/README.md)를 참고하세요.

## 테스트 시나리오

| Scenario | Description |
|---|---|
| Normal Transaction | 정상적인 주문, 결제 및 배송 |
| Unauthorized Marketing | 마케팅 미동의 정보의 공유 |
| Excessive Data Transfer | 업무 목적에 불필요한 개인정보 제공 |
| Purpose Violation | 최초 수집 목적을 벗어난 개인정보 활용 |
| Unauthorized Resharing | 승인되지 않은 제3자 재공유 |
| External AI Transfer | 외부 AI 서비스로의 개인정보 반출 |
| Cascading Exposure | 여러 기업으로 이어지는 연쇄적인 개인정보 확산 |

## 기술 스택

| Category | Technology |
|---|---|
| Frontend | React, TypeScript, React Flow, Recharts |
| Backend | Python, FastAPI, Pydantic |
| AI Agent | Furiosa LLM API, OpenAI SDK |
| RAG | Embedding API, FAISS / NumPy |
| Data Management | JSON |
| Collaboration | GitHub, Notion |

## 프로젝트 디렉터리 구조

```text
Furiosa-project/
├── frontend/       # 사용자 인터페이스 및 시각화
├── backend/        # API 및 시뮬레이션 엔진
├── agent/          # AI Agent 및 Tool Calling
├── rag/            # 정책 검색 및 위험 분석
├── policies/       # 개인정보 공유 정책 문서
├── shared/         # 공통 데이터 스키마
├── tests/          # 테스트 시나리오 및 평가
├── AGENTS.md       # 공통 개발 지침
└── README.md
```

## 역할 분담

| Role | Responsibility |
|---|---|
| Frontend | UI/UX, 개인정보 이동 그래프, 결과 시각화 |
| AI Agent | 단일 Agent 설계, 행동 결정, Tool Calling |
| Backend & API | 시뮬레이션 엔진, 상태 관리, 권한 검증, API |
| RAG | 정책 문서 검색, 위험 판단 및 AI 성능 평가 |

## 성능 평가

- 개인정보 이동 경로 추적 정확도
- 개인정보 정책 판단 정확도
- 비인가 전송 성공률
- 개인정보 확산 범위
- 정상 업무 완료율
- LLM 추론 지연시간
- RAG 적용 전후 토큰 사용량 및 응답시간

## Git Convention

### Branch Convention

| Branch | Description |
|---|---|
| `main` | 최종 버전 |
| `develop` | 기능 통합 및 테스트 |
| `feat/frontend` | 프론트엔드 개발 |
| `feat/agent` | AI Agent 개발 |
| `feat/backend` | 백엔드 및 API 개발 |
| `feat/rag` | RAG 개발 |
| `fix/{issue}` | 버그 수정 |

- 각 담당자는 자신의 브랜치에서 개발합니다.
- 기능 구현 완료 후 Pull Request를 통해 `develop`에 병합합니다.
- 통합 테스트 완료 후 `main`에 병합합니다.
- `main`과 `develop`에 직접 Push하지 않습니다.

### Commit Convention

커밋 메시지는 다음 형식을 따릅니다.

```text
<type>(<scope>): <description>
```

#### Commit Type

| Type | Description |
|---|---|
| `feat` | 새로운 기능 추가 |
| `fix` | 버그 수정 |
| `docs` | 문서 수정 |
| `style` | 코드 형식 및 UI 스타일 수정 |
| `refactor` | 기능 변경 없는 코드 구조 개선 |
| `test` | 테스트 코드 추가 및 수정 |
| `chore` | 개발 환경, 라이브러리 및 기타 설정 변경 |
| `perf` | 성능 개선 |
| `ci` | CI/CD 설정 변경 |

#### Commit Scope

| Scope | Description |
|---|---|
| `frontend` | UI 및 데이터 시각화 |
| `backend` | 시뮬레이션 엔진 및 상태 관리 |
| `api` | REST API |
| `agent` | AI Agent 및 Tool Calling |
| `rag` | 정책 검색 및 위험 판단 |
| `policy` | 개인정보 공유 정책 |
| `shared` | 공통 데이터 구조 및 인터페이스 |
| `test` | 공통 테스트 시나리오 |

#### Commit Examples

```text
feat(frontend): 개인정보 이동 그래프 구현
feat(agent): Tool Calling 기반 행동 생성 구현
feat(backend): 시뮬레이션 상태 관리 구현
feat(api): 시뮬레이션 실행 API 추가
feat(rag): 정책 문서 Embedding 및 검색 구현

fix(backend): 차단된 데이터의 보유 상태 갱신 오류 수정
refactor(agent): Agent 프롬프트 관리 구조 개선
perf(rag): 정책 검색 지연시간 개선
test(backend): 비인가 전송 테스트 추가
docs(shared): 공통 데이터 스키마 명세 수정
chore(backend): Python 의존성 설정
```

### Pull Request Convention

PR 제목은 커밋 메시지와 동일한 형식을 사용합니다.

```text
feat(agent): AI Agent 행동 결정 기능 구현
```

PR 작성 시 다음 내용을 포함합니다.

- 구현 내용
- 변경된 파일 및 모듈
- 테스트 결과
- 다른 모듈 및 API에 미치는 영향
- 미완성 기능 및 추가 작업

### Collaboration Rules

- 하나의 커밋에는 하나의 논리적인 변경사항만 포함합니다.
- 커밋 전 변경사항 및 테스트 결과를 확인합니다.
- 다른 담당자의 모듈을 임의로 수정하지 않습니다.
- `shared/`의 공통 데이터 구조 및 API 명세 변경은 팀원과 합의한 후 진행합니다.
- API Key, `.env` 파일 및 개인정보를 커밋하지 않습니다.
- Pull Request는 최소 한 명의 팀원 검토 후 병합합니다.
- 병합 전 최신 `develop` 브랜치와의 충돌 여부를 확인합니다.
- AI가 생성한 코드도 작성자가 직접 검토하고 테스트한 후 커밋합니다.

FuriosaAI GPU·NPU 기반 LLM Agent 및 RAG 실습 팀 프로젝트
