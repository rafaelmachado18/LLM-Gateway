import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from config import settings
from services.pdf_service import processar_pdf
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


app = FastAPI(title="Support Agent", version="1.2", lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    user_name: str | None = None


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1)
    limite: int | None = Field(default=None, ge=1, le=20)
    score_threshold: float | None = Field(default=None, ge=0, le=1)


@app.get("/")
async def root():
    return {"message": "API do Agente de Suporte funcionando!"}


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    resultado = {
        "status": "healthy",
        "postgres": "disconnected",
        "qdrant": "disconnected",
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

    return resultado


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    nome = os.path.basename(file.filename or "documento.pdf")
    file_path = os.path.join("uploads", nome)
    try:
        chunks = await processar_pdf(file, file_path)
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
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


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
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/chat/{session_id}")
async def chat_endpoint(session_id: str, req: ChatRequest, db: Session = Depends(get_db)):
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
