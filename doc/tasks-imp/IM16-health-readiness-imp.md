# IM16 · 真实健康检查（依赖探活）

> 所属域：D6 可观测性与运维 · 优先级：P1 · 类型：运维 · 批次：3
> 关联：`doc/improvement-detailed-design.md` §IM16；`doc/high-level-improvement.md` D6

## 模块目标
`/health` 保留轻量 liveness；新增 `/health/ready` 探测 Qdrant/DeepSeek/DB 真实可达性。

## 前置依赖
- IM01 `run_sync`（探测放线程池避免阻塞）

## 子任务
- [x] 新增 `GET /health/ready`，返回 `{status: ok|degraded, checks:{qdrant,deepseek,db}}`
- [x] 探测：Qdrant `get_collections()`、DB `SELECT 1`、DeepSeek 默认 `skipped`（可配浅探）
- [x] 探测带超时、异常捕获为 `error`，任一 error → 整体 `degraded`（HTTP 200）
- [x] 探测经 `run_sync` 卸载到线程池

## 独立测试
- [x] 注入 fake 依赖（ok/抛错），`httpx` 断言各分支 JSON
- [x] `/health` 仍轻量可用；离线

## 完成标准 (DoD)
- [x] ok/degraded 分支均有测试；liveness 不受影响
