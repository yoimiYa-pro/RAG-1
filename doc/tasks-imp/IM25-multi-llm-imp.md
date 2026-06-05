# IM25 · 多 LLM / 本地模型（Ollama）适配



> 所属域：D9 模型接入扩展 · 优先级：P2 · 类型：新功能 · 批次：4

> 关联：`doc/improvement-detailed-design.md` §IM25



## 模块目标

基于 `ILLMClient` 抽象增加 Ollama/本地模型适配，支持断网可用。



## 前置依赖

- 现有 `ILLMClient` 抽象



## 子任务

- [x] 新增 `OllamaLLMClient`（实现 `ILLMClient` 的 `chat`/`chat_stream`）

- [x] `config.py` 增 `llm_provider`，`dependencies.py` 按 provider 工厂注入

- [x] 流式/超时/重试与 DeepSeek 对齐（委托 `DeepSeekLLMClient` + 共用 `llm_timeout_sec`/`llm_max_retries`）



## 独立测试

- [x] 契约测试：两实现均满足 `ILLMClient`（mock ChatOpenAI）



## 完成标准 (DoD)

- [x] 可在 DeepSeek/Ollama 间切换（`LLM_PROVIDER=deepseek|ollama`）

