"""Persistencia e validacao de arquivos PDF enviados por upload."""

import os
import shutil
import uuid

from fastapi import HTTPException

from .config import PDF_DIR

CABECALHO_PDF = b"%PDF-"


def salvar_pdf_upload(arquivo, prefixo=None):
    """Grava o upload em PDF_DIR e valida a assinatura do arquivo.

    Retorna o caminho final. Levanta HTTPException 400 quando o arquivo nao
    termina em .pdf ou nao comeca com a assinatura %PDF-.
    """
    nome = arquivo.filename or "artigo.pdf"
    if not nome.lower().endswith(".pdf"):
        raise HTTPException(400, "The file must be a PDF")
    prefixo = prefixo if prefixo is not None else uuid.uuid4().int % 10**9
    base = os.path.basename(nome).replace(" ", "_")
    destino = os.path.join(PDF_DIR, f"{prefixo}_{base}")
    with open(destino, "wb") as f:
        shutil.copyfileobj(arquivo.file, f)
    with open(destino, "rb") as f:
        if f.read(len(CABECALHO_PDF)) != CABECALHO_PDF:
            remover_arquivo(destino)
            raise HTTPException(400, "Invalid file: does not look like a PDF")
    return destino


def remover_arquivo(caminho):
    """Remove um arquivo local ignorando ausencia ou falha de permissao."""
    if caminho and os.path.isfile(caminho):
        try:
            os.remove(caminho)
        except OSError:
            pass
