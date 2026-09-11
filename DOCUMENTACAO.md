# Documentação e plano — Support Agent e LLM Gateway

Workspace: `/home/rafaelmachado18/AI`

Premissa desta documentação: o **RAG já está incluso no Support Agent**. A pasta `semantic_rag/` é o precursor (upload de PDF + Qdrant + pergunta isolada). O agente absorveu esse pipeline e acrescentou memória, roteador de intenção e tom de suporte. Daqui para frente trabalhamos em **dois sistemas**:

| Sistema | Pasta | Problema |
|---|---|---|
| **Support Agent** | `support_agent/` | Chat de suporte com memória + RAG interno (PDF → Qdrant → busca quando a pergunta é técnica) |
| **LLM Gateway** | `llm_gateway/` | Porta única para LLMs: contrato unificado, rate limit, fallback, auditoria e métricas |

Eles ainda **não se comunicam**. O agente chama o Gemini direto. **Junção e escala** ficam na seção final.

**Status:** Fase 1 (Support Agent) e Fase 2 (LLM Gateway) feitas. O agente ainda não aponta para o gateway.

- Support Agent: JSON, health, RAG com score/citação, `POST /retrieve`, coleção `kb_suporte`. API local na porta **8000**.
- LLM Gateway: keys (`dev-local`, `support-agent`), fallback, `/v1/embeddings`, custo no log, Redis+Postgres no health. API local na porta **8001**.


```
Cliente
   │
   ▼
support_agent          ← produto (chat, sessão, intenção, RAG)
   │  upload PDF, Qdrant, Postgres de memória
   │  hoje: Gemini direto
   │  depois: passa a falar com o gateway
   ▼
llm_gateway            ← infraestrutura (provedores, limite, log, métricas)
```

Referência externa da seção final: `BASWE__15_AI_Engineering_Projects_Guide.docx.pdf` (15 projetos de AI Engineering). O que já existe aqui cobre, em versão inicial, o **Projeto 6 (RAG)**, o **Projeto 11 (Gateway)** e parte do **Projeto 15 (agente com memória)**.

---

# 1. Support Agent (`support_agent/`) — inclui o RAG

## 1.1 O que é

Agente de suporte técnico conversacional. Duas memórias:

- **Curto prazo:** histórico da sessão no Postgres (sliding window).
- **Longo prazo:** manuais/PDFs no Qdrant (o RAG).

Um roteador decide se a pergunta precisa da base (`BUSCA`) ou se é só conversa (`CHAT`).

## 1.2 Fluxos

**Ingestão (RAG):**

```
POST /upload
  PDF → PyMuPDF → chunks 1000/overlap 200
      → embeddings gemini-embedding-001 (3072 dims, lotes de 100)
      → Qdrant coleção "textos" (Cosine)
```

**Chat:**

```
POST /chat/{session_id}?pergunta=...
  lê ~10 msgs da sessão (máx. 4000 chars)
  classificar_intencao() → BUSCA | CHAT
      BUSCA → embedding da pergunta → top-3 no Qdrant
      CHAT  → contexto vazio
  gerar_resposta_agente(pergunta, histórico, contexto)
  grava user + assistant em messages
```

Se o roteador falhar ou devolver texto estranho, assume `BUSCA`.

## 1.3 Estrutura

```
support_agent/
├── main.py                      # GET /, POST /upload, POST /chat/{session_id}
├── testa_banco.py               # smoke test da coleção Qdrant
├── docker-compose.yml           # Qdrant :6333 + Postgres :5433
├── requirements.txt             # incompleto
├── .env                         # GOOGLE_API_KEY
├── services/
│   ├── agent_service.py         # SupportAgent
│   ├── ai_service.py            # embeddings, roteador, gerador
│   └── pdf_service.py           # extração + RecursiveCharacterTextSplitter
├── database/
│   ├── database.py              # SQLAlchemy → localhost:5433/agent_memory
│   ├── models.py                # ChatMessage, UserSession
│   └── qdrant_dao.py            # coleção "textos"
├── uploads/
├── qdrant_storage/
└── postgres_data/
```

`semantic_rag/` replica `pdf_service`, `qdrant_dao`, embeddings e um `/ask` sem memória. Não é um terceiro produto: é a base já copiada para dentro do agente. Pode ficar como playground de avaliação (`/ask` grounded) ou ser arquivada depois da Fase 1.

## 1.4 Infraestrutura

| Serviço | Imagem | Porta | Função |
|---|---|---|---|
| `vector-db` | `qdrant/qdrant:latest` | 6333 | Base vetorial (RAG) |
| `relational-db` | `postgres:16` | 5433 | Memória das conversas |

Postgres: user `rafael`, db `agent_memory`, URL hardcoded em `database.py`.

## 1.5 Dados

**`messages`** — histórico: `session_id`, `role` (`user`/`assistant`), `content`, `created_at`.

**`sessions` (`UserSession`)** — `session_id`, `user_name`. Tabela existe e **não é usada**.

**Qdrant** — payload `{texto, arquivo, chunk_id}`. Sem página, sem score mínimo, sem filtros.

## 1.6 APIs

| Rota | Entrada | Saída |
|---|---|---|
| `GET /` | — | health textual |
| `POST /upload` | multipart PDF | `{status, chunks_salvos}` |
| `POST /chat/{session_id}` | query `pergunta` | `{session_id, resposta}` |

O chat **não** usa JSON body. Textos longos e caracteres especiais ficam frágeis na query string.

## 1.7 Prompts

- **Roteador** (`gemini-2.5-flash`, temperatura 0): só `BUSCA` ou `CHAT`.
- **Gerador:** assistente de suporte. Sempre usa histórico. Se houver trechos do Qdrant, prioriza-os; se a resposta técnica não estiver lá, admite a falta.

O `/ask` do precursor Semantic RAG era mais rígido (“não invente”). No agente o tom é de atendimento, o que aumenta risco de alucinação se o retrieve for fraco.

## 1.8 Problemas atuais (o que a Fase 1 corrige)

- `requirements.txt` não lista SQLAlchemy, driver Postgres, qdrant-client, google-genai, langchain-text-splitters, python-dotenv.
- Chat por query string; sem auth; sem expiração de sessão.
- `UserSession` morta.
- `classificar_intencao` e `gerar_resposta_agente` são síncronos (bloqueiam o event loop).
- Embedding da **pergunta** usa `task_type=RETRIEVAL_DOCUMENT` (deveria ser `RETRIEVAL_QUERY`).
- Sem citação (`arquivo`/`chunk_id` não voltam na resposta).
- Sem limiar de similaridade: qualquer vizinho entra no contexto.
- Sem streaming; sem fallback se o Gemini cair.
- Upload sem validação de tipo/tamanho; chunking só por caracteres.
- `inicializar_banco` no `main.py` é importado e não chamado no startup (só no upload).

---

# 2. LLM Gateway (`llm_gateway/`)

## 2.1 O que é

API interna no estilo “um único `/v1/completions`”. Qualquer time manda `provider` + `model` + `messages`. O gateway aplica limite, escolhe provedor, faz fallback, grava auditoria e expõe métricas.

Alinhado ao **Projeto 11 do BASWE**: rate limiting, fallback routing e observability — ainda incompleto.

## 2.2 Fluxo

```
POST /v1/completions
Header: x-api-key
Body: { provider, model, messages, temperature, stream }

  RateLimiter Redis (balde 2000, recarga 50 tokens/s)
       429 se saldo insuficiente
  GatewayService
       generate: tenta provider pedido → se falhar, "mock"
       stream:   sem fallback
  RequestLog no Postgres
  /metrics → Prometheus :9090 → Grafana :3000
```

Estimativa de tokens no limite: `(chars das mensagens // 4) + 500`.

## 2.3 Estrutura

```
llm_gateway/
├── main.py
├── config.py                 # GEMINI_API_KEY, DATABASE_URL, REDIS_URL
├── docker-compose.yml        # Postgres 5435, Redis 6379, Prometheus, Grafana
├── prometheus.yml            # scrape host.docker.internal:8000
├── database/
│   ├── connection.py
│   ├── models.py             # RequestLog
│   └── redis_connection.py
└── services/
    ├── gateway_service.py
    ├── rate_limiter.py
    └── providers/
        ├── base_provider.py      # UnifiedRequest / UnifiedResponse
        ├── gemini_provider.py    # ok
        ├── anthropic_provider.py # código ok, config incompleta
        ├── mock_provider.py      # ok
        ├── groq_provider.py      # VAZIO
        └── openai_provider.py    # VAZIO
```

A API **não** está no Docker; só a infra. Prometheus alcança a API via `host.docker.internal`.

## 2.4 Contrato

**Entrada:** `provider`, `model`, `messages[{role, content}]`, `temperature` (0.7), `stream` (false).

**Saída:** `content`, tokens, `provider`, `model`.

Header obrigatório: `x-api-key`. Qualquer string vale: não há cadastro de times.

## 2.5 Provedores e observabilidade

| Provider | Estado |
|---|---|
| `gemini` | Funcional |
| `anthropic` | Implementado; `ANTHROPIC_API_KEY` **não** está em `config.py` |
| `mock` | Fallback local |
| `groq` / `openai` | Arquivos vazios; Groq ainda assim é instanciado |

`gateway_service.py` usa `GroqProvider` e `AnthropicProvider` **sem import**. Isso impede o serviço de subir até corrigir.

Logs: `request_logs` com provedor pedido vs servido, tokens, latência, status, `cost`. Hoje `api_key` é hardcoded `"time-backend-teste"` e `cost` é sempre `0.0`.

OpenLIT + Prometheus instrumentator em `/metrics`. Grafana sobe, mas datasource/dashboard são manuais.

## 2.6 Problemas atuais (o que a Fase 2 corrige)

- Imports quebrados; Groq vazio no dicionário de provedores.
- Settings incompleto (Anthropic e demais chaves).
- `x-api-key` não é persistido no log.
- Sem tabela de API keys, orçamento ou hot-reload de política.
- Fallback só no modo não-stream; mock não é LLM real.
- Sem `/v1/embeddings` (o agente precisará disso na junção).
- Rate limit não estorna tokens se a chamada falhar.
- API fora do compose.

---

# 3. Plano de correção e desenvolvimento

Ordem fixa: **suporte primeiro** (RAG já dentro), **gateway depois**. Não juntar os dois até cada um estar estável sozinho.

Critério de “fase pronta”: o serviço sobe do zero (compose + deps + `.env`), as rotas principais funcionam, e os bugs conhecidos daquela fase não travam o próximo passo.

---

## Fase 1 — Support Agent (começar aqui)

Objetivo: o agente de suporte ser um produto usável, com RAG interno confiável, sem depender do gateway ainda.

### 1.A Correção (higiene e bugs)

1. **Dependências reais**  
   Completar `requirements.txt`: FastAPI, uvicorn, pydantic, PyMuPDF, langchain-text-splitters, google-genai, qdrant-client, SQLAlchemy, psycopg2-binary (ou psycopg), python-dotenv, python-multipart.

2. **Config centralizada**  
   Parar de hardcodar URL do Postgres e do Qdrant. `.env` com `GOOGLE_API_KEY`, `DATABASE_URL`, `QDRANT_URL`. Não versionar `.env`; `.gitignore` para `uploads/`, `postgres_data/`, `qdrant_storage/`.

3. **Startup**  
   Chamar `inicializar_banco()` no lifespan do FastAPI. Health check que teste Postgres **e** Qdrant (`GET /health`).

4. **Contrato do chat**  
   Trocar query string por JSON:

   ```json
   POST /chat/{session_id}
   { "message": "Como reinicio o serviço X?" }
   ```

5. **Async**  
   `classificar_intencao` e `gerar_resposta_agente` devem ser `async` e usar `client.aio` (como o gateway já faz no Gemini), para não bloquear o event loop.

6. **Embedding da query**  
   Índice: `RETRIEVAL_DOCUMENT`. Pergunta: `RETRIEVAL_QUERY`.

7. **Usar `UserSession`**  
   Criar/atualizar a sessão no primeiro chat. Permitir `user_name` no body. O prompt do gerador pode citar o nome se existir.

8. **Isolar o precursor**  
   Tratar `semantic_rag/` como arquivo histórico ou playground. Uma coleção Qdrant só para o agente (`kb_suporte`). Não compartilhar `"textos"` com experimentos antigos (`livros_agostinho`).

### 1.B Desenvolvimento (RAG + agente melhores)

Ordem sugerida, ainda **sem** gateway:

1. **Retrieve de verdade, não só top-3 cego**  
   Devolver `score`, `arquivo`, `chunk_id`. Filtrar por limiar. Se ninguém passar, o gerador recebe contexto vazio e deve dizer que não tem a informação técnica.

2. **Citações na resposta**  
   Incluir fontes no JSON (`fontes: [{arquivo, chunk_id}]`) e instruir o modelo a mencionar o manual.

3. **Melhor ingestão**  
   Validar PDF (tipo, tamanho). Guardar página no payload (PyMuPDF tem `page_num`). Opcional: recusar PDF sem texto (scan) com erro claro — OCR fica para a escala (BASWE 14).

4. **`POST /retrieve` interno**  
   Separar “buscar trechos” de “gerar resposta”. Facilita teste do RAG e a junção futura. `/upload` e `/retrieve` = módulo de conhecimento; `/chat` = orquestração.

5. **Janela de memória previsível**  
   Além do corte por caracteres: persistir um resumo da sessão a cada N turnos em `sessions` (campo novo `summary`). Evita perder o início da conversa.

6. **Testes mínimos**  
   - Upload de um PDF pequeno → N chunks no Qdrant.  
   - Pergunta técnica → intenção `BUSCA` + trechos.  
   - Saudação → `CHAT` e **zero** chamada ao Qdrant.  
   - Follow-up na mesma `session_id` usa histórico.

7. **Streaming do chat (opcional nesta fase)**  
   Só se o gerador já for async. SSE simples. O gateway já sabe stream; na junção o agente só repassa.

**Pronto para Fase 2 quando:** `docker compose up`, API sobe, upload + chat JSON funcionam, retrieve tem score/citação, deps e config não estão mais quebrados.

---

## Fase 2 — LLM Gateway

Objetivo: o gateway **subir e cumprir** o desenho que o código já promete (Projeto 11 do BASWE), para depois o agente poder apontar para ele.

### 2.A Correção (fazer funcionar)

1. **Imports e dicionário de provedores**  
   Importar `AnthropicProvider`. Não instanciar Groq/OpenAI enquanto os arquivos estiverem vazios. Mock continua como último recurso.

2. **`config.py` completo**  
   `GEMINI_API_KEY`, `ANTHROPIC_API_KEY` (optional), `DATABASE_URL`, `REDIS_URL`. Falha explícita se o provedor pedido não tiver chave.

3. **Logar a API key de verdade**  
   Passar `x-api-key` do `main.py` para o `GatewayService`. Acabar com `"time-backend-teste"`.

4. **Health**  
   `/health` checar Postgres **e** Redis, não só `SELECT 1`.

5. **Compose da API**  
   Serviço `gateway` no `docker-compose.yml` na porta 8000, para o Prometheus não depender de `host.docker.internal`.

### 2.B Desenvolvimento (ficar utilizável por um cliente real)

1. **Provedores**  
   Implementar Groq **ou** OpenAI (um já basta). Fallback real: Gemini → segundo vendor → mock. A mesma cadeia no **stream**.

2. **`POST /v1/embeddings`**  
   Mesmo contrato unificado (texto → vetor). O agente vai precisar na junção; sem isso ele continua falando com o Google direto só para embeddar.

3. **Cadastro simples de keys**  
   Tabela `api_keys`: `key`, `team`, `active`, `max_tokens` (opcional). 401 se a key não existir. O rate limiter já é por key — falta a identidade.

4. **Custo**  
   Tabela de preços por modelo (input/output). Preencher `RequestLog.cost`. Grafana: custo por `api_key` / provedor.

5. **Estorno no rate limit**  
   Se a chamada falhar com 5xx, devolver os tokens estimados ao balde.

6. **Dashboard mínimo**  
   Datasource Prometheus no Grafana (provisionado no compose) + painel: RPS, latência, 429, % fallback, tokens, custo.

**Pronto para junção quando:** `POST /v1/completions` e `/v1/embeddings` funcionam com key válida, fallback não quebra o boot, logs têm key real, métricas visíveis.

---

# 4. Junção e escala — depois das Fases 1 e 2

Só depois do suporte e do gateway estarem estáveis. Referência: guia **BASWE | 15 AI Engineering Projects** (`BASWE__15_AI_Engineering_Projects_Guide.docx.pdf` neste folder).

O guia pede dois ou três projetos **profundos**, não quinze rasos. A base atual já é essa dupla:

| BASWE | No código hoje | Papel na plataforma |
|---|---|---|
| **6 — RAG com hybrid search e citações** | Dentro do `support_agent` (denso + top-3, sem BM25 nem citação forte) | Conhecimento do suporte |
| **11 — Gateway (rate limit, fallback, observability)** | `llm_gateway` (Gemini + mock; Groq/OpenAI vazios; custo 0) | Infra compartilhada |
| **15 — Agente com tools, memória e human-in-the-loop** | `support_agent` (um agente, memória curta, sem tools/HITL) | Produto |

A junção une 6+11+15. A escala é **absorver outros projetos do guia como módulos** em cima desses dois serviços, não como pastas novas isoladas.

## 4.1 Junção (Support Agent passa a usar o Gateway)

Regra: **o agente não fala mais com vendor**. Classificação, embeddings e resposta final vão para `llm_gateway` com `x-api-key: support-agent`.

```
Usuário → support_agent
              ├── Postgres (sessão / memória)
              ├── Qdrant (retrieve)
              └── llm_gateway
                    ├── /v1/embeddings
                    ├── /v1/completions  (roteador: modelo barato)
                    └── /v1/completions  (resposta: modelo padrão / fallback)
```

Passos concretos:

1. Cliente HTTP no agente (`GATEWAY_URL` + `GATEWAY_API_KEY`).
2. Trocar `gerar_embeddings`, `classificar_intencao` e `gerar_resposta_agente` por chamadas ao gateway.
3. Propagar `session_id` no log do gateway (campo extra ou metadata) para correlacionar chat ↔ tokens ↔ custo.
4. Streaming: agente faz proxy do SSE do gateway.
5. Grafana passa a mostrar o **custo do canal de suporte**, não um dump genérico.

O RAG **continua no agente** (Qdrant, upload, retrieve). O gateway não precisa conhecer PDF.

## 4.2 Como o guia BASWE vira escala (não projetos soltos)

Cada item abaixo é uma **funcionalidade nova** plugada no suporte, no gateway, ou nos dois. Prioridade: o que fortalece a dupla que já existe.

### No Support Agent (produto)

| Ordem | BASWE | O que acrescenta no agente |
|---|---|---|
| 1 | **6 (completar)** | Hybrid search (vetor + BM25), rerank, citações verificáveis, chunking melhor. O guia insiste nisso para não ficar “toy RAG de um PDF”. |
| 2 | **15 (completar)** | Tools (`abrir_ticket`, `buscar_pedido`), supervisor só quando precisar, **human-in-the-loop** se score RAG baixo ou o usuário pedir humano. Memória longa (resumo + Postgres; vetor da sessão se fizer sentido). |
| 3 | **14** | Ingestão multimodal: PDF scan, imagem, OCR, extração estruturada, fila, revisão humana do que o RAG indexou mal. Substitui o `processar_pdf` só-texto. |
| 4 | **8** | Tool text-to-SQL com guardrails no Postgres do próprio produto (pedidos, tickets) — não misturar com a memória do chat sem permissão. |
| 5 | **5** | Após gerar a resposta, um passo de arbitragem (críticos de acurácia/completude) antes de enviar ao usuário, nos casos de alta gravidade. |

### No LLM Gateway (infra)

| Ordem | BASWE | O que acrescenta no gateway |
|---|---|---|
| 1 | **11 (completar)** | Orçamento por time, YAML/hot reload de política, circuit breaker, Ollama/local como fallback barato. |
| 2 | **2** | Cost autopilot: classificar complexidade e rotear para o modelo mais barato que ainda passa na qualidade. O roteador `BUSCA`/`CHAT` do agente já é um sinal de complexidade. |
| 3 | **7** | Cache semântico (Redis + embedding): perguntas parecidas no suporte não pagam de novo. Métricas de hit rate no Grafana que já existe. |
| 4 | **9** | Prompts versionados (hoje estão soltos em f-strings no `ai_service.py`). A/B no gerador e no roteador, tráfego pelo gateway. |
| 5 | **12** | Feature flags de IA: ligar hybrid search, HITL ou um prompt novo para 10% das sessões, com rollback se qualidade cair. |

### Cruzados (qualidade operacional)

Estes usam **logs do gateway + sessões do agente** e são o que o guia chama de “o que acontece depois do deploy”:

| BASWE | Uso na plataforma junta |
|---|---|
| **1 — Regression detection** | Golden set de chats/perguntas de suporte. CI quando o prompt YAML ou o modelo padrão muda. O guia pede dataset **humano**, não gerado por LLM. |
| **3 — Failure forensics** | Trace por passo: intenção → embed → retrieve (scores) → geração. Quando a resposta é ruim, saber **qual passo** quebrou. OpenLIT no gateway já é o germe disso. |
| **13 — Eval a partir de logs** | `request_logs` + `messages` viram dataset de eval contínuo (casos de borda, fallback, “não sei”). |
| **4 — Docs que se curam** | Opcional e separado: Action no repo desta plataforma, não no produto de suporte. Só depois das fases A–C. |
| **10 — Fine-tune LoRA** | Último recurso: modelo de domínio (tom de suporte / classificação de intenção) servido atrás do gateway. Só com eval (projeto 1) no ar. |

## 4.3 Ordem de escala recomendada (depois da junção)

1. Completar RAG do agente no padrão BASWE 6 (hybrid + citação).  
2. Completar gateway no padrão BASWE 11 (orçamento + fallback real) e ligar o agente nele.  
3. Cache semântico (7) + custo/roteamento (2) — ROI imediato no Grafana.  
4. Tools + HITL (15).  
5. Eval/regressão (1 + 13) usando os logs que o gateway já grava.  
6. Flags (12) e prompts versionados (9) para mudar o agente sem deploy cego.  
7. OCR/multimodal (14) e text-to-SQL (8) como **tools**, não como apps novos.  
8. Forensics (3) e arbitragem (5) quando o pipeline tiver vários passos de verdade.  
9. Fine-tune (10) e self-healing docs (4) só se ainda fizer sentido para o portfólio/produto.

## 4.4 Princípio

Não misturar tudo num `main.py`. Manter dois problemas:

- **Support Agent** conhece sessão, PDF e Qdrant. Não conhece vendor.
- **LLM Gateway** conhece provedores, cota e custo. Não conhece PDF nem ticket.

O guia BASWE vira **backlog de capacidades** em cima dessa base — a mesma filosofia do PDF: dois projetos profundos (agente+RAG e gateway) batem quinze tutoriais rasos. O restante entra como evolução da plataforma, não como terceiro, quarto e quinto repositórios paralelos.
