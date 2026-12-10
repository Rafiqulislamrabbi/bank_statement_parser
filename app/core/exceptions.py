class AppError(Exception):
    """Base class for domain errors; carries the HTTP status to expose."""

    status_code = 500

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class InvalidUploadError(AppError):
    status_code = 400


class PromptNotFoundError(AppError):
    status_code = 500


class AIServiceError(AppError):
    status_code = 502
