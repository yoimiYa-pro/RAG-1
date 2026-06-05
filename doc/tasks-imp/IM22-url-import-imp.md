# IM22 · URL / 网页导入



> 所属域：D8 知识库组织 · 优先级：P3 · 类型：新功能 · 批次：5

> 关联：`doc/improvement-detailed-design.md` §IM22



## 模块目标

粘贴链接抓取网页正文入库，扩展资料来源。



## 前置依赖

- M3 入库流程



## 子任务

- [x] M3 增 `ingest_url(url)`

- [x] M6 增网页正文抽取（去导航/广告）

- [x] 新增 API + 前端入口

- [x] 抓取超时/编码处理



## 独立测试

- [x] fake fetcher 返回 HTML，断言抽正文 → 入库



## 完成标准 (DoD)

- [x] URL 可入库并检索

