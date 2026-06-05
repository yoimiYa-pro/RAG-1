# IM31 · 检索/答案质量评估集与面板

> 所属域：D11 质量评估与测试 · 优先级：P1 · 类型：质量 · 批次：2
> 关联：`doc/improvement-detailed-design.md` §IM31；`doc/high-level-improvement.md` D11

## 模块目标
量化“分块/重排/阈值”改动对检索与答案的影响（recall@k、MRR、citation 覆盖率）。本期先 CLI。

## 前置依赖
- 度量对象：IM06/IM07/IM11（可独立先建框架）

## 子任务
- [x] 新增 `backend/eval/dataset.jsonl`（10–30 条人工样本：question/expected_doc_ids/keywords）
- [x] 新增 `backend/eval/metrics.py`：`recall_at_k`、`mrr`、`citation_coverage`
- [x] 新增 `backend/eval/run_eval.py`：跑检索→输出指标报告（表格/JSON）
- [x] 支持 mock embedder / 真实 provider 切换

## 独立测试
- [x] `metrics.py` 纯函数单测（给定输入断言指标值）
- [x] `run_eval.py` 用 fake retrieval 跑通流程；离线

## 完成标准 (DoD)
- [x] `metrics.py` 单测全绿；能对 fake 知识库产出报告；可对比 IM06 开/关
