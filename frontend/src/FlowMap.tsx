import { useMemo } from 'react';
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { formatData, formatEntityName, type Run } from './data';

type Company = Node<{ name: string; holdings: string[]; unregistered: boolean; shop: boolean }, 'company'>;
type Route = {
  step: number; source: string; target: string; items: string[]; blocked: boolean; unauthorized: boolean;
};
const routeStyles = {
  normal: { color: '#3859de', label: '정상 전송', port: 'high' },
  violation: { color: '#a05a09', label: '규정 위반', port: 'mid' },
  blocked: { color: '#a62c45', label: '차단 요청', port: 'low' },
} as const;

const routeKind = (route: Route) => route.blocked ? 'blocked' : route.unauthorized ? 'violation' : 'normal';

type RouteEdge = Edge<{ steps: number[] }>;

function CompanyNode({ data }: NodeProps<Company>) {
  return (
    <div className={`company-node${data.unregistered ? ' unregistered' : ''}${data.shop ? ' shop' : ''}`}>
      <Handle id="incoming" type="target" position={Position.Left} isConnectable={false} />
      <Handle id="reverse-in" type="target" position={Position.Right} isConnectable={false} />
      <strong>{data.name}</strong>
      <small>{data.holdings.length ? formatData(data.holdings)
        : data.unregistered ? '등록되지 않은 기업' : '보유 항목 없음'}</small>
      <Handle id="outgoing" type="source" position={Position.Right} isConnectable={false} />
      <Handle id="reverse-out" type="source" position={Position.Left} isConnectable={false} />
      {(['high', 'low'] as const).map(port => <span key={port} className={`route-port ${port}`}>
        <Handle id={`incoming-${port}`} type="target" position={Position.Left} isConnectable={false} />
        <Handle id={`reverse-in-${port}`} type="target" position={Position.Right} isConnectable={false} />
        <Handle id={`outgoing-${port}`} type="source" position={Position.Right} isConnectable={false} />
        <Handle id={`reverse-out-${port}`} type="source" position={Position.Left} isConnectable={false} />
      </span>)}
    </div>
  );
}
const nodeTypes = { company: CompanyNode };

function layoutCompanies(shops: string[], partners: string[], routes: Route[]) {
  const outgoing = new Map<string, string[]>();
  const receiving = new Set<string>();
  for (const { source, target } of routes) {
    const recipients = outgoing.get(source) ?? [];
    recipients.push(target);
    outgoing.set(source, recipients);
    receiving.add(target);
  }

  const depth = new Map<string, number>();
  function placeFrom(roots: string[]) {
    const queue = roots.filter(id => !depth.has(id));
    for (const id of queue) depth.set(id, 0);
    for (const source of queue) {
      for (const target of outgoing.get(source) ?? []) {
        if (depth.has(target)) continue;
        depth.set(target, depth.get(source)! + 1);
        queue.push(target);
      }
    }
  }

  placeFrom([...shops, ...[...outgoing.keys()].filter(id => !receiving.has(id))]);
  // A detached cycle has no root with zero incoming edges.
  for (const source of outgoing.keys()) {
    if (!depth.has(source)) placeFrom([source]);
  }

  const columns = new Map<number, string[]>();
  for (const [id, column] of depth) {
    const ids = columns.get(column) ?? [];
    ids.push(id);
    columns.set(column, ids);
  }
  const positions = new Map<string, { x: number; y: number }>();
  const rowCount = Math.max(1, ...[...columns.values()].map(ids => ids.length));
  for (const [column, ids] of columns) {
    ids.forEach((id, row) => positions.set(id, {
      x: column * 280,
      y: ((rowCount - ids.length) / 2 + row) * 132,
    }));
  }
  const inactive = partners.filter(id => !depth.has(id));
  const inactiveColumns = Math.max(2, columns.size);
  inactive.forEach((id, index) => positions.set(id, {
    x: (index % inactiveColumns) * 280,
    y: (rowCount + Math.floor(index / inactiveColumns)) * 132 + 34,
  }));
  return positions;
}

function buildGraph(run: Run, showBlocked: boolean) {
  const routes: Route[] = run.analytics.edges.map(edge => ({
    step: edge.step, source: edge.source_entity_id, target: edge.recipient_entity_id,
    items: edge.data_types, blocked: false, unauthorized: edge.policy_decision !== 'ALLOW',
  }));
  const blockedRoutes: Route[] = run.events
    .filter(event => event.action.action_type === 'TRANSFER' && event.execution_result === 'BLOCKED')
    .map(({ step, action }) => ({
      step, source: action.source_entity_id, target: action.recipient_entity_id,
      items: action.data_types, blocked: true, unauthorized: false,
    }));
  const allRoutes = [...routes, ...blockedRoutes].sort((a, b) => a.step - b.step);
  const visibleRoutes = showBlocked ? allRoutes : routes.sort((a, b) => a.step - b.step);

  const entities = run.analytics.nodes;
  const names = new Map(entities.map(entity => [entity.entity_id, formatEntityName(entity.name)]));
  const shops = new Set(entities.filter(entity => entity.entity_type === 'SHOP').map(entity => entity.entity_id));
  const partners = entities.filter(entity => !shops.has(entity.entity_id)).map(entity => entity.entity_id);
  const positions = layoutCompanies([...shops], partners, allRoutes);
  const visibleCompanies = new Set([...names.keys(), ...visibleRoutes.flatMap(route => [route.source, route.target])]);
  const nodes: Company[] = [...positions]
    .filter(([id]) => visibleCompanies.has(id))
    .map(([id, position]) => ({
      id, type: 'company', position,
      data: {
        name: names.get(id) ?? id, unregistered: !names.has(id), shop: shops.has(id),
        holdings: [...new Set(run.state.holdings.filter(holding => holding.entity_id === id)
          .flatMap(holding => holding.data_types))],
      },
    }));
  const grouped = new Map<string, Route[]>();
  const kindsByPair = new Map<string, Set<string>>();
  for (const route of visibleRoutes) {
    const pair = JSON.stringify([route.source, route.target]);
    const kind = routeKind(route);
    const kinds = kindsByPair.get(pair) ?? new Set<string>();
    kinds.add(kind);
    kindsByPair.set(pair, kinds);
    const id = JSON.stringify([route.source, route.target, kind]);
    const related = grouped.get(id) ?? [];
    related.push(route);
    grouped.set(id, related);
  }
  return { routes: visibleRoutes, names, nodes, grouped, kindsByPair, positions };
}

export function FlowMap({ run, step, onSelect, showBlocked }: {
  run: Run; step: number | undefined; onSelect: (step: number) => void; showBlocked: boolean;
}) {
  const { routes, names, nodes, grouped, kindsByPair, positions } = useMemo(() => buildGraph(run, showBlocked), [run, showBlocked]);
  const edges: RouteEdge[] = Array.from(grouped, ([id, related]) => {
    const route = related.find(item => item.step === step) ?? related[0];
    const active = related.some(item => item.step === step);
    const { color, label, port } = routeStyles[routeKind(route)];
    const kinds = kindsByPair.get(JSON.stringify([route.source, route.target]));
    const offset = kinds && kinds.size > 1 && port !== 'mid' ? `-${port}` : '';
    const reverse = positions.get(route.source)!.x > positions.get(route.target)!.x;
    return {
      id, source: route.source, target: route.target,
      sourceHandle: (reverse ? 'reverse-out' : 'outgoing') + offset,
      targetHandle: (reverse ? 'reverse-in' : 'incoming') + offset,
      data: { steps: related.map(item => item.step) },
      label,
      markerEnd: { type: MarkerType.ArrowClosed, color },
      style: { stroke: color, strokeWidth: active ? 3.5 : 2.8, strokeDasharray: route.blocked ? '6 4' : undefined },
      labelStyle: { fill: color, fontWeight: 750, fontSize: 14 },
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
        <div className="legend"><span><i />정상 전송</span><span><i className="unauthorized" />규정 위반 전송</span>{showBlocked && <span><i className="dashed" />차단 요청</span>}</div>
        <details className="transfer-list">
          <summary>경로 목록 · {routes.length}건</summary>
          {routes.length === 0 && <p className="muted">표시할 전송 경로가 없습니다.</p>}
          {!!routes.length && <ul>{routes.map(route => (
            <li key={route.step}><button type="button" onClick={() => onSelect(route.step)} aria-pressed={step === route.step}>
              <strong>{route.step}단계 · {route.blocked ? '차단 요청' : route.unauthorized ? '규정 위반 전송' : '정상 전송'}</strong>
              <span>{names.get(route.source) ?? route.source} → {names.get(route.target) ?? route.target}</span>
              <small>{formatData(route.items)}</small>
            </button></li>
          ))}</ul>}
        </details>
      </div>
    </>
  );
}
