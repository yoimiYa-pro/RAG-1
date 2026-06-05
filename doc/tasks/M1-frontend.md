# M1 · 前端应用（Vue 3 + Element Plus）

> 所属：展现层
> 关联：`doc/detailed-design.md` M1、第 7 节

## 模块目标
提供网页界面：多轮对话、文档上传/管理、出处展示，支持 SSE 流式答案。

## 前置依赖
- M2 API（可先用 mock 接口并行开发）

## 子任务
- [x] 用 Vite 初始化 Vue 3 项目，集成 Element Plus
- [x] 封装 `axios` API 层与 SSE 客户端（处理 token/citations/done/error）
- [x] 对话页：消息列表、输入框、流式打字机渲染
- [x] 出处展示：答案下方列出 citations（文件名 + 位置 + 片段），可展开查看
- [x] 文档管理页：上传文件、文档列表、删除
- [x] 会话侧栏：会话列表、切换、查看历史
- [x] 基础错误提示（对接统一错误结构）

## 独立测试
- [x] 对接 mock API 验证交互（流式渲染、出处展示、上传）— SSE/position 单元测试 + CitationList 组件测试
- [x] 关键组件可做组件级测试（可选）

## 完成标准 (DoD)
- [x] 能完成"上传文档 → 提问 → 看到流式答案与出处"的完整交互
