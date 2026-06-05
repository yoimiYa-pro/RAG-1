# M0 · 项目脚手架与共享接口契约

> 所属：跨切面基础（其他所有模块的前置）
> 关联：`doc/detailed-design.md` 第 2、3、4 节

## 模块目标
搭好项目骨架、虚拟环境、依赖、Qdrant 容器、共享抽象接口，使后续每个模块都能独立开发与测试。

## 前置依赖
- 无（最先做）

## 子任务
- [x] 初始化仓库目录结构（`backend/app/...`、`frontend/`、`docker-compose.yml`）
- [x] 创建 Python 虚拟环境（venv），禁止使用全局环境
- [x] 编写后端依赖清单（fastapi/uvicorn/pydantic/langchain 等，见详细设计第 1 节）并安装
- [x] 编写 `docker-compose.yml` 启动 `qdrant/qdrant`（端口 + 数据卷）
- [x] 定义共享数据类型（`VectorPoint`、`ScoredChunk`、`ParsedSegment`、`ChatMessage`、`DocumentMeta`、`ChunkRecord`、`SessionMeta`、`MessageRecord`）
- [x] 定义抽象接口：`IEmbedder` / `IVectorStore` / `ILLMClient` / `IDocumentParser` / `IDocumentRepository` / `ISessionRepository` / `IFileStore`
- [x] 搭建 FastAPI 入口 `main.py` 与依赖注入(DI)装配骨架
- [x] 配置 `pytest` + `pytest-asyncio`，跑通一个占位测试
- [x] 编写 README（启动方式、虚拟环境说明）

## 完成标准 (DoD)
- [x] `uvicorn` 能启动空服务并返回健康检查
- [x] `docker compose up` 能拉起 Qdrant
- [x] 抽象接口可被 import，占位测试通过
