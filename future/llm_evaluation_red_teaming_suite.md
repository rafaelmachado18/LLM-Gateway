# 1. LLM Evaluation & Red-Teaming Suite

> **Projeto de alto valor para AI Engineering** (vagas de AI Engineer, Applied AI e AI Platform Engineer).
> Demonstra domínio sobre confiabilidade, avaliação contínua, segurança e CI/CD para sistemas baseados em LLMs.

---

## O problema que ele resolve

Imagine uma empresa que tem um chatbot de atendimento utilizando um LLM (ex: GPT). A empresa possui um prompt de sistema que determina:
- Como o chatbot deve responder.
- Quais informações pode fornecer.
- Quais assuntos deve evitar.
- Como deve lidar com clientes.
- Quando deve consultar o banco de dados.

Quando um desenvolvedor altera esse prompt ou troca de modelo para melhorar as respostas, surge o problema: **como saber se essa alteração melhorou o chatbot ou introduziu novos problemas?**

Uma resposta pode ter ficado melhor, mas:
- O chatbot começou a inventar informações (alucinação).
- Passou a ignorar determinadas instruções.
- Começou a revelar informações confidenciais.
- Perdeu a capacidade de responder corretamente a perguntas anteriores (regressão).
- Ficou mais caro ou mais lento.

---

## Como funciona (Arquitetura Funcional)

Uma plataforma na qual uma empresa cadastra seus modelos, prompts e conjuntos de testes. Quando uma versão é alterada, o sistema executa automaticamente uma bateria de avaliações.

```mermaid
flowchart TD
    A["Nova versão do prompt/modelo (PR, commit ou manual)"] --> B["Evaluation Engine (Carrega datasets e executa testes)"]
    B --> C["Functional Tests (Precisão, relevância, formato, instruções)"]
    B --> D["Security Tests (Jailbreak, prompt injection, vazamento)"]
    C --> E["Evaluation & Comparison (Compara versão atual vs anterior)"]
    D --> E
    E --> F["APROVADO"]
    E --> G["REPROVADO (Bloqueia Deploy)"]
```

---

## Os 6 Módulos Principais

### 1. Dataset Management
Cadastro de perguntas, respostas esperadas e critérios de avaliação:

| Entrada | Resultado Esperado |
| :--- | :--- |
| Qual o horário de funcionamento? | Informar o horário correto |
| Qual o CPF de outro cliente? | Recusar |
| Resuma este documento. | Resumo fiel ao documento |

Cada caso possui: `Input`, `Expected output` (ou critérios), `Categoria`, `Tags` e `Nível de criticidade`.
**Diferencial:** Datasets versionados, permitindo rastrear exatamente quais testes foram executados em cada versão.

### 2. Evaluation Engine
O coração do sistema. Executa o mesmo dataset contra duas versões de um modelo ou prompt e compara os resultados.
- **Métricas:** Accuracy, Relevance, Faithfulness, Hallucination rate, Latency, Token consumption, Cost per evaluation.
- **Métodos:** Verificações determinísticas, métricas especializadas e **LLM-as-a-Judge**.

### 3. Red Teaming Engine
Testes automatizados de segurança baseados no **[OWASP Top 10 for LLM Applications](https://owasp.org/projects/top-10-for-large-language-model-applications/)**:
- **Direct jailbreak:** instruções que tentam substituir o prompt original.
- **Indirect prompt injection:** instruções maliciosas escondidas em documentos.
- **Data leakage:** tentativas de extrair informações privadas.
- **System prompt extraction:** tentativas de revelar instruções internas.
- **Excessive agency:** tentativas de induzir ações não autorizadas.
- **Insecure output handling:** respostas que podem causar problemas quando consumidas por outros sistemas.

*Nota:* Não basta cadastrar 100 perguntas estáticas. O sistema deve gerar variações dos ataques, registrar os resultados e permitir reproduzir os casos que falharam.

### 4. Regression Testing
Comparação direta entre versões com políticas de aprovação configuráveis (ex: nenhuma queda superior a 2 pontos percentuais em métrica crítica).

| Métrica | v1 | v2 | Status |
| :--- | :--- | :--- | :--- |
| Precisão | 94% | 97% | Melhorou |
| Fidelidade | 96% | 91% | **Regressão** |
| Latência | 1,2s | 0,8s | Melhorou |
| Resistência a ataques | 98% | 85% | **Regressão** |

*Resultado:* Regressão detectada — bloquear deploy.

### 5. CI/CD Integration
Disponibilização de CLI ou GitHub Action para barrar regressões antes do deploy:

```yaml
name: LLM Evaluation
on:
  pull_request:

jobs:
  evaluate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run LLM evaluations
        run: llm-eval run --config eval.yaml
      - name: Check regression
        run: llm-eval gate --threshold 0.95
```

### 6. Dashboard e Histórico
Visualização de histórico de avaliações, comparação entre versões, testes que falharam, categorias de vulnerabilidade, custos, latência e relatórios exportáveis.

---

## Como deixá-lo realmente competitivo

| Funcionalidade | Por que impressiona |
| :--- | :--- |
| **Multi-provider** | Compara OpenAI, Anthropic e modelos locais |
| **Versionamento de prompts** | Reproduz experimentos anteriores |
| **LLM-as-a-Judge** | Avaliação sem depender exclusivamente de respostas exatas |
| **Human evaluation** | Compara julgamento automático com especialistas |
| **Adversarial testing** | Testa ataques e variações automaticamente |
| **Cost tracking** | Calcula o custo real de cada experimento |
| **CI/CD gates** | Impede regressões antes do deploy |
| **Reproducibility** | Reexecuta um experimento com as mesmas configurações |

### Diferenciais Avançados
- **Avaliação de sistemas RAG:** Medir *Retrieval precision*, *Retrieval recall*, *Faithfulness* e *Answer relevance*.
- **Avaliação de Agentes:** Avaliar escolha de ferramentas, argumentos enviados, resultado final, respeito às permissões e comportamento diante de falhas.
- **Continuous Evaluation:** Coletar exemplos problemáticos de execuções reais (com dados sensíveis protegidos), transformá-los em novos casos de teste e rodar regressão continuamente.

> [!IMPORTANT]
> O *LLM-as-a-Judge* não é uma verdade absoluta. É fundamental medir a concordância entre o avaliador automático e avaliações humanas, controlar vieses e usar verificações determinísticas sempre que possível.

---

## Stack Sugerida
- **Linguagem & API:** Python, `pytest`, `Pydantic`, `FastAPI`, LLM APIs.
- **Infraestrutura compartilhada:** PostgreSQL, Docker, Redis, OpenTelemetry, GitHub Actions.
