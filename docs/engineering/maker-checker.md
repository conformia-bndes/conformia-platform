# Maker-Checker e Guardrails de IA

O LLM só participa da decisão nas regras híbridas e sempre sob o padrão **Maker-Checker**: um
modelo propõe, outro audita e uma verificação determinística confirma a evidência. Qualquer
falha nesse ciclo leva à revisão humana, nunca à aprovação.

Implementação: `backend/app/ai/llm_client.py` (`MakerCheckerValidator`).

---

## 1. Ciclo de avaliação

```mermaid
sequenceDiagram
    autonumber
    participant R as Motor de regras
    participant M as Maker (LLM)
    participant C as Checker (LLM)
    participant G as Verificação de citação

    R->>M: Regra + blocos do documento (até 3.000 caracteres cada, sobreposição de 300; até 20 blocos)
    M-->>R: assessment, citação literal, confiança (campos tipados; o resto é descartado)
    R->>C: Texto do documento + campos tipados da proposta do Maker
    C-->>R: validation, alucinação, evidence_supports_assessment, independent_assessment
    R->>G: A citação do Maker existe no texto e é pertinente ao critério?
    alt Checker aprovou com todos os campos, sem alucinação, status válido, citação encontrada e pertinente, sem termo impeditivo em COMPLIANT
        R-->>R: Status proposto pelo Maker
    else Qualquer outra combinação
        R-->>R: MANUAL_REVIEW_REQUIRED
    end
```

Documento com mais de 20 blocos não é enviado ao LLM: a regra fica em `MANUAL_REVIEW_REQUIRED`
com `error: DOCUMENT_TOO_LONG_FOR_LLM`. Em documentos com vários blocos, a regra só vira
`COMPLIANT` se todos os blocos forem aprovados e nenhum bloco trouxer termo impeditivo.

| Papel | Responsabilidade |
| :-- | :-- |
| **Maker** | Propor `COMPLIANT`, `NON_COMPLIANT` ou `MANUAL_REVIEW_REQUIRED` com a citação literal (`extracted_value`) que fundamenta a proposta |
| **Checker** | Receber o texto e somente os campos tipados e sanitizados da proposta do Maker (`assessment`, `extracted_value` limitado a 500 caracteres, `confidence`), em chamada separada, e avaliar se a proposta é sustentada pelo texto e se há alucinação. Aprovação exige `evidence_supports_assessment` (booleano) e `independent_assessment` (valor do domínio igual ao veredito do Maker); campo ausente = `MANUAL_REVIEW_REQUIRED` |
| **Verificação de citação** | Confirmar de forma determinística que a citação aparece no documento, ignorando caixa, espaços, acentos latinos e cedilha. Letras de outros alfabetos são preservadas. Citação vazia ou com menos de 6 caracteres não fundamenta decisão. Depois, verifica pertinência ao critério da regra |

A confiança final é a média das confianças do Maker e do Checker quando a proposta é aceita, e
zero quando não é.

### 1.1 O que é persistido e devolvido

O texto livre do modelo (`reasoning` do Maker, `critique` do Checker e qualquer outro campo além
dos listados abaixo) não é gravado nem devolvido pela API, pelo laudo, pelo PDF ou pela exportação.
O resultado do Maker-Checker guarda somente campos tipados do modelo, e as chaves de justificativa
recebem texto gerado pelo sistema:

| Chave (evidence / resultado) | Conteúdo persistido |
| :-- | :-- |
| `reasoning` (topo do resultado) | Justificativa calculada pelo sistema: critério atendido ou não atendido, motivo do encaminhamento com código (`GROUNDING_FAILED`, `CHECKER_REJECTED`, `LLM_UNAVAILABLE`, `BUDGET_EXHAUSTED`, `DOCUMENT_TOO_LONG_FOR_LLM`) |
| `findings` da regra | `Avaliacao Maker-Checker: ` seguido da justificativa acima |
| `maker_output` | `assessment` (somente valores do domínio), `extracted_value` (citação literal do Maker), `confidence` numérica e `reasoning` com nota do sistema; `null` quando o LLM não foi executado |
| `checker_output` | `validation`, `hallucination_detected`, `evidence_supports_assessment`, `independent_assessment` tipados, `confidence` e `critique` com nota do sistema |
| `evidence_grounded`, `evidence_related`, `is_verified`, `error` | Flags e código calculados pelo sistema |
| `citations` | Linhas literais e página extraídas do documento |

Compatibilidade: nenhuma chave deixou de existir. `reasoning` e `critique` continuam presentes, com
texto do sistema. Chaves extras devolvidas pelo modelo são descartadas.

---

## 2. Comportamento em falhas (fail-closed)

| Situação | Resultado |
| :-- | :-- |
| `OPENAI_API_KEY` ausente ou erro do provedor (`LLMUnavailableError`) | `MANUAL_REVIEW_REQUIRED`, com `error` igual ao código da falha: `LLM_UNAVAILABLE`, `LLM_TIMEOUT`, `LLM_HTTP_429` ou `LLM_HTTP_5XX` |
| Exceção inesperada no limite do LLM (tipo não previsto) | `MANUAL_REVIEW_REQUIRED`, com `error: LLM_UNAVAILABLE`; somente o tipo da exceção é registrado em log. `SoftTimeLimitExceeded` do worker não é capturado |
| Orçamento de avaliação do documento esgotado antes ou durante a chamada (`LLMBudgetExhaustedError`) | `MANUAL_REVIEW_REQUIRED`, com `error: LLM_BUDGET_EXHAUSTED` na evidência; nenhuma chamada adicional é feita |
| Documento com mais de 20 blocos | `MANUAL_REVIEW_REQUIRED`, com `error: DOCUMENT_TOO_LONG_FOR_LLM`; nenhuma chamada é feita |
| Resposta do Maker ou do Checker que não é JSON válido | `MANUAL_REVIEW_REQUIRED`; o estágio é registrado como `FAILED` com `LLM_INVALID_RESPONSE` |
| Status proposto fora do domínio | `MANUAL_REVIEW_REQUIRED`; o estágio MAKER é registrado como `FAILED` com `LLM_INVALID_RESPONSE` |
| Checker sem `evidence_supports_assessment` ou `independent_assessment` válido | `MANUAL_REVIEW_REQUIRED` (aprovação exige os campos completos) |
| Checker rejeita ou aponta alucinação | `MANUAL_REVIEW_REQUIRED`; o estágio CHECKER é registrado como `FAILED` com `CHECKER_REJECTED` |
| Citação vazia, com menos de 6 caracteres ou inexistente no documento | `MANUAL_REVIEW_REQUIRED` |
| Citação literal existente, mas não pertinente ao critério da regra | `MANUAL_REVIEW_REQUIRED` |
| Documento com termo impeditivo (sem negação) e veredito `COMPLIANT` | `MANUAL_REVIEW_REQUIRED` |

Configuração: `LLM_MODEL` (padrão `gpt-4o-mini`), `LLM_TEMPERATURE` (padrão `0.0`),
`LLM_TIMEOUT_SECONDS` (padrão 30 s, teto por chamada) e `LLM_EVALUATION_BUDGET_SECONDS`
(padrão 420 s, orçamento compartilhado por todas as chamadas de um documento). Os prazos, a ordem
obrigatória entre eles e o comportamento de estouro estão em
[Orçamento de tempo da avaliação LLM](../development/llm-budget.md).

---

## 3. Guardrails do produto

1. **Sem validade legível, sem aprovação.** Certidões fiscais e trabalhistas sem data de validade
   identificada vão para `MANUAL_REVIEW_REQUIRED` antes de qualquer etapa de IA.
2. **O LLM não tem ferramentas.** Ele recebe apenas a regra e um trecho do texto, e devolve JSON.
   Somente a camada de serviços grava no banco.
3. **Revisão humana com segregação de funções.** A decisão final sobre um laudo em revisão é
   proposta por um analista e confirmada por outro (quem propõe não pode confirmar), e fica
   registrada em `review_events` (somente inserção).
4. **Regra nova exige caso de teste.** Toda regra entra com casos no benchmark de
   [avaliação contínua](harness-evals.md), e o CI bloqueia falsos positivos.

---

## 3.1 Provedor de LLM

O cliente fala a API de chat da OpenAI e funciona com qualquer provedor compatível. A escolha é
feita por variáveis de ambiente, sem mudar código: `LLM_BASE_URL`, `LLM_MODEL`,
`OPENAI_API_KEY` (a chave do provedor configurado), `LLM_TIMEOUT_SECONDS` e `LLM_MAX_RETRIES`.
A requisição pede `response_format: json_object`, aceita JSON dentro de cerca de código e repete
a chamada com espera crescente em 429 e 5xx. Sem chave ou com falha, a regra vai para revisão
manual; nunca há resposta simulada.

**Modelo gratuito avaliado (OpenRouter, 13/11/2026).** Cinco modelos gratuitos foram comparados na
regra RULE-BNDES-004 com quatro casos (nada consta, falência decretada, texto ilegível e sem
resultado informado), medindo o veredito final do Maker-Checker:

| Modelo | Resultado | Observação |
| :-- | :-- | :-- |
| `particle-ai/particle-1:free` | 4 de 4 corretos | 5 a 11 s por avaliação; escolhido |
| `nvidia/nemotron-3.5-super-vl:free` | 3 de 4 corretos | ~20 s; decide sem evidência no caso "sem resultado" |
| `openrouter/free` | Checker não aprovou os casos | Maker correto, mas o veredito caiu em revisão manual |
| `inclusionai/ling-3.2-flash:free` | falhou | 115 s no primeiro caso e 429 no segundo |
| `google/gemma-4-31b-it:free`, `gemma-4-26b-a4b-it:free` | indisponíveis | 429 do provedor upstream nas três tentativas |

Limites desta avaliação: quatro casos sintéticos por modelo e uma única rodada. A disponibilidade
dos modelos gratuitos muda e a conta gratuita tem teto diário de requisições. Dados enviados a
modelos gratuitos podem ser retidos pelo provedor: usar apenas documentos sintéticos ou
anonimizados nesse modo.

**Decisão por ambiente e validação reproduzida (Issue #129):**

- **Ambiente de demonstração (05/12/2026):** OpenRouter (`LLM_BASE_URL=https://openrouter.ai/api/v1`,
  `LLM_MODEL=particle-ai/particle-1:free`) com **exclusivamente documentos fictícios** de
  `docs/samples/`. Em nova verificação em 22/11/2026 sobre `RULE-BNDES-004` (com retry automático após
  `HTTP 429`), o ciclo Maker-Checker retornou `COMPLIANT` com confiança `0.96` e citação literal
  verificada no texto para certidão "NADA CONSTA", e degradou para `MANUAL_REVIEW_REQUIRED`
  (`is_verified=False`) quando o Checker detectou extrapolação de regra externa pelo Maker.
  Recomenda-se rotacionar a `OPENAI_API_KEY` de teste antes do uso em ambiente compartilhado.
- **Ambiente de produção (documentos reais):** **proibido** usar tier gratuito público com dados
  reais de proponentes (RNF05 / LGPD). A entrada em produção exige decisão contratual por provedor
  corporativo sem retenção ou modelo auto-hospedado compatível com OpenAI (via `LLM_BASE_URL`).
- **Instruções de configuração:** ver seção 5.1 de [Início Rápido](../development/quickstart.md) e o
  [Roteiro de Demonstração](../planning/demo-script.md).

---

## 4. Harness de desenvolvimento

O mesmo princípio vale para agentes de IA que ajudam a construir o software. As regras ficam
em `AGENTS.md` na raiz do repositório: nada de comandos destrutivos, commits pequenos em
Conventional Commits, validação com testes reais antes de declarar uma tarefa concluída e nenhum
segredo em código, logs ou relatórios. Os hooks do pre-commit e os checks obrigatórios do CI
aplicam essas regras independentemente de quem escreveu o código.
