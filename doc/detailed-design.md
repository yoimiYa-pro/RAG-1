# 个人知识库 RAG 系统 · 详细设计文档（Detailed Design）

> 版本：v1.0
> 日期：2026-06-04
> 关联文档：`doc/proposal.md`（需求 v1.0）、`doc/high-level-design.md`（概要设计 v1.0）
> 设计原则：模块以**接口抽象 + 依赖注入**解耦，编排层只依赖抽象接口，使每个模块都能用假实现（fake/mock）独立测试。

---

## 0. 关键技术决策汇总

| 项 | 决策 | 备注 |
| --- | --- | --- |
| RAG 框架 | **LangChain** | 用其 loaders / splitter / embeddings / vectorstore / chat model / retriever |
| 向量库运行方式 | **Docker 独立 Qdrant 服务** | 便于将来服务化 |
| 答案返回方式 | **流式输出（SSE）** | 打字机效果 |
| 嵌入模型 | **bge-m3**（向量维度 1024，余弦距离） | 中英文 + 长文本友好（推荐项） |
| 前端 UI 库 | **Element Plus** | Vue 3 |
| 生成模型 | **DeepSeek（deepseek-chat）** | OpenAI 兼容接口，`base_url=https://api.deepseek.com/v1` |
| 关系库 | **SQLite + SQLAlchemy** | 元数据与会话历史 |
| 后端 | **Python 3.11+ / FastAPI** | 异步 |

> 说明：尽管采用 LangChain，我们仍在其之上封装一层**自有抽象接口**（见第 4 节），业务编排只依赖这些接口而非 LangChain 具体类型，以满足"模块独立、可独立测试、便于替换"的要求。

---

## 1. 技术栈与依赖清单

| 类别 | 依赖（包名） | 用途 |
| --- | --- | --- |
| Web 框架 | `fastapi`, `uvicorn` | HTTP 服务与 ASGI |
| 数据校验 | `pydantic`, `pydantic-settings` | 数据模型 / 配置 |
| RAG 编排 | `langchain`, `langchain-community`, `langchain-text-splitters` | 编排、loaders、splitter |
| LLM 接入 | `langchain-openai` | 以 OpenAI 兼容方式调用 DeepSeek |
| 向量库 | `langchain-qdrant`, `qdrant-client` | Qdrant 读写 |
| 嵌入模型 | `FlagEmbedding` 或 `sentence-transformers` + `torch` | 本地加载 bge-m3 |
| 文档解析 | `pymupdf`、`python-docx`、`python-pptx`、`openpyxl`/`pandas`、`unstructured`(可选) | 多格式解析 |
| 关系库 | `sqlalchemy`, `aiosqlite` | ORM / 异步 SQLite |
| 测试 | `pytest`, `pytest-asyncio`, `httpx` | 单元/接口测试 |
| 前端 | `vue@3`, `vite`, `element-plus`, `axios`, `@microsoft/fetch-event-source`(或原生) | 前端与 SSE |

> 具体版本在实现阶段以当时最新稳定版锁定（不在设计阶段臆造版本号）。

---

## 2. 项目结构（建议）

```
RAG-1/
├── doc/
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI 入口、依赖装配(DI)
│   │   ├── config.py              # M13 配置与密钥
│   │   ├── logging_conf.py        # M14 日志
│   │   ├── api/                   # M2 接口层
│   │   │   ├── documents.py
│   │   │   ├── chat.py
│   │   │   └── sessions.py
│   │   ├── interfaces/            # 自有抽象接口(Protocol/ABC)  ★解耦核心
│   │   │   ├── embedder.py        # IEmbedder
│   │   │   ├── vector_store.py    # IVectorStore
│   │   │   ├── llm_client.py      # ILLMClient
│   │   │   ├── parser.py          # IDocumentParser
│   │   │   └── repository.py      # IDocumentRepo / ISessionRepo
│   │   ├── services/              # 能力服务层实现
│   │   │   ├── embedding_bge.py   # M7
│   │   │   ├── vector_qdrant.py   # M10
│   │   │   ├── llm_deepseek.py    # M9
│   │   │   ├── parser_langchain.py# M6
│   │   │   └── retrieval.py       # M8
│   │   ├── orchestrators/         # 业务编排层
│   │   │   ├── ingestion.py       # M3
│   │   │   ├── rag_qa.py          # M4
│   │   │   └── conversation.py    # M5
│   │   ├── repositories/          # M11 存储实现
│   │   │   ├── models.py          # SQLAlchemy 表
│   │   │   ├── document_repo.py
│   │   │   └── session_repo.py
│   │   ├── storage/               # M12 文件存储
│   │   │   └── file_store.py
│   │   └── schemas/               # API 请求/响应 DTO
│   └── tests/                     # 与模块一一对应的测试
├── frontend/                      # M1 Vue3 + Element Plus
│   ├── src/
│   │   ├── api/                   # axios 封装 + SSE
│   │   ├── views/                 # 对话页 / 文档管理页
│   │   └── components/
│   └── vite.config.ts
├── docker-compose.yml             # Qdrant 服务
└── README.md
```

---

## 3. 解耦与可测试性策略（贯穿全局）

1. **抽象接口（interfaces/）**：为每个外部能力定义协议（`typing.Protocol` 或 `abc.ABC`）：`IEmbedder`、`IVectorStore`、`ILLMClient`、`IDocumentParser`、`IDocumentRepository`、`ISessionRepository`。
2. **依赖注入**：编排层（M3/M4/M5）构造函数接收上述接口实例，不直接 import 具体实现，也不直接依赖 LangChain 类型。
3. **测试边界**：
   - **能力服务层**（M6–M10）：用真实库做集成测试，但与编排层隔离（可单测）。
   - **编排层**（M3–M5）：注入 fake 实现（内存假向量库、假 LLM 返回固定文本、假仓储），完全离线单测。
   - **接口层**（M2）：用 `httpx` + 依赖覆盖（FastAPI `app.dependency_overrides`）做接口测试，不触达真实模型与网络。
4. **效果**：任一模块可在不启动 Qdrant、不联网 DeepSeek、不加载 BGE 的情况下被独立测试。

---

## 4. 抽象接口定义

```python
# interfaces/embedder.py
class IEmbedder(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...
    @property
    def dim(self) -> int: ...

# interfaces/vector_store.py
class IVectorStore(Protocol):
    def upsert(self, points: list[VectorPoint]) -> None: ...
    def search(self, query_vector: list[float], top_k: int,
               filter: dict | None = None) -> list[ScoredChunk]: ...
    def delete_by_document(self, document_id: str) -> None: ...

# interfaces/llm_client.py
class ILLMClient(Protocol):
    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncIterator[str]: ...
    async def chat(self, messages: list[ChatMessage]) -> str: ...

# interfaces/parser.py
class IDocumentParser(Protocol):
    def supports(self, filename: str) -> bool: ...
    def parse(self, file_path: str) -> list[ParsedSegment]: ...
    # ParsedSegment = {text, position_meta(page/slide/sheet/paragraph)}

# interfaces/repository.py
class IDocumentRepository(Protocol):
    def create_document(self, meta: DocumentMeta) -> str: ...
    def add_chunks(self, document_id: str, chunks: list[ChunkRecord]) -> None: ...
    def get_chunk(self, chunk_id: str) -> ChunkRecord | None: ...
    def list_documents(self) -> list[DocumentMeta]: ...
    def delete_document(self, document_id: str) -> None: ...

class ISessionRepository(Protocol):
    def create_session(self, title: str | None) -> str: ...
    def list_sessions(self) -> list[SessionMeta]: ...
    def add_message(self, session_id: str, msg: MessageRecord) -> str: ...
    def get_messages(self, session_id: str) -> list[MessageRecord]: ...
```

---

## 5. 模块详细设计

> 每个模块包含：职责、接口、关键逻辑、依赖、独立测试方法。

### M6 文档解析服务（services/parser_langchain.py）
- **职责**：按扩展名分派到对应解析器，统一输出 `ParsedSegment` 列表（文本 + 位置信息）。
- **实现**：基于 LangChain loaders —— PDF: `PyMuPDFLoader`（保留 `page`）；docx: `Docx2txtLoader`/`python-docx`（段落序号）；pptx: `UnstructuredPowerPointLoader`/`python-pptx`（slide 序号）；xlsx: `pandas`/`openpyxl`（sheet + 行区间）；md/txt: `TextLoader`。
- **位置信息粒度（MVP）**：PDF→页码；PPT→幻灯片序号；Excel→sheet 名+行范围；Word/MD→段落/标题序号；txt→字符偏移。
- **依赖**：仅文件路径，无外部网络。
- **独立测试**：准备各格式样例小文件，断言解析段数与位置信息字段存在；不依赖其他模块。

### M7 嵌入服务（services/embedding_bge.py，实现 IEmbedder）
- **职责**：加载本地 `bge-m3`，提供文档/查询向量化；维度 1024。
- **关键点**：模型单例加载（启动时一次）；批量编码；`embed_query` 与 `embed_documents` 走同一模型保证向量空间一致；bge 推荐对 query 可加指令前缀（按模型卡配置，做成可选）。
- **依赖**：本地模型文件（M13 提供路径）。
- **独立测试**：小批文本 → 断言返回向量长度=1024、数值有限；可用极小模型或缓存夹具加速。

### M8 检索服务（services/retrieval.py）
- **职责**：`retrieve(query, top_k)` —— 调 `IEmbedder.embed_query` → 调 `IVectorStore.search` → 返回 `ScoredChunk` 列表。预留 rerank 扩展点（接口位 `IReranker`，MVP 不实现）。
- **默认参数**：`top_k=5`（可配置）；相似度阈值可选过滤。
- **依赖**：`IEmbedder`、`IVectorStore`（均为抽象，注入）。
- **独立测试**：注入 fake embedder（返回定长向量）与 fake vector store（返回预置片段），断言检索编排逻辑、top_k 透传、结果排序，全程离线。

### M9 LLM 接入（services/llm_deepseek.py，实现 ILLMClient）
- **职责**：封装 DeepSeek（经 `langchain-openai` 的 `ChatOpenAI`，设置 `base_url`、`model=deepseek-chat`、`api_key`）。提供 `chat`（一次性）与 `chat_stream`（异步流）。
- **健壮性**：超时、有限次重试、网络异常转友好错误（交 M14）。
- **依赖**：M13（API Key、base_url、模型名）。
- **独立测试**：用 fake/monkeypatch 替换底层 client，断言消息组装与流式产出；真实联网测试单独标记为可选集成测试。

### M10 向量存储（services/vector_qdrant.py，实现 IVectorStore）
- **职责**：管理 Qdrant 集合 `kb_chunks`（维度 1024、Cosine），实现 upsert/search/delete_by_document。
- **集合配置**：启动时若集合不存在则创建。`delete_by_document` 用 payload 过滤 `document_id` 删除（支撑重索引/删除）。
- **依赖**：Qdrant 服务（Docker）、M13（连接配置）。
- **独立测试**：用 `qdrant-client` 的内存模式（`:memory:`）做集成测试，无需 Docker；编排层测试则注入 fake。

### M3 文档处理编排（orchestrators/ingestion.py）
- **职责**：编排入库流程。
- **流程**：
  1. 计算文件哈希做去重判定（同 hash 已存在则跳过或更新）；
  2. `IFileStore.save` 保存原始文件；
  3. `IDocumentParser.parse` → 段落；
  4. 文本分块：LangChain `RecursiveCharacterTextSplitter`，默认 `chunk_size=512`、`chunk_overlap=64`（中文按字符，参数可配），保留来源段的位置信息进 chunk metadata；
  5. `IEmbedder.embed_documents` 批量向量化；
  6. `IVectorStore.upsert`（向量 + payload）；
  7. `IDocumentRepository` 写文档元数据与分块映射；状态置 `indexed`。
- **接口**：`async ingest(file) -> IngestResult{document_id, chunk_count, status}`。
- **依赖**：`IDocumentParser`、`IEmbedder`、`IVectorStore`、`IDocumentRepository`、`IFileStore`（全抽象注入）。
- **独立测试**：注入全 fake，喂入一段文本，断言"解析→分块→嵌入→写库"各步被正确调用、返回的 chunk_count 正确；完全离线、可重复。

### M4 RAG 问答编排（orchestrators/rag_qa.py）
- **职责**：编排问答流程并产出**流式**答案 + 出处。
- **流程**：
  1. 经 M5 取该会话上下文（裁剪后）；
  2. 经 M8 检索 top_k 片段；
  3. 组装提示词（见 5.x 提示词模板）：系统指令 + 历史上下文 + 检索片段（含编号）+ 当前问题；
  4. `ILLMClient.chat_stream` 逐 token 产出（供 SSE）；
  5. 生成完成后，依据检索片段经 `IDocumentRepository` 映射出"文档名+位置+片段内容"组装**出处列表**；
  6. 经 M5 持久化本轮 user/assistant 消息（assistant 消息附 citations）。
- **接口**：`async answer_stream(session_id, question) -> AsyncIterator[QAEvent]`，`QAEvent` 含 `token` / `citations` / `done` / `error`。
- **依赖**：`ISessionRepository`、检索服务、`ILLMClient`、`IDocumentRepository`。
- **独立测试**：注入 fake LLM（产出固定 token 流）、fake 检索（固定片段）、内存仓储，断言事件序列（先 token 流、后 citations、最后 done）与历史落库。

### M5 会话管理（orchestrators/conversation.py）
- **职责**：会话与多轮上下文。创建/列出会话、追加消息、读取历史；为 M4 提供**上下文裁剪**（MVP 策略：保留最近 N 轮且总长不超过 token 预算，超出则丢弃最旧；预留"摘要式压缩"扩展位）。
- **依赖**：`ISessionRepository`。
- **独立测试**：内存仓储注入，断言裁剪策略（超出预算时的取舍）、消息读写顺序。

### M11 元数据/会话存储（repositories/，实现两个 Repo 接口）
- **职责**：SQLAlchemy + SQLite 持久化（见第 6 节表结构）。
- **独立测试**：用临时 SQLite 文件或内存库，对每个 CRUD 方法单测。

### M12 文件存储（storage/file_store.py，实现 IFileStore）
- **职责**：把上传文件落到本地目录（按 document_id 命名），提供读取路径。
- **独立测试**：临时目录写读校验。

### M2 接口层（api/）
- **职责**：定义 REST + SSE 端点（见第 7 节），做 DTO 校验，调用编排层。
- **独立测试**：`httpx` + `dependency_overrides` 注入 fake 编排器，断言状态码、响应结构、SSE 事件格式，无需真实模型。

### M13 配置（config.py）
- 用 `pydantic-settings` 从 `.env` 读取：`DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL`、`BGE_MODEL_PATH`、`QDRANT_URL`、`SQLITE_URL`、`FILE_STORE_DIR`、`CHUNK_SIZE`、`CHUNK_OVERLAP`、`TOP_K`、`MAX_CONTEXT_TURNS` 等。密钥不入库代码。

### M14 日志与错误处理（logging_conf.py + 统一异常处理器）
- 统一日志格式；FastAPI 全局异常处理器把内部异常映射为统一错误响应（见 7.4）；外部依赖错误（网络/模型/库）转友好提示。

### 预留模块（R1–R4）
- **R1 搜索**：直接调 M8 返回片段列表（新增 `POST /api/search`）。
- **R2 总结 / R3 写作**：编排"检索 + 特定提示词 + M9"。
- **R4 知识库管理**：基于 M10/M11/M12 实现列表/删除/重索引（部分接口已在 M2 预留）。
- 均不改动能力服务层与存储层接口。

---

## 6. 数据模型设计

### 6.1 关系库（SQLite）表结构

**documents**
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT(PK) | 文档ID（UUID） |
| filename | TEXT | 原始文件名 |
| file_type | TEXT | pdf/docx/pptx/xlsx/md/txt |
| file_path | TEXT | 原始文件存储路径 |
| file_hash | TEXT | 内容哈希（去重） |
| status | TEXT | pending/indexing/indexed/failed |
| chunk_count | INTEGER | 分块数 |
| created_at / updated_at | DATETIME | 时间戳 |

**chunks**
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT(PK) | 分块ID（同时作为 Qdrant point id） |
| document_id | TEXT(FK) | 所属文档 |
| chunk_index | INTEGER | 文档内序号 |
| content | TEXT | 分块文本（用于出处展示） |
| position_meta | JSON | 页码/幻灯片/sheet+行/段落等 |

**sessions**
| id(PK) | title | created_at | updated_at |

**messages**
| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT(PK) | 消息ID |
| session_id | TEXT(FK) | 所属会话 |
| role | TEXT | user/assistant |
| content | TEXT | 消息内容 |
| citations | JSON(nullable) | assistant 消息的出处列表 |
| created_at | DATETIME | 时间戳 |

### 6.2 Qdrant 集合
- 集合名：`kb_chunks`；向量维度：`1024`；距离：`Cosine`。
- **payload**：`chunk_id`、`document_id`、`filename`、`position_meta`、`content`（冗余存一份便于检索直接返回）。
- point id 采用 `chunk_id`，保证与关系库一致、可按 `document_id` 过滤删除。

---

## 7. API 设计

> 前缀 `/api`。请求/响应均 JSON（上传为 multipart）。下为概览，字段细节实现阶段最终定。

### 7.1 文档
- `POST /api/documents`（multipart 上传单文件）→ `200 {document_id, filename, chunk_count, status}`
- `GET /api/documents` → `200 [{document_id, filename, file_type, status, chunk_count, created_at}]`
- `DELETE /api/documents/{document_id}` → `200 {deleted: true}`（删 Qdrant + 关系库 + 文件）

### 7.2 会话
- `POST /api/sessions` `{title?}` → `{session_id, title}`
- `GET /api/sessions` → `[{session_id, title, updated_at}]`
- `GET /api/sessions/{session_id}/messages` → `[{role, content, citations?, created_at}]`

### 7.3 问答（SSE 流式）
- `POST /api/chat` `{session_id, question}`，响应 `text/event-stream`：
  - `event: token` `data: {"delta": "部分文本"}`（多次）
  - `event: citations` `data: {"citations": [{document_id, filename, position_meta, snippet}]}`（生成结束后一次）
  - `event: done` `data: {"message_id": "..."}`
  - `event: error` `data: {"code": "...", "message": "..."}`

### 7.4 统一错误结构
```json
{ "code": "string", "message": "用户可读信息", "detail": "可选调试信息" }
```

---

## 8. 核心流程时序

### 8.1 入库
```
前端 →POST /api/documents→ M2 →M3.ingest→
   M12 存文件 → M6 解析 → 分块 → M7 嵌入 → M10 upsert → M11 写元数据/分块
→ 返回 {document_id, chunk_count, status=indexed}
```

### 8.2 问答（流式）
```
前端 →POST /api/chat (SSE)→ M2 →M4.answer_stream→
   M5 取上下文 → M8 检索(M7 向量化→M10 搜索) → 组装提示词 →
   M9 chat_stream ──逐token──▶ SSE event:token
   结束 → M11 片段映射出处 → SSE event:citations → M5 落库 → SSE event:done
```

---

## 9. 提示词模板（MVP 基线）
```
[System] 你是基于用户私有知识库的问答助手。仅依据"参考片段"回答；
         若片段不足以回答，请明确说明未找到依据，不要编造。回答使用中文。
[History] 最近 N 轮对话（裁剪后）
[Context] 参考片段：
  [1] (来源: 文件A 第3页) ...片段文本...
  [2] (来源: 文件B sheet1 行5-8) ...片段文本...
[User] 当前问题
```
- 出处编号与检索片段一一对应，便于前端将答案中引用与 citations 列表关联展示。

---

## 10. 测试策略总览

| 层 | 测试类型 | 依赖处理 |
| --- | --- | --- |
| 能力服务层（M6–M10） | 集成测试 | 真实库；Qdrant 用内存模式、LLM 联网测试标记为可选 |
| 编排层（M3–M5） | 单元测试 | 注入 fake（假嵌入/假向量库/假LLM/内存仓储），完全离线 |
| 存储层（M11/M12） | 单元测试 | 临时 SQLite / 临时目录 |
| 接口层（M2） | 接口测试 | `httpx` + `dependency_overrides` 注入 fake 编排器 |
| 端到端 | 冒烟测试（可选） | 启动 Qdrant + 配置 DeepSeek Key，跑通入库与问答 |

- 测试框架：`pytest` + `pytest-asyncio`；目标：每个模块都能在不依赖其他真实模块的前提下通过测试。

---

## 11. 部署方案

- **Qdrant**：`docker-compose.yml` 启动官方 `qdrant/qdrant` 镜像，映射端口与本地数据卷。
- **后端**：创建虚拟环境（venv）安装依赖；首次运行下载 bge-m3 模型到 `BGE_MODEL_PATH`；`uvicorn app.main:app` 启动；通过 `.env` 提供 DeepSeek Key 等配置。
- **前端**：`npm install` → 开发 `vite dev`，生产 `vite build`；通过 `axios` + SSE 访问后端 `/api`。
- **环境约束**：遵循"使用虚拟环境、禁止全局环境"的工程规范。

---

## 12. 待开发阶段最终确认/未决项

- bge-m3 的运行后端选择（`FlagEmbedding` vs `sentence-transformers`）与是否启用 GPU；
- 上传文件大小上限与超大文件的分批处理；
- 文档去重策略细节（同名不同内容、同内容不同名的处理）；
- 上下文 token 预算的具体数值与裁剪/摘要阈值；
- DeepSeek 速率限制与重试退避参数；
- 前端答案内"引用角标"与 citations 的具体关联展示方式。
```
