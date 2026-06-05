# 总体进度（Progress）

> **MVP 完成**（2026-06-04）：M0–M14 全部勾选，后端 175 passed，前端 vitest + build 通过。

> 关联：`doc/proposal.md`、`doc/detailed-design.md`

> 勾选表示该模块"全部子任务完成且 DoD 达成"。各模块子任务见 `doc/tasks/<module>.md`。



## 基础与跨切面

- [x] M0 项目脚手架与共享接口契约 — `M0-foundation.md` — 2026-06-04，覆盖率 100%

- [x] M13 配置与密钥管理 — `M13-config.md` — 2026-06-04，覆盖率 100%

- [x] M14 日志与错误处理 — `M14-logging.md` — 2026-06-04，覆盖率 100%



## 存储层

- [x] M12 文件存储 — `M12-file-store.md` — 2026-06-04，LocalFileStore + DI

- [x] M11 元数据/会话存储 — `M11-repository.md` — 2026-06-04，SqlDocumentRepository + SqlSessionRepository + DI

- [x] M10 向量存储（Qdrant） — `M10-vector-qdrant.md` — 2026-06-04，QdrantVectorStore + DI



## 能力服务层

- [x] M6 文档解析服务 — `M6-document-parser.md` — 2026-06-04，LangchainDocumentParser + 五格式 + DI

- [x] M7 嵌入服务（BGE） — `M7-embedding-bge.md` — 2026-06-04，BgeEmbedder + mock 单测

- [x] M9 LLM 接入（DeepSeek） — `M9-llm-deepseek.md` — 2026-06-04，DeepSeekLLMClient + DI

- [x] M8 检索服务 — `M8-retrieval.md` — 2026-06-04，RetrievalService + IReranker + DI



## 业务编排层

- [x] M5 会话管理 — `M5-conversation.md` — 2026-06-04，ConversationManager + 裁剪 + DI

- [x] M3 文档处理编排 — `M3-ingestion.md` — 2026-06-04，IngestionOrchestrator + 去重/重试 + DI

- [x] M4 RAG 问答编排 — `M4-rag-qa.md` — 2026-06-04，RagQaOrchestrator + citations + DI



## 接口层与前端

- [x] M2 API 接口层 — `M2-api-layer.md` — 2026-06-04，REST+SSE + dependency_overrides 离线单测

- [x] M1 前端应用 — `M1-frontend.md` — 2026-06-04，Vue3+Element Plus+SSE，vitest 8 passed



## 预留模块（后续 · 非 MVP）

- [x] R1 自然语言搜索 — `R1-search.md` — 2026-06-04，`POST /api/search` + 前端搜索页

- [x] R2 总结归纳 — `R2-summarize.md` — 2026-06-04，`POST /api/summarize` SSE + 前端总结页

- [x] R3 写作辅助 — `R3-writing.md` — 2026-06-04，`POST /api/write` SSE + 前端写作页

- [x] R4 知识库管理 — `R4-kb-management.md` — 2026-06-04，重索引 API + 前端入口



---



## 建议实施顺序（依赖驱动）

1. **M0**（脚手架 + 接口契约）→ 必须最先

2. **M13、M14**（配置、日志）

3. **存储层**：M12 → M11 → M10

4. **能力服务层**：M6、M7、M9（可并行）→ M8（依赖 M7/M10 接口）

5. **编排层**：M5 → M3 → M4

6. **接口层 M2** → **前端 M1**（前端可用 mock 提前并行）

7. **MVP 端到端冒烟测试**

8. **预留 R1–R4**（按需）



> 提示：得益于接口抽象 + 依赖注入，能力服务层与编排层可并行开发，各自用 fake 实现独立测试。



---



## 进度备注

- 2026-06-04：MVP 收尾；修复 `test_m2_api` / `test_m4_rag_qa` mypy strict 告警（`mypy backend` 58 文件零错误）；全仓 ruff/mypy/pytest 175 passed + frontend vitest 8 passed。
- 2026-06-04：完成 M0/M13/M14；全仓 ruff/mypy strict/pytest 16 passed，app 覆盖率 100%。
- 2026-06-04：完成 M12 文件存储；pytest 全绿，app 覆盖率 ≥90%。
- 2026-06-04：完成 M11 元数据/会话 SQLite 仓储；41 passed，app 覆盖率 99%。
- 2026-06-04：完成 M10 Qdrant 向量存储；pytest 全绿（integration 默认跳过），app 覆盖率 ≥90%。
- 2026-06-04：完成 M9 DeepSeek LLM；离线 mock 测试 + 可选 integration，app 覆盖率 ≥90%。
- 2026-06-04：完成 M7 BGE 嵌入；MockBgeBackend 离线单测，DI 注入，app 覆盖率 ≥90%。
- 2026-06-04：完成 M6 文档解析；五格式样例单测 + chunk_segments，DI 注入，全仓 ruff/mypy/pytest 全绿。
- 2026-06-04：完成 M8 检索服务；fake 离线单测 + IReranker 扩展位 + DI，app 覆盖率 ≥90%。
- 2026-06-04：完成 M5 会话管理；内存假仓储单测 + IContextSummarizer 扩展位 + DI。
- 2026-06-04：完成 M3 文档入库编排；全链路 fake 离线单测 + 哈希去重/失败重索引 + DI，149 passed，app 覆盖率 ≥95%。
- 2026-06-04：完成 M4 RAG 问答编排；answer_stream 事件流 + 多轮上下文 + citations 落库 + DI，163 passed，app 覆盖率 ≥94%。
- 2026-06-04：完成 M2 API 接口层；文档/会话/聊天 SSE + CORS + M14 错误映射 + IngestionOrchestrator.delete_document，175 passed，app 覆盖率 ≥93%。
- 2026-06-04：完成 M1 前端；文档/会话/聊天+出处+SSE 流式，Vite 代理 `/api`，vitest 8 passed，`npm run build` 通过；全仓 pytest 175 passed。
- 2026-06-04：完成 R1–R4 预留模块；新增 search/summarize/write/reindex API 与前端搜索/总结/写作/重索引；**E2E 已添加**（`backend/tests/test_e2e.py`，`scripts/e2e.ps1`，`make e2e`）。
- **E2E 运行**：一键 `.\scripts\e2e.ps1`（自动加载 `.env`、尝试启动 Qdrant）。pytest/e2e 用例内仍设 `BGE_USE_MOCK=true`；生产/本地开发默认 `.env.example` 为 `BGE_USE_MOCK=false` + `pip install -e ".[embedding]"`。**聊天与总结**需有效 `DEEPSEEK_API_KEY`，无 key 时对应用例 skip；搜索/上传用例始终运行。


