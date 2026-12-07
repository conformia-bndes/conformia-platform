# 05 — Runbook operacional da demo local

O runbook canonico e `docs/development/demo-runbook.md`. Este documento registra os passos
executados e validados nesta branch. Todos os comandos rodam a partir da raiz do repositorio
`conformia-demo-readiness`. Em PowerShell, use `pwsh -NoProfile -File`.

## 1. URLs

| Servico | URL |
|---|---|
| Frontend (painel do analista) | http://127.0.0.1:5173 |
| API | http://127.0.0.1:8000 |
| Health | http://127.0.0.1:8000/api/v1/health (publico; retorna `status` e `services`) |
| Prontidao | http://127.0.0.1:8000/api/v1/readiness (exige chave) |

A porta 8001 e reservada para a documentacao local (`make docs`, nao usada nesta demo).

## 2. Comandos de inicializacao

Projeto Compose `conformia-demo`, volumes `conformia_demo_*`. Nenhum comando desta lista usa `-v`.

```powershell
pwsh -NoProfile -File scripts/demo.ps1 -Task prepare
```

Gera o `.env` quando nao existe e garante os analistas `demo.analista1` e `demo.analista2`. Com
`.env` existente, nao sobrescreve valores.

```powershell
pwsh -NoProfile -File scripts/demo.ps1 -Task up
```

Executa `prepare`, constroi as imagens e sobe a stack com espera ate os servicos ficarem saudaveis.

```powershell
pwsh -NoProfile -File scripts/demo.ps1 -Task check
```

Preflight. Codigos de saida: 0 (ok), 1 (bloqueado por pre-requisito), 2 (falha).

```powershell
pwsh -NoProfile -File scripts/demo.ps1 -Task down
```

Encerra os conteineres e preserva os volumes.

Para reiniciar sem recriar volumes (usado no ensaio 3):

```powershell
docker compose --env-file .env -p conformia-demo -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml restart
docker compose --env-file .env -p conformia-demo -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml up -d --wait
```

## 3. Procedimento seguro de autenticacao

- Cada analista tem uma chave pessoal no formato `<user_id>:<segredo>`. O servidor guarda apenas o
  hash PBKDF2.
- As chaves ficam no armazenamento local gerado por `scripts/demo_env.py`, fora do repositorio. O
  caminho e exibido pelo proprio comando. Nunca cole a chave em chats, relatorios ou logs.
- Para entrar no painel, informe a chave no modal de identificacao. Ela fica somente em memoria
  da aba e e perdida no recarregamento.
- Para reemitir as chaves, use:

```powershell
uv run --frozen python scripts/demo_env.py --rotate-analysts
```

  Depois recrie a API para carregar o novo `API_USERS`:

```powershell
docker compose --env-file .env -p conformia-demo -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml up -d --no-deps --wait backend worker celery-beat
```

- A rotacao invalida as chaves antigas. Nao existe recuperacao: o banco guarda apenas o hash.

## 4. Ensaio completo

O driver le as chaves de variaveis de ambiente. Carregue-as a partir do armazenamento, sem imprimir:

```powershell
$env:CONFORMIA_REHEARSAL_KEY_ANALISTA1 = (Get-Content -Raw '<caminho exibido por demo_env.py>\demo.analista1.key').Trim()
$env:CONFORMIA_REHEARSAL_KEY_ANALISTA2 = (Get-Content -Raw '<caminho exibido por demo_env.py>\demo.analista2.key').Trim()
python scripts/demo_rehearsal.py --run-id rehearsal-N
Remove-Item Env:CONFORMIA_REHEARSAL_KEY_ANALISTA1, Env:CONFORMIA_REHEARSAL_KEY_ANALISTA2
```

Saidas: `reports/demo-readiness/evidence/rehearsal-N/summary.json` e `report.md`. Codigos de saida:
0 (todos PASS ou NOT RUN), 1 (BLOQUEADO), 2 (FAIL).

Antes do ensaio ou da apresentacao, rode a sonda real do LLM como ADMIN, com cooldown de 60 s:

```text
GET http://127.0.0.1:8000/api/v1/readiness?probe_llm=true
```

Use a chave de ADMIN, nunca a de analista. A sonda consome cota do provedor gratuito. Use uma
vez por dia, no maximo.

## 5. Limites conhecidos do runbook

- Provedor gratuito com HTTP 429: observado em 2 de 3 ensaios. O sistema cai em
  `MANUAL_REVIEW_REQUIRED` (fail-closed). Ver `07-go-no-go.md`.
- Os checks C07 e C08 do driver ficam NOT RUN quando nao ha `maker_output` verificado. Nao
  apresente isso como aprovacao.
- Tesseract nao existe no host. O OCR roda somente no container backend.
- Trivy e `nginx -t` nao foram executados localmente.
- O MinIO usa a credencial root na aplicacao (N-08). Procedimento de usuario dedicado nao executado.
- Sem `make` no Windows. Use `scripts/demo.ps1` ou os comandos Compose acima.
