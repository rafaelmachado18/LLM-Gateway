from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct
import uuid

# Conecta ao Docker
client = QdrantClient(url="http://localhost:6333")
NOME_COLECAO = "textos"

def inicializar_banco():
    """Verifica se a coleção já existe. Se não, cria uma nova com dimensão 3072."""
    if not client.collection_exists(collection_name=NOME_COLECAO):
        client.create_collection(
            collection_name=NOME_COLECAO,
            vectors_config=VectorParams(
                size=3072, 
                distance=Distance.COSINE
            ),
        )
        print(f"Coleção '{NOME_COLECAO}' criada com sucesso!")

def salvar_chunks_no_banco(chunks: list[str], vetores: list[list[float]], nome_arquivo: str):
    """Recebe os textos fatiados e seus vetores, e salva no Qdrant."""
    
    # Crição do Banco Qdrant
    inicializar_banco() 
    
    pontos = []
    for i, (texto, vetor) in enumerate(zip(chunks, vetores)):
        ponto = PointStruct(
            id=str(uuid.uuid4()),
            vector=vetor,
            payload={
                "texto": texto,
                "arquivo": nome_arquivo,
                "chunk_id": i
            }
        )
        pontos.append(ponto)
    
    client.upsert(collection_name=NOME_COLECAO, points=pontos)
    return len(pontos)

def buscar_contexto(vetor_pergunta: list[float], limite: int = 3): #Busca no Qdrant os chunks que mais correspondem
    
    resposta = client.query_points(
        collection_name=NOME_COLECAO,
        query=vetor_pergunta,
        limit=limite
    )
    
    textos_encontrados = [ponto.payload["texto"] for ponto in resposta.points]
    
    return "\n\n---\n\n".join(textos_encontrados)