# Ensaio rehearsal-2

- Status: **PASS**
- Inicio (UTC): 2026-12-07T13:36:14+00:00; fim (UTC): 2026-12-07T13:38:54+00:00
- Total do ensaio: 159.71 s

## Etapas (segundos)

| Etapa | s |
| --- | ---: |
| preflight | 2.2 |
| ingestao | 1.26 |
| processamento | 153.47 |
| resultados | 0.73 |
| revisao | 0.25 |
| exportacao | 1.52 |
| auditoria | 0.04 |
| complementares | 0.24 |
| total | 159.71 |

## Checks

| ID | Check | Resultado | Detalhe |
| --- | --- | --- | --- |
| C01 | health (GET /api/v1/health) | PASS | HTTP 200 |
| C02 | readiness sem probe_llm (GET /api/v1/readiness) | PASS | HTTP 200, geral=OPERATIONAL |
| C03 | uploads aceitos (201) | PASS | 12/12 aceitos |
| C04 | processamento atinge estado terminal (sem PROCESSING travado) | PASS | terminais=12; nao terminais=nenhum |
| C05 | harness com eventos reais por documento terminal | PASS | sem eventos: nenhum |
| C06 | cadeia MAKER->CHECKER real observada | PASS | cadeias por documento: {'ausente': 10, 'real': 2} |
| C07 | maker_output tipado (sem texto livre do modelo) | PASS | checks com maker_output=1; violacoes=0 |
| C08 | extracted_value ancorado literalmente no documento | PASS | verificados=1; nao localizados=0; sem texto=0; indisponiveis=0 |
| C09 | fail-closed: falha/skip de LLM nunca resulta em COMPLIANT | PASS | documentos violando=nenhum |
| C10 | revisao em 4 olhos: autor nao confirma (403) e revisor confirma | PASS | 3 documentos; falhas=nenhuma |
| C11 | laudo PDF exportado com cabecalho %PDF | PASS | 12 laudos; falhas=nenhuma |
| C12 | trilha de auditoria registra as acoes do ensaio | PASS | documentos sem entrada na trilha=nenhum; paginas lidas=100 de 100 itens |
| C13 | modulos complementares de leitura (portfolio, governo, indicadores) | PASS | 9 endpoints; nao-200=nenhum |
| C14 | estado final de cada documento registrado | PASS | cnd_federal_valida.pdf=COMPLETED, licenca_ambiental_hibrida.pdf=COMPLETED, licenca_ambiental_revisao_manual.pdf=COMPLETED, cnd_federal_digitalizada_ocr.pdf=COMPLETED, cnd_federal_ficticia_apresentacao.pdf=COMPLETED, cnd_federal_positiva_reprovada.pdf=COMPLETED, cnd_federal_realista_bndes.pdf=COMPLETED, cnd_federal_sem_validade.pdf=COMPLETED, cnd_federal_vencida.pdf=COMPLETED, cndt_trabalhista_reprovada.pdf=COMPLETED, crf_fgts_conforme.pdf=COMPLETED, dossie_digitalizado_ocr_lento.pdf=COMPLETED |

## Documentos

| Arquivo | Upload (ms) | Processamento (s) | Estado | Decisao | Cadeia LLM | LLM total (ms) | Chamadas LLM | Retries | Revisao | PDF | Auditoria |
| --- | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | --- | --- | ---: |
| cnd_federal_valida.pdf | 90.0 | 1.17 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| licenca_ambiental_hibrida.pdf | 104.4 | 129.34 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | real | 129049 | 2 | 4 | prop=201, auto=403, rev=201 | ok | 4 |
| licenca_ambiental_revisao_manual.pdf | 97.9 | 119.08 | COMPLETED | COMPLIANT | real | 115864 | 2 | 0 | - | ok | 2 |
| cnd_federal_digitalizada_ocr.pdf | 144.6 | 118.95 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_ficticia_apresentacao.pdf | 75.2 | 118.9 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_positiva_reprovada.pdf | 73.7 | 118.86 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_realista_bndes.pdf | 83.0 | 118.79 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_sem_validade.pdf | 92.5 | 118.7 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |
| cnd_federal_vencida.pdf | 157.9 | 118.56 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cndt_trabalhista_reprovada.pdf | 89.2 | 118.48 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| crf_fgts_conforme.pdf | 86.3 | 118.4 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| dossie_digitalizado_ocr_lento.pdf | 150.7 | 153.37 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |

## Erros e falhas de processamento

- licenca_ambiental_hibrida.pdf: CHECKER FAILED RULE-BNDES-005 LLM_HTTP_429
- nenhum erro de API registrado

## Limitacoes

- Documentos ficticios de docs/samples; sem dados reais.
- Latencia do LLM = duration_ms dos estagios MAKER/CHECKER, medida no servidor.
- Revisao usa decisao REJECT (fail-closed) so para testar a segregacao.
- Grounding: normalizacao de espacos e caixa sobre texto extraido com pypdf.
- Driver nao reinicia a stack; o ensaio pos-reinicio cabe ao coordenador.
