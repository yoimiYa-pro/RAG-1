# M11 · 元数据/会话存储

> 所属：存储层
> 关联：`doc/detailed-design.md` M11、第 6.1 节

## 模块目标
用 SQLAlchemy + SQLite 持久化文档元数据、分块映射、会话与消息历史。

## 前置依赖
- M0、M13

## 子任务
- [x] 定义 SQLAlchemy 模型：`documents`、`chunks`、`sessions`、`messages`（字段见详细设计 6.1）
- [x] 初始化数据库（建表/迁移）
- [x] 实现 `IDocumentRepository`：`create_document`、`add_chunks`、`get_chunk`、`list_documents`、`delete_document`
- [x] 实现 `ISessionRepository`：`create_session`、`list_sessions`、`add_message`、`get_messages`
- [x] `citations` 以 JSON 存储

## 独立测试
- [x] 用临时/内存 SQLite，对每个 CRUD 方法单测
- [x] 断言外键与级联删除（删文档→删其分块）
- [x] 不依赖其他模块

## 完成标准 (DoD)
- [x] 两个 Repo 接口全部方法通过测试
