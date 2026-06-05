# IM27 · 出处精确定位与 PDF 高亮跳转



> 所属域：D10 交互体验 · 优先级：P2 · 类型：新功能 · 批次：4

> 关联：`doc/improvement-detailed-design.md` §IM27



## 模块目标

点击出处跳转到 PDF 对应页并高亮，与 IM08 引用对齐协同。



## 前置依赖

- IM08（明确 `cited` 片段）；`position_meta.page`



## 子任务

- [x] 新增 `GET /api/documents/{id}/raw`（返回原始文件流）

- [x] 新增 `GET /api/config/features`（前端读取 `pdf_source_preview_enabled`）

- [x] 前端按 `position_meta.page` + `cited` 渲染跳转/高亮（`CitationList` + `PdfSourcePreviewDialog`）

- [x] 非 PDF 格式：仅展示 `formatPosition` 位置标签，无原文预览按钮



## 独立测试

- [x] API 返回文件流测试（`test_im27_pdf_highlight.py`）

- [x] 前端组件跳转交互测试（`CitationList.test.ts`、`citation-preview.test.ts`）



## 完成标准 (DoD)

- [x] 出处可点击跳转到原文页（`PDF_SOURCE_PREVIEW_ENABLED=true` 时）

