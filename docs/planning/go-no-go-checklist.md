# Checklist Go/No-Go - Entrega 27/11/2026

Documento operacional da **Issue #64** (`M6 - Go/No-Go e entrega`), derivado dos critérios da
seção 5 de [Plano de Entrega (27/11/2026)](DELIVERY_PLAN_2026_12_05.md) e consolidado a partir de
[Relatório de Validação](VALIDATION_REPORT.md).

> **Data limite da decisão:** `27/11/2026` (M6), após o code freeze de `26/11/2026` (M5) e a RC1 `#62`.
> Cronograma da auditoria de 23/11/2026; as datas anteriores (freeze em 01/12, decisão em 04/12)
> são históricas.
> **Estado em 22/11/2026:** pré-avaliação em andamento — decisão formal ainda **não emitida** até
> conclusão dos itens pendentes abaixo.

---

## 1. Matriz dos Critérios Obrigatórios de Go

| # | Critério (`DELIVERY_PLAN_2026_12_05.md` §5) | Estado em 22/11/2026 | Evidência / Pendência |
| :- | :--- | :--- | :--- |
| 1 | `pytest`, `black --check`, `flake8`, `npm run lint`, `npm test`, `npm run build` e `python evals/eval_pipeline.py` aprovados no commit candidato | **Parcial (commit atual em branch local; commit candidato final pendente)** | Verificação local executada no branch unificado; reexecutar no commit candidato final em `main` após sincronização `dev` <-> `main` e fechamento de RC1 (`#62`). |
| 2 | Evals com **0 falsos positivos** | **OK no código atual** | `evals/eval_pipeline.py` com `0` falsos positivos e `100%` de acurácia determinística; revalidar após merge de `#146` se entrar antes do freeze. |
| 3 | `make up && make smoke` com código `0` no ambiente de demonstração | **Parcial** | Passa no CI (`Infra / Stack`, PR #121 em `main` com 6 etapas); pendente execução ao vivo no ambiente de apresentação (Docker estava parado nesta estação em 22/11). |
| 4 | Roteiro de demo executado de ponta a ponta (CND válida -> `COMPLIANT`, CND vencida -> `NON_COMPLIANT`, CND sem validade -> revisão manual, decisão humana na auditoria) | **Parcial (`#63`)** | Roteiro ([demo-script.md](demo-script.md)), PDFs fictícios completos em `docs/samples/` e teste automatizado (`test_demo_flow.py`) implementados; falta ensaio ao vivo com Docker e apresentadores. |
| 5 | Revisão humana com segregação comprovada por teste (autor não aprova a própria decisão) | **OK (automatizado e smoke CI)** | Coberto em `backend/tests/test_reviews.py`, `backend/tests/test_demo_flow.py`, `backend/scripts/smoke_test.py` (PR #121) e `HumanReviewPanel.tsx` (PR #145 em `dev`). |
| 6 | Nenhum defeito bloqueador aberto; nenhum dado simulado apresentado como real | **Pendente** | Em 22/11 ainda existem pendências abertas: sincronização `main` <-> `dev`, PR #138 (timeout de upload / `resilience_test.sh`), PR #146 (revisão), validação manual de CD (`#102` visibilidade GHCR) e fechamento de RC1 (`#62`). |

---

## 2. Bloqueadores e Riscos Residuais a Avaliar em 27/11

- **Sincronização `main` <-> `dev` e PRs pendentes:** garantir que `T06b`/`T06c` (`#145`), `ADR-004` (`#144`), `#138` e a decisão sobre `#146`/`#134` estejam consolidados em `main` antes do corte da tag final.
- **Provedor LLM na demo (`#129`):** OpenRouter `:free` (`particle-ai/particle-1:free`) validado com dados sintéticos, porém sujeito a `HTTP 429` e retenção de dados; manter estritamente dados fictícios na demo, rotacionar a chave antes do evento e manter o plano B fail-closed preparado. Para uso com documentos reais em produção, permanece necessária decisão contratual/infraestrutura por endpoint corporativo sem retenção (LGPD / RNF05).
- **Dataset real anonimizado (`#58` / `T08b`):** caso não seja concluído até `26/11`, registrar como risco residual aceito (evals medem apenas regressão em textos e PDFs sintéticos).
- **Pacotes GHCR (`#102`):** confirmar visibilidade `Public` de `backend` e `frontend` no GHCR e teste de `docker pull` com `infra/docker-compose.ghcr.yml`.

---

## 3. Ata de Decisão (Preencher em 27/11/2026)

- **Data da reunião:** `____/11/2026`
- **Commit / Tag candidata avaliada:** `78e65a51cb5e90175858a1a10fe217d4d19f7b60` (`main`, tag `v1.0.0-rc.1`, pré-release publicada em 27/11/2026 via PR #192). Resultados dos critérios nesse SHA na seção 4.
- **Veredito:**
  - `[ ]` **GO** — Todos os 6 critérios obrigatórios comprovados no commit candidato.
  - `[ ]` **GO COM RESTRIÇÕES** — Critérios 1–4 e 6 comprovados; item 5 substituído ou restrição formalmente aceita e documentada abaixo.
  - `[ ]` **NO-GO** — Falso positivo em evals, falha de smoke ou fluxo essencial sem comprovação.
- **Riscos residuais aceitos e responsáveis:**
  - *(Registrar na reunião de 27/11/2026)*
- **Aprovadores:** Tech Lead (`pedrohpsantos`) e integrantes presentes.

---

## 4. Evidências no SHA candidato `78e65a5` (28/11/2026)

Verificação feita em 28/11/2026 sobre `78e65a51cb5e90175858a1a10fe217d4d19f7b60` (`v1.0.0-rc.1`),
após a integração de #138, #146 e #147 (via #191), #125 e #189 em `main` (issue #168).

| # | Critério | Resultado em `78e65a5` | Evidência |
| :- | :--- | :--- | :--- |
| 1 | Gates de qualidade | **OK** | CI de `main` no SHA: `CI`, `CodeQL`, `Release` e `Scorecard` com `success`. Local (Windows, `uv sync --frozen --all-packages --all-extras`): `pytest backend/tests/` 335 passed / 11 skipped (somente testes que exigem PostgreSQL); `black --check` 80 arquivos sem alteração; `flake8` 0 ocorrências; `npm run lint` OK; `npm test` 24/24; `npm run build` OK. |
| 2 | Evals com 0 falsos positivos | **OK** | `evals/eval_pipeline.py`: 48/48 verificações, **0** falsos positivos, acurácia 100% (inclui RULE-BNDES-005/006 do #146). |
| 3 | `make up && make smoke` | **Parcial** | Smoke passa no CI (`Infra / Stack`); execução ao vivo no ambiente de apresentação não registrada. |
| 4 | Roteiro de demo ponta a ponta | **Parcial (`#63` aberta)** | `test_demo_flow.py` passa no SHA; ensaio ao vivo pendente. |
| 5 | Segregação na revisão humana | **OK** | `test_reviews.py` e `test_demo_flow.py` passam no SHA. |
| 6 | Nenhum bloqueador aberto | **A decidir na reunião** | Fechados: #62 (RC1), #102 (CD/GHCR), #104, #60, #162. Abertas com label `bug`: #165 (P1, Maker-Checker), #164 (P1, isolamento de serviços em produção), #169 (P2) e #173 (P2) — classificar como bloqueador ou risco residual aceito. #55 segue aberta (critério 1 não coberto pelo #189). #58 (dataset real) segue aberta: risco residual. |

> **Observação de ambiente:** no clone em `OneDrive\Área de Trabalho`, 7 testes SQLite de
> `test_migrations.py` falham porque o Alembic não resolve as revisões em caminho com caractere
> não ASCII (`Área`). Em cópia do mesmo SHA em caminho ASCII e no CI, todos passam; não é defeito
> do código candidato.
