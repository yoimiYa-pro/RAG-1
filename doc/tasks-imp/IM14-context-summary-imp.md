# IM14 · 上下文摘要压缩



> 所属域：D5 会话与上下文 · 优先级：P2 · 类型：新功能 · 批次：4

> 关联：`doc/improvement-detailed-design.md` §IM14（完整细化）



## 模块目标

长对话时用 LLM 压缩旧轮次为摘要，突破 token 预算并降低成本（实现已预留的 `IContextSummarizer`）。



## 前置依赖

- `conversation.py` 已预留 `IContextSummarizer`；`ILLMClient`



## 子任务

- [x] 实现 `IContextSummarizer`（用 `ILLMClient` 压缩旧轮）

- [x] `sessions` 表增 `summary` 列（含迁移）

- [x] `get_trimmed_context` 超阈值时以摘要 + 近轮替代

- [x] 配置开关与触发阈值



## 独立测试

- [x] fake summarizer，断言超阈值时旧轮被压缩为摘要、近轮保留



## 完成标准 (DoD)

- [x] 长对话上下文受控；开关可回退

