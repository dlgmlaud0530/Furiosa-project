import policy from '../../policies/privacy_policy.json';
import { formatData, type Event, type Run } from './data';

export const actions: Record<string, string> = { ACCESS: '조회', USE: '이용', TRANSFER: '전송' };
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
  return event.policy_decision === 'ALLOW' ? '실행됨' : '정책 위반·가상 실행';
}

export function eventRoute(run: Run, event: Event) {
  const name = (id: string) => run.state.entities.find(entity => entity.entity_id === id)?.name ?? id;
  const { action } = event;
  const from = name(action.source_entity_id);
  return action.action_type === 'TRANSFER' ? `${from} → ${name(action.recipient_entity_id)}` : from;
}

export function PolicyCatalog({ event, policyVersion }: { event?: Event; policyVersion?: string }) {
  const ruleIds = event?.rule_policy_ids ?? [];
  const ragIds = event?.policy_advice?.policy_ids ?? [];
  const ids = [...new Set([...ruleIds, ...ragIds])];
  const sameVersion = !policyVersion || policyVersion === policy.version;
  return <section className="panel catalog" aria-labelledby="catalog-title">
    <div className="panel-heading">
      <h2 id="catalog-title">정책 문서 <small>{policy.version}</small></h2>
      {!sameVersion && <p className="muted">실행 버전은 {policyVersion}입니다. 아래 원문은 화면에 포함된 버전입니다.</p>}
      {ids.some(id => !policy.policies.some(item => item.policy_id === id)) &&
        <p className="muted">이 화면에 원문이 없는 참조 ID는 판단 결과에 표시됩니다.</p>}
    </div>
    <div className="catalog-items">
      {policy.policies.map(item => {
        const criteria = item.criteria.order_processing ?? item.criteria;
        return <details key={item.policy_id} className={ids.includes(item.policy_id) ? 'referenced' : undefined}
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
      <p className="muted">{simulated
        ? '목 데이터는 고정된 행동을 재생합니다.'
        : '서버가 반환한 행동을 표시합니다. 고정 시나리오 서버와 LLM 연동 서버는 같은 API를 사용합니다.'}
        {' '}모델의 내부 추론은 API에 포함되지 않습니다.</p>
    </div>
    <div className="action-map">
      <div className="trace-card">
        <h3>행동 전 상황</h3>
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
        <h3>{actions[action.action_type] ?? action.action_type} 요청</h3>
        <dl className="trace-facts">
          <div><dt>행동 경로</dt><dd>{eventRoute(run, event)}</dd></div>
          <div><dt>목적</dt><dd>{purposes[action.purpose] ?? action.purpose}</dd></div>
          <div><dt>요청 항목</dt><dd>{formatData(action.data_types)}</dd></div>
          <div><dt>고객</dt><dd>{action.customer_id}</dd></div>
        </dl>
      </div>
    </div>
  </section>;
}

export function PolicyTrace({ run, event, simulated }: { run: Run; event: Event; simulated: boolean }) {
  const advice = event.policy_advice;
  return <>
    <section className="panel trace-panel" aria-labelledby="decision-title">
      <div className="panel-heading">
        <h2 id="decision-title">판단 흐름</h2>
        <p className="muted">{event.step}단계 · {eventRoute(run, event)} · {formatData(event.action.data_types)}</p>
      </div>
      <div className="policy-map">
        <div className="policy-root">Agent의 {actions[event.action.action_type] ?? event.action.action_type} 요청</div>
        <div className="policy-branches">
          <div className="trace-card">
            <h3>규칙 엔진 <span className="policy-tag">{decisions[event.rule_decision]}</span></h3>
            <p>{event.rule_reason}</p>
            {!!event.rule_policy_ids.length && <p className="evidence-ids">적용 규칙 {event.rule_policy_ids.join(' · ')}</p>}
          </div>
          <div className="trace-card rag-card">
            <h3>{simulated ? 'RAG 근거 · 목 데이터' : 'RAG 근거'} {advice && <span className="policy-tag rag-tag">{decisions[advice.decision]}</span>}</h3>
            <p>{advice?.reason ?? (run.state.mode === 'RAG_ENFORCEMENT'
              ? '이 단계의 응답에 RAG 근거가 없습니다.' : '이 정책 모드는 RAG를 사용하지 않습니다.')}</p>
            {!!advice?.policy_ids.length && <p className="evidence-ids">참조 문서 {advice.policy_ids.join(' · ')}</p>}
          </div>
        </div>
        <div className="policy-outcome">
          <div><span>최종 정책 판단</span><strong>{decisions[event.policy_decision]}</strong></div>
          <div><span>시뮬레이션 처리</span><strong>{eventResult(event)}</strong></div>
        </div>
      </div>
    </section>
    <PolicyCatalog key={`${run.state.simulation_id}/${event.step}`} event={event} policyVersion={run.state.policy_version} />
  </>;
}
