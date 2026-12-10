from typing import Any

from app.dtos.analysis import StatementFile
from app.services.gemini_client import GeminiClient
from app.services.income_tax import calculate_income_tax
from app.services.response_builder import build_response
from app.services.prompt_service import PromptService
from app.services.statement_validator import StatementValidator


class AnalysisService:
    def __init__(
        self,
        validator: StatementValidator,
        prompt_service: PromptService,
        ai_client: GeminiClient,
    ):
        self._validator = validator
        self._prompt_service = prompt_service
        self._ai_client = ai_client

    async def analyze(
        self,
        statements: list[StatementFile],
        *,
        taxpayer_category: str = "GENERAL",
        tax_already_deducted: float = 0.0,
    ) -> dict[str, Any]:
        self._validator.validate_count(len(statements))
        for statement in statements:
            self._validator.validate_file(statement)

        prompt = self._prompt_service.get_prompt()
        report = await self._ai_client.generate_json(statements, prompt)
        tax = calculate_income_tax(
            report,
            taxpayer_category=taxpayer_category,
            tax_already_deducted=tax_already_deducted,
        )
        return build_response(report, tax)
