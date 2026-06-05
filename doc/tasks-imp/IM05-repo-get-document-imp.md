# IM05 · 仓储按 ID 查询（消除 O(n) 扫描）

> 所属域：D2 数据访问与性能 · 优先级：P1 · 类型：性能 · 批次：3
> 关联：`doc/improvement-detailed-design.md` §IM05；`doc/high-level-improvement.md` D2

## 模块目标
用主键直查替换 `list_documents()` 全表扫描查单文档。

## 前置依赖
- 无

## 子任务
- [x] `IDocumentRepository` 增 `get_document(document_id) -> DocumentMeta | None`
- [x] `SqlDocumentRepository.get_document`：`session.get(DocumentRow, document_id)`
- [x] 替换调用点：`rag_qa.resolve_filename`、`ingestion.reindex_document/delete_document/_mark_failed`
- [x] 同步更新所有 fake repo 实现该方法

## 独立测试
- [x] fake repo 实现 `get_document`；spy 断言不再调用 `list_documents`
- [x] `SqlDocumentRepository.get_document` 内存 SQLite 集成单测（存在/不存在）

## 完成标准 (DoD)
- [x] 新方法有单测；调用方改造后行为不变且无全表扫描
