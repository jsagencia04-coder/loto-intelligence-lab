import logging
import time
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai import analyst
from app.ai.provider import ProviderUnavailable, get_provider
from app.api import analysis, audit_routes, auth, data_routes, games_routes, ops_routes, results_routes, science_routes
from app.config import get_settings
from app.db import get_db
from app.limiter import limiter
from app.logging_setup import setup_logging
from app.models import User
from app.schemas import ChatIn
from app.security import current_user

S = get_settings()
setup_logging()
log = logging.getLogger("loto.api")

app = FastAPI(
    title="LOTO INTELLIGENCE LAB API",
    version="1.0.0",
    description="Inteligência estatística aplicada às loterias. Probabilidades exatas, análises verificáveis, sem previsões.",
    # Em produção a documentação interativa só é exposta com ENABLE_API_DOCS=true
    docs_url="/api/docs" if (not S.is_production or S.enable_api_docs) else None,
    openapi_url="/api/openapi.json" if (not S.is_production or S.enable_api_docs) else None,
    redoc_url="/api/redoc" if (not S.is_production or S.enable_api_docs) else None,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in S.cors_origins.split(",") if o.strip()],
                   allow_credentials=True, allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "Authorization"])


@app.middleware("http")
async def security_and_logging(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    t0 = time.perf_counter()
    # CSRF: mutações autenticadas por cookie só aceitam JSON ou multipart (não enviáveis por formulário simples cross-site com SameSite=Strict)
    if request.method in ("POST", "DELETE") and request.cookies.get("lil_session"):
        ct = request.headers.get("content-type", "")
        if request.method == "POST" and not (ct.startswith("application/json") or ct.startswith("multipart/form-data")) and request.headers.get("content-length", "0") != "0":
            return JSONResponse({"detail": "Content-Type não permitido"}, status_code=415)
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    log.info("request", extra={"rid": rid, "method": request.method, "path": request.url.path,
                               "status": response.status_code, "ms": round((time.perf_counter() - t0) * 1000, 1)})
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error", extra={"path": request.url.path})
    return JSONResponse({"detail": "Erro interno"}, status_code=500)


app.include_router(auth.router)
app.include_router(data_routes.router)
app.include_router(analysis.router)
app.include_router(audit_routes.router)
app.include_router(results_routes.router)
app.include_router(games_routes.router)
app.include_router(ops_routes.router)
app.include_router(science_routes.router)


@app.get("/api/health", tags=["sistema"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "ai_configured": bool(S.anthropic_api_key), "env": S.env}


@app.post("/api/ai/chat", tags=["LOTO AI ANALYST"])
@limiter.limit(S.rate_limit_ai)
def ai_chat(request: Request, body: ChatIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    try:
        provider = get_provider()
        return analyst.chat(db, provider, body.message, body.history)
    except ProviderUnavailable as e:
        raise HTTPException(503, {"code": "ai_unavailable", "message": str(e)}) from e
