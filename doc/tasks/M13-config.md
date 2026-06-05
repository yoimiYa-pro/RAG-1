# M13 · 配置与密钥管理

> 所属：跨切面
> 关联：`doc/detailed-design.md` M13、第 1 节

## 模块目标
集中管理密钥与运行参数，密钥与代码分离。

## 前置依赖
- M0

## 子任务
- [x] 用 `pydantic-settings` 定义配置类，从 `.env` 读取
- [x] 配置项：`DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL`、`BGE_MODEL_PATH`、`QDRANT_URL`、`SQLITE_URL`、`FILE_STORE_DIR`、`CHUNK_SIZE`、`CHUNK_OVERLAP`、`TOP_K`、`MAX_CONTEXT_TURNS`
- [x] 提供 `.env.example` 模板，`.env` 加入 `.gitignore`
- [x] 配置以单例方式注入到各模块

## 独立测试
- [x] 用临时环境变量加载配置，断言取值正确、缺失必填项时报错

## 完成标准 (DoD)
- [x] 各模块均通过配置对象获取参数，代码中无硬编码密钥
