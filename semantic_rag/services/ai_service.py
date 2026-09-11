import os
from google import genai
import time
from google.genai import types 
from dotenv import load_dotenv
import asyncio 

load_dotenv()

client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY"))

async def gerar_embeddings(textos: list[str]): 
    todos_vetores = []
    tamanho_lote = 100 
    
    for i in range(0, len(textos), tamanho_lote):
        lote_atual = textos[i : i + tamanho_lote]
        
        # Chamada para o embedding do gemini
        res = client.models.embed_content(
            model="gemini-embedding-001",
            contents=lote_atual,
            config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT")
        )
        
        todos_vetores.extend([item.values for item in res.embeddings])
        print(f"Lote salvo: {len(todos_vetores)} de {len(textos)} chunks...")
        
        if i + tamanho_lote < len(textos):
           
            await asyncio.sleep(10) 
                
    return todos_vetores

def gerar_resposta_com_contexto(pergunta: str, contexto: str):
    
    #Recebe os trechos do livro recuperados do banco e a pergunta do usuário,e pede para o Gemini formular uma resposta baseada SOMENTE nesses trechos.
    
    prompt = f"""
    Você é um assistente especialista Sua missão é responder à pergunta do usuário baseando-se ESTRITAMENTE nos trechos de contexto fornecidos abaixo.
    
    Regras:
    1. Se a resposta não estiver contida nos trechos, diga: "Não encontrei essa informação no texto fornecido."
    2. Não invente informações fora do contexto.
    3. Responda de forma clara e direta.
    
    CONTEXTO RECUPERADO DO LIVRO:
    {contexto}
    
    PERGUNTA DO USUÁRIO: 
    {pergunta}
    """
    
    try:
        # Chamada para o llm padrão do gemini, não é mais embedding
        res = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt
        )
        return res.text
    except Exception as e:
        raise Exception(f"Erro no motor Gemini ao gerar resposta: {str(e)}")