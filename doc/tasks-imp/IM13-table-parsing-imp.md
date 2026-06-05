# IM13 · 表格 / PPT 结构化解析



> 所属域：D4 解析与分块 · 优先级：P3 · 类型：增强 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM13

> 状态：**已完成**（2026-06-05）



## 模块目标

xlsx/pptx 表格转 Markdown 表格保留行列语义，记录更细定位（合并区间）。



## 前置依赖

- 建议在 IM11 后叠加



## 子任务

- [x] xlsx 行列转 Markdown 表格

- [x] pptx 表格形状结构化

- [x] `position_meta` 记录合并/区间

- [ ] （待细化）超大表格的分块策略（已实现按 100 行分块，未单独验收）



## 独立测试

- [x] 样例表格断言输出 Markdown 表格结构与定位



## 完成标准 (DoD)

- [x] 复杂表格问答效果改善（结构化 Markdown + 定位元数据）

- [x] `structured_table_parsing_enabled=False` 默认；ruff + mypy + pytest ≥90%


