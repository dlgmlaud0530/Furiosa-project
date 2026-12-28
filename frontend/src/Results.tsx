import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { FlowMap } from './FlowMap';
import { modeNames, modes, riskMetrics, type Mode, type Run, type Source } from './data';
import { ActionTrace, actions, eventResult, eventRoute, PolicyTrace } from './Trace';

export type ResultStage = 'agent' | 'policy' | 'results';

const modeDescriptions: Record<Mode, string> = {
  AUDIT_ONLY: '실행 전제 조건을 만족하면 정책상 거부된 행동도 가상으로 실행할 수 있습니다.',
  RULE_ENFORCEMENT: '고객 동의, 업무 목적, 허용 항목을 규칙과 대조합니다.',
  RAG_ENFORCEMENT: '규칙과 RAG가 모두 허용한 행동을 실행합니다.',
};

function PolicyComparison({ runs }: { runs: Run[] }) {
  const rows = runs.map((run, index) => ({
    name: modeNames[modes[index]], ...riskMetrics(run),
    ragCalls: run.events.filter(event => event.policy_advice !== null).length,
  }));
  const sameTransfers = rows.every(row => row.transfers === rows[0].transfers && row.blockedTransfers === rows[0].blockedTransfers);
  return (
    <section className="panel comparison" id="comparison" aria-labelledby="comparison-title">
      <div className="panel-heading">
        <h2 id="comparison-title">정책 모드 비교</h2>
        <p className="muted">{sameTransfers
          ? '세 모드의 완료·차단 건수가 같습니다. 아래 표에서 RAG 판단이 포함된 단계 수를 확인할 수 있습니다.'
          : '같은 시나리오의 전송 결과를 정책 모드별로 비교합니다.'}
</p>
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
              <Bar dataKey="transfers" name="완료 전송" fill="#3859de" radius={[4, 4, 0, 0]} />
              <Bar dataKey="blockedTransfers" name="차단 전송" fill="#cb4259" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="table-scroll" tabIndex={0} aria-label="정책 모드별 위험 지표">
          <table>
            <thead><tr><th>정책 모드</th><th>완료</th><th>차단</th><th>수신 기업</th><th>비인가 전송 성공</th><th>RAG 판단</th></tr></thead>
            <tbody>{rows.map(row => <tr key={row.name}>
              <th scope="row">{row.name}</th><td>{row.transfers}건</td><td>{row.blockedTransfers}건</td>
              <td>{row.recipients}곳</td><td>{row.unauthorized}건</td><td>{row.ragCalls}단계</td>
            </tr>)}</tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

export function Results({ runs, run, mode, setMode, source, stage, setStage }: {
  runs: Run[]; run: Run; mode: Mode; setMode: (mode: Mode) => void; source: Source;
  stage: ResultStage; setStage: (stage: ResultStage) => void;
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
          onClick={() => setMode(item)}>{modeNames[item]}</button>)}
      </div>
      <p className="mode-description">{modeDescriptions[mode]}</p>
    </section>
    {stage === 'results' ? <>
      <dl className="metrics">
        <div><dt>완료 전송</dt><dd>{metrics.transfers}<span>건</span></dd></div>
        <div className="metric-blocked"><dt>차단 전송</dt><dd>{metrics.blockedTransfers}<span>건</span></dd></div>
        <div><dt>수신 기업</dt><dd>{metrics.recipients}<span>곳</span></dd></div>
        <div><dt>비인가 전송 성공</dt><dd>{metrics.unauthorized}<span>건</span></dd></div>
      </dl>
      <section className="panel graph-panel" aria-labelledby="flow-title">
        <div className="panel-heading graph-heading">
          <div><h2 id="flow-title">개인정보 이동 경로</h2>
            <p className="muted">화살표를 선택하면 해당 단계의 정책 판단 화면으로 이동합니다.</p></div>
          <label className="switch"><input type="checkbox" checked={showBlocked}
            onChange={event => setShowBlocked(event.target.checked)} />차단 경로 표시</label>
        </div>
        <FlowMap run={run} step={event?.step} onSelect={step => { select(step); setStage('policy'); }}
          showBlocked={showBlocked} />
      </section>
      <PolicyComparison runs={runs} />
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
              <span className={item.policy_decision === 'ALLOW' ? 'badge' : 'badge blocked'}>{eventResult(item)}</span>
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
