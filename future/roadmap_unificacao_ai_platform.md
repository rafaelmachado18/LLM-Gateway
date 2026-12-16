# Roadmap de Evolução e Unificação: Enterprise AI Platform

Este documento detalha o plano em fases para unificar os 3 projetos atuais ([`llm_gateway`](file:///home/rafaelmachado18/AI/llm_gateway), [`semantic_rag`](file:///home/rafaelmachado18/AI/semantic_rag) e [`support_agent`](file:///home/rafaelmachado18/AI/support_agent)) em uma **Plataforma Enterprise de AI Engineering** com observabilidade, estado da arte em RAG/Agentes, frontend e benchmarks reproduzíveis.

---

## Arquitetura Alvo (Visão Final)

```mermaid
flowchart TB
    FE["Frontend (Next.js / Chainlit) - Chat SSE + Painel"] -->|"HTTP / SSE"| AGENT["support_agent (LangGraph + MCP)"]
    AGENT -->|"HTTP (Tool / MCP)"| RAG["semantic_rag (Hybrid Search + Reranker)"]
    AGENT -->|"Todas as chamadas LLM"| GW["llm_gateway (Routing + Semantic Cache + Guardrails)"]
    RAG -->|"Embeddings & LLM"| GW
    RAG -->|"Vetores + BM25"| QDRANT[("Qdrant (Instância Única)")]
    GW -->|"Cache Semântico"| REDIS[("Redis")]
    AGENT & GW -->|"Histórico, Jobs, Tenants"| PG[("PostgreSQL")]
    GW & RAG & AGENT -->|"Métricas /metrics"| PROM["Prometheus"]
    PROM --> GRAF["Grafana (Dashboards FinOps & Latência)"]
    GW & RAG & AGENT -->|"Traces OpenTelemetry"| LF["Langfuse (LLM Observability)"]
```

---

## Fase 0: Estratégia de Git, Branches e Padronização (O Ponto de Partida)

### Como fazer a junção no Git?
O seu repositório `.git` fica na **raiz** (`/home/rafaelmachado18/AI`), ou seja, os 3 projetos já estão em um **monorepo**. Você **não** deve fazer a junção dentro de uma branch de `llm_gateway`, e sim criar uma **branch nova na raiz do repositório**:

```bash
# 1. Garanta que a main está limpa e atualizada
git status
git checkout main

# 2. Crie a branch de unificação na raiz
git checkout -b feat/unified-ai-platform
```

**Por que essa abordagem?**
- Mantém a `main` intacta caso precise demonstrar os projetos antigos separadamente.
- Permite evoluir `llm_gateway`, `semantic_rag` e `support_agent` juntos, com commits atômicos e um único `docker-compose.yml` na raiz.

### Checklist da Fase 0
- [ ] Criar a branch `feat/unified-ai-platform` na raiz.
- [ ] Padronizar variáveis de ambiente: criar um `.env.example` na raiz consolidando chaves de API (`OPENAI_API_KEY`, `GEMINI_API_KEY`, etc.), URLs internas (`GATEWAY_URL=http://llm_gateway:8000`, `RAG_URL=http://semantic_rag:8001`) e credenciais de banco.
- [ ] Garantir que cada um dos 3 serviços tenha seu próprio `Dockerfile` funcional e leve (multi-stage ou `python:3.11-slim`).
- [ ] Definir portas padrão na rede interna Docker:
  - `llm_gateway`: `8000`
  - `semantic_rag`: `8001`
  - `support_agent`: `8002`
  - `frontend`: `3000`

---

## Fase 1: Unificação da Infraestrutura & Observabilidade

**Objetivo:** Subir todo o ecossistema com um único `docker compose up` e ter visibilidade total de métricas e traces.

### 1.1. Docker Compose Unificado (na raiz)
- [ ] Consolidar os `docker-compose.yml` de `llm_gateway` e `support_agent` em `/home/rafaelmachado18/AI/docker-compose.yml`.
- [ ] Subir uma **única instância** de cada dependência compartilhada:
  - `qdrant` (para `semantic_rag` e memória do `support_agent`, usando *collections* separadas).
  - `postgres` (com schemas/databases separados para `llm_gateway` e `support_agent`).
  - `redis` (para Semantic Cache e rate limiting).
  - `prometheus` e `grafana` (aproveitando e expandindo `llm_gateway/prometheus.yml` e `llm_gateway/grafana`).
  - `langfuse` (open-source, para tracing de prompts, latência e custos de LLM).

### 1.2. Roteamento Obrigatório via `llm_gateway`
- [ ] Refatorar `support_agent` e `semantic_rag` para **nunca** instanciarem clientes diretos da OpenAI/Anthropic/Gemini.
- [ ] Todas as chamadas de `chat/completions` e `embeddings` devem apontar para `http://llm_gateway:8000/v1/...`.

### 1.3. Instrumentação de Observabilidade
- [ ] Expor endpoint `/metrics` (Prometheus) nos 3 serviços Python (`prometheus-fastapi-instrumentator`).
- [ ] Criar dashboard no Grafana com:
  - Latência p50 / p95 / p99 por serviço.
  - Taxa de erro HTTP (4xx / 5xx).
  - Consumo de tokens (input vs. output) e custo estimado por hora.
- [ ] Integrar **OpenTelemetry / Langfuse SDK** para gerar um `trace_id` único que acompanha a requisição do `support_agent` até o `semantic_rag` e o `llm_gateway`.

---

## Fase 2: Evolução Técnica para Estado da Arte

**Objetivo:** Implementar os padrões arquiteturais que resolvem problemas reais de produção (custo, latência, alucinação e segurança).

### 2.1. `llm_gateway` → AI Gateway & FinOps
- [ ] **Semantic Caching (Redis + Embeddings):** Antes de chamar o LLM, gerar embedding do prompt e buscar no Redis por similaridade de cosseno (ex: threshold > `0.95`). Se der *hit*, retornar em `<50ms` sem gastar tokens.
- [ ] **Model Routing Inteligente:** Classificador leve (por tamanho, complexidade ou regex/LLM pequeno) que roteia perguntas simples para modelos rápidos/baratos e raciocínio complexo para modelos *frontier*.
- [ ] **Resiliência (Circuit Breaker & Fallback):** Se o provedor primário retornar `429` (Rate Limit) ou `5xx`, fazer fallback automático para o provedor secundário.
- [ ] **Guardrails:** Mascaramento de PII (CPF, e-mail, telefone) antes do envio e detecção básica de *Prompt Injection*.

### 2.2. `semantic_rag` → Hybrid & Evaluated RAG
- [ ] **Hybrid Search no Qdrant:** Combinar busca vetorial densa (semântica) com busca esparsa (BM25/palavras-chave) para não perder termos exatos (códigos, nomes próprios, siglas).
- [ ] **Cross-Encoder Reranking:** Recuperar Top-20 documentos no Qdrant e passar por um *Reranker* (ex: `bge-reranker` ou Cohere Rerank) para enviar apenas o Top-5 mais relevante ao LLM.
- [ ] **Pipeline de Evals (Ragas / DeepEval):** Criar script de avaliação medindo *Faithfulness* (fidelidade ao contexto), *Answer Relevance* e *Context Precision*.

### 2.3. `support_agent` → Orquestração Multi-Estado
- [ ] **Grafo de Estados (LangGraph):** Substituir loops simples por uma máquina de estados explícita: *Triagem → Consulta RAG → Validação → Resposta* (ou *Human-in-the-Loop* para ações críticas).
- [ ] **Desacoplamento via Tool / MCP:** O `support_agent` consome o `semantic_rag` exclusivamente via HTTP ou **MCP (Model Context Protocol)**.

---

## Fase 3: Frontend & Experiência Visual

**Objetivo:** Criar uma interface que demonstre tanto a experiência do usuário final quanto o poder da engenharia por trás.

- **Stack sugerida:** **Next.js + Tailwind CSS** (ideal para portfólio) ou **Chainlit** (para MVP rápido em Python).
- **Visão 1 — Chat do Usuário (`support_agent`):**
  - Streaming de resposta em tempo real via **SSE (Server-Sent Events)**.
  - Indicadores de progresso (*"Consultando base de conhecimento..."*, *"Verificando cache..."*).
  - **Citações clicáveis:** Mostrar exatamente qual documento e trecho retornado pelo `semantic_rag` embasou a resposta.
- **Visão 2 — Painel de Engenharia:**
  - Botão/Toggle para ligar e desligar o **Semantic Cache** e comparar a latência ao vivo.
  - Links diretos ou embeds dos dashboards do **Grafana** e **Langfuse**.

---

## Fase 4: Hardening, Benchmarks & Estratégia de LinkedIn

**Objetivo:** Provar com dados reais que a arquitetura funciona e transformar cada entrega em autoridade técnica.

### 4.1. Testes de Carga e Caos
- [ ] Criar script de carga com `k6` ou `Locust` simulando 50 usuários simultâneos.
- [ ] Coletar métricas reais antes e depois do Semantic Cache (latência p95, *Cache Hit Rate*, economia de tokens).
- [ ] Testar resiliência: derrubar um provedor/container e validar que o fallback do `llm_gateway` mantém o sistema no ar.

### 4.2. Documentação de Engenharia
- [ ] Atualizar o `README.md` da raiz com:
  - Diagrama de arquitetura completo.
  - Decisões técnicas e trade-offs (ex: *por que Qdrant? por que Semantic Cache no Redis?*).
  - Comando único para rodar tudo (`docker compose up -d`).

### 4.3. Série de Posts no LinkedIn
- **Post 1 (Arquitetura):** *"Como unifiquei 3 microsserviços de IA em uma plataforma com LLM Gateway, Prometheus e Grafana."*
- **Post 2 (FinOps & Latência):** *"Reduzindo a latência p95 de 2.4s para 45ms com Semantic Caching no Redis."*
- **Post 3 (Qualidade de RAG):** *"Por que apenas busca vetorial não basta: implementando Hybrid Search + Reranking no Qdrant."*
- **Post 4 (Demo em Vídeo):** Vídeo curto (60-90s) mostrando o Frontend respondendo com citações + o Trace completo no Langfuse/Grafana ao vivo.
