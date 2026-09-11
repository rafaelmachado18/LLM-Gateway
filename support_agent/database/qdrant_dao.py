import uuid
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct

from config import settings

client = QdrantClient(url=settings.QDRANT_URL)
NOME_COLECAO = settings.QDRANT_COLLECTION


def inicializar_banco():
    """Cria a coleção do agente se ainda não existir (dimensão 3072, Cosine)."""
    if not client.collection_exists(collection_name=NOME_COLECAO):
        client.create_collection(
            collection_name=NOME_COLECAO,
            vectors_config=VectorParams(
                size=3072,
                distance=Distance.COSINE,
            ),
        )
        print(f"Coleção '{NOME_COLECAO}' criada com sucesso!")


def ping_qdrant() -> bool:
    """Confirma que o Qdrant responde e se a coleção do agente existe."""
    client.get_collections()
    return client.collection_exists(collection_name=NOME_COLECAO)


def salvar_chunks_no_banco(chunks: list[dict], vetores: list[list[float]]):
    """Recebe chunks com metadados e seus vetores, e salva no Qdrant."""
    inicializar_banco()

    pontos = []
    for chunk, vetor in zip(chunks, vetores):
        ponto = PointStruct(
            id=str(uuid.uuid4()),
            vector=vetor,
            payload={
                "texto": chunk["texto"],
                "arquivo": chunk["arquivo"],
                "chunk_id": chunk["chunk_id"],
                "pagina": chunk.get("pagina"),
            },
        )
        pontos.append(ponto)

    client.upsert(collection_name=NOME_COLECAO, points=pontos)
    return len(pontos)


def _serializar_fonte(ponto, incluir_texto: bool = True) -> dict:
    payload = ponto.payload or {}
    fonte = {
        "arquivo": payload.get("arquivo"),
        "chunk_id": payload.get("chunk_id"),
        "pagina": payload.get("pagina"),
        "score": round(float(ponto.score), 4),
    }
    if incluir_texto:
        fonte["texto"] = payload.get("texto", "")
    return fonte


def buscar_fontes(
    vetor_pergunta: list[float],
    limite: int | None = None,
    score_threshold: float | None = None,
    incluir_texto: bool = True,
) -> list[dict]:
    """Busca chunks acima do limiar e devolve metadados + score."""
    limite_final = limite if limite is not None else settings.RETRIEVE_LIMIT
    limiar = score_threshold if score_threshold is not None else settings.SCORE_THRESHOLD
    candidatos = max(limite_final * 3, 10)

    resposta = client.query_points(
        collection_name=NOME_COLECAO,
        query=vetor_pergunta,
        limit=candidatos,
        score_threshold=limiar,
    )

    fontes = []
    for ponto in resposta.points:
        if ponto.score < limiar:
            continue
        fontes.append(_serializar_fonte(ponto, incluir_texto=incluir_texto))
        if len(fontes) >= limite_final:
            break
    return fontes


def formatar_contexto(fontes: list[dict]) -> str:
    """Monta o bloco de contexto que vai para o prompt do agente."""
    partes = []
    for i, fonte in enumerate(fontes, 1):
        pagina = f"p. {fonte['pagina']}" if fonte.get("pagina") else "página N/D"
        texto = fonte.get("texto", "")
        partes.append(
            f"[Fonte {i} | arquivo: {fonte.get('arquivo')} | {pagina} | score={fonte.get('score')}]\n{texto}"
        )
    return "\n\n---\n\n".join(partes)
