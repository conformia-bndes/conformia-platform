# 06 — Roteiro da apresentacao (3 a 5 minutos)

Todos os documentos sao ficticios, de `docs/samples`. O roteiro nao force resultados. O apresentador
diz o que o sistema mostrou no dia. Os tempos abaixo sao de ensaio (ensaios 2 e 3), e nao garantia.

## Antes de comecar

1. `scripts/demo.ps1 -Task check` retorna 0.
2. Sonda LLM como ADMIN, uma vez: `GET /api/v1/readiness?probe_llm=true`. Anote o resultado.
   - Se o provedor respondeu, a cadeia MAKER->CHECKER pode ser mostrada ao vivo.
   - Se respondeu 429 ou timeout, use o caminho de revisao manual (ato 4) e diga isso.
3. Abra http://127.0.0.1:5173 e informe a chave do analista 1 no modal de identificacao.

## Atos

| # | Tempo | O que mostrar | Resultado esperado no ensaio |
|---|---|---|---|
| 1 | 30 s | Abertura. Explique: documentos fictícios, regras determinísticas e IA com revisao humana | — |
| 2 | 45 s | Upload de `cnd_federal_valida.pdf` e `cnd_federal_vencida.pdf`. A lista mostra o progresso | Ambos saem do processamento em estado terminal |
| 3 | 30 s | Laudo da CND vencida | `NON_COMPLIANT`, com a regra que falhou |
| 4 | 90 s | Upload de `licenca_ambiental_revisao_manual.pdf`. Abra a linha do tempo do Harness | MAKER e CHECKER aparecem como eventos reais. Desfecho depende do provedor: COMPLIANT no ensaio 2, MANUAL_REVIEW_REQUIRED no ensaio 1 (429) |
| 5 | 30 s | Upload de `licenca_ambiental_hibrida.pdf`. Mostre o desfecho e a causa | Se o provedor falhar: `MANUAL_REVIEW_REQUIRED` com o codigo do erro. Nunca COMPLIANT sem o Checker |
| 6 | 45 s | Revisao em 4 olhos com `cnd_federal_sem_validade.pdf`. Analista 1 propoe. Analista 1 tenta confirmar | Proposta 201. Confirmacao do autor: 403 |
| 7 | 30 s | Analista 2 confirma | Revisao FINAL. Laudo exportado em PDF |
| 8 | 30 s | Trilha de auditoria do documento | Eventos registrados com identificacao do analista |
| 9 | 20 s | Encerramento | — |

Total: cerca de 5 minutos. Se o tempo apertar, pule o ato 8 e mostre a trilha em uma frase.

## O que nao dizer

- Nao diga que a IA "sempre" responde. O provedor e gratuito e pode retornar 429.
- Nao diga que a IA esta validada em producao. Os documentos sao ficticios.
- Nao diga que o sistema substitui a analise humana. A revisao em 4 olhos e obrigatoria para
  `MANUAL_REVIEW_REQUIRED`.
- Nao mostre chaves, `.env` ou o terminal com saidas de variaveis.

## Se algo falhar ao vivo

- Upload recusado (415): o arquivo nao tem assinatura de PDF. E o comportamento esperado.
- Documento parado em "Processando" ou "Na Fila": recarregue a aba para atualizar a lista. Um
  documento que nunca termina e encerrado pelo watchdog apos 900 s, com `EXTRACTION_FAILED`. Nao
  espere esse prazo na apresentacao. Mostre o log com `scripts/demo.ps1 -Task logs` e siga com
  outro documento.
- Provedor 429 durante o ato 4: siga o ato 5. O fail-closed e o ponto da demonstracao.
