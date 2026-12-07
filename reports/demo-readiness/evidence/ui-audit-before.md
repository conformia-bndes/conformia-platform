# Auditoria visual, de acessibilidade e E2E inicial

Captura: após migração 011 aplicada no banco `conformia-demo` (head=011_processing_attempt).
Stack: frontend `http://localhost:5173`, API `http://localhost:8000/api/v1`. Branch `demo/client-readiness`.
Ferramental: `@playwright/test` 1.65.2, `@axe-core/playwright` 4.14.1, Chromium build 1255.

## Medições reais (Fact, `ui-before/measures.json`, 24 capturas)

Coletadas com `page.evaluate` em 6 módulos x 4 larguras:

| Largura | Overflow horizontal | Elementos além da viewport | Texto cortado | Botões sem nome | Animação sem `motion-reduce` |
|---|---|---|---|---|---|
| 390 | 0 px | 0 | 0 (exceto skip link sr-only) | 0 | 0 |
| 768 | 0 px | 0 | 0 | 0 | 0 |
| 1366 | 0 px | 0 | 0 | 0 | 0 |
| 1920 | 0 px | 0 | 0 | 0 | 1 (Checklist, spinner durante loading) |

Textos "Carregando …" presentes ao final da captura (após `networkidle`): 390 px (Checklist, Alertas, Fontes, Indicadores, Trilha), 768 px (Alertas), 1920 px (Checklist). A medição coleta qualquer nó cujo texto começa com "Carregando" e pode incluir contêineres; confirmar por inspeção antes de classificar como estado travado (Hypothesis).

Screenshots: `reports/demo-readiness/evidence/ui-before/<largura>/<modulo>.png` (24 arquivos, `fullPage`).

## Acessibilidade (axe-core 4.14.1, WCAG 2.0/2.1 A e AA, desktop 1366)

| Módulo | Violações | Incomplete |
|---|---|---|
| Ingestão Documental | 0 | color-contrast (1 nó) |
| Checklist de Regras | 0 | color-contrast (1 nó) |
| Alertas e carteira | 0 | color-contrast (1 nó) |
| Fontes oficiais | 0 | color-contrast (1 nó) |
| Indicadores | 0 | color-contrast (1 nó) |
| Trilha de Auditoria | 0 | color-contrast (1 nó) |

`color-contrast` em revisão manual (não violação). Arquivos: `a11y-before/<modulo>.json`.

## Achados estáticos e visuais

| # | Severidade | Local (Fact) | Achado |
|---|---|---|---|
| 1 | Média | `frontend/src/components/GovernmentTab.tsx:69,115`; `AnalyticsTab.tsx:85,181` | Token `border-bndes-line` inexistente em `@theme` (`frontend/src/index.css`): a borda não aparece. |
| 2 | Baixa | `frontend/src/components/PortfolioAlertsPanel.tsx:16,17,95` | Classes `slate-*` da paleta padrão, fora dos tokens BNDES. |
| 3 | Média | `frontend/src/components/ChecklistTab.tsx:28`; `frontend/src/components/Header.tsx:95` | `animate-spin` / `animate-ping` sem `motion-reduce:animate-none` (confirmado na medição 1920/checklist). |
| 4 | Média | `frontend/src/App.tsx:482` (`tabIndex={-1}` em `<main>`) | Anel de foco preto visível ao trocar de módulo (`ui-before/1366/audit.png`). |
| 5 | Média | Toast de erro fixo, canto superior direito (`App.tsx`, toast) | Em 1366 px o toast cobre o botão de chave do cabeçalho; o clique é interceptado (observado no spec de autenticação). |
| 6 | Baixa | `DocumentUploadTab.tsx` (painel "Autenticação necessária") e cabeçalho | Dois botões "Informar Chave" na mesma tela. |
| 7 | Média | `frontend/src/services/presentation.ts:43` | Erro de rede/CORS mostra "A API não respondeu"; respostas 500 sem CORS caem no mesmo caminho (observado durante a falha de migração). Backend deve enviar CORS também em 500. |

## Matriz E2E (run final, `e2e-run-chromium-mobile-final.txt`)

Comando: `npm run e2e -- --project=chromium --project=mobile` contra a stack migrada.

Resultado: **37 PASS, 0 FAIL, 7 SKIP** (skip por desenho: 6 axe mobile e auditoria visual mobile, executados apenas no chromium).

| Spec | chromium | mobile |
|---|---|---|
| a11y: 6 módulos (axe) | PASS x6 | SKIP x6 (por desenho) |
| audit: lista eventos (`Documento Enviado`) | PASS | PASS |
| audit: identificação do analista | PASS | PASS |
| auth: chave inválida bloqueada sem vazamento; chave válida | PASS | PASS |
| auth: sessão identificada (`Analista:`) | PASS | PASS |
| navegação: 6 módulos (URL e título) | PASS | PASS |
| navegação: botões com nome acessível | PASS | PASS |
| navegação: histórico do navegador | PASS | PASS |
| laudo: status, regras, justificativas (CND) | PASS | PASS |
| laudo: visualizador PDF | PASS | PASS |
| revisão maker-checker (403 na API; checker confirma) | PASS | PASS |
| upload: PDF válido até COMPLETED | PASS | PASS |
| upload: tipo inválido / vazio | PASS | PASS |
| upload: assinatura inválida (400) | PASS | PASS |
| upload: > 50 MB | PASS | PASS |
| upload: recarga durante processamento | PASS | PASS |
| auditoria visual 4 larguras | PASS | SKIP (por desenho) |
| ai: RULE-BNDES-005 (`@ai`, projeto `ai`) | NOT RUN | NOT RUN |

Documento determinístico: `docs/samples/cnd_federal_realista_bndes.pdf`. Verificação devolve COMPLIANT com
RULE-BNDES-001 aplicável e as demais NOT_APPLICABLE; sem LLM (Fact, `checks[].checker_type=DETERMINISTIC`).
Os specs com licença ambiental (RULE-BNDES-005, HYBRID) não rodam no projeto padrão.

Nenhum spec foi marcado como skip para ocultar falha. Specs que dependem do LLM não foram executados.

## Pendências

1. Revisão do achado 5 (toast sobre o cabeçalho) e do achado 3 (animação sem reduced-motion).
2. Verificar o estado "Carregando" persistente (Hypothesis) por inspeção visual antes de classificar como defeito.
3. Executar `@ai` (`npm run e2e:ai`) apenas com aprovação, pois consome cota do provedor.
