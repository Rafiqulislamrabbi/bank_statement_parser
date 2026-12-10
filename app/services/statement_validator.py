from app.core.exceptions import InvalidUploadError
from app.dtos.analysis import StatementFile


class StatementValidator:
    def __init__(self, min_files: int, max_files: int):
        self._min_files = min_files
        self._max_files = max_files

    def validate_count(self, count: int) -> None:
        if not self._min_files <= count <= self._max_files:
            raise InvalidUploadError(
                f"Upload {self._min_files} to {self._max_files} bank statement PDFs."
            )

    def validate_file(self, statement: StatementFile) -> None:
        if not statement.filename.lower().endswith(".pdf"):
            raise InvalidUploadError(f"{statement.filename} must be a PDF.")
        if not statement.content or not statement.content.startswith(b"%PDF-"):
            raise InvalidUploadError(f"Invalid PDF: {statement.filename}")
