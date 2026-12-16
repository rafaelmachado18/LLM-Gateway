# 2. Async Event-Driven AI Worker

> **Projeto de alto valor para Backend Engineering & Distributed Systems**
> Demonstra capacidade de construir infraestrutura robusta, escalável, observável e resiliente para tarefas pesadas de IA.

---

## O problema que ele resolve

Imagine uma empresa que oferece uma plataforma para analisar documentos utilizando IA. Um usuário envia um PDF de 500 páginas e o sistema precisa:
1. Receber o documento e extrair o texto.
2. Dividir o conteúdo em partes (*chunking*).
3. Gerar embeddings e armazenar os vetores.
4. Indexar e disponibilizar para consultas.

Fazer tudo isso de forma síncrona dentro de uma requisição HTTP (`POST /documents`) causa timeouts, sobrecarga do servidor e desperdício de trabalho em caso de falha no meio do processo. **A solução é separar o recebimento da execução.**

---

## Como funciona (Arquitetura Orientada a Eventos)

A API valida, salva o documento, cria um Job e retorna imediatamente (`202 Accepted`):
```json
{ "jobId": "job_123", "status": "queued" }
```

```mermaid
flowchart LR
    FE["Frontend"] -->|"Upload & acompanha"| API["API Gateway / ASP.NET Core"]
    API -->|"Publica Job"| MB["Message Broker (RabbitMQ / Redis Streams)"]
    MB --> W1["Worker 1: Extração"]
    MB --> W2["Worker 2: Embeddings"]
    MB --> W3["Worker 3: Indexação"]
    W1 & W2 & W3 --> DB["PostgreSQL + S3/MinIO"]
    W1 & W2 & W3 -->|"Progresso em tempo real"| WS["SSE / SignalR"]
    WS --> FE
```

---

## Conceitos Fundamentais

### 1. Message Broker
- **RabbitMQ (Escolha inicial recomendada):** Excelente para filas de tarefas, roteamento, confirmação de mensagens e controle de consumidores.
- **Apache Kafka:** Ideal para alto volume de eventos, retenção e streams (mais complexo operacionalmente).
- **Redis Streams:** Ótima opção com *consumer groups* se você já utiliza Redis.

*Regra de ouro:* Domine um broker e saiba explicar os trade-offs dos outros, em vez de implementar os três ao mesmo tempo.

### 2. Workers & Confiabilidade
Processos independentes que consomem tarefas da fila, permitindo controle de concorrência e escala horizontal. Precisam implementar:
- **Retry + Exponential Backoff:** Tentar novamente em falhas temporárias aumentando o intervalo.
- **Dead Letter Queue (DLQ):** Isolar tarefas que falharam definitivamente.
- **Idempotency:** Impedir que mensagens duplicadas causem efeitos duplicados.
- **Acknowledgements, Rate Limiting & Backpressure:** Confirmar processamento, limitar chamadas às APIs de IA e evitar sobrecarga.

### 3. Streaming de Status (Progresso em Tempo Real)
O worker emite eventos de progresso (`extracting_text` 20% → `generating_embeddings` 60% → `completed` 100%) via **SSE (Server-Sent Events)** ou **SignalR** (ASP.NET Core) para atualizar a interface do usuário.

### 4. Persistência e Recuperação
Entidade `Job` (`Id`, `DocumentId`, `Status`, `CurrentStage`, `Progress`, `RetryCount`, `ErrorMessage`, timestamps) + tabela `JobEvents` para histórico de transições. Isso permite recuperar tarefas pendentes após quedas e reconstruir o estado na UI.

### 5. Orquestração de Workflows (Evolução)
Após dominar RabbitMQ, estudar **Temporal** para workflows duráveis de longa duração (`ExtractText` → `SplitIntoChunks` → `GenerateEmbeddings` → `SaveVectors`), garantindo recuperação automática de estado sem reiniciar etapas já concluídas.

---

## Como deixar esse projeto em nível profissional

1. **Resiliência (Chaos Testing):** Simular queda de worker durante processamento, desconexão do RabbitMQ, timeout de API de IA e mensagens duplicadas, demonstrando recuperação automática.
2. **Transactional Outbox:** Salvar o registro no PostgreSQL e o evento na mesma transação do banco; um processo separado publica no broker, evitando inconsistências se o broker estiver fora.
3. **Observabilidade:** Distributed tracing e métricas de filas (backlog, tempo de espera, taxa de falhas, consumo de tokens/custo) usando **OpenTelemetry** (com convenções GenAI), **Prometheus** e **Grafana**.
4. **Multi-tenancy:** Isolamento de dados, documentos, jobs, quotas e rate limiting por empresa/cliente.
5. **Performance & Benchmarking:** Testes de carga reais medindo *Throughput* (jobs/s), *Latência* (p50/p95/p99), comportamento de backlog e ganho de escala ao adicionar workers.

---

## Stack Sugerida
- **Backend & Workers:** C# / .NET 10, ASP.NET Core, .NET Worker Services, SignalR ou SSE.
- **Infraestrutura:** PostgreSQL, RabbitMQ, Redis, Docker, OpenTelemetry, GitHub Actions.

---

## Integração com o Projeto 1 (Ecossistema)
O **LLM Evaluation Suite** pode utilizar o **Async AI Worker** para executar avaliações pesadas em background, processar datasets grandes e acompanhar experimentos em tempo real, formando uma plataforma completa de infraestrutura e qualidade para IA.
