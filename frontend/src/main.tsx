import { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { loadScenarios, runComparison, type Mode, type Run, type Scenario, type Source } from './data';
import { Results } from './Results';
import './styles.css';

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
  const run = runs.find(item => item.state.mode === mode);
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#setup"><span className="brand-mark" aria-hidden="true">↗</span>PrivacyTrace</a>
        <nav aria-label="대시보드">
          <a className="nav-link nav-primary" href="#setup">시뮬레이션 설정</a>
          {run && <>
            <a className="nav-link" href="#results">이동 경로</a>
            <a className="nav-link" href="#events">실행 로그</a>
            <a className="nav-link" href="#comparison">정책 모드 비교</a>
          </>}
        </nav>
        <div className="sidebar-source"><span className="source-dot" />{source === 'mock' ? '목 데이터' : '백엔드 API'}</div>
      </aside>
      <main className="dashboard">
        <header className="page-heading" id="setup">
          <h1>개인정보 이동 시뮬레이션</h1>
          <p>어떤 정보가 어디로 이동했고, 어떤 요청이 차단됐는지 확인합니다.</p>
        </header>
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
        {error && <p className="alert" role="alert">
          {error} {!scenarios.length &&
            <button className="retry" onClick={refreshScenarios}>다시 불러오기</button>}
          {source === 'api' && <button className="retry" onClick={() => {
            setSource('mock');
            refreshScenarios();
          }}>목 데이터로 전환</button>}
        </p>}
        <div role="status" className="run-status">
          {running && '세 가지 정책 모드의 결과를 불러오는 중입니다.'}
          {run && `실행 완료 · ${scenario?.name ?? run.state.scenario_id} · ${run.state.step}/${run.state.total_steps}단계`}
        </div>
        {run ? <Results runs={runs} run={run} mode={mode} setMode={setMode} source={source} />
          : !running && <section className="panel empty">
            <div className="empty-mark" aria-hidden="true">↗</div>
            <h2>시뮬레이션 결과</h2>
            <p>시나리오 선택 후 비교 실행을 누르면 이동 경로, 차단 내역, 정책 근거가 표시됩니다.</p>
          </section>}
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
