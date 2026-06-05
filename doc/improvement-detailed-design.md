# 个人知识库 RAG 系统 · 改进详细设计文档（Improvement Detailed Design）

> 版本：v1.0 · 日期：2026-06-04
> 输入：`doc/high-level-improvement.md`（改进概要设计 v1.0）
> 关联：`doc/detailed-design.md`（原详细设计 v1.0）、`doc/improvement-plan.md`、现有后端代码（`backend/app/`）
> 设计原则：每个改进模块（IM）以**接口抽象 + 依赖注入**接入，给出明确的依赖边界与 fake/mock 替身，**可脱离 Qdrant / DeepSeek / 真实模型独立测试**。

---

## 0. 文档说明与覆盖范围

| 分层 | 覆盖 IM | 粒度 |
| --- | --- | --- |
| **完整详细设计**（P0+P1+P2 批次 4 已细化） | IM32、IM01、IM02、IM19、IM06、IM07、IM08、IM31、IM05、IM15、IM16、IM17、IM18、IM03、IM20、**IM09**、**IM10**、**IM11**、**IM14** | 接口签名 + 数据/DDL + API 契约 + 配置 + 错误处理 + 独立测试方案 + DoD |
| **设计纲要**（P2/P3，批次 4–5） | IM22–IM30 | 接口/数据变更要点 + 独立测试方向 |
| **完整详细设计**（批次 5 已细化） | **IM33**、**IM34** | 见 §IM33、§IM34 |
| **完整详细设计**（批次 5 已细化） | **IM04**、**IM12**、**IM13**、**IM21**、**IM22**、**IM23**、**IM24** | 见 §IM04、§IM12、§IM13、§IM21、§IM22、§IM23、§IM24 |

> 完整设计部分的代码片段为**目标设计（建议实现）**，非现有代码摘录；落地时以此为骨架并补单测。

---

## 1. 全局约定与共享变更

所有改进共享以下基础变更，单独成节以避免在各 IM 重复。各 IM 仅引用本节条目。

### 1.1 共享数据类型增补（`app/schemas/types.py`）

```python
# ScoredChunk 增加可选重排分（IM06），向后兼容默认 None
class ScoredChunk(BaseModel):
    chunk_id: str
    document_id: str
    content: str
    score: float                       # 召回相似度（向量/混合）
    rerank_score: float | None = None  # IM06：精排分，未重排时为 None
    filename: str | None = None
    position_meta: dict[str, Any] = Field(default_factory=dict)

# Citation 增加编号，用于“答案↔出处”对齐（IM08）
class Citation(BaseModel):
    index: int            # IM08：从 1 开始的引用编号，对应 prompt 中 [n]
    document_id: str
    filename: str
    position_meta: dict[str, Any] = Field(default_factory=dict)
    snippet: str
    cited: bool = True    # IM08：是否被答案真正引用（默认 True 兼容旧行为）

# QAEvent 增加 stage 事件类型（IM26，P2 但事件枚举提前预留以稳定协议）
QAEventType = Literal["stage", "token", "citations", "done", "error"]

class QAEvent(BaseModel):
    event: QAEventType
    stage: str | None = None          # IM26：retrieving / generating / done
    delta: str | None = None
    citations: list[Citation] | None = None
    cited_indices: list[int] | None = None   # IM08：答案命中的引用编号
    message_id: str | None = None
    session_title: str | None = None
    content: str | None = None
    code: str | None = None
    message: str | None = None
```

> 兼容性：新增字段均有默认值，旧序列化/前端不传不受影响；`QAEventType` 增枚举值，前端按未知事件忽略即可。

### 1.2 错误码增补（`app/exceptions.py`）

| 异常类 | code | HTTP | 触发场景 | 来源 IM |
| --- | --- | --- | --- | --- |
| `PayloadTooLargeError` | `payload_too_large` | 413 | 上传超过大小上限 | IM19 |
| `UnsupportedMediaTypeError` | `unsupported_media_type` | 415 | MIME 校验未通过 | IM19 |
| `UnauthorizedError` | `unauthorized` | 401 | 鉴权开启且 token 缺失/错误 | IM20 |
| `RateLimitedError` | `rate_limited` | 429 | 超过速率限制 | IM20 |

```python
class PayloadTooLargeError(AppError):
    def __init__(self, message: str = "文件超过大小上限", *, detail: str | None = None) -> None:
        super().__init__("payload_too_large", message, status_code=413, detail=detail)

class UnsupportedMediaTypeError(AppError):
    def __init__(self, message: str = "不支持的文件类型", *, detail: str | None = None) -> None:
        super().__init__("unsupported_media_type", message, status_code=415, detail=detail)

class UnauthorizedError(AppError):
    def __init__(self, message: str = "未授权", *, detail: str | None = None) -> None:
        super().__init__("unauthorized", message, status_code=401, detail=detail)

class RateLimitedError(AppError):
    def __init__(self, message: str = "请求过于频繁，请稍后重试", *, detail: str | None = None) -> None:
        super().__init__("rate_limited", message, status_code=429, detail=detail)
```

> 现有全局处理器 `register_exception_handlers` 已统一映射 `AppError`，新异常自动适配，无需改处理器。

### 1.3 配置项增补（`app/config.py: Settings`）

| 字段 | 默认值 | 说明 | IM |
| --- | --- | --- | --- |
| `embedding_batch_size` | `32` | 嵌入分批大小 | IM03 |
| `rerank_enabled` | `False` | 是否启用重排 | IM06 |
| `rerank_model_path` | `"BAAI/bge-reranker-v2-m3"` | 重排模型 | IM06 |
| `retrieve_candidate_k` | `20` | 重排前召回候选数 | IM06 |
| `hybrid_search_enabled` | `False` | 是否启用 dense+sparse 混合 | IM06 |
| `score_threshold` | `0.0` | 相似度阈值（0 表示不过滤，保守默认） | IM07 |
| `query_rewrite_enabled` | `False` | 是否启用查询改写 / 多路召回 | IM09 |
| `query_rewrite_mode` | `"multi_query"` | `multi_query` / `hyde` / `both` | IM09 |
| `query_rewrite_max_queries` | `3` | Multi-Query 最多生成的改写条数 | IM09 |
| `scoped_qa_enabled` | `False` | 是否启用按文档/标签限定检索范围 | IM10 |
| `chinese_chunking_enabled` | `False` | 中文标点优先切分（`RecursiveCharacterTextSplitter` separators） | IM11 |
| `markdown_structure_chunking_enabled` | `False` | Markdown 按标题层级切分并保留标题前缀 | IM11 |
| `context_summary_enabled` | `False` | 长对话超阈值时用 LLM 压缩旧轮为摘要 | IM14 |
| `context_summary_keep_recent_turns` | `4` | 摘要模式下保留的最近完整轮数 | IM14 |
| `llm_provider` | `"deepseek"` | LLM 后端：`deepseek` / `ollama` | IM25 |
| `llm_timeout_sec` | `60.0` | LLM HTTP 超时（秒） | IM25 |
| `llm_max_retries` | `3` | LLM 瞬态错误重试次数 | IM25 |
| `ollama_base_url` | `"http://localhost:11434/v1"` | Ollama OpenAI 兼容端点 | IM25 |
| `ollama_model` | `"llama3.2"` | Ollama 模型名 | IM25 |
| `sse_stage_events_enabled` | `False` | 问答 SSE 是否下发 retrieving/generating 阶段事件 | IM26 |
| `metrics_enabled` | `True` | 是否记录调用指标 | IM15 |
| `max_upload_size_mb` | `50` | 上传大小上限 | IM19 |
| `allowed_upload_mime` | 见下 | 允许的 MIME 白名单 | IM19 |
| `auth_enabled` | `False` | 是否启用鉴权 | IM20 |
| `auth_token` | `""` | 简单 Bearer token | IM20 |
| `rate_limit_per_minute` | `0` | 每分钟请求上限（0=不限） | IM20 |

> 默认值刻意保守（重排/混合/鉴权默认关闭、阈值=0、限流=0），确保**改动可灰度、默认不改变现有行为**。

### 1.4 解耦与可测试性总策略（沿用原 detailed-design 第 3 节）

1. 新能力一律先定义**抽象接口**（`interfaces/`），编排层只依赖接口。
2. 每个改进模块提供**fake 替身**用于离线单测；涉及外部服务（Qdrant/DeepSeek/重排模型）的真实实现走 `@pytest.mark.integration`，默认可跳过（IM32 使其在 CI 可控运行）。
3. **测试隔离矩阵**见第 4 章。

---

## 2. P0 / P1 改进模块详细设计

> 统一小节模板：① 目标 ② 接口/签名变更 ③ 数据/DDL ④ 处理流程 ⑤ 配置/错误 ⑥ 独立测试方案 ⑦ DoD ⑧ 依赖与回退。

### IM32 集成测试默认可运行化（批次 0 · P1 · 质量基座）

**① 目标**：让依赖 Qdrant/LLM 的测试在本地与 CI 可稳定运行或可控跳过，为后续高风险改动（IM01/IM02/IM06）提供回归保护。

**② 接口/签名变更**：无生产代码接口变更，仅测试基础设施。

**③ 数据/DDL**：无。

**④ 处理流程 / 测试基础设施设计**：
- `pyproject.toml` 注册 marker：`integration`、`e2e`（e2e 已有）。
- `backend/tests/conftest.py` 增加 fixtures：
  - `qdrant_memory`：返回 `QdrantVectorStore(url=":memory:")`，无需 Docker。
  - `qdrant_service`：连真实 Qdrant，未就绪则 `pytest.skip`。
  - `fake_llm`：固定回答的 `ILLMClient` 实现（已在 e2e 思路中存在，统一收敛到 conftest）。
- 运行策略：默认 `pytest`（跳过 integration）；`pytest -m integration` 显式跑集成；CI 用 service container 起 Qdrant。

**⑤ 配置/错误**：无。

**⑥ 独立测试方案**：本模块本身即“测试能力”，自检标准为：`pytest`（默认）全绿且 integration 用例在有依赖时可被 `-m integration` 触发。

**⑦ DoD**：默认 `pytest` 全绿；`pytest -m integration` 在本地起 Qdrant 后全绿；文档化运行方式。

**⑧ 依赖与回退**：无前置依赖；建议**最先实施**。

---

### IM01 同步调用异步化（批次 1 · P0 · 修复）

**① 目标**：消除 `async` 编排中直接调用同步密集操作（解析/嵌入/向量/仓储 IO）造成的事件循环阻塞。

**② 接口/签名变更**：**采用两阶段，本期落地阶段 A（不改接口签名）**。
- 阶段 A（本期）：编排层将同步调用用线程池卸载，**抽象接口签名保持不变**，可测试性与替身完全复用。新增内部工具：

```python
# app/orchestrators/_async_utils.py
from typing import TypeVar, Callable
import asyncio
T = TypeVar("T")

async def run_sync(fn: Callable[..., T], *args, **kwargs) -> T:
    """Offload a blocking call to the default thread pool."""
    return await asyncio.to_thread(fn, *args, **kwargs)
```

- M3 `ingest` 中：`parse` / `embed_documents` / `vector_store.upsert` / 仓储读写改为 `await run_sync(...)`。
- M4 `answer_stream` 中：`retrieval.retrieve` 改为 `await run_sync(self._retrieval.retrieve, question, top_k=...)`；会话仓储读写同理。
- 阶段 B（后续，单独立项）：迁移 `AsyncQdrantClient` + `aiosqlite`，接口改 `async def`，届时更新本设计。

**③ 数据/DDL**：无。

**④ 处理流程**：调用拓扑不变，仅执行模型由“阻塞”变“线程池卸载”。注意 `RetrievalService`/仓储为同步对象，线程安全性：SQLite 引擎已设 `check_same_thread=False`（见 `database.py`），Qdrant client 线程安全；BGE/embedder 推理可并发但受 GIL/模型内部锁限制，线程池可接受。

**⑤ 配置/错误**：无新增；异常透传不变。

**⑥ 独立测试方案**：
- 注入 fake 同步实现（fake embedder/vector/repo），单测验证 `ingest` / `answer_stream` 结果与重构前一致（行为不变）。
- 并发性测试：用一个“慢 fake”（`time.sleep` 模拟）验证在 `asyncio.gather` 下两个请求总耗时 < 串行耗时之和（证明未阻塞事件循环）。
- 全部离线，无需外部服务。

**⑦ DoD**：现有 M3/M4 单测全绿；新增并发非阻塞测试通过；`answer_stream` token 顺序与引用落库不变。

**⑧ 依赖与回退**：依赖 IM32（回归保护）。回退：移除 `run_sync` 包裹即恢复原行为，风险低。

---

### IM02 入库事务性与失败补偿（批次 1 · P0 · 修复）

**① 目标**：避免 `vector_store.upsert` 成功但 `add_chunks` 失败导致的“孤儿向量”。

**② 接口/签名变更**：无接口变更，调整 `IngestionOrchestrator.ingest` 内部错误处理。

**③ 数据/DDL**：无（沿用 `documents.status`：`indexing/indexed/failed`）。

**④ 处理流程**（核心补偿逻辑）：

```python
try:
    self._vector_store.upsert(vector_points)   # 步骤①
    try:
        self._document_repo.add_chunks(document_id, chunk_records)  # 步骤②
    except Exception:
        # 补偿：回滚已写入的向量，保证一致性
        self._vector_store.delete_by_document(document_id)
        raise
    self._document_repo.update_document(indexed_meta)  # 步骤③ 置 indexed
except AppError:
    self._mark_failed(document_id)
    raise
except Exception as exc:
    self._mark_failed(document_id)
    raise ExternalServiceError(message="文档入库失败，请稍后重试", detail=str(exc)) from exc
```

- `_mark_failed` 额外调用 `vector_store.delete_by_document(document_id)` 做兜底清理。
- 重索引路径 `_prepare_reindex` 已先 `delete_by_document`，天然幂等，无需改。

**⑤ 配置/错误**：复用 `ExternalServiceError`。

**⑥ 独立测试方案**：
- fake vector store 记录 `upsert`/`delete_by_document` 调用；fake repo 在 `add_chunks` 抛异常。
- 断言：入库失败后 `delete_by_document(document_id)` 被调用一次、文档状态=`failed`、向量集合中该文档无残留。
- 离线、无外部依赖。

**⑦ DoD**：注入“add_chunks 失败”场景后无孤儿向量；正常路径回归不变。

**⑧ 依赖与回退**：可与 IM01 同批；独立可回退（去掉补偿调用即旧行为）。

---

### IM19 上传大小 / MIME 校验（批次 1 · P0 · 安全）

**① 目标**：防止超大文件 OOM 与扩展名伪造。

**② 接口/签名变更**：`api/documents.py: upload_document` 增加前置校验；新增校验工具：

```python
# app/api/upload_guard.py
ALLOWED_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/markdown", "text/plain", "application/octet-stream",  # 兼容部分浏览器
}

async def read_with_limit(file: UploadFile, max_bytes: int) -> bytes:
    """Read upload streaming with a hard size cap (raise PayloadTooLargeError)."""
    chunks, total = [], 0
    while data := await file.read(1 << 20):  # 1MB/块
        total += len(data)
        if total > max_bytes:
            raise PayloadTooLargeError(detail=f">{max_bytes} bytes")
        chunks.append(data)
    return b"".join(chunks)
```

- 流程：先校验 `content_type ∈ ALLOWED_MIME`（否则 `UnsupportedMediaTypeError`）→ `read_with_limit` 流式读取 → 交 `ingest`（其内部仍按扩展名 `parser.supports` 二次校验，双保险）。

**③ 数据/DDL**：无。

**④ 处理流程**：见上。`max_bytes = settings.max_upload_size_mb * 1024 * 1024`。

**⑤ 配置/错误**：`max_upload_size_mb`、`allowed_upload_mime`；错误码 413/415。

**⑥ 独立测试方案**（`httpx` + `dependency_overrides`，离线）：
- 超限文件 → 413 `payload_too_large`。
- 错误 MIME（如 `image/png`）→ 415 `unsupported_media_type`。
- 合法文件 → 200，正常进入 ingest（ingest 用 fake orchestrator）。

**⑦ DoD**：三类用例通过；正常上传回归不变。

**⑧ 依赖与回退**：独立；回退即移除前置校验。

---

### IM06 重排 + 混合检索（批次 2 · P1 · 增强）

**① 目标**：召回更全、精排更准，提升答案正确性。

**② 接口/签名变更**：
- 实现既有 `IReranker`（`interfaces/reranker.py` 已定义 `rerank(query, chunks)`），新增服务：

```python
# app/services/reranker_bge.py
class BgeReranker:                      # 实现 IReranker
    def __init__(self, model_path: str, *, use_mock: bool = False) -> None: ...
    def rerank(self, query: str, chunks: list[ScoredChunk]) -> list[ScoredChunk]:
        """对 chunks 打分并按 rerank_score 降序返回（写入 ScoredChunk.rerank_score）。"""
```

- `RetrievalService.retrieve` 增强：先取 `retrieve_candidate_k` 个候选，再经 reranker 截断到 `top_k`。

```python
def retrieve(self, query, top_k=None, *, score_threshold=None, filter=None):
    k = top_k or self._default_top_k
    candidate_k = self._candidate_k if self._reranker else k
    query_vector = self._embedder.embed_query(query)
    chunks = self._vector_store.search(query_vector, candidate_k, filter=filter)
    if self._reranker is not None:
        chunks = self._reranker.rerank(query, chunks)[:k]
    if score_threshold is not None:                      # 与 IM07 协同
        chunks = [c for c in chunks if (c.rerank_score or c.score) >= score_threshold]
    return chunks[:k]
```

- 混合检索（dense+sparse）作为**可选子项**：`IEmbedder` 增 `embed_sparse(text)`（可选实现），`IVectorStore.search` 增可选 `sparse_vector` 参数；BGE-M3 支持稀疏输出。若 `hybrid_search_enabled=False`，完全不触发该路径。

**③ 数据/DDL**：`ScoredChunk.rerank_score`（§1.1）。Qdrant 集合若启用混合需新增 sparse 向量配置（迁移：新建命名向量或新集合，详见 IM21 迁移注意）。

**④ 处理流程**：embed query → 向量召回 Top-N → （可选混合融合）→ reranker 精排 → 截断 Top-K →（IM07 阈值）。

**⑤ 配置/错误**：`rerank_enabled`/`rerank_model_path`/`retrieve_candidate_k`/`hybrid_search_enabled`。reranker 加载失败 → 退化为纯向量召回并 warning（不影响可用性）。

**⑥ 独立测试方案**：
- fake reranker（按预设顺序重排）注入 `RetrievalService`，断言返回顺序=重排顺序、长度=top_k、`rerank_score` 被写入。
- `reranker=None` 时行为=旧逻辑（回归）。
- 真实 bge-reranker 走 `@pytest.mark.integration`（提供 `use_mock` 离线替身用于单测）。

**⑦ DoD**：开/关重排两种配置均有测试；默认关闭时行为与现网一致；评估集（IM31）显示重排开启后命中率不下降。

**⑧ 依赖与回退**：依赖 IM32；与 IM07/IM08 协同。回退：`rerank_enabled=False` 即恢复。

---

### IM07 相似度阈值与“无依据”短路（批次 2 · P1 · 增强）

**① 目标**：过滤低质片段，检索为空/全低分时不调用 LLM，降低幻觉与成本。

**② 接口/签名变更**：`RagQaOrchestrator.answer_stream` 在检索后判定：

```python
chunks = await run_sync(self._retrieval.retrieve, question,
                        top_k=self._top_k, score_threshold=self._score_threshold)
if not chunks:
    yield QAEvent(event="token", delta="知识库中未找到相关依据，无法回答该问题。")
    # 仍落库 user + assistant 消息，citations 为空
    ...
    yield QAEvent(event="citations", citations=[])
    yield QAEvent(event="done", message_id=assistant_id)
    return
```

- `RagQaOrchestrator.__init__` 增 `score_threshold: float | None`（来自 `settings.score_threshold`，0 表示不过滤）。

**③ 数据/DDL**：无。

**④ 处理流程**：检索 → 阈值过滤（IM06/RetrievalService 内已支持）→ 空则短路返回固定话术。

**⑤ 配置/错误**：`score_threshold`；无新增错误码（“无依据”是正常响应）。

**⑥ 独立测试方案**：
- fake retrieval 返回空列表 → 断言不调用 fake LLM、输出固定话术、citations=[]、消息正常落库。
- fake retrieval 返回低分（< 阈值）→ 同上短路（阈值过滤在 RetrievalService 单测覆盖）。
- 正常分数 → 走原流程。
- 离线。

**⑦ DoD**：空/低分短路路径有测试且不触达 LLM；阈值=0 时行为不变（回归）。

**⑧ 依赖与回退**：与 IM06 共享 `score_threshold`；回退设阈值=0。

---

### IM08 引用与答案对齐（批次 2 · P1 · 增强）

**① 目标**：让出处与答案真正对应，前端可高亮被引用片段。

**② 接口/签名变更**：
- prompt 已含 `[index]` 编号（`build_context_block`），System Prompt 增加指令：“引用片段时在句末标注来源编号，如 `[1][2]`。”
- 新增解析函数从答案文本提取命中编号：

```python
# app/orchestrators/rag_qa.py
import re
_CITE_RE = re.compile(r"\[(\d+)\]")

def extract_cited_indices(answer: str, max_index: int) -> list[int]:
    """Parse [n] markers in answer, keep valid & unique in order."""
    seen, out = set(), []
    for m in _CITE_RE.finditer(answer):
        i = int(m.group(1))
        if 1 <= i <= max_index and i not in seen:
            seen.add(i); out.append(i)
    return out
```

- `build_citations` 为每个 citation 赋 `index`（=片段序号），并按命中集合设置 `cited`。
- `answer_stream` 在 `done` 前 `yield QAEvent(event="citations", citations=citations)` 且 `QAEvent(... cited_indices=...)`。

**③ 数据/DDL**：`Citation.index` / `Citation.cited`（§1.1）。持久化 citations JSON 增字段，向后兼容。

**④ 处理流程**：拼装编号上下文 → LLM 生成（含 `[n]`）→ 解析命中编号 → citations 标 `cited` → 前端高亮 cited 项、弱化未命中项。

**⑤ 配置/错误**：无。模型未输出编号时 `cited_indices=[]`，前端回退为“展示全部召回片段”（即旧行为），不报错。

**⑥ 独立测试方案**：
- 单测 `extract_cited_indices`：多种文本（含越界、重复、无编号）。
- fake LLM 返回带 `[1][3]` 的文本 → 断言 citations 中 index∈{1,3} 标 `cited=True`，其余 False，`cited_indices==[1,3]`。
- 离线。

**⑦ DoD**：解析函数单测覆盖边界；端到端 fake 流程命中标注正确；无编号时回退不报错。

**⑧ 依赖与回退**：建议在 IM06/IM07 后做（检索结果稳定）。回退：忽略 `cited` 字段即旧展示。

---

### IM31 检索/答案质量评估集与面板（批次 2 · P1 · 质量）

**① 目标**：量化“分块/重排/阈值”改动对检索与答案的影响。

**② 接口/签名变更**：离线评估脚本，不改生产接口。

```
backend/eval/
  dataset.jsonl          # [{question, expected_doc_ids, expected_keywords}]
  run_eval.py            # 跑检索→输出指标
  metrics.py             # recall@k, mrr, citation_coverage
```

```python
# backend/eval/metrics.py
def recall_at_k(retrieved_doc_ids: list[str], expected: set[str], k: int) -> float: ...
def mrr(retrieved_doc_ids: list[str], expected: set[str]) -> float: ...
def citation_coverage(cited: list[int], total: int) -> float: ...
```

**③ 数据/DDL**：评估集 `dataset.jsonl`（人工小样本，10–30 条即可起步）。

**④ 处理流程**：加载评估集 → 对每问跑 `RetrievalService.retrieve` → 计算 recall@k / MRR；可选跑问答看 citation 覆盖率 → 输出表格/JSON 报告。可在前端加只读“评估报告”页展示最近一次结果（P2 再做 UI，本期先 CLI）。

**⑤ 配置/错误**：评估用独立 mock embedder/真实 provider 可切换。

**⑥ 独立测试方案**：对 `metrics.py` 做纯函数单测（给定输入断言指标值）；`run_eval.py` 用 fake retrieval 跑通流程。离线。

**⑦ DoD**：`metrics.py` 单测全绿；`run_eval.py` 能对一个 fake 知识库产出报告；指标可对比 IM06 开/关。

**⑧ 依赖与回退**：度量对象为 IM06/IM07/IM11；可独立先建框架。

---

### IM05 仓储按 ID 查询（批次 3 · P1 · 性能）

**① 目标**：消除 `list_documents()` 全表扫描查单文档。

**② 接口/签名变更**：`IDocumentRepository` 增方法：

```python
def get_document(self, document_id: str) -> DocumentMeta | None: ...
```

- `SqlDocumentRepository.get_document`：`session.get(DocumentRow, document_id)`（主键查询，O(1)）。
- 替换点：`rag_qa.resolve_filename`、`ingestion.reindex_document/delete_document/_mark_failed` 改用 `get_document`。

**③ 数据/DDL**：主键已存在，无需新增索引。

**④ 处理流程**：以主键直查替换线性遍历。

**⑤ 配置/错误**：无。

**⑥ 独立测试方案**：
- fake repo 实现 `get_document`；断言 `resolve_filename`/delete/reindex 不再调用 `list_documents`（可用计数 spy）。
- `SqlDocumentRepository.get_document` 用内存 SQLite 集成单测（存在/不存在两例）。

**⑦ DoD**：新方法有单测；调用方改造后行为不变且不再全表扫描。

**⑧ 依赖与回退**：独立。回退：保留旧线性查找。

---

### IM15 调用指标与成本统计（批次 3 · P1 · 运维）

**① 目标**：记录每次问答的 token 用量、LLM 耗时、检索命中分布。

**② 接口/签名变更**：新增轻量指标记录器（默认写结构化日志，可选内存聚合）：

```python
# app/services/metrics.py
@dataclass
class CallMetric:
    op: str                  # "chat" / "retrieve" / "embed"
    duration_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    hit_count: int | None = None

class MetricsSink(Protocol):
    def record(self, metric: CallMetric) -> None: ...

class LoggingMetricsSink:     # 默认：写 logger("rag_kb.metrics")
    def record(self, metric: CallMetric) -> None: ...
```

- `DeepSeekLLMClient` 在 `chat/chat_stream` 完成后从 response usage 读取 token（LangChain `response_metadata`/`usage_metadata`），调用 `sink.record(...)`。
- `RetrievalService.retrieve` 记录命中数与耗时。

**③ 数据/DDL**：无（本期不落库；可选后续加 `metrics` 表）。

**④ 处理流程**：各调用点计时 + 采集 → `sink.record`；trace id（IM17）随日志输出便于聚合。

**⑤ 配置/错误**：`metrics_enabled`；采集失败不影响主流程（best-effort，吞异常并 debug 日志）。

**⑥ 独立测试方案**：注入 fake sink，断言 `chat`/`retrieve` 后产生预期 `CallMetric`（op、hit_count 等）；token 缺失时字段为 None 不报错。离线。

**⑦ DoD**：指标在 fake 下被正确记录；`metrics_enabled=False` 时零开销路径。

**⑧ 依赖与回退**：与 IM17 协同；独立可回退（关开关）。

---

### IM16 真实健康检查（批次 3 · P1 · 运维）

**① 目标**：`/health` 反映依赖真实可达性。

**② 接口/签名变更**：新增 `GET /health/ready`（readiness），保留 `GET /health`（liveness，轻量）。

```python
# 返回示例
{"status": "ok|degraded", "checks": {
   "qdrant": "ok|error", "deepseek": "ok|skipped|error", "db": "ok|error"}}
```

- 探测：Qdrant `get_collections()`；DB `SELECT 1`；DeepSeek 默认 `skipped`（避免每次探活产生费用），可配置浅探。
- 任一 error → 整体 `degraded`，HTTP 200 但状态字段标注（便于探针区分）。

**③ 数据/DDL**：无。

**④ 处理流程**：并发执行各探测（带超时），聚合状态。探测放线程池避免阻塞（复用 IM01 `run_sync`）。

**⑤ 配置/错误**：探测超时常量；探测异常被捕获为 `error` 不抛出。

**⑥ 独立测试方案**：注入 fake 依赖（可控返回 ok/抛错），`httpx` 断言 `/health/ready` 各分支 JSON。离线。

**⑦ DoD**：ok/degraded 分支均有测试；`/health` 仍轻量可用。

**⑧ 依赖与回退**：独立。

---

### IM17 请求级 trace id（批次 3 · P1 · 运维）

**① 目标**：一次请求（含 SSE）日志可串联。

**② 接口/签名变更**：新增中间件 + 日志过滤器：

```python
# app/api/trace.py
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="-")

class TraceMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        tid = request.headers.get("X-Request-Id") or uuid4().hex[:12]
        token = trace_id_var.set(tid)
        try:
            resp = await call_next(request)
            resp.headers["X-Request-Id"] = tid
            return resp
        finally:
            trace_id_var.reset(token)
```

- `configure_logging` 的 format 增 `%(trace_id)s`，通过 `logging.Filter` 注入 `trace_id_var.get()`。

**③ 数据/DDL**：无。

**④ 处理流程**：中间件设置 contextvar → 全链路日志自动带 trace id → 响应头回传。

**⑤ 配置/错误**：无。

**⑥ 独立测试方案**：`httpx` 调任一接口，断言响应头含 `X-Request-Id`；自定义传入 `X-Request-Id` 被沿用；单测日志 filter 注入值。离线。

**⑦ DoD**：响应头含 trace id；日志行含 trace id；SSE 路径同样生效。

**⑧ 依赖与回退**：独立，IM15 受益。

---

### IM18 启动期配置校验（批次 3 · P1 · 运维）

**① 目标**：错误配置在启动即失败，而非运行时才暴露。

**② 接口/签名变更**：`Settings` 增校验（pydantic `model_validator`）+ 启动调用：

```python
@model_validator(mode="after")
def _validate(self) -> "Settings":
    if self.embedding_provider == "dashscope" and not self.dashscope_api_key:
        raise ValueError("EMBEDDING_PROVIDER=dashscope 需配置 DASHSCOPE_API_KEY")
    if self.embedding_dimensions != 1024:
        raise ValueError("EMBEDDING_DIMENSIONS 必须与 Qdrant 集合一致 (1024)")
    return self
```

- `lifespan` 启动时 `get_settings()`（已会触发校验），失败则启动中止并打印清晰错误。
- 注意：保留 `BGE_USE_MOCK`/测试场景的豁免（mock 时不强校验 key）。

**③ 数据/DDL**：无。

**④ 处理流程**：进程启动 → 加载 Settings → 校验 → 失败即退出。

**⑤ 配置/错误**：校验信息为中文、可操作。

**⑥ 独立测试方案**：构造非法 env（dashscope 无 key / 维度≠1024）断言 `Settings()` 抛 ValueError；合法/ mock 场景通过。用 `reset_settings()` 隔离缓存。离线。

**⑦ DoD**：非法配置启动失败且信息明确；测试不被误伤（mock 豁免）。

**⑧ 依赖与回退**：独立；回退移除 validator。

---

### IM03 嵌入分批与限流重试（批次 3 · P1 · 增强）

**① 目标**：大文档分批嵌入，避免超批量上限/内存峰值；云端限流退避。

**② 接口/签名变更**：不改 `IEmbedder` 公开签名；在 M3 调用侧或 embedder 实现内分批：

```python
# app/orchestrators/ingestion.py（或 embedder 实现内）
def embed_in_batches(embedder: IEmbedder, texts: list[str], batch_size: int) -> list[list[float]]:
    out: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        out.extend(embedder.embed_documents(texts[i:i + batch_size]))
    return out
```

- DashScope provider 内：对 429/超时做指数退避重试（复用 `invoke_with_retry` 模式）。

**③ 数据/DDL**：无。

**④ 处理流程**：`texts` 按 `embedding_batch_size` 切片顺序嵌入并合并，保持顺序与 chunk 对齐。

**⑤ 配置/错误**：`embedding_batch_size`；批失败重试，最终失败抛 `ExternalServiceError`（触发 IM02 补偿）。

**⑥ 独立测试方案**：fake embedder 记录每次调用长度，断言 1000 条按 batch=32 分 32 次、合并顺序正确、向量数=文本数。离线。

**⑦ DoD**：分批顺序/数量正确；与 IM01 协同在线程池执行；大输入无单次超限。

**⑧ 依赖与回退**：依赖 IM01（避免分批仍阻塞）。回退：batch_size 设极大值=一次性。

---

### IM20 最简鉴权与速率限制（批次 3 · P1 · 安全）

**① 目标**：可选 token 鉴权 + 基础限流，防止暴露公网裸奔。

**② 接口/签名变更**：新增依赖 + 中间件：

```python
# app/api/security.py
def require_auth(authorization: str | None = Header(None)) -> None:
    s = get_settings()
    if not s.auth_enabled:
        return
    if authorization != f"Bearer {s.auth_token}":
        raise UnauthorizedError()
```

- 全局 `APIRouter(dependencies=[Depends(require_auth)])` 或在 `api_router` 挂载；`/health` 豁免。
- 限流：进程内滑动窗口/令牌桶中间件，按 `rate_limit_per_minute`（0=关）。

**③ 数据/DDL**：无。

**④ 处理流程**：请求 → 鉴权依赖 → 限流中间件 → 业务。默认 `auth_enabled=False` 全放行（不改现有本地体验）。

**⑤ 配置/错误**：`auth_enabled`/`auth_token`/`rate_limit_per_minute`；错误码 401/429。

**⑥ 独立测试方案**：`httpx` 断言：关闭时全放行；开启无 token→401、正确 token→200；限流超阈→429。离线。

**⑦ DoD**：开/关两态测试通过；默认关闭回归不变；README 增“勿暴露公网/如何开启”说明。

**⑧ 依赖与回退**：独立；默认关闭即回退。

---

### IM09 查询改写 / 多查询（Multi-Query / HyDE）（批次 4 · P2 · 新功能）

**① 目标**：将口语问题扩展为多检索式或 HyDE 假设段落，多路向量召回后经 RRF 融合去重，提升召回率；默认关闭不改变现有行为。

**② 接口/签名变更**：

```python
# app/interfaces/query_rewriter.py
@runtime_checkable
class IQueryRewriter(Protocol):
    async def expand_queries(self, query: str) -> list[str]:
        """检索用查询列表；首项为原始问题，其余为改写/HyDE。"""

# app/services/query_rewriter.py — LlmQueryRewriter(ILLMClient)
# app/services/multi_query_fusion.py
def reciprocal_rank_fusion(
    ranked_lists: list[list[ScoredChunk]], *, rrf_k: int = 60,
) -> list[ScoredChunk]: ...

# app/services/retrieval.py
def retrieve_fused(
    self, queries: list[str], top_k: int | None = None, *,
    rerank_query: str | None = None,  # 精排用原始问句
    score_threshold: float | None = None,
    filter: dict[str, Any] | None = None,
) -> list[ScoredChunk]: ...

# app/orchestrators/rag_qa.py
class RagQaOrchestrator:
    def __init__(..., query_rewrite_enabled: bool = False,
                 query_rewriter: IQueryRewriter | None = None): ...
    # answer_stream 检索前：
    #   queries = await rewriter.expand_queries(question) if enabled else [question]
    #   chunks = await run_sync(retrieval.retrieve_fused, queries,
    #                           rerank_query=question, ...)
```

**③ 数据/DDL**：无。

**④ 处理流程**：
1. `query_rewrite_enabled=False` → `retrieve(question)`（与现网一致）。
2. 开启后：`expand_queries` → 对每条查询各召回 `candidate_k`（或 `top_k`）→ **RRF** 按 `chunk_id` 融合排序 → （可选 IM06）用**原始问题**精排 → IM07 阈值 → 截断 `top_k`。

**⑤ 配置/错误**：`query_rewrite_enabled` / `query_rewrite_mode` / `query_rewrite_max_queries`；LLM 改写失败时记录 warning 并回退为仅原始查询（不中断问答）。

**⑥ 独立测试方案**（离线）：
- `reciprocal_rank_fusion`：两路列表含重复 `chunk_id`，断言去重后顺序按 RRF 分。
- `FakeQueryRewriter` + fake vector：多查询返回不同 chunk，断言 `retrieve_fused` 合并条数与顺序。
- `RagQaOrchestrator`：开启改写时断言 `expand_queries` 被调用且 `retrieve_fused` 入参含改写；关闭时仅单查询路径。
- fake LLM 改写失败 → 回退单查询仍可检索。

**⑦ DoD**：默认 OFF 全量回归不变；开启后融合去重有单测；ruff + mypy strict + 覆盖率 ≥90%。

**⑧ 依赖与回退**：依赖 IM06（可选精排）、IM07（阈值）；依赖 `ILLMClient`。回退：`query_rewrite_enabled=False`。

---

### IM10 按文档/标签过滤问答（批次 4 · P2 · 新功能）

**① 目标**：问答与自然语言搜索可限定在选定文档或标签范围内检索；复用 `vector_store.search(filter=...)`；默认关闭不改变现有行为。

**② 接口/签名变更**：

```python
# app/interfaces/search_scope.py
@runtime_checkable
class ISearchScopeFilterBuilder(Protocol):
    def build_filter(
        self,
        document_ids: list[str] | None,
        tags: list[str] | None,
    ) -> dict[str, Any] | None:
        """构建向量检索 filter；None 表示不限定。"""

# app/services/search_scope.py — DefaultSearchScopeFilterBuilder
# 返回 {"document_ids": [...], "tags": [...]}（Qdrant MatchAny 语义）

# app/schemas/api.py
class ChatRequest(BaseModel):
    session_id: str
    question: str
    document_ids: list[str] | None = None   # 限定文档（OR）
    tags: list[str] | None = None           # 限定标签（OR，IM21 后 payload.tags）

class SearchRequest(BaseModel):
    query: str
    top_k: int | None = None
    document_ids: list[str] | None = None
    tags: list[str] | None = None

# app/orchestrators/rag_qa.py
async def answer_stream(
    self, session_id: str, question: str, *,
    document_ids: list[str] | None = None,
    tags: list[str] | None = None,
) -> AsyncIterator[QAEvent]: ...

# app/orchestrators/search.py
def search(
    self, query: str, *, top_k: int | None = None,
    document_ids: list[str] | None = None,
    tags: list[str] | None = None,
) -> list[ScoredChunk]: ...
```

**③ 数据/DDL**：无 schema 变更。向量 payload 预留 `tags: list[str]`（IM21 入库时写入）；IM10 仅消费 filter。

**④ 处理流程**：
1. `scoped_qa_enabled=False` → 忽略请求中的 `document_ids`/`tags`，检索全库（与现网一致）。
2. 开启且请求带 scope → `ISearchScopeFilterBuilder.build_filter` → 透传 `RetrievalService.retrieve(_fused)(filter=...)` → `IVectorStore.search`。
3. 多 `document_ids` / 多 `tags` 各自 OR；同时提供时 AND（文档在选定集合内且含任一标签）。
4. 与 IM09 改写路径兼容：`retrieve_fused` 同样接收 `filter`。

**⑤ 配置/错误**：`scoped_qa_enabled`（默认 `False`）；Pydantic 校验 `document_ids`/`tags` 非空字符串、去重；空 scope 等同不限定。

**⑥ 独立测试方案**（离线）：
- `DefaultSearchScopeFilterBuilder`：仅文档、仅标签、组合、空 → None。
- `_FakeVectorStore`：经 `RetrievalService` 断言 filter 正确透传。
- `RagQaOrchestrator` / `SearchOrchestrator`：开启 scope 时 filter 入参正确；关闭时忽略 scope。
- API：`POST /api/chat`、`POST /api/search` 带 `document_ids` 参数校验与透传。

**⑦ DoD**：默认 OFF 全量回归不变；开启后选定范围内问答/搜索生效；ruff + mypy strict + 覆盖率 ≥90%。

**⑧ 依赖与回退**：可选联动 IM21（标签入库）；回退：`scoped_qa_enabled=False`。

---

### IM11 中文 / Markdown 结构感知分块（批次 4 · P2 · 增强）

**① 目标**：入库分块时中文优先在标点处断开；Markdown 按 ATX 标题层级切分并将标题路径作为 chunk 上下文前缀；默认关闭不改变现有分块行为。

**② 接口/签名变更**：

```python
# app/interfaces/chunk_strategy.py
@runtime_checkable
class IChunkStrategy(Protocol):
    def chunk(
        self,
        segments: list[ParsedSegment],
        *,
        chunk_size: int,
        chunk_overlap: int,
        source_filename: str | None = None,
    ) -> list[ParsedSegment]: ...

# app/services/chunk_strategy.py
CHINESE_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "：", "，", "、", " ", ""]

class DefaultChunkStrategy: ...          # 与现网 RecursiveCharacter 默认 separators 一致
class StructureAwareChunkStrategy: ... # chinese / markdown 开关组合

def create_chunk_strategy(settings: Settings | None = None) -> IChunkStrategy: ...

# app/orchestrators/ingestion.py — 注入 chunk_strategy，chunk 时透传 source_filename
```

**③ 数据/DDL**：无。chunk `position_meta` 可选增 `header_path`（Markdown 标题面包屑）。

**④ 处理流程**：
1. `chinese_chunking_enabled=False` 且 `markdown_structure_chunking_enabled=False` → `DefaultChunkStrategy`（与 `chunk_segments` 历史行为一致）。
2. 开启中文 → `RecursiveCharacterTextSplitter(separators=CHINESE_SEPARATORS)`；末级 `""` 兜底超长无标点段落按字符切。
3. 开启 Markdown 且 `source_filename` 为 `.md`/`.markdown` → `MarkdownHeaderTextSplitter`（`#`–`####`）→ 为每段内容前缀 `Header1 > Header2\n\n` → 再递归按 ①/② 切至 `chunk_size`。
4. 非 Markdown 扩展名仅走中文/默认递归，不解析标题结构。

**⑤ 配置/错误**：`chinese_chunking_enabled`、`markdown_structure_chunking_enabled` 均默认 `False`；无新增 HTTP 错误码。

**⑥ 独立测试方案**（离线）：
- 中文长文本：开启中文策略，断言除末块外切分点落在标点/换行边界。
- Markdown：开启 MD 策略 + `.md` 文件名，断言 chunk 含标题面包屑、`header_path` 元数据。
- `create_chunk_strategy` / DI：默认 `DefaultChunkStrategy`；环境变量开启后为 `StructureAwareChunkStrategy`。
- `EvalConfigSnapshot` 记录 IM11 开关供 IM31 对比。

**⑦ DoD**：默认 OFF 全量回归不变；开启后分块质量改善；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%。

**⑧ 依赖与回退**：IM31 评估可度量；IM12/IM13 建议在 IM11 后叠加；回退：两开关置 `False`。

---

### IM14 上下文摘要压缩（批次 4 · P2 · 新功能）

**① 目标**：长对话超出 `max_context_turns` / `max_context_tokens` 时，用 LLM 将旧轮次压缩为摘要并持久化到 `sessions.summary`，上下文以「摘要 + 近轮」替代纯截断；默认关闭不改变现有行为。

**② 接口/签名变更**：

```python
# app/orchestrators/conversation.py — 已预留，扩展签名
@runtime_checkable
class IContextSummarizer(Protocol):
    def summarize(
        self,
        messages: list[MessageRecord],
        *,
        existing_summary: str | None = None,
    ) -> str: ...

# app/services/context_summarizer.py — LlmContextSummarizer(ILLMClient)
def create_context_summarizer(llm_client: ILLMClient) -> IContextSummarizer: ...

# app/interfaces/repository.py — ISessionRepository
def update_session_summary(self, session_id: str, summary: str) -> None: ...

# app/orchestrators/conversation.py
def compress_with_summary(..., on_summary: Callable[[str], None] | None) -> list[MessageRecord]: ...
class ConversationManager:
    def __init__(..., context_summary_enabled: bool = False,
                 context_summary_keep_recent_turns: int = 4): ...
    def get_trimmed_context(self, session_id: str) -> list[MessageRecord]:
        # 超阈值且开启 → 摘要 + 近轮；否则 trim_messages
```

**③ 数据/DDL**：`sessions` 表增 `summary TEXT NULL`；`SessionMeta.summary: str | None`；SQLite 启动迁移 `_migrate_sessions_columns` 追加列。

**④ 处理流程**：
1. `context_summary_enabled=False` → `trim_messages`（与现网一致）。
2. 开启且 `needs_trimming` → 保留最近 `context_summary_keep_recent_turns` 轮；更早轮次经 `IContextSummarizer.summarize`（可合并 `existing_summary`）→ 写入 `sessions.summary` → 返回 `[MessageRecord(role=assistant, content="[对话摘要] …")]` + 近轮（仍受 token 预算约束）。
3. 摘要失败 → 记录 warning 并回退 `trim_messages`。
4. `RagQaOrchestrator` 仍通过 `get_trimmed_context` 取上下文，无需改 prompt 组装协议。

**⑤ 配置/错误**：`context_summary_enabled`（默认 `False`）、`context_summary_keep_recent_turns`（默认 `4`）；复用 `max_context_turns` / `max_context_tokens` 作为触发阈值；LLM 摘要失败 best-effort 回退截断。

**⑥ 独立测试方案**（离线）：
- `FakeContextSummarizer` + 内存 repo：超阈值时断言旧轮被压缩、近轮保留、`update_session_summary` 持久化。
- 默认 OFF：有 summarizer 注入但不启用时行为与 `trim_messages` 一致。
- `LlmContextSummarizer` + `FakeLLM`：断言 prompt 与返回摘要。
- `SqlSessionRepository.update_session_summary` + 迁移列存在。
- DI：`CONTEXT_SUMMARY_ENABLED=true` 时注入 `LlmContextSummarizer`。

**⑦ DoD**：默认 OFF 全量回归不变；开启后长对话上下文受控且可回退；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%。

**⑧ 依赖与回退**：依赖 `ILLMClient`、`ISessionRepository`；回退：`context_summary_enabled=False`。

---

### IM25 多 LLM / 本地模型（Ollama）（批次 4 · P2 · 新功能）

**① 目标**：在既有 `ILLMClient` 上增加 Ollama（OpenAI 兼容 `/v1`）实现，通过 `LLM_PROVIDER` 在 DeepSeek 云端与本地 Ollama 间切换；默认 `deepseek` 保持现网行为，支持断网仅用本地生成。

**② 接口/签名变更**：

```python
# app/services/llm_ollama.py — OllamaLLMClient(ILLMClient)
class OllamaLLMClient:
    async def chat(self, messages: list[ChatMessage]) -> str: ...
    async def chat_stream(self, messages: list[ChatMessage]) -> AsyncGenerator[str, None]: ...

# app/services/llm_factory.py
def create_llm_client(
    settings: Settings, *, metrics_sink: IMetricsSink | None = None,
) -> ILLMClient: ...

# app/config.py — Settings
llm_provider: str = "deepseek"  # deepseek | ollama
ollama_base_url: str = "http://localhost:11434/v1"
ollama_model: str = "llama3.2"
llm_timeout_sec: float = 60.0
llm_max_retries: int = 3

# app/dependencies.py — create_dependencies()
llm_client = create_llm_client(settings, metrics_sink=metrics_sink)
```

**③ 数据/DDL**：无。

**④ 处理流程**：
1. `llm_provider=deepseek`（默认）→ `DeepSeekLLMClient`（与 M9 一致，复用 `langchain-openai` + 重试/指标）。
2. `llm_provider=ollama` → `OllamaLLMClient` 委托同一 OpenAI 兼容栈，`base_url` 指向 Ollama，`api_key` 占位 `"ollama"`。
3. 未知 provider → 记录 warning 后回退 DeepSeek。
4. 编排层（M4/M9/IM09/IM14）仅依赖 `ILLMClient`，无分支。

**⑤ 配置/错误**：`llm_timeout_sec` / `llm_max_retries` 两实现共用；流式/超时/重试与 DeepSeek 对齐（`invoke_with_retry`、`map_external_exception`）；Ollama 未启动时映射为 `ExternalServiceError`。

**⑥ 独立测试方案**（离线）：
- `create_llm_client`：默认 DeepSeek、`ollama` 返回 `OllamaLLMClient`、未知 provider 回退。
- `OllamaLLMClient` + mock `ChatOpenAI`：`chat` / `chat_stream` 契约。
- `isinstance(..., ILLMClient)`：DeepSeek 与 Ollama 双实现。
- DI：`LLM_PROVIDER=ollama` 时容器注入 Ollama；默认仍为 DeepSeek。

**⑦ DoD**：`LLM_PROVIDER` 可在 DeepSeek/Ollama 间切换；默认 deepseek 全量回归不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%。

**⑧ 依赖与回退**：依赖 M9 `ILLMClient`；回退：`LLM_PROVIDER=deepseek` 或不配置。

---

### IM26 SSE 阶段事件（检索中 / 生成中）（批次 4 · P2 · 新功能）

**① 目标**：在 RAG 问答流式响应中增加 `stage` 事件，于检索与 LLM 生成前通知前端展示进度，缓解长等待焦虑；默认关闭，旧客户端忽略未知 `event` 类型即可兼容。

**② 接口/签名变更**：

```python
# app/schemas/types.py
QAStageName = Literal["retrieving", "generating"]
QAEventType = Literal["stage", "token", "citations", "done", "error"]

class QAEvent(BaseModel):
    event: QAEventType
    stage: QAStageName | None = None
    ...

# app/api/sse.py — format_sse_event
# stage → data: {"stage": "retrieving"|"generating"}

# app/orchestrators/rag_qa.py — RagQaOrchestrator.answer_stream
# 检索前 yield QAEvent(event="stage", stage="retrieving")
# chat_stream 前 yield QAEvent(event="stage", stage="generating")
# 无检索结果短路：仅 retrieving，不 emitting generating

# app/config.py
sse_stage_events_enabled: bool = False
```

**③ 数据/DDL**：无。

**④ 处理流程**：
1. `sse_stage_events_enabled=False`（默认）→ 事件序列与现网一致（`token`→`citations`→`done`）。
2. 开启后：校验会话 → `stage:retrieving` → 检索（含 IM09 多路/IM10 过滤）→ 若无 chunk → `token`（无依据话术）→ `citations`→`done`。
3. 有 chunk → `stage:generating` → `chat_stream` token 流 → 引用对齐（IM08）→ `citations`→`done`。
4. summarize/write 流暂不发射阶段事件（后续按需扩展）。

**⑤ 配置/错误**：仅 `SSE_STAGE_EVENTS_ENABLED` 开关；阶段事件不影响错误路径（`error` 事件不变）。

**⑥ 独立测试方案**（离线）：
- `format_sse_event` 断言 `event: stage` 与 JSON `stage` 字段。
- `answer_stream` 默认 OFF：无 `stage` 事件。
- 开启 ON：有 chunk 时序列 `stage(retrieving)→stage(generating)→token*→citations→done`。
- 无 chunk：`stage(retrieving)→token→citations→done`，且不调用 LLM。

**⑦ DoD**：后端协议与编排就绪；前端 `dispatchSseFrame` 识别 `stage`、未知 stage 忽略；`ChatPanel` 展示阶段文案并在首 token 后清除；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 vitest + build 全绿。

**⑧ 依赖与回退**：依赖 M2 SSE、M4 `answer_stream`；回退：`sse_stage_events_enabled=False`。

---

### IM27 出处精确定位与 PDF 高亮跳转（批次 4 · P2 · 新功能）

**① 目标**：点击被引用的出处（IM08 `cited=true`）可打开 PDF 原文预览并跳转到 `position_meta.page` 对应页，侧栏高亮展示引用片段；默认关闭，与 IM08 引用对齐协同。

**② 接口/签名变更**：

```python
# app/config.py
pdf_source_preview_enabled: bool = False

# app/api/documents.py
GET /api/documents/{document_id}/raw  → FileResponse（原始文件流）

# app/api/config.py
GET /api/config/features → FeatureFlagsResponse(pdf_source_preview_enabled: bool)

# app/services/document_raw.py
def resolve_document_raw_path(document_id, *, document_repo, file_store) -> tuple[DocumentMeta, Path]
def media_type_for_document(doc: DocumentMeta) -> str

# 前端
CitationList + PdfSourcePreviewDialog：iframe `#page=N` + snippet 高亮面板
canPreviewCitation(citation, enabled) → cited PDF 且有 page
```

**③ 数据/DDL**：无。复用 M6 解析写入的 chunk/citation `position_meta.page`；非 PDF 仅展示 `formatPosition` 位置标签，不提供「查看原文」按钮。

**④ 处理流程**：
1. `pdf_source_preview_enabled=False`（默认）→ `GET /raw` 返回 404；前端 `GET /config/features` 为 false，CitationList 不渲染跳转按钮。
2. 开启后：CitationList 对 `cited=true` 且 `.pdf` 且有 `page` 的条目显示「查看原文」→ 打开对话框，iframe 加载 `/api/documents/{id}/raw#page={page}`，右侧展示 snippet 黄色高亮。
3. 文件路径经 `document_repo.get_document` + `file_store.get_path`（`file_path` 兜底）解析；Content-Type 按 `file_type`/扩展名映射。

**⑤ 配置/错误**：`PDF_SOURCE_PREVIEW_ENABLED`（默认 `False`）；文档或文件缺失 → 404；功能关闭 → 404（与 eval 模式一致）。

**⑥ 独立测试方案**（离线）：
- `GET /config/features` 默认 `pdf_source_preview_enabled=false`。
- `GET /raw` 默认 404；开启后返回 PDF 字节流与 `application/pdf`。
- `resolve_document_raw_path` + `media_type_for_document` 单元测。
- 前端 `canPreviewCitation` / CitationList 按钮显隐 / config API mock 测。

**⑦ DoD**：出处可点击跳转到 PDF 对应页（开启开关后）；默认 OFF 全量回归不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 vitest + build 全绿。

**⑧ 依赖与回退**：依赖 IM08（`cited` 标记）、M6 `position_meta.page`、M12 文件存储；回退：`pdf_source_preview_enabled=False`。

---

### IM04 并发入库去重加锁（批次 5 · P2 · 修复）

**① 目标**：避免并发上传同一内容（相同 `file_hash`）时，两协程同时 `find_by_hash` 为空而各建一条 `documents` 记录；单进程用锁串行化，多进程用 DB 唯一约束 + 冲突幂等返回。

**② 接口/签名变更**：无对外 API 变更；`IngestionOrchestrator.ingest` 拆出 `_ingest_locked`；新增 `app/services/ingest_hash_lock.py`：

```python
async def lock_for_file_hash(file_hash: str) -> asyncio.Lock: ...
```

**③ 数据/DDL**：
- `DocumentRow.file_hash` 增 `unique=True`（新库 `create_all` 自带唯一）。
- SQLite 启动迁移 `_migrate_documents_file_hash_unique`：对历史重复 `file_hash` 按 `indexed > indexing > failed > pending` 保留一条后 `CREATE UNIQUE INDEX uq_documents_file_hash ON documents(file_hash)`。
- `SqlDocumentRepository.create_document` 捕获 `IntegrityError` → 抛出 `DuplicateFileHashError(file_hash=...)`。

**④ 处理流程**：
1. 计算 `file_hash` → `async with lock_for_file_hash(file_hash)` → `_ingest_locked`。
2. 锁内再次 `find_by_hash`；`status=indexed` → `IngestResult(skipped=True)`。
3. 新建路径 `create_document` 若 `DuplicateFileHashError`：再查库；`indexed`/`indexing` 分别幂等返回（`indexing` 返回 `skipped=True` 不抢跑）；`failed` 走既有重索引分支。
4. 多进程部署：进程内锁不跨 worker，依赖唯一索引兜底（任务清单「多进程锁策略」记为后续可选 Redis 锁，本迭代不实现）。

**⑤ 配置/错误**：无新配置；内部 `DuplicateFileHashError`（409）仅仓储→编排捕获，上传 API 仍返回 200 + 正常 `IngestResult`。

**⑥ 独立测试方案**（离线）：
- `_HashUniqueMemoryRepo` + `asyncio.gather` 两路同内容 ingest：断言 `documents` 仅 1 条、`skipped` 恰 1 次、同一 `document_id`。
- `_StaleReadRepo` 模拟跨进程 `create` 冲突 → `indexing` 幂等跳过。
- 内存 SQLite：`DuplicateFileHashError`；遗留库重复 hash 迁移后仅保留 `indexed` 行 + 唯一索引存在。
- 回归：`test_m3_ingestion` 去重/重索引路径不变。

**⑦ DoD**：并发同文件只入库一次；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；默认行为不变。

**⑧ 依赖与回退**：依赖 IM02 补偿逻辑；回退：移除锁与唯一约束迁移（不推荐，仅应急）。

---

### IM12 扫描版 PDF 检测与 OCR（批次 5 · P3 · 增强）

**① 目标**：检测无文本层 PDF 时给出可识别中文错误（不再静默返回空段）；可选接入 RapidOCR 解析扫描件；默认关闭不改变现网 PDF 行为。

**② 接口/签名变更**：

```python
# app/interfaces/ocr.py
@runtime_checkable
class IOcrEngine(Protocol):
    def ocr_pdf(self, file_path: str) -> list[ParsedSegment]: ...

# app/services/pdf_parse.py
def extract_pdf_text_segments(file_path: str) -> list[ParsedSegment]: ...
def pdf_has_extractable_text(file_path: str) -> bool: ...
def parse_pdf_with_optional_ocr(
    file_path: str, *, ocr_enabled: bool, ocr_engine: IOcrEngine | None,
) -> list[ParsedSegment]: ...

# app/services/ocr_rapid.py — RapidOcrEngine；create_ocr_engine() 可选依赖
# app/services/parser_langchain.py
class LangchainDocumentParser:
    def __init__(self, *, ocr_enabled: bool = False, ocr_engine: IOcrEngine | None = None): ...
def create_document_parser(settings: Settings | None = None) -> LangchainDocumentParser: ...

# app/exceptions.py — ScannedPdfError(ValidationAppError)
```

**③ 数据/DDL**：无。OCR 产出的 `position_meta` 可选增 `ocr: true`。

**④ 处理流程**：
1. PDF 入库 → `extract_pdf_text_segments` 逐页 `get_text()`。
2. 任一页面有文本 → 与现网一致返回文本段。
3. 全无文本且 `ocr_enabled=False` → `ScannedPdfError`（422，提示开启 OCR 与安装 `.[ocr]`）。
4. `ocr_enabled=True` 且未安装 `rapidocr-onnxruntime` → `OcrDependencyMissingError`（502）。
5. 已安装 → `RapidOcrEngine` 渲染页图为 BGR 数组 → RapidOCR → 合并为 `ParsedSegment`；仍无文字 → `ScannedPdfError`。

**⑤ 配置/错误**：`ocr_enabled` 默认 `False`；可选依赖 `pip install -e ".[ocr]"`（`rapidocr-onnxruntime` + `numpy`），不写入核心 `dependencies`。

**⑥ 独立测试方案**：
- 离线：空白页 PDF + `ocr_enabled=False` 断言 `ScannedPdfError` 含 OCR 指引；`_FakeOcrEngine` 断言 OCR 路径产出文本。
- 离线：有文本层 PDF 在 OCR 关闭时行为不变。
- `create_document_parser` / `get_settings().ocr_enabled` 默认 OFF。
- Integration：`@pytest.mark.integration` + `pytest.importorskip("rapidocr_onnxruntime")` 对空白 PDF 跑真实 OCR（未安装则 skip）。

**⑦ DoD**：扫描件不再静默失败；OCR 可选可用；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；默认 OFF 全量回归不变。

**⑧ 依赖与回退**：建议在 IM11 后叠加；回退：`ocr_enabled=False`（默认即回退）。

---

### IM13 表格 / PPT 结构化解析（批次 5 · P3 · 增强）

**① 目标**：xlsx 工作表与 pptx 表格形状转为 GitHub 风格 Markdown 表格，保留行列语义；`position_meta` 记录 sheet/slide、行列区间与合并单元格区间；默认关闭不改变现网 xlsx/pptx 逐行/幻灯片文本行为。

**② 接口/签名变更**：

```python
# app/services/table_parse.py
def escape_markdown_cell(value: str) -> str: ...
def grid_to_markdown_table(grid: list[list[str]]) -> str: ...
def parse_xlsx_structured(file_path: str) -> list[ParsedSegment]: ...
def parse_pptx_structured(file_path: str) -> list[ParsedSegment]: ...

# app/services/parser_langchain.py
class LangchainDocumentParser:
    def __init__(
        self, *, ocr_enabled: bool = False, ocr_engine: IOcrEngine | None = None,
        structured_table_parsing_enabled: bool = False,
    ): ...
def create_document_parser(settings: Settings | None = None) -> LangchainDocumentParser: ...

# app/orchestrators/rag_qa.py — format_position_label 支持 sheet 列区间、幻灯片表索引
```

**③ 数据/DDL**：无。结构化段 `position_meta` 增 `structured_table: true`、`merges: [{row_start,row_end,col_start,col_end}, ...]`、`col_start`/`col_end`；pptx 表段增 `table_index`。

**④ 处理流程**：
1. 入库解析 xlsx/pptx → `structured_table_parsing_enabled=False` 时走既有 `_parse_xlsx`（行内 `|` 拼接）/ `_parse_pptx`（幻灯片文本）。
2. 开关为 `True` 时：xlsx 每 sheet 读网格、展开合并单元格 → `grid_to_markdown_table`；超 `MAX_TABLE_ROWS_PER_SEGMENT`（100）按行分块多段。
3. pptx：识别 `MSO_SHAPE_TYPE.TABLE` → Markdown 表段；同页非表格形状文本仍产出普通幻灯片段。
4. 引用展示：`format_position_label` 对 sheet 显示「行/列」区间，对 pptx 表显示「幻灯片N 表M 行…」。

**⑤ 配置/错误**：`structured_table_parsing_enabled` 默认 `False`；无新 HTTP 错误码；依赖既有 `openpyxl`/`python-pptx`。

**⑥ 独立测试方案**：
- 离线：合并单元格 xlsx 断言 Markdown `|` 表头/分隔行与 `merges` 元数据。
- 离线：pptx `add_table` 样例断言表段含 Markdown 与 `table_index`。
- 默认 OFF：单格 xlsx 仍为 legacy 行文本；`create_document_parser` / `get_settings` 默认 False。
- `format_position_label` 结构化定位文案单测。

**⑦ DoD**：复杂表格入库后可被 LLM 按行列理解；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；默认 OFF 全量回归不变（451 passed 基线）。

**⑧ 依赖与回退**：建议在 IM11 后叠加；回退：`structured_table_parsing_enabled=False`（默认即回退）。

---

### IM21 多知识库 / 标签 / 分组（批次 5 · P3 · 新功能）

**① 目标**：文档归属知识库（`kb_id`）与可选标签（`tags`）；问答/搜索可按库限定检索范围；与 IM10 共用 `filter` 语义（`document_ids`/`tags`/`kb_ids` 组合 AND）；默认关闭不改变现网单库行为。

**② 接口/签名变更**：

```python
# app/schemas/types.py
class DocumentMeta(BaseModel):
    ...
    kb_id: str = "default"
    tags: list[str] = Field(default_factory=list)

class IngestFile(BaseModel):
    content: bytes
    filename: str
    kb_id: str | None = None
    tags: list[str] | None = None

class KnowledgeBaseMeta(BaseModel):
    id: str
    name: str
    description: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

# app/interfaces/knowledge_base.py — IKnowledgeBaseRepository
# app/repositories/kb_repo.py — SqlKnowledgeBaseRepository

# app/interfaces/search_scope.py — build_filter(..., kb_ids: list[str] | None = None)
# 返回 {"document_ids": [...], "tags": [...], "kb_ids": [...]}

# app/services/vector_qdrant.py — payload 字段 kb_id、tags；filter MatchAny on kb_id

# app/orchestrators/ingestion.py
async def ingest(self, file: IngestFile) -> IngestResult: ...
# multi_kb_enabled 时 payload 写入 kb_id/tags

# app/schemas/api.py — ChatRequest/SearchRequest 增 kb_ids
# GET/POST/PATCH/DELETE /api/knowledge-bases
# PATCH /api/documents/{id} 更新 kb_id/tags（indexed 时同步向量 payload）
# POST /api/documents 支持 Form kb_id、tags（逗号分隔）
```

**③ 数据/DDL**：

- 新表 `knowledge_bases`：`id`(PK)、`name`、`description`、`created_at`、`updated_at`。
- `documents` 增 `kb_id TEXT NOT NULL DEFAULT 'default'`、`tags JSON NOT NULL DEFAULT '[]'`。
- SQLite 增量迁移 `_migrate_multi_kb`：建表、种子 `default` 库、补列；历史文档 `kb_id='default'`、`tags=[]`。
- **集合策略（推荐）**：维持单集合 `kb_chunks`，用 payload `kb_id` + `tags` 过滤（与 IM10 `document_id`/`tags` 一致），**不**按库拆多集合，避免 IM06 稀疏向量/维度迁移重复。
- **向量迁移**：旧点无 `kb_id`/`tags` 时，检索不限 `kb_id` 仍可命中；开启 `multi_kb_enabled` 后新入库/重索引写入 payload；可选运维脚本对 `indexed` 文档批量 `reindex` 补齐 payload（本迭代不强制）。

**④ 处理流程**：
1. `multi_kb_enabled=False`（默认）→ 忽略请求 `kb_ids`；入库不写 payload `kb_id`/`tags`（DB 列仍默认 `default`/`[]`）；问答全库。
2. 开启后：上传可指定 `kb_id`（须存在，否则 404）与 `tags`；入库 payload 写入 `kb_id` 与规范化 `tags`。
3. `scoped_qa_enabled` 与 `multi_kb_enabled` 可独立或同时开启：`build_filter` 对提供的维度 AND；仅 `kb_ids` 时按库 OR 过滤。
4. 删除知识库：禁止删 `default`；库内仍有文档 → 409。

**⑤ 配置/错误**：`multi_kb_enabled`（默认 `False`）；`default_kb_id`（默认 `"default"`）；`MULTI_KB_ENABLED` 环境变量。`kb_id` 不存在 → 404；删库冲突 → 409。

**⑥ 独立测试方案**（离线）：
- `DefaultSearchScopeFilterBuilder`：`kb_ids` 单独/与 IM10 字段组合。
- `_FilterTrackingVectorStore`：经 `RetrievalService` 断言 `kb_ids` 透传。
- `IngestionOrchestrator`：开启后 payload 含 `kb_id`/`tags`；关闭时不含。
- 内存 repo：两库文档 + 检索 `kb_ids` 隔离。
- API：KB CRUD、上传带 `kb_id`、PATCH 文档标签、`POST /chat` 带 `kb_ids`。
- 前端（若改）：`vitest` mock flags + KB 选择器。

**⑦ DoD**：多库元数据与按库过滤可用；默认 OFF 460 passed 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 vitest + build 全绿。

**⑧ 依赖与回退**：与 IM10 联动（`tags` payload 由 IM21 写入）；回退：`multi_kb_enabled=False`。不推荐删除 DB 列（仅关开关）。

---

### IM22 URL / 网页导入（批次 5 · P3 · 新功能）

**① 目标**：用户粘贴 http(s) 链接，抓取 HTML、抽取正文（去导航/页脚/侧栏），经既有 M3 入库流水线分块嵌入；与文件上传共用检索；默认关闭。

**② 接口/签名变更**：

```python
# app/interfaces/url_fetcher.py — IUrlFetcher, UrlFetchResult
# app/interfaces/web_extractor.py — IWebContentExtractor, WebExtractResult
# app/services/url_fetch.py — HttpUrlFetcher, create_url_fetcher
# app/services/web_extract.py — HtmlWebContentExtractor, extract_main_text_from_html
# app/services/url_import_utils.py — normalize_url, compute_url_hash, url_to_filename

# app/orchestrators/ingestion.py
async def ingest_url(
    self, url: str, *, kb_id: str | None = None, tags: list[str] | None = None,
) -> IngestResult: ...

# app/schemas/api.py — ImportUrlRequest
# POST /api/documents/import-url  body: { url, kb_id?, tags? }
# GET /api/config/features 增 url_import_enabled
```

**③ 数据/DDL**：无。URL 去重键为 `sha256(normalized_url)` 写入 `documents.file_hash`（与 IM04 共用唯一约束）；存盘为 UTF-8 `.txt`，文首 `# Source:` / `# Title:` 元数据行。

**④ 处理流程**：
1. `url_import_enabled=False`（默认）→ `ingest_url` 与 API 返回 404「未启用」。
2. 开启后：校验 http(s) → `IUrlFetcher.fetch`（httpx、超时、`url_max_response_bytes`）→ `IWebContentExtractor`（优先 `<article>`/`<main>`，剔除 script/nav/footer）→ 组装 `.txt` → `ingest` 同路径（parse→chunk→embed→向量）。
3. 相同规范化 URL 且已 `indexed` → 幂等跳过（IM04 锁 + hash）。
4. 编码：Content-Type charset → `<meta charset>` → utf-8/gb18030/latin-1 回退。

**⑤ 配置/错误**：`url_import_enabled`（默认 `False`）；`url_fetch_timeout_sec`（默认 `15`）；`url_max_response_bytes`（默认 2MB）。无效 URL → 422；非 HTML 响应 → 422；超时/网络 → 502；超大响应 → 413；空正文 → 422。

**⑥ 独立测试方案**（离线）：
- `_FakeUrlFetcher` + `HtmlWebContentExtractor`：断言去导航、保留正文。
- `IngestionOrchestrator.ingest_url`：入库、URL hash 去重、关闭时 `NotFoundError`。
- `httpx`：`import-url` 关闭 404；开启 + dependency override 200。
- 可选 `@pytest.mark.integration`：真实抓取公网 URL（CI 默认 skip）。

**⑦ DoD**：URL 正文可入库并检索；默认 OFF 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端在开关开启时显示导入入口。

**⑧ 依赖与回退**：依赖 M3 入库；与 IM21 共用 `kb_id`/`tags` Form 语义；回退：`url_import_enabled=False`。

---

### IM23 文件夹监听自动入库（批次 5 · P3 · 新功能）

**① 目标**：监听指定目录，新增/修改的支持格式文件经去抖后自动调用既有 M3 `ingest`；已处理快照持久化避免重复；应用 `lifespan` 启停；默认关闭。

**② 接口/签名变更**：

```python
# app/interfaces/folder_watch.py — FileWatchEvent, IFileEventSource, make_file_event_source
# app/interfaces/folder_watch_processed.py — IFolderWatchProcessedStore
# app/services/folder_watch_source.py — WatchdogFileEventSource
# app/services/folder_watch_processed.py — JsonFolderWatchProcessedStore, build_processed_key
# app/services/folder_watch.py — FolderWatchService, create_folder_watch_service

# app/dependencies.py — AppDependencies.folder_watch
# app/main.py — lifespan 内 await folder_watch.start() / stop()
# GET /api/config/features 增 folder_watch_enabled
```

**③ 数据/DDL**：无。已处理记录为 JSON 数组（`folder_watch_processed_path`，默认 `./data/folder_watch_processed.json`）；键为 `绝对路径|mtime_ns|size`。

**④ 处理流程**：
1. `folder_watch_enabled=False`（默认）→ `start()` 立即返回，不创建 Observer。
2. 开启后：`FOLDER_WATCH_PATH` 须为已存在目录 → `WatchdogFileEventSource` 监听 `created`/`modified`（非递归）→ 忽略隐藏/临时/不支持扩展名 → 按路径去抖 `folder_watch_debounce_sec` → 读文件 → `ingest`；成功且非 `skipped` 则 `mark_processed`。
3. 与 IM04 共用 `file_hash` 幂等；同快照键不重复入库。
4. 入库失败仅打日志，不写入已处理记录（下次事件可重试）。

**⑤ 配置/错误**：`folder_watch_enabled`（默认 `False`）；`folder_watch_path`（默认空，开启但未配置则警告并跳过）；`folder_watch_debounce_sec`（默认 `2.0`）；`folder_watch_processed_path`。依赖 `watchdog` 包。

**⑥ 独立测试方案**（离线）：
- `FakeFileEventSource` 注入，不启动真实 Observer 长驻。
- `handle_file_event` / `emit` 断言触发 `ingest`、去抖、扩展名过滤、已处理跳过。
- `JsonFolderWatchProcessedStore` 持久化 round-trip。
- `httpx`：`/api/config/features` 暴露 `folder_watch_enabled=false`。

**⑦ DoD**：目录新增文件可自动入库；默认 OFF 基线 500 passed 不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%。

**⑧ 依赖与回退**：依赖 M3 入库；回退：`folder_watch_enabled=False`。

---

### IM24 近似重复文档检测（批次 5 · P3 · 新功能）

**① 目标**：在 IM04 哈希精确去重之外，入库成功后用代表向量在库内检索最相似分块；超过阈值则返回「疑似重复」警告，**不阻断**入库与检索；默认关闭。

**② 接口/签名变更**：

```python
# app/interfaces/near_duplicate.py — INearDuplicateDetector
# app/services/near_duplicate.py — VectorNearDuplicateDetector, representative_vector, create_near_duplicate_detector

# app/schemas/types.py — IngestWarning, IngestResult.warnings
# app/schemas/api.py — DocumentUploadResponse.warnings, DocumentReindexResponse.warnings
# GET /api/config/features 增 near_duplicate_detection_enabled

# app/orchestrators/ingestion.py — 入库 indexed 后 optional 检测
```

**③ 数据/DDL**：无。警告仅随 API 响应返回，不落库。

**④ 处理流程**：
1. `near_duplicate_detection_enabled=False`（默认）→ 跳过检测，`warnings=[]`。
2. 开启后：`indexed` 且非 `skipped` 幂等跳过时，取**首块嵌入向量**为代表（v1；质心策略留作后续扩展）。
3. `IVectorStore.search(query_vector, top_k=5)`，忽略 `document_id` 与当前文档相同的命中，取最高分。
4. 分数 ≥ `near_duplicate_similarity_threshold`（默认 `0.92`）→ 构造 `IngestWarning(code=near_duplicate, similar_document_id, similarity_score, message)`。
5. 向量检索或仓储查询异常仅记日志，不影响入库结果（best-effort）。

**⑤ 配置/错误**：`near_duplicate_detection_enabled`（默认 `False`）；`near_duplicate_similarity_threshold`（默认 `0.92`，范围 0–1）。无新增 HTTP 错误码。

**⑥ 独立测试方案**（离线）：
- `_FakeVectorStore` 预置高相似命中 → `VectorNearDuplicateDetector.check` 断言 warning。
- 低相似 / 仅命中自身 / 开关关闭 → `warnings` 为空。
- `IngestionOrchestrator.ingest` 端到端（fake）断言 `IngestResult.warnings`。
- `httpx`：上传响应含 `warnings`；`/api/config/features` 暴露开关。

**⑦ DoD**：高相似入库有提示且不阻断；默认 OFF 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%。

**⑧ 依赖与回退**：依赖 M3 嵌入/向量写入与 M8 `IVectorStore.search`；与 IM04 哈希去重互补；回退：`near_duplicate_detection_enabled=False`。

---

### IM28 对话导出 / 分享（批次 5 · P3 · 新功能）

**① 目标**：将会话内全部消息与助手引用出处导出为 Markdown 文件，便于归档与分享；默认关闭，PDF 导出留作后续扩展。

**② 接口/签名变更**：

```python
# app/config.py
conversation_export_enabled: bool = False

# app/api/sessions.py
GET /api/sessions/{session_id}/export?format=md
  → Response(text/markdown; charset=utf-8, Content-Disposition: attachment)

# app/services/conversation_export.py
def build_session_markdown(*, session: SessionMeta, messages: list[MessageRecord], ...) -> str
def export_filename(session: SessionMeta) -> str

# app/api/config.py
GET /api/config/features → conversation_export_enabled: bool

# 前端
exportSessionMarkdown(sessionId) — blob 下载
ChatPanel「导出 Markdown」按钮（开关开启后显示）
```

**③ 数据/DDL**：无。复用 M5 `sessions` / `messages` 及 IM08 持久化的 `citations` JSON。

**④ 处理流程**：
1. `conversation_export_enabled=False`（默认）→ `GET .../export` 返回 404；前端不显示导出入口。
2. 开启后：校验会话存在 → 按时间序读取消息 → `build_session_markdown` 组装标题、用户/助手正文、引用块（含 `format_source_label`、snippet、`cited` 标记）→ 以 `text/markdown` 附件响应。
3. 仅支持 `format=md`；其他格式 → 400。会话不存在 → 404。

**⑤ 配置/错误**：`CONVERSATION_EXPORT_ENABLED`（默认 `False`）；功能关闭 → 404；不支持格式 → 400。

**⑥ 独立测试方案**（离线）：
- `build_session_markdown` 单元测：含用户/助手消息、引用 index/filename/位置/snippet、`cited` 是/否。
- `httpx`：默认 OFF 导出 404；开启后 200 且 body 含消息与引用；`/api/config/features` 暴露开关。
- 前端 vitest：`exportSessionMarkdown` 调用与按钮显隐（mock flags）。

**⑦ DoD**：可导出含引用的 Markdown；默认 OFF 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 vitest + build 全绿。

**⑧ 依赖与回退**：依赖 M5 会话/消息与 IM08 引用结构；回退：`conversation_export_enabled=False`。

---

### IM29 追问建议 / 相关问题（批次 5 · P3 · 新功能）

**① 目标**：在 RAG 问答流式响应结束后，基于检索片段、用户问题与助手回答，由 LLM 生成 3 条可点击的延伸追问；经 `done` 事件 SSE 字段 `followup_suggestions` 下发；默认关闭，生成失败时静默降级（不阻断主流程、不下发字段）。

**② 接口/签名变更**：

```python
# app/config.py
followup_suggestions_enabled: bool = False

# app/interfaces/followup_suggestions.py
class IFollowupSuggestionGenerator(Protocol):
    async def generate(*, question: str, answer: str, chunks: list[ScoredChunk]) -> list[str]: ...

# app/services/followup_suggestions.py
create_followup_suggestion_generator(llm_client) -> IFollowupSuggestionGenerator

# app/schemas/types.py — QAEvent
followup_suggestions: list[str] | None = None  # 仅 done 事件

# app/api/sse.py — done payload 增 followup_suggestions、session_title
# app/orchestrators/rag_qa.py — citations 之后、done 之前 best-effort 生成

# app/api/config.py
GET /api/config/features → followup_suggestions_enabled: bool

# 前端 sse.ts onDone(messageId, sessionTitle?, followupSuggestions?)
# ChatPanel 展示可点击追问条（开关开启后）
```

**③ 数据/DDL**：无。建议不落库，仅当次 SSE 展示。

**④ 处理流程**：
1. `followup_suggestions_enabled=False`（默认）→ `done` 不含 `followup_suggestions`，与现网一致。
2. 开启后：正常 `token`→`citations`→持久化→`generate`（非流式 `chat`）→ 解析至多 3 行中文问句 → `done` 附带 `followup_suggestions`。
3. 无检索结果短路路径不生成建议（无 chunk 上下文）。
4. LLM/解析异常或空结果：记录 warning，`done` 不附带字段（降级）。

**⑤ 配置/错误**：`FOLLOWUP_SUGGESTIONS_ENABLED`（默认 `False`）；失败不影响 `done` 的 `message_id` 与引用。

**⑥ 独立测试方案**（离线）：
- `LlmFollowupSuggestionGenerator` + `FakeLLM` 断言 3 条解析结果。
- `format_sse_event` 断言 `done` 含 `followup_suggestions` JSON。
- `answer_stream` 默认 OFF：`done.followup_suggestions is None`。
- 开启 ON：`done` 含 3 条；注入失败 generator → 降级为 `None`。
- 前端 vitest：`dispatchSseFrame` 解析 `followup_suggestions` 并回调 `onDone`。

**⑦ DoD**：答案后可展示可点击追问（开关 ON）；默认 OFF 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 vitest + build 全绿。

**⑧ 依赖与回退**：依赖 M4 `answer_stream`、`ILLMClient.chat`、检索 `ScoredChunk`；回退：`followup_suggestions_enabled=False`。

---

### IM30 语音输入 + TTS 朗读（批次 5 · P3 · 新功能）

**① 目标**：在浏览器端使用 Web Speech API 实现语音填入提问框与助手答案朗读；后端仅提供特性开关（默认关闭）；不支持时前端降级提示，不阻断主流程。

**② 接口/签名变更**：

```python
# app/config.py
voice_input_enabled: bool = False
tts_enabled: bool = False

# app/api/config.py
GET /api/config/features → voice_input_enabled, tts_enabled

# 前端 utils/webSpeech.ts
detectWebSpeechCapabilities() → { speechRecognition, speechSynthesis }
startVoiceInput({ onInterim, onFinal, onError, onEnd }) → VoiceInputController | null
speakText(text, { lang?, onEnd? }) → bool
stopSpeaking()
```

**③ 数据/DDL**：无。纯浏览器能力，无服务端音频流。

**④ 处理流程**：
1. `voice_input_enabled=False` 且 `tts_enabled=False`（默认）→ 前端不展示语音/朗读控件，与现网一致。
2. 开启 `voice_input_enabled`：输入区显示「语音输入」；点击启动 `SpeechRecognition`（`zh-CN`、interim+final）；识别结果填入 `el-input`；再次点击或 `onend` 停止。
3. 开启 `tts_enabled`：助手消息（非流式、有正文）显示「朗读」；`speechSynthesis.speak`；可「停止朗读」。
4. 浏览器无 API / 权限拒绝：Element Plus 提示中文说明，不抛未捕获异常。

**⑤ 配置/错误**：`VOICE_INPUT_ENABLED`、`TTS_ENABLED`（默认 `False`）；无新增 HTTP 错误码。

**⑥ 独立测试方案**（离线）：
- `httpx`：`/api/config/features` 默认两开关为 `false`；env 开启后为 `true`。
- 前端 vitest：mock `SpeechRecognition`/`speechSynthesis` 测 `webSpeech` 工具；mock flags 测 `ChatPanel` 按钮显隐与点击回调。

**⑦ DoD**：开关 ON 时语音输入与朗读可用；默认 OFF 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 vitest + build 全绿。

**⑧ 依赖与回退**：依赖 M1 前端对话面板；推荐 Chrome/Edge；回退：`voice_input_enabled=False` 且 `tts_enabled=False`。

---

### IM33 知识图谱视图（批次 5 · P3 · 新功能）

**① 目标**：从已入库文档的 chunk 文本用轻量规则抽取实体，构建文档–实体包含关系与同 chunk 实体共现边；`GET /api/knowledge-graph` 返回 `nodes`/`edges` JSON；前端可选 SVG 简图与边表；默认关闭，不引入图数据库或重型 NLP 依赖。

**② 接口/签名变更**：

```python
# app/config.py
knowledge_graph_enabled: bool = False
knowledge_graph_max_nodes: int = 150
knowledge_graph_max_edges: int = 300
knowledge_graph_max_chunks_per_document: int = 30

# app/interfaces/repository.py
def list_chunks_for_document(document_id, *, limit=None) -> list[ChunkRecord]: ...

# app/services/knowledge_graph.py
extract_entities_from_text(text) -> list[str]
build_knowledge_graph(documents, chunks_by_document, *, max_nodes, max_edges) -> KnowledgeGraphData

GET /api/knowledge-graph?document_ids=&kb_ids=
# → { nodes, edges, document_count, chunk_count, truncated }

# app/api/config.py
GET /api/config/features → knowledge_graph_enabled: bool

# 前端 fetchKnowledgeGraph / KnowledgeGraphPanel（开关 ON 时展示 Tab）
```

**③ 数据/DDL**：无新增关系表；MVP 请求时从 `chunks` 表读取并内存构图（规模由 `max_*` 截断）。

**④ 处理流程**：
1. `knowledge_graph_enabled=False`（默认）→ API 404；前端不展示「知识图谱」Tab。
2. 开启后：按可选 `document_ids`/`kb_ids` 过滤 `indexed` 文档；每文档最多读 `knowledge_graph_max_chunks_per_document` 个 chunk。
3. 规则抽取：中文 2–8 字、英文标识符；停用词过滤；节点 `document`/`entity`；边 `contains`（文档→实体）、`co_occurs`（实体共现，带 weight）。
4. 超 `max_nodes`/`max_edges` 时截断并 `truncated=true`。

**⑤ 配置/错误**：`KNOWLEDGE_GRAPH_ENABLED`（默认 `False`）；关闭时 `404 Knowledge graph is disabled`。

**⑥ 独立测试方案**（离线）：
- 单元：`extract_entities_from_text`、`build_knowledge_graph`、`filter_documents_for_graph`。
- `httpx`：默认 OFF 404；env 开启 + fake repo 返回 nodes/edges；`/config/features` 暴露开关。
- `SqlDocumentRepository.list_chunks_for_document` 单测。
- 前端 vitest：`KnowledgeGraphPanel` 开关显隐与 `fetchKnowledgeGraph` mock。

**⑦ DoD**：开关 ON 可展示文档关联简图；默认 OFF 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 vitest + build 全绿。

**⑧ 依赖与回退**：依赖 M6 解析入库、M11 `chunks` 存储；回退：`knowledge_graph_enabled=False`。

---

### IM34 多模态（图片 / 图表理解）（批次 5 · P3 · 新功能）

**① 目标**：在入库解析阶段为无文本层 PDF 页或独立图片生成可检索的中文视觉描述，注入 `ParsedSegment` 后与现有分块/嵌入流程一致；与 IM12 OCR 协同（有 OCR 时优先 OCR 文本，仅对仍无文本的页补视觉描述）；默认关闭，视觉 API 集成默认跳过。

**② 接口/签名变更**：

```python
# app/interfaces/vision.py
@runtime_checkable
class IVisionDescriber(Protocol):
    def describe_image_bytes(self, image_bytes, *, mime_type, hint) -> str: ...
    def describe_pdf_pages(self, file_path) -> list[ParsedSegment]: ...

# app/services/multimodal_parse.py
IMAGE_EXTENSIONS: frozenset[str]
def enrich_pdf_with_visual_descriptions(file_path, segments, *, vision_describer) -> list[ParsedSegment]: ...
def parse_image_file(file_path, *, vision_describer) -> list[ParsedSegment]: ...

# app/services/pdf_parse.py
def parse_pdf_with_optional_ocr(..., multimodal_enabled: bool = False, vision_describer: IVisionDescriber | None = None): ...

# app/services/vision_llm.py — create_vision_describer()；VisionDependencyMissingError
# app/services/vision_openai.py — OpenAiCompatibleVisionDescriber（MULTIMODAL_VISION_PROVIDER=openai_compatible 时）
# app/services/parser_langchain.py — multimodal_enabled / vision_describer；图片扩展名 supports

# app/config.py
multimodal_enabled: bool = False
multimodal_vision_provider: str = "none"  # none | openai_compatible
multimodal_vision_api_key / base_url / model: str

GET /api/config/features → multimodal_enabled: bool
```

**③ 数据/DDL**：无。视觉段 `position_meta` 增 `multimodal: true`、`vision: true`；图片文件增 `image: true`。

**④ 处理流程**：
1. `multimodal_enabled=False`（默认）→ 与现网一致；不支持 `.png/.jpg` 等入库。
2. 开启后：PDF 先文本层 → 可选 OCR（IM12）→ 对仍无文本的页渲染 PNG → `IVisionDescriber` 生成 `[页面视觉描述] …` 段；独立图片走 `parse_image_file`。
3. `create_vision_describer()` 在 `provider=none`（默认）时返回 `None`；解析时若开启多模态且无注入 → `VisionDependencyMissingError`（502）。
4. 可选：`MULTIMODAL_VISION_PROVIDER=openai_compatible` + API Key 启用 `OpenAiCompatibleVisionDescriber`（integration 测试，默认 skip）。

**⑤ 配置/错误**：`MULTIMODAL_ENABLED` 默认 `False`；上传 MIME 白名单增 `image/png` 等；`ScannedPdfError` 文案提示可开启多模态。

**⑥ 独立测试方案**（离线）：
- `_FakeVisionDescriber`：空白 PDF、混合页 PDF、PNG 图片解析。
- 有文本层 PDF 在 multimodal ON 时不重复生成视觉段；OCR 有结果时不为同页生成视觉段。
- `create_document_parser` / `get_settings().multimodal_enabled` 默认 OFF；`/config/features` 暴露开关。
- Integration：`@pytest.mark.integration` + 已配置 vision provider 时跑真实 API（未配置则 skip）。

**⑦ DoD**：开关 ON 且注入/配置视觉后端后，图片/无文本页内容可入库检索；默认 OFF 基线不变；ruff + `mypy --strict backend/app` + pytest 覆盖率 ≥90%；前端 `config` 类型与 vitest 兼容。

**⑧ 依赖与回退**：建议在 IM11/IM12 后叠加；与 OCR 不互斥；回退：`multimodal_enabled=False`（默认即回退）。M9 对话多模态消息为后续扩展，MVP 仅 M6 入库路径。

---

## 3. P2 / P3 改进模块设计纲要

> 给出接口/数据变更要点与独立测试方向；实施前按第 2 章模板细化。

| IM | 关键接口/数据变更 | 独立测试方向 |
| --- | --- | --- |
| ~~**IM04**~~ | （已细化，见 §IM04） | — |
| ~~**IM10**~~ | （已细化，见 §IM10） | — |
| ~~**IM11**~~ | （已细化，见 §IM11） | — |
| ~~**IM12**~~ | （已细化，见 §IM12） | — |
| ~~**IM13**~~ | （已细化，见 §IM13） | — |
| ~~**IM14**~~ | （已细化，见 §IM14） | — |
| ~~**IM21**~~ | （已细化，见 §IM21） | — |
| ~~**IM22**~~ | （已细化，见 §IM22） | — |
| ~~**IM23**~~ | （已细化，见 §IM23） | — |
| ~~**IM24**~~ | （已细化，见 §IM24） | — |
| ~~**IM25**~~ | （已细化，见 §IM25） | — |
| ~~**IM26**~~ | （已细化，见 §IM26） | — |
| ~~**IM27**~~ | （已细化，见 §IM27） | — |
| ~~**IM28**~~ | （已细化，见 §IM28） | — |
| ~~**IM29**~~ | （已细化，见 §IM29） | — |
| ~~**IM30**~~ | （已细化，见 §IM30） | — |
| ~~**IM33**~~ | （已细化，见 §IM33） | — |
| ~~**IM34**~~ | （已细化，见 §IM34） | — |

---

## 4. 模块独立性与测试矩阵

每个改进模块依赖**抽象接口**而非具体实现，可注入 fake 独立测试；外部服务仅在 integration 标记下触达。

| IM | 依赖的抽象/组件 | 离线替身 | 测试类型 | 需外部服务？ |
| --- | --- | --- | --- | --- |
| IM01 | IEmbedder/IVectorStore/仓储 | fake（含慢 fake） | 单元+并发 | 否 |
| IM02 | IVectorStore/IDocumentRepository | fake（可抛错） | 单元 | 否 |
| IM19 | IngestionOrchestrator | fake orchestrator | 接口(httpx) | 否 |
| IM06 | IReranker/IVectorStore/IEmbedder | fake reranker；bge mock | 单元(+integration) | 重排模型仅 integration |
| IM07 | RetrievalService/ILLMClient | fake retrieval/LLM | 单元 | 否 |
| IM08 | ILLMClient | fake LLM（带[n]） | 单元 | 否 |
| IM09 | IQueryRewriter/RetrievalService/ILLMClient | fake rewriter + fake vector | 单元 | 否 |
| IM10 | ISearchScopeFilterBuilder/RetrievalService | fake vector + filter builder | 单元 | 否 |
| IM11 | IChunkStrategy | DefaultChunkStrategy / StructureAware | 单元 | 否 |
| IM14 | IContextSummarizer/ISessionRepository/ILLMClient | fake summarizer + 内存 repo | 单元 | 否 |
| IM31 | RetrievalService | fake retrieval | 单元 | 否 |
| IM05 | IDocumentRepository | fake repo / 内存 SQLite | 单元 | 否 |
| IM15 | MetricsSink/ILLMClient | fake sink/LLM | 单元 | 否 |
| IM16 | 各依赖探活 | fake（ok/error） | 接口(httpx) | 否（mock） |
| IM17 | 中间件 | — | 接口(httpx) | 否 |
| IM18 | Settings | env 构造 | 单元 | 否 |
| IM03 | IEmbedder | fake embedder（计数） | 单元 | 否 |
| IM20 | Settings/中间件 | — | 接口(httpx) | 否 |
| IM32 | 测试基座 | qdrant `:memory:`/fake LLM | 基座 | 可选 |

> 结论：除 IM06 的真实重排模型、IM12/IM34 的 OCR/视觉、IM32 的真实 Qdrant 走 `@pytest.mark.integration` 外，**所有模块均可完全离线、相互独立地单测**。

---

## 5. 实施次序、回归基线与验收

| 批次 | IM | 退出标准 |
| --- | --- | --- |
| 0 | IM32 | 默认 `pytest` 全绿；`-m integration` 在起 Qdrant 后全绿 |
| 1 | IM01、IM02、IM19 | 并发非阻塞测试通过；无孤儿向量；上传 413/415 用例通过 |
| 2 | IM06、IM07、IM08、IM31 | 重排开关均有测试；空依据短路；引用对齐；评估报告可出 |
| 3 | IM05、IM15、IM16、IM17、IM18、IM03、IM20 | 各模块单测+接口测试通过；默认配置行为不变 |
| 4–5 | P2/P3 | 按各 IM 细化设计后实施 |

**回归基线**：每批完成须保持现有 `pytest`（后端 175 passed）+ frontend `vitest`（8 passed）全绿、`ruff` + `mypy --strict` 零错误；新增功能补齐对应单测使 `app` 覆盖率 ≥90%。

---

## 6. 风险与回退

- **IM01 异步化**：阶段 A（线程池）风险低、可逐函数灰度回退；阶段 B（全异步驱动）触及 M10/M11 与所有调用方，单独立项并以 IM32 全程护航。
- **IM06 混合检索**：稀疏向量需 M7 输出 + M10 集合配置同时就绪并可能需数据迁移；建议**先上纯 reranker**（无迁移）拿到主要收益，混合检索作为后续可选项。
- ~~**IM21 多库/标签**~~：已采用单集合 + payload 过滤；见 §IM21。
- **统一回退策略**：所有增强默认 OFF（重排/混合/鉴权/限流/阈值=0），任何一项异常均可通过配置开关快速回退到当前线上行为。

---

> 说明：本文档依据 `doc/high-level-improvement.md` 的模块划分编写，确保模块间通过抽象接口解耦、可独立测试；未改动任何现有代码。下一步可按“批次 0→1→2→3”进入实现，每个 IM 配套单测并维持回归基线。
