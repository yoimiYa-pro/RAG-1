# M12 · 文件存储

> 所属：存储层
> 关联：`doc/detailed-design.md` M12

## 模块目标
保存上传的原始文件，提供按 document_id 读取路径。

## 前置依赖
- M0、M13

## 子任务
- [x] 实现 `IFileStore`：`save(file, document_id) -> path`
- [x] 实现 `get_path(document_id) -> path`
- [x] 实现 `delete(document_id)`
- [x] 文件落到 `FILE_STORE_DIR`，按 document_id 命名，保留原扩展名

## 独立测试
- [x] 临时目录下保存→读取→删除校验
- [x] 不依赖其他模块

## 完成标准 (DoD)
- [x] 文件可保存、可按 ID 取回、可删除
