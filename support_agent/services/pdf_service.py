import os
from fastapi import UploadFile
from langchain_text_splitters import RecursiveCharacterTextSplitter
import fitz

from config import settings

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200,
    length_function=len,
)

MAX_PDF_BYTES = settings.MAX_PDF_MB * 1024 * 1024


async def processar_pdf(file: UploadFile, file_path: str) -> list[dict]:
    """Valida o PDF, extrai texto por página e devolve chunks com metadados."""
    nome_arquivo = os.path.basename(file.filename or "")
    content_type = (file.content_type or "").lower()

    if not nome_arquivo.lower().endswith(".pdf") and content_type != "application/pdf":
        raise ValueError("Envie um arquivo PDF.")

    content = await file.read()
    if len(content) > MAX_PDF_BYTES:
        raise ValueError(f"PDF acima do limite de {settings.MAX_PDF_MB} MB.")
    if not content.startswith(b"%PDF"):
        raise ValueError("Arquivo não é um PDF válido.")

    os.makedirs(os.path.dirname(file_path) or ".", exist_ok=True)
    with open(file_path, "wb") as buffer:
        buffer.write(content)

    chunks: list[dict] = []
    try:
        pdf_document = fitz.open(file_path)
        for page_num in range(len(pdf_document)):
            page = pdf_document.load_page(page_num)
            texto_pagina = page.get_text().strip()
            if not texto_pagina:
                continue
            for pedaco in text_splitter.split_text(texto_pagina):
                chunks.append(
                    {
                        "texto": pedaco,
                        "arquivo": nome_arquivo,
                        "pagina": page_num + 1,
                        "chunk_id": len(chunks),
                    }
                )
        pdf_document.close()
    except Exception as e:
        raise ValueError(f"Falha ao ler o PDF: {str(e)}") from e

    if not chunks:
        raise ValueError(
            "PDF sem texto extraível (pode ser um scan). OCR fica para uma fase posterior."
        )

    return chunks
