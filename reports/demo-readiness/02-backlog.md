# 02 — Matriz de pendencias: Conform.IA demo local

Estados: PENDENTE · EM EXECUCAO · CORRIGIDO · VALIDADO · BLOQUEADO EXTERNAMENTE.
Regra: VALIDADO exige teste ou evidencia real registrados nesta execucao ou no commit citado.
Commits referem-se a `demo/client-readiness` (base `7255992`). Estado em 2026-12-07.

## Itens do plano original

| ID | Prio | Problema | Estado | Correcao | Teste / evidencia | Commit |
|---|---|---|---|---|---|---|
| L-01 | P0 | Chamada LLM sem prazo total (timeout por operacao do httpx) | VALIDADO | Streaming com prazo total por chamada | test_maker_checker (trickle loopback); sondas reais 64 s e 115,8 s | 2211e9f, ca95c4d |
| L-02 | P0 | Soft limit ausente; estouro virava retry | VALIDADO | soft 540 s sem retry; hard 600 s | test_soft_time_limit_marks_failed_without_retry | 910bc50 |
| L-03 | P0 | LLM_TIMEOUT 60 s insuficiente para o modelo gratuito | CORRIGIDO | `LLM_TIMEOUT_SECONDS=120` no `.env` local de demo (nao versionado) | sonda real COMPLETED em 115,8 s | — |
| L-04 | P0 | SoftTimeLimitExceeded pode ser embrulhado em LLM_UNAVAILABLE e virar MANUAL_REVIEW silencioso | VALIDADO (hipotese nao reproduzida) | Caminho inspecionado: a excecao atravessa `generate`, `_call_llm` e `evaluate_rule`; o worker a classifica como deterministica (EXTRACTION_FAILED, visivel). Nenhum ponto converte em MANUAL | test_soft_time_limit_during_transport_wait_crosses_unwrapped; com a fronteira alterada, 2 testes falham (DID NOT RAISE) | f6ea562 |
| L-05 | P0 | Deadline absoluto sem matriz adversarial completa (conexao, cabecalhos, parcial, 429/5xx, multiplos blocos) | VALIDADO | Matriz de falhas reais de transporte x Maker/Checker com orcamento compartilhado; retentativa 429 limitada pelo prazo | test_llm_deadline: 23 passed (14 casos novos, ~2,0 s cada); mutacao (join sem limite): 3 casos a 3,82-3,95 s contra 2,0 s | 0dd1818 |
| L-06 | P0 | Transacao PostgreSQL aberta durante chamada LLM | VALIDADO | Verificacao em tres fases sem transacao no LLM; transacoes curtas com tentativa vigente | test_processing_transactions; suite 1064 passed | fd25bdf, d9b8895, 1930f1c, 1339a89 |
| L-07 | P0 | Documento PROCESSING indefinido sem consulta HTTP | VALIDADO | Watchdog com UPDATE condicional e AuditLog; GET sem efeito colateral | test_document_recovery_hardening; test_processing_api | b7410d1, 87289b7 |
| L-08 | P0 | Orcamento global do Harness incoerente | CORRIGIDO | Orcamento por documento; fail-closed por orcamento | docs/engineering/llm-budget (5fd1b9f) | 5fd1b9f |
| L-09 | P0 | Documento travado ficou PROCESSING ate consulta | VALIDADO | Expiracao pelo watchdog (L-07) | test_document_recovery_hardening | b7410d1 |
| L-10 | P0 | `make` ausente no Windows | CORRIGIDO | `scripts/demo.ps1` e `scripts/demo.sh` com as mesmas tarefas | uso de comandos Compose equivalentes validado nos ensaios | 457f761 |
| L-11 | P0 | Sem endpoint de prontidao | VALIDADO | `GET /api/v1/readiness` com estados; probe LLM so ADMIN, cooldown 60 s | test_readiness; C02 nos ensaios | 01e2be1, 26b3044 |
| L-12 | P0 | Migrations sem PostgreSQL descartavel | VALIDADO | Fixture com driver da aplicacao; revisao esperada 011/012 | suite com PostgreSQL efemero | 4c7c708, c7326c6 |
| L-13 | P0 | Sem E2E em navegador | VALIDADO | `@playwright/test` pinado e specs deterministicos | E2E chromium + mobile: 47 passed, 0 failed, 7 skipped | f572526, a813a4a, 8d60d82 |
| L-14 | P0 | `evidence_grounded=false` na licenca ambiental, sem diagnostico formal | CORRIGIDO (causa comprovada em parte) | Comprovada: o marcador de pagina do extrator entrava no texto de ancoragem e reprovava citacoes que atravessam a quebra. Classe tipografica (travessao, aspas, ordinal) nao e defeito de codigo; segue fail-closed como residual | citacao atravessando a quebra no PDF real: False -> True; demais citacoes medidas inalteradas; 2 testes falham com a correcao revertida. A citacao exata do ensaio original nao foi registrada: vinculo a este caso e hipotese | 4041a85 |
| L-15 | P1 | Harness sem eventos reais | VALIDADO | Tabelas `harness_runs`/`harness_run_events`, polling, timeline | C05 nos ensaios; E2E da timeline | 68ebf37, 0016dcd, 8d60d82, c5e1b1f, b309a04 |
| L-16 | P1 | Maker/Checker exibidos como JSON cru | VALIDADO | Painel dedicado; texto livre do modelo ocultado | E2E e C07 (ensaio 2: 1/1 tipado) | 195a639, 8ebb615, e278902 |
| L-17 | P1 | Polling da UI para em ~210 s | CORRIGIDO | Timeline com recuperacao por polling ate estado terminal | E2E da timeline | 0016dcd |
| L-18 | P1 | Verify sincrono com timeout de 30 s no frontend | PENDENTE | Timeout dedicado e mensagem correta | mensagens de timeout/conexao/5xx em ce5feea; timeout dedicado nao verificado | ce5feea |
| L-19 | P2 | Tokens CSS inexistentes, `slate-*`, `motion-reduce` faltando | CORRIGIDO | Tokens BNDES; reduced-motion; remocao de `slate-*` | Vitest 81/81; lint; axe 0 violacoes | 451d41b, 7e1d24c, db6b3c0 |
| L-20 | P2 | Auditoria visual e acessibilidade nao medidas | VALIDADO | Screenshots 320 a 2560 px; axe wcag2a/aa; console/HTTP | `evidence/ui-final`; `evidence/ui-audit-before.md`; 0 violacoes | e1075e0, db6b3c0 |
| L-21 | P2 | Docs desatualizados | PENDENTE | Atualizar identidade-visual.md; maker-checker.md cita AGENTS.md inexistente | docs de harness, runbook e api-reference atualizados (dfb3505, 85bff73, e709312); identidade-visual nao verificado | dfb3505, 85bff73 |
| L-22 | P1 | WIP do dono (28 arquivos) com conflitos em 7 arquivos | BLOQUEADO EXTERNAMENTE | Nao migrado sem autorizacao do dono | — | — |

## Itens levantados nesta execucao

| ID | Prio | Problema | Estado | Correcao | Teste / evidencia | Commit |
|---|---|---|---|---|---|---|
| N-01 | P0 | Corrida na listagem: worker conclui entre as duas leituras; `review_state=PROCESSING` gera HTTP 500 (visto no E2E mobile) | VALIDADO | `review_state` derivado de `row.status` (mesmo snapshot) | test_list_documents_tolerates_completion_between_queries: falha no codigo anterior com o erro de producao; passa no corrigido | 87289b7 |
| N-02 | P1 | Driver de ensaio marcava cadeia MAKER->CHECKER como real com chamada FAILED (429); ensaio 3 dava PASS indevido em C06 | VALIDADO | Estagio real exige SUCCEEDED | 4 testes em test_demo_rehearsal; com a regra antiga, 2 falham | ce16727 |
| N-03 | P2 | Spec E2E de upload esperava 400 e texto antigo; spec de recarga exigia estado transitorio nao garantido (flake) | CORRIGIDO | Contrato 415 e asercao de recarga tolerante a conclusao rapida | E2E 47 passed | 11f2f2d |
| N-04 | P1 | Texto `vundefined` no rotulo da API apos o `/health` publico deixar de expor versao | CORRIGIDO | Campos opcionais e fallback | sem teste de regressao (ambiente Vitest sem DOM); pendente cobertura E2E | db6b3c0, e1075e0 |
| N-05 | P2 | `border-bndes-line` inexistente em GovernmentTab e AnalyticsTab (borda invisivel) | PENDENTE | Trocar pelo token existente | nao corrigido nesta execucao | — |
| N-06 | P1 | Texto abaixo de 12 px em ~45 ocorrencias fora do escopo de text-xs | PENDENTE | Padronizar tipografia minima | nao corrigido nesta execucao | — |
| N-07 | P0 | Token exposto em comentario do `.env` (origem nao identificada) | BLOQUEADO EXTERNAMENTE | Rotacao pelo dono se o valor estiver em uso | setup-env.sh corrigido para nao tocar comentarios (0e4fdb0) | 0e4fdb0 |
| N-08 | P1 | Procedimento de MinIO: credencial root usada pela aplicacao (S9) | PENDENTE | Usuario dedicado com politica restrita ao bucket; trocar chaves e reiniciar | nao executado | — |
| N-09 | P1 | Provedor gratuito com HTTP 429 em 2 de 3 ensaios | BLOQUEADO EXTERNAMENTE | Capacidade do provedor. Contratar provedor pago esta fora do escopo autorizado | ensaios 1 e 3 com fail-closed em MANUAL_REVIEW_REQUIRED | — |
| N-10 | P2 | `ALLOW_ANONYMOUS_ACCESS=true` em `.env.example` exigido por teste (test_config) | PENDENTE | Decisao do dono sobre o opt-in local | `.env` da demo com anonimo desligado (verificado em runtime) | — |
| N-11 | P2 | Residuais de backend: Y7 (contagem de paginas sem timeout na thread HTTP), Y9 (except silencioso em parser), S3 (~70 ms CPU por requisicao autenticada), X3 (watchdog nao reconcilia RUNNING quando finish_run falha), X1 (health nao expoe load_error), H2 (`_normalize` descarta letras nao latinas) | PENDENTE | Tratar em ciclo posterior | nao executado | — |
| N-12 | P2 | Stack nao prova o HEAD (imagens sem LABEL de revisao; bind mounts do compose base) | PENDENTE | Adicionar LABEL de revisao no build. Backend, worker e beat foram reconstruidos a partir da arvore do HEAD em 2026-12-07, mas a imagem nao carrega o SHA | rebuild registrado em `03-implementation-log.md` | — |
| N-13 | P2 | Trivy e `nginx -t` nao executados localmente | PENDENTE | Rodar na CI ou com Docker disponivel | nao executado nesta execucao | — |
