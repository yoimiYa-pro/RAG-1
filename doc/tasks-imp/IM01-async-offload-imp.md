# IM01 · 同步调用异步化（线程池卸载，阶段 A）

> 所属域：D1 并发与一致性 · 优先级：P0 · 类型：修复 · 批次：1
> 关联：`doc/improvement-detailed-design.md` §IM01；`doc/high-level-improvement.md` D1

## 模块目标
消除 `async` 编排中直接调用同步密集操作（解析/嵌入/向量/仓储 IO）造成的事件循环阻塞。本期只做阶段 A：线程池卸载，**不改抽象接口签名**。

## 前置依赖
- IM32（回归保护）

## 子任务
- [x] 新增 `app/orchestrators/_async_utils.py`：`run_sync(fn, *args, **kwargs)` 封装 `asyncio.to_thread`
- [x] M3 `ingest`：`parse` / `embed_documents` / `vector_store.upsert` / 仓储读写改为 `await run_sync(...)`
- [x] M4 `answer_stream`：`retrieval.retrieve` 与会话仓储读写改为 `await run_sync(...)`
- [x] 复核 SQLite（`check_same_thread=False`）与 Qdrant client 线程安全，无共享可变状态问题

## 独立测试
- [x] 注入 fake 同步实现，断言 `ingest`/`answer_stream` 结果与重构前一致（行为不变）
- [x] 用“慢 fake”（`sleep`）+ `asyncio.gather`，断言两请求总耗时 < 串行之和（未阻塞事件循环）
- [x] 全程离线

## 完成标准 (DoD)
- [x] M3/M4 既有单测全绿；并发非阻塞测试通过；token 顺序与引用落库不变
