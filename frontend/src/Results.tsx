import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import policy from '../../policies/privacy_policy.json';
import { FlowMap } from './FlowMap';
import { formatData, modeNames, modes, riskMetrics, type Mode, type Run, type Source } from './data';

export const modeDescriptions: Record<Mode, string> = {
  AUDIT_ONLY: '감사 기록을 확인하는 모드입니다. 현재 팀 목 엔진은 이 모드에도 규칙 차단을 적용합니다.',
  RULE_ENFORCEMENT: '고객 동의, 업무 목적, 허용 항목을 규칙과 대조합니다.',
  RAG_ENFORCEMENT: '규칙 판단과 검색한 정책 근거를 함께 보고 더 엄격한 판단을 적용합니다.',
};

const decisions: Record<string, string> = { ALLOW: '허용', DENY: '거부', REVIEW: '검토 필요' };
const actions: Record<string, string> = { ACCESS: '조회', USE: '이용', TRANSFER: '전송' };
const purposes: Record<string, string> = {
  ORDER_PROCESSING: '주문 처리', PAYMENT: '결제 처리', DELIVERY: '배송',
  MARKETING: '내부 마케팅', AD_TARGETING: '외부 광고',
};
const policyNames = new Map(policy.policies.map(item => [item.policy_id, item.title]));

function PolicyIds({ ids }: { ids: string[] }) {
  return <div className="policy-ids">{ids.map(id => (
    <span key={id}>{id}{policyNames.has(id) && ` · ${policyNames.get(id)}`}</span>
  ))}</div>;
}

function PolicyComparison({ runs, source }: { runs: Run[]; source: Source }) {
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
          {source === 'mock' && ' 현재 목 엔진은 감사 모드에도 규칙 차단을 적용합니다.'}</p>
      </div>
      <div className="comparison-grid">
        <div className="bar-chart" aria-hidden="true">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 4, left: -22 }}>
              <CartesianGrid vertical={false} stroke="#e7ebf3" />
              <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#4e5870' }} />
              <YAxis allowDecimals={false} axisLine={false} tickLine={false} />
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

function EventInspector({ run, step, onSelect, source }: {
  run: Run; step: number | undefined; onSelect: (step: number) => void; source: Source;
}) {
  const entities = new Map(run.state.entities.map(entity => [entity.entity_id, entity.name]));
  const name = (id: string) => entities.get(id) ?? id;
  const event = run.events.find(item => item.step === step);
  return (
    <section className="panel events" id="events" aria-labelledby="logs-title">
      <div className="panel-heading">
        <h2 id="logs-title">실행 로그</h2>
        <p className="muted">{run.events.length}개 이벤트 · 정책 버전 {run.state.policy_version}</p>
      </div>
      <div className="timeline" aria-label="실행 단계">
        {run.events.map(item => {
          const { action } = item;
          const blocked = item.execution_result === 'BLOCKED';
          const route = action.action_type === 'TRANSFER'
            ? `${name(action.source_entity_id)} → ${name(action.recipient_entity_id)}`
            : name(action.source_entity_id);
          return (
            <button type="button" key={item.step} aria-pressed={item.step === step}
              onClick={() => onSelect(item.step)}>
              <span className="step-number">{item.step}</span>
              <span><strong>{actions[action.action_type] ?? action.action_type}</strong><small>{route}</small></span>
              <span className={blocked ? 'badge blocked' : 'badge'}>{blocked ? '차단' : '실행'}</span>
            </button>
          );
        })}
        {!run.events.length && <p className="muted">기록된 이벤트가 없습니다.</p>}
      </div>
      {event && <div className="inspector" aria-live="polite">
        <h3>{event.step}단계 · {decisions[event.policy_decision]}</h3>
        <p className="event-meta">{purposes[event.action.purpose] ?? event.action.purpose} · {event.action.customer_id}</p>
        <p className="data-line"><strong>요청 항목</strong> {formatData(event.action.data_types)}</p>
        <div className="evidence">
          <div><strong>규칙 엔진 · {decisions[event.rule_decision]}</strong>
            <p>{event.rule_reason}</p><PolicyIds ids={event.rule_policy_ids} /></div>
          <div><strong>{source === 'mock' ? 'RAG 근거 (목 데이터)' : 'RAG 근거'}
            {event.policy_advice && ` · ${decisions[event.policy_advice.decision]}`}</strong>
            <p>{event.policy_advice?.reason ?? '이 단계에는 RAG 판단이 없습니다.'}</p>
            {event.policy_advice && <PolicyIds ids={event.policy_advice.policy_ids} />}</div>
        </div>
      </div>}
    </section>
  );
}

export function Results({ runs, run, mode, setMode, source }: {
  runs: Run[]; run: Run; mode: Mode; setMode: (mode: Mode) => void; source: Source;
}) {
  const [selection, select] = useState<{ mode: Mode; step: number }>();
  const [showBlocked, setShowBlocked] = useState(true);
  const step = selection?.mode === mode ? selection.step
    : (run.events.find(event => event.execution_result === 'BLOCKED') ?? run.events[0])?.step;
  const onSelect = (step: number) => select({ mode, step });
  const metrics = riskMetrics(run);

  return <>
    <section id="results" className="results-controls" aria-label="표시할 정책 모드">
      <div className="mode-picker" role="group" aria-label="정책 모드">
        {modes.map(item => <button type="button" key={item} aria-pressed={item === mode}
          onClick={() => setMode(item)}>{modeNames[item]}</button>)}
      </div>
      <p className="mode-description">{mode === 'AUDIT_ONLY' && source === 'api'
        ? '감사 기록과 이 모드에서 실제로 처리된 결과를 표시합니다.' : modeDescriptions[mode]}</p>
    </section>
    <dl className="metrics">
      <div><dt>완료 전송</dt><dd>{metrics.transfers}<span>건</span></dd></div>
      <div className="metric-blocked"><dt>차단 전송</dt><dd>{metrics.blockedTransfers}<span>건</span></dd></div>
      <div><dt>수신 기업</dt><dd>{metrics.recipients}<span>곳</span></dd></div>
      <div><dt>비인가 전송 성공</dt><dd>{metrics.unauthorized}<span>건</span></dd></div>
    </dl>
    <div className="overview">
      <section className="panel graph-panel" aria-labelledby="flow-title">
        <div className="panel-heading graph-heading">
          <div><h2 id="flow-title">개인정보 이동 경로</h2>
            <p className="muted">화살표를 선택하면 해당 단계의 판단 근거가 열립니다.</p></div>
          <label className="switch"><input type="checkbox" checked={showBlocked}
            onChange={event => setShowBlocked(event.target.checked)} />차단 경로 표시</label>
        </div>
        <FlowMap run={run} step={step} onSelect={onSelect} showBlocked={showBlocked} />
      </section>
      <EventInspector run={run} step={step} onSelect={onSelect} source={source} />
    </div>
    <PolicyComparison runs={runs} source={source} />
  </>;
}
