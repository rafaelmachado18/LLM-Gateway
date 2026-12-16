import uuid
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct

from config import settings

client = QdrantClient(url=settings.QDRANT_URL)
NOME_COLECAO = settings.QDRANT_COLLECTION


def inicializar_banco():
    """Verifica se a coleção já existe. Se não, cria uma nova com dimensão 3072."""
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
    """Confirma que o Qdrant responde e se a coleção existe."""
    client.get_collections()
    return client.collection_exists(collection_name=NOME_COLECAO)


def salvar_chunks_no_banco(chunks: list[str], vetores: list[list[float]], nome_arquivo: str) -> int:
    """Recebe os textos fatiados e seus vetores, e salva no Qdrant."""
    inicializar_banco()

    pontos = []
    for i, (texto, vetor) in enumerate(zip(chunks, vetores)):
        ponto = PointStruct(
            id=str(uuid.uuid4()),
            vector=vetor,
            payload={
                "texto": texto,
                "arquivo": nome_arquivo,
                "chunk_id": i,
            },
        )
        pontos.append(ponto)

    client.upsert(collection_name=NOME_COLECAO, points=pontos)
    return len(pontos)


def buscar_contexto(vetor_pergunta: list[float], limite: int | None = None) -> str:
    """Busca no Qdrant os chunks que mais correspondem."""
    limite_final = limite if limite is not None else settings.RETRIEVE_LIMIT
    resposta = client.query_points(
        collection_name=NOME_COLECAO,
        query=vetor_pergunta,
        limit=limite_final,
    )

    textos_encontrados = [ponto.payload["texto"] for ponto in resposta.points if ponto.payload]
    return "\n\n---\n\n".join(textos_encontrados)
