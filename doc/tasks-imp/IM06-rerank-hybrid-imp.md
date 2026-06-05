# IM06 · 重排 + 混合检索

> 所属域：D3 检索质量 · 优先级：P1 · 类型：增强 · 批次：2
> 关联：`doc/improvement-detailed-design.md` §IM06；`doc/high-level-improvement.md` D3
> 默认开关：`rerank_enabled=False`、`hybrid_search_enabled=False`（默认不改现网行为）

## 模块目标
召回更全、精排更准：召回 Top-N → reranker 精排截断 Top-K；可选 dense+sparse 混合检索。

## 前置依赖
- IM32；共享变更 `ScoredChunk.rerank_score`（§1.1）、配置 rerank/hybrid 项（§1.3）
- 与 IM07/IM08 协同

## 子任务
- [x] 共享类型 `ScoredChunk` 增 `rerank_score: float | None = None`
- [x] `config.py` 增 `rerank_enabled`/`rerank_model_path`/`retrieve_candidate_k=20`/`hybrid_search_enabled`
- [x] 新增 `app/services/reranker_bge.py: BgeReranker`（实现 `IReranker`，支持 `use_mock`）
- [x] `RetrievalService.retrieve`：召回 `candidate_k` → reranker 重排 → 截断 `top_k`，写入 `rerank_score`
- [x] `dependencies.py`：按 `rerank_enabled` 注入 reranker；加载失败退化为纯向量召回并 warning
- [x] （可选子项）混合检索：`IEmbedder.embed_sparse`、`IVectorStore.search` 支持 sparse；默认关闭不触发

## 独立测试
- [x] fake reranker 注入，断言返回顺序=重排顺序、长度=top_k、`rerank_score` 写入
- [x] `reranker=None` 时行为=旧逻辑（回归）
- [x] 真实 bge-reranker 走 `@pytest.mark.integration`；单测用 `use_mock`

## 完成标准 (DoD)
- [x] 开/关重排两种配置均有测试；默认关闭行为与现网一致；IM31 评估命中率不下降
