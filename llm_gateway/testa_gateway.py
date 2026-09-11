"""
Testes da Fase 2 do LLM Gateway.

    cd llm_gateway
    python testa_gateway.py --url http://127.0.0.1:8001
"""

from __future__ import annotations

import argparse
import sys

from config import settings


def checar_api(base_url: str):
    import httpx
    from database.connection import SessionLocal
    from database.models import RequestLog

    headers = {"x-api-key": settings.BOOTSTRAP_DEV_KEY}

    with httpx.Client(base_url=base_url, timeout=90.0) as client:
        health = client.get("/health")
        health.raise_for_status()
        payload = health.json()
        print(f"    /health => {payload}")
        assert payload.get("postgres") == "connected", "Postgres não conectou"
        assert payload.get("redis") == "connected", "Redis não conectou"
        print("OK  /health: Postgres e Redis connected")

        sem_chave = client.post(
            "/v1/completions",
            json={
                "provider": "mock",
                "model": "mock-v1",
                "messages": [{"role": "user", "content": "oi"}],
            },
        )
        assert sem_chave.status_code == 422, f"Sem header deveria ser 422, veio {sem_chave.status_code}"
        print("OK  completions sem x-api-key -> 422")

        chave_ruim = client.post(
            "/v1/completions",
            headers={"x-api-key": "chave-invalida"},
            json={
                "provider": "mock",
                "model": "mock-v1",
                "messages": [{"role": "user", "content": "oi"}],
            },
        )
        assert chave_ruim.status_code == 401, f"Key inválida deveria ser 401, veio {chave_ruim.status_code}"
        print("OK  completions com key inválida -> 401")

        provedores = client.get("/v1/providers", headers=headers)
        provedores.raise_for_status()
        nomes = provedores.json()["providers"]
        print(f"    providers => {nomes}")
        assert "mock" in nomes
        assert "gemini" in nomes
        assert "groq" not in nomes, "Groq não deveria estar registrado sem GROQ_API_KEY"
        print("OK  /v1/providers: gemini+mock, groq ausente")

        mock = client.post(
            "/v1/completions",
            headers=headers,
            json={
                "provider": "mock",
                "model": "mock-v1",
                "messages": [{"role": "user", "content": "ping"}],
            },
        )
        mock.raise_for_status()
        body = mock.json()
        print(f"    mock => provider={body.get('provider')} cost={body.get('cost')}")
        assert body["provider"] == "mock"
        assert "FALLBACK" in body["content"]
        print("OK  /v1/completions mock")

        fallback = client.post(
            "/v1/completions",
            headers=headers,
            json={
                "provider": "groq",
                "model": "llama-3.1-8b-instant",
                "messages": [{"role": "user", "content": "Responda só: ok"}],
            },
        )
        fallback.raise_for_status()
        fb = fallback.json()
        print(f"    fallback groq=> {fb.get('provider')} model={fb.get('model')}")
        assert fb["provider"] in {"gemini", "mock"}
        print("OK  fallback: groq sem chave caiu para provedor real/mock")

        gemini = client.post(
            "/v1/completions",
            headers=headers,
            json={
                "provider": "gemini",
                "model": "gemini-2.5-flash",
                "messages": [{"role": "user", "content": "Responda apenas a palavra: ok"}],
            },
        )
        gemini.raise_for_status()
        gbody = gemini.json()
        print(f"    gemini => provider={gbody.get('provider')} tokens={gbody.get('total_tokens')} cost={gbody.get('cost')}")
        assert gbody["provider"] == "gemini"
        assert gbody["content"]
        print("OK  /v1/completions gemini")

        stream = client.post(
            "/v1/completions",
            headers=headers,
            json={
                "provider": "mock",
                "model": "mock-v1",
                "stream": True,
                "messages": [{"role": "user", "content": "stream"}],
            },
        )
        stream.raise_for_status()
        texto = stream.text
        assert "FALLBACK" in texto or "resiliência" in texto or "funcionou" in texto
        print("OK  stream mock")

        emb = client.post(
            "/v1/embeddings",
            headers=headers,
            json={"input": "como reiniciar o serviço", "task_type": "RETRIEVAL_QUERY"},
        )
        emb.raise_for_status()
        ebody = emb.json()
        print(f"    embeddings dim={len(ebody['embeddings'][0])} tokens={ebody.get('prompt_tokens')} cost={ebody.get('cost')}")
        assert ebody["provider"] == "gemini"
        assert len(ebody["embeddings"]) == 1
        assert len(ebody["embeddings"][0]) == 3072
        print("OK  /v1/embeddings dimensão 3072")

        metrics = client.get("/metrics")
        assert metrics.status_code == 200
        assert "http_requests_total" in metrics.text or "http_request" in metrics.text
        print("OK  /metrics exposto")

    db = SessionLocal()
    try:
        ultimo = db.query(RequestLog).order_by(RequestLog.created_at.desc()).first()
        assert ultimo is not None, "Nenhum log gravado"
        assert ultimo.api_key == settings.BOOTSTRAP_DEV_KEY, f"Log ainda hardcoded? api_key={ultimo.api_key}"
        print(f"OK  request_logs api_key={ultimo.api_key} served={ultimo.served_provider} cost={ultimo.cost}")
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    args = parser.parse_args()

    try:
        checar_api(args.url)
    except Exception as e:
        print(f"FALHA: {e}")
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
