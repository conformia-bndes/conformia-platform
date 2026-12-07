# 01 — Baseline: Conform.IA demo local

Data: 2026-12-06 a 2026-12-07. Base de trabalho: `7255992` (v1.1.3). Worktree isolado
`<home>/Documents/conformia-demo-readiness`, branch `demo/client-readiness`.
O checkout original nao foi alterado.

Tags: **Fato** (visto em codigo ou saida) · **Inferencia** (deduzido) · **Hipotese** (exige teste).

## 1. Estado inicial do checkout original

- **Fato:** HEAD `3870059` (v1.0.0-1, detached) estava 95 commits atras de `7255992` (= `main`).
- **Fato:** 28 mudancas locais nao commitadas (deploy demo/Render/Caddy, SSL do Redis, MinIO em
  subpath, `MAX_FILE_SIZE_MB`, OCR DPI, aviso de cold start). Conflitavam em 7 arquivos ao ir para
  `7255992`: `Makefile`, `Dockerfile.frontend`, `nginx.conf`, `index.css`, `api.ts`, `api.test.ts`,
  `App.tsx`.
- **Decisao:** o WIP do dono nao foi migrado. A branch nasce de `7255992` em worktree separado.
- **Fato:** o prazo de code freeze (26/11 a 09/12) estava ativo. Nenhum PR foi aberto.

## 2. Achados de inspecao estatica (plano, antes da execucao)

| ID | Prio | Achado | Evidencia |
|---|---|---|---|
| A-01 | P0 | Checkout 95 commits atras da referencia | `git rev-list --count HEAD..7255992` |
| A-03 | P0 | Code freeze ativo | `docs/development/governance.md` |
| A-04 | P0 | LLM OpenAI-compatível; sem chave, fail-closed em `LLM_UNAVAILABLE` | `llm_client.py` |
| A-05 | P0 | `licenca_ambiental_revisao_manual.pdf` aciona o LLM via RULE-BNDES-005 | calculado com stub |
| A-06 | P1 | CRF "conforme" venceria em 2026-12-16; CNDs em 2027-05 | datas fixas nos PDFs |
| A-07 | P1 | Progresso fixo por estado; `task_id` nao persistido | `parser.py`, `documents.py` |
| A-08 | P1 | Eventos ao vivo nao podem depender da transacao do worker | `celery_app.py` |
| A-09 | P1 | Maker e Checker sequenciais; pior caso por ciclo ~192 s | `llm_client.py` |
| A-10 | P1 | `POST /compliance/verify` sincrono; axios com timeout de 30 s | `compliance.py`, `api.ts` |
| A-11 | P1 | Polling da lista para em ~210 s; worker pode levar ate 600 s | `polling.ts` |
| A-12 | P1 | Maker/Checker renderizados como JSON cru | `presentation.ts` |
| A-13 | P2 | Tokens CSS inexistentes e `slate-*` | auditoria de frontend |
| A-14 | P1 | Nenhum E2E de navegador no repositorio | `package.json` |
| A-15 | P1 | `/health` nao verifica worker, OCR, LLM, beat | `health.py` |
| A-16 | P2 | `FAILED` nunca gravado; falhas tratadas aparecem como SUCCESS | Celery |
| A-17 | P2 | `RulesEngine` usa `date.today` enquanto o resto usa `business_date()` | `rules_engine.py` |

## 3. Ambiente de execucao

| Item | Estado observado |
|---|---|
| Sistema | Windows 11 Pro 10.0.26300 |
| Docker | Docker Desktop 29.10.1; Compose v5.8; daemon iniciado durante a execucao |
| `make` | ausente. Tarefas executadas por `scripts/demo.ps1`, comandos Compose e scripts Python |
| Tesseract no host | ausente. OCR so no container backend (`tesseract-ocr-por`) |
| Python | 3.12 no sistema; `.venv` 3.13; CI e imagem usam 3.11. Testes oficiais via `uv run --frozen` |
| Node | v26 no host; repositorio usa Node 22. Build e lint locais com essa ressalva |
| Recursos | 8 nucleos, 15,7 GB de RAM, SSD com espaco livre suficiente |
| Portas | 5173 (frontend), 8000 (API), 8001 (docs), 6380 (Redis) livres |

## 4. Baseline de qualidade medido nesta execucao

| Gate | Resultado | Fonte |
|---|---|---|
| Backend: suite completa | 1064 passed, 2 skipped, 0 failed; cobertura 93,33% | executada antes da correcao N-01 (listagem) e do driver N-02. Modulos afetados reexecutados depois: `test_documents.py` 25/25 e `test_demo_rehearsal.py` 4/4. Suite completa nao reexecutada apos essas duas correcoes |
| Backend: black e flake8 | limpos nos arquivos alterados | `uv run --frozen black --check`, `flake8` |
| Frontend: lint (`--max-warnings 0`) | PASS | `npm run lint` |
| Frontend: `tsc --noEmit` | PASS | `npx tsc --noEmit` |
| Frontend: typecheck do E2E | PASS | `npm run e2e:typecheck` |
| Frontend: Vitest | 81/81, 7 arquivos | `npm test` |
| Evals deterministicos | 62/62; FP 0; FN 0; 100% | `evals/eval_pipeline.py` |
| E2E Chromium + mobile | 47 passed, 0 failed, 7 skipped | `frontend/e2e`, execucao final |

Os 7 skipped sao casos que os specs marcam como nao aplicaveis ao projeto mobile. Nao sao
contados como aprovados.

## 5. Divergencia de contagem investigada (942/9 vs 936/2)

- **Fato:** nao foi reproduzida. Nenhum arquivo de teste foi removido entre `7255992` e o HEAD.
- **Fato:** uma asercao de timeout havia sido enfraquecida por subagente (intervalo). Foi restaurada
  para igualdade exata com relogio congelado (`edd3283`), com verificacao do coordenador.
- **Conclusao:** a diferenca nao tem artefato reproduzivel. A suite atual passa integralmente.
