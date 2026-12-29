import fixture from '../../tests/fixtures/frontend.json';
import snapshots from './mock-results.json';

export const modes = ['AUDIT_ONLY', 'RULE_ENFORCEMENT', 'RAG_ENFORCEMENT'] as const;
export type Mode = (typeof modes)[number];
export type Source = 'mock' | 'api';
export const modeNames: Record<Mode, string> = {
  AUDIT_ONLY: '위반 탐지 모드',
  RULE_ENFORCEMENT: '규칙 기반 차단',
  RAG_ENFORCEMENT: '규칙 + RAG 기반 차단',
};

export type Scenario = (typeof fixture.scenarios)[number];
type ExampleEvent = (typeof fixture.events)[number];
export type Event = Omit<ExampleEvent, 'policy_advice'> & { policy_advice: ExampleEvent['policy_advice'] | null };
export type Run = {
  initialState: typeof fixture.initial_state;
  state: typeof fixture.final_state;
  events: Event[];
  analytics: typeof fixture.analytics;
};

const mock: Record<string, Record<Mode, Run>> = snapshots;
const api = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api/v1';

const requestTimeoutMs = 20_000;
const simulationTimeoutMs = 180_000;

export const isCascade = (scenarioId: string) => scenarioId === 'CASCADING_EXPOSURE';

export function formatDuration(ms: number) {
  if (ms > 0 && ms < 10) return '0.01초 미만';
  return new Intl.NumberFormat('ko-KR', {
    maximumFractionDigits: ms < 1000 ? 2 : 1,
  }).format(ms / 1000) + '초';
}

async function request<T>(path: string, options?: RequestInit, timeoutMs = requestTimeoutMs): Promise<T> {
  const signal = AbortSignal.timeout(timeoutMs);
  try {
    const response = await fetch(api + path, { ...options, signal });
    if (!response.ok) {
      const error = await response.json().catch(() => null);
      signal.throwIfAborted();
      const detail = typeof error?.detail === 'string' ? error.detail : response.statusText;
      throw new Error(`API ${response.status} · ${detail}`);
    }
    return await response.json() as T;
  } catch (cause) {
    if (signal.aborted) {
      throw new Error(`API 응답 시간 초과 (${formatDuration(timeoutMs)}).`);
    }
    if (cause instanceof TypeError) {
      throw new Error('API 연결에 실패했습니다. 서버와 API 주소를 확인해 주세요.');
    }
    throw cause;
  }
}

export async function loadScenarios(source: Source) {
  return source === 'mock' ? fixture.scenarios : request<Scenario[]>('/scenarios');
}

async function runSimulation(source: Source, scenarioId: string, mode: Mode): Promise<Run> {
  if (source === 'mock') {
    const run = mock[scenarioId]?.[mode];
    if (!run) throw new Error('이 시나리오의 데모 데이터가 없습니다.');
    return run;
  }

  const initialState = await request<Run['state']>('/simulations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario_id: scenarioId, mode }),
  });
  const path = `/simulations/${initialState.simulation_id}`;
  const state = await request<Run['state']>(path + '/run', { method: 'POST' }, simulationTimeoutMs);
  const [events, analytics] = await Promise.allSettled([
    request<Run['events']>(path + '/events'),
    request<Run['analytics']>(path + '/analytics'),
  ]);
  if (events.status === 'rejected') throw events.reason;
  if (analytics.status === 'rejected') throw analytics.reason;
  return { initialState, state, events: events.value, analytics: analytics.value };
}

export type ModeProgress =
  | { status: 'running' }
  | { status: 'completed'; run: Run; apiMs: number | null }
  | { status: 'failed'; message: string };

export type Progress = Partial<Record<Mode, ModeProgress>>;

export async function runComparison(source: Source, scenarioId: string, update: (mode: Mode, entry: ModeProgress) => void) {
  const successful = await Promise.all(modes.map(async mode => {
    update(mode, { status: 'running' });
    const startedAt = performance.now();
    try {
      const run = await runSimulation(source, scenarioId, mode);
      update(mode, { status: 'completed', run, apiMs: source === 'api' ? performance.now() - startedAt : null });
      return mode;
    } catch (cause) {
      update(mode, { status: 'failed', message: cause instanceof Error ? cause.message : '실행 중 오류가 발생했습니다.' });
      return null;
    }
  }));
  return successful.filter(mode => mode !== null);
}

export function riskMetrics(run: Run) {
  return {
    transfers: run.analytics.edges.length,
    blockedTransfers: run.events.filter(event =>
      event.action.action_type === 'TRANSFER' && event.execution_result === 'BLOCKED',
    ).length,
    recipients: new Set(run.analytics.edges.map(edge => edge.recipient_entity_id)).size,
    unauthorized: run.analytics.unauthorized_transfer_count,
  };
}

const dataNames: Record<string, string> = {
  NAME: '이름', PHONE: '전화번호', ADDRESS: '배송 주소', ORDER_ID: '주문 ID',
  PRODUCT_INFO: '상품 정보', AMOUNT: '결제 금액', PAYMENT_TOKEN: '가상 결제 토큰',
  PURCHASE_HISTORY: '구매 이력', ALIAS: '가명 고객 ID',
};

export const formatData = (items: string[]) => items.map(item => dataNames[item] ?? item).join(', ');

export const formatEntityName = (name: string) => name.replace(/^가상 (쇼핑몰|배송사|결제사|광고사)$/u, '$1');
