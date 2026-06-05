# IM29 · 追问建议 / 相关问题



> 所属域：D10 交互体验 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM29（设计纲要）

> 说明：纲要级任务，实施前需细化。



## 模块目标

基于检索结果由 LLM 生成 3 个延伸问题。



## 前置依赖

- M4 问答；`ILLMClient`



## 子任务

- [x] `answer_stream` done 后用 LLM 生成 3 条建议

- [x] 随 done 事件返回建议

- [x] 前端展示可点击追问

- [x] 建议生成失败的降级



## 独立测试

- [x] fake LLM 断言返回 3 条建议



## 完成标准 (DoD)

- [x] 答案后展示可点击追问建议

