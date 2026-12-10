from functools import lru_cache

from app.core.config import settings
from app.services.analysis_service import AnalysisService
from app.services.gemini_client import GeminiClient
from app.services.prompt_service import PromptService
from app.services.statement_validator import StatementValidator


@lru_cache
def get_analysis_service() -> AnalysisService:
    return AnalysisService(
        validator=StatementValidator(settings.min_files, settings.max_files),
        prompt_service=PromptService(settings.prompt_file),
        ai_client=GeminiClient(settings),
    )
