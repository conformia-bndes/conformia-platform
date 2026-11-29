# Checklist Go/No-Go - Entrega MVP e Release v1.0.0

Documento operacional da **Issue #64** (`M6 - Go/No-Go e entrega`) e de encerramento da **Issue #168**,
derivado dos critérios da seção 5 de [Plano de Entrega](DELIVERY_PLAN_2026_12_05.md) e consolidado
a partir do [Relatório de Validação](VALIDATION_REPORT.md).

> **Data da decisão consolidada:** `29/11/2026` (após code freeze em `26/11/2026` e RC1
> `v1.0.0-rc.1` em `78e65a5`). As datas históricas originais (`01/12` freeze, `04/12` decisão,
> `05/12` entrega) foram reorganizadas conforme a auditoria de `23/11/2026`; as bancas de
> apresentação seguem em `07` ou `09/12/2026`.
>
> **SHA técnico candidato avaliado (`dev`):** [`73176e405b437eadac34db069e73b87d11d460e8`](https://github.com/conformia-bndes/conformia-platform/commit/73176e405b437eadac34db069e73b87d11d460e8)
> (`CI` run [46227310581](https://github.com/conformia-bndes/conformia-platform/actions/runs/46227310581)
> e `CodeQL` run [46227310462](https://github.com/conformia-bndes/conformia-platform/actions/runs/46227310462) verdes;
> este PR altera apenas documentos de planejamento antes da promoção `dev -> main` e tag `v1.0.0`).

---

## 1. Matriz dos Critérios Obrigatórios de Go

| # | Critério (`DELIVERY_PLAN_2026_12_05.md` §5) | Estado em 29/11/2026 | Evidência verificada no SHA `73176e4` |
| :- | :--- | :--- | :--- |
| 1 | `pytest`, `black --check`, `flake8`, `npm run lint`, `npm test`, `npm run build` e `python evals/eval_pipeline.py` aprovados no commit candidato | **OK** | CI completo verde no run `46227310581` (`CI OK` + CodeQL `46227310462`). Localmente e no CI: `pytest` (`503` testes coletados, cobertura **93,17%** em `2182` statements; `test_migrations.py` `23 passed, 0 skipped` em PG 16), `black --check` (`94` arquivos), `flake8` (`0` apontamentos), frontend `lint` (`0` warnings), `tsc --noEmit` limpo, `vitest` (`26 passed` em `3` arquivos), `vite build` OK, `mkdocs build --strict` OK e `eval_pipeline.py` `62/62`. |
| 2 | Evals com **0 falsos positivos** | **OK** | `evals/eval_pipeline.py` + `evals/compare_baseline.py` com **62/62 verificações**, **100,00%** de acurácia, **0 falsos positivos** e **0 falsos negativos** (cobrindo todas as 6 regras `RULE-BNDES-001..006`, validades múltiplas, CNPJ obrigatório, truncamento >3000 caracteres, prompt injection e grounding semântico de `#162`, `#165` e `#166`). |
| 3 | `make up && make smoke` com código `0` no ambiente de demonstração | **OK** | Validado localmente em Docker Engine `29.9.3` (`infra/docker-compose.yml` saudável, `smoke_test.py` `6/6` com `STARTED -> SUCCESS` e revisão `FINAL`, `validate_ocr_container.py` `[ocr-check] OK - method=ocr type=CND_FEDERAL`) e no CI `Infra / Stack` (Redis autenticado, Schemathesis, k6 e resiliência). Perfil de produção (`infra/docker-compose.prod.yml` com `!override` em `#215`) validado com porta `8080` (`HTTP 200`) e zero portas expostas de `postgres`/`redis`/`minio`. |
| 4 | Roteiro de demo executado de ponta a ponta (CND válida -> `COMPLIANT`, CND vencida -> `NON_COMPLIANT`, CND sem validade -> revisão manual, decisão humana na auditoria) | **OK (automatizado e stack Docker; checklist manual pré-banca registrado)** | Roteiro cronometrado ([demo-script.md](demo-script.md)), 8 PDFs fictícios em `docs/samples/`, ensaio automatizado (`backend/tests/test_demo_flow.py`), ensaio contra stack Docker e Plano B de OCR validados. Permanecem como ação operacional pré-apresentação em `07` ou `09/12/2026` o teste visual no navegador com chaves `ENVIRONMENT=production` e o percurso com os apresentadores. |
| 5 | Revisão humana com segregação comprovada por teste (autor não aprova a própria decisão) | **OK** | Comprovado por testes automatizados (`backend/tests/test_reviews.py`, `backend/tests/test_demo_flow.py`), bloqueio de reavaliação HTTP `409` (`#199` / PR `#203`), smoke (`6/6`), RBAC por rota com `performed_by` real (`#163` / PR `#196`), triggers append-only e `CHECK` constraints em PostgreSQL 16 (`#167` / PR `#197`) e UI (`HumanReviewPanel.tsx`). |
| 6 | Nenhum defeito bloqueador aberto; nenhum dado simulado apresentado como real | **OK (`0` bloqueadores técnicos abertos)** | `0` dados simulados na UI/API. Todos os achados técnicos abertos (`#55`, `#162`, `#163`, `#164`, `#165`, `#166`, `#167`, `#169`, `#170`, `#171`, `#172`, `#173`, `#174`, `#199`) foram implementados e integrados em `dev` com CI verde (`#195`–`#215`). Itens não bloqueadores e aceitos formalmente constam na seção 2. |

---

## 2. Saneamento de PRs (#168), Pendências Encerradas e Riscos Residuais

### 2.1 Rastreabilidade do saneamento de PRs e issues da auditoria (`#168`)

- **PRs originais da auditoria de 23/11:** `#125` (RC1), `#138`, `#146` e `#147` foram resolvidos e integrados antes/durante a RC1 (`v1.0.0-rc.1`). O trabalho remanescente do `#134` foi integralmente portado para `dev` em dois passos: critério 2 via PR `#189` e critério 1 (citações literais com página por regra na UI e motor) via PR `#211` (`#55`); a branch órfã de `#134` segue encerrada sem perda de código.
- **PRs documentais intermediários substituídos:** `#202` e `#208` foram encerrados com nota formal de substituição e consolidados nesta versão única medida sobre o SHA candidato final `73176e4`.
- **Demais entregas integradas em `dev` após a RC1:** `#195` (`#162`), `#196` (`#163`), `#197` (`#167`), `#198` (`#174`), `#200` (`#171`), `#201` (`#63`), `#203` (`#199`), `#204` (`#164`), `#205` (`#170`), `#206` (`#172`), `#207` (`#63`), `#209` (`#169`), `#210` (`#173`), `#211` (`#55`), `#212` (`#165`), `#213` (`#166`), `#214` (desbloqueio de teste pós-RC1 para `v1.0.0`) e `#215` (correção `!override` em `infra/docker-compose.prod.yml`).

### 2.2 Riscos residuais formalmente registrados para a v1.0.0

- **Dataset real anonimizado (`#58` / `T08b` — risco residual aceito):** os 5 PDFs reais anonimizados de CND e 5 de CRF não estão disponíveis nesta data. Por decisão formal do projeto, `#58` permanece registrado como **risco residual aceito** na ata Go/No-Go; a qualidade determinística e de anti-regressão é comprovada por `62/62` verificações sintéticas e adversariais em `evals/eval_pipeline.py` (com `0` falsos positivos e `0` falsos negativos).
- **Provedor LLM na demonstração (`#129`):** OpenRouter `:free` (`particle-ai/particle-1:free`) foi validado com dados sintéticos, porém está sujeito a `HTTP 429` e política de retenção externa. Na demonstração, usar exclusivamente PDFs fictícios de `docs/samples/` e manter o comportamento `fail-closed` (`MANUAL_REVIEW_REQUIRED`). Para uso real com documentos de clientes em produção, permanece obrigatória contratação de endpoint corporativo sem retenção em território nacional (`LGPD` / `RNF05`).
- **Ações operacionais pré-apresentação (`#63`):** antes das bancas de `07` ou `09/12/2026`, executar o checklist manual restante em `docs/planning/demo-script.md` (autenticação visual no navegador com chaves `analista.maker` / `analista.checker` em `ENVIRONMENT=production` e ensaio cronometrado dos 5 atos com os apresentadores, mantendo o Plano B nativo/API pronto).
- **TLS 1.3 no ambiente de implantação (`#172`):** a desativação de `/docs`, `/redoc` e `/openapi.json` em produção está implementada; a negociação TLS 1.3 conta com evidência qualificada de runbook (`conformia-bndes.github.io` com `openssl s_client -tls1_3`), devendo ser confirmada no proxy de borda (`Nginx`/`Caddy`/`ALB`) quando houver implantação em domínio final.
- **Publicação e Pull GHCR (`#102` / `#171`):** após promoção para `main` e corte da tag `v1.0.0` via `release-please`, confirmar visibilidade `Public` dos pacotes `backend` e `frontend` no GHCR e validação de `cd.yml` (incluindo teste `workflow_dispatch` `push=false` comprovando recusa em tag sem `CI OK` verde).

> **Observação de ambiente Windows:** em clones locais sob diretórios com caracteres não ASCII
> (ex.: `OneDrive\Área de Trabalho`), testes SQLite do Alembic em `test_migrations.py` falham
> pela resolução de caminho do Alembic; em caminho ASCII e no CI (`ubuntu-latest`), todos passam.

---

## 3. Ata de Decisão Formal Go/No-Go (Issue #64)

- **Data da decisão:** `29/11/2026`
- **Commit técnico candidato avaliado:** `73176e405b437eadac34db069e73b87d11d460e8` (`origin/dev` — promovido via consolidação documental para `main` e release `v1.0.0`)
- **Veredito:**
  - `[ ]` **GO** — Todos os 6 critérios obrigatórios comprovados no commit candidato sem ressalvas.
  - `[x]` **GO COM RESTRIÇÕES** — Todos os 6 critérios obrigatórios comprovados no SHA candidato `73176e4` com `0` defeitos técnicos bloqueadores abertos; restrições formais aceitas (dataset real anonimizado `#58`, ações presenciais pré-banca de `#63` e restrição de provedor LLM externo apenas para dados fictícios na demo `#129`) registradas abaixo.
  - `[ ]` **NO-GO** — Falso positivo em evals, falha de smoke ou fluxo essencial sem comprovação.
- **Riscos residuais aceitos e responsáveis:**
  - **Dataset real anonimizado (`#58`):** risco residual formalmente aceito pelo Tech Lead (`pedrohpsantos`) para o corte `v1.0.0`; criação do acervo real anonimizado permanece como acompanhamento pós-banca sem bloquear o MVP.
  - **Ensaio presencial e chaves em navegador (`#63`):** validação visual com apresentadores sob responsabilidade da equipe de apresentação antes das sessões de `07` ou `09/12/2026`, com infraestrutura Docker e Plano B já verificados.
  - **LLM soberano em produção real (`#129`) e TLS 1.3 em proxy de borda (`#172`):** condicionados ao ambiente definitivo de implantação (`devops` / Tech Lead).
- **Aprovadores:** Tech Lead (`pedrohpsantos`) em consolidação autônoma autorizada das pendências do projeto.
