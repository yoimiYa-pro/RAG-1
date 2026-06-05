# IM17 · 请求级 trace id

> 所属域：D6 可观测性与运维 · 优先级：P1 · 类型：运维 · 批次：3
> 关联：`doc/improvement-detailed-design.md` §IM17；`doc/high-level-improvement.md` D6

## 模块目标
为每次请求（含 SSE）生成贯穿日志的 trace id，并通过响应头回传。

## 前置依赖
- 无（IM15 受益）

## 子任务
- [x] 新增 `app/api/trace.py`：`trace_id_var: ContextVar` + `TraceMiddleware`
- [x] 中间件：取 `X-Request-Id` 或生成短 id，设置 contextvar，响应头回写
- [x] `configure_logging` format 增 `%(trace_id)s`，用 `logging.Filter` 注入
- [x] `main.py` 注册中间件

## 独立测试
- [x] `httpx` 断言响应头含 `X-Request-Id`；传入自定义 id 被沿用
- [x] 日志 filter 注入值单测；SSE 路径同样生效；离线

## 完成标准 (DoD)
- [x] 响应头与日志均含 trace id
