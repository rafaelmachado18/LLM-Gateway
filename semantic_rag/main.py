import os
from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel

from services.pdf_service import processar_pdf 
from services.ai_service import gerar_embeddings, gerar_resposta_com_contexto
from qdrant_dao import inicializar_banco, salvar_chunks_no_banco, buscar_contexto

app = FastAPI()

# Garante que a pasta uploads existe assim que rodamos o FastAPI
os.makedirs("uploads", exist_ok=True)

@app.get("/")
async def root():
    return {"message": "API funcionando"}

@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    file_path = f"uploads/{file.filename}"
    try:
        # Extrai pdf
        texto, chunks = await processar_pdf(file, file_path)
        
        # Espera a geração de embeddings  do pdf
        vetores = await gerar_embeddings(chunks)
        
        # Salva tudo no Qdrant
        total = salvar_chunks_no_banco(chunks, vetores, file.filename)
        
       
        return {"status": "sucesso", "chunks_salvos": total}
    except Exception as e:
        return {"erro": str(e)}
    
class PerguntaRequest(BaseModel):
    pergunta: str

@app.post("/ask")
async def fazer_pergunta(req: PerguntaRequest):
    pergunta = req.pergunta
    try:
        # Espera a geração de embeddings da pergunta
        vetores = await gerar_embeddings([pergunta])
        vetor_pergunta = vetores[0]
        
        # Busca os textos no Qdrant
        contexto_recuperado = buscar_contexto(vetor_pergunta, limite=3)
        
        if not contexto_recuperado:
            return {"resposta": "Nenhum texto encontrado no banco para basear a resposta."}
        
        # 3. Manda o texto e a pergunta para o Gemini formular a resposta final
        resposta_final = gerar_resposta_com_contexto(pergunta, contexto_recuperado)
        
        return {
            "pergunta": pergunta,
            "resposta": resposta_final,
            "trechos_usados": contexto_recuperado 
        }
    except Exception as e:
        return {"erro": str(e)}