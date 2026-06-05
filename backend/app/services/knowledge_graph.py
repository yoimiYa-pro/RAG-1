"""Rule-based knowledge graph from document chunks (IM33, default OFF)."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.types import ChunkRecord, DocumentMeta

_CHINESE_ENTITY = re.compile(r"[\u4e00-\u9fff]{2,8}")
_ENGLISH_ENTITY = re.compile(r"\b[A-Za-z][A-Za-z0-9_]{2,31}\b")

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "but",
        "not",
        "you",
        "all",
        "can",
        "her",
        "was",
        "one",
        "our",
        "out",
        "this",
        "that",
        "with",
        "have",
        "from",
        "they",
        "will",
        "what",
        "when",
        "your",
        "about",
        "into",
        "than",
        "them",
        "then",
        "some",
        "such",
        "only",
        "other",
        "which",
        "their",
        "there",
        "would",
        "could",
        "should",
        "http",
        "https",
        "www",
        "com",
        "一个",
        "我们",
        "你们",
        "他们",
        "它们",
        "这个",
        "那个",
        "这些",
        "那些",
        "因为",
        "所以",
        "如果",
        "但是",
        "而且",
        "或者",
        "可以",
        "已经",
        "没有",
        "不是",
        "什么",
        "怎么",
        "为什么",
        "如何",
        "进行",
        "通过",
        "以及",
        "其中",
        "包括",
        "相关",
        "内容",
        "文档",
        "系统",
        "用户",
        "数据",
        "信息",
        "问题",
        "答案",
        "检索",
        "知识",
        "库",
        "表现",
        "以下",
        "整理",
        "主要",
        "方面",
        "部分",
        "情况",
        "方式",
        "方法",
        "过程",
        "结果",
        "特点",
        "功能",
        "作用",
        "意义",
        "发展",
        "研究",
        "分析",
        "介绍",
        "说明",
        "概述",
        "总结",
        "基本",
        "一般",
        "具体",
        "详细",
        "简单",
        "复杂",
        "重要",
        "常见",
        "目前",
        "现在",
        "未来",
        "目前",
        "需要",
        "使用",
        "支持",
        "提供",
        "实现",
        "应用",
        "技术",
        "领域",
        "行业",
        "市场",
        "产品",
        "服务",
        "平台",
        "工具",
        "模型",
        "算法",
        "框架",
        "架构",
        "设计",
        "开发",
        "测试",
        "部署",
        "运行",
        "管理",
        "配置",
        "设置",
        "参数",
        "选项",
        "版本",
        "更新",
        "优化",
        "提升",
        "改进",
        "增强",
        "扩展",
        "集成",
        "接口",
        "模块",
        "组件",
        "元素",
        "对象",
        "实例",
        "类型",
        "格式",
        "结构",
        "流程",
        "步骤",
        "阶段",
        "环节",
        "任务",
        "目标",
        "需求",
        "场景",
        "案例",
        "示例",
        "参考",
        "快速",
        "深度",
        "全面",
        "完整",
        "核心",
        "关键",
        "基础",
        "高级",
        "专业",
        "标准",
        "规范",
        "原则",
        "策略",
        "方案",
        "计划",
        "建议",
        "推荐",
        "选择",
        "比较",
        "对比",
        "差异",
        "优势",
        "劣势",
        "挑战",
        "机会",
        "趋势",
        "方向",
        "前景",
        "影响",
        "因素",
        "条件",
        "要求",
        "限制",
        "约束",
        "风险",
        "安全",
        "性能",
        "效率",
        "质量",
        "成本",
        "资源",
        "时间",
        "空间",
        "规模",
        "数量",
        "比例",
        "程度",
        "水平",
        "能力",
        "技能",
        "经验",
        "实践",
        "理论",
        "概念",
        "定义",
        "含义",
        "术语",
        "词汇",
        "语言",
        "文本",
        "代码",
        "文件",
        "目录",
        "路径",
        "名称",
        "标题",
        "描述",
        "备注",
        "注释",
        "标签",
        "分类",
        "类别",
        "分组",
        "列表",
        "表格",
        "图表",
        "图像",
        "图片",
        "视频",
        "音频",
        "链接",
        "地址",
        "网站",
        "页面",
        "视图",
        "面板",
        "窗口",
        "按钮",
        "菜单",
        "选项卡",
        "输入",
        "输出",
        "显示",
        "隐藏",
        "打开",
        "关闭",
        "启动",
        "停止",
        "开始",
        "结束",
        "继续",
        "暂停",
        "取消",
        "确认",
        "提交",
        "保存",
        "删除",
        "修改",
        "编辑",
        "创建",
        "新增",
        "添加",
        "移除",
        "导入",
        "导出",
        "上传",
        "下载",
        "搜索",
        "查询",
        "过滤",
        "排序",
        "分页",
        "刷新",
        "加载",
        "等待",
        "成功",
        "失败",
        "错误",
        "警告",
        "提示",
        "消息",
        "通知",
        "日志",
        "记录",
        "历史",
        "状态",
        "进度",
        "完成",
        "处理",
        "执行",
        "操作",
        "事件",
        "动作",
        "行为",
        "响应",
        "请求",
        "调用",
        "返回",
        "发送",
        "接收",
        "连接",
        "断开",
        "同步",
        "异步",
        "并行",
        "串行",
        "缓存",
        "存储",
        "读取",
        "写入",
        "更新",
        "删除",
        "备份",
        "恢复",
        "迁移",
        "转换",
        "解析",
        "序列化",
        "反序列化",
        "编码",
        "解码",
        "加密",
        "解密",
        "压缩",
        "解压",
        "打包",
        "安装",
        "卸载",
        "升级",
        "降级",
        "兼容",
        "适配",
        "绑定",
        "解绑",
        "注册",
        "注销",
        "登录",
        "登出",
        "认证",
        "授权",
        "权限",
        "角色",
        "账户",
        "密码",
        "令牌",
        "会话",
        "上下文",
        "环境",
        "变量",
        "常量",
        "属性",
        "字段",
        "方法",
        "函数",
        "类",
        "接口",
        "继承",
        "实现",
        "重写",
        "重载",
        "抽象",
        "具体",
        "静态",
        "动态",
        "公共",
        "私有",
        "保护",
        "内部",
        "外部",
        "本地",
        "远程",
        "全局",
        "局部",
        "临时",
        "永久",
        "有效",
        "无效",
        "可用",
        "不可用",
        "启用",
        "禁用",
        "激活",
        "停用",
        "在线",
        "离线",
        "活跃",
        "空闲",
        "忙碌",
        "就绪",
        "未就绪",
        "正常",
        "异常",
        "未知",
        "默认",
        "自定义",
        "自动",
        "手动",
        "强制",
        "可选",
        "必须",
        "禁止",
        "允许",
        "拒绝",
        "接受",
        "忽略",
        "跳过",
        "重试",
        "超时",
        "中断",
        "恢复",
        "重置",
        "初始化",
        "销毁",
        "释放",
        "分配",
        "回收",
        "清理",
        "维护",
        "监控",
        "诊断",
        "调试",
        "追踪",
        "统计",
        "汇总",
        "聚合",
        "分组",
        "排序",
        "筛选",
        "映射",
        "转换",
        "合并",
        "拆分",
        "复制",
        "粘贴",
        "剪切",
        "撤销",
        "重做",
        "主修",
        "计算机",
        "科学与",
        "技术",
    }
)

GraphNodeKind = Literal["document", "entity"]
GraphEdgeKind = Literal["contains", "co_occurs"]

_DEFAULT_EDGE_KINDS: frozenset[GraphEdgeKind] = frozenset({"co_occurs", "contains"})


class KnowledgeGraphNode(BaseModel):
    """A node in the knowledge graph response."""

    id: str
    label: str
    kind: GraphNodeKind
    document_id: str | None = None
    frequency: int = 0
    degree: int = 0


class KnowledgeGraphEdge(BaseModel):
    """An edge in the knowledge graph response."""

    source: str
    target: str
    kind: GraphEdgeKind
    weight: int = 1


class KnowledgeGraphData(BaseModel):
    """nodes/edges payload for GET /api/knowledge-graph."""

    nodes: list[KnowledgeGraphNode] = Field(default_factory=list)
    edges: list[KnowledgeGraphEdge] = Field(default_factory=list)
    document_count: int = 0
    chunk_count: int = 0
    truncated: bool = False


def normalize_entity(label: str) -> str:
    """Normalize entity label for stable node ids."""
    return label.strip().lower()


def extract_entities_from_text(text: str) -> list[str]:
    """Extract candidate entity labels from chunk text using simple rules."""
    found: list[str] = []
    seen: set[str] = set()
    for match in _CHINESE_ENTITY.finditer(text):
        label = match.group(0)
        key = normalize_entity(label)
        if key in _STOPWORDS or key in seen:
            continue
        seen.add(key)
        found.append(label)
    for match in _ENGLISH_ENTITY.finditer(text):
        label = match.group(0)
        key = normalize_entity(label)
        if key in _STOPWORDS or key in seen:
            continue
        seen.add(key)
        found.append(label)
    return found


def _document_node_id(document_id: str) -> str:
    return f"doc:{document_id}"


def _entity_node_id(label: str) -> str:
    return f"ent:{normalize_entity(label)}"


def _parse_edge_kinds(edge_kinds: list[str] | None) -> frozenset[GraphEdgeKind]:
    if not edge_kinds:
        return _DEFAULT_EDGE_KINDS
    parsed: set[GraphEdgeKind] = set()
    for kind in edge_kinds:
        normalized = kind.strip().lower()
        if normalized in ("contains", "co_occurs"):
            parsed.add(normalized)  # type: ignore[arg-type]
    return frozenset(parsed) if parsed else _DEFAULT_EDGE_KINDS


def build_knowledge_graph(
    documents: list[DocumentMeta],
    chunks_by_document: dict[str, list[ChunkRecord]],
    *,
    max_nodes: int = 150,
    max_edges: int = 300,
    min_entity_freq: int = 2,
    min_cooccur_weight: int = 2,
    top_entities: int = 60,
    edge_kinds: list[str] | None = None,
    include_documents: bool = False,
) -> KnowledgeGraphData:
    """Build an entity co-occurrence graph from chunk text with noise filtering."""
    allowed_edge_kinds = _parse_edge_kinds(edge_kinds)
    entity_labels: dict[str, str] = {}
    entity_chunk_freq: dict[str, int] = defaultdict(int)
    contains_weights: dict[tuple[str, str], int] = defaultdict(int)
    cooccur_weights: dict[tuple[str, str], int] = defaultdict(int)
    chunk_count = 0
    indexed_doc_count = 0

    for doc in documents:
        if doc.status != "indexed":
            continue
        indexed_doc_count += 1
        doc_node_id = _document_node_id(doc.id)
        chunks = chunks_by_document.get(doc.id, [])
        chunk_count += len(chunks)
        for chunk in chunks:
            entities = extract_entities_from_text(chunk.content)
            chunk_entity_ids: list[str] = []
            for label in entities:
                ent_id = _entity_node_id(label)
                entity_labels.setdefault(ent_id, label)
                chunk_entity_ids.append(ent_id)
            unique_in_chunk = set(chunk_entity_ids)
            for ent_id in unique_in_chunk:
                entity_chunk_freq[ent_id] += 1
            for ent_id in unique_in_chunk:
                contains_weights[(doc_node_id, ent_id)] += 1
            for i, left_id in enumerate(chunk_entity_ids):
                for right_id in chunk_entity_ids[i + 1 :]:
                    pair = tuple(sorted((left_id, right_id)))
                    cooccur_weights[pair] += 1

    qualified_entities = {
        ent_id
        for ent_id, freq in entity_chunk_freq.items()
        if freq >= min_entity_freq
    }

    filtered_cooccur: dict[tuple[str, str], int] = {}
    for (left_id, right_id), weight in cooccur_weights.items():
        if weight < min_cooccur_weight:
            continue
        if left_id not in qualified_entities or right_id not in qualified_entities:
            continue
        filtered_cooccur[(left_id, right_id)] = weight

    entity_degree: dict[str, int] = defaultdict(int)
    for left_id, right_id in filtered_cooccur:
        entity_degree[left_id] += 1
        entity_degree[right_id] += 1

    ranked_entities = sorted(
        qualified_entities,
        key=lambda ent_id: (
            entity_degree[ent_id],
            entity_chunk_freq[ent_id],
            entity_labels[ent_id],
        ),
        reverse=True,
    )
    truncated = False
    entity_limit = min(top_entities, max_nodes)
    if len(ranked_entities) > entity_limit:
        truncated = True
    selected_entities = set(ranked_entities[:entity_limit])

    nodes: list[KnowledgeGraphNode] = []
    if include_documents:
        for doc in documents:
            if doc.status != "indexed":
                continue
            doc_node_id = _document_node_id(doc.id)
            nodes.append(
                KnowledgeGraphNode(
                    id=doc_node_id,
                    label=doc.filename,
                    kind="document",
                    document_id=doc.id,
                    frequency=0,
                    degree=0,
                )
            )

    for ent_id in ranked_entities:
        if ent_id not in selected_entities:
            continue
        nodes.append(
            KnowledgeGraphNode(
                id=ent_id,
                label=entity_labels[ent_id],
                kind="entity",
                frequency=entity_chunk_freq[ent_id],
                degree=entity_degree[ent_id],
            )
        )

    allowed_node_ids = {node.id for node in nodes}
    edges: list[KnowledgeGraphEdge] = []
    edge_candidates: list[tuple[int, KnowledgeGraphEdge]] = []

    if "contains" in allowed_edge_kinds:
        for (source, target), weight in contains_weights.items():
            if source not in allowed_node_ids or target not in allowed_node_ids:
                continue
            edge_candidates.append(
                (
                    weight,
                    KnowledgeGraphEdge(
                        source=source,
                        target=target,
                        kind="contains",
                        weight=weight,
                    ),
                )
            )

    if "co_occurs" in allowed_edge_kinds:
        for (left_id, right_id), weight in filtered_cooccur.items():
            if left_id not in allowed_node_ids or right_id not in allowed_node_ids:
                continue
            edge_candidates.append(
                (
                    weight,
                    KnowledgeGraphEdge(
                        source=left_id,
                        target=right_id,
                        kind="co_occurs",
                        weight=weight,
                    ),
                )
            )

    edge_candidates.sort(key=lambda item: item[0], reverse=True)
    for _, edge in edge_candidates:
        if len(edges) >= max_edges:
            truncated = True
            break
        edges.append(edge)

    return KnowledgeGraphData(
        nodes=nodes,
        edges=edges,
        document_count=indexed_doc_count if include_documents else 0,
        chunk_count=chunk_count,
        truncated=truncated,
    )


def filter_documents_for_graph(
    documents: list[DocumentMeta],
    *,
    document_ids: list[str] | None,
    kb_ids: list[str] | None,
) -> list[DocumentMeta]:
    """Apply optional document/kb scope filters (aligned with IM10)."""
    result = documents
    if document_ids:
        allowed = set(document_ids)
        result = [doc for doc in result if doc.id in allowed]
    if kb_ids:
        allowed_kb = set(kb_ids)
        result = [doc for doc in result if doc.kb_id in allowed_kb]
    return result
