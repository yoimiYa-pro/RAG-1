# IM15 · 调用指标与成本统计



> 所属域：D6 可观测性与运维 · 优先级：P1 · 类型：运维 · 批次：3

> 关联：`doc/improvement-detailed-design.md` §IM15；`doc/high-level-improvement.md` D6

> 默认开关：`metrics_enabled=False`（默认 OFF；采集失败 best-effort 不影响主流程）



## 模块目标

记录每次问答的 token 用量、LLM 耗时、检索命中分布，提供成本可见性。



## 前置依赖

- 与 IM17（trace id）协同



## 子任务

- [x] `config.py` 增 `metrics_enabled=False`

- [x] 新增 `app/services/metrics.py`：`CallMetric`、`IMetricsSink`(Protocol)、`LoggingMetricsSink`

- [x] `DeepSeekLLMClient.chat/chat_stream` 完成后读 usage（token）并 `sink.record`

- [x] `RetrievalService.retrieve` 记录耗时与命中数

- [x] 采集异常吞掉并 debug 日志（不影响主流程）



## 独立测试

- [x] 注入 fake sink，断言 `chat`/`retrieve` 后产生预期 `CallMetric`（op/hit_count）

- [x] token 缺失时字段 None 不报错；`metrics_enabled=False` 零开销；离线



## 完成标准 (DoD)

- [x] fake 下指标正确记录；关开关时无开销

