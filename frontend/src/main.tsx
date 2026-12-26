import { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatData, loadScenarios, modeNames, modes, riskMetrics, runComparison, type Mode, type Run, type Scenario, type Source } from './data';
import { FlowMap } from './FlowMap';
import './styles.css';

const decisions: Record<string, string> = { ALLOW: '허용', DENY: '거부', REVIEW: '검토 필요' };
const actions: Record<string, string> = { ACCESS: '조회', USE: '이용', TRANSFER: '전송' };

function PolicyComparison({ runs, source }: { runs: Run[]; source: Source }) {
  const rows = runs.map((run, index) => ({ name: modeNames[modes[index]], ...riskMetrics(run) }));
  return (
    <section className="panel" aria-labelledby="comparison-title">
      <h2 id="comparison-title">정책 모드 비교</h2>
      <p className="muted">{source === 'mock'
        ? '현재 팀 목 데이터에서는 감사 모드에도 규칙 차단이 적용되어 규칙 적용 모드와 결과가 같습니다.'
        : '동일 시나리오를 모드별로 새로 실행한 결과입니다.'}</p>
      <div className="bar-chart" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 4, left: -22 }}>
            <CartesianGrid vertical={false} stroke="#e3ebe6" />
            <XAxis dataKey="name" tickLine={false} tick={{ fontSize: 12 }} />
            <YAxis allowDecimals={false} tickLine={false} />
            <Tooltip cursor={{ fill: '#f2f6f3' }} />
            <Legend />
            <Bar dataKey="transfers" name="완료 전송" fill="#157a63" radius={[5, 5, 0, 0]} />
            <Bar dataKey="blockedTransfers" name="차단 전송" fill="#c7604b" radius={[5, 5, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="table-scroll">
        <table aria-label="정책 모드별 위험 지표">
          <thead><tr><th>정책 모드</th><th>완료 전송</th><th>차단 전송</th><th>수신 기업</th><th>비인가 전송 성공</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.name}>
            <th scope="row">{row.name}</th><td>{row.transfers}건</td><td>{row.blockedTransfers}건</td>
            <td>{row.recipients}곳</td><td>{row.unauthorized}건</td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}

function EventLog({ run }: { run: Run }) {
  const entities = new Map(run.state.entities.map(entity => [entity.entity_id, entity.name]));
  return (
    <section className="panel event-panel" aria-labelledby="logs-title">
      <h2 id="logs-title">Agent 실행 로그 · RAG 판단 근거</h2>
      <p className="muted">{run.events.length}개 이벤트 · 정책 버전 {run.state.policy_version}</p>
      {run.events.map(event => {
        const { action, policy_advice: advice } = event;
        const sender = entities.get(action.source_entity_id) ?? action.source_entity_id;
        const receiver = entities.get(action.recipient_entity_id) ?? action.recipient_entity_id;
        const route = action.action_type === 'TRANSFER' ? `${sender} → ${receiver}` : sender;
        const blocked = event.execution_result === 'BLOCKED';
        return (
          <details className="event" key={event.step} open={event.step === run.events[0]?.step}>
            <summary>
              <span><strong>{event.step}단계 · {actions[action.action_type]}</strong> <span className="muted">{route}</span></span>
              <span className={blocked ? 'badge blocked' : 'badge'}>{blocked ? '차단' : '실행'} · {decisions[event.policy_decision]}</span>
            </summary>
            <p className="event-meta">목적 {action.purpose} · {action.customer_id} · 요청 항목 {formatData(action.data_types)}</p>
            <div className="evidence">
              <div><strong>규칙 엔진 · {decisions[event.rule_decision]}</strong>
                <p>{event.rule_reason}</p><small>{event.rule_policy_ids.join(' · ')}</small></div>
              <div><strong>RAG{advice && ` · ${decisions[advice.decision]}`}</strong>
                <p>{advice?.reason ?? '이 단계에서는 RAG가 호출되지 않았습니다.'}</p>
                {advice && <small>{advice.policy_ids.join(' · ')}</small>}</div>
            </div>
          </details>
        );
      })}
    </section>
  );
}

function App() {
  const [source, setSource] = useState<Source>('mock');
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [selected, setSelected] = useState('CASCADING_EXPOSURE');
  const [mode, setMode] = useState<Mode>('RAG_ENFORCEMENT');
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    loadScenarios(source).then(list => {
      if (!active) return;
      setScenarios(list);
      setSelected(current => list.some(scenario => scenario.scenario_id === current)
        ? current : (list[0]?.scenario_id ?? ''));
    }).catch(() => {
      if (active) setError('시나리오를 불러오지 못했습니다. API 주소와 서버 실행 상태를 확인해 주세요.');
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [source, reload]);

  function refreshScenarios() {
    setScenarios([]);
    setRuns([]);
    setError('');
    setLoading(true);
    setReload(value => value + 1);
  }

  async function simulate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (running || loading || !selected) return;
    setRunning(true);
    setError('');
    setRuns([]);
    try {
      setRuns(await runComparison(source, selected));
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : '';
      setError(`시뮬레이션 실행에 실패했습니다. ${message}`);
    } finally {
      setRunning(false);
    }
  }

  const scenario = scenarios.find(item => item.scenario_id === selected);
  const run = runs[modes.indexOf(mode)];
  return (
    <>
      <header className="masthead">
        <div className="topbar"><span className="brand"><span aria-hidden="true" className="brand-mark">↗</span> PrivacyTrace</span>
          <span className="environment">{source === 'mock' ? '가상 데이터' : '백엔드 API'}</span></div>
        <div className="hero"><h1>개인정보 이동과 정책 효과</h1>
          <p>기업 간 개인정보 이동을 추적하고, 같은 시나리오에서 정책 모드별 결과를 비교합니다.</p></div>
      </header>
      <main className="dashboard">
        <form className="panel setup" onSubmit={simulate}>
          <div className="input-grid">
            <label>시나리오
              <select value={selected} disabled={loading || running || !scenarios.length}
                onChange={event => { setSelected(event.target.value); setRuns([]); setError(''); }}>
                {!scenarios.length && <option value={selected}>{loading ? '불러오는 중…' : '시나리오 없음'}</option>}
                {scenarios.map(item => <option key={item.scenario_id} value={item.scenario_id}>{item.name}</option>)}
              </select>
            </label>
            <label>데이터 소스
              <select value={source} disabled={running} onChange={event => {
                setSource(event.target.value === 'api' ? 'api' : 'mock');
                refreshScenarios();
              }}><option value="mock">목 데이터</option><option value="api">백엔드 API</option></select>
            </label>
            <button className="primary" disabled={running || loading || !scenario}>
              {running ? '실행 중…' : '비교 실행'}
            </button>
          </div>
          {scenario && <p className="goal">{scenario.goal} · {scenario.total_steps}단계</p>}
        </form>
        {error && <p className="alert" role="alert">{error} {!scenarios.length &&
          <button className="retry" onClick={refreshScenarios}>다시 불러오기</button>}</p>}
        <div role="status" className="run-status">
          {running && '세 가지 정책 모드의 결과를 불러오는 중입니다.'}
          {run && `실행 완료 · ${scenario?.name ?? run.state.scenario_id} · ${run.state.step}/${run.state.total_steps}단계`}
        </div>
        {run ? <>
          <div className="overview">
            <section className="panel" aria-labelledby="flow-title">
              <div className="section-header">
                <h2 id="flow-title">개인정보 이동 경로</h2>
                <select value={mode} aria-label="이동 경로 및 로그 정책 모드"
                  onChange={event => {
                    const selectedMode = modes.find(item => item === event.target.value);
                    if (selectedMode) setMode(selectedMode);
                  }}>
                  {modes.map(item => <option key={item} value={item}>{modeNames[item]}</option>)}
                </select>
              </div>
              <p className="muted">화살표는 완료된 전송을 나타냅니다. 차단 내역은 실행 로그에서 확인할 수 있습니다.</p>
              <FlowMap run={run} />
            </section>
            <PolicyComparison runs={runs} source={source} />
          </div>
          <EventLog key={run.state.simulation_id} run={run} />
        </> : !running && <section className="panel empty">
          <h2>시뮬레이션 결과</h2><p>시나리오를 선택하고 비교 실행을 누르면 이동 경로와 정책 판단 근거가 표시됩니다.</p>
        </section>}
      </main>
    </>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
