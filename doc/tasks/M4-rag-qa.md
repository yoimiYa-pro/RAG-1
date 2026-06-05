# M4 · RAG 问答编排

> 所属：业务编排层
> 关联：`doc/detailed-design.md` M4、第 9 节

## 模块目标
编排问答流程，产出流式答案 + 出处引用，并落库会话历史。

## 前置依赖
- M5/M8/M9/M11 的抽象接口

## 子任务
- [x] 经 M5 取该会话裁剪后的上下文
- [x] 经 M8 检索 top_k 片段
- [x] 组装提示词（系统指令 + 历史 + 编号片段 + 当前问题，见详细设计第 9 节）
- [x] 调 `ILLMClient.chat_stream` 逐 token 产出
- [x] 生成结束后经 `IDocumentRepository` 映射出处（文档名 + 位置 + 片段）
- [x] 经 M5 持久化 user/assistant 消息（assistant 附 citations）
- [x] 实现 `answer_stream(session_id, question) -> AsyncIterator[QAEvent]`（token/citations/done/error）

## 独立测试
- [x] 注入 fake LLM（固定 token 流）、fake 检索（固定片段）、内存仓储
- [x] 断言事件序列（token 流 → citations → done）与历史落库
- [x] 全程离线

## 完成标准 (DoD)
- [x] 问答编排与事件流通过离线单测
