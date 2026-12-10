from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.dependencies import get_analysis_service
from app.dtos.analysis import AnalysisResponse, ErrorResponse, StatementFile
from app.services.analysis_service import AnalysisService

router = APIRouter(prefix="/api/v1/bank-statements", tags=["bank-statements"])


@router.post(
    "/analyze",
    response_model=AnalysisResponse,
    responses={400: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def analyze_bank_statements(
    files: Annotated[list[UploadFile], File()],
    service: Annotated[AnalysisService, Depends(get_analysis_service)],
    taxpayer_category: Annotated[
        Literal["GENERAL", "FEMALE", "SENIOR_65_PLUS", "DISABLED", "FREEDOM_FIGHTER"],
        Form(),
    ] = "GENERAL",
    tax_already_deducted: Annotated[float, Form(ge=0)] = 0.0,
) -> AnalysisResponse:
    statements = [
        StatementFile(filename=f.filename or "", content=await f.read())
        for f in files
    ]
    return AnalysisResponse(await service.analyze(
            statements,
            taxpayer_category=taxpayer_category,
            tax_already_deducted=tax_already_deducted,
        )
    )
