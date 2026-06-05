# 改进总体进度（Progress · Improvement）

> **改进迭代完成** · 2026-06-05T01:42:00+08:00（IM01–IM34 全部 DoD 达成）

> 关联：`doc/improvement-plan.md`、`doc/high-level-improvement.md`、`doc/improvement-detailed-design.md`
> 勾选表示该模块“全部子任务完成且 DoD 达成”。各模块子任务见 `doc/tasks-imp/IMxx-*-imp.md`。
> 范围：全部 34 个改进模块（IM01–IM34）。P0/P1 任务详尽；P2/P3 基于设计纲要，实施前需细化。

## 状态总览

- 总模块数：34
- 已完成：34 / 34
- 当前批次：批次 5 已完成（IM34 多模态为最后一项）

---

## 批次 0 · 质量基座（先做）

- [x] IM32 集成测试默认可运行化 — `IM32-test-infra-imp.md` — P1

## 批次 1 · P0 稳健与安全

- [x] IM01 同步调用异步化（线程池卸载） — `IM01-async-offload-imp.md` — P0
- [x] IM02 入库事务性与失败补偿 — `IM02-ingest-compensation-imp.md` — P0
- [x] IM19 上传大小 / MIME 校验 — `IM19-upload-guard-imp.md` — P0

## 批次 2 · P1 检索质量

- [x] IM06 重排 + 混合检索 — `IM06-rerank-hybrid-imp.md` — P1
- [x] IM07 相似度阈值与“无依据”短路 — `IM07-score-threshold-imp.md` — P1
- [x] IM08 引用与答案对齐 — `IM08-citation-alignment-imp.md` — P1
- [x] IM31 检索/答案质量评估集与面板 — `IM31-eval-harness-imp.md` — P1

## 批次 3 · P1 性能、运维与安全加固

- [x] IM05 仓储按 ID 查询 — `IM05-repo-get-document-imp.md` — P1
- [x] IM15 调用指标与成本统计 — `IM15-metrics-imp.md` — P1
- [x] IM16 真实健康检查 — `IM16-health-readiness-imp.md` — P1
- [x] IM17 请求级 trace id — `IM17-trace-id-imp.md` — P1
- [x] IM18 启动期配置校验 — `IM18-config-validation-imp.md` — P1
- [x] IM03 嵌入分批与限流重试 — `IM03-embed-batching-imp.md` — P1
- [x] IM20 最简鉴权与速率限制 — `IM20-auth-ratelimit-imp.md` — P1

## 批次 4 · P2 功能增强（纲要，需细化）

- [x] IM09 查询改写 / 多查询（HyDE） — `IM09-query-rewrite-imp.md` — P2
- [x] IM10 按文档 / 标签过滤问答 — `IM10-scoped-qa-imp.md` — P2
- [x] IM11 中文 / Markdown 结构感知分块 — `IM11-chinese-chunking-imp.md` — P2
- [x] IM14 上下文摘要压缩 — `IM14-context-summary-imp.md` — P2
- [x] IM25 多 LLM / 本地模型适配 — `IM25-multi-llm-imp.md` — P2
- [x] IM26 SSE 阶段事件 — `IM26-sse-stages-imp.md` — P2
- [x] IM27 出处精确定位与 PDF 高亮跳转 — `IM27-pdf-highlight-imp.md` — P2

## 批次 5 · P3 探索性扩展（纲要，需细化）

- [x] IM04 并发入库去重加锁 — `IM04-ingest-lock-imp.md` — P2/P3
- [x] IM12 扫描版 PDF 检测与 OCR — `IM12-ocr-imp.md` — P3
- [x] IM13 表格 / PPT 结构化解析 — `IM13-table-parsing-imp.md` — P3
- [x] IM21 多知识库 / 标签 / 分组 — `IM21-multi-kb-imp.md` — P3
- [x] IM22 URL / 网页导入 — `IM22-url-import-imp.md` — P3
- [x] IM23 文件夹监听自动入库 — `IM23-folder-watch-imp.md` — P3
- [x] IM24 近似重复文档检测 — `IM24-near-duplicate-imp.md` — P3
- [x] IM28 对话导出 / 分享 — `IM28-conversation-export-imp.md` — P3
- [x] IM29 追问建议 / 相关问题 — `IM29-followup-suggestions-imp.md` — P3
- [x] IM30 语音输入 + TTS 朗读 — `IM30-voice-tts-imp.md` — P3
- [x] IM33 知识图谱视图 — `IM33-knowledge-graph-imp.md` — P3
- [x] IM34 多模态（图片 / 图表理解） — `IM34-multimodal-imp.md` — P3

---

## 实施与回归约定

- 实施顺序：批次 0 → 1 → 2 → 3 → 4 → 5。
- 回归基线：每批完成须保持后端 `pytest`（现 432 passed）+ 前端 `vitest`（现 17 passed）全绿、`ruff` + `mypy --strict` 零错误；新增功能补单测使 `app` 覆盖率 ≥90%。
- 默认开关：所有增强默认 OFF（重排/混合/鉴权/限流/阈值=0），可灰度、可快速回退。

## 进度备注

- 2026-06-04：初始化改进任务清单，34 个模块文件 + 本进度文件创建，全部未开始。
- 2026-06-04：**IM32 完成**。conftest 新增 `qdrant_memory` / `qdrant_service` / `fake_llm`；`tests/fakes.py` 统一 `FakeLLM`；`test_m10` 内存流默认套件可跑、新增 `test_qdrant_service_*` integration；README 测试分层。验收：ruff 全绿；`mypy --strict` 对 `app`+IM32 测试文件零错误（全量 `mypy backend` 仍有 7 个历史测试文件债务）；默认 pytest **219 passed**、5 deselected；`pytest -m integration` **2 passed**；覆盖率 **90.39%**（`pytest backend --cov=backend/app`）。附带修复：`test_m13` 默认值隔离 `.env`；`pyproject` coverage.paths + 行覆盖率阈值对齐根目录 pytest。
- 2026-06-04：**IM02 完成**。`IngestionOrchestrator.ingest` 在 `add_chunks` 失败时先 `delete_by_document` 补偿；`_mark_failed` 兜底向量清理；重索引仍依赖 `_prepare_reindex` 先删向量（幂等）。新增 `test_im02_ingest_compensation.py`（fake 离线）。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **225 passed**、5 deselected；覆盖率 **90.57%**。
- 2026-06-04：**IM19 完成**。`IUploadGuard` + `ConfiguredUploadGuard`；`max_upload_size_mb`/`allowed_upload_mime` 配置；上传端点流式限大小 + MIME 白名单（413/415）；`parser.supports` 扩展名二次校验保留。新增 `test_im19_upload_guard.py`（fake + httpx）。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **234 passed**、5 deselected；覆盖率 **90.68%**。
- 2026-06-04：**IM06 完成**。`ScoredChunk.rerank_score`；`rerank_enabled`/`retrieve_candidate_k`/`hybrid_search_enabled` 配置（默认 OFF）；`BgeReranker` + `RetrievalService` 候选召回→精排→截断；DI 按开关注入、加载失败降级；混合检索接口位（`embed_sparse`/`sparse_vector`）默认不触发。新增 `test_im06_rerank_hybrid.py`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest 全绿、覆盖率 ≥90%。
- 2026-06-04：**IM07 完成**。`score_threshold=0.0`（0=不过滤）；`RagQaOrchestrator` 检索传阈值、空/全低分短路固定话术且不调用 `chat_stream`；与 IM06 共用 `rerank_score or score` 过滤；DI 注入。新增 `test_im07_score_threshold.py`。验收：ruff；`mypy --strict backend/app`；默认 pytest + 覆盖率 ≥90%。
- 2026-06-04：**IM08 完成**。`Citation.index`/`Citation.cited`、`QAEvent.cited_indices`；`citation_alignment_enabled=False`（默认 OFF）；`ICitationAligner` + `RegexCitationAligner`；prompt 要求 `[n]`；SSE 仅推送被引用项（无编号回退全部）；持久化保留全量并标 `cited`。新增 `test_im08_citation_alignment.py`；前端 `Citation`/`CitationList`/`sse` 兼容。验收：ruff；`mypy --strict backend/app`；pytest + 覆盖率 ≥90%。
- 2026-06-04：**IM31 完成**。`eval_enabled=False`（默认 OFF）；`IEvalHarness` + `OfflineEvalHarness`；`app/eval/metrics.py`（recall@k/MRR/citation_coverage）；`backend/eval/dataset.jsonl`（15 条）；CLI `backend/eval/run_eval.py`（`--mock`/`--compare-rerank`）；`POST /api/eval/run`（开 eval 后可用）；配置快照对接 IM06/IM07/IM11。新增 `test_im31_eval_harness.py`。验收：ruff；`mypy --strict backend/app`；默认 pytest **293 passed**、6 deselected；覆盖率 **92.12%**。
- 2026-06-04：**IM15 完成**。`metrics_enabled=False`（默认 OFF）；`IMetricsSink` + `CallMetric`/`LoggingMetricsSink`；`DeepSeekLLMClient`/`RetrievalService` 注入 sink 记录 token/耗时/命中数；best-effort 不影响主流程。新增 `test_im15_metrics.py`（fake 离线）。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **316 passed**、6 deselected；覆盖率 **92.36%**。
- 2026-06-04：**IM16 完成**。保留轻量 `GET /health`；新增 `GET /health/ready`（`readiness_enabled=False` 默认全 `skipped`）；开启后并发探测 Qdrant `get_collections()`、DB `SELECT 1`、DeepSeek 浅探（`deepseek_health_probe=False` 默认 `skipped`）；`run_sync` 线程池 + 超时；任一 `error` → `degraded`（HTTP 200）。新增 `test_im16_health_readiness.py`（fake 离线 + `@pytest.mark.integration`）。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **333 passed**、7 deselected；覆盖率 **91.05%**。
- 2026-06-04：**IM17 完成**。`TraceMiddleware` 读取/生成 `X-Request-Id`（12 位 hex），`trace_id_var` 贯穿请求；`TraceIdFilter` + `configure_logging` 日志格式 `trace=%(trace_id)s`；响应头回写（含 SSE）。新增 `test_im17_trace_id.py`（httpx + filter 单测 + SSE）。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **340 passed**、7 deselected；覆盖率 **91.14%**。
- 2026-06-04：**IM18 完成**。`Settings` 增 `model_validator`：`dashscope` 缺 `DASHSCOPE_API_KEY`、`EMBEDDING_DIMENSIONS` 与 `expected_embedding_dimensions`（默认 1024）不一致时 fail-fast；`bge_use_mock` 豁免 key 校验；`config_validation_enabled` 可关闭校验；`lifespan` 捕获 `ValueError` 打印中文后中止。`conftest` 在导入 `app.main` 前设置 `BGE_USE_MOCK=true`。新增 `test_im18_config_validation.py`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **349 passed**、7 deselected；覆盖率 **92.57%**。
- 2026-06-04：**IM03 完成**。`embedding_batch_size=32`；`embed_in_batches` + M3 `ingest` 经 `run_sync` 分批嵌入；DashScope `invoke_with_retry_sync` 对 429/超时指数退避。新增 `test_im03_embed_batching.py`（fake 离线）。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **358 passed**、7 deselected；覆盖率 **92.62%**。
- 2026-06-04：**IM20 完成**。`auth_enabled=False`/`rate_limit_per_minute=0`（默认全放行）；`UnauthorizedError`(401)/`RateLimitedError`(429)；`require_auth` 挂载 `api_router`；`RateLimitMiddleware` 进程内滑动窗口；`/health`/`/health/ready` 豁免。新增 `test_im20_auth_ratelimit.py`（httpx 离线）；README 安全说明。验收：ruff；`mypy --strict backend/app`；pytest + 覆盖率 ≥90%。
- 2026-06-04：**IM09 完成**。`query_rewrite_enabled=False`（默认 OFF）；`IQueryRewriter` + `LlmQueryRewriter`（`multi_query`/`hyde`/`both`）；`RetrievalService.retrieve_fused` + RRF 融合；`RagQaOrchestrator` 检索前可选扩展查询；LLM 失败回退原问句。`doc/improvement-detailed-design.md` §IM09 完整细化。新增 `test_im09_query_rewrite.py`。验收：ruff；`mypy --strict backend/app`；默认 pytest **381 passed**、7 deselected；覆盖率 **91.39%**。
- 2026-06-04：**IM10 完成**。`scoped_qa_enabled=False`（默认 OFF）；`ISearchScopeFilterBuilder` + `DefaultSearchScopeFilterBuilder`；`ChatRequest`/`SearchRequest` 增 `document_ids?`/`tags?`；`RagQaOrchestrator`/`SearchOrchestrator` 透传 filter 至 `RetrievalService`；Qdrant `MatchAny` 多文档/标签过滤；前端 `DocumentScopeSelector`（对话+搜索）。`doc/improvement-detailed-design.md` §IM10 完整细化。新增 `test_im10_scoped_qa.py`；前端 `sse.test.ts`/`search.test.ts`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **395 passed**、7 deselected；覆盖率 **91.22%**；前端 vitest **17 passed** + build 全绿。
- 2026-06-05：**IM11 完成**。`chinese_chunking_enabled=False` / `markdown_structure_chunking_enabled=False`（默认 OFF）；`IChunkStrategy` + `DefaultChunkStrategy` / `StructureAwareChunkStrategy`；中文 `CHINESE_SEPARATORS`；Markdown `MarkdownHeaderTextSplitter` + 标题面包屑前缀；`IngestionOrchestrator` DI 注入 `create_chunk_strategy`；`EvalConfigSnapshot` 增 IM11 开关。`doc/improvement-detailed-design.md` §IM11 完整细化。新增 `test_im11_chinese_chunking.py`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **407 passed**、7 deselected；覆盖率 **91.07%**。
- 2026-06-05：**IM14 完成**。`context_summary_enabled=False`（默认 OFF）；`IContextSummarizer` + `LlmContextSummarizer`；`sessions.summary` 列 + 迁移；`get_trimmed_context` 超阈值时摘要 + 近轮；`context_summary_keep_recent_turns=4`；复用 `max_context_turns`/`max_context_tokens` 触发。`doc/improvement-detailed-design.md` §IM14 完整细化。新增 `test_im14_context_summary.py`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **419 passed**、7 deselected；覆盖率 **90.95%**。
- 2026-06-05：**IM25 完成**。`llm_provider=deepseek`（默认）；`OllamaLLMClient` + `create_llm_client` 工厂；`ollama_base_url`/`ollama_model`/`llm_timeout_sec`/`llm_max_retries` 配置；DI 经工厂注入。`doc/improvement-detailed-design.md` §IM25 完整细化。新增 `test_im25_multi_llm.py`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **428 passed**、7 deselected；覆盖率 **91.01%**。
- 2026-06-05：**IM26 完成**。`sse_stage_events_enabled=False`（默认 OFF）；`QAEventType` 增 `stage`、`QAStageName`；`RagQaOrchestrator` 检索/生成前下发 `retrieving`/`generating`；`format_sse_event` 序列化 stage；前端 `onStage` + `ChatPanel` 阶段提示。`doc/improvement-detailed-design.md` §IM26 完整细化。新增 `test_im26_sse_stages.py`；`sse.test.ts` 增 stage 用例。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **432 passed**、7 deselected；覆盖率 **91.06%**；前端 vitest **17 passed** + build 全绿。
- 2026-06-05：**IM27 完成**。`pdf_source_preview_enabled=False`（默认 OFF）；`GET /api/documents/{id}/raw` 原始文件流；`GET /api/config/features`；`document_raw` 路径解析；前端 `PdfSourcePreviewDialog` iframe `#page=N` + snippet 高亮；`CitationList` 对 IM08 `cited` PDF 显示「查看原文」。`doc/improvement-detailed-design.md` §IM27 完整细化。新增 `test_im27_pdf_highlight.py`；前端 `citation-preview.test.ts`/`CitationList.test.ts`/`config.test.ts`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **438 passed**、7 deselected；覆盖率 **90.79%**；前端 vitest **24 passed** + build 全绿。
- 2026-06-05：**IM04 完成**。`documents.file_hash` 唯一约束 + `_migrate_documents_file_hash_unique`；`lock_for_file_hash` 进程内 `asyncio.Lock`；`DuplicateFileHashError` + 编排幂等；`ingest` → `_ingest_locked`。`doc/improvement-detailed-design.md` §IM04 完整细化。新增 `test_im04_ingest_lock.py`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **442 passed**、7 deselected；覆盖率 **90.71%**。
- 2026-06-05：**IM12 完成**。`ocr_enabled=False`（默认 OFF）；`ScannedPdfError` 无文本层明确提示；`IOcrEngine` + `RapidOcrEngine`（可选 `[ocr]`）；`pdf_parse` / `create_document_parser`；DI 注入。`doc/improvement-detailed-design.md` §IM12 完整细化。新增 `test_im12_ocr.py`（离线 + `@pytest.mark.integration`）。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **451 passed**、8 deselected；覆盖率 **90.14%**。
- 2026-06-05：**IM13 完成**。`structured_table_parsing_enabled=False`（默认 OFF）；`table_parse.py`（xlsx/pptx → Markdown 表、`merges`/`structured_table` 元数据、100 行分块）；`LangchainDocumentParser` / `create_document_parser`；`format_position_label` 列区间与 pptx 表索引。`doc/improvement-detailed-design.md` §IM13 完整细化。新增 `test_im13_table_parsing.py`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **460 passed**、8 deselected；覆盖率 **90.15%**。
- 2026-06-05：**IM21 完成**。`multi_kb_enabled=False`（默认 OFF）；`knowledge_bases` 表 + `documents.kb_id`/`tags` 迁移；单集合 payload `kb_id`/`tags`；`IKnowledgeBaseRepository` + `/api/knowledge-bases` CRUD；上传/PATCH 文档归属；`ChatRequest`/`SearchRequest` 增 `kb_ids` 与 IM10 filter 对齐；`GET /config/features` 暴露开关。`doc/improvement-detailed-design.md` §IM21 完整细化。新增 `test_im21_multi_kb.py`；前端 KB 管理/选库/按库问答。验收：ruff；`mypy --strict backend/app`；pytest + 覆盖率 ≥90%；前端 vitest + build。
- 2026-06-05：**IM22 完成**。`url_import_enabled=False`（默认 OFF）；`IUrlFetcher`/`IWebContentExtractor` + `HttpUrlFetcher`/`HtmlWebContentExtractor`；`ingest_url`；`POST /api/documents/import-url`；超时/编码/大小限制；URL hash 去重。`doc/improvement-detailed-design.md` §IM22 完整细化。新增 `test_im22_url_import.py`（fake 离线）；前端「导入网页」。验收：ruff；`mypy --strict backend/app`；pytest + 覆盖率 ≥90%。
- 2026-06-05：**IM23 完成**。`folder_watch_enabled=False`（默认 OFF）；`FolderWatchService` + `WatchdogFileEventSource`；JSON 已处理快照；`lifespan` 启停；`FakeFileEventSource` 离线单测。`doc/improvement-detailed-design.md` §IM23 完整细化。新增 `test_im23_folder_watch.py`；依赖 `watchdog`。验收：ruff；`mypy --strict backend/app`；默认 pytest **514 passed**、8 deselected；覆盖率 ≥90%。
- 2026-06-05：**IM24 完成**。`near_duplicate_detection_enabled=False`（默认 OFF）；`INearDuplicateDetector` + `VectorNearDuplicateDetector`；首块向量代表、`top_k=5` 排除自身后取最高分；`IngestResult`/`DocumentUploadResponse`/`DocumentReindexResponse` 增 `warnings`；`near_duplicate_similarity_threshold=0.92`。`doc/improvement-detailed-design.md` §IM24 完整细化。新增 `test_im24_near_duplicate.py`（fake 离线）。验收：ruff；`mypy --strict backend/app`；默认 pytest **525 passed**、8 deselected；覆盖率 **90.22%**。
- 2026-06-05：**IM28 完成**。`conversation_export_enabled=False`（默认 OFF）；`GET /api/sessions/{id}/export?format=md`；`conversation_export.py` 组装消息+引用 Markdown（RFC 5987 文件名）；`GET /config/features` 暴露开关；前端 `exportSessionMarkdown` + ChatPanel「导出 Markdown」。`doc/improvement-detailed-design.md` §IM28 完整细化。新增 `test_im28_conversation_export.py`；前端 `sessions-export.test.ts`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **532 passed**、8 deselected；覆盖率 **90.32%**；前端 vitest **25 passed** + build 全绿。
- 2026-06-05：**IM29 完成**。`followup_suggestions_enabled=False`（默认 OFF）；`IFollowupSuggestionGenerator` + `LlmFollowupSuggestionGenerator`；`done` SSE 附带 `followup_suggestions`（失败静默降级）；`GET /config/features` 暴露开关；前端 ChatPanel 可点击追问。`doc/improvement-detailed-design.md` §IM29 完整细化。新增 `test_im29_followup_suggestions.py`；`sse.test.ts` 增 done 建议用例。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **538 passed**、8 deselected；覆盖率 **90.32%**；前端 vitest **25 passed** + build 全绿。
- 2026-06-05：**IM30 完成**。`voice_input_enabled=False` / `tts_enabled=False`（默认 OFF）；`GET /config/features` 暴露开关；前端 `utils/webSpeech.ts`（SpeechRecognition/SpeechSynthesis、`zh-CN`、浏览器降级）；`ChatPanel` 语音输入与「朗读」按钮。`doc/improvement-detailed-design.md` §IM30 完整细化。新增 `test_im30_voice_tts.py`；`webSpeech.test.ts` / `ChatPanel.voice.test.ts`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **540 passed**、8 deselected；覆盖率 **90.33%**；前端 vitest **34 passed** + build 全绿。
- 2026-06-05：**IM33 完成**。`knowledge_graph_enabled=False`（默认 OFF）；`list_chunks_for_document`；`knowledge_graph.py` 规则实体抽取 + chunk 共现边；`GET /api/knowledge-graph` 返回 nodes/edges JSON；`GET /config/features` 暴露开关；前端 `KnowledgeGraphPanel`（SVG 简图 + 边表，Tab 按开关显示）。`doc/improvement-detailed-design.md` §IM33 完整细化。新增 `test_im33_knowledge_graph.py`；`knowledgeGraph.test.ts` / `KnowledgeGraphPanel.test.ts`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **548 passed**、8 deselected；覆盖率 **90.36%**；前端 vitest **37 passed** + build 全绿。
- 2026-06-05：**IM34 完成**（改进迭代收官）。`multimodal_enabled=False`（默认 OFF）；`IVisionDescriber` + `multimodal_parse` / `vision_llm` / 可选 `OpenAiCompatibleVisionDescriber`；PDF 无文本页与图片文件注入 `[视觉描述]` 段；与 IM12 OCR 协同（OCR 优先）；`effective_allowed_upload_mime` 仅在多模态 ON 时放行图片 MIME。`doc/improvement-detailed-design.md` §IM34 完整细化。新增 `test_im34_multimodal.py`；前端 `config` 增 `multimodal_enabled`。验收：ruff 全绿；`mypy --strict backend/app` 零错误；默认 pytest **565 passed**、9 deselected；覆盖率 **90.06%**；前端 vitest **37 passed** + build 全绿；`scripts/e2e.ps1` **3 passed**。