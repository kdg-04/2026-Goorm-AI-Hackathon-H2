from __future__ import annotations
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import API_V1_PREFIX
from app.engine.adapter import AdapterEngineError, AdapterValidationError
from app.routers import analysis, budget, complaints, dashboard, map, reports

logger = logging.getLogger(__name__)

app = FastAPI(
    title="CityFlow AI API",
    version="0.1.0-mock",
    description="도로 파손 민원 관리·위험 평가·예산 계획 API (Mock)",
)


class EngineErrorMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception:
            logger.exception("엔진 처리 중 미처리 예외 발생")
            return JSONResponse(
                status_code=500,
                content={
                    "detail": "내부 서버 오류 — 엔진 처리 중 문제가 발생했습니다",
                    "code": "INTERNAL_ERROR",
                },
            )


app.add_middleware(EngineErrorMiddleware)

_STATUS_CODES = {
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
}


@app.exception_handler(AdapterValidationError)
async def adapter_validation_handler(request: Request, exc: AdapterValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": str(exc), "code": "VALIDATION_ERROR"},
    )


@app.exception_handler(AdapterEngineError)
async def adapter_engine_handler(request: Request, exc: AdapterEngineError):
    logger.exception("엔진 오류")
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc), "code": "ENGINE_ERROR"},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "code": _STATUS_CODES.get(exc.status_code, f"HTTP_{exc.status_code}"),
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    messages = []
    for err in exc.errors():
        loc = " → ".join(str(l) for l in err["loc"] if l != "body")
        messages.append(f"{loc}: {err['msg']}" if loc else err["msg"])
    return JSONResponse(
        status_code=422,
        content={
            "detail": "; ".join(messages),
            "code": "VALIDATION_ERROR",
        },
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router, prefix=API_V1_PREFIX)
app.include_router(complaints.router, prefix=API_V1_PREFIX)
app.include_router(analysis.router, prefix=API_V1_PREFIX)
app.include_router(budget.router, prefix=API_V1_PREFIX)
app.include_router(reports.router, prefix=API_V1_PREFIX)
app.include_router(map.router, prefix=API_V1_PREFIX)


@app.get(f"{API_V1_PREFIX}/health")
def health():
    return {"status": "ok", "version": "0.1.0-mock"}
