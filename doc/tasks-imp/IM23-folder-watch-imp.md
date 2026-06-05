# IM23 · 文件夹监听自动入库



> 所属域：D8 知识库组织 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM23



## 模块目标

监听指定目录，新增文件自动走入库流程。



## 前置依赖

- M3 `ingest`



## 子任务

- [x] 独立 watcher 任务/进程监听目录

- [x] 文件事件去抖 → 调用现有 `ingest`

- [x] 配置监听目录开关

- [x] 已处理记录（JSON 快照键 path|mtime|size）



## 独立测试

- [x] fake 文件事件断言触发 `ingest`



## 完成标准 (DoD)

- [x] 目录新增文件自动入库

