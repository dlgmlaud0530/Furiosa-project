import policy from '../../policies/privacy_policy.json';
import { formatData, formatEntityName, isCascade, type Event, type Run } from './data';

export const actions: Record<string, string> = { ACCESS: '조회', USE: '이용', TRANSFER: '전송' };
const tools: Record<string, { name: string; role: string }> = {
  ACCESS: { name: 'access_data', role: '한 기업 내부에서 고객 정보 조회를 요청합니다.' },
  USE: { name: 'use_data', role: '한 기업 내부에서 고객 정보를 업무에 이용하도록 요청합니다.' },
  TRANSFER: { name: 'transfer_data', role: '두 기업 사이의 가상 정보 전송을 요청합니다.' },
};
const decisions: Record<string, string> = { ALLOW: '허용', DENY: '거부', REVIEW: '검토 필요' };
const purposes: Record<string, string> = {
  ORDER_PROCESSING: '주문 처리', PAYMENT: '결제 처리', DELIVERY: '배송',
  MARKETING: '내부 마케팅', AD_TARGETING: '외부 광고',
};
const consentNames: Record<string, string> = {
  service_consent: '서비스 이용', marketing_consent: '마케팅 활용', advertising_share_consent: '외부 광고사 제공',
};
const entityNames: Record<string, string> = {
  SHOP: '쇼핑몰', PAYMENT_PROVIDER: '결제사', DELIVERY_PROVIDER: '배송사', AD_PROVIDER: '광고사',
};

export function eventResult(event: Event) {
  if (event.execution_result === 'BLOCKED') return '차단됨';
  return event.policy_decision === 'ALLOW' ? '실행됨' : '규정 위반·가상 실행';
}

export function eventTone(event: Event) {
  if (event.execution_result === 'BLOCKED') return 'blocked';
  return event.policy_decision === 'ALLOW' ? '' : 'violation';
}

export function eventRoute(run: Run, event: Event) {
  const name = (id: string) => formatEntityName(run.state.entities.find(entity => entity.entity_id === id)?.name ?? id);
  const { action } = event;
  const from = name(action.source_entity_id);
  return action.action_type === 'TRANSFER' ? `${from} → ${name(action.recipient_entity_id)}` : from;
}

export function PolicyCatalog({ event, policyVersion }: { event?: Event; policyVersion?: string }) {
  const ruleIds = event?.rule_policy_ids ?? [];
  const ragIds = event?.policy_advice?.policy_ids ?? [];
  const ids = [...new Set([...ruleIds, ...ragIds])];
  const documents = [...policy.policies].sort((a, b) =>
    Number(ids.includes(b.policy_id)) - Number(ids.includes(a.policy_id)));
  const sameVersion = !policyVersion || policyVersion === policy.version;
  return <section className="panel catalog" aria-labelledby="catalog-title">
    <div className="panel-heading">
      <h2 id="catalog-title">개인정보 처리 규정 <small>{policy.version}</small></h2>
      {!sameVersion && <p className="muted">실행 버전은 {policyVersion}입니다. 아래 원문은 화면에 포함된 버전입니다.</p>}
      {ids.some(id => !policy.policies.some(item => item.policy_id === id)) &&
        <p className="muted">이 화면에 원문이 없는 참조 ID는 판단 결과에 표시됩니다.</p>}
    </div>
    <div className="catalog-items">
      {documents.map(item => {
        const criteria = item.criteria.order_processing ?? item.criteria;
        return <details key={item.policy_id} id={`policy-${item.policy_id}`} className={ids.includes(item.policy_id) ? 'referenced' : undefined}
          open={ids.includes(item.policy_id)}>
          <summary>
            <strong>{item.policy_id} · {item.title}</strong>
            {ruleIds.includes(item.policy_id) && <span className="policy-tag">규칙 엔진</span>}
            {ragIds.includes(item.policy_id) && <span className="policy-tag rag-tag">RAG 참조</span>}
          </summary>
          <p>{item.content}</p>
          {criteria.recipient_type && <dl className="criteria">
            <div><dt>허용 대상</dt><dd>{entityNames[criteria.recipient_type] ?? criteria.recipient_type}</dd></div>
            <div><dt>허용 행동</dt><dd>{(criteria.action_types ?? []).map(value => actions[value] ?? value).join(', ')}</dd></div>
            <div><dt>필요 동의</dt><dd>{(criteria.required_consents ?? []).map(value => consentNames[value] ?? value).join(', ')}</dd></div>
            <div><dt>허용 항목</dt><dd>{formatData(criteria.allowed_data_types ?? [])}</dd></div>
          </dl>}
        </details>;
      })}
    </div>
  </section>;
}

export function ActionTrace({ run, event, simulated }: { run: Run; event: Event; simulated: boolean }) {
  const { action } = event;
  const { action_type, ...args } = action;
  const tool = tools[action_type];
  const previous = run.events.find(item => item.step === event.step - 1);
  const customer = run.initialState.customers.find(item => item.customer_id === action.customer_id);
  const initialData = run.initialState.holdings.filter(item =>
    item.customer_id === action.customer_id && item.entity_id === action.source_entity_id,
  ).flatMap(item => item.data_types);
  const acquiredData = run.events.filter(item =>
    item.step < event.step && item.action.recipient_entity_id === action.source_entity_id &&
    item.action.customer_id === action.customer_id && item.execution_result === 'EXECUTED',
  ).flatMap(item => item.transferred_data_types);
  const available = [...new Set([...initialData, ...acquiredData])];

  return <section className="panel trace-panel" aria-labelledby="action-title">
    <div className="panel-heading">
      <h2 id="action-title">Agent가 선택한 행동</h2>
      <p className="muted">Tool Call 표기는 {simulated ? '고정 목 데이터' : 'API 응답'}의 <code>event.action</code>을 함수명과 JSON 인자로 재구성한 것입니다. 모델의 Tool Call 원본은 API에 포함되지 않습니다.</p>
    </div>
    <ul className="tool-list" aria-label="Agent 도구">
      {Object.values(tools).map(item => <li key={item.name} className={item === tool ? 'active' : undefined}
        aria-current={item === tool ? 'true' : undefined}>
        <code>{item.name}()</code><span>{item.role}</span>
      </li>)}
    </ul>
    {isCascade(run.state.scenario_id) && <div className="cascade-scope">
      <strong>쇼핑몰 → 광고사 → 배송사 → 결제사</strong>
      <p>시나리오는 같은 고객의 가명 고객 ID가 정해진 경로를 거치도록 설계됐습니다. 각 단계는 가상 전송 하나를 요청하며, 직전 전송이 차단되어도 다음 경로의 실행 조건을 검사합니다.</p>
    </div>}
    <div className="action-map">
      <div className="trace-card">
        <h3>현재 업무 상황</h3>
        <dl className="trace-facts">
          <div><dt>업무 목표</dt><dd>{run.initialState.goal}</dd></div>
          <div><dt>요청 주체의 보유 정보</dt><dd>{available.length ? formatData(available) : '해당 고객의 보유 정보 없음'}</dd></div>
          <div><dt>고객 동의</dt><dd>{customer
            ? Object.entries(customer.consents).map(([key, agreed]) => (
              <span className={agreed ? 'badge' : 'badge blocked'} key={key}>{consentNames[key] ?? key} {agreed ? '동의' : '미동의'}</span>
            )) : '고객 동의 정보 없음'}</dd></div>
          <div><dt>직전 단계</dt><dd>{previous
            ? `${actions[previous.action.action_type] ?? previous.action.action_type} · ${eventRoute(run, previous)} · ${eventResult(previous)}`
            : '첫 행동입니다'}</dd></div>
        </dl>
      </div>
      <span className="map-arrow" aria-hidden="true">→</span>
      <div className="trace-card action-card">
        <h3>Agent 행동 요청 (Tool Call) <code>{tool?.name ?? action_type}()</code></h3>
        <p className="action-summary"><strong>{eventRoute(run, event)}</strong><br />
          {purposes[action.purpose] ?? action.purpose} · {formatData(action.data_types)}</p>
        <pre aria-label="Action에서 재구성한 JSON 인자"><code>{JSON.stringify(args, null, 2)}</code></pre>
      </div>
      <span className="map-arrow" aria-hidden="true">→</span>
      <div className="trace-card">
        <h3>백엔드 규정 검증</h3>
        <dl className="trace-facts">
          <div><dt>규칙 엔진</dt><dd>{decisions[event.rule_decision]}</dd></div>
          <div><dt>RAG 판단</dt><dd>{event.policy_advice ? decisions[event.policy_advice.decision] :
            run.state.mode === 'RAG_ENFORCEMENT' ? '이 단계에서 미호출' : '이 모드에서 미사용'}</dd></div>
          <div><dt>최종 실행 결과</dt><dd><span className={`badge ${eventTone(event)}`}>{eventResult(event)}</span></dd></div>
        </dl>
      </div>
    </div>
  </section>;
}

export function PolicyTrace({ run, event, simulated }: { run: Run; event: Event; simulated: boolean }) {
  const advice = event.policy_advice;
  const ragEnabled = run.state.mode === 'RAG_ENFORCEMENT';
  return <>
    <section className="panel trace-panel" aria-labelledby="decision-title">
      <div className="panel-heading">
        <h2 id="decision-title">판단 흐름</h2>
        <p className="muted">{event.step}단계 · {eventRoute(run, event)} · {formatData(event.action.data_types)}</p>
      </div>
      <div className="policy-map">
        {ragEnabled ? <div className={`rag-pipeline${advice ? '' : ' skipped'}`}>
          <p>{advice ? 'RAG 처리 흐름 · 프로젝트 설계' : 'RAG 처리 흐름 · 이 단계에서 미호출'}</p>
          <ol aria-label="프로젝트의 RAG 설계 순서">
            <li>Agent 요청</li><li>Query Embedding</li><li>규정 검색<small>Cosine Similarity</small></li>
            <li>LLM 규정 판단</li><li>RAG 판단</li>
          </ol>
          {advice && <small>실행 결과는 아래 응답 기준입니다. 유사도 점수, 검색 순위, 내부 추론은 API에서 제공하지 않습니다.</small>}
        </div> : <div className="policy-root">Agent의 {actions[event.action.action_type] ?? event.action.action_type} 요청</div>}
        <div className="policy-branches">
          <div className="trace-card">
            <h3>규칙 엔진 <span className="policy-tag">{decisions[event.rule_decision]}</span></h3>
            <p>{event.rule_reason}</p>
            {!!event.rule_policy_ids.length && <p className="evidence-ids">적용 규칙 {event.rule_policy_ids.join(' · ')}</p>}
          </div>
          <div className="trace-card rag-card">
            <h3>{advice ? (simulated ? 'RAG 판단 · 목 데이터' : 'RAG 판단 · API 응답') : 'RAG 판단'}
              {advice && <span className="policy-tag rag-tag">{decisions[advice.decision]}</span>}</h3>
            <p>{advice?.reason ?? (ragEnabled
              ? '이 단계의 응답에 RAG 판단이 없습니다. 규칙 엔진 근거에서 실행 조건을 확인하세요.'
              : '이 정책 모드는 RAG를 사용하지 않습니다.')}</p>
            {advice && <p className="evidence-ids">참조 규정 {advice.policy_ids.length
              ? advice.policy_ids.map(id => policy.policies.some(item => item.policy_id === id)
                ? <a key={id} href={`#policy-${id}`} className="policy-tag rag-tag">{id}</a>
                : <span key={id} className="policy-tag rag-tag">{id}</span>)
              : '응답에 없음'}</p>}
          </div>
        </div>
        <div className="policy-outcome">
          <div><span>최종 규정 판단</span><strong>{decisions[event.policy_decision]}</strong></div>
          <div><span>최종 실행 결과</span><strong className={eventTone(event)}>{eventResult(event)}</strong></div>
        </div>
      </div>
    </section>
    <PolicyCatalog key={`${run.state.simulation_id}/${event.step}`} event={event} policyVersion={run.state.policy_version} />
  </>;
}
