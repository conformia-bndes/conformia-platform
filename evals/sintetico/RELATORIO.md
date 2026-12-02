# Relatorio inicial de avaliacao - Dataset sintetico (Issue #24)
> **Atualizacao (Issue #56):** as secoes 1 a 8 registram a linha de base original, medida
> antes do PR #44. A reavaliacao com o motor atualizado, com comparacao caso a caso, esta na
> secao 9.

## 1. Objetivo

Estabelecer uma avaliacao reproduzivel da extracao e da classificacao de certidoes, antes de
alteracoes no pipeline semantico. Este relatorio registra a linha de base (baseline) do
comportamento atual do sistema sobre um conjunto sintetico rotulado.

**Os numeros abaixo valem apenas para este conjunto de 22 documentos sinteticos. Eles nao
representam o desempenho do sistema em producao nem sao metas.**

## 2. Como reproduzir

```bash
uv sync --all-packages --all-extras
uv run python evals/sintetico/gerar_dataset.py     # gera os 22 PDFs em evals/sintetico/pdfs/
uv run python evals/sintetico/validar_gabarito.py  # confere o gabarito contra os PDFs
uv run python evals/sintetico/avaliar.py           # roda o pipeline e compara com o gabarito
```

Requer Tesseract com o pacote de portugues (`tesseract-ocr` e `tesseract-ocr-por`).

| Arquivo | Funcao |
|---|---|
| `gerar_dataset.py` | Gera os PDFs sinteticos de forma deterministica (sem sorteio) |
| `gabarito.json` | Resultado esperado por documento e por campo, com trecho de evidencia e pagina |
| `validar_gabarito.py` | Confere se toda evidencia do gabarito existe literalmente no PDF |
| `avaliar.py` | Executa extracao + motor de regras e compara com o gabarito |

## 3. Conjunto avaliado

22 documentos ficticios (empresa e CNPJ inventados), de dois tipos: CND Federal
(`RULE-BNDES-001`) e CRF do FGTS (`RULE-BNDES-002`).

| Situacao | Descricao | Qtd |
|---|---|---|
| valido | sem pendencia, dentro do prazo | 4 |
| vencido | prazo expirado (inclui data em formato alternativo e erro de OCR simulado) | 6 |
| pendente | certidao positiva / situacao irregular | 4 |
| ilegivel | erro de digitacao no titulo, data desfocada ou titulo coberto por carimbo | 6 |
| sem_validade | documento sem linha de validade | 2 |

| Formato | Como foi gerado | Qtd |
|---|---|---|
| nativo | PDF com texto selecionavel | 12 |
| digitalizado | pagina renderizada como imagem (150 DPI, inclinacao de 0,8 grau, desfoque leve) | 10 |

Decisoes de construcao:

- Datas distantes da data atual (2001 para vencido, 2099 para valido), porque o motor compara a
  validade com `datetime.now()`; datas proximas mudariam o resultado com o passar do tempo.
- CND usa "Valida ate dd/mm/aaaa" e CRF usa a faixa "Validade: X a Y", imitando o formato oficial.
- Cada digitalizado usa o mesmo texto de um nativo (campo `origem` no gabarito), para isolar
  erros de OCR.
- Cada caso ilegivel danifica um unico campo, para que a causa do erro seja identificavel.
- O status esperado segue as regras do projeto (`.agents/AGENTS.md`), e nao o comportamento
  atual do sistema. Ex.: certidao sem data legivel deve ser `MANUAL_REVIEW_REQUIRED`.

## 4. Metodologia

A avaliacao mede tres camadas, para separar onde esta cada problema:

1. **Extracao:** o trecho de evidencia do gabarito aparece no texto extraido?
2. **Campos:** o valor que o sistema informa e igual ao valor esperado?
3. **Classificacao:** o status obtido e igual ao esperado? Se nao, qual a gravidade?

O motor de regras nao devolve campos estruturados. Os valores foram lidos do dicionario
`evidence` do resultado:

| Campo | Como o valor do sistema foi obtido |
|---|---|
| tipo_documento | confirmado se nao houve palavra-chave faltando nem termo de pendencia |
| cnpj | nao disponivel: o motor confere o formato do CNPJ, mas nao devolve o valor |
| validade | `evidence["validity_date"]` |
| pendencia | verdadeiro se `evidence["matched_anti_keywords"]` tiver algum termo |

Gravidade dos erros de classificacao:

| Gravidade | Definicao |
|---|---|
| critico | obtido `COMPLIANT` quando o esperado era outro (falso positivo) |
| seguro | esperado `NON_COMPLIANT`, obtido `MANUAL_REVIEW_REQUIRED` |
| custo operacional | esperado `COMPLIANT` ou `MANUAL_REVIEW_REQUIRED`, obtido `NON_COMPLIANT` |

A "causa provavel" de cada erro e uma heuristica: examina os campos na ordem em que o motor
avalia (palavras-chave do titulo, pendencia, validade) e aponta o primeiro que explica o erro.

## 5. Resultados

Execucao em 2026-10-19T10:36:47, com tesseract 4.1.1.

| Camada | Resultado |
|---|---|
| Extracao | 82 de 82 trechos de evidencia encontrados (46/46 nativos, 36/36 digitalizados) |
| Classificacao | 10 de 22 documentos com o status esperado |

Classificacao por situacao:

| Situacao | Acertos |
|---|---|
| pendente | 4 de 4 |
| vencido | 4 de 6 |
| valido | 2 de 4 |
| ilegivel | 0 de 6 |
| sem_validade | 0 de 2 |

Erros por gravidade: **6 criticos (falsos positivos)** e 6 de custo operacional.

Campos:

| Campo | Resultado |
|---|---|
| tipo_documento | 18 corretos, 4 nao informados (o motor para antes ao detectar pendencia) |
| cnpj | 22 nao extraidos (o sistema nao expoe o valor) |
| validade | 8 corretos, 4 divergentes, 10 nao extraidos |
| pendencia | 22 corretos |

**Conclusao:** a extracao de texto leu todos os trechos de evidencia, mas a classificacao acertou
menos da metade dos documentos. Neste conjunto, os erros vem das regras de decisao do motor, e
nao da leitura do PDF.

## 6. Falhas por tipo

### 6.1 Certidao sem data legivel e aprovada (critico) - 4 casos

CND-SEM-VALIDADE-NAT, CRF-SEM-VALIDADE-NAT, CND-ILEGIVEL-DIG-DATA, CRF-ILEGIVEL-DIG-DATA.

Quando a data de validade nao e encontrada, o motor aprova a certidao. A verificacao de data
ausente (`rules_engine.py`, linha 260) so roda se a regra tiver `strict_validity`, e nenhuma regra
de `rules/schemas/bndes_sample_checklist.json` define esse campo. Contraria o `.agents/AGENTS.md`:
"Nunca Assumir Validade por Ausencia de Dados".
A cobertura de testes do backend (`make test`) confirma que essa linha (262) nao e executada por nenhum teste existente.

### 6.2 Data de validade nao reconhecida em certidao vencida (critico) - 2 casos

CND-VENCIDA-FMTDATA-NAT ("Validade da certidão: 01/01/2001") e CND-VENCIDA-OCRDATA-NAT
("Válida até: 0l/01/2001", erro de OCR simulado).

A expressao regular de `_extract_validity_date` (linha 99) exige a data logo apos a palavra-chave
e apenas digitos. Variacoes de redacao ou um erro comum de OCR fazem a data nao ser encontrada, e
o documento cai no caso 6.1: certidao vencida aprovada.

### 6.3 Data inicial da faixa lida como data final (custo operacional) - 2 casos

CRF-VALIDA-NAT e CRF-VALIDA-DIG.

A CRF informa a validade como faixa ("Validade: 01/01/2001 a 31/12/2099"). O motor usa a primeira
data encontrada (`re.search`, linha 109), que e a data de inicio, e reprova a certidao valida como
expirada. Como a data de inicio de uma CRF real esta sempre no passado, toda CRF valida tende a ser
reprovada. O mesmo defeito aparece em CRF-VENCIDA-NAT/DIG (validade lida 01/01/2000, esperada
01/01/2001), mas sem mudar o status, porque as duas datas ja passaram.

### 6.4 Titulo ilegivel ou com erro reprovado em vez de revisao manual (custo operacional) - 4 casos

CND-ILEGIVEL-NAT, CRF-ILEGIVEL-NAT, CND-ILEGIVEL-DIG-TITULO, CRF-ILEGIVEL-DIG-TITULO.

Quando falta uma palavra-chave obrigatoria (por erro de digitacao ou carimbo sobre o titulo), o
motor reprova (`NON_COMPLIANT`). O documento nao foi provado irregular, apenas nao pode ser
confirmado; o esperado e `MANUAL_REVIEW_REQUIRED`.

## 7. Observacoes adicionais

- **Eval existente:** `evals/eval_pipeline.py` reporta 100% de acuracia e 0 falsos positivos
  porque seus 5 casos nao exercitam os caminhos onde o motor falha (texto digitado, sem PDF, sem
  OCR, sem datas ausentes ou em outros formatos). O CASE-001 e uma certidao sem data de validade
  com resultado esperado `COMPLIANT`, o que trata o defeito 6.1 como comportamento correto.
- **Quebra de linha em palavra-chave (risco, sem falha neste conjunto):** o titulo da CND e
  extraido em duas linhas, separando "DIVIDA ATIVA DA" de "UNIAO". O caso so passa porque a
  expressao aparece inteira em outra frase do documento.
- **Efeito colateral da degradacao:** no CND-ILEGIVEL-DIG-TITULO, o carimbo fez o OCR errar a
  linha vizinha ("FICTICIA" lido como "FICTÍICIA"), que nao foi carimbada.
- **Reprodutibilidade:** a avaliacao gerou resultados identicos em duas maquinas, com Tesseract 4
  e Tesseract 5.

## 8. Limitacoes

- Conjunto pequeno (22 documentos) e sintetico, com dois tipos de certidao e uma unica empresa.
- Degradacao leve nos digitalizados; scans de pior qualidade nao foram avaliados.
- O resultado do OCR pode variar com a versao do Tesseract, que nao e controlada pelo `uv.lock`.
- Os campos do sistema foram inferidos do dicionario `evidence` (secao 4); a causa provavel e
  uma heuristica.
- As regras hibridas (Maker-Checker com LLM) nao foram avaliadas: as duas regras usadas sao
  deterministicas.

## 9. Reavaliacao apos o PR #44 (Issue #56)

### 9.1 O que mudou no sistema

O PR #44 tornou a data de validade obrigatoria nas certidoes fiscais e trabalhistas (sem data
legivel, o resultado e `MANUAL_REVIEW_REQUIRED`), passou a filtrar as regras pela tipologia do
documento e adicionou um parser de campos (`backend/app/idp/parser.py`).

### 9.2 Como foi medido

- Mesmo dataset (22 PDFs gerados por `gerar_dataset.py`), mesmo gabarito e mesmo metodo de
  avaliacao da secao 4. A regra continua sendo escolhida pelo gabarito (`target_rule_ids`), como
  na medicao original, para que a comparacao reflita apenas a mudanca no sistema.
- Execucao em 2026-11-13, com tesseract 5.3.4, no commit 8b15891 da branch `dev`, com o ajuste de configuracao do `avaliar.py` descrito abaixo.
- O resultado anterior e o da execucao registrada na secao 5 (19/10/2026, commit `363129f`,
  ultimo commit do PR #42).
- Ajuste necessario no script: o backend passou a exigir variaveis de configuracao sem valor
  padrao. O `avaliar.py` define valores descartaveis antes dos imports, como o
  `evals/eval_pipeline.py`, pois nao usa banco, fila nem armazenamento.

### 9.3 Resultado geral

| Indicador | Antes (PR #42) | Depois (PR #44) |
|---|---|---|
| Classificacao correta | 10 de 22 | 18 de 22 |
| Erros criticos (falsos positivos) | 6 | 0 |
| Erros seguros | 0 | 2 |
| Erros de custo operacional | 6 | 2 |
| Extracao (trechos de evidencia) | 82 de 82 | 82 de 82 |

| Situacao | Antes | Depois |
|---|---|---|
| pendente | 4 de 4 | 4 de 4 |
| vencido | 4 de 6 | 4 de 6 |
| valido | 2 de 4 | 2 de 4 |
| ilegivel | 0 de 6 | 6 de 6 |
| sem_validade | 0 de 2 | 2 de 2 |

Nenhuma regressao: os 10 casos corretos antes continuam corretos.

### 9.4 Comparacao caso a caso

| id | esperado | antes | depois | categoria |
|---|---|---|---|---|
| CND-VALIDA-NAT | COMPLIANT | COMPLIANT | COMPLIANT | continua certo |
| CND-VALIDA-DIG | COMPLIANT | COMPLIANT | COMPLIANT | continua certo |
| CND-VENCIDA-NAT | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CND-VENCIDA-DIG | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CND-PENDENTE-NAT | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CND-PENDENTE-DIG | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CND-ILEGIVEL-NAT | MANUAL_REVIEW_REQUIRED | NON_COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |
| CND-ILEGIVEL-DIG-DATA | MANUAL_REVIEW_REQUIRED | COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |
| CND-ILEGIVEL-DIG-TITULO | MANUAL_REVIEW_REQUIRED | NON_COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |
| CND-SEM-VALIDADE-NAT | MANUAL_REVIEW_REQUIRED | COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |
| CND-VENCIDA-FMTDATA-NAT | NON_COMPLIANT | COMPLIANT | MANUAL_REVIEW_REQUIRED | parcial |
| CND-VENCIDA-OCRDATA-NAT | NON_COMPLIANT | COMPLIANT | MANUAL_REVIEW_REQUIRED | parcial |
| CRF-VALIDA-NAT | COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua errado |
| CRF-VALIDA-DIG | COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua errado |
| CRF-VENCIDA-NAT | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CRF-VENCIDA-DIG | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CRF-PENDENTE-NAT | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CRF-PENDENTE-DIG | NON_COMPLIANT | NON_COMPLIANT | NON_COMPLIANT | continua certo |
| CRF-ILEGIVEL-NAT | MANUAL_REVIEW_REQUIRED | NON_COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |
| CRF-ILEGIVEL-DIG-DATA | MANUAL_REVIEW_REQUIRED | COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |
| CRF-ILEGIVEL-DIG-TITULO | MANUAL_REVIEW_REQUIRED | NON_COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |
| CRF-SEM-VALIDADE-NAT | MANUAL_REVIEW_REQUIRED | COMPLIANT | MANUAL_REVIEW_REQUIRED | corrigido |

Categorias: **corrigido** (errado antes, certo depois); **parcial** (errado antes e depois, mas o
erro deixou de ser critico); **continua certo**; **continua errado**; **regressao** (certo antes,
errado depois: nenhum caso).

| Categoria | Qtd |
|---|---|
| continua certo | 10 |
| corrigido | 8 |
| parcial | 2 |
| continua errado | 2 |
| regressao | 0 |

### 9.5 Situacao de cada falha da secao 6

| Falha | Situacao | Observacao |
|---|---|---|
| 6.1 Sem data legivel e aprovada | Corrigida | Os 4 casos vao para revisao manual. |
| 6.2 Data nao reconhecida em certidao vencida | Parcialmente corrigida | A data continua nao sendo reconhecida; a certidao deixou de ser aprovada como consequencia da correcao 6.1 e vai para revisao manual. A causa raiz permanece. |
| 6.3 Data inicial da faixa lida como final (CRF) | Nao corrigida | CRFs validas continuam reprovadas. |
| 6.4 Titulo ilegivel reprovado em vez de revisao | Corrigida | Os 4 casos vao para revisao manual. |

Os casos da falha 6.2 deixaram de ser aprovados indevidamente e passaram a ser encaminhados
para revisao humana. O resultado ainda difere do esperado (`NON_COMPLIANT`), mas nenhuma
certidao vencida e aprovada automaticamente, que e o comportamento fail-closed descrito em
`docs/engineering/mlops.md`.

A camada de campos nao mudou (validade: 8 corretos, 4 divergentes, 10 nao extraidos). O PR #44
alterou as regras de decisao, nao a leitura da data de validade. **Os erros restantes (6.2 e 6.3)
concentram-se justamente na extracao da data de validade**, que e o ponto indicado para a
proxima correcao.

### 9.6 Rastreio no MLflow

A execucao foi registrada no MLflow, conforme `docs/engineering/mlops.md` (secao 4), no
experimento `conformia-evals-sintetico`:

```bash
uv run --frozen --with mlflow==3.17.2 python evals/sintetico/avaliar.py --mlflow
uv run --frozen --with mlflow==3.17.2 mlflow ui --backend-store-uri sqlite:///mlflow.db
```

| Registrado | Conteudo |
|---|---|
| Parametros | commit (`git_commit`), versao do Tesseract (`tesseract`), modo de selecao da regra (`selecao_de_regra`) |
| Metricas | `total_casos`, `acertos`, `erros_criticos`, `erros_seguros`, `erros_custo_operacional`, `trechos_encontrados`, `trechos_total` |
| Artefato | `resultados/resultado.json`, com o resultado de cada caso |

Valores registrados nesta execucao (run `d4c9692e9e344ddca47b7a9fa99c1a09`):

| Metrica | Valor |
|---|---|
| total_casos | 22 |
| acertos | 18 |
| erros_criticos | 0 |
| erros_seguros | 2 |
| erros_custo_operacional | 2 |
| trechos_encontrados / trechos_total | 82 / 82 |

Parametros: `tesseract` = 5.3.4; `selecao_de_regra` = gabarito (`target_rule_ids`).

O experimento e separado do `conformia-evals` (usado pelo `eval_pipeline.py`) porque as
metricas tem nomes e significados diferentes. Sem a opcao `--mlflow`, o `avaliar.py` funciona
como antes e o resultado e identico. O banco `mlflow.db` e local e ignorado pelo Git.

### 9.7 Limitacoes desta reavaliacao

- O Tesseract mudou entre as medicoes, com a atualizacao do sistema de Ubuntu 22.04 para 24.04:
  4.1.1 na linha de base (secao 5) e 5.3.4 nesta reavaliacao. A camada de extracao encontrou 82 de 82 trechos nas duas versoes, e os
  digitalizados acompanham os nativos correspondentes, entao as mudancas de status sao
  atribuidas ao PR #44. A versao do Tesseract passa a ser registrada no MLflow (parametro
  `tesseract`) para que essa variavel fique sempre visivel.
- A regra e escolhida pelo gabarito, entao o filtro por tipologia do PR #44 nao e exercitado
  por esta avaliacao. Avaliar pelo caminho do produto (tipologia detectada pelo parser, como em
  `evaluate_like_product` do `eval_pipeline.py`) fica como proximo passo.
- O campo `cnpj` aparece como nao extraido porque o `avaliar.py` ainda le os campos do
  dicionario `evidence` do motor, e nao do parser adicionado no PR #44, que extrai o CNPJ. E uma
  limitacao da medicao, nao do sistema.
- As demais limitacoes da secao 8 continuam valendo.

## 10. Conjunto de variacoes e limites estatisticos (Issue #58)

### 10.1 Escopo e o que este conjunto NAO e

A issue #58 pede PDFs reais anonimizados (5 CND e 5 CRF). Esses documentos nao estavam
disponiveis no corte da v1.0.0, e a ausencia foi registrada como risco residual aceito na ata
Go/No-Go. Por orientacao do tech lead, esta etapa reutiliza o gerador sintetico para produzir um
segundo conjunto, mais proximo do formato oficial.

**Este conjunto e sintetico.** Ele nao mede OCR sobre documentos reais, nem documentos do
BNDES, que e a motivacao original da #58. O criterio "PDFs reais anonimizados" continua em
aberto e nao deve ser dado como cumprido por este conjunto.

### 10.2 Como reproduzir

```bash
uv run python evals/sintetico/gerar_variacoes.py
uv run python evals/sintetico/validar_gabarito.py --conjunto variacoes
uv run python evals/sintetico/avaliar.py --conjunto variacoes
```

O resultado detalhado vai para `resultados/resultado_variacoes.json`. Com `--mlflow`, a
execucao e registrada no mesmo experimento, com o parametro `conjunto` para separar as rodadas.

### 10.3 Conjunto avaliado

12 documentos ficticios (6 CND Federal e 6 CRF do FGTS). Nomes e CNPJs sao inventados, e os
CNPJs tem digitos verificadores invalidos de proposito, para nunca coincidirem com um real.

| Situacao | Nativo | Digitalizado | Status esperado |
|---|---|---|---|
| valido | 2 (1 CND, 1 CRF) | 3 (1 CND, 2 CRF) | COMPLIANT |
| vencido | 2 (1 CND, 1 CRF) | 1 (CND) | NON_COMPLIANT |
| pendente | 2 (1 CND, 1 CRF) | 0 | NON_COMPLIANT |
| sem validade | 2 (1 CND, 1 CRF) | 0 | MANUAL_REVIEW_REQUIRED |

Diferencas em relacao ao conjunto basico (secao 3):

- Layout reconstruido a partir do formato oficial: orgao emissor, data de emissao, codigo de
  controle (CND) e numero de certificacao (CRF). Deve ser conferido contra um exemplar real.
- A validade da CRF e uma faixa ("Validade: 01/01/2005 a 31/12/2099"), como nas CRF oficiais.
- Os casos sem validade trazem uma data de emissao ou de obtencao da informacao, para verificar
  que ela nao e tratada como validade.
- Duas degradacoes de digitalizacao mais fortes que a do conjunto basico: 150 DPI com 1,5 grau
  e 120 DPI com 1,5 grau, ambas com tinta desbotada e ruido. O ruido usa semente fixa, entao a
  geracao continua deterministica.
- A faixa esperada da CRF vencida ("02/12/2000 a 30/12/2000") esta toda no passado. A da valida
  comeca no passado e termina em 2099, para o resultado nao depender da data de execucao.

### 10.4 Limites estatisticos

Intervalos de confianca de 95% (Clopper-Pearson exato, bilateral) para a taxa real de acerto,
dado o numero de documentos avaliados:

| Documentos (n) | Se acertar todos | Se errar 1 | Taxa de erro possivel com 0 erros (regra dos tres) |
|---|---|---|---|
| 6 (um tipo) | acerto real >= 54% | >= 36% | ate cerca de 50% |
| 12 (este conjunto) | acerto real >= 73% | >= 61% | ate cerca de 25% |
| 22 (conjunto basico) | acerto real >= 85% | >= 77% | ate cerca de 14% |

Como ler: com 12 documentos, mesmo sem nenhum erro, nao e possivel afirmar com 95% de
confianca que a taxa real de acerto passa de cerca de 73%. Por isso **nenhuma meta de precisao
foi definida**: o tamanho do conjunto nao sustenta uma. Os numeros servem para localizar falhas
(formato, extracao, regra), nao para estimar desempenho.

Alem do tamanho, o intervalo e otimista por tres motivos:

- Os documentos nao sao independentes: as 4 digitalizacoes derivam de 3 nativos. A amostra
  efetiva e menor que 12.
- O conjunto e sintetico e foi escrito por quem conhece as regras. Acertar aqui mede
  concordancia com o gabarito, nao robustez diante de documentos reais.
- O intervalo assume amostras independentes de uma mesma populacao, o que nao vale para casos
  construidos de proposito (um por situacao).

### 10.5 Resultados

O ensaio com `avaliar.py --conjunto variacoes`, executado no Docker da v1.1.1 com
Tesseract 5.5.0, reproduziu o resultado registrado na primeira rodada sobre a base
`3870059`.

Classificacao: 8 de 12 casos com o status esperado (nativo 7 de 8; digitalizado 1 de 4).
Os 4 erros sao de custo operacional (documento valido que nao foi aprovado). Nao houve erro
critico: nenhum documento vencido, pendente ou sem validade foi aprovado.

| Caso | Esperado | Obtido | Causa provavel |
|---|---|---|---|
| CRF-VAR-VALIDA-NAT | COMPLIANT | NON_COMPLIANT | validade_lida_errada |
| CRF-VAR-VALIDA-DIG-BAIXA-RES | COMPLIANT | NON_COMPLIANT | validade_lida_errada |
| CND-VAR-VALIDA-DIG-RUIDO | COMPLIANT | MANUAL_REVIEW_REQUIRED | validade_nao_reconhecida |
| CRF-VAR-VALIDA-DIG-RUIDO | COMPLIANT | MANUAL_REVIEW_REQUIRED | validade_nao_reconhecida |

Por situacao: pendente 2 de 2, sem validade 2 de 2, vencido 3 de 3, valido 1 de 5.

Campos:

- `validade`: correta em 5 casos; divergente em 3 (as CRF VALIDA-NAT, VENCIDA-NAT e
  VALIDA-DIG-BAIXA-RES, todas lidas pela data inicial da faixa); nao extraida em 4 (as 2
  pendentes e as 2 digitalizacoes com ruido).
- `tipo_documento`: nao extraido nos mesmos 4 casos.
- `pendencia`: correta em 12 de 12.
- `cnpj`: nao extraido em 12, limitacao da medicao descrita em 9.7.
- Nos casos pendentes, validade e tipo nao sao expostos pelo sistema, embora o status esteja
  certo. O mesmo ocorre nos 4 pendentes do conjunto basico, entao e limite da medicao
  (`avaliar.py` le o que o motor expoe), nao falha de extracao.

Extracao (trechos de evidencia literais): 30 de 30 nos nativos e 7 de 16 nos digitalizados
(82 de 82 no conjunto basico). Por documento: CND-DIG-RUIDO 1 de 4, CRF-DIG-RUIDO 1 de 4,
CND-DIG-BAIXA-RES 1 de 4 e CRF-DIG-BAIXA-RES 4 de 4. A CND-DIG-BAIXA-RES leu validade e
tipo corretamente com apenas 1 trecho literal: a comparacao e literal e penaliza erros de OCR
que nao afetam o campo.

### 10.6 Limitacoes

- Documento sintetico nao exercita OCR real: fontes, carimbos, QR codes e artefatos de
  digitalizacao reais nao estao representados.
- Nao ha caso de CND "positiva com efeitos de negativa". A tipologia aceita essa frase
  (`docs/bndes/document-types.md`), mas a regra `RULE-BNDES-001` exige "CERTIDAO NEGATIVA", e o
  status esperado nao esta definido. Depende de decisao do tech lead.
- As demais limitacoes da secao 8 continuam valendo.

### 10.7 Achados

- **Faixa de validade da CRF (confirmado).** A CRF com validade em faixa e lida pela data
  inicial: 3 casos divergentes, 2 deles erro de status. A CRF-VAR-VENCIDA-NAT acerta o status
  pelo motivo errado (leu 02/12/2000, esperado 30/12/2000). E a falha da secao 6.3, ainda aberta.
- **Sensibilidade ao OCR.** Nas duas digitalizacoes de 150 DPI com ruido nem a validade nem o
  tipo do documento foram reconhecidos (1 de 4 trechos), entao a causa registrada
  (`validade_nao_reconhecida`) e so o primeiro sintoma. Nas de 120 DPI os campos foram lidos.
  A resolucao sozinha nao explica a diferenca, e a causa nao foi isolada.
- **As falhas sao seguras.** Todo erro e de custo operacional, nenhum e critico.
- **O 8 de 12 nao e uma taxa de acerto.** O conjunto tem um caso por situacao, de proposito,
  e concentra 5 documentos validos, onde estao todos os erros.

### 10.8 Reexecução após a correção do CRF

Com o parser de vigência em faixa e a leitura do número de certificação rotulado, o
conjunto de variações passou de 8 para 9 resultados esperados em 12 casos, sem aprovar
documentos vencidos, pendentes ou sem validade. O CRF válido nativo passou a ser
aprovado com a data final da faixa.

Os três PDFs válidos restantes foram encaminhados para revisão humana. Dois scans com
ruído perderam informação suficiente para impedir a leitura confiável. No CRF de baixa
resolução, o OCR preservou a data final, mas o identificador ficou ilegível. O conjunto
básico continuou com 18 resultados esperados em 22. Os dois CRFs válidos desse conjunto
não incluem número de certificação e, após a correção da data, também exigem revisão.

As duas rodadas usam amostras sintéticas e o Tesseract 5.5.0. A issue #58 continua
dependente de CNDs e CRFs reais anonimizados com gabarito.
