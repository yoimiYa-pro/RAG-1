# IM18 · 启动期配置校验

> 所属域：D6 可观测性与运维 · 优先级：P1 · 类型：运维 · 批次：3
> 关联：`doc/improvement-detailed-design.md` §IM18；`doc/high-level-improvement.md` D6

## 模块目标
错误配置在启动即失败并给出可操作中文提示，而非运行时才暴露。

## 前置依赖
- 无

## 子任务
- [x] `Settings` 增 `model_validator(mode="after")`：dashscope 缺 key、维度≠1024 等校验
- [x] 保留 mock/测试场景豁免（`bge_use_mock` 等不强校验）
- [x] `lifespan` 启动触发 `get_settings()`，失败中止并打印清晰错误

## 独立测试
- [x] 非法 env（dashscope 无 key / 维度≠1024）断言 `Settings()` 抛 ValueError
- [x] 合法/ mock 场景通过；用 `reset_settings()` 隔离缓存；离线

## 完成标准 (DoD)
- [x] 非法配置启动失败且信息明确；mock 场景不被误伤
