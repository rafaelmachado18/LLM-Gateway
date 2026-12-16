import asyncio
import httpx

from config import settings


def _gateway_headers() -> dict[str, str]:
    return {"x-api-key": settings.GATEWAY_API_KEY}


async def gerar_embeddings(textos: list[str], task_type: str = "RETRIEVAL_DOCUMENT"):
    """
    Gera vetores para o Qdrant via LLM Gateway.
    Use RETRIEVAL_DOCUMENT na ingestão e RETRIEVAL_QUERY na pergunta.
    """
    todos_vetores = []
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


async def classificar_intencao(pergunta: str, historico_formatado: str) -> str:
    """
    Roteador de intenção via LLM Gateway. Retorna "BUSCA" ou "CHAT".
    """
    prompt = f"""
    Você é um roteador de sistema. Analise a PERGUNTA do usuário e o HISTÓRICO da conversa.
    Se a pergunta for técnica, pedir instruções, manuais, dados específicos ou exigir conhecimento externo, responda APENAS com a palavra: BUSCA
    Se a pergunta for uma saudação, agradecimento, conversa fiada ou continuação direta do contexto atual sem precisar de fatos novos, responda APENAS com a palavra: CHAT

    HISTÓRICO RECENTE:
    {historico_formatado}

    PERGUNTA DO USUÁRIO:
    {pergunta}
    """

    try:
        async with httpx.AsyncClient(base_url=settings.GATEWAY_URL, timeout=30.0) as client:
            res = await client.post(
                "/v1/completions",
                headers=_gateway_headers(),
                json={
                    "provider": settings.LLM_PROVIDER,
                    "model": settings.LLM_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.0,
                },
            )
            res.raise_for_status()
            intencao = (res.json().get("content") or "").strip().upper()

        if intencao not in ["BUSCA", "CHAT"]:
            return "BUSCA"

        return intencao

    except Exception as e:
        print(f"Erro no roteador via gateway, assumindo BUSCA por segurança: {str(e)}")
        return "BUSCA"


async def gerar_resposta_agente(
    pergunta: str,
    historico_formatado: str,
    contexto_qdrant: str = "",
    user_name: str | None = None,
    busca_sem_fontes: bool = False,
) -> str:
    """
    Gera a resposta final da IA via LLM Gateway com memória de curto prazo (Postgres)
    e conhecimento técnico de longo prazo (Qdrant).
    """
    instrucao_contexto = ""
    if contexto_qdrant:
        instrucao_contexto = f"""
        INFORMAÇÃO TÉCNICA RECUPERADA DA BASE DE CONHECIMENTO:
        Use ESTRITAMENTE as informações abaixo para embasar sua resposta técnica.
        Quando usar um trecho, cite o arquivo e a página (ex.: "manual.pdf, p. 3").
        Se a resposta não estiver aí, diga que não tem a informação técnica no momento, mas tente ajudar com base no histórico.

        {contexto_qdrant}
        """
    elif busca_sem_fontes:
        instrucao_contexto = """
        Não há trechos da base de conhecimento com score suficiente para esta pergunta.
        Não invente procedimentos de manuais. Se for uma dúvida técnica, diga que não encontrou a informação na base.
        """

    instrucao_usuario = ""
    if user_name:
        instrucao_usuario = f"O nome do usuário é {user_name}. Trate-o pelo nome quando for natural."

    system_prompt = f"""
    Você é um assistente de suporte técnico prestativo, educado e inteligente.
    Sua missão é ajudar o usuário respondendo suas dúvidas e mantendo um diálogo natural.
    {instrucao_usuario}

    Regras:
    1. Leve sempre em consideração o HISTÓRICO DA CONVERSA para não se repetir, manter o contexto e saber de quem você está falando.
    2. Se houver INFORMAÇÃO TÉCNICA fornecida abaixo, priorize-a e cite arquivo/página.
    3. Se não houver informação técnica, aja naturalmente em saudações; em pergunta técnica, admita a falta na base.
    """

    user_prompt = f"""
    HISTÓRICO DA CONVERSA:
    {historico_formatado}

    {instrucao_contexto}

    PERGUNTA DO USUÁRIO:
    {pergunta}
    """

    async with httpx.AsyncClient(base_url=settings.GATEWAY_URL, timeout=60.0) as client:
        res = await client.post(
            "/v1/completions",
            headers=_gateway_headers(),
            json={
                "provider": settings.LLM_PROVIDER,
                "model": settings.LLM_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt.strip()},
                    {"role": "user", "content": user_prompt.strip()},
                ],
                "temperature": 0.4,
            },
        )
        res.raise_for_status()
        return res.json()["content"]
