# IM32 · 集成测试默认可运行化

> 所属域：D11 质量评估与测试 · 优先级：P1 · 类型：质量基座 · 批次：0
> 关联：`doc/improvement-detailed-design.md` §IM32；`doc/high-level-improvement.md` D11

## 模块目标
让依赖 Qdrant/LLM 的测试可控运行或可控跳过，为 IM01/IM02/IM06 等高风险改动提供回归保护。建议**最先实施**。

## 前置依赖
- 无

## 子任务
- [x] `pyproject.toml` 注册 marker：`integration`（`e2e` 已有）
- [x] `conftest.py` 增 fixture `qdrant_memory`（`QdrantVectorStore(url=":memory:")`）
- [x] `conftest.py` 增 fixture `qdrant_service`（连真实 Qdrant，未就绪 `pytest.skip`）
- [x] `conftest.py` 收敛统一 `fake_llm`（固定回答的 `ILLMClient`）
- [x] README/文档补充：`pytest` 默认跳过 integration、`pytest -m integration` 显式运行

## 独立测试
- [x] 默认 `pytest` 全绿（不触达真实服务）
- [x] `pytest -m integration` 在本地起 Qdrant 后全绿

## 完成标准 (DoD)
- [x] 默认与 integration 两套运行方式均可用并文档化
