# AGENTS.md — Guia de Arquitetura, Decisões e Segurança

Este arquivo documenta **todas as decisões arquiteturais**, **o que foi implementado** em cada fase e as **regras obrigatórias de testes negativos e de segurança** que qualquer desenvolvedor ou agente de IA deve seguir ao trabalhar neste repositório.

---

## 1. Visão Geral e Estratégia de Branching (Fase 0)

- **Estrutura:** Monorepo na raiz `/home/rafaelmachado18/AI` contendo os serviços [`llm_gateway`](file:///home/rafaelmachado18/AI/llm_gateway), [`semantic_rag`](file:///home/rafaelmachado18/AI/semantic_rag) e [`support_agent`](file:///home/rafaelmachado18/AI/support_agent).
- **Branch de trabalho:** `feat/unified-ai-platform` (criada a partir da `main`, mantendo a `main` intacta como fallback).
- **Portas padrão (Docker Compose na raiz):**
  - `llm_gateway`: `8000`
  - `semantic_rag`: `8001` (mapeado para `8000` interno)
  - `support_agent`: `8002` (mapeado para `8000` interno)
  - `postgres`: `5432` (bancos `llm_gateway_db` e `agent_memory` criados via [`infra/init-db.sql`](file:///home/rafaelmachado18/AI/infra/init-db.sql))
  - `redis`: `6379`
  - `qdrant`: `6333`
  - `prometheus`: `9090`
  - `grafana`: `3000`

---

## 2. Decisões Arquiteturais e o que foi Codado (Fase 1)

### 2.1. Roteamento Obrigatório via LLM Gateway
- **Decisão:** Nenhum serviço satélite (`semantic_rag` ou `support_agent`) deve chamar provedores de LLM (Gemini, OpenAI, Anthropic, Groq) diretamente com SDKs locais. Toda geração de texto e embeddings deve passar pelo `llm_gateway` via HTTP com autenticação por `x-api-key`.
- **Por quê:** Centraliza FinOps (contagem de tokens e custo), rate limiting por equipe, fallback entre provedores e futura camada de Semantic Cache/Guardrails sem duplicar lógica.
- **O que foi codado:**
  - [`semantic_rag/config.py`](file:///home/rafaelmachado18/AI/semantic_rag/config.py): configurações via `pydantic-settings` (`GATEWAY_URL`, `GATEWAY_API_KEY`, `QDRANT_URL`, etc.).
  - [`semantic_rag/services/ai_service.py`](file:///home/rafaelmachado18/AI/semantic_rag/services/ai_service.py): refatorado para usar `httpx.AsyncClient` chamando `/v1/embeddings` e `/v1/completions` no `llm_gateway`.
  - [`support_agent/config.py`](file:///home/rafaelmachado18/AI/support_agent/config.py): `GOOGLE_API_KEY` tornou-se opcional; adicionadas `GATEWAY_URL`, `GATEWAY_API_KEY`, `RAG_URL`, `LLM_PROVIDER`, `LLM_MODEL` e `EMBEDDING_MODEL`.
  - [`support_agent/services/ai_service.py`](file:///home/rafaelmachado18/AI/support_agent/services/ai_service.py): refatorado para rotear `gerar_embeddings`, `classificar_intencao` e `gerar_resposta_agente` pelo `llm_gateway`.

### 2.2. Infraestrutura Unificada & Observabilidade
- **Decisão:** Consolidar bancos, vetor DB e métricas em um único [`docker-compose.yml`](file:///home/rafaelmachado18/AI/docker-compose.yml) na raiz, usando o padrão `/metrics` (Prometheus) nos 3 serviços FastAPI.
- **O que foi codado:**
  - [`semantic_rag/Dockerfile`](file:///home/rafaelmachado18/AI/semantic_rag/Dockerfile) e [`support_agent/Dockerfile`](file:///home/rafaelmachado18/AI/support_agent/Dockerfile).
  - [`infra/prometheus.yml`](file:///home/rafaelmachado18/AI/infra/prometheus.yml) fazendo scrape de `llm_gateway:8000`, `semantic_rag:8000` e `support_agent:8000`.
  - Instrumentação com `prometheus-fastapi-instrumentator` em [`semantic_rag/main.py`](file:///home/rafaelmachado18/AI/semantic_rag/main.py) e [`support_agent/main.py`](file:///home/rafaelmachado18/AI/support_agent/main.py) (o `llm_gateway` já possuía + OpenTelemetry/OpenLIT).
  - Endpoint `/health` padronizado nos 3 serviços verificando dependências críticas (Postgres, Redis, Qdrant, Gateway).

### 2.3. Hardening de Segurança e Validação
- **O que foi codado:**
  - [`llm_gateway/services/providers/base_provider.py`](file:///home/rafaelmachado18/AI/llm_gateway/services/providers/base_provider.py): validação estrita de `Message.role` (`system | user | assistant`), limites de tamanho em `content` e `messages`, faixa de `temperature` (`0.0` a `2.0`), e validação de `EmbeddingRequest.input` (sem strings vazias, máx. 100 itens).
  - [`llm_gateway/services/gateway_service.py`](file:///home/rafaelmachado18/AI/llm_gateway/services/gateway_service.py) e [`llm_gateway/main.py`](file:///home/rafaelmachado18/AI/llm_gateway/main.py): correção do estorno (`refund`) respeitando `max_tokens` da API key e sanitização de mensagens de erro `500` (não vazar detalhes internos/chaves).
  - [`semantic_rag/services/pdf_service.py`](file:///home/rafaelmachado18/AI/semantic_rag/services/pdf_service.py) e [`support_agent/services/pdf_service.py`](file:///home/rafaelmachado18/AI/support_agent/services/pdf_service.py): função `resolve_safe_upload_path` impedindo **Path Traversal** (`../`, `..\\`, null bytes), validação de extensão/MIME `.pdf`, limite máximo de bytes (`MAX_PDF_MB`) e validação da assinatura mágica `%PDF`.
  - [`support_agent/main.py`](file:///home/rafaelmachado18/AI/support_agent/main.py): validação de `session_id` via regex (`^[a-zA-Z0-9_-]{1,64}$`), limite de tamanho em `ChatRequest.message` e `user_name`, e tratamento seguro de erros upstream (`502` sem vazar `GATEWAY_API_KEY`).

---

## 3. Protocolo Obrigatório de Segurança e Testes (Sempre Executar!)

> [!IMPORTANT]
> **Regra para qualquer alteração futura:**
> 1. **Sempre** documente neste `AGENTS.md` novas decisões arquiteturais, novos endpoints, mudanças de contrato ou novos controles de segurança.
> 2. **Sempre** crie ou atualize testes negativos e de segurança para qualquer funcionalidade adicionada.
> 3. **Nunca** faça commit ou dê uma tarefa como concluída sem executar a suíte completa de testes negativos e de segurança.

### Checklist de Segurança que DEVE permanecer coberto por testes
1. **Autenticação e Controle de Acesso (`llm_gateway`):**
   - Requisições sem `x-api-key` devem ser bloqueadas (`422`).
   - Chaves inválidas ou inativas devem retornar `401`.
2. **Rate Limiting e Estorno (`llm_gateway`):**
   - Exceder a cota de tokens deve retornar `429`.
   - Falhas de provedor devem estornar os tokens estimados respeitando o `max_tokens` da chave.
3. **Validação de Payload e Anti-Abuso (`llm_gateway`, `semantic_rag`, `support_agent`):**
   - Roles inválidas (ex: `"admin"`), listas vazias, `temperature` fora de `[0, 2]` e textos vazios/gigantes devem ser rejeitados com `422`/`400`.
   - `session_id` com caracteres especiais, SQL injection ou path traversal deve ser rejeitado com `400`.
4. **Upload Seguro de Arquivos (`semantic_rag` e `support_agent`):**
   - Tentativas de *Path Traversal* (`../../etc/passwd.pdf`) nunca podem gravar fora de `uploads/`.
   - Arquivos falsificados (extensão `.pdf` mas conteúdo HTML/script/binário sem cabeçalho `%PDF`) devem ser rejeitados com `400`.
   - Arquivos acima de `MAX_PDF_MB` ou extensões não-PDF devem ser rejeitados com `400`.
5. **Isolamento de Erros e Roteamento:**
   - Erros internos (`500`) ou falhas de gateway (`502`) nunca podem expor chaves de API (`GEMINI_API_KEY`, `GATEWAY_API_KEY`) ou stack traces ao cliente.
   - `semantic_rag` e `support_agent` não podem depender de SDK direto de LLM; todas as chamadas devem passar pelo `llm_gateway`.

### Como executar a suíte de testes negativos e de segurança

```bash
/home/rafaelmachado18/AI/.venv/bin/python tests/run_all_tests.py
```
