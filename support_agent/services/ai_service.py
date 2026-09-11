from google import genai
from google.genai import types
import asyncio

from config import settings

client = genai.Client(api_key=settings.GOOGLE_API_KEY)


async def gerar_embeddings(textos: list[str], task_type: str = "RETRIEVAL_DOCUMENT"):
    """
    Gera vetores para o Qdrant.
    Use RETRIEVAL_DOCUMENT na ingestão e RETRIEVAL_QUERY na pergunta.
    """
    todos_vetores = []
    tamanho_lote = 100

    for i in range(0, len(textos), tamanho_lote):
        lote_atual = textos[i : i + tamanho_lote]

        res = await client.aio.models.embed_content(
            model="gemini-embedding-001",
            contents=lote_atual,
            config=types.EmbedContentConfig(task_type=task_type),
        )

        todos_vetores.extend([item.values for item in res.embeddings])
        print(f"Lote salvo: {len(todos_vetores)} de {len(textos)} chunks...")

        if i + tamanho_lote < len(textos):
            await asyncio.sleep(10)

    return todos_vetores


async def classificar_intencao(pergunta: str, historico_formatado: str) -> str:
    """
    Roteador de intenção. Retorna "BUSCA" ou "CHAT".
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
        res = await client.aio.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.0),
        )
        intencao = (res.text or "").strip().upper()

        if intencao not in ["BUSCA", "CHAT"]:
            return "BUSCA"

        return intencao

    except Exception as e:
        print(f"Erro no roteador, assumindo BUSCA por segurança: {str(e)}")
        return "BUSCA"


async def gerar_resposta_agente(
    pergunta: str,
    historico_formatado: str,
    contexto_qdrant: str = "",
    user_name: str | None = None,
    busca_sem_fontes: bool = False,
) -> str:
    """
    Gera a resposta final da IA com memória de curto prazo (Postgres)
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

    prompt = f"""
    Você é um assistente de suporte técnico prestativo, educado e inteligente.
    Sua missão é ajudar o usuário respondendo suas dúvidas e mantendo um diálogo natural.
    {instrucao_usuario}

    Regras:
    1. Leve sempre em consideração o HISTÓRICO DA CONVERSA para não se repetir, manter o contexto e saber de quem você está falando.
    2. Se houver INFORMAÇÃO TÉCNICA fornecida abaixo, priorize-a e cite arquivo/página.
    3. Se não houver informação técnica, aja naturalmente em saudações; em pergunta técnica, admita a falta na base.

    HISTÓRICO DA CONVERSA:
    {historico_formatado}

    {instrucao_contexto}

    PERGUNTA DO USUÁRIO:
    {pergunta}
    """

    try:
        res = await client.aio.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return res.text
    except Exception as e:
        raise Exception(f"Erro no motor Gemini ao gerar resposta: {str(e)}")
