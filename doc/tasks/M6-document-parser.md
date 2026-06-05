# M6 · 文档解析服务

> 所属：能力服务层
> 关联：`doc/detailed-design.md` M6

## 模块目标
将多格式文件统一解析为 `ParsedSegment`（文本 + 位置信息），实现 `IDocumentParser`。

## 前置依赖
- M0

## 子任务
- [x] 按扩展名分派解析器
- [x] PDF：`PyMuPDF`（fitz），保留页码
- [x] Word(.docx)：`python-docx`，段落序号
- [x] PPT(.pptx)：`python-pptx`，幻灯片序号
- [x] Excel(.xlsx)：`openpyxl`，sheet 名 + 行区间
- [x] Markdown/txt：段落/字符偏移
- [x] 实现 `supports(filename)` 与 `parse(file_path) -> list[ParsedSegment]`
- [x] `chunk_segments` 文本分块（`RecursiveCharacterTextSplitter`）

## 独立测试
- [x] 准备各格式样例小文件，断言解析段数与 `position_meta` 字段存在
- [x] 不依赖其他模块

## 完成标准 (DoD)
- [x] 五类格式均能解析出文本与位置信息
