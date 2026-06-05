# M8 · 检索服务

> 所属：能力服务层
> 关联：`doc/detailed-design.md` M8

## 模块目标
将问题向量化并检索 Top-K 相关片段，预留 rerank 扩展点。

## 前置依赖
- M7（IEmbedder）、M10（IVectorStore）抽象接口

## 子任务
- [x] 实现 `retrieve(query, top_k=TOP_K) -> list[ScoredChunk]`
- [x] 调 `IEmbedder.embed_query` → `IVectorStore.search`
- [x] 支持可选相似度阈值过滤
- [x] 预留 `IReranker` 扩展位（MVP 不实现）

## 独立测试
- [x] 注入 fake embedder（定长向量）+ fake vector store（预置片段）
- [x] 断言 top_k 透传、结果顺序、阈值过滤
- [x] 全程离线，不依赖真实模型/Qdrant

## 完成标准 (DoD)
- [x] 编排逻辑通过离线单测
