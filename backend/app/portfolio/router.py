from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.portfolio.schemas import (
    HoldingQuote,
    PortfolioResponse,
    UploadErrorResponse,
    UploadResult,
    ValuedPortfolio,
)
from app.portfolio.service import (
    PortfolioValidationError,
    get_portfolio,
    get_portfolio_quotes,
    get_valued_portfolio,
    replace_portfolio_from_csv,
)

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


def _file_error(message: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"message": message, "errors": [{"row": 1, "field": "file", "message": detail}]},
    )


@router.get("", response_model=PortfolioResponse)
async def portfolio(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    return await get_portfolio(session, user_id=settings.default_user_id)


@router.get("/quotes", response_model=dict[str, HoldingQuote], response_model_exclude_unset=True)
async def portfolio_quotes(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    return await get_portfolio_quotes(session, user_id=settings.default_user_id)


@router.get("/valued", response_model=ValuedPortfolio)
async def portfolio_valued(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    return await get_valued_portfolio(session, user_id=settings.default_user_id)


@router.post(
    "/upload",
    status_code=status.HTTP_201_CREATED,
    response_model=UploadResult,
    responses={status.HTTP_400_BAD_REQUEST: {"model": UploadErrorResponse}},
)
async def upload_portfolio(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> Any:
    filename = file.filename or ""
    if not filename.lower().endswith(".csv"):
        return _file_error("Portfolio upload must be a CSV file.", "filename must end with .csv.")
    try:
        csv_text = (await file.read()).decode("utf-8")
    except UnicodeDecodeError:
        return _file_error("Portfolio CSV must be UTF-8 encoded.", "file could not be decoded as UTF-8.")

    try:
        return await replace_portfolio_from_csv(
            session, user_id=settings.default_user_id, csv_text=csv_text, source_filename=filename
        )
    except PortfolioValidationError as exc:
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=exc.as_response())
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Portfolio persistence failed."
        ) from exc
