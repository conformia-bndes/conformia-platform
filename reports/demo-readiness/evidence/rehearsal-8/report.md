# Ensaio rehearsal-8

- Status: **PASS**
- Inicio (UTC): 2026-12-07T15:49:37+00:00; fim (UTC): 2026-12-07T15:50:22+00:00
- Total do ensaio: 45.43 s

## Etapas (segundos)

| Etapa | s |
| --- | ---: |
| preflight | 2.55 |
| ingestao | 1.92 |
| processamento | 33.72 |
| resultados | 3.3 |
| revisao | 1.04 |
| exportacao | 1.75 |
| auditoria | 0.1 |
| complementares | 1.04 |
| total | 45.43 |

## Checks

| ID | Check | Resultado | Detalhe |
| --- | --- | --- | --- |
| C01 | health (GET /api/v1/health) | PASS | HTTP 200 |
| C02 | readiness sem probe_llm (GET /api/v1/readiness) | PASS | HTTP 200, geral=NOT_VERIFIED |
| C03 | uploads aceitos (201) | PASS | 12/12 aceitos |
| C04 | processamento atinge estado terminal (sem PROCESSING travado) | PASS | terminais=12; nao terminais=nenhum |
| C05 | harness com eventos reais por documento terminal | PASS | sem eventos: nenhum |
| C06 | cadeia MAKER->CHECKER real observada | PASS | cadeias por documento: {'ausente': 10, 'parcial': 1, 'real': 1} |
| C07 | maker_output tipado (sem texto livre do modelo) | PASS | checks com maker_output=2; violacoes=0 |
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
| cnd_federal_valida.pdf | 235.1 | 1.68 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| licenca_ambiental_hibrida.pdf | 105.2 | 13.43 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | parcial | 8403 | 2 | 0 | prop=201, auto=403, rev=201 | ok | 4 |
| licenca_ambiental_revisao_manual.pdf | 116.8 | 7.51 | COMPLETED | COMPLIANT | real | 6404 | 2 | 0 | - | ok | 2 |
| cnd_federal_digitalizada_ocr.pdf | 115.4 | 13.3 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_ficticia_apresentacao.pdf | 133.1 | 13.24 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_positiva_reprovada.pdf | 148.5 | 13.17 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_realista_bndes.pdf | 121.7 | 13.13 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cnd_federal_sem_validade.pdf | 110.9 | 13.1 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |
| cnd_federal_vencida.pdf | 126.7 | 13.06 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| cndt_trabalhista_reprovada.pdf | 189.6 | 12.95 | COMPLETED | NON_COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| crf_fgts_conforme.pdf | 242.1 | 12.79 | COMPLETED | COMPLIANT | ausente | 0 | 0 | 0 | - | ok | 2 |
| dossie_digitalizado_ocr_lento.pdf | 264.2 | 32.89 | COMPLETED | REVISAO_FINAL:REJECT (laudo=MANUAL_REVIEW_REQUIRED) | ausente | 0 | 0 | 0 | prop=201, auto=403, rev=201 | ok | 4 |

## Erros e falhas de processamento

- licenca_ambiental_hibrida.pdf: CHECKER FAILED RULE-BNDES-005 GROUNDING_FAILED
- nenhum erro de API registrado

## Limitacoes

- Documentos ficticios de docs/samples; sem dados reais.
- Latencia do LLM = duration_ms dos estagios MAKER/CHECKER, medida no servidor.
- Revisao usa decisao REJECT (fail-closed) so para testar a segregacao.
- Grounding: normalizacao de espacos e caixa sobre texto extraido com pypdf.
- Driver nao reinicia a stack; o ensaio pos-reinicio cabe ao coordenador.
