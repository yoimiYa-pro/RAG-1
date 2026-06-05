# R2 · 总结归纳（预留 · 后续）



> 所属：业务编排层（预留）

> 优先级：后续，非 MVP

> 关联：`doc/detailed-design.md` 预留模块 R2



## 模块目标

对指定文档/主题生成摘要。



## 前置依赖

- M8 检索、M9 LLM、M11 元数据



## 子任务

- [x] 编排：按文档/主题取内容（全文或检索片段）

- [x] 设计总结提示词

- [x] 调 M9 生成摘要（可流式）

- [x] 新增接口 `POST /api/summarize`

- [x] 前端总结交互（按文档/主题 → 流式摘要）



## 独立测试

- [x] 注入 fake LLM/检索，断言编排与输出

- [x] 前端 `streamSummarize` / `SummarizePanel` vitest



## 完成标准 (DoD)

- [x] 能对指定文档/主题输出摘要

