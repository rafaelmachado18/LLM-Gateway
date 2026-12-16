import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel, Field
from prometheus_fastapi_instrumentator import Instrumentator

from config import settings
from services.pdf_service import processar_pdf
from services.ai_service import gerar_embeddings, gerar_resposta_com_contexto
from qdrant_dao import inicializar_banco, salvar_chunks_no_banco, buscar_contexto, ping_qdrant, NOME_COLECAO


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs("uploads", exist_ok=True)
    try:
        inicializar_banco()
    except Exception as e:
        print(f"Aviso: Qdrant indisponível no startup: {e}")
    yield


app = FastAPI(title="Semantic RAG", version="1.1", lifespan=lifespan)
Instrumentator().instrument(app).expose(app)


class PerguntaRequest(BaseModel):
    pergunta: str = Field(..., min_length=1, max_length=10_000)


@app.get("/")
async def root():
    return {"message": "API Semantic RAG funcionando"}


@app.get("/health")
async def health_check():
    resultado = {
        "status": "healthy",
        "qdrant": "disconnected",
        "gateway": "unreachable",
        "collection": NOME_COLECAO,
    }
    try:
        existe = ping_qdrant()
        resultado["qdrant"] = "connected"
        resultado["collection_exists"] = existe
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
        _, chunks, nome_arquivo = await processar_pdf(file, upload_dir="uploads")
        vetores = await gerar_embeddings(chunks, task_type="RETRIEVAL_DOCUMENT")
        total = salvar_chunks_no_banco(chunks, vetores, nome_arquivo)
        return {"status": "sucesso", "chunks_salvos": total, "arquivo": nome_arquivo}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except httpx.HTTPError as e:
        print(f"[SEMANTIC_RAG ERRO] Falha ao comunicar com LLM Gateway: {e}")
        raise HTTPException(status_code=502, detail="Falha ao comunicar com o LLM Gateway.") from e
    except Exception as e:
        print(f"[SEMANTIC_RAG ERRO] /upload: {e}")
        raise HTTPException(status_code=500, detail="Erro interno ao processar upload.") from e


@app.post("/ask")
async def fazer_pergunta(req: PerguntaRequest):
    pergunta = req.pergunta.strip()
    if not pergunta:
        raise HTTPException(status_code=400, detail="Pergunta não pode ser vazia.")

    try:
        vetores = await gerar_embeddings([pergunta], task_type="RETRIEVAL_QUERY")
        vetor_pergunta = vetores[0]

        contexto_recuperado = buscar_contexto(vetor_pergunta, limite=settings.RETRIEVE_LIMIT)
        if not contexto_recuperado:
            return {"resposta": "Nenhum texto encontrado no banco para basear a resposta."}

        resposta_final = await gerar_resposta_com_contexto(pergunta, contexto_recuperado)
        return {
            "pergunta": pergunta,
            "resposta": resposta_final,
            "trechos_usados": contexto_recuperado,
        }
    except httpx.HTTPError as e:
        print(f"[SEMANTIC_RAG ERRO] Falha ao comunicar com LLM Gateway: {e}")
        raise HTTPException(status_code=502, detail="Falha ao comunicar com o LLM Gateway.") from e
    except Exception as e:
        print(f"[SEMANTIC_RAG ERRO] /ask: {e}")
        raise HTTPException(status_code=500, detail="Erro interno ao responder pergunta.") from e
