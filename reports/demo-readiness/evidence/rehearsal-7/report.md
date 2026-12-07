# Ensaio rehearsal-7

- Status: **FAIL**
- Inicio (UTC): 2026-12-07T15:36:57+00:00; fim (UTC): 2026-12-07T15:40:46+00:00
- Total do ensaio: 229.04 s

## Etapas (segundos)

| Etapa | s |
| --- | ---: |
| preflight | 2.43 |
| ingestao | 1.91 |
| processamento | 215.88 |
| resultados | 4.01 |
| revisao | 1.69 |
| exportacao | 2.04 |
| auditoria | 0.11 |
| complementares | 0.97 |
| total | 229.04 |

## Checks

| ID | Check | Resultado | Detalhe |
| --- | --- | --- | --- |
| C01 | health (GET /api/v1/health) | PASS | HTTP 200 |
| C02 | readiness sem probe_llm (GET /api/v1/readiness) | PASS | HTTP 200, geral=NOT_VERIFIED |
| C03 | uploads aceitos (201) | PASS | 12/12 aceitos |
| C04 | processamento atinge estado terminal (sem PROCESSING travado) | PASS | terminais=12; nao terminais=nenhum |
| C05 | harness com eventos reais por documento terminal | PASS | sem eventos: nenhum |
| C06 | cadeia MAKER->CHECKER real observada | FAIL | cadeias por documento: {'ausente': 12} |
| C07 | maker_output tipado (sem texto livre do modelo) | PASS | checks com maker_output=1; violacoes=0 |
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
| cnd_federal_valida.pdf | 281.0 | 1.63 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| licenca_ambiental_hibrida.pdf | 136.8 | 216.4 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 212939 | 2 | 0 | prop=201, auto=403, rev=201 | ok | 4 |
| licenca_ambiental_revisao_manual.pdf | 165.6 | 123.66 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 120008 | 1 | 0 | prop=201, auto=403, rev=201 | ok | 4 |
| cnd_federal_digitalizada_ocr.pdf | 124.0 | 123.61 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_ficticia_apresentacao.pdf | 116.4 | 123.57 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_positiva_reprovada.pdf | 154.9 | 123.49 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_realista_bndes.pdf | 164.4 | 123.4 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_sem_validade.pdf | 192.2 | 123.29 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |
| cnd_federal_vencida.pdf | 133.6 | 123.23 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cndt_trabalhista_reprovada.pdf | 125.2 | 123.18 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| crf_fgts_conforme.pdf | 137.4 | 123.13 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| dossie_digitalizado_ocr_lento.pdf | 160.5 | 148.89 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |

## Erros e falhas de processamento

- licenca_ambiental_hibrida.pdf: MAKER FAILED RULE-BNDES-005 LLM_INVALID_RESPONSE; CHECKER FAILED RULE-BNDES-005 LLM_INVALID_RESPONSE
- licenca_ambiental_revisao_manual.pdf: MAKER FAILED RULE-BNDES-005 LLM_TIMEOUT
- nenhum erro de API registrado

## Limitacoes

- Documentos ficticios de docs/samples; sem dados reais.
- Latencia do LLM = duration_ms dos estagios MAKER/CHECKER, medida no servidor.
- Revisao usa decisao REJECT (fail-closed) so para testar a segregacao.
- Grounding: normalizacao de espacos e caixa sobre texto extraido com pypdf.
- Driver nao reinicia a stack; o ensaio pos-reinicio cabe ao coordenador.
