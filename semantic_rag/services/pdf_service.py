import os
import fitz
from fastapi import UploadFile
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import settings

text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200,
    length_function=len,
)

MAX_PDF_BYTES = settings.MAX_PDF_MB * 1024 * 1024


def resolve_safe_upload_path(upload_dir: str, filename: str | None) -> tuple[str, str]:
    """Sanitiza o nome do arquivo e garante que permaneça dentro de upload_dir."""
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


async def processar_pdf(file: UploadFile, upload_dir: str = "uploads") -> tuple[str, list[str], str]:
    """Valida tipo, tamanho e assinatura %PDF antes de extrair texto e chunks."""
    nome_arquivo, file_path = resolve_safe_upload_path(upload_dir, file.filename)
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

    with open(file_path, "wb") as buffer:
        buffer.write(content)

    texto_extraido = ""
    try:
        pdf_document = fitz.open(file_path)
        for page_num in range(len(pdf_document)):
            page = pdf_document.load_page(page_num)
            texto_extraido += page.get_text()
        pdf_document.close()
    except Exception as e:
        raise ValueError(f"Falha ao ler o PDF: {str(e)}") from e

    if not texto_extraido.strip():
        raise ValueError("PDF sem texto extraível.")

    chunks = text_splitter.split_text(texto_extraido)
    return texto_extraido, chunks, nome_arquivo
