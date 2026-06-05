# M2 · API 接口层

> 所属：接口层
> 关联：`doc/detailed-design.md` M2、第 7 节

## 模块目标
提供 REST + SSE 端点，做 DTO 校验并调用编排层。

## 前置依赖
- M3/M4/M5 编排层、M14 错误处理

## 子任务
- [x] 定义请求/响应 DTO（pydantic schemas）
- [x] 文档：`POST /api/documents`（multipart）、`GET /api/documents`、`DELETE /api/documents/{id}`
- [x] 会话：`POST /api/sessions`、`GET /api/sessions`、`GET /api/sessions/{id}/messages`
- [x] 问答：`POST /api/chat`（`text/event-stream`，事件 token/citations/done/error）
- [x] 接入统一错误结构（M14）
- [x] 配置 CORS（供前端访问）

## 独立测试
- [x] 用 `httpx` + `app.dependency_overrides` 注入 fake 编排器
- [x] 断言状态码、响应结构、SSE 事件格式
- [x] 不触达真实模型/网络

## 完成标准 (DoD)
- [x] 所有端点接口测试通过
