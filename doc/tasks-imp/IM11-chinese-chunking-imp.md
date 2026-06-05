# IM11 · 中文 / Markdown 结构感知分块



> 所属域：D4 解析与分块 · 优先级：P2 · 类型：增强 · 批次：4

> 关联：`doc/improvement-detailed-design.md` §IM11



## 模块目标

中文按标点优先切分；Markdown 按标题层级切分并把标题作为 chunk 前缀。



## 前置依赖

- 无（受 IM31 评估度量）



## 子任务

- [x] `IChunkStrategy` + `DefaultChunkStrategy` / `StructureAwareChunkStrategy`

- [x] 中文 `CHINESE_SEPARATORS`（`\n\n \n 。！？；：、 ` + 字符兜底）

- [x] Markdown `MarkdownHeaderTextSplitter` + 标题面包屑前缀

- [x] 超长无标点段落的 `""` 分隔符兜底

- [x] `chinese_chunking_enabled` / `markdown_structure_chunking_enabled` 默认 OFF + DI

- [x] `EvalConfigSnapshot` 记录 IM11 开关



## 独立测试

- [x] 中文长文本断言切分点落在标点边界

- [x] Markdown 断言标题层级与前缀保留

- [x] DI / factory 默认与开启路径



## 完成标准 (DoD)

- [x] 默认 OFF 回归不变；开启后分块策略可灰度；ruff + mypy strict + pytest 覆盖率 ≥90%

