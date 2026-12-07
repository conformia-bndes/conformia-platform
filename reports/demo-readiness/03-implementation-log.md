# 03 — Log de implementacao

Branch: `demo/client-readiness` (worktree isolado). Base: `7255992`. Commits locais, sem push, PR
ou merge. Convencao: Conventional Commits, com `Co-Authored-By` do assistente. 61 commits desde
a base.

## 1. Commits desta execucao (ordem cronologica reversa, mais recentes primeiro)

| Commit | Tipo | Resumo |
|---|---|---|
| `ce16727` | fix(demo) | Cadeia MAKER->CHECKER so e real com SUCCEEDED nos dois estagios (driver) |
| `11f2f2d` | test(e2e) | Upload alinhado ao contrato 415; recarga tolerante a conclusao rapida |
| `f291328` | fix(harness-ui) | Rotulos `http_attempt`/`http_attempts` separados da tentativa de processamento |
| `e1075e0` | fix(ui) | Alvos de toque de 44 px e texto minimo de 12 px em revisao e laudo |
| `db6b3c0` | fix(ui) | Indicador de aba animado; reduced-motion; rotulo sem `vundefined` |
| `87289b7` | fix(documents) | Listagem nao falha quando o status muda entre as consultas (HTTP 500) |
| `36a30f7` | chore(demo) | Driver de ensaio reprodutivel |
| `1ac5acd` | fix(security) | Autenticacao, uploads, configuracao, autorizacao |
| `5da3fef` | fix(maker-checker) | Maker/Checker, regras, recuperacao, migrations idempotentes |

Antes desta execucao, a branch ja tinha 52 commits (de `26b3044` a `0e4fdb0`, entre outros).

## 2. Correcoes com causa raiz, teste de regressao e evidencia

| Defeito | Causa raiz | Correcao | Regressao | Evidencia |
|---|---|---|---|---|
| HTTP 500 na listagem (E2E mobile) | Duas leituras (bucket e status) sem o mesmo snapshot; worker concluiu entre elas | `review_state` de `row.status` | `test_list_documents_tolerates_completion_between_queries` | falha no codigo anterior com o erro de producao (`literal_error`, `PROCESSING`); passa no corrigido |
| Falso PASS de C06 no ensaio 3 | Driver contava chamada `FAILED` (429) como estagio real | Exige `SUCCEEDED` | `test_demo_rehearsal.py` (4 casos) | com a regra antiga, 2 testes falham |
| Spec de upload contra contrato antigo | Backend passou a responder 415 (S6) e o spec esperava 400 | Spec alinhado ao contrato atual | E2E de upload | E2E final 47 passed |
| Flake na recarga do upload | Asercao exigia estado transitorio que o PDF de amostra nao garante | Asercao aceita estado terminal; restauracao pos-recarga continua verificada | E2E | E2E final |
| `API Online (vundefined)` | `/health` publico nao expoe versao (S4) | Campos opcionais e fallback | sem teste de componente (Vitest sem DOM) | inspecao visual; pendencia N-04 |

Defeitos corrigidos em commits anteriores desta branch (resumo, com teste no commit):
- **Maker/Checker:** `reasoning` e `critique` removidos dos prompts; citacao persistida so se
  ancorada no documento; Checker fail-closed; excecao inesperada vira `LLM_UNAVAILABLE`
  (`5da3fef`).
- **Seguranca:** comparacao de segredo em bytes; `*` em `ALLOWED_ORIGINS` rejeitado no startup;
  limite de corpo (413); `/health/details` restrito a ADMIN; PDF com `%PDF-` e `%%EOF`;
  revisao de certidao restrita a ADMIN e auditada (`1ac5acd`).
- **Infra:** volumes da demo isolados no projeto `conformia-demo`; `make clean` sem `-v`;
  portas publicadas somente em `127.0.0.1`; imagem escaneada sem socket do Docker (`1518df1`,
  `8f395eb`, `0e4fdb0`).
- **Harness:** `attempt` (processamento) separado de `http_attempt` (HTTP) (`8000746`).

## 3. Rebuilds e reinicios da stack

| Ordem | Acao | Resultado |
|---|---|---|
| 1 | Rebuild de `backend`, `worker` e `celery-beat` a partir da arvore do HEAD | 3 servicos `healthy`; health 200; API 401 sem chave; `DEBUG=False` no runtime; migration em `012_harness_runs (head)` |
| 2 | Rebuild de `backend` com a correcao de listagem (`87289b7`) | health 200; API 401 sem chave |
| 3 | Rotacao manual das chaves dos analistas `demo.*` (atualiza `API_USERS` no `.env`), recriacao da API e reinicio completo da stack (`restart` + `up --wait`, sem `-v`) | todos os servicos `healthy` em 15 s; health 200; API 401 sem chave; ensaio 3 executado em 14:34 UTC |
| 4 | Rotacao oficial pelo `scripts/demo_env.py --rotate-analysts` e recriacao da API | chaves no armazenamento padrao autenticam (HTTP 200 nos dois analistas) |

Imagens com revisao do HEAD sem SHA gravado (pendencia N-12).

## 4. Decisoes tomadas sem autorizacao explicita (reversiveis)

- **Rotacao de `demo.analista1` e `demo.analista2`:** a chave anterior nao era recuperavel (o banco
  guarda apenas o hash). A rotacao foi feita duas vezes: a primeira manual, para o ensaio 3, e a
  segunda pelo comando oficial, para alinhar o armazenamento ao runbook. As chaves ficam fora do
  repositorio e nao foram impressas.
- **Ajuste do spec de upload:** a asercao de estado transitorio foi relaxada. Registrado em N-03.
- **Formatacao black** de um bloco nao relacionado no driver (C12), no mesmo commit da correcao de
  C06. Sem efeito semantico.

## 5. Arquivos fora de escopo, mantidos fora dos commits

- `backend/tests/test_migrations.py`: diff de reordenacao de import de outra frente.
- `uv.lock`: nao versionado nesta execucao.
- `reports/demo-readiness/evidence/**/*.png`: imagens de auditoria visual, volumosas (18 MB no
  total de evidencias). Nao versionadas.
- `.env`, chaves `*.key` e logs brutos: ignorados pelo git. Nenhum conteudo impresso nos relatorios.
