import asyncio
import httpx

from config import settings


def _gateway_headers() -> dict[str, str]:
    return {"x-api-key": settings.GATEWAY_API_KEY}


async def gerar_embeddings(
    textos: list[str],
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> list[list[float]]:
    """Gera embeddings obrigatoriamente através do LLM Gateway."""
    todos_vetores: list[list[float]] = []
    tamanho_lote = 100

    async with httpx.AsyncClient(base_url=settings.GATEWAY_URL, timeout=60.0) as client:
        for i in range(0, len(textos), tamanho_lote):
            lote_atual = textos[i : i + tamanho_lote]
            res = await client.post(
                "/v1/embeddings",
                headers=_gateway_headers(),
                json={
                    "input": lote_atual,
                    "model": settings.EMBEDDING_MODEL,
                    "provider": settings.LLM_PROVIDER,
                    "task_type": task_type,
                },
            )
            res.raise_for_status()
            payload = res.json()
            todos_vetores.extend(payload["embeddings"])

            if i + tamanho_lote < len(textos):
                await asyncio.sleep(1)

    return todos_vetores


async def gerar_resposta_com_contexto(pergunta: str, contexto: str) -> str:
    """Envia contexto e pergunta para o LLM Gateway gerar resposta fundamentada."""
    system_prompt = (
        "Você é um assistente especialista. Sua missão é responder à pergunta do usuário "
        "baseando-se ESTRITAMENTE nos trechos de contexto fornecidos abaixo.\n"
        "Regras:\n"
        '1. Se a resposta não estiver contida nos trechos, diga: "Não encontrei essa informação no texto fornecido."\n'
        "2. Não invente informações fora do contexto.\n"
        "3. Responda de forma clara e direta."
    )
    user_prompt = (
        f"CONTEXTO RECUPERADO DO DOCUMENTO:\n{contexto}\n\n"
        f"PERGUNTA DO USUÁRIO:\n{pergunta}"
    )

    async with httpx.AsyncClient(base_url=settings.GATEWAY_URL, timeout=60.0) as client:
        res = await client.post(
            "/v1/completions",
            headers=_gateway_headers(),
            json={
                "provider": settings.LLM_PROVIDER,
                "model": settings.LLM_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
            },
        )
        res.raise_for_status()
        return res.json()["content"]
