"""Application exception hierarchy (M14)."""

from __future__ import annotations


class AppError(Exception):
    """Base application error mapped to HTTP responses."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.detail = detail


class NotFoundError(AppError):
    """Resource not found."""

    def __init__(self, message: str = "资源不存在", *, detail: str | None = None) -> None:
        super().__init__("not_found", message, status_code=404, detail=detail)


class ValidationAppError(AppError):
    """Invalid request parameters."""

    def __init__(self, message: str = "请求参数无效", *, detail: str | None = None) -> None:
        super().__init__("validation_error", message, status_code=422, detail=detail)


class ExternalServiceError(AppError):
    """Upstream dependency failure (network, model, database)."""

    def __init__(
        self,
        message: str = "外部服务暂时不可用，请稍后重试",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__("external_service_error", message, status_code=502, detail=detail)


class PayloadTooLargeError(AppError):
    """Uploaded payload exceeds configured size limit."""

    def __init__(
        self,
        message: str = "文件超过大小上限",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__("payload_too_large", message, status_code=413, detail=detail)


class UnsupportedMediaTypeError(AppError):
    """Uploaded file MIME type is not allowed."""

    def __init__(
        self,
        message: str = "不支持的文件类型",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__("unsupported_media_type", message, status_code=415, detail=detail)


class UnauthorizedError(AppError):
    """Authentication required or Bearer token invalid."""

    def __init__(self, message: str = "未授权", *, detail: str | None = None) -> None:
        super().__init__("unauthorized", message, status_code=401, detail=detail)


class RateLimitedError(AppError):
    """Request rate limit exceeded."""

    def __init__(
        self,
        message: str = "请求过于频繁，请稍后重试",
        *,
        detail: str | None = None,
    ) -> None:
        super().__init__("rate_limited", message, status_code=429, detail=detail)


class DuplicateFileHashError(AppError):
    """documents.file_hash unique constraint violated (IM04)."""

    def __init__(self, *, file_hash: str) -> None:
        super().__init__(
            "duplicate_file_hash",
            "相同内容的文档已存在",
            status_code=409,
            detail=file_hash,
        )


class ScannedPdfError(ValidationAppError):
    """PDF has no extractable text layer and OCR is disabled (IM12)."""

    _DEFAULT_MESSAGE = (
        "该 PDF 为扫描版或未包含可提取文本层，无法直接解析。"
        '如需 OCR，请设置 OCR_ENABLED=true 并安装可选依赖：pip install -e ".[ocr]" 后重试；'
        "或设置 MULTIMODAL_ENABLED=true 并配置视觉描述后端（IM34）。"
    )

    def __init__(
        self,
        *,
        detail: str | None = None,
        message: str | None = None,
    ) -> None:
        super().__init__(message=message or self._DEFAULT_MESSAGE, detail=detail)
