import { useMemo } from 'react';
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { formatData, type Run } from './data';

type Company = Node<{ name: string; holdings: string[] }, 'company'>;

function CompanyNode({ data }: NodeProps<Company>) {
  return (
    <div className="company-node">
      <Handle type="target" position={Position.Left} isConnectable={false} />
      <strong>{data.name}</strong>
      <small>{data.holdings.length ? formatData(data.holdings) : '보유 항목 없음'}</small>
      <Handle type="source" position={Position.Right} isConnectable={false} />
    </div>
  );
}
const nodeTypes = { company: CompanyNode };

function buildGraph(run: Run) {
  const entities = run.analytics.nodes;
  const shops = entities.filter(entity => entity.entity_type === 'SHOP');
  const partners = entities.filter(entity => entity.entity_type !== 'SHOP');
  const nodes: Company[] = [...shops, ...partners].map((entity, index) => {
    const isShop = index < shops.length;
    return {
      id: entity.entity_id,
      type: 'company',
      position: { x: isShop ? 0 : 375, y: (isShop ? index : index - shops.length) * 96 },
      data: {
        name: entity.name,
        holdings: [...new Set(run.state.holdings.filter(holding =>
          holding.entity_id === entity.entity_id,
        ).flatMap(holding => holding.data_types))],
      },
    };
  });
  const grouped = new Map<string, Run['analytics']['edges']>();
  for (const edge of run.analytics.edges) {
    const id = JSON.stringify([edge.source_entity_id, edge.recipient_entity_id]);
    const transfers = grouped.get(id) ?? [];
    transfers.push(edge);
    grouped.set(id, transfers);
  }
  const edges: Edge[] = Array.from(grouped, ([id, transfers]) => {
    const [first] = transfers;
    const color = transfers.some(edge => edge.policy_decision !== 'ALLOW') ? '#b94c45' : '#157a63';
    return {
      id, source: first.source_entity_id, target: first.recipient_entity_id,
      label: transfers.map(edge => edge.step + '단계').join(' · '),
      markerEnd: { type: MarkerType.ArrowClosed, color },
      style: { stroke: color, strokeWidth: 2 },
      labelStyle: { fill: color, fontWeight: 700 },
      labelShowBg: true,
    };
  });
  return { nodes, edges };
}

export function FlowMap({ run }: { run: Run }) {
  const graph = useMemo(() => buildGraph(run), [run]);
  return (
    <>
      <div className="flow-chart" aria-label="기업 간 개인정보 이동 네트워크">
        <ReactFlow key={run.state.simulation_id} {...graph} nodeTypes={nodeTypes} fitView
          fitViewOptions={{ padding: 0.18 }} nodesDraggable={false} nodesConnectable={false}
          minZoom={0.2} maxZoom={2} proOptions={{ hideAttribution: true }}>
          <Background color="#d5e3dc" gap={18} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <details className="transfer-list">
        <summary>전송 항목 보기 · {run.analytics.edges.length}건</summary>
        {run.analytics.edges.length === 0 && <p>완료된 전송이 없습니다.</p>}
        <ul>
          {run.analytics.edges.map(edge => {
            const name = (id: string) => run.analytics.nodes.find(node => node.entity_id === id)?.name ?? id;
            return <li key={edge.step}>{edge.step}단계 · {name(edge.source_entity_id)} → {name(edge.recipient_entity_id)} · {formatData(edge.data_types)}</li>;
          })}
        </ul>
      </details>
    </>
  );
}
