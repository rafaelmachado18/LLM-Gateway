import fitz
from fastapi import UploadFile
from langchain_text_splitters import RecursiveCharacterTextSplitter


text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200,
    length_function=len,
)

async def processar_pdf(file: UploadFile, file_path: str):

    
    # Salva arquivo no disco 
    with open(file_path, "wb") as buffer:
        content = await file.read()
        buffer.write(content)
    
    # Extrai o texto usando fitz (PyMuPDF)
    texto_extraido = ""
    try:
        pdf_document = fitz.open(file_path)
        for page_num in range(len(pdf_document)):
            page = pdf_document.load_page(page_num)
            texto_extraido += page.get_text()
        pdf_document.close()
    except Exception as e:
        # Se der erro na leitura, lançamos o erro de volta para o main.py
        raise Exception(f"Falha ao ler o PDF: {str(e)}")

    # Faz o chunking
    chunks = text_splitter.split_text(texto_extraido)

    # Devolvemos o texto inteiro e os pedaços para quem chamou a função
    return texto_extraido, chunks