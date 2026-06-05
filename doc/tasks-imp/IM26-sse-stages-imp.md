# IM26 · SSE 阶段事件（检索中 / 生成中）



> 所属域：D10 交互体验 · 优先级：P2 · 类型：新功能 · 批次：4

> 关联：`doc/improvement-detailed-design.md` §IM26

> 说明：`QAEvent` 的 `stage` 字段与枚举已在共享变更 §1.1 预留。



## 模块目标

问答流中增加阶段事件（retrieving/generating），前端展示进度缓解等待。



## 前置依赖

- 共享变更 `QAEventType` 增 `stage`、`QAEvent.stage`（§1.1）



## 子任务

- [x] `answer_stream` 在检索前/生成前 `yield QAEvent(event="stage", stage=...)`

- [x] `format_sse_event` 支持 `stage` 事件序列化

- [x] 前端按 stage 显示进度；未知事件忽略

- [x] summarize/write 流暂不发射阶段事件（文档约定，后续按需）



## 独立测试

- [x] 断言事件序列 `stage→token→citations→done`（`test_im26_sse_stages.py`）



## 完成标准 (DoD)

- [x] 阶段事件正确下发并被前端展示（`SSE_STAGE_EVENTS_ENABLED=true` 启用）


