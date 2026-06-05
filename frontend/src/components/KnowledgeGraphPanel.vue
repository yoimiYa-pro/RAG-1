<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsType } from 'echarts/core'

import { getFeatureFlags } from '@/api/config'
import {
  fetchKnowledgeGraph,
  type KnowledgeGraphData,
  type KnowledgeGraphEdgeKind,
} from '@/api/knowledgeGraph'
import { getErrorMessage } from '@/api/http'
import EmptyState from '@/components/EmptyState.vue'

echarts.use([GraphChart, TooltipComponent, CanvasRenderer])

const enabled = ref(false)
const loading = ref(false)
const graph = ref<KnowledgeGraphData | null>(null)
const chartRef = ref<HTMLDivElement | null>(null)

const topEntities = ref(60)
const minCooccurWeight = ref(2)
const minEntityFreq = ref(2)
const includeDocuments = ref(false)
const showContainsEdges = ref(false)

let chart: EChartsType | null = null
let resizeObserver: ResizeObserver | null = null

const edgeKinds = computed<KnowledgeGraphEdgeKind[]>(() => {
  const kinds: KnowledgeGraphEdgeKind[] = ['co_occurs']
  if (showContainsEdges.value) {
    kinds.push('contains')
  }
  return kinds
})

const graphQuery = computed(() => ({
  top_entities: topEntities.value,
  min_cooccur_weight: minCooccurWeight.value,
  min_entity_freq: minEntityFreq.value,
  edge_kinds: edgeKinds.value,
  include_documents: includeDocuments.value,
}))

function buildChartOption(data: KnowledgeGraphData): echarts.EChartsCoreOption {
  const maxDegree = Math.max(1, ...data.nodes.map((n) => n.degree ?? 0))
  const maxWeight = Math.max(1, ...data.edges.map((e) => e.weight))

  const nodes = data.nodes.map((node) => {
    const importance = node.kind === 'entity' ? (node.degree ?? node.frequency ?? 1) : 1
    const size =
      node.kind === 'document'
        ? 28
        : 12 + Math.round((importance / maxDegree) * 24)
    return {
      id: node.id,
      name: node.label,
      category: node.kind,
      symbolSize: size,
      value: importance,
      label: {
        show: node.kind === 'document' || importance >= Math.max(2, maxDegree * 0.3),
        fontSize: 10,
      },
    }
  })

  const links = data.edges.map((edge) => ({
    source: edge.source,
    target: edge.target,
    value: edge.weight,
    lineStyle: {
      width: edge.kind === 'co_occurs' ? 1 + (edge.weight / maxWeight) * 4 : 1,
      color: edge.kind === 'co_occurs' ? '#6d9784' : '#cfc7b8',
      opacity: edge.kind === 'co_occurs' ? 0.8 : 0.5,
    },
  }))

  return {
    tooltip: {
      trigger: 'item',
      formatter: (params: unknown) => {
        const p = params as {
          dataType?: string
          name?: string
          data?: { value?: number; category?: string }
        }
        if (p.dataType === 'edge') {
          return `共现权重: ${p.data?.value ?? 1}`
        }
        const kind = p.data?.category === 'document' ? '文档' : '实体'
        const score = p.data?.value ?? 0
        return `${kind}: ${p.name ?? ''}<br/>关联度: ${score}`
      },
    },
    legend: {
      data: ['实体', '文档'],
      bottom: 0,
    },
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        draggable: true,
        focusNodeAdjacency: true,
        categories: [
          { name: '实体', itemStyle: { color: '#2f6a4f' } },
          { name: '文档', itemStyle: { color: '#b07d48' } },
        ],
        data: nodes.map((n) => ({
          ...n,
          category: n.category === 'document' ? 1 : 0,
        })),
        links,
        force: {
          repulsion: 180,
          edgeLength: [40, 120],
          gravity: 0.08,
          friction: 0.6,
        },
        emphasis: {
          focus: 'adjacency',
          lineStyle: { width: 4 },
        },
        lineStyle: {
          curveness: 0.15,
        },
      },
    ],
  }
}

function renderChart() {
  if (!chartRef.value || !graph.value || graph.value.nodes.length === 0) {
    return
  }
  if (!chart) {
    chart = echarts.init(chartRef.value)
  }
  chart.setOption(buildChartOption(graph.value), true)
  chart.resize()
}

async function loadGraph() {
  loading.value = true
  try {
    graph.value = await fetchKnowledgeGraph(graphQuery.value)
    await nextTick()
    renderChart()
  } catch (err) {
    ElMessage.error(getErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function setupResizeObserver() {
  if (!chartRef.value || resizeObserver || typeof ResizeObserver === 'undefined') {
    return
  }
  resizeObserver = new ResizeObserver(() => {
    chart?.resize()
  })
  resizeObserver.observe(chartRef.value)
}

watch([topEntities, minCooccurWeight, minEntityFreq, includeDocuments, showContainsEdges], () => {
  if (enabled.value) {
    void loadGraph()
  }
})

onMounted(() => {
  void getFeatureFlags().then((flags) => {
    enabled.value = flags.knowledge_graph_enabled
    if (enabled.value) {
      void loadGraph().then(() => {
        setupResizeObserver()
      })
    }
  })
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  resizeObserver = null
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div v-if="!enabled" class="kg-disabled">
    <EmptyState
      illustration="graph"
      title="知识图谱未开启"
      description="在环境变量中设置 KNOWLEDGE_GRAPH_ENABLED=true 后重启服务即可启用。"
    />
  </div>
  <div v-else v-loading="loading" class="kg-panel">
    <div class="kg-toolbar">
      <span class="kg-stats" v-if="graph">
        实体 {{ graph.nodes.filter((n) => n.kind === 'entity').length }} · 边
        {{ graph.edges.length }} · 片段 {{ graph.chunk_count }}
        <el-tag v-if="graph.truncated" type="warning" size="small">已截断</el-tag>
      </span>
      <el-button type="primary" size="small" :loading="loading" @click="loadGraph">
        刷新图谱
      </el-button>
    </div>

    <div class="kg-controls">
      <div class="kg-control">
        <span class="kg-control-label">实体数量上限</span>
        <el-slider v-model="topEntities" :min="20" :max="100" :step="10" show-stops />
      </div>
      <div class="kg-control">
        <span class="kg-control-label">共现权重阈值</span>
        <el-slider v-model="minCooccurWeight" :min="1" :max="5" :step="1" show-stops />
      </div>
      <div class="kg-control">
        <span class="kg-control-label">实体频次阈值</span>
        <el-slider v-model="minEntityFreq" :min="1" :max="5" :step="1" show-stops />
      </div>
      <div class="kg-switches">
        <el-switch v-model="includeDocuments" active-text="显示文档节点" />
        <el-switch v-model="showContainsEdges" active-text="显示包含关系" />
      </div>
    </div>

    <div
      v-if="graph && graph.nodes.length"
      ref="chartRef"
      class="kg-chart"
      data-testid="kg-chart"
    />
    <EmptyState
      v-else-if="!loading"
      illustration="graph"
      title="暂无共现关系"
      description="调高阈值范围，或先在「文档管理」入库更多文档再生成图谱。"
    />

    <el-table
      v-if="graph && graph.edges.length"
      :data="graph.edges.slice(0, 50)"
      size="small"
      class="kg-edge-table"
      max-height="200"
    >
      <el-table-column prop="kind" label="关系" width="100">
        <template #default="{ row }">
          {{ row.kind === 'co_occurs' ? '共现' : '包含' }}
        </template>
      </el-table-column>
      <el-table-column label="源" show-overflow-tooltip>
        <template #default="{ row }">
          {{ graph?.nodes.find((n) => n.id === row.source)?.label ?? row.source }}
        </template>
      </el-table-column>
      <el-table-column label="目标" show-overflow-tooltip>
        <template #default="{ row }">
          {{ graph?.nodes.find((n) => n.id === row.target)?.label ?? row.target }}
        </template>
      </el-table-column>
      <el-table-column prop="weight" label="权重" width="72" />
    </el-table>
  </div>
</template>

<style scoped>
.kg-disabled,
.kg-panel {
  padding: 16px;
  height: 100%;
  box-sizing: border-box;
  overflow: auto;
}
.kg-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  gap: 12px;
}
.kg-stats {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  display: flex;
  align-items: center;
  gap: 8px;
}
.kg-controls {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px 24px;
  margin-bottom: 16px;
  padding: 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-blank);
}
.kg-control-label {
  display: block;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-bottom: 4px;
}
.kg-switches {
  display: flex;
  flex-direction: column;
  gap: 8px;
  justify-content: center;
}
.kg-chart {
  width: 100%;
  height: 480px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-fill-color-blank);
}
.kg-edge-table {
  margin-top: 16px;
}
</style>
