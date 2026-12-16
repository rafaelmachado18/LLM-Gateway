from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from prometheus_fastapi_instrumentator import Instrumentator
from opentelemetry import metrics
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.sdk.metrics import MeterProvider
import openlit

from config import settings
from database.connection import engine, get_db
from database import models
from database.redis_connection import redis_client
from services.providers.base_provider import EmbeddingRequest, EmbeddingResponse, UnifiedRequest
from services.gateway_service import GatewayService
from services.rate_limiter import RateLimiter
from services.auth import require_api_key, seed_api_keys
from database.models import ApiKey

rate_limiter = RateLimiter(max_tokens=2000, refill_rate_per_sec=50.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        models.Base.metadata.create_all(bind=engine)
        db = next(get_db())
        try:
            seed_api_keys(
                db,
                [
                    (settings.BOOTSTRAP_DEV_KEY, "dev"),
                    (settings.BOOTSTRAP_SUPPORT_KEY, "support"),
                ],
            )
            print("Postgres: tabelas e API keys prontas.")
        finally:
            db.close()
    except Exception as e:
        print(f"Aviso: Postgres indisponível no startup: {e}")
    yield


app = FastAPI(title="LLM Gateway", version="1.1", lifespan=lifespan)

# Ponte: OpenTelemetry (OpenLIT) → Prometheus local, depois métricas HTTP em /metrics
reader = PrometheusMetricReader()
provider = MeterProvider(metric_readers=[reader])
metrics.set_meter_provider(provider)
openlit.init()
Instrumentator().instrument(app).expose(app)


def _estimar_tokens(request: UnifiedRequest) -> int:
    chars_entrada = sum(len(msg.content) for msg in request.messages)
    return (chars_entrada // 4) + 500


@app.get("/health")
async def health_check(db: Session = Depends(get_db)):
    resultado = {
        "status": "healthy",
        "postgres": "disconnected",
        "redis": "disconnected",
    }
    try:
        db.execute(text("SELECT 1"))
        resultado["postgres"] = "connected"
    except Exception as e:
        resultado["status"] = "unhealthy"
        resultado["postgres_error"] = str(e)

    try:
        pong = await redis_client.ping()
        resultado["redis"] = "connected" if pong else "disconnected"
        if not pong:
            resultado["status"] = "unhealthy"
    except Exception as e:
        resultado["status"] = "unhealthy"
        resultado["redis_error"] = str(e)

    return resultado


@app.get("/v1/providers")
def list_providers(db: Session = Depends(get_db), api_key: ApiKey = Depends(require_api_key)):
    gateway = GatewayService(db, api_key=api_key.key)
    return {"providers": gateway.available_providers()}


@app.post("/v1/completions")
async def create_completion(
    request: UnifiedRequest,
    db: Session = Depends(get_db),
    api_key: ApiKey = Depends(require_api_key),
):
    estimated_tokens = _estimar_tokens(request)
    await rate_limiter.check_limit(
        api_key=api_key.key,
        estimated_tokens=estimated_tokens,
        max_tokens=api_key.max_tokens,
    )

    gateway = GatewayService(
        db,
        api_key=api_key.key,
        rate_limiter=rate_limiter,
        estimated_tokens=estimated_tokens,
        max_tokens=api_key.max_tokens,
    )

    try:
        if request.stream:
            return StreamingResponse(
                gateway.process_stream_request(request),
                media_type="text/event-stream",
            )

        return await gateway.process_request(request)
    except ValueError as e:
        await rate_limiter.refund(api_key.key, estimated_tokens, api_key.max_tokens)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        print(f"[GATEWAY ERRO] /v1/completions: {e}")
        raise HTTPException(status_code=500, detail="Erro interno no provedor.") from e


@app.post("/v1/embeddings", response_model=EmbeddingResponse)
async def create_embeddings(
    request: EmbeddingRequest,
    db: Session = Depends(get_db),
    api_key: ApiKey = Depends(require_api_key),
):
    textos = [request.input] if isinstance(request.input, str) else request.input
    if not textos:
        raise HTTPException(status_code=400, detail="input vazio")

    estimated_tokens = sum(len(t) for t in textos) // 4 + 50
    await rate_limiter.check_limit(
        api_key=api_key.key,
        estimated_tokens=estimated_tokens,
        max_tokens=api_key.max_tokens,
    )

    gateway = GatewayService(
        db,
        api_key=api_key.key,
        rate_limiter=rate_limiter,
        estimated_tokens=estimated_tokens,
        max_tokens=api_key.max_tokens,
    )
    try:
        vetores, prompt_tokens, cost = await gateway.process_embeddings(
            textos,
            model=request.model,
            task_type=request.task_type,
        )
        return EmbeddingResponse(
            provider="gemini",
            model=request.model,
            embeddings=vetores,
            prompt_tokens=prompt_tokens,
            cost=cost,
        )
    except ValueError as e:
        await rate_limiter.refund(api_key.key, estimated_tokens, api_key.max_tokens)
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        print(f"[GATEWAY ERRO] /v1/embeddings: {e}")
        raise HTTPException(status_code=500, detail="Erro interno ao gerar embeddings.") from e
