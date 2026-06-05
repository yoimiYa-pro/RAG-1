# M7 · 嵌入服务（BGE）

> 所属：能力服务层
> 关联：`doc/detailed-design.md` M7

## 模块目标
本地加载 bge-m3，提供文档/查询向量化（实现 `IEmbedder`，维度 1024）。

## 前置依赖
- M0、M13（`BGE_MODEL_PATH`）

## 子任务
- [x] 选择运行后端（`FlagEmbedding` 或 `sentence-transformers`），加载 bge-m3（单例）
- [x] 实现 `embed_documents(texts) -> list[vector]`（批量）
- [x] 实现 `embed_query(text) -> vector`
- [x] 暴露 `dim`（=1024）
- [x] 查询指令前缀按模型卡配置（可选开关）

## 独立测试
- [x] 小批文本编码，断言向量长度=1024、数值有限
- [x] query 与 documents 走同一向量空间
- [x] 不依赖其他模块

## 完成标准 (DoD)
- [x] 文档与查询均能稳定产出 1024 维向量
