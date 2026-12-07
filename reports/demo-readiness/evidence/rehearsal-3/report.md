# Ensaio rehearsal-3

- Status: **PASS**
- Inicio (UTC): 2026-12-07T14:34:36+00:00; fim (UTC): 2026-12-07T14:35:45+00:00
- Total do ensaio: 68.14 s

## Etapas (segundos)

| Etapa | s |
| --- | ---: |
| preflight | 2.5 |
| ingestao | 1.95 |
| processamento | 56.27 |
| resultados | 3.22 |
| revisao | 1.44 |
| exportacao | 1.77 |
| auditoria | 0.09 |
| complementares | 0.9 |
| total | 68.14 |

## Checks

| ID | Check | Resultado | Detalhe |
| --- | --- | --- | --- |
| C01 | health (GET /api/v1/health) | PASS | HTTP 200 |
| C02 | readiness sem probe_llm (GET /api/v1/readiness) | PASS | HTTP 200, geral=NOT_VERIFIED |
| C03 | uploads aceitos (201) | PASS | 12/12 aceitos |
| C04 | processamento atinge estado terminal (sem PROCESSING travado) | PASS | terminais=12; nao terminais=nenhum |
| C05 | harness com eventos reais por documento terminal | PASS | sem eventos: nenhum |
| C06 | cadeia MAKER->CHECKER real observada | PASS | cadeias por documento: {'ausente': 10, 'parcial': 1, 'real': 1} |
| C07 | maker_output tipado (sem texto livre do modelo) | NOT RUN | checks com maker_output=0; violacoes=0 |
| C08 | extracted_value ancorado literalmente no documento | NOT RUN | verificados=0; nao localizados=0; sem texto=0; indisponiveis=0 |
| C09 | fail-closed: falha/skip de LLM nunca resulta em COMPLIANT | PASS | documentos violando=nenhum |
| C10 | revisao em 4 olhos: autor nao confirma (403) e revisor confirma | PASS | 4 documentos; falhas=nenhuma |
| C11 | laudo PDF exportado com cabecalho %PDF | PASS | 12 laudos; falhas=nenhuma |
| C12 | trilha de auditoria registra as acoes do ensaio | PASS | documentos sem entrada na trilha=nenhum; paginas lidas=100 de 100 itens |
| C13 | modulos complementares de leitura (portfolio, governo, indicadores) | PASS | 9 endpoints; nao-200=nenhum |
| C14 | estado final de cada documento registrado | PASS | cnd_federal_valida.pdf=COMPLETED, licenca_ambiental_hibrida.pdf=COMPLETED, licenca_ambiental_revisao_manual.pdf=COMPLETED, cnd_federal_digitalizada_ocr.pdf=COMPLETED, cnd_federal_ficticia_apresentacao.pdf=COMPLETED, cnd_federal_positiva_reprovada.pdf=COMPLETED, cnd_federal_realista_bndes.pdf=COMPLETED, cnd_federal_sem_validade.pdf=COMPLETED, cnd_federal_vencida.pdf=COMPLETED, cndt_trabalhista_reprovada.pdf=COMPLETED, crf_fgts_conforme.pdf=COMPLETED, dossie_digitalizado_ocr_lento.pdf=COMPLETED |

## Documentos

| Arquivo | Upload (ms) | Processamento (s) | Estado | Decisao | Cadeia LLM | LLM total (ms) | Chamadas LLM | Retries | Revisao | PDF | Auditoria |
| --- | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | --- | --- | ---: |
| cnd_federal_valida.pdf | 327.9 | 1.62 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| licenca_ambiental_hibrida.pdf | 147.0 | 35.75 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | parcial | 32111 | 1 | 2 | prop=201, auto=403, rev=201 | ok | 4 |
| licenca_ambiental_revisao_manual.pdf | 141.0 | 51.69 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | real | 48365 | 2 | 2 | prop=201, auto=403, rev=201 | ok | 4 |
| cnd_federal_digitalizada_ocr.pdf | 156.9 | 35.58 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_ficticia_apresentacao.pdf | 213.0 | 35.45 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_positiva_reprovada.pdf | 155.2 | 35.36 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_realista_bndes.pdf | 157.5 | 35.28 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_sem_validade.pdf | 119.4 | 35.23 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |
| cnd_federal_vencida.pdf | 145.3 | 35.16 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cndt_trabalhista_reprovada.pdf | 114.8 | 35.11 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| crf_fgts_conforme.pdf | 104.6 | 35.06 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| dossie_digitalizado_ocr_lento.pdf | 153.3 | 55.5 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |

## Erros e falhas de processamento

- licenca_ambiental_hibrida.pdf: MAKER FAILED RULE-BNDES-005 LLM_HTTP_429
- licenca_ambiental_revisao_manual.pdf: CHECKER FAILED RULE-BNDES-005 LLM_HTTP_429
- nenhum erro de API registrado

## Limitacoes

- Documentos ficticios de docs/samples; sem dados reais.
- Latencia do LLM = duration_ms dos estagios MAKER/CHECKER, medida no servidor.
- Revisao usa decisao REJECT (fail-closed) so para testar a segregacao.
- Grounding: normalizacao de espacos e caixa sobre texto extraido com pypdf.
- Driver nao reinicia a stack; o ensaio pos-reinicio cabe ao coordenador.
