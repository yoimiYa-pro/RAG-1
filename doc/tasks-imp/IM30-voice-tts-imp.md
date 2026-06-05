# IM30 · 语音输入 + TTS 朗读



> 所属域：D10 交互体验 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM30



## 模块目标

用浏览器原生 Web Speech API 实现语音输入与答案朗读。



## 前置依赖

- 前端 M1



## 子任务

- [x] 语音输入（SpeechRecognition）填入提问框

- [x] 答案 TTS 朗读（SpeechSynthesis）

- [x] 浏览器兼容性降级处理

- [x] 中文识别（`zh-CN`）与后端特性开关



## 独立测试

- [x] 前端组件交互测试（mock 语音 API）

- [x] 后端 `/api/config/features` 开关单测



## 完成标准 (DoD)

- [x] 语音输入与朗读可用（开关 ON）

- [x] 默认 OFF；ruff + mypy + pytest ≥90%；前端 vitest + build 全绿

