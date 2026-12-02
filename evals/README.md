# Framework de Avaliação Contínua (Evals) - Conform.IA BNDES

## Benchmark de PDFs e OCR

`make eval-pdfs` roda o pipeline determinístico e o OCR em português com as seis
tipologias. O relatório agregado fica em `evals/reports/pdf_eval_report.json`.
O comando falha caso qualquer documento cujo gabarito exige revisão ou reprovação
receba `COMPLIANT`. O benchmark de regras e sua baseline continuam em `make eval`.

Para medir um lote real autorizado, mantenha os originais em armazenamento
restrito. Versione apenas material anonimizado se a autorização permitir.
Remova identificadores, nomes, endereços, códigos de validação, imagens, camadas de
texto ocultas e metadados que permitam reidentificação. Um segundo revisor deve
conferir as páginas renderizadas, o texto extraível e o gabarito. Guarde a origem
e a autorização em registro institucional e use referências opacas no manifesto.

Use `uv run python evals/eval_pdfs.py --manifest caminho/gabarito.json --json-report caminho/metricas.json`.
No diretório do manifesto, coloque os PDFs anonimizados. O JSON contém a
`reference_date` usada pelo motor e a lista `cases`. Cada item informa `file`,
`document_type`, `expected_status`, `expected_fields`, `pages` com a transcrição
por página e `authorization_ref`. Os campos do gabarito aceitos são
`document_type`, `cnpj` com identificador fictício e `data_validade` em ISO.
O modo real exige pelo menos cinco CNDs federais e cinco CRFs do FGTS, de
documentos de origem distintos, com duplicatas binárias rejeitadas. Variações do
mesmo documento, como escaneamento ou mudança de resolução, ajudam a testar o OCR
e devem ficar identificadas na planilha de origem. Elas não contam como documentos
independentes para o aceite da [#58](https://github.com/conformia-bndes/conformia-platform/issues/58).

### Preparar a entrega do acervo real

O responsável pelo acervo deve fornecer, em pasta de acesso restrito, os PDFs
anonimizados e o gabarito revisado. Ele deve indicar quem autorizou o uso, a
referência dessa autorização, a origem e a janela de coleta de cada documento.
No manifesto, use nomes de arquivos e referências opacas. Preserve o formato
original de cada documento e registre quais trechos precisaram ser suprimidos.

Exemplo de **uma entrada** de `cases`, com conteúdo fictício para ilustrar o
formato. A data de referência da avaliação fica no campo `reference_date` na
raiz do manifesto e usa o formato `AAAA-MM-DD`.

```json
{
  "file": "amostra-001.pdf",
  "document_type": "CRF_FGTS",
  "expected_status": "MANUAL_REVIEW_REQUIRED",
  "expected_fields": {
    "document_type": "CRF_FGTS"
  },
  "pages": ["Certificado de Regularidade do FGTS. Campo de validade ilegível."],
  "authorization_ref": "exemplo-001"
}
```

No gabarito efetivo, preencha `pages` na ordem original com a transcrição humana
do PDF **já anonimizado**. Se um campo não puder ser confirmado, omita-o de
`expected_fields` em vez de preencher um valor presumido. O revisor valida o
status de acordo com a data de referência e decide casos ambíguos antes da execução.

### Interpretar os resultados

Acurácia usa os documentos corretamente classificados. Recall usa os campos
esperados reproduzidos com exatidão. CER usa a distância de edição do texto
normalizado em NFC e espaços simples dividida pelos caracteres da transcrição.
Um documento ilegível conta para a acurácia. CER sem transcrição de referência
fica sem medida. A rotina produz apenas contagens, hashes, versão, data e origem.

Os dez documentos do aceite da #58 formam um piloto para observar erros. Para o
aceite da [#149](https://github.com/conformia-bndes/conformia-platform/issues/149),
o responsável de produto ou de dados precisa definir a população e o período que
o painel deve representar. Registre o método de seleção, as tipologias, os
formatos nativo e digitalizado quando aplicáveis, as exclusões e o tamanho de
cada grupo. Reporte o numerador e o denominador de cada métrica, as fontes de viés
e a incerteza da amostra antes de generalizar. Defina o tamanho pelo uso pretendido
e pela precisão acordada para as estimativas, sem inferir uma meta de desempenho
do mínimo de dez documentos.


Este diretório contém os componentes de Evals (Avaliação Contínua) para o pipeline de Processamento Inteligente de Documentos (IDP) e o motor de conformidade regulatória do BNDES (Consulta Pública nº 01/2025).

---

## Objetivos de Harness e Métricas Chave

Em sistemas críticos de conformidade de crédito público, alucinações ou falsos negativos em certidões são inaceitáveis. O framework de Evals mensura e protege contra regressões através das seguintes métricas:

| Métrica | Meta Mínima | Descrição |
| :--- | :--- | :--- |
| **Extraction Recall (Entidades)** | $\ge 98.5\%$ | Percentual de dados obrigatórios (CNPJ, datas de validade, códigos de controle) extraídos corretamente. |
| **CER (Character Error Rate)** | $\le 1.5\%$ | Taxa de erro de caracteres no OCR em documentos digitalizados (scanned). |
| **Falsos Positivos de Conformidade** | **$0.0\%$** (Zero Tolerância) | Nunca classificar como `COMPLIANT` uma certidão com pendências ou débitos ativos. |
| **Maker-Checker Agreement Rate** | $\ge 95.0\%$ | Taxa de concordância entre a hipótese do agente Maker e a crítica do agente Checker. |
| **Hallucination Detection Rate** | $\ge 99.0\%$ | Capacidade do Checker de interceptar e invalidar asserções que não constem no texto original. |

---

## Estrutura de Testes de Regressão

```text
evals/
├── README.md               # Este guia com diretrizes e metas
├── eval_pipeline.py        # Script automatizado de benchmark de regressao
└── datasets/               # Casos de teste sinteticos e reais anonimizados
    ├── compliant/          # Documentos com conformidade 100% atestada
    ├── non_compliant/      # Documentos com debitos, fraudes ou irregularidades
    └── edge_cases/         # Documentos com carimbos ilegiveis, baixa resolucao e rotacao
```

---

## Execução dos Evals

Para rodar a bateria de testes de avaliação de regressão:

```bash
# A partir da raiz do monorepo:
python evals/eval_pipeline.py

# Ou via Makefile:
make eval
```

O script reportara a matriz de confusao, acurácia por regra do checklist BNDES e tempo médio de inferência por página.

Para exibir a execução no dashboard, envie o relatório agregado com
`PUT /api/v1/analytics/eval-runs`, usando uma chave pessoal de ADMIN. Uma nova
importação com o mesmo identificador e conteúdo é idempotente. Um identificador
reutilizado com conteúdo diferente retorna 409.

Após o HTTP 204, abra **Indicadores**, selecione o período UTC da execução, filtre
a origem e confira as tipologias, os denominadores, os falsos positivos e as
métricas contra o JSON. O acesso de analista permite a conferência no painel.
Mantenha PDFs, transcrições e gabaritos na pasta restrita. Envie ao painel
somente o relatório agregado gerado pela rotina.
