# IM07 · 相似度阈值与“无依据”短路

> 所属域：D3 检索质量 · 优先级：P1 · 类型：增强 · 批次：2
> 关联：`doc/improvement-detailed-design.md` §IM07；`doc/high-level-improvement.md` D3
> 默认开关：`score_threshold=0.0`（默认不过滤）

## 模块目标
过滤低质片段；检索为空/全低分时不调用 LLM，直接返回“未找到依据”，降幻觉与成本。

## 前置依赖
- 与 IM06 共享 `score_threshold`（RetrievalService 已支持过滤参数）

## 子任务
- [x] `config.py` 增 `score_threshold=0.0`
- [x] `RagQaOrchestrator.__init__` 增 `score_threshold`，`answer_stream` 检索时传入
- [x] 检索结果为空 → 输出固定话术 token、`citations=[]`、`done`，且**不调用 LLM**
- [x] 仍正常落库 user/assistant 消息（citations 空）

## 独立测试
- [x] fake retrieval 返回空 → 断言不调用 fake LLM、固定话术、citations=[]、消息落库
- [x] 阈值过滤逻辑在 RetrievalService 单测覆盖（低分被滤）
- [x] 正常分数走原流程；离线

## 完成标准 (DoD)
- [x] 空/低分短路不触达 LLM；阈值=0 行为不变（回归）
