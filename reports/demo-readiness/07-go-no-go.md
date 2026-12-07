# 07 — Veredito: GO COM RESTRICOES

Data: 2026-12-07. Branch `demo/client-readiness`, base `7255992`, 61 commits, sem push, PR ou merge.

## Veredito

**GO COM RESTRICOES.** A demo local funciona de ponta a ponta com documentos ficticios. A IA real foi
comprovada em um ensaio completo. Ela nao e reproduzivel em todo ensaio, porque o provedor gratuito
devolve 429. Nao e um GO limpo: o criterio "P0/P1/P2 pendentes = 0" nao foi atendido.

## Por que nao e NO-GO

- **IA real comprovada.** No ensaio 2 (`rehearsal-2`, PASS), o documento
  `licenca_ambiental_revisao_manual.pdf` concluiu MAKER e CHECKER com `SUCCEEDED`, saida tipada
  (C07 1/1) e citacao ancorada no documento (C08 1/1). O laudo ficou COMPLIANT.
- **Fail-closed verificado.** Nos ensaios 1 e 3, os documentos com 429 foram para
  `MANUAL_REVIEW_REQUIRED`. C09 passou em todos os ensaios: nenhum documento com falha de LLM virou
  COMPLIANT.
- **Sem falso positivo medido.** Evals deterministicos: 62/62, FP 0, FN 0.

## Por que nao e GO limpo

| Criterio do objetivo | Estado | Referencia |
|---|---|---|
| P0/P1/P2 pendentes = 0 | **NAO atendido.** P0 abertos: apenas N-07 (bloqueado externamente). P1 e P2 seguem abertos | `02-backlog.md` |
| Falhas criticas = 0 | Atendido nos gates e no E2E final (47 passed, 0 failed) | `04-validation-report.md` |
| Falsos positivos = 0 | Atendido nos evals. Nao ha FP observado nos ensaios | `04` secao 1 e 3 |
| Erros de console = 0 | Atendido: 0 erros, 0 warnings, 0 HTTP >= 400 em 49 estados | `04` secao 2 |
| Botoes mortos = 0 | Atendido: 221 controles, 0 mortos | `04` secao 2 |
| Funcionalidades essenciais simuladas = 0 | Atendido. Os ensaios usam o provedor real | `04` secao 3 |
| Regressoes de seguranca = 0 | Atendido na suite e nos testes de regressao. Pendencias de seguranca abertas (N-07, N-08) | `02-backlog.md` |
| Documentos travados = 0 | Atendido: C04 em 12/12 em todos os ensaios | `04` secao 3 |
| Harness observavel | Atendido: C05 PASS; timeline no E2E | `04` secao 3 |
| IA real comprovada | Atendido em 1 de 3 ensaios | `04` secao 3 |

### Pendencias P0 abertas

- **L-04 e L-05: fechados** com testes de regressao e mutacao (`02-backlog.md`, secao 4.1 de
  `04-validation-report.md`). A hipotese de MANUAL silencioso por soft limit nao foi reproduzida.
- **L-14: corrigido em parte.** A causa comprovada e o marcador de pagina do extrator no texto de
  ancoragem, corrigida. A classe tipografica (travessao, aspas, ordinal) segue como residual
  fail-closed. A citacao exata do ensaio original nao foi registrada.
- **N-07 (bloqueado).** Token exposto em comentario do `.env`. A origem nao foi identificada. A
  rotacao depende do dono.

### Risco novo desta rodada

- **E2E de upload intermitente.** Uma execucao completa falhou em `upload.spec.ts:27` por 180 s
  em "Processando OCR/IDP". A reexecucao isolada passou. A causa nao foi determinada.

### Bloqueio externo

- **N-09.** O provedor gratuito devolveu 429 em 2 de 3 ensaios. A mitigacao exigiria provedor pago
  ou dedicado. Contratar provedor esta fora do escopo autorizado.

## Condicoes obrigatorias para a apresentacao

1. `scripts/demo.ps1 -Task check` retorna 0 no dia.
2. Sonda `?probe_llm=true` como ADMIN, antes da demo, registrada. Se houver 429 ou timeout, a
   apresentacao segue pelo caminho de revisao manual, e isso e dito em voz alta.
3. Nao prometer IA ao vivo. O roteiro (06) so mostra o desfecho que o sistema produzir.
4. Rotacionar o token de N-07 se ele estiver em uso. Se o dono nao puder confirmar, registrar o risco.
5. Ensaio no mesmo dia, para verificar o estado real do provedor.

## Riscos residuais aceitos para a demo local

| Risco | Impacto | Mitigacao |
|---|---|---|
| Provedor gratuito com 429 | IA indisponivel no momento | Fail-closed; roteiro preparado |
| MinIO com credencial root na aplicacao (N-08) | Exposicao se a rede for compartilhada | Portas em `127.0.0.1`; sem exposicao externa |
| `ENVIRONMENT=development` mantido na demo | Comportamentos de desenvolvimento ativos | `DEBUG=False` e anonimo desligado verificados em runtime |
| Imagens sem SHA de revisao (N-12) | Nao ha prova direta de que a imagem e o HEAD | Rebuild a partir da arvore do HEAD em 2026-12-07 |
| Trivy e `nginx -t` nao executados (N-13) | Varredura de imagem e config do nginx nao validadas localmente | Rodar na CI ou com Docker disponivel antes de qualquer uso fora da demo |
| Tesseract so no container | OCR nao roda no host | Demo roda no container |

## Antes de qualquer uso alem da demo local

Os itens abaixo nao estao fechados e nao devem ser assumidos como prontos:
N-07, N-08, N-12, N-13, N-05 e N-06, alem dos residuais de backend em N-11 e do residual tipografico de L-14
(Y7, Y9, S3, X3, X1, H2).

## Assinatura

Veredito emitido sobre as evidencias versionadas em `reports/demo-readiness/evidence/`. Nenhum item
foi aprovado sem medicao. Itens NOT RUN e pendentes aparecem como tal.
