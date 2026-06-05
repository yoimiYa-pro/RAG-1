# M3 · 文档处理编排（Ingestion）

> 所属：业务编排层
> 关联：`doc/detailed-design.md` M3

## 模块目标
编排入库流程：保存文件→解析→分块→嵌入→写向量库→写元数据，支持增量与去重。

## 前置依赖
- M6/M7/M10/M11/M12 的抽象接口、M13

## 子任务
- [x] 计算文件哈希做去重判定（已存在则跳过/更新）
- [x] 调 `IFileStore.save` 保存原始文件
- [x] 调 `IDocumentParser.parse` 得到段落
- [x] 分块：`RecursiveCharacterTextSplitter`，`chunk_size=512`、`chunk_overlap=64`（可配），保留位置信息进 chunk metadata
- [x] 调 `IEmbedder.embed_documents` 批量向量化
- [x] 调 `IVectorStore.upsert` 写向量 + payload
- [x] 调 `IDocumentRepository` 写文档元数据与分块映射，状态置 `indexed`
- [x] 实现 `ingest(file) -> IngestResult{document_id, chunk_count, status}`

## 独立测试
- [x] 注入全部 fake（假解析/假嵌入/假向量库/内存仓储/假文件存储）
- [x] 喂入文本，断言各步被正确调用、chunk_count 正确、状态正确
- [x] 全程离线

## 完成标准 (DoD)
- [x] 入库编排逻辑通过离线单测
