# IM33 · 知识图谱视图



> 所属域：D12 探索性 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM33



## 模块目标

从文档 chunk 规则抽取实体与共现关系，API 返回 nodes/edges JSON，前端可选简图展示。



## 前置依赖

- M6 解析；M11 存储



## 子任务

- [x] 实体/关系抽取（规则，无 LLM 默认）

- [x] 请求时构图（MVP 无独立关系表）

- [x] 前端图谱可视化（SVG + 边表）

- [x] 规模控制（max_nodes/edges/chunks_per_document）



## 独立测试

- [x] 抽取与构图函数单测

- [x] API / features 开关 httpx 测试

- [x] 前端 KnowledgeGraphPanel vitest



## 完成标准 (DoD)

- [x] 开关 ON 可展示文档–实体关系简图

- [x] 默认 OFF；ruff、mypy --strict backend/app、pytest 覆盖率 ≥90%

