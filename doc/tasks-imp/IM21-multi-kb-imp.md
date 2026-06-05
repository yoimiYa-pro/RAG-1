# IM21 · 多知识库 / 标签 / 分组



> 所属域：D8 知识库组织 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM21（完整细化）

> 说明：单集合 `kb_chunks` + payload `kb_id`/`tags` 过滤；默认 OFF。



## 模块目标

文档归入不同知识库/标签，问答时选库。



## 前置依赖

- 与 IM10 过滤联动



## 子任务

- [x] `documents` 增 `kb_id`/`tags`（含迁移）

- [x] Qdrant payload 加 `kb_id`/`tags`（`multi_kb_enabled` 时写入）

- [x] 新增库/标签 CRUD API + 前端入口

- [x] 集合策略：单集合+payload 过滤；SQLite 增量迁移；历史点可 reindex 补齐



## 独立测试

- [x] fake repo/vector 断言库隔离与过滤生效



## 完成标准 (DoD)

- [x] 多库隔离与按库问答可用（开关开启后）

- [x] 默认 OFF 向后兼容；ruff + mypy strict + pytest ≥90%

