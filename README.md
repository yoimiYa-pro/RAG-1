# 个人知识库 RAG 系统

基于 FastAPI + Vue 3 的私有文档问答系统。设计文档见 `doc/`。

## 环境要求

- Python 3.11+
- Docker（用于 Qdrant）
- Node.js 18+（前端，M1 阶段）

## 快速开始

### 1. 创建虚拟环境（必须使用 venv，禁止全局安装）

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,embedding]"
```

`[embedding]` 安装 `sentence-transformers`（及 PyTorch），用于本地 **BGE-M3** 向量化。仅跑单元测试可只装 `[dev]`（pytest 通过 `conftest` 使用 mock 嵌入）。

或使用脚本：

```powershell
.\scripts\dev.ps1 install
```

### 嵌入模型（固定 1024 维，与 Qdrant 一致）

通过 `EMBEDDING_PROVIDER` 在**本地 BGE** 与 **阿里云百炼 DashScope** 之间切换（切换前请保证库内向量均为同一维度，默认 1024）。

| 变量 | 说明 |
|------|------|
| `EMBEDDING_PROVIDER` | `dashscope`（默认）或 `local` |
| `EMBEDDING_DIMENSIONS` | 向量维度，保持 `1024`（与 Qdrant `kb_chunks` 一致） |
| `BGE_MODEL_PATH` | 本地 BGE：目录或 `BAAI/bge-m3` |
| `BGE_USE_MOCK` | `true` = 离线 mock（测试用） |
| `BGE_DEVICE` | 本地 BGE 设备：`cpu` / `cuda` / `auto` |
| `DASHSCOPE_API_KEY` | 百炼 API Key（`EMBEDDING_PROVIDER=dashscope` 时必填） |
| `DASHSCOPE_BASE_URL` | 默认 `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `DASHSCOPE_EMBEDDING_MODEL` | 默认 `text-embedding-v4`（支持 `dimensions=1024`） |

**DashScope 示例**（与官方 OpenAI 兼容接口一致）：

```env
EMBEDDING_PROVIDER=dashscope
DASHSCOPE_API_KEY=你的百炼Key
DASHSCOPE_EMBEDDING_MODEL=text-embedding-v4
EMBEDDING_DIMENSIONS=1024
```

> 若曾在本地 BGE 下入库，切换到云端后建议**重新索引**文档，或清空 Qdrant 集合后再入库，避免混用不同模型产生的向量。
| `BGE_USE_QUERY_INSTRUCTION` | 查询向量是否加检索前缀（默认 `true`） |

首次使用 HuggingFace id 或空目录时，`sentence-transformers` 会下载权重（约 **2GB** 磁盘，视网络需数分钟）。可将模型预先放到 `BGE_MODEL_PATH` 以避免重复下载。

### 2. 配置环境变量

```powershell
copy .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY 等；BGE 见上文「嵌入模型」一节
```

预下载 BGE 权重（可选，避免首次启动在线拉取）：

```powershell
pip install huggingface_hub
huggingface-cli download BAAI/bge-m3 --local-dir ./models/bge-m3
```

无模型时可临时在 `.env` 设 `BGE_USE_MOCK=true`；`dev.ps1 run` 不会自动改该变量。

### 3. 启动 Qdrant

```powershell
docker compose up -d qdrant
```

### 4. 启动后端

```powershell
.\scripts\dev.ps1 run
```

`.env` 放在**项目根目录**（与 `docker-compose.yml` 同级）；脚本会从根目录加载环境变量，后端在 `backend/` 下启动时也能读到 `DASHSCOPE_API_KEY` 等配置。

等价手动命令：`cd backend` 后 `..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`。默认 `EMBEDDING_PROVIDER=dashscope` 时需配置 `DASHSCOPE_API_KEY`；本地 BGE 需 `pip install -e ".[embedding]"`。

健康检查：`GET http://localhost:8000/health`

### 安全：鉴权与速率限制（默认关闭）

本系统面向**单用户本地**使用，**请勿将后端直接暴露到公网**。若需临时对外提供服务，可在 `.env` 中开启可选鉴权与限流：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `AUTH_ENABLED` | `false` | 开启后 `/api/*` 需 `Authorization: Bearer <token>` |
| `AUTH_TOKEN` | 空 | 与 `AUTH_ENABLED=true` 配合使用的 Bearer token |
| `RATE_LIMIT_PER_MINUTE` | `0` | 每分钟请求上限（`0`=不限）；进程内滑动窗口 |

`GET /health` 与 `GET /health/ready` **不受鉴权与限流影响**，便于探活。错误响应：`401 unauthorized`、`429 rate_limited`。

### 测试分层

- **默认**：`pytest backend`（或 `.\scripts\dev.ps1 test`）会跳过带 `integration` / `e2e` 标记的用例，不依赖 Docker Qdrant 或真实 LLM API。
- **集成**：`pytest backend -m integration` 显式运行；需要 Qdrant 时先执行 `docker compose up -d qdrant`。内存 Qdrant 用例通过 `qdrant_memory` fixture，无需容器。
- **E2E**：见下方「E2E 端到端冒烟」。

## 开发命令

| 命令 | 说明 |
|------|------|
| `.\scripts\dev.ps1 lint` | ruff 检查与格式 |
| `.\scripts\dev.ps1 typecheck` | mypy --strict |
| `.\scripts\dev.ps1 test` | pytest + 覆盖率 ≥90%（默认跳过 integration/e2e） |
| `make test` | 同上（需 make） |
| `.\.venv\Scripts\python.exe -m pytest backend -m integration` | 集成测试（需真实 Qdrant 等外部服务时先 `docker compose up -d qdrant`） |
| `.\scripts\e2e.ps1` 或 `make e2e` | E2E 冒烟（见下方说明） |

## E2E 端到端冒烟

一键运行（推荐）：

```powershell
.\scripts\e2e.ps1
```

脚本会自动：

1. 使用项目 `.venv` 中的 Python
2. 从根目录 `.env` 加载 `DEEPSEEK_API_KEY`（若环境变量未设置）
3. 检测 Qdrant；未就绪时尝试 `docker compose up -d qdrant`
4. 执行 `pytest backend/tests/test_e2e.py -m e2e`

| 条件 | 行为 |
|------|------|
| 无 Qdrant | 上传/搜索仍运行；向量存储回退 `:memory:` |
| 无 `DEEPSEEK_API_KEY` | **聊天**、**总结** 用例 skip；上传、搜索用例仍运行 |
| 有效 `DEEPSEEK_API_KEY` | 完整流程：上传 → 会话 → 聊天 SSE；上传 → 总结 SSE |

手动等价命令：

```powershell
docker compose up -d qdrant
$env:DEEPSEEK_API_KEY = "sk-..."   # 或在 .env 中配置
.\.venv\Scripts\python.exe -m pytest backend/tests/test_e2e.py -m e2e -v
```

## 目录结构

```
backend/app/     # FastAPI 应用
  interfaces/    # 抽象接口（解耦核心）
  schemas/       # 共享类型
  api/           # REST 层 (M2)
  orchestrators/ # 编排层 (M3–M5)
  services/      # 能力服务 (M6–M10)
frontend/        # Vue 3 前端 (M1)
doc/             # 设计与任务文档
```

## 文档

- 需求：`doc/proposal.md`
- 详细设计：`doc/detailed-design.md`
- 任务进度：`doc/tasks/progress.md`
