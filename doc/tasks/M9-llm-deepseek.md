# M9 · LLM 接入（DeepSeek）

> 所属：能力服务层
> 关联：`doc/detailed-design.md` M9

## 模块目标
封装 DeepSeek 对话能力，提供一次性与流式两种调用（实现 `ILLMClient`）。

## 前置依赖
- M0、M13（API Key/base_url/model）

## 子任务
- [x] 用 `langchain-openai` 的 `ChatOpenAI` 配置 `base_url`、`model=deepseek-chat`、`api_key`
- [x] 实现 `chat(messages) -> str`
- [x] 实现 `chat_stream(messages) -> AsyncIterator[str]`（逐 token）
- [x] 超时、有限次重试、异常转友好错误（交 M14）

## 独立测试
- [x] 用 monkeypatch/fake 替换底层 client，断言消息组装与流式产出顺序（离线）
- [x] 真实联网调用作为可选集成测试（标记 skip 默认）

## 完成标准 (DoD)
- [x] 流式与非流式接口均可用，离线测试通过
