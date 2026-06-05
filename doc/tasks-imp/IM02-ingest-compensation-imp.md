# IM02 · 入库事务性与失败补偿

> 所属域：D1 并发与一致性 · 优先级：P0 · 类型：修复 · 批次：1
> 关联：`doc/improvement-detailed-design.md` §IM02；`doc/high-level-improvement.md` D1

## 模块目标
避免 `vector_store.upsert` 成功但 `add_chunks` 失败导致的“孤儿向量”，保证向量与元数据一致。

## 前置依赖
- 可与 IM01 同批

## 子任务
- [x] `ingest` 中 `add_chunks` 失败时补偿调用 `vector_store.delete_by_document(document_id)` 后再抛出
- [x] `_mark_failed` 增加兜底 `vector_store.delete_by_document(document_id)`
- [x] 确认重索引路径 `_prepare_reindex` 幂等（已先 delete），无需重复清理

## 独立测试
- [x] fake vector store 记录 `upsert`/`delete_by_document` 调用；fake repo 在 `add_chunks` 抛异常
- [x] 断言：失败后 `delete_by_document` 被调用一次、文档状态=`failed`、无残留向量
- [x] 正常路径回归不变；离线

## 完成标准 (DoD)
- [x] 注入失败场景后无孤儿向量；正常入库行为不变
