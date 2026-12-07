# Runbook da demonstracao

Procedimento operacional para preparar, verificar, apresentar e encerrar a demonstracao do
Conform.IA (BNDES) em um computador Windows. O roteiro dos atos esta em
[docs/planning/demo-script.md](../planning/demo-script.md). O isolamento da stack esta em
[demo-isolation.md](demo-isolation.md).

## 1. Pre-requisitos

- Docker Desktop ativo (daemon em execucao).
- `uv` instalado. Sem `uv`, os scripts usam `python` ou `python3` 3.11 ou superior.
- PowerShell 7 (`pwsh`) ou Git Bash/WSL. Make nao e necessario.

## 2. Comandos

Os dois scripts executam as mesmas tarefas. Use o que estiver disponivel:

| Tarefa | PowerShell | Git Bash / WSL |
| --- | --- | --- |
| Gerar/atualizar `.env` e analistas da demo | `pwsh -NoProfile -File scripts/demo.ps1 -Task prepare` | `bash scripts/demo.sh prepare` |
| Regerar PDFs com datas relativas | `... -Task samples` | `bash scripts/demo.sh samples` |
| Preparar e subir a stack | `... -Task up` | `bash scripts/demo.sh up` |
| Preflight (codigos 0, 1, 2) | `... -Task check` | `bash scripts/demo.sh check` |
| Teste de fumaca | `... -Task smoke` | `bash scripts/demo.sh smoke` |
| Logs da stack | `... -Task logs` | `bash scripts/demo.sh logs` |
| Conteineres da stack | `... -Task ps` | `bash scripts/demo.sh ps` |
| Encerrar (preserva volumes) | `... -Task down` | `bash scripts/demo.sh down` |

Todas as tarefas operam somente o projeto Compose `conformia-demo`. A tarefa `down` nunca usa
`-v`, entao os dados da demo permanecem nos volumes `conformia_demo_*`.

## 3. Preparacao (antes de cada apresentacao)

1. `prepare`: cria o `.env` a partir de `.env.example` com segredos aleatorios, quando ele nao
   existe. Com `.env` existente, acrescenta apenas as chaves ausentes e garante os analistas
   `demo.analista1` e `demo.analista2`. Sem `--force`, nenhum valor existente e sobrescrito.
   Nenhum valor e impresso.
2. As chaves em texto dos analistas ficam em `%LOCALAPPDATA%\conformia-demo\keys`
   (Windows) ou `~/.config/conformia-demo/keys` (demais sistemas), com permissao restrita.
   Esse diretorio fica fora do repositorio. Para trocar o caminho, defina
   `CONFORMIA_DEMO_KEYS_DIR`. Para reemitir as chaves, rode
   `uv run --frozen python scripts/demo_env.py --rotate-analysts`.
3. `samples`: regenera apenas os dois PDFs com validade futura, com datas relativas ao dia
   da geracao:
   - `docs/samples/cnd_federal_valida.pdf`: emitida hoje, valida por 180 dias.
   - `docs/samples/licenca_ambiental_hibrida.pdf`: emitida hoje, valida por 365 dias. Tem as
     pre-condicoes de RULE-BNDES-005 (HYBRID), entao o Maker-Checker e acionado.

   O comando usa `--relative-only`, que regrava somente os dois PDFs com datas relativas. Sem
   essa opcao, o gerador tambem regrava os demais PDFs fixos de `docs/samples`.

4. `up`: executa `prepare`, constroi as imagens e sobe a stack com `--wait`. O servico
   `migrate` roda antes do backend e aplica as migracoes pendentes.

## 4. Verificacao (preflight)

`check` executa `scripts/demo_preflight.py` e grava um relatorio Markdown em
`reports/demo-readiness/evidence/preflight-<UTC>.md`. A pasta e ignorada pelo git.

| Codigo | Significado |
| --- | --- |
| 0 | Tudo OK. Prontidao geral `OPERATIONAL`. |
| 1 | Bloqueado. Docker parado, `.env` incompleto, porta ocupada por outro projeto, ou prontidao `UNAVAILABLE` ou `NOT_CONFIGURED`. |
| 2 | Degradado. Prontidao `DEGRADED` ou `NOT_VERIFIED`. |

A prontidao vem de `GET /api/v1/readiness`. A rota exige a mesma autorizacao de leitura das
demais rotas protegidas (perfis ANALISTA, AUDITOR ou ADMIN, ou a chave de servico). O preflight
usa a chave de servico do `.env`, sem exibi-la. Os componentes sao:

| Componente | Verifica | Estados comuns |
| --- | --- | --- |
| `database` | revisao de `alembic_version` igual ao head do repositorio | `UNAVAILABLE` quando faltam migracoes |
| `redis` | ping | `UNAVAILABLE` |
| `minio` | ping no armazenamento de objetos | `UNAVAILABLE` |
| `worker` | `celery inspect stats` com 2 s de prazo | `UNAVAILABLE` quando nenhum worker responde |
| `beat` | contador de execucoes de `portfolio.revalidate` | `NOT_VERIFIED` na primeira leitura; o preflight espera 65 s e consulta de novo |
| `ocr` | `tesseract --list-langs` contem `por` | `NOT_CONFIGURED` quando o tesseract ou o idioma `por` estao ausentes |
| `llm` | so com `?probe_llm=true` (cache de 60 s) | `NOT_VERIFIED` por padrao; `NOT_CONFIGURED` sem chave do provedor |
| `analysts` | pelo menos 2 analistas ANALISTA distintos em `API_USERS` | `NOT_CONFIGURED` |

O componente `llm` nao chama o provedor por padrao. Use `?probe_llm=true` apenas quando a
cota estiver disponivel, pois cada consulta gasta uma chamada real.

Regras do probe LLM:

- exige chave pessoal de **ADMIN**: sem autenticacao ou com chave de servico responde 401;
  ANALISTA ou AUDITOR responde 403;
- faz uma unica tentativa, sem retry, com prazo total de `min(LLM_TIMEOUT_SECONDS, 30)` s e
  `max_tokens` minimo, usando um prompt sintetico, sem documento real;
- cooldown de 60 s por processo: consultas dentro dele devolvem o resultado anterior com
  `probe_cached=true` e `probe_age_s`, sem tocar no provedor;
- falhas viram codigos fixos (`LLM_TIMEOUT`, `LLM_RATE_LIMITED`, `LLM_HTTP_ERROR`,
  `LLM_UNAVAILABLE`, `LLM_RESPONSE_INVALID`, `LLM_NOT_CONFIGURED`); a resposta nunca mostra
  texto de excecao nem mensagem do provedor;
- nenhum healthcheck, job ou script chama `probe_llm` por padrao.

Mapeamento do estado geral para o preflight: `OPERATIONAL` gera PASS (codigo 0); `DEGRADED`
ou `NOT_VERIFIED` gera DEGRADED (codigo 2); `UNAVAILABLE`, `NOT_CONFIGURED` ou qualquer outro
valor gera BLOCKED (codigo 1).

### Se o preflight retornar 1 por `database`

`UNAVAILABLE` com o motivo "esquema fora da revisao esperada" indica que o banco da demo nao
esta na revisao do repositorio. Aplique as migracoes com:

```bash
docker compose --env-file .env -p conformia-demo -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml run --rm migrate
```

Depois consulte `check` de novo. Esse comando altera o banco da demo, entao confirme antes
que a migracao pendente esta aprovada.

## 5. Teste de fumaca e atos da demonstracao

- `smoke` executa `backend/scripts/smoke_test.py` dentro do container backend. O script gera o
  proprio PDF de teste e envia pela API. Ele grava registros no banco da demo.
- Atos previstos em `docs/planning/demo-script.md`, com o resultado esperado:

| Arquivo | Resultado esperado |
| --- | --- |
| `cnd_federal_ficticia_apresentacao.pdf` | CND valida, `COMPLIANT` |
| `cnd_federal_valida.pdf` | CND valida com datas relativas, `COMPLIANT` |
| `cnd_federal_vencida.pdf` | `NON_COMPLIANT` |
| `cnd_federal_sem_validade.pdf` | `MANUAL_REVIEW_REQUIRED`, depois revisao em 4 olhos |
| `licenca_ambiental_hibrida.pdf` | RULE-BNDES-005 aciona o Maker-Checker |
| `licenca_ambiental_revisao_manual.pdf` | `MANUAL_REVIEW_REQUIRED` ou `COMPLIANT`, conforme o Checker (ver nota) |
| `cnd_federal_digitalizada_ocr.pdf` | extracao por OCR (`method=ocr`, idioma `por`) |

Nota sobre `licenca_ambiental_revisao_manual.pdf`: a regra semantica depende do modelo. Nos
ensaios medidos, o mesmo documento ficou `MANUAL_REVIEW_REQUIRED` no ensaio 1 (HTTP 429 do
provedor, fail-closed) e `COMPLIANT` no ensaio 2 (citacao literal ancorada e aprovada pelo
Checker). Ambos os desfechos respeitam as garantias do sistema. O roteiro nao force o
resultado: o apresentador deve dizer o que o ensaio mostrou naquele dia.

A revisao em 4 olhos usa os analistas `demo.analista1` e `demo.analista2`. O autor nao pode
confirmar a propria proposta (403).

## 6. Encerramento

`down` encerra os conteineres da demo e preserva os volumes. Para recomecar do zero, a
decisao de apagar dados cabe ao dono da demonstracao, e deve ser feita manualmente, sem
tarefas automaticas.

## 7. Seguranca

- O `.env` e ignorado pelo git. Nao commite, nao copie para relatorios e nao cole em chats.
- As chaves dos analistas ficam fora do repositorio. Entregue-as por canal seguro.
- Os relatorios em `reports/` contem apenas estados e motivos fixos. Nenhum valor do `.env`.

## 8. Testes automatizados dos scripts

```bash
uv run --frozen pytest backend/tests/test_demo_scripts.py backend/tests/test_demo_samples_generator.py backend/tests/test_readiness.py -q
```

Os testes de migracoes em PostgreSQL exigem um banco descartavel em
`MIGRATION_TEST_DATABASE_URL`. Sem essa variavel, esses testes sao ignorados. O teste de OCR
com Tesseract roda no container backend com `docker compose ... exec -T backend python scripts/validate_ocr_container.py`.
