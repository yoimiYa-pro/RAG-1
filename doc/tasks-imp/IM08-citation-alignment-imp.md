# IM08 · 引用与答案对齐（编号引用）

> 所属域：D3 检索质量 · 优先级：P1 · 类型：增强 · 批次：2
> 关联：`doc/improvement-detailed-design.md` §IM08；`doc/high-level-improvement.md` D3

## 模块目标
让出处与答案真正对应：模型在答案中标注 `[n]`，后端解析命中编号，前端高亮被引用片段。

## 前置依赖
- 共享变更 `Citation.index`/`Citation.cited`、`QAEvent.cited_indices`（§1.1）
- 建议在 IM06/IM07 之后（检索结果稳定）

## 子任务
- [x] 共享类型：`Citation` 增 `index:int`、`cited:bool=True`；`QAEvent` 增 `cited_indices:list[int]|None`
- [x] System Prompt 增加“引用片段时句末标注来源编号 `[n]`”
- [x] 新增 `extract_cited_indices(answer, max_index)`（正则解析 `[n]`，去重去越界）
- [x] `build_citations` 赋 `index` 并按命中集合设置 `cited`
- [x] `answer_stream` 在 `done` 前返回 citations 与 `cited_indices`

## 独立测试
- [x] `extract_cited_indices` 单测：含越界/重复/无编号文本
- [x] fake LLM 返回带 `[1][3]` → 断言 index∈{1,3} 标 cited、`cited_indices==[1,3]`
- [x] 无编号 → `cited_indices=[]` 回退展示全部，不报错；离线

## 完成标准 (DoD)
- [x] 解析边界覆盖；命中标注正确；无编号回退不报错
