# Support Agent + LLM Gateway

Dois serviços de engenharia de IA pensados para trabalhar juntos. Ainda **não estão ligados em runtime**: o agente chama o modelo direto; o gateway já expõe a API unificada que o agente vai consumir.

| Serviço | Pasta | Papel |
|---|---|---|
| **Support Agent** | `support_agent/` | Chat de suporte com memória (Postgres), roteador BUSCA/CHAT e RAG (PDF → Qdrant, score, citação) |
| **LLM Gateway** | `llm_gateway/` | Porta única para LLMs: rate limit, fallback de provedor, log de tokens/custo, embeddings, observabilidade |
| Semantic RAG | `semantic_rag/` | Precursor do RAG (hoje o pipeline vive no agente) |

## O que já funciona

**Agente:** upload de PDF, busca vetorial com limiar de score, citações (`arquivo` / página), `/retrieve` separado do `/chat`, sessão com nome do usuário.

**Gateway:** `POST /v1/completions` e `POST /v1/embeddings`, API keys (`dev-local`, `support-agent`), fallback se o provedor pedido não estiver configurado, Redis (cota) + Postgres (auditoria), OpenLIT + Prometheus em `/metrics`.

## Arquitetura

```
Cliente
   │
   ▼
support_agent     sessão, PDF, Qdrant
   │
   │  hoje: Gemini direto
   │  próximo passo: HTTP para o gateway
   ▼
llm_gateway       provedores, cota, custo, métricas
```

Regra de desenho: o agente não deveria conhecer vendor; o gateway não conhece PDF nem ticket.

## Como rodar (local)

Copie os `.env.example` (nunca commite `.env` com chaves reais).

**Agente** — Qdrant `:6333`, Postgres `:5433`, API `:8000`

```bash
cd support_agent
cp .env.example .env   # preencha GOOGLE_API_KEY
uvicorn main:app --host 127.0.0.1 --port 8000
```

**Gateway** — Postgres `:5435`, Redis `:6379`, API `:8001`

```bash
cd llm_gateway
cp .env.example .env   # preencha GEMINI_API_KEY
uvicorn main:app --host 127.0.0.1 --port 8001
```

Keys de bootstrap do gateway (depois de subir): `dev-local` e `support-agent` no header `x-api-key`.

## Próximo passo

Ligar o agente ao gateway (`GATEWAY_URL` + `x-api-key: support-agent`) para classificação, embeddings e resposta passarem todos pela mesma porta.

## Stack

Python, FastAPI, Postgres, Redis, Qdrant, Gemini, Prometheus / OpenLIT.
