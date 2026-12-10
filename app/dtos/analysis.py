from typing import Any

from pydantic import BaseModel, RootModel


class StatementFile(BaseModel):
    """A validated, in-memory bank statement upload."""

    filename: str
    content: bytes


class AnalysisResponse(RootModel[dict[str, Any]]):
    """Consolidated report produced by the AI model (schema defined by the prompt)."""


class HealthResponse(BaseModel):
    status: str = "healthy"


class ErrorResponse(BaseModel):
    detail: str
