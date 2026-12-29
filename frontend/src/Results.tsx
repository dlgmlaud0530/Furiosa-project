import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { FlowMap } from './FlowMap';
import { formatDuration, isCascade, modeNames, modes, riskMetrics, type Mode, type Progress, type Run, type Source } from './data';
import { ActionTrace, actions, eventResult, eventRoute, eventTone, PolicyTrace } from './Trace';

export type ResultStage = 'agent' | 'policy' | 'results';

const modeDescriptions: Record<Mode, string> = {
  AUDIT_ONLY: '위반을 기록합니다. 실행 조건을 충족한 요청은 규정을 위반해도 시뮬레이션에서 실행될 수 있습니다.',
  RULE_ENFORCEMENT: '고객 동의, 업무 목적, 허용 항목을 규칙과 대조해 위반 요청을 차단합니다.',
  RAG_ENFORCEMENT: '규칙과 RAG 판단이 모두 허용한 요청을 실행합니다.',
};

function PolicyComparison({ progress, elapsedMs, source }: { progress: Progress; elapsedMs: number; source: Source }) {
  const rows = modes.flatMap(mode => {
    const entry = progress[mode];
    if (entry?.status !== 'completed') return [];
    const { run, apiMs } = entry;
    const metrics = riskMetrics(run);
    return [{
      mode, apiMs, name: modeNames[mode], ...metrics,
      normal: metrics.transfers - metrics.unauthorized,
      ragCalls: run.events.filter(event => event.policy_advice !== null).length,
      totalSteps: run.state.total_steps,
    }];
  });
  return (
    <section className="panel comparison" id="comparison" aria-labelledby="comparison-title">
      <div className="panel-heading graph-heading">
        <div>
          <h2 id="comparison-title">정책 모드 비교</h2>
          <p className="muted">{source === 'api'
            ? 'API 응답 시간은 생성·실행·결과 수신에 걸린 시간으로, 네트워크와 서버 처리를 포함합니다.'
            : '목 데이터는 고정 결과를 재생합니다.'}</p>
        </div>
        <strong className="elapsed">전체 비교 {formatDuration(elapsedMs)}</strong>
      </div>
      <div className="comparison-grid">
        <div className="bar-chart" aria-hidden="true">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 4, left: -22 }}>
              <CartesianGrid vertical={false} stroke="#e7ebf3" />
              <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#4e5870' }} />
              <YAxis allowDecimals={false} axisLine={false} tickLine={false} />
              <Legend />
              <Tooltip cursor={{ fill: '#f3f5fb' }} />
              <Bar dataKey="normal" name="정상 전송" fill="#3859de" />
              <Bar dataKey="unauthorized" name="규정 위반" fill="#a05a09" />
              <Bar dataKey="blockedTransfers" name="차단 요청" fill="#a62c45" />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="table-scroll" tabIndex={0} aria-label="정책 모드별 위험 지표">
          <table>
            <thead><tr><th>정책 모드</th><th>완료</th><th>차단</th><th>수신 기업</th><th>규정 위반 전송</th><th>RAG 검토 단계 수</th>{source === 'api' && <th>API 응답 시간</th>}</tr></thead>
            <tbody>{modes.map(mode => {
              const row = rows.find(item => item.mode === mode);
              return <tr key={mode}><th scope="row">{modeNames[mode]}</th>
                {row ? <>
                  <td>{row.transfers}건</td><td>{row.blockedTransfers}건</td><td>{row.recipients}곳</td>
                  <td>{row.unauthorized}건</td><td>{row.ragCalls}/{row.totalSteps}</td>
                  {row.apiMs !== null && <td>{formatDuration(row.apiMs)}</td>}
                </> : <td colSpan={source === 'api' ? 6 : 5}>실행 실패</td>}
              </tr>;
            })}</tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

function CascadeComparison({ runs, mode, setMode }: { runs: Run[]; mode: Mode; setMode: (mode: Mode) => void }) {
  const audit = runs.find(item => item.state.mode === 'AUDIT_ONLY');
  const rules = runs.find(item => item.state.mode === 'RULE_ENFORCEMENT');
  if (!audit || !rules) return null;
  return <section className="panel cascade-comparison" aria-labelledby="cascade-title">
    <div>
      <h2 id="cascade-title">연쇄 확산 · {modeNames.AUDIT_ONLY}와 {modeNames.RULE_ENFORCEMENT}</h2>
      <p className="muted">모드를 선택하면 아래 경로가 바뀝니다.</p>
    </div>
    {([['AUDIT_ONLY', audit], ['RULE_ENFORCEMENT', rules]] as const).map(([itemMode, item]) => {
      const metrics = riskMetrics(item);
      return <button type="button" aria-pressed={itemMode === mode} key={itemMode} onClick={() => setMode(itemMode)}>
        <strong>{modeNames[itemMode]}</strong>
        <span><b className="violation">{metrics.unauthorized}건</b> 규정 위반 전송</span>
        <span><b className="blocked">{metrics.blockedTransfers}건</b> 차단 요청</span>
      </button>;
    })}
  </section>;
}

export function Results({ runs, run, mode, setMode, source, stage, setStage, progress, elapsedMs }: {
  runs: Run[]; run: Run; mode: Mode; setMode: (mode: Mode) => void; source: Source;
  stage: ResultStage; setStage: (stage: ResultStage) => void; progress: Progress; elapsedMs: number;
}) {
  const [steps, setSteps] = useState<Partial<Record<Mode, number>>>({});
  const [showBlocked, setShowBlocked] = useState(true);
  const event = run.events.find(item => item.step === steps[mode]) ?? run.events[0];
  const select = (step: number) => setSteps(previous => ({ ...previous, [mode]: step }));
  const metrics = riskMetrics(run);

  return <>
    <section className="results-controls" aria-label="표시할 정책 모드">
      <div className="mode-picker" role="group" aria-label="정책 모드">
        {modes.map(item => <button type="button" key={item} aria-pressed={item === mode}
          disabled={progress[item]?.status !== 'completed'} title={progress[item]?.status === 'failed' ? '실행 실패' : undefined}
          onClick={() => setMode(item)}>{modeNames[item]}</button>)}
      </div>
      <p className="mode-description">{modeDescriptions[mode]}</p>
    </section>
    {stage === 'results' ? <>
      {isCascade(run.state.scenario_id) && <CascadeComparison runs={runs} mode={mode} setMode={setMode} />}
      <dl className="metrics">
        <div><dt>정상 전송</dt><dd>{metrics.transfers - metrics.unauthorized}<span>건</span></dd></div>
        <div className="metric-blocked"><dt>차단 요청</dt><dd>{metrics.blockedTransfers}<span>건</span></dd></div>
        <div><dt>수신 기업</dt><dd>{metrics.recipients}<span>곳</span></dd></div>
        <div className="metric-violation"><dt>규정 위반 전송</dt><dd>{metrics.unauthorized}<span>건</span></dd></div>
      </dl>
      <section className="panel graph-panel" aria-labelledby="flow-title">
        <div className="panel-heading graph-heading">
          <div><h2 id="flow-title">개인정보 이동 경로</h2>
            <p className="muted">화살표를 선택하면 해당 단계의 규칙·RAG 판단 화면으로 이동합니다.</p></div>
          <label className="switch"><input type="checkbox" checked={showBlocked}
            onChange={event => setShowBlocked(event.target.checked)} />차단 요청 표시</label>
        </div>
        <FlowMap run={run} step={event?.step} onSelect={step => { select(step); setStage('policy'); }}
          showBlocked={showBlocked} />
      </section>
      <PolicyComparison progress={progress} elapsedMs={elapsedMs} source={source} />
    </> : <div className="trace-layout">
      <section className="panel events" aria-labelledby="logs-title">
        <div className="panel-heading">
          <h2 id="logs-title">실행 단계</h2>
          <p className="muted">단계를 골라 해당 행동을 살펴보세요.</p>
        </div>
        <div className="timeline" aria-label="실행 단계">
          {run.events.map(item => (
            <button type="button" key={item.step} aria-pressed={item.step === event?.step}
              onClick={() => select(item.step)}>
              <span className="step-number">{item.step}</span>
              <span><strong>{actions[item.action.action_type] ?? item.action.action_type}</strong>
                <small>{eventRoute(run, item)}</small></span>
              <span className={`badge ${eventTone(item)}`}>{eventResult(item)}</span>
            </button>
          ))}
          {!run.events.length && <p className="muted">기록된 이벤트가 없습니다.</p>}
        </div>
      </section>
      <div className="trace-content" aria-live="polite">
        {event && (stage === 'agent'
          ? <ActionTrace run={run} event={event} simulated={source === 'mock'} />
          : <PolicyTrace run={run} event={event} simulated={source === 'mock'} />)}
      </div>
    </div>}
  </>;
}
