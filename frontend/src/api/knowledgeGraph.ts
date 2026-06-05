import { http } from '@/api/http'

export type KnowledgeGraphNodeKind = 'document' | 'entity'
export type KnowledgeGraphEdgeKind = 'contains' | 'co_occurs'

export interface KnowledgeGraphNode {
  id: string
  label: string
  kind: KnowledgeGraphNodeKind
  document_id?: string | null
  frequency?: number
  degree?: number
}

export interface KnowledgeGraphEdge {
  source: string
  target: string
  kind: KnowledgeGraphEdgeKind
  weight: number
}

export interface KnowledgeGraphData {
  nodes: KnowledgeGraphNode[]
  edges: KnowledgeGraphEdge[]
  document_count: number
  chunk_count: number
  truncated: boolean
}

export interface KnowledgeGraphQuery {
  document_ids?: string[]
  kb_ids?: string[]
  top_entities?: number
  min_cooccur_weight?: number
  min_entity_freq?: number
  edge_kinds?: KnowledgeGraphEdgeKind[]
  include_documents?: boolean
}

export async function fetchKnowledgeGraph(
  params?: KnowledgeGraphQuery,
): Promise<KnowledgeGraphData> {
  const { data } = await http.get<KnowledgeGraphData>('/knowledge-graph', { params })
  return data
}
