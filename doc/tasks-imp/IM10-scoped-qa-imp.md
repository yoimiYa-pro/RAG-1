# IM10 · 按文档/标签过滤问答



> 所属域：D3 检索质量 · 优先级：P2 · 类型：新功能 · 批次：4

> 关联：`doc/improvement-detailed-design.md` §IM10（完整细化）



## 模块目标

限定在选定文档/标签范围内问答与搜索（复用 `vector_store.search(filter=...)`）。



## 前置依赖

- 与 IM21（库/标签）联动可选



## 子任务

- [x] `ChatRequest`/`SearchRequest` 增 `document_ids?` / `tags?`

- [x] 编排层透传 filter 至 `RetrievalService.retrieve(filter=...)`

- [x] 前端提供选择入口（`DocumentScopeSelector`）

- [x] filter 与 IM21 标签体系对齐（payload `tags` + MatchAny，IM21 入库时写入）



## 独立测试

- [x] fake vector store 断言 filter 正确透传；API 层参数校验



## 完成标准 (DoD)

- [x] 选定范围内问答/搜索生效（`scoped_qa_enabled=True`）

