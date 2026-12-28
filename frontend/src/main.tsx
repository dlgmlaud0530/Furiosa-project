import { useEffect, useRef, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { loadScenarios, runComparison, type Mode, type Run, type Scenario, type Source } from './data';
import { Results, type ResultStage } from './Results';
import { PolicyCatalog } from './Trace';
import './styles.css';

type Stage = 'scenario' | ResultStage;

const pages: { id: Stage; title: string; description: string }[] = [
  { id: 'scenario', title: '시나리오 선택', description: '어떤 상황에서 개인정보를 처리하는지 읽고 비교를 시작하세요.' },
  { id: 'agent', title: 'Agent 행동', description: '각 단계에서 주어진 상황과 Agent가 선택한 행동을 확인하세요.' },
  { id: 'policy', title: '규칙·RAG 판단', description: '규칙 엔진이 적용한 기준과 RAG가 참조한 정책을 확인하세요.' },
  { id: 'results', title: '결과 비교', description: '정책 모드에 따라 실제로 전송된 경로와 차단된 경로를 비교하세요.' },
];

function App() {
  const [source, setSource] = useState<Source>('mock');
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [selected, setSelected] = useState('CASCADING_EXPOSURE');
  const [mode, setMode] = useState<Mode>('RAG_ENFORCEMENT');
  const [runs, setRuns] = useState<Run[]>([]);
  const [stage, setStage] = useState<Stage>('scenario');
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let active = true;
    loadScenarios(source).then(list => {
      if (!active) return;
      setScenarios(list);
      setSelected(current => list.some(scenario => scenario.scenario_id === current) ? current : (list[0]?.scenario_id ?? ''));
    }).catch(() => {
      if (active) setError('시나리오를 불러오지 못했습니다. 백엔드 서버와 API 주소를 확인해 주세요.');
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [source, reload]);

  useEffect(() => {
    heading.current?.focus();
    window.scrollTo(0, 0);
  }, [stage]);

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
      setStage('agent');
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : '';
      setError(`시뮬레이션 실행에 실패했습니다. ${message}`);
    } finally {
      setRunning(false);
    }
  }

  const scenario = scenarios.find(item => item.scenario_id === selected);
  const run = runs.find(item => item.state.mode === mode);
  const page = pages.find(item => item.id === stage) ?? pages[0];
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark" aria-hidden="true">↗</span>PrivacyTrace</div>
        <nav aria-label="시뮬레이션 진행 순서">
          {pages.map((item, index) => <button className="nav-link" type="button" key={item.id}
            aria-current={stage === item.id ? 'step' : undefined} disabled={item.id !== 'scenario' && !run}
            onClick={() => setStage(item.id)}><span>{index + 1}</span>{item.title}</button>)}
        </nav>
        <div className="sidebar-source"><span className="source-dot" />{source === 'mock' ? '목 데이터' : '백엔드 API'}</div>
      </aside>
      <main className="dashboard">
        <header className="page-heading">
          <h1 ref={heading} tabIndex={-1}>{page.title}</h1>
          <p>{page.description}</p>
          {stage !== 'scenario' && scenario && <p className="scenario-context">{scenario.name} · {scenario.total_steps}개 실행 단계</p>}
        </header>
        {stage === 'scenario' ? <>
          <form onSubmit={simulate}>
            <div className="panel setup setup-bar">
              <label>데이터 소스
                <select value={source} disabled={running} onChange={event => {
                  setSource(event.target.value === 'api' ? 'api' : 'mock');
                  refreshScenarios();
                }}><option value="mock">목 데이터</option><option value="api">백엔드 API</option></select>
              </label>
              <button className="primary" disabled={running || loading || !scenario}>
                {running ? '실행 중…' : '비교 실행 →'}
              </button>
            </div>
            <div role="status" className="run-status">
              {running ? '세 정책 모드에서 시나리오를 실행하는 중입니다.' : loading ? '시나리오를 불러오는 중입니다.' : ''}
            </div>
            {!!scenarios.length && <fieldset className="scenario-grid" disabled={running}>
              <legend>시나리오 {scenarios.length}개</legend>
              {scenarios.map(item => <label className="scenario-card" key={item.scenario_id}>
                <input type="radio" name="scenario" value={item.scenario_id} checked={item.scenario_id === selected}
                  onChange={() => { setSelected(item.scenario_id); setRuns([]); setError(''); }} />
                <strong>{item.name}</strong>
                <span className="scenario-count">{item.total_steps}단계</span>
                <span className="scenario-goal">{item.goal}</span>
              </label>)}
            </fieldset>}
          </form>
          {error && <p className="alert" role="alert">
            {error} {!scenarios.length && <button type="button" className="retry" onClick={refreshScenarios}>다시 불러오기</button>}
            {source === 'api' && <button type="button" className="retry" onClick={() => {
              setSource('mock');
              refreshScenarios();
            }}>목 데이터로 전환</button>}
          </p>}
          <details className="policy-preview">
            <summary>실행 전에 적용 정책 살펴보기</summary>
            <PolicyCatalog />
          </details>
        </> : run && <Results runs={runs} run={run} mode={mode} setMode={setMode} source={source}
          stage={stage} setStage={setStage} />}
        {stage !== 'scenario' && <footer className="page-actions">
          <button type="button" className="secondary" onClick={() => setStage(stage === 'agent' ? 'scenario' : stage === 'policy' ? 'agent' : 'policy')}>
            ← 이전 화면
          </button>
          {stage !== 'results' && <button type="button" className="primary" onClick={() => setStage(stage === 'agent' ? 'policy' : 'results')}>
            {stage === 'agent' ? '규칙·RAG 판단 보기 →' : '결과 비교 보기 →'}
          </button>}
        </footer>}
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
