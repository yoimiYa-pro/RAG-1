# IM34 · 多模态（图片 / 图表理解）



> 所属域：D12 探索性 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM34（完整细化）

> 说明：探索性纲要任务，已细化并落地 MVP。



## 模块目标

配合 OCR 与视觉模型，让图片/图表/扫描件可问答。



## 前置依赖

- IM12（OCR）；M6 解析；M9 多模态消息（MVP 仅 M6 入库路径）



## 子任务

- [x] M6 接视觉模型解析图/图表（`IVisionDescriber` + PDF/图片入库）

- [ ] M9 支持多模态消息（后续扩展，MVP 未改 `ChatMessage`）

- [x] 配置开关 `multimodal_enabled=false` 默认 OFF

- [x] 模型选型：`multimodal_vision_provider=none` 默认跳过；可选 `openai_compatible`



## 独立测试

- [x] 离线：`test_im34_multimodal.py` + `_FakeVisionDescriber`

- [x] 解析子能力 `@pytest.mark.integration`（vision API 已配置时）



## 完成标准 (DoD)

- [x] 开关 ON 且注入视觉后端后，图片/无文本页内容可检索入库

- [x] 默认 OFF 全量回归不变；ruff + mypy + pytest 覆盖率 ≥90%


