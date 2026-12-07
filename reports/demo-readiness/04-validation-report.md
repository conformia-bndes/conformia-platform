# 04 — Relatorio de validacao

Convencao: PASS, FAIL e NOT RUN aparecem como medidos. NOT RUN nao e contado como aprovado.

## 1. Gates de codigo

| Gate | Comando | Resultado |
|---|---|---|
| Backend: suite completa | `uv run --frozen pytest backend/tests/` com cobertura | 1064 passed, 2 skipped, 0 failed; cobertura 93,33%. Executada antes de `87289b7` e `ce16727` |
| Backend: listagem | `pytest tests/test_documents.py` | 25 passed |
| Backend: driver de ensaio | `pytest tests/test_demo_rehearsal.py` | 4 passed. Com a regra antiga, 2 falham |
| Backend: lint | `black --check`, `flake8 --max-line-length=100` | limpos nos arquivos alterados |
| Frontend: lint | `npm run lint` (`--max-warnings 0`) | PASS |
| Frontend: tipos | `npx tsc --noEmit` | PASS |
| Frontend: typecheck do E2E | `npm run e2e:typecheck` | PASS |
| Frontend: unitarios | `npm test` | 81/81 em 7 arquivos |
| Evals deterministicos | `python evals/eval_pipeline.py` | 62/62; FP 0; FN 0; 100% |

## 2. Testes end-to-end (Playwright)

| Execucao | Projetos | Resultado |
|---|---|---|
| Parcial, antes da correcao N-01 | chromium + mobile | 45 passed, 2 failed (mobile), 7 skipped |
| Final, apos N-01 e ajuste de specs | chromium + mobile | **47 passed, 0 failed, 7 skipped**, 1,7 min |

- Falha 1 (mobile, `upload.spec.ts:27`): HTTP 500 em `GET /api/v1/documents` por corrida (N-01).
  Corrigida em `87289b7`; reproduzida por teste de regressao.
- Falha 2 (mobile, `upload.spec.ts:83`): asercao de estado transitorio. Ajustada em `11f2f2d` (N-03).
- Os 7 skipped sao casos marcados como nao aplicaveis ao projeto mobile.
- Nenhum processo de Playwright ficou ativo ao final.

Cobertura de viewports e auditoria (agente de frontend, resultados do relatorio de hand-back):

| Medida | Resultado |
|---|---|
| Overflow horizontal em 320 a 2560 px | 0 px em todos os viewports |
| Alvos de toque menores que 44 px em 320 e 390 px | 0 (antes: barra do laudo, pills de pagina, botoes de revisao) |
| Violacoes axe wcag2a/aa (6 modulos, laudo, modal de chave) | 0 |
| Incompletos axe de contraste | 0 (antes: 1 por modulo) |
| Contraste minimo medido no laudo | 6,39:1 |
| Erros de console, warnings e HTTP >= 400 em 49 estados e cliques | 0 |
| Controles enumerados | 221; mortos 0; sem nome 0; `href="#"` 0 |

Controles clicados sem erro: atualizar, filtros, paginacao, ver detalhes, evidencias,
visualizar e ocultar PDF, modal de chave. Nao clicados: exportar laudo (download), mostrar e remover
chave, aplicar na sessao, gerar avisos, consultar fonte, selecionar arquivo. Abas foram navegadas por
hash, nao clicadas. Evidencia: `evidence/ui-final/controles.md`.

Pendencias de auditoria registradas em `02-backlog.md`: texto abaixo de 12 px fora do escopo (N-06),
`border-bndes-line` inexistente (N-05), e cobertura do rotulo `vundefined` por E2E (N-04).

## 3. Ensaios de demonstracao (documentos ficticios, IA real)

Os tres ensaios usaram os 12 documentos de `docs/samples` e o provedor configurado no `.env` de demo
(OpenRouter, modelo gratuito `particle-ai/particle-1:free`). Os checks C01 a C14 vem do driver
`scripts/demo_rehearsal.py`.

### 3.1 Resumo

| Ensaio | Data/hora (UTC) | Total | Status registrado | Status apos correcao de C06 | Observacao |
|---|---|---|---|---|---|
| rehearsal-1 | 2026-12-07 | 68,75 s | FAIL | FAIL | C06 FAIL: 2 cadeias parciais, nenhuma completa. HTTP 429 do provedor |
| rehearsal-2 | 2026-12-07 13:36 | 159,71 s | PASS | PASS | Uma cadeia completa (`revisao_manual`) com MAKER e CHECKER SUCCEEDED |
| rehearsal-3 | 2026-12-07 14:34 | 68,14 s | PASS | **FAIL** | Pos-reinicio. Registro antigo dava C06 PASS indevido (N-02) |
| rehearsal-4 | 2026-12-07 15:18 | 67,1 s | FAIL | FAIL | Apos a correcao de L-14. MAKER em `LLM_HTTP_429` nos dois documentos com LLM (RULE-BNDES-005). C06 FAIL, C07 e C08 NOT RUN. C09 PASS: sem COMPLIANT indevido. Ensaio nao valida a correcao ao vivo |
| rehearsal-5 | 2026-12-07 15:21 | ~67 s | FAIL | FAIL | Repeticao do ensaio 4. MAKER em `LLM_HTTP_429` nos mesmos dois documentos. C06 FAIL, C07 e C08 NOT RUN, C09 PASS |
| rehearsal-6 | 2026-12-07 15:26 | ~80 s | FAIL | FAIL | Provedor **local** Ollama (`qwen2.5:3b`, `http://host.docker.internal:11434/v1`), sem 429. MAKER SUCCEEDED nos dois documentos com LLM; CHECKER devolveu `CHECKER_REJECTED` em ambos, o que leva a MANUAL_REVIEW_REQUIRED. C06 FAIL (`parcial`: 2, `ausente`: 10). C07 PASS 2/2 e C08 PASS 2/2 verificados, nenhum nao localizado, inclusive na licenca que atravessa paginas. C09 PASS. C02 NOT_VERIFIED. Nao equivalente ao provedor do roteiro |
| rehearsal-7 | 2026-12-07 15:40 | ~ | FAIL | FAIL | Provedor local Ollama com `qwen3.5:4b`. Sem 429. Maker e Checker devolveram conteudo **vazio** (`LLM_INVALID_RESPONSE` no hibrido; `LLM_TIMEOUT` no MAKER do revisao manual). Causa: modelo de raciocinio; o endpoint `/v1/chat/completions` consome o limite em `thinking`. `think: false` funciona so em `/api/chat` nativo, nao no endpoint usado pelo cliente. C06 FAIL, C07 PASS 1/1, C08 NOT RUN, C09 PASS |
| rehearsal-8 | 2026-12-07 15:49 | 45,43 s | PASS | PASS | Provedor local Ollama com `qwen3.5:4b` e `LLM_REASONING_EFFORT=none`. Sem 429. Uma cadeia real completa (`licenca_ambiental_revisao_manual`: MAKER e CHECKER SUCCEEDED, COMPLIANT); uma parcial (`licenca_ambiental_hibrida`: MAKER SUCCEEDED, CHECKER reprovou por `GROUNDING_FAILED`, fail-closed em MANUAL_REVIEW_REQUIRED). C06 PASS pelo criterio de pelo menos uma cadeia real. C07 PASS 2/2 (`violacoes=0`), C08 PASS 1/1 verificado, C09 PASS, C10 a C14 PASS. Avisos de xref do pypdf no log, sem falha |

**Correcao de C06 (N-02).** O driver marcava cadeia como real com qualquer chamada LLM, inclusive
`FAILED`. Corrigido em `ce16727`, com teste de regressao. Aplicado ao registro antigo do ensaio 3,
a cadeia de `licenca_ambiental_revisao_manual` teve o CHECKER em 429 e nao e real. Por isso o ensaio 3
passa a FAIL em C06. O registro original em `evidence/rehearsal-3/` nao foi alterado.

### 3.2 Checks por ensaio

| Check | Descricao | ensaio 1 | ensaio 2 | ensaio 3 (registrado) | ensaio 3 (corrigido) |
|---|---|---|---|---|---|
| C01 | health | PASS | PASS | PASS | PASS |
| C02 | readiness sem probe | PASS (OPERATIONAL) | PASS (OPERATIONAL) | PASS (NOT_VERIFIED) | PASS (NOT_VERIFIED) |
| C03 | uploads aceitos | PASS 12/12 | PASS 12/12 | PASS 12/12 | PASS 12/12 |
| C04 | terminais sem PROCESSING | PASS 12 | PASS 12 | PASS 12 | PASS 12 |
| C05 | harness com eventos reais | PASS | PASS | PASS | PASS |
| C06 | cadeia MAKER->CHECKER real | **FAIL** | PASS | PASS (indevido) | **FAIL** |
| C07 | maker_output tipado | NOT RUN | PASS 1/1 | NOT RUN | NOT RUN |
| C08 | extracted_value ancorado | nao emitido no relatorio | PASS 1/1 | NOT RUN | NOT RUN |
| C09 | fail-closed nunca COMPLIANT | PASS | PASS | PASS | PASS |
| C10 | 4 olhos (autor 403, revisor confirma) | PASS | PASS | PASS | PASS |
| C11 | laudo PDF com cabecalho `%PDF` | PASS 12 | PASS 12 | PASS 12 | PASS 12 |
| C12 | trilha de auditoria | PASS | PASS | PASS | PASS |
| C13 | 9 endpoints complementares | PASS | PASS | PASS | PASS |
| C14 | estado final registrado | PASS | PASS | PASS | PASS |

Os checks C07 e C08 em NOT RUN significam que o ensaio nao produziu `maker_output` verificavel. Nao
sao aprovacao. No ensaio 1, o C08 nao foi emitido no relatorio, e a lacuna fica registrada.

### 3.3 Erros de provedor observados

- Ensaio 1: HTTP 429 em `licenca_ambiental_hibrida` (MAKER) e `licenca_ambiental_revisao_manual`
  (CHECKER). Ambos caem em `MANUAL_REVIEW_REQUIRED`, como previsto (fail-closed).
- Ensaio 2: HTTP 429 no CHECKER de `licenca_ambiental_hibrida`. A cadeia de
  `licenca_ambiental_revisao_manual` concluiu, e o documento ficou COMPLIANT com citacao ancorada.
- Ensaio 3: HTTP 429 nos mesmos dois documentos do ensaio 1.

Nos ensaios 1 e 3, o provedor gratuito devolveu 429 nos dois documentos com LLM. No ensaio 2, devolveu
429 em um deles. A disponibilidade do provedor e o principal risco da demonstracao (N-09).

### 3.4 Tempos de execucao

| Etapa | ensaio 1 (s) | ensaio 2 (s) | ensaio 3 (s) |
|---|---|---|---|
| preflight | — | 2,2 | 2,5 |
| ingestao | — | 1,26 | 1,95 |
| processamento | — | 153,47 | 56,27 |
| resultados | — | 0,73 | 3,22 |
| revisao | — | 0,25 | 1,44 |
| exportacao | — | 1,52 | 1,77 |
| auditoria | — | 0,04 | 0,09 |
| complementares | — | 0,24 | 0,90 |
| **total** | **68,75** | **159,71** | **68,14** |

No ensaio 2, o processamento levou 153 s. Os dois documentos com cadeia LLM somaram 116 s e 129 s de
tempo de LLM cada um, medidos no servidor (`duration_ms` de MAKER e CHECKER). No ensaio 3, o
processamento durou 56 s. Os documentos sem LLM levaram cerca de 35 s cada no processamento.

O relatorio do ensaio 1 nao traz a tabela de etapas, e os tempos por etapa nao foram medidos.

### 3.5 Evidencias

- `reports/demo-readiness/evidence/rehearsal-1/` (summary.json, report.md)
- `reports/demo-readiness/evidence/rehearsal-2/` (summary.json, report.md)
- `reports/demo-readiness/evidence/rehearsal-3/` (summary.json, report.md)
- `run.log` de cada ensaio fica fora do git (regra `*.log`). Foi verificado para segredos.

## 4. Verificacoes de seguranca executadas

| Verificacao | Resultado |
|---|---|
| API sem chave | 401 em `GET /api/v1/documents` |
| `DEBUG` e `ALLOW_ANONYMOUS_ACCESS` em runtime | `False` e `False` |
| Compose da demo com volumes `conformia_demo_*` | verificado em execucao anterior desta branch; nao reverificado nesta rodada |
| Varredura de segredos nas evidencias versionaveis | sem valores; apenas nomes de variaveis e hashes sha256 de documentos ficticios |
| Chaves de analista | rotacionadas duas vezes; armazenadas fora do repositorio; autenticam com HTTP 200 |
| Segredo impresso acidentalmente | token de 32 caracteres num comentario do `.env` (origem nao identificada). Tratado em N-07 |
| Trivy | NAO EXECUTADO localmente (N-13) |
| `nginx -t` | NAO EXECUTADO localmente (N-13) |

## 4.1 Rodada de fechamento de L-04, L-05 e L-14

| Verificacao | Comando | Resultado |
|---|---|---|
| L-04: teste de passagem de SoftTimeLimitExceeded | `pytest backend/tests/test_llm_budget.py` | PASS, incluindo o teste novo na espera do transporte |
| L-04: mutacao (sinal removido da fronteira `_call_llm`) | mesmos testes | 2 FAIL (`DID NOT RAISE`); arquivo revertido e conferido com `git diff` |
| L-05: matriz de prazo | `pytest backend/tests/test_llm_deadline.py` | 23 PASS em 26,5 s (9 existentes + 14 novos) |
| L-05: mutacao (join sem limite de prazo) | `pytest ... -k "stall or checker-delayed_headers or checker-hold_headers"` | 3 FAIL: 3,82 a 3,95 s contra limite de 2,0 s; revertido |
| L-14: antes e depois no PDF real | script de medicao sobre o texto extraido de `licenca_ambiental_revisao_manual.pdf` | citacao que atravessa a quebra de pagina: False para True; demais linhas medidas inalteradas |
| L-14: regressao de ancoragem e regras | `pytest` em `test_maker_checker_hardening`, `test_maker_checker`, `test_maker_checker_rules_005_006`, `test_rules_hardening` | exit 0 |
| L-14: mutacao (correcao revertida) | `pytest ... -k page_break` | 2 FAIL; revertido |
| Suite completa do backend | `pytest backend/tests/` | exit 0. A contagem nao foi capturada pela saida. 31 SKIPPED: migracoes e harness exigem `MIGRATION_TEST_DATABASE_URL`, nao definida nesta execucao (a linha de base tinha 2 skipped). Esses modulos nao foram exercitados nesta rodada |
| black e flake8 nos 6 arquivos alterados | `black --check`, `flake8 --max-line-length=100` | limpos |
| Rebuild de backend, worker e beat | `docker compose ... up -d --no-deps --build --wait backend worker celery-beat` (sem `-v`) | healthy |
| E2E chromium + mobile | `npx playwright test --project=chromium --project=mobile` | 46 passed, 1 failed, 7 skipped |
| E2E: reexecucao do spec de upload (chromium) | `npx playwright test e2e/upload.spec.ts --project=chromium` | 5 passed em 9,0 s |

**Falha intermitente de E2E.** Na execucao completa, `upload.spec.ts:27` (PDF valido) ficou em
"Processando OCR/IDP..." por 180 s. O worker concluiu documentos no mesmo intervalo (log com
`Processamento concluido ... COMPLIANT`). Na reexecucao isolada, o spec passou. A causa nao foi
determinada: a lista da UI nao refletiu o estado final dentro do timeout. Relacionado ao N-03
(estado transitorio do upload). Nao reproduzido sob o mesmo codigo.

**Ensaio com IA real apos as correcoes:** NAO EXECUTADO nesta rodada. O ensaio 2 e anterior a
correcao de L-14.

## 5. Lacunas de validacao

- Migrations em PostgreSQL real: a suite usa o driver da aplicacao com banco efemero. Nao foram
  reexecutadas nesta rodada final, porque nenhuma migration mudou depois da ultima execucao.
- OCR: validado somente dentro do container backend (Tesseract nao existe no host).
- E2E de IA (`@ai`): nao executado, por depender do provedor gratuito.
- Teste de resiliencia (derrubar Redis, MinIO e Postgres) nao executado nesta execucao.
- Ensaio nao executado no mesmo dia da apresentacao, com o provedor no estado real daquele dia.
