import { useMemo } from 'react';
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { formatData, type Run } from './data';

type Company = Node<{ name: string; holdings: string[]; unregistered: boolean; shop: boolean }, 'company'>;
type Route = {
  step: number; source: string; target: string; items: string[]; blocked: boolean; unauthorized: boolean;
};
type RouteEdge = Edge<{ steps: number[] }>;

function CompanyNode({ data }: NodeProps<Company>) {
  return (
    <div className={`company-node${data.unregistered ? ' unregistered' : ''}${data.shop ? ' shop' : ''}`}>
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <strong>{data.name}</strong>
      <small>{data.holdings.length ? formatData(data.holdings)
        : data.unregistered ? '등록되지 않은 기업' : '보유 항목 없음'}</small>
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </div>
  );
}
const nodeTypes = { company: CompanyNode };

function buildGraph(run: Run, showBlocked: boolean) {
  const routes: Route[] = run.analytics.edges.map(edge => ({
    step: edge.step, source: edge.source_entity_id, target: edge.recipient_entity_id,
    items: edge.data_types, blocked: false, unauthorized: edge.policy_decision !== 'ALLOW',
  }));
  if (showBlocked) {
    for (const event of run.events) {
      const action = event.action;
      if (action.action_type !== 'TRANSFER' || event.execution_result !== 'BLOCKED') continue;
      routes.push({
        step: event.step, source: action.source_entity_id, target: action.recipient_entity_id,
        items: action.data_types, blocked: true, unauthorized: false,
      });
    }
  }
  routes.sort((a, b) => a.step - b.step);

  const entities = run.analytics.nodes;
  const names = new Map(entities.map(entity => [entity.entity_id, entity.name]));
  const connected = new Set(routes.flatMap(route => [route.source, route.target]));
  const shops = entities.filter(entity => entity.entity_type === 'SHOP');
  const partners = entities.filter(entity => entity.entity_type !== 'SHOP');
  const ids = [
    ...shops.map(entity => entity.entity_id),
    ...partners.filter(entity => connected.has(entity.entity_id)).map(entity => entity.entity_id),
    ...[...connected].filter(id => !names.has(id)),
    ...partners.filter(entity => !connected.has(entity.entity_id)).map(entity => entity.entity_id),
  ];
  const nodes: Company[] = ids.map((id, index) => {
    const shop = index < shops.length;
    return {
      id, type: 'company',
      position: { x: shop ? 0 : 350, y: shop ? 70 + index * 108 : (index - shops.length) * 108 },
      data: {
        name: names.get(id) ?? id, unregistered: !names.has(id), shop,
        holdings: [...new Set(run.state.holdings.filter(holding => holding.entity_id === id)
          .flatMap(holding => holding.data_types))],
      },
    };
  });
  const grouped = new Map<string, Route[]>();
  for (const route of routes) {
    const id = JSON.stringify([route.source, route.target]);
    const related = grouped.get(id) ?? [];
    related.push(route);
    grouped.set(id, related);
  }
  return { routes, names, nodes, grouped };
}

export function FlowMap({ run, step, onSelect, showBlocked }: {
  run: Run; step: number | undefined; onSelect: (step: number) => void; showBlocked: boolean;
}) {
  const { routes, names, nodes, grouped } = useMemo(() => buildGraph(run, showBlocked), [run, showBlocked]);
  const edges: RouteEdge[] = Array.from(grouped, ([id, related]) => {
    const route = related.find(item => item.step === step) ?? related[0];
    const active = related.some(item => item.step === step);
    const blockedOnly = related.every(item => item.blocked);
    const mixed = related.some(item => item.blocked) && !blockedOnly;
    const color = blockedOnly || route.blocked || related.some(item => item.unauthorized)
      ? '#bd3f55' : '#3859de';
    return {
      id, source: route.source, target: route.target,
      data: { steps: related.map(item => item.step) },
      label: mixed ? '완료 · 차단' : blockedOnly ? '차단' : related.some(item => item.unauthorized) ? '비인가 전송' : '완료',
      markerEnd: { type: MarkerType.ArrowClosed, color },
      style: { stroke: color, strokeWidth: active ? 3 : 2, strokeDasharray: blockedOnly ? '6 4' : undefined },
      labelStyle: { fill: color, fontWeight: 750, fontSize: 13 },
      labelBgStyle: { fill: '#fff', fillOpacity: 0.97 },
      labelBgPadding: [6, 4],
    };
  });
  return (
    <>
      <div className="flow-chart" aria-label="기업 간 개인정보 이동 네트워크">
        <ReactFlow<Company, RouteEdge> key={`${run.state.simulation_id}/${showBlocked}`}
          nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView
          fitViewOptions={{ padding: 0.14 }} nodesDraggable={false} nodesConnectable={false}
          onEdgeClick={(_, edge) => {
            const steps = edge.data?.steps;
            if (steps?.length) onSelect(steps[(steps.indexOf(step ?? -1) + 1) % steps.length]);
          }}
          minZoom={0.15} maxZoom={2} proOptions={{ hideAttribution: true }}>
          <Background color="#cbd5eb" gap={20} size={1.3} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <div className="graph-footer">
        <div className="legend"><span><i />완료 경로</span>{showBlocked && <span><i className="dashed" />차단된 요청</span>}</div>
        <details className="transfer-list">
          <summary>경로 목록 · {routes.length}건</summary>
          {routes.length === 0 && <p className="muted">표시할 전송 경로가 없습니다.</p>}
          {!!routes.length && <ul>{routes.map(route => (
            <li key={route.step}><button type="button" onClick={() => onSelect(route.step)} aria-pressed={step === route.step}>
              <strong>{route.step}단계 · {route.blocked ? '차단' : '전송'}</strong>
              <span>{names.get(route.source) ?? route.source} → {names.get(route.target) ?? route.target}</span>
              <small>{formatData(route.items)}</small>
            </button></li>
          ))}</ul>}
        </details>
      </div>
    </>
  );
}
