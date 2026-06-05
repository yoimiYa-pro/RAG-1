# IM12 · 扫描版 PDF 检测与 OCR



> 所属域：D4 解析与分块 · 优先级：P3 · 类型：增强 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM12



## 模块目标

检测无文本层 PDF 给出明确提示；可选接入 OCR（RapidOCR）。



## 前置依赖

- 建议在 IM11 分块重构后叠加



## 子任务

- [x] M6 检测 PDF 无文本层 → 抛可识别错误/提示

- [x] 可选 `IOcrEngine` / `RapidOcrEngine` 子能力（开关默认关闭）

- [x] OCR 引擎选型：RapidOCR（`rapidocr-onnxruntime`）可选依赖 `[ocr]`



## 独立测试

- [x] 纯图片/空白页 PDF 断言给出明确错误

- [x] OCR 走 `@pytest.mark.integration`



## 完成标准 (DoD)

- [x] 扫描件不再静默失败；OCR 可选可用

