# IM28 · 对话导出 / 分享



> 所属域：D10 交互体验 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM28



## 模块目标

导出含引用的对话为 Markdown/PDF。



## 前置依赖

- M5 会话/消息



## 子任务

- [x] 新增 `GET /api/sessions/{id}/export?format=md`

- [x] 组装消息 + 引用为 Markdown

- [x] 前端导出入口

- [ ] （待细化）PDF 格式导出



## 独立测试

- [x] 断言导出 Markdown 含消息与引用



## 完成标准 (DoD)

- [x] 可导出对话

