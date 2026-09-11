"""
Verificações das correções do Support Agent.

Uso (com a API e o Docker no ar):
    cd support_agent
    python testa_correcoes.py

Só o contrato HTTP (API já rodando em http://127.0.0.1:8000):
    python testa_correcoes.py --url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import sys

from pydantic import ValidationError

from config import settings
from main import ChatRequest, RetrieveRequest


def checar_config():
    assert settings.QDRANT_COLLECTION == "kb_suporte", (
        f"Coleção inesperada: {settings.QDRANT_COLLECTION}"
    )
    assert settings.DATABASE_URL, "DATABASE_URL vazia"
    assert settings.QDRANT_URL, "QDRANT_URL vazia"
    assert settings.GOOGLE_API_KEY, "GOOGLE_API_KEY vazia"
    print("OK  config: DATABASE_URL, QDRANT_URL e coleção kb_suporte carregados do .env")


def checar_contrato_json():
    ChatRequest(message="olá", user_name="Rafael")
    RetrieveRequest(query="como reiniciar o serviço")
    try:
        ChatRequest(message="")
        raise AssertionError("ChatRequest deveria recusar message vazia")
    except ValidationError:
        pass
    print("OK  contrato: POST /chat e POST /retrieve exigem JSON")


def checar_api(base_url: str):
    import httpx

    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        health = client.get("/health")
        health.raise_for_status()
        payload = health.json()
        print(f"    /health => {payload}")
        assert payload.get("postgres") == "connected", "Postgres não conectou"
        assert payload.get("qdrant") == "connected", "Qdrant não conectou"
        assert payload.get("collection") == settings.QDRANT_COLLECTION
        print("OK  /health: Postgres e Qdrant connected, coleção kb_suporte")

        legado = client.post("/chat/teste-contrato", params={"pergunta": "oi"})
        assert legado.status_code == 422, (
            f"Query string antiga ainda foi aceita (status {legado.status_code})"
        )
        print("OK  chat legado: query ?pergunta= agora retorna 422")

        chat = client.post(
            "/chat/teste-correcoes",
            json={"message": "Olá, tudo bem?", "user_name": "Rafael"},
        )
        chat.raise_for_status()
        body = chat.json()
        print(f"    /chat saudação => intencao={body.get('intencao')} user_name={body.get('user_name')}")
        assert body["session_id"] == "teste-correcoes"
        assert body["user_name"] == "Rafael"
        assert body["intencao"] == "CHAT", f"Saudação deveria ser CHAT, veio {body['intencao']}"
        assert body["usou_rag"] is False
        assert body["fontes"] == []
        assert body["resposta"]
        print("OK  chat JSON: saudação -> CHAT, usou_rag=false, fontes=[], nome persistido")

        retrieve_vazio = client.post("/retrieve", json={"query": "assunto inexistente xyzzy"})
        retrieve_vazio.raise_for_status()
        retrieve_body = retrieve_vazio.json()
        print(f"    /retrieve => total={retrieve_body.get('total')} threshold={retrieve_body.get('score_threshold')}")
        assert retrieve_body["query"] == "assunto inexistente xyzzy"
        assert "fontes" in retrieve_body
        assert retrieve_body["score_threshold"] == settings.SCORE_THRESHOLD
        print("OK  /retrieve: contrato com total, score_threshold e fontes")

        upload_ruim = client.post("/upload", files={"file": ("nota.txt", b"nao e pdf", "text/plain")})
        assert upload_ruim.status_code == 400, f"Upload inválido deveria ser 400, veio {upload_ruim.status_code}"
        print("OK  /upload: arquivo que não é PDF retorna 400")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=None, help="Base URL da API já no ar")
    args = parser.parse_args()

    falhou = False
    try:
        checar_config()
        checar_contrato_json()
        if args.url:
            checar_api(args.url)
        else:
            print("Pulei testes HTTP. Suba a API e rode: python testa_correcoes.py --url http://127.0.0.1:8000")
    except Exception as e:
        falhou = True
        print(f"FALHA: {e}")

    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
