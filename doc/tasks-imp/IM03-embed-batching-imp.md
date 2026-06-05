# IM03 · 嵌入分批与限流重试

> 所属域：D1 并发与一致性 · 优先级：P1 · 类型：增强 · 批次：3
> 关联：`doc/improvement-detailed-design.md` §IM03；`doc/high-level-improvement.md` D1

## 模块目标
大文档分批嵌入，避免超批量上限/内存峰值；云端 provider 限流退避。

## 前置依赖
- IM01（避免分批仍阻塞）

## 子任务
- [x] `config.py` 增 `embedding_batch_size=32`
- [x] 新增 `embed_in_batches(embedder, texts, batch_size)`，保持顺序与 chunk 对齐
- [x] M3 `ingest` 调用分批嵌入
- [x] DashScope provider 对 429/超时做指数退避重试（复用 `invoke_with_retry` 模式）

## 独立测试
- [x] fake embedder 计数：1000 条按 batch=32 分 32 次、合并顺序正确、向量数=文本数
- [x] 离线

## 完成标准 (DoD)
- [x] 分批顺序/数量正确；与 IM01 协同线程池执行；大输入无单次超限
