# IM19 · 上传大小 / MIME 校验

> 所属域：D7 安全与健壮性 · 优先级：P0 · 类型：安全 · 批次：1
> 关联：`doc/improvement-detailed-design.md` §IM19；`doc/high-level-improvement.md` D7

## 模块目标
防止超大文件 OOM 与扩展名伪造：上传前做 MIME 白名单校验 + 流式读取大小上限。

## 前置依赖
- 共享变更：错误码 `payload_too_large`(413)/`unsupported_media_type`(415)（§1.2）；配置 `max_upload_size_mb`/`allowed_upload_mime`（§1.3）

## 子任务
- [x] `exceptions.py` 新增 `PayloadTooLargeError`(413)、`UnsupportedMediaTypeError`(415)
- [x] `config.py` 增 `max_upload_size_mb=50`、`allowed_upload_mime`（白名单）
- [x] 新增 `app/api/upload_guard.py`：`read_with_limit(file, max_bytes)` 流式读取超限抛 413
- [x] `documents.upload_document`：先校验 `content_type` 属白名单（否则 415）→ `read_with_limit` → `ingest`
- [x] 保留 `parser.supports` 扩展名二次校验（双保险）

## 独立测试
- [x] `httpx`+`dependency_overrides`：超限 → 413；错误 MIME → 415；合法 → 200（fake orchestrator）
- [x] 离线

## 完成标准 (DoD)
- [x] 三类用例通过；正常上传回归不变
