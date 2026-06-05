# IM09 · 查询改写 / 多查询（Multi-Query / HyDE）

> 所属域：D3 检索质量 · 优先级：P2 · 类型：新功能 · 批次：4
> 关联：`doc/improvement-detailed-design.md` §IM09（设计纲要）
> 说明：已按 `doc/improvement-detailed-design.md` §IM09 细化并实现。

## 模块目标
将口语问题改写为多检索式或“假设答案”（HyDE），多路召回融合提升召回。

## 前置依赖
- IM06（检索框架）；`ILLMClient`

## 子任务
- [x] 新增 `IQueryRewriter` / `LlmQueryRewriter`（用 `ILLMClient` 生成多改写 / HyDE）
- [x] M8 `retrieve_fused` + RRF；M4 `answer_stream` 检索前可选改写
- [x] 配置开关（`query_rewrite_enabled=False` 默认关闭）
- [x] 融合排序：Reciprocal Rank Fusion（`rrf_k=60`）

## 独立测试
- [x] `test_im09_query_rewrite.py`：RRF 去重、多路召回合并、fake rewriter、DI 开/关

## 完成标准 (DoD)
- [x] 开关可控；开启后召回合并正确
