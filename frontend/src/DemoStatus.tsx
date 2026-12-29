import { formatDuration, modeNames, modes, type Progress, type Source } from './data';

const statusNames = { waiting: '대기', running: '실행 중', completed: '완료', failed: '실패' };

export function RunProgress({ progress, elapsedMs, running, source }: {
  progress: Progress; elapsedMs: number | null; running: boolean; source: Source;
}) {
  return <section className="panel progress-panel" aria-label="정책 모드별 실행 상태">
    <div className="progress-heading">
      <h2>정책 모드별 실행 상태</h2>
      <span className="elapsed">{elapsedMs === null ? '비교 실행 대기'
        : `${running ? '전체 비교 경과' : '전체 비교 시간'} ${formatDuration(elapsedMs)}`}</span>
    </div>
    <ul className="progress-modes">
      {modes.map(mode => {
        const entry = progress[mode];
        const status = entry?.status ?? 'waiting';
        return <li key={mode}>
          <div role="status">
            <strong>{modeNames[mode]}</strong>
            <span className={`progress-state ${status}`}>{statusNames[status]}</span>
            {entry?.status === 'completed' && entry.apiMs !== null && <span className="elapsed">{formatDuration(entry.apiMs)}</span>}
          </div>
          {entry?.status === 'failed' && <p className="progress-error" role="alert">{entry.message}</p>}
        </li>;
      })}
    </ul>
    <p className="muted">{source === 'api'
      ? 'API 시간은 브라우저에서 측정한 생성·실행·결과 수신 시간입니다. 네트워크와 서버 처리 시간이 함께 포함됩니다.'
      : '고정 목 데이터를 불러오는 데 걸린 시간입니다.'}</p>
  </section>;
}

export function ExecutionEnvironment({ source }: { source: Source }) {
  return <details className="execution-environment panel">
    <summary><strong>{source === 'mock' ? '목 데이터 · 고정 결과 재생' : '백엔드 API · REST 응답'}</strong>
      <span>Tool Calling · Thinking 비활성화 · Embedding · RAG 설계</span></summary>
    <div className="environment-body">
      <p className="muted">{source === 'mock'
        ? '현재는 고정 결과를 재생합니다. 아래 모델과 구성은 프로젝트의 연동 설계 기준입니다.'
        : '현재 서버의 실행 방식과 모델은 REST 응답에 포함되지 않습니다. 아래 모델과 구성은 프로젝트의 연동 설계 기준입니다.'}</p>
      <dl>
        <div><dt>Agent · 실행 안내 기준</dt><dd><code>furiosa-ai/EXAONE-4.5-33B-FP8</code><small>단계당 행동 하나 제안 · Tool Calling 기본 · Thinking 비활성화</small></dd></div>
        <div><dt>RAG · 기본 설정</dt><dd><code>furiosa-ai/Qwen3-Embedding-8B</code><small>질의·정책 벡터화 · Cosine Similarity 검색</small>
          <code>furiosa-ai/Qwen3-30B-A3B-FP8</code><small>정책 판단과 근거 반환 · Thinking 비활성화</small></dd></div>
      </dl>
    </div>
  </details>;
}
