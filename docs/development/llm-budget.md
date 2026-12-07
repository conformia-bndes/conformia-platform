# Orçamento de tempo da avaliação LLM

Este documento descreve os limites de tempo que protegem o processamento de um documento: o prazo
de cada chamada ao LLM, o orçamento global de avaliação por documento, os limites do worker Celery
e o watchdog de documentos presos em `PROCESSING`. Implementação em
`backend/app/ai/llm_client.py`, `backend/app/core/config.py`, `backend/app/core/celery_app.py` e
`backend/app/services/document_recovery.py`.

## 1. Tabela de limites

| Variável | Padrão | Unidade | Escopo | Função |
| :-- | --: | :-- | :-- | :-- |
| `LLM_TIMEOUT_SECONDS` | 30 | s | Uma chamada HTTP ao provedor, incluindo retries e esperas | Teto por chamada. Não interrompível pelo httpx: o transporte roda em thread com `join` limitado ao prazo. |
| `LLM_EVALUATION_BUDGET_SECONDS` | 420 | s | Todas as chamadas LLM de um documento (Maker, Checker e regras HYBRID) | Orçamento compartilhado. Cada chamada usa `min(LLM_TIMEOUT_SECONDS, restante)`. |
| `CELERY_SOFT_TIME_LIMIT_SECONDS` | 540 | s | Uma execução de `process_document_task` | Levanta `SoftTimeLimitExceeded` dentro da tarefa, que falha o documento de forma definitiva. |
| `CELERY_HARD_TIME_LIMIT_SECONDS` | 600 | s | Uma execução de `process_document_task` | Encerra o processo filho do worker. Rede de segurança: nenhum código da tarefa roda depois dele. |
| `PROCESSING_TIMEOUT_SECONDS` | 900 | s | Inatividade de um documento em `PROCESSING` | Prazo do watchdog `documents.reconcile_stale_processing` (executa a cada 60 s) e da expiração preguiçosa de fallback. |

Os valores são lidos das variáveis de ambiente de mesmo nome. Os limites do Celery são aplicados
em `celery.conf.task_soft_time_limit` e `celery.conf.task_time_limit`.

## 2. Ordem obrigatória

```
LLM_TIMEOUT_SECONDS <= LLM_EVALUATION_BUDGET_SECONDS
  < CELERY_SOFT_TIME_LIMIT_SECONDS
  < CELERY_HARD_TIME_LIMIT_SECONDS
  < PROCESSING_TIMEOUT_SECONDS
```

Com os padrões: `30 <= 420 < 540 < 600 < 900`. `Settings` valida a ordem na inicialização e
recusa valores fora de ordem com mensagem explícita. A ordem é necessária porque:

- Cada chamada LLM precisa caber no orçamento, e o orçamento precisa caber no soft limit. Assim a
  avaliação semântica normalmente termina antes de o Celery interromper a tarefa.
- O soft limit precisa vir antes do hard limit, para que a falha definitiva seja gravada antes
  de o processo ser encerrado.
- O watchdog só age depois que o hard limit já teria encerrado a tarefa. Enquanto o worker está
  vivo ou dentro do seu limite, o documento não é considerado abandonado.

## 3. Justificativas dos padrões

- **`LLM_TIMEOUT_SECONDS = 30`**: teto que cobre uma resposta lenta sem permitir que uma única
  chamada consuma o documento inteiro. Valor de engenharia, a ser calibrado com medições do
  provedor real.
- **`LLM_EVALUATION_BUDGET_SECONDS = 420`**: cabe em torno de 14 chamadas no limite por chamada, o
  que cobre um documento com várias regras HYBRID mais Checker. Deixa 120 s de margem até o soft
  limit para extração, gravação e auditoria.
- **Soft 540 / hard 600**: margem de 120 s entre o soft e o hard limit para que a falha seja
  gravada antes do corte duro.
- **`PROCESSING_TIMEOUT_SECONDS = 900`**: mais que o hard limit, para que um documento saudável
  nunca seja marcado como expirado por um atraso da fila ou do watchdog.

**Decisão para o dono do produto:** os valores acima são padrões de engenharia, não medições de
produção. Confirmar `LLM_EVALUATION_BUDGET_SECONDS` antes de aumentar o número de regras HYBRID.

## 4. Comportamento quando o orçamento acaba

- Se o orçamento já está esgotado antes de uma chamada, o cliente levanta
  `LLMBudgetExhaustedError` sem abrir conexão alguma.
- Se o orçamento acaba durante uma chamada, o cliente também levanta `LLMBudgetExhaustedError`
  (subclasse de `LLMUnavailableError`).
- O `MakerCheckerValidator` converte a exceção em resultado `MANUAL_REVIEW_REQUIRED` com
  `error: LLM_BUDGET_EXHAUSTED`. Nenhum caminho produz `COMPLIANT`.
- A avaliação dos demais itens continua com as regras determinísticas. O documento só é
  concluído se o processamento chegar ao fim dentro do soft limit.

## 5. Soft limit durante a avaliação semântica

Decisão: **`SoftTimeLimitExceeded` no meio da avaliação marca o documento como `EXTRACTION_FAILED`
de forma definitiva, sem reexecução**, com `error_class: SoftTimeLimitExceeded` em
`extracted_metadata.error_detail`.

Justificativa:

- O esquema de status fechado no banco não tem um estado de "tempo esgotado no processamento". Um
  estado novo exigiria migração e mudança no contrato da API.
- Concluir com parte das regras HYBRID avaliadas gravaria um laudo de uma execução interrompida,
  o que é pior do que uma falha explícita.
- Reexecutar o mesmo documento reproduziria o mesmo estouro: o soft limit é um sinal do próprio
  documento e da configuração, não uma falha transitória.
- Com o orçamento ancorado no início da tarefa e menor que o soft limit, o estouro durante a
  avaliação é raro. Ele funciona sobretudo como rede de segurança para etapas não-LLM.
- Trade-off aceito: uma extração longa reduz o orçamento de LLM restante. Nesse caso as regras
  HYBRID vão para revisão manual (`LLM_BUDGET_EXHAUSTED`), o que é fail-closed.

## 6. Como validar

Validação automatizada (sem chamar provedor real: os testes usam servidor loopback ou cliente
falso):

```bash
uv run --frozen pytest backend/tests/test_llm_deadline.py backend/tests/test_llm_budget.py -q
uv run --frozen pytest backend/tests/test_processing_transactions.py backend/tests/test_processing_recovery.py -q
```

- `test_llm_deadline.py`: servidor loopback com cabeçalhos tardios, corpo lento e respostas 429/5xx.
  Afirma que o tempo medido fica dentro de `prazo + tolerância`.
- `test_llm_budget.py`: orçamento compartilhado, propagação de `SoftTimeLimitExceeded` por
  `LLMClient` e `MakerCheckerValidator` (com mutação comprovada), e validação da ordem de limites.
- `test_processing_transactions.py`: nenhuma sessão aberta durante chamadas LLM, gravação
  condicional por tentativa, corrida entre tarefas simultâneas, `409` no endpoint de verificação.
- `test_processing_recovery.py`: watchdog, corrida watchdog x worker, redelivery e hard timeout.

Validação do ambiente em execução (container do worker do projeto `conformia-demo`):

```bash
docker compose --env-file .env -p conformia-demo \
  -f infra/docker-compose.yml -f infra/docker-compose.demo-isolated.yml \
  exec worker python -c "from app.core.celery_app import celery; from app.core.config import settings as s; print(celery.conf.task_soft_time_limit, celery.conf.task_time_limit, s.LLM_EVALUATION_BUDGET_SECONDS)"
```

Saída esperada: `540 600 420.0`. A entrada `documents-reconcile-stale-processing` deve existir em
`celery.conf.beat_schedule`. Não imprima variáveis que contenham chaves de API.

## 7. Limitações conhecidas

- A resolução DNS não é interrompível pelo httpx. Uma thread de transporte abandonada pode seguir
  viva enquanto o resolvedor do sistema operacional não responder, mas nunca grava resultado
  tardio.
- O orçamento mede tempo de parede. Em um worker sobrecarregado, o tempo consumido pela fila não
  entra no orçamento de LLM. O soft limit e o watchdog cobrem esse caso.
