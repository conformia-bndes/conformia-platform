# Visão Geral do Produto

**Conform.IA BNDES: Plataforma de Intelligent Document Processing para Verificação Automatizada de Conformidade**
_Documento de Direcionamento Estratégico e Técnico_

---

## Parâmetros Fundamentais do Projeto

<div class="grid cards" markdown>

- ### Desafio de Referência

    Consulta Pública BNDES nº 01/2025 — Checklist de Conformidade Cadastral, Fiscal, Trabalhista e Regulatória.

- ### Data de Conclusão

    **27/11/2026** — Milestones M1 a M6 (M7 pós-entrega até 10/12/2026), detalhados no [Plano de Entrega](DELIVERY_PLAN_2026_12_05.md). A data original de 05/12/2026 foi antecipada na auditoria de 23/11/2026.

- ### Modalidade Proposta

    Aplicação conteinerizada em Docker, sem dependência de nuvem estrangeira para o processamento dos documentos (exceto o LLM opcional das regras híbridas).

- ### Público-Alvo
    Analistas de crédito, revisores técnicos, operadores de compliance e auditores institucionais do BNDES.

</div>

---

## 1. Resumo Executivo

O Conform.IA BNDES responde diretamente ao desafio lançado pelo Banco Nacional de Desenvolvimento Econômico e Social (BNDES) na Consulta Pública nº 01/2025. O cerne do problema reside em interpretar automaticamente documentos não estruturados apresentados por empresas proponentes e confrontar informações com normativos internos, bases governamentais e sistemas legados de TI.

A solução adota uma arquitetura de **Intelligent Document Processing (IDP)**, combinando ingestão documental via S3, análise vetorial nativa e OCR Tesseract, motor de regras declarativo em JSON Schema, orquestração de IA sob o padrão **Maker-Checker**, interface de revisão humana (Human-in-the-Loop) e trilha de auditoria append-only imutável.

### Objetivos Estratégicos

1. **Menos conferência manual**: Automatizar a verificação das certidões mais frequentes e deixar ao analista apenas os casos com dúvida.
2. **Nenhuma aprovação indevida**: Tolerância zero a falsos positivos em certidões inválidas ou com pendências, verificada no CI.
3. **Auditabilidade Integral**: Assegurar que qualquer laudo de conformidade seja rastreável perante órgãos de controle (TCU, CGU).
4. **Governança Agent-First**: Integrar práticas de Harness Engineering para desenvolvimento seguro e verificável assistido por IA.

---

## 2. Estrutura Modular do Planejamento

Para aprofundar, siga para os capítulos:

<div class="grid cards" markdown>

- ### [Requisitos e Escopo](requirements.md)

    Requisitos funcionais RF01 a RF15, requisitos não funcionais e jornada do analista.

- ### [Arquitetura](../architecture/overview.md)

    Serviços, fluxo de processamento, separação entre regras e IA e modelo de dados.

- ### [Plano de Entrega](DELIVERY_PLAN_2026_12_05.md)

    Escopo do MVP, caminho crítico, cronograma até 27/11/2026 (antes 05/12/2026) e critérios de Go/No-Go.

- ### [Segurança, LGPD e Auditoria](governance-security.md)

    Controles implementados, trilha de auditoria, riscos e pendências para produção.

- ### [Maker-Checker e Guardrails](../engineering/maker-checker.md)

    Como a IA participa da decisão sem poder aprovar sozinha.

</div>

---

## 3. Premissas e Delimitação de Escopo

O edital oficial da Consulta Pública nº 01/2025 não disponibiliza amostras de documentos sigilosos de clientes do BNDES, contratos de APIs internas ou regras de negócio confidenciais.

Por essa razão, o MVP opera com **documentos sintéticos fidedignos e bases simuladas**, mantendo interfaces e adaptadores rigorosamente tipados para que a conexão com sistemas legados do BNDES ocorra de forma transparente na fase de implantação institucional.


## Entrega pós-MVP e aceite institucional

A integração em `dev` exige aprovação dos checks aplicáveis de cada pull request.
A promoção a `main` é o marco para publicação da documentação no GitHub Pages e
para a abertura do PR de versão. A tag criada pela release-please referencia o
SHA validado pelo gate do CD antes da publicação das imagens no GHCR.

| Requisito | Pull request técnico | Evidência necessária para o aceite |
| --- | --- | --- |
| Acervo de PDFs e OCR | [#231](https://github.com/conformia-bndes/conformia-platform/pull/231) | Cinco CND e cinco CRF distintas, com autorização de uso, anonimização revisada, gabarito e relatório de execução. |
| Laudo PDF | [#234](https://github.com/conformia-bndes/conformia-platform/pull/234) | Layout, metadados obrigatórios e decisão sobre assinatura aprovados pelo responsável do produto. |
| Indicadores | [#233](https://github.com/conformia-bndes/conformia-platform/pull/233) | Definição de representatividade do acervo real pelo responsável, importação dos agregados e conferência dos indicadores com a origem. |
| Fontes governamentais | [#235](https://github.com/conformia-bndes/conformia-platform/pull/235) | Convênio e validação por fonte, incluindo Caixa, TST e a abrangência das Juntas por UF. |
| Alertas da carteira | [#224](https://github.com/conformia-bndes/conformia-platform/pull/224) | Na v1.1.2, o Beat e o worker enviaram uma única mensagem por TLS a um relay local de teste e registraram `SENT` e a auditoria. Falta repetir o [roteiro RF14](../development/api-reference.md#carteira-e-alertas-de-vencimento-rf14) com a caixa institucional aprovada e confirmar o recebimento. |
| Revalidação periódica | [#232](https://github.com/conformia-bndes/conformia-platform/pull/232) | Revalidação da carteira ativa, corrida concorrente, reentrega, preservação das decisões anteriores e orçamento documentado. |

Para solicitar um documento público preexistente do BNDES, consulte o
[Serviço de Informação ao Cidadão](https://www.bndes.gov.br/wps/portal/site/home/acesso-a-informacao/acesso-a-informacao-servico-informacao-cidadao-sic/).
A instituição deve autorizar o uso ou fornecer diretamente as amostras anonimizadas.
Para a CND, o responsável do órgão acompanha a
[adesão ao Conecta gov.br](https://www.gov.br/conecta/catalogo/apis/consultar-certidao-negativa-de-debito).
Registre protocolos e resultados sanitizados nas issues correspondentes. Guarde
originais restritos e o material de autenticação fora do repositório.

### Conferência da versão publicada

- Confirme o SHA de `main`, o `CI OK`, a tag e a publicação das duas imagens.
- Configure o ambiente a partir do guia de [DevOps](../development/devops.md) e aplique o Compose base, o override de produção e o override do GHCR para a tag aprovada.
- Execute o smoke, verifique a fila de processamento, os snapshots da carteira e o endpoint de saúde pela origem do frontend. Registre os digests das duas imagens e a URL do Pages.
- Trate o benchmark sintético e o sandbox como evidências de desenvolvimento. As evidências institucionais ficam registradas por requisito.
