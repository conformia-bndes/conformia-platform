# Harness observável do pipeline

Este documento descreve o harness: o registro de cada execução do pipeline de um documento, com
eventos operacionais gravados pelo próprio código, e a API que os consulta. Implementação em
`backend/app/services/harness_events.py`, `backend/app/db/models/harness.py`,
`backend/app/api/v1/endpoints/harness.py` e nos pontos de emissão listados na seção 4.

O harness é observabilidade operacional. Não é trilha de auditoria: não entra em `audit_logs`, pode
ser removido pela retenção e não guarda texto de documento, prompt ou credencial.

## 1. Modelo de dados

Duas tabelas, criadas pela migration `012_harness_runs`.

| Tabela | Função | Chaves e restrições |
| :-- | :-- | :-- |
| `harness_runs` | Uma execução do pipeline de um documento | `document_id` com `ON DELETE CASCADE`; `trigger` em `UPLOAD`/`VERIFY`; `status` em `RUNNING`/`COMPLETED`/`FAILED`/`EXTRACTION_FAILED`; `next_sequence` como contador de sequência |
| `harness_run_events` | Eventos de uma execução, em ordem | `run_id` com `ON DELETE CASCADE`; `UNIQUE (run_id, sequence)`; `stage` e `status` com `CHECK` |

Gatilhos:

- `UPLOAD`: criada pelo endpoint de upload assíncrono e reutilizada pelo worker Celery enquanto
  estiver `RUNNING`.
- `VERIFY`: criada pelo endpoint de verificação manual, após o commit da fase 1.

Estados de execução: `RUNNING` (em andamento), `COMPLETED` (documento concluído), `FAILED` (falha
de persistência ou tentativa encerrada com erro) e `EXTRACTION_FAILED` (falha definitiva, incluindo
expiração pelo watchdog).

## 2. Estágios e estados de evento

Estágios (`stage`): `INGEST`, `STORE`, `QUEUE`, `EXTRACT`, `OCR`, `CLASSIFY`,
`RULES_DETERMINISTIC`, `MAKER`, `CHECKER`, `VALIDATE`, `PERSIST`.

Estados de evento (`status`):

- `STARTED`: o estágio começou.
- `SUCCEEDED`: o estágio terminou com sucesso.
- `FAILED`: o estágio falhou; `message_code` diz o motivo.
- `SKIPPED`: o estágio não foi executado (por exemplo, OCR desnecessário ou orçamento esgotado).
- `RETRYING`: nova tentativa HTTP dentro de um estágio LLM (ex.: 429 seguido de sucesso).

Cada evento tem `sequence` (1, 2, 3…, sem lacunas por execução), `stage`, `status`, opcionalmente
`rule_id`, `chunk_index`/`chunk_total`, `attempt` (tentativa Celery), `started_at`, `ended_at`,
`duration_ms`, `message_code` e `metrics`.

## 3. Códigos de mensagem

`message_code` é sempre um código curto em maiúsculas (padrão `^[A-Z][A-Z0-9_]{0,59}$`). Texto livre
de provedor ou de documento é descartado na gravação.

| Código | Quando |
| :-- | :-- |
| `LLM_HTTP_429` | Provedor respondeu 429 (limite de taxa); nova tentativa |
| `LLM_HTTP_5XX` | Provedor respondeu 5xx; nova tentativa |
| `LLM_UNAVAILABLE` | Falha de rede ou resposta de provedor não classificada |
| `LLM_TIMEOUT` | Prazo da chamada ou do orçamento esgotado |
| `BUDGET_EXHAUSTED` | Orçamento de avaliação do documento esgotado antes da chamada (`SKIPPED`) |
| `GROUNDING_FAILED` | Citação do MAKER não encontrada no texto do documento |
| `CHECKER_REJECTED` | CHECKER reprovou a avaliação do MAKER |
| `DETERMINISTIC_NO_LLM` | Regra determinística avaliada sem chamada ao LLM |
| `LLM_REQUIRED` | Regra HYBRID: o estágio `RULES_DETERMINISTIC` é `SKIPPED` porque a avaliação segue para Maker-Checker |
| `OCR_NOT_NEEDED` | Documento com texto nativo; OCR não executado |
| `QUEUE_UNAVAILABLE` | Falha ao enfileirar a tarefa no broker |
| `PERSIST_CONFLICT` | Conflito de concorrência na gravação do resultado |
| `PERSIST_ERROR` | Falha de gravação do resultado |
| `EVENT_LIMIT` | Teto de eventos atingido (último evento da execução) |

## 4. Pontos de emissão

- Upload assíncrono (`documents.py`): `INGEST`, `STORE`, `QUEUE` e a criação da execução `UPLOAD`.
  Falha de enfileiramento grava `QUEUE FAILED QUEUE_UNAVAILABLE` e encerra a execução como
  `EXTRACTION_FAILED`.
- Worker (`celery_app.py`, `process_document_task`): reutiliza a execução `UPLOAD` em andamento e
  registra `EXTRACT`, `OCR`, `CLASSIFY`, `RULES_DETERMINISTIC`, `MAKER`, `CHECKER`, `VALIDATE` e
  `PERSIST` após o commit.
- Avaliação LLM (`llm_client.py`, `rules_engine.py`): estágios `MAKER` e `CHECKER` com retry,
  timeout e orçamento.
- Verificação manual (`compliance.py`): execução `VERIFY` com `PERSIST`.
- Watchdog e expiração (`document_recovery.py`): encerram as execuções `RUNNING` do documento
  como `EXTRACTION_FAILED`, na mesma transação que altera o documento.

## 5. API de leitura

Ambas as rotas exigem chave de API (`X-API-Key` ou Bearer) e perfil `ANALISTA`, `AUDITOR` ou
`ADMIN`, ou a chave de serviço. Sem chave válida, respondem 401.

`GET /api/v1/documents/{document_id}/harness/runs/latest?after_seq=0`

- Retorna `{"run": ..., "events": [...], "next_after_seq": N}`.
- `run` é `null` quando o documento não tem execução; nesse caso `events` é vazio.
- `after_seq` (0 a 500) devolve só eventos com `sequence` maior. Para acompanhar, envie o
  `next_after_seq` da resposta anterior.
- Documento inexistente: 404 com `Documento nao encontrado.`.

`GET /api/v1/documents/{document_id}/harness/runs`

- Retorna `{"runs": [...]}` com as 20 execuções mais recentes, da mais nova para a mais antiga, sem
  eventos.

Os campos `metrics` aceitam somente booleanos, números e códigos curtos. Chaves fora da lista
permitida (`attempt`, `bytes`, `chunks_evaluated`, `document_type`, `grounded`, `http_status`,
`identified`, `ocr_attempted_pages`, `ocr_failed_pages`, `ocr_pages`, `pages`, `parsed`, `related`,
`result`, `approved`) são descartadas.

## 6. Garantias

- Emissão nunca propaga exceção. Falha de gravação vira aviso de log com o nome da exceção, sem
  dados do documento. O pipeline de negócio segue mesmo se o harness falhar.
- Cada operação de emissão usa sessão própria e curta. Nunca reutiliza a sessão de negócio.
- `sequence` é alocado com `UPDATE ... RETURNING` na mesma transação do evento. A ordem de
  `sequence` acompanha a ordem de gravação, mesmo com emissão concorrente.
- Teto de 500 eventos por execução. O último slot grava `SKIPPED EVENT_LIMIT` e a emissão para.
- Execução sem harness (falha na criação) não gera eventos: o emissor é no-op.
- Nenhum campo guarda texto de documento, prompt, chave ou cabeçalho de autenticação.

## 7. Retenção

- Execuções e eventos de documentos criados há mais de 30 dias (`RETENTION_DAYS`) são removidos.
- A limpeza roda de forma oportunista na criação de uma execução, em lotes de 50
  (`RETENTION_BATCH_SIZE`). Falha na limpeza é registrada e adiada; não interrompe o upload.
- A remoção do documento também remove as execuções (`ON DELETE CASCADE`).

## 8. Limites conhecidos

- O estado `RETRYING` do estágio `QUEUE` não é gravado: a rota de envio não tem retentativa real.
  A falha de enfileiramento grava `FAILED QUEUE_UNAVAILABLE`.
- Upload síncrono (`async_process=false`, apenas depuração) não gera execução.
- Falhas de `INGEST` e `STORE` anteriores à criação do documento não geram execução.
- Cada tentativa Celery cria uma execução própria, exceto quando reutiliza uma execução `UPLOAD`
  ainda `RUNNING`.
- `QUEUE SUCCEEDED` pode ser gravado depois de eventos do worker, se o worker iniciar antes do
  registro do evento. A ordem fica registrada como gravada.
- O campo `attempt` do evento é a tentativa Celery. O `attempt` dentro de `metrics` conta tentativas
  HTTP do estágio LLM. São grandezas diferentes.
- Documentos não têm dono nem tenant. Não há isolamento de "404 para documento de outro usuário":
  o acesso segue o perfil RBAC, e documento inexistente responde 404.
- Perfil sem permissão recebe 403 apenas em rotas que não aceitam chave de serviço; estas rotas
  aceitam a chave de serviço e os três perfis.

## 9. Validação

- `backend/tests/test_harness_events.py`: emissor, sequência concorrente, teto, métricas,
  códigos, retry, fechamento, retenção (SQLite e PostgreSQL quando `MIGRATION_TEST_DATABASE_URL`
  está definida).
- `backend/tests/test_harness_pipeline.py`: pipeline completo com cliente LLM falso (sem chamada
  a provedor real), incluindo 429, timeout, orçamento, falha de persistência, vazamento de texto,
  verificação e watchdog.
- `backend/tests/test_harness_api.py`: RBAC, 404, isolamento por documento, `after_seq`, limite de
  20 execuções e schema de métricas.
- `backend/tests/test_migrations.py`: migration `012` (ida e volta) e concordância entre modelo e
  banco.
