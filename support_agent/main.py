import os
import re
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from pydantic import BaseModel, Field
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.orm import Session

from config import settings
from services.pdf_service import processar_pdf, resolve_safe_upload_path
from services.ai_service import gerar_embeddings
from database.qdrant_dao import (
    inicializar_banco,
    salvar_chunks_no_banco,
    ping_qdrant,
    buscar_fontes,
    NOME_COLECAO,
)
from services.agent_service import SupportAgent
from database.database import get_db
from database import models, database

SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs("uploads", exist_ok=True)
    try:
        models.Base.metadata.create_all(bind=database.engine)
        print("Postgres: tabelas prontas.")
    except Exception as e:
        print(f"Aviso: Postgres indisponível no startup: {e}")
    try:
        inicializar_banco()
        print(f"Qdrant coleção '{NOME_COLECAO}' pronta.")
    except Exception as e:
        print(f"Aviso: Qdrant indisponível no startup: {e}")
    yield


app = FastAPI(title="Support Agent", version="1.3", lifespan=lifespan)
Instrumentator().instrument(app).expose(app)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10_000)
    user_name: str | None = Field(default=None, max_length=100)


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=10_000)
    limite: int | None = Field(default=None, ge=1, le=20)
    score_threshold: float | None = Field(default=None, ge=0, le=1)


def _validar_session_id(session_id: str) -> str:
    if not SESSION_ID_RE.match(session_id):
        raise HTTPException(
            status_code=400,
            detail="session_id inválido. Use apenas letras, números, '_' ou '-' (1 a 64 caracteres).",
        )
    return session_id


@app.get("/")
async def root():
    return {"message": "API do Agente de Suporte funcionando!"}


@app.get("/health")
async def health_check(db: Session = Depends(get_db)):
    resultado = {
        "status": "healthy",
        "postgres": "disconnected",
        "qdrant": "disconnected",
        "gateway": "unreachable",
        "collection": NOME_COLECAO,
    }

    try:
        db.execute(text("SELECT 1"))
        resultado["postgres"] = "connected"
    except Exception as e:
        resultado["status"] = "unhealthy"
        resultado["postgres_error"] = str(e)

    try:
        colecao_existe = ping_qdrant()
        resultado["qdrant"] = "connected"
        resultado["collection_exists"] = colecao_existe
    except Exception as e:
        resultado["status"] = "unhealthy"
        resultado["qdrant_error"] = str(e)

    try:
        async with httpx.AsyncClient(base_url=settings.GATEWAY_URL, timeout=3.0) as client:
            res = await client.get("/health")
            if res.status_code == 200:
                resultado["gateway"] = "reachable"
            else:
                resultado["status"] = "unhealthy"
    except Exception as e:
        resultado["status"] = "unhealthy"
        resultado["gateway_error"] = str(e)

    return resultado


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    try:
        _, safe_path = resolve_safe_upload_path("uploads", file.filename)
        chunks = await processar_pdf(file, safe_path)
        vetores = await gerar_embeddings(
            [chunk["texto"] for chunk in chunks],
            task_type="RETRIEVAL_DOCUMENT",
        )
        total = salvar_chunks_no_banco(chunks, vetores)
        paginas = sorted({chunk["pagina"] for chunk in chunks if chunk.get("pagina")})
        return {
            "status": "sucesso",
            "chunks_salvos": total,
            "colecao": NOME_COLECAO,
            "paginas_indexadas": paginas,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except httpx.HTTPError as e:
        print(f"[SUPPORT_AGENT ERRO] Falha ao comunicar com LLM Gateway: {e}")
        raise HTTPException(status_code=502, detail="Falha ao comunicar com o LLM Gateway.") from e
    except Exception as e:
        print(f"[SUPPORT_AGENT ERRO] /upload: {e}")
        raise HTTPException(status_code=500, detail="Erro interno ao processar upload.") from e


@app.post("/retrieve")
async def retrieve_endpoint(req: RetrieveRequest):
    try:
        vetores = await gerar_embeddings([req.query], task_type="RETRIEVAL_QUERY")
        fontes = buscar_fontes(
            vetores[0],
            limite=req.limite,
            score_threshold=req.score_threshold,
            incluir_texto=True,
        )
        return {
            "query": req.query,
            "total": len(fontes),
            "score_threshold": req.score_threshold
            if req.score_threshold is not None
            else settings.SCORE_THRESHOLD,
            "fontes": fontes,
        }
    except httpx.HTTPError as e:
        print(f"[SUPPORT_AGENT ERRO] Falha ao comunicar com LLM Gateway: {e}")
        raise HTTPException(status_code=502, detail="Falha ao comunicar com o LLM Gateway.") from e
    except Exception as e:
        print(f"[SUPPORT_AGENT ERRO] /retrieve: {e}")
        raise HTTPException(status_code=500, detail="Erro interno na busca semântica.") from e


@app.post("/chat/{session_id}")
async def chat_endpoint(session_id: str, req: ChatRequest, db: Session = Depends(get_db)):
    _validar_session_id(session_id)
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Mensagem não pode ser vazia.")

    try:
        agente = SupportAgent(db, session_id)
        resultado = await agente.processar_pergunta(req.message, user_name=req.user_name)
        return {
            "session_id": session_id,
            "user_name": resultado["user_name"],
            "intencao": resultado["intencao"],
            "usou_rag": resultado["usou_rag"],
            "fontes": resultado["fontes"],
            "resposta": resultado["resposta"],
        }
    except httpx.HTTPError as e:
        print(f"[SUPPORT_AGENT ERRO] Falha ao comunicar com LLM Gateway: {e}")
        raise HTTPException(status_code=502, detail="Falha ao comunicar com o LLM Gateway.") from e
    except Exception as e:
        print(f"[SUPPORT_AGENT ERRO] /chat: {e}")
        raise HTTPException(status_code=500, detail="Erro interno ao processar atendimento.") from e
