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


def resolve_safe_upload_path(upload_dir: str, filename: str | None) -> tuple[str, str]:
    """Sanitiza o nome do arquivo e impede path traversal fora de upload_dir."""
    raw_name = (filename or "").replace("\\", "/")
    nome_arquivo = os.path.basename(raw_name).strip()
    if not nome_arquivo or nome_arquivo in {".", ".."} or "\x00" in nome_arquivo:
        raise ValueError("Nome de arquivo inválido.")

    base_dir = os.path.realpath(upload_dir)
    os.makedirs(base_dir, exist_ok=True)
    target_path = os.path.realpath(os.path.join(base_dir, nome_arquivo))
    if not target_path.startswith(base_dir + os.sep):
        raise ValueError("Caminho de arquivo inválido.")

    return nome_arquivo, target_path


async def processar_pdf(file: UploadFile, file_path: str | None = None, upload_dir: str = "uploads") -> list[dict]:
    """Valida o PDF, extrai texto por página e devolve chunks com metadados."""
    nome_arquivo, safe_path = resolve_safe_upload_path(upload_dir, file.filename)
    destino = safe_path if file_path is None else resolve_safe_upload_path(
        os.path.dirname(file_path) or upload_dir,
        os.path.basename(file_path) or nome_arquivo,
    )[1]
    content_type = (file.content_type or "").lower()

    if not nome_arquivo.lower().endswith(".pdf") and content_type != "application/pdf":
        raise ValueError("Envie um arquivo PDF.")

    content = await file.read()
    if not content:
        raise ValueError("Arquivo vazio.")
    if len(content) > MAX_PDF_BYTES:
        raise ValueError(f"PDF acima do limite de {settings.MAX_PDF_MB} MB.")
    if not content.startswith(b"%PDF"):
        raise ValueError("Arquivo não é um PDF válido.")

    with open(destino, "wb") as buffer:
        buffer.write(content)

    chunks: list[dict] = []
    try:
        pdf_document = fitz.open(destino)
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
