# Controles por modulo: inventario e resultado

Fonte: DOM real em `127.0.0.1:5173` (1366 px), capturado em 2026-12-07. Nenhum valor de chave, token ou segredo registrado; identificador do analista mascarado.

Metodo: (1) enumeracao de `button`, `a[href]`, `input`, `select`, `textarea`, `[role=tab]` visiveis por estado; (2) deteccao de morto: sem handler React (`onClick`/`onChange`/`onSubmit`), `href="#"`, ou sem nome acessivel; (3) cliques nao destrutivos, com captura de erro HTTP>=400, `console.error/warning` e `pageerror` por clique.

Resumo: ver secao final.

## Ingestão Documental (Documentos)

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Atualizar lista de documentos | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Todos 191 | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Aguardando 2ª Confirmação 0 | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |
| Devolvidos 0 | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Sem Revisão 161 | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |
| Revisão Concluída 29 | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |
| Em Processamento 0 | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |
| Com Falha 1 | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |
| Buscar documentos por nome do arquivo | input(search) | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Ordenar documentos por data | select | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Quantidade de documentos por página | select | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Acompanhar execução de dossie_digitalizado_ocr_lento.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Executar ou abrir laudo de conformidade (x10) | button(button) | onClick/onChange | clicado (abre laudo; leitura) |
| Acompanhar execução de crf_fgts_conforme.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de cndt_trabalhista_reprovada.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de cnd_federal_vencida.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de cnd_federal_sem_validade.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de cnd_federal_realista_bndes.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de cnd_federal_positiva_reprovada.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de cnd_federal_ficticia_apresentacao.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de cnd_federal_digitalizada_ocr.pdf | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |
| Acompanhar execução de licenca_ambiental_revisao_manual.pdf | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |
| Página anterior | button(button) | onClick/onChange | desabilitado (esperado pelo estado) |
| Próxima página | button(button) | onClick/onChange | FALHOU no pass (erro de locator); validado isoladamente |

## Checklist de Regras (laudo de regras)

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Atualizar Catálogo | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |

## Alertas e carteira

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Vencimentos | button | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Operações | button | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |
| Revalidações | button | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Envios | button | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Gerar avisos da carteira | button | onClick/onChange | NAO CLICADO: grava alertas (escrita) |
| Anterior | button | onClick/onChange | desabilitado (esperado pelo estado) |
| Próxima | button | onClick/onChange | desabilitado (esperado pelo estado) |

## Fontes oficiais

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Receita Federal e PGFN · indisponível Caixa e FGTS · indisponível Tribunal Super | select | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| ID do documento processado | input | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Consultar fonte | button(submit) | submit de formulario | desabilitado (esperado pelo estado) |

## Indicadores

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Início (UTC) | input(date) | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Fim (UTC) | input(date) | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Todas CND Federal CRF FGTS CNDT Trabalhista Falência e recuperação Licença ambie | select | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Todas Real anonimizada Sintética | select | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |

## Trilha de Auditoria

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Atualizar Logs | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, sem efeito visivel (ok para atualizar/refresh) |
| Ver detalhes (x50) | button(button) | onClick/onChange | CLICADO: sem erro HTTP/console, efeito visivel |

## Laudo aberto + Revisão humana

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Voltar para a Lista de Documentos | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Primeiro documento da fila | button(button) | onClick/onChange | desabilitado (esperado pelo estado) |
| Abrir próximo: crf_fgts_conforme.pdf | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Documentos | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Exportar laudo (PDF) | button(button) | onClick/onChange | NAO CLICADO: download de arquivo exige permissao do usuario |
| Visualizar PDF | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Detalhamento dos Critérios BNDES (6) Recolher | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Abrir PDF na página 1 e destacar trecho (x13) | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Evidências e Campos Extraídos por Página (5) 12 página(s) analisada(s) Recolher | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar estado da revisão | button(button) | onClick/onChange | validado isoladamente (sem erro) |

## Modal de chave (sobre o laudo)

| Controle (nome acessivel) | Tipo | Handler | Resultado |
|---|---|---|---|
| Ir para o conteúdo principal | a | link #conteudo-principal | link de salto: foco (sr-only), sem clique |
| Chave de sessão ativa (<analista>). Clique para alterar ou remover. | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar status da API | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Ingestão Documental | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Checklist de Regras | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Alertas e carteira | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fontes oficiais | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Indicadores | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Trilha de Auditoria | button[tab](button) | onClick/onChange | verificado por navegacao (#modulo) e aria-selected; clique via e2e navigation.spec |
| Fechar janela de identificação | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| ex.: analista-1:seu-segredo | input(password) | onClick/onChange | nome acessivel presente; nao alterado nesta rodada |
| Mostrar chave | button(button) | onClick/onChange | NAO CLICADO: expoe ou remove a chave da sessao |
| Remover Chave | button(button) | onClick/onChange | NAO CLICADO: expoe ou remove a chave da sessao |
| Cancelar | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Aplicar na Sessão | button(submit) | submit de formulario | NAO CLICADO: envio de formulario (chave ja aplicada) |
| Voltar para a Lista de Documentos | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Primeiro documento da fila | button(button) | onClick/onChange | desabilitado (esperado pelo estado) |
| Abrir próximo: crf_fgts_conforme.pdf | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Documentos | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Exportar laudo (PDF) | button(button) | onClick/onChange | NAO CLICADO: download de arquivo exige permissao do usuario |
| Visualizar PDF | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Detalhamento dos Critérios BNDES (6) Recolher | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Abrir PDF na página 1 e destacar trecho (x13) | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Evidências e Campos Extraídos por Página (5) 12 página(s) analisada(s) Recolher | button(button) | onClick/onChange | validado isoladamente (sem erro) |
| Atualizar estado da revisão | button(button) | onClick/onChange | validado isoladamente (sem erro) |

## Validacao isolada (Playwright, sem erro HTTP/console)

- Tabs: 6 modulos navegados por hash, `aria-selected` correto.
- Pagina anterior/Proxima pagina (Ingestao): OK; Alertas: desabilitados (sem registros).
- Acompanhar execucao de documento: clique OK.
- Verificar Conformidade, Detalhamento (recolher/expandir), Evidencias (recolher/expandir), Visualizar PDF, Ocultar PDF, Atualizar estado da revisao, Voltar para a Lista: OK.
- Modal de chave: abrir, Cancelar, reabrir, Fechar janela: OK.
- Pills `Pag. N` de citacao: nome acessivel = texto `Pag. N` (titulo descreve a acao); clique validado manualmente no pass de laudo.

## Resumo

- Controles enumerados (somatorio por estado): 221.
- Sem nome acessivel: 0.
- Links com href "#": 0.
- Botoes mortos (sem handler, nao submit, nao desabilitados): 0.
- Erros HTTP/console/pageerror nos cliques do pass: 0.
- Nao clicados por rota segura: Exportar laudo, Mostrar/Remover chave, Aplicar na Sessao, Gerar avisos, Consultar fonte, Selecionar arquivo.
