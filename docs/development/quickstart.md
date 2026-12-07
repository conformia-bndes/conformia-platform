# Guia de Início Rápido (Quickstart)

Este guia orienta a inicialização e a execução do ambiente local de desenvolvimento da plataforma Conform.IA BNDES, do clone do repositório ao teste de fumaça.

---

## 1. Pré-requisitos do Sistema

Certifique-se de possuir instalado em sua estação de trabalho:

- **Docker Engine** >= 24.0 e **Docker Compose Plugin** >= 2.20 (necessário para `up --wait`)
- **Make** e **Bash** (no Windows, use WSL2 ou Git Bash)
- **Astral `uv`** >= 0.5.0 (gerenciador de dependências e workspace Python ultrarrápido) ou Python 3.11+, apenas para desenvolvimento fora do Docker
- **Node.js** >= 22.0 e **npm** >= 10.0, apenas para desenvolvimento na camada frontend

---

## 2. Inicialização Rápida em 3 Passos

### Passo 1: Preparação do Ambiente

Gere o arquivo `.env` com segredos aleatórios (nenhuma credencial é versionada; o `.env` está no `.gitignore`):

```bash
make env
```

O comando copia `.env.example` para `.env` trocando cada `CHANGE_ME` por um valor aleatório. As senhas ficam no seu `.env` (por exemplo, o login do console MinIO é `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`). `make up` executa `make env` antes, portanto este passo pode ser omitido.

Se o `.env` já existir, o script compara suas variáveis com o `.env.example` antes de subir os contêineres. Caso faltem variáveis novas no seu `.env`, a execução falha informando quais chaves estão ausentes; para acrescentar apenas as chaves novas sem apagar seus segredos atuais, execute:

```bash
bash scripts/setup-env.sh --sync
```

### Passo 2: Subir a Infraestrutura Conteinerizada

Inicialize PostgreSQL, Redis, MinIO, API, Celery Worker, Celery Beat e frontend. Aguarde
todos os serviços ficarem saudáveis:

```bash
make up
```

### Passo 3: Teste de Fumaça

O teste usa um PDF sintético e grava um documento, um laudo e uma revisão Maker-Checker. Execute-o somente em uma stack de teste.

```bash
make smoke
```

Sem Make, gere o ambiente com `bash scripts/setup-env.sh`. Em seguida, chame `python3 backend/scripts/smoke_test.py --setup-env` com o caminho do arquivo de ambiente como último argumento. Isso prepara os dois analistas do teste antes de iniciar o Compose.

```bash
docker compose --env-file .env -p conformia-demo -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml up --build -d --wait
docker compose --env-file .env -p conformia-demo -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml exec -T backend python scripts/smoke_test.py
```

!!! note "O `--env-file .env` é obrigatório"
    O Compose resolve o `.env` relativo à pasta `infra/`, não à raiz do repositório.

---

## 3. Pontos de Acesso

Após a inicialização, os serviços ficam disponíveis nas portas locais abaixo. As credenciais não são fixas: ficam no `.env` gerado por `make env`.

| Serviço                        | URL / Ponto de Acesso                                                       | Observação                                         |
| :----------------------------- | :-------------------------------------------------------------------------- | :------------------------------------------------- |
| **Frontend SPA**               | [http://localhost:5173](http://localhost:5173)                              | Painel do analista                                 |
| **Backend API (Swagger Docs)** | [http://localhost:8000/docs](http://localhost:8000/docs)                    | OpenAPI interativo                                 |
| **Healthcheck da API**         | [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health) | JSON com o estado de PostgreSQL, Redis e MinIO     |
| **MinIO Console**              | [http://localhost:9001](http://localhost:9001)                              | Credenciais em `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` no `.env` |
| **PostgreSQL 16**              | `localhost:5432`                                                            | Banco relacional (porta ajustável por `POSTGRES_PORT`) |
| **Redis 7**                    | `localhost:6380`                                                            | Broker Celery e cache (porta no host)              |
| **Documentação (MkDocs)**      | [http://127.0.0.1:8001](http://127.0.0.1:8001)                              | Servida localmente por `make docs`                 |

!!! note "Sobre a imagem do MinIO"
    O repositório oficial `minio/minio` foi arquivado e as imagens deixaram de ser publicadas no Docker Hub. O compose usa o fork mantido `pgsty/minio` (variável `MINIO_IMAGE`). Fixe uma tag/digest na variável após validar no seu ambiente.

---

## 4. Teste de Fumaça em Detalhe

`make smoke` roda `backend/scripts/smoke_test.py` dentro do container `backend` (somente
biblioteca padrão do Python, sem fixtures: o PDF é gerado pelo próprio script) e valida:

1. `GET /api/v1/health` retorna `healthy` (PostgreSQL, Redis e MinIO respondendo);
2. `POST /api/v1/documents/upload` retorna `201` com um `task_id` (tarefa despachada à fila);
3. `GET /api/v1/documents/tasks/{task_id}` evolui para `SUCCESS` (só ocorre se o **worker**
   consumiu a fila);
4. `GET /api/v1/documents/{id}` retorna `status: COMPLETED`;
5. `GET /api/v1/compliance/results/{id}` retorna um laudo `COMPLIANT` para o PDF sintético;
6. A API bloqueia com HTTP `403` a confirmação pelo autor. Um segundo analista confirma a proposta e a revisão chega a `FINAL`.

Saída esperada (resumida):

```text
[smoke] 1/6 health OK: {'database': 'healthy', 'redis': 'healthy', 'minio': 'healthy'}
[smoke] 2/6 upload OK: document_id=... task_id=...
[smoke]      estado da tarefa: STARTED
[smoke]      estado da tarefa: SUCCESS
[smoke] 4/6 documento COMPLETED (paginas: 1)
[smoke] 5/6 laudo de conformidade OK: overall_status=COMPLIANT (...)
[smoke] 6/6 revisao humana OK: state=FINAL decision=APPROVE (...)
[smoke] OK - ambiente sobe, processa pela fila, gera laudo e conclui revisao Maker-Checker.
```

O código de saída é `0` em caso de sucesso e `1` em qualquer falha (inclusive worker parado
ou Redis fora do ar). Para conferir o upload e o processamento no ambiente local padrão com `curl`:

```bash
curl -s -F "file=@documento.pdf" http://localhost:8000/api/v1/documents/upload   # -> id e task_id
curl -s http://localhost:8000/api/v1/documents/tasks/<task_id>                   # -> state
curl -s http://localhost:8000/api/v1/documents/<id>                              # -> status
```

Estados da tarefa: `PENDING` (na fila), `STARTED`, `RETRY`, `SUCCESS`, `FAILURE`. O Celery não
distingue um `task_id` inexistente de uma tarefa ainda na fila (ambos `PENDING`).

---

## 5. Comandos Essenciais do Dia a Dia

```bash
# Executar todos os testes automatizados (backend + frontend)
make test

# Executar o benchmark contínuo de Harness Evals
make eval

# Executar linters (Black, Flake8 e ESLint)
make lint

# Formatar o código-fonte Python
make format

# Visualizar logs consolidados em tempo real
make logs

# Validar o ambiente (upload -> fila -> worker)
make smoke

# Encerrar todos os contêineres da stack
make down

# Remove contêineres e redes da stack. Os volumes são preservados de propósito.
make clean

# Zerar os dados da demo é um passo manual e destrutivo. Só apaga volumes do projeto
# conformia-demo (conformia_demo_*). Confirme a lista antes de executar:
#   docker volume ls --filter label=com.docker.compose.project=conformia-demo
# docker compose --env-file .env -p conformia-demo -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml down -v
```

### Dependências locais (opcional)

Para trabalhar fora do Docker:

```bash
make setup   # gera .env + uv sync + npm install
uv run pytest backend/tests/ -v
uv run python evals/eval_pipeline.py
```

---

## 5.1 Configuração de Provedor LLM (Regras Híbridas / Maker-Checker)

Por padrão, a plataforma opera em modo **fail-closed**: sem chave `OPENAI_API_KEY` configurada no
`.env`, todas as regras determinísticas (`CND_FEDERAL`, `CRF_FGTS`, `CNDT_TRABALHISTA`) continuam
sendo avaliadas normalmente, e as regras híbridas (`RULE-BNDES-004`, `RULE-BNDES-005` e
`RULE-BNDES-006`) degradam de forma segura para `MANUAL_REVIEW_REQUIRED` (`LLM_UNAVAILABLE`).

O cliente (`backend/app/ai/llm_client.py`) usa o protocolo OpenAI Chat Completions e pode ser
direcionado por variáveis de ambiente no `.env`:

| Variável | Padrão | Uso |
| :--- | :--- | :--- |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Endpoint base compatível com OpenAI (`/chat/completions`). |
| `LLM_MODEL` | `gpt-4o-mini` | Identificador do modelo no provedor configurado. |
| `OPENAI_API_KEY` | *(vazio)* | Chave Bearer do provedor (nunca versionar no Git). |
| `LLM_TIMEOUT_SECONDS` | `30` (ou `60` no `.env` de demo) | Tempo máximo por requisição ao provedor. |
| `LLM_MAX_RETRIES` | `2` | Retentativas automáticas em `429` e erros `5xx`. |

**Opções por ambiente (Issue #129):**

- **Demonstração (apenas documentos sintéticos/fictícios):** OpenRouter com modelo gratuito avaliado
  (`LLM_BASE_URL=https://openrouter.ai/api/v1` e `LLM_MODEL=particle-ai/particle-1:free`). Como
  modelos gratuitos possuem limite diário (`429`) e possível retenção de dados pelo provedor,
  **nunca envie documentos reais com PII** nesse modo e rotacione a chave antes da apresentação.
- **Desenvolvimento offline / local:** servidor compatível com OpenAI via Ollama
  (`LLM_BASE_URL=http://host.docker.internal:11434/v1` dentro do Compose ou
  `http://localhost:11434/v1` no host).
- **Produção / documentos reais (LGPD e RNF05):** exige endpoint corporativo dedicado ou hospedagem
  soberana sem retenção de dados por terceiros (fora do escopo do plano gratuito).

---

## 6. Problemas Comuns

| Sintoma                                              | Causa e solução                                                                                                                       |
| :--------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------ |
| `ERRO: .env desatualizado. Variaveis ausentes...`    | Novas variáveis entraram no `.env.example`. Rode `bash scripts/setup-env.sh --sync` para acrescentar só as chaves novas sem apagar os segredos atuais. |
| `Segredos nao configurados: ... CHANGE_ME`           | `.env` copiado à mão. Rode `bash scripts/setup-env.sh --force`.                                                                       |
| `password authentication failed` no Postgres / MinIO | Confira as credenciais usadas ao inicializar os volumes. Para um ensaio novo, use volumes, rede e portas próprios. |
| `make up` expira esperando `backend` saudável        | Veja `docker compose --env-file .env -f infra/docker-compose.yml logs backend`; `/api/v1/health` mostra qual serviço está `degraded`. |
| `port is already allocated`                          | Ajuste `*_PORT` no `.env` (ex.: `POSTGRES_PORT=5433`).                                                                                |
| Upload retorna `503`                                 | Redis ou MinIO indisponível; confira `make ps` e `/api/v1/health`.                                                                    |
| Regra híbrida cai em `MANUAL_REVIEW_REQUIRED` (`429` / `LLM_UNAVAILABLE`) | Sem `OPENAI_API_KEY`, cota atingida no OpenRouter `:free` ou provedor indisponível; comportamento fail-closed esperado (prossiga com a revisão humana ou troque para provedor dedicado/local). |
