# M10 · 向量存储（Qdrant）

> 所属：能力服务层
> 关联：`doc/detailed-design.md` M10、第 6.2 节

## 模块目标
封装 Qdrant，实现集合管理与向量的写入/检索/按文档删除（实现 `IVectorStore`）。

## 前置依赖
- M0、M13（Qdrant 连接）

## 子任务
- [x] 连接 Qdrant（`qdrant-client` / `langchain-qdrant`）
- [x] 启动时确保集合 `kb_chunks` 存在（维度 1024，Cosine）
- [x] 实现 `upsert(points)`：写入向量 + payload（chunk_id/document_id/filename/position_meta/content）
- [x] 实现 `search(query_vector, top_k, filter?)` → `ScoredChunk` 列表
- [x] 实现 `delete_by_document(document_id)`（payload 过滤删除）
- [x] point id 使用 chunk_id

## 独立测试
- [x] 用 `qdrant-client` 内存模式（`:memory:`）做集成测试，无需 Docker
- [x] 覆盖 upsert→search→delete 流程
- [x] 不依赖编排层

## 完成标准 (DoD)
- [x] 写入后能检索到、按文档删除后检索不到
