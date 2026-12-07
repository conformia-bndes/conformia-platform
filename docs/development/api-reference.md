# Referência da API REST (OpenAPI / Swagger)

A API do Conform.IA BNDES segue padrões RESTful, com comunicação via JSON e documentação interativa gerada automaticamente pelo FastAPI.

- **Swagger UI Interativo**: `http://localhost:8000/docs`
- **ReDoc Alternativo**: `http://localhost:8000/redoc`
- **Prefixo Oficial das Rotas**: `/api/v1`

---

## 1. Módulo de Saúde do Sistema (`/health`)

### `GET /api/v1/health`

Endpoint público de sondagem. Retorna apenas o estado geral e o estado de cada dependência
(`healthy` ou `degraded`). Não expõe versão, ambiente nem política de acesso.

**Resposta de Sucesso (`200 OK`):**

```json
{
  "status": "healthy",
  "services": {
    "database": "healthy",
    "redis": "healthy",
    "minio": "healthy"
  }
}
```

**Mudança de contrato (S4):** os campos `app_name`, `version`, `environment`,
`allow_anonymous_access` e `timestamp` deixaram de existir nesta rota pública.

### `GET /api/v1/health/details`

Diagnóstico de configuração. Exige chave pessoal de perfil **ADMIN** (`X-API-Key`).

- `401` sem chave, com chave inválida ou com chave de serviço.
- `403` para perfis `ANALISTA` e `AUDITOR`.

**Resposta de Sucesso (`200 OK`):** os campos de `/health` mais `app_name`, `version`,
`environment`, `allow_anonymous_access` e `timestamp`.

---

## 2. Módulo de Documentos e IDP (`/documents`)

### `POST /api/v1/documents/upload`

Valida a extensão e a estrutura do PDF, guarda o original no MinIO e envia a extração ao worker Celery.

- Envie o campo `file` como `multipart/form-data`. O limite é de 50 MiB e, por padrão, 50 páginas (`MAX_PDF_PAGES`). O corpo total da requisição é limitado por `MAX_REQUEST_BODY_BYTES` (padrão 52 MiB), com `413` acima desse valor.
- O PDF precisa conter `%PDF-` nos primeiros 1024 bytes e `%%EOF` nos últimos 1024 bytes. Caso contrário, `415` com a mensagem fixa `Arquivo fornecido nao e um PDF valido.`
- `Content-Type` aceito: `application/pdf`, `application/x-pdf` ou `application/octet-stream`. Outro valor retorna `422`. O nome do arquivo tem no máximo 255 caracteres (`422` acima disso).
- A chave do objeto no MinIO é `<id>.pdf`, gerada pelo servidor. O nome enviado pelo cliente fica apenas em `original_filename`.
- O parâmetro de consulta `async_process` assume `true`. Use `false` apenas para depuração fora de produção. Em produção, essa opção retorna HTTP `400`.
- Consulte `GET /api/v1/documents/tasks/{task_id}` para acompanhar a fila e `GET /api/v1/documents/{id}` para obter o documento processado.

Campos principais da resposta assíncrona (`201 Created`)

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "task_id": "510e8400-e29b-41d4-a716-446655440001",
  "filename": "cnd_receita_federal.pdf",
  "status": "PROCESSING",
  "file_size": 245760,
  "total_pages": 0,
  "created_at": "2026-09-27T03:50:00Z"
}
```

### `GET /api/v1/documents`

A API filtra os documentos por nome (`search`) e situação (`filter_by`) antes de aplicar
`skip` e `limit` (padrões 0 e 50, máximo de 200 itens por página). A ordenação aceita
`newest` e `oldest`. Cada item concluído traz o estado de revisão. Os contadores em `counts`
abrangem todos os nomes encontrados. Com `active_document_id`, a resposta também contém
a posição e os vizinhos do documento na fila de concluídos sob os mesmos filtros.

### `GET /api/v1/documents/{document_id}/file`

Retorna o PDF original para visualização autenticada. O tipo de resposta é `application/pdf`.

### `GET /api/v1/documents/{document_id}`

Recupera os metadados cadastrais extraídos e o preview textual do documento.

### `GET /api/v1/documents/{document_id}/processing`

Consulta o estado atual do processamento e o resultado detalhado da extração IDP por identificador único (UUID).
Também acessível através dos aliases `/status` e `/extraction`.

- **Parâmetros de Rota**:
  - `document_id`: UUID do documento submetido.

#### Resposta de Sucesso (`200 OK` - Status: `COMPLETED`)

Retorna quando o processamento IDP foi concluído, fornecendo campos tipados e evidências textuais referenciadas por página:

```json
{
  "document_id": "550e8400-e29b-41d4-a716-446655440000",
  "filename": "cnd_receita_federal.pdf",
  "status": "COMPLETED",
  "progress": 1.0,
  "message": "Processamento e extracao concluidos com sucesso.",
  "extraction": {
    "document_type": "CND_FEDERAL",
    "fields": {
      "cnpj": {
        "name": "cnpj",
        "value": "12.345.678/0001-90",
        "raw_value": "12.345.678/0001-90",
        "confidence": 1.0,
        "evidence": {
          "text": "CNPJ: 12.345.678/0001-90",
          "page": 1,
          "confidence": 1.0,
          "bounding_box": null
        }
      },
      "data_validade": {
        "name": "data_validade",
        "value": "2026-12-31",
        "raw_value": "31/12/2026",
        "confidence": 1.0,
        "evidence": {
          "text": "Valida ate: 31/12/2026",
          "page": 1,
          "confidence": 1.0,
          "bounding_box": null
        }
      }
    },
    "evidences": [
      {
        "text": "CERTIDAO NEGATIVA DE DEBITOS RELATIVOS AOS TRIBUTOS FEDERAIS",
        "page": 1,
        "confidence": 1.0,
        "bounding_box": null
      },
      {
        "text": "CNPJ: 12.345.678/0001-90",
        "page": 1,
        "confidence": 1.0,
        "bounding_box": null
      }
    ],
    "total_pages": 1,
    "tables": [],
    "full_text_preview": "REPUBLICA FEDERATIVA DO BRASIL - MINISTERIO DA FAZENDA..."
  },
  "error": null,
  "created_at": "2026-10-12T19:00:00Z",
  "updated_at": "2026-10-12T19:00:05Z"
}
```

#### Resposta em Processamento (`200 OK` - Status: `PROCESSING` ou `PENDING`)

Retorna enquanto o documento está na fila de extração ou sendo processado em background:

```json
{
  "document_id": "550e8400-e29b-41d4-a716-446655440000",
  "filename": "certidao_fgts_crf.pdf",
  "status": "PROCESSING",
  "progress": 0.5,
  "message": "Documento em processamento na esteira de extracao IDP e OCR.",
  "extraction": null,
  "error": null,
  "created_at": "2026-10-12T19:00:00Z",
  "updated_at": "2026-10-12T19:00:02Z"
}
```

#### Resposta em Caso de Falha (`200 OK` - Status: `EXTRACTION_FAILED` ou `FAILED`)

Retorna estrutura detalhada do erro para análise e rastreabilidade:

```json
{
  "document_id": "550e8400-e29b-41d4-a716-446655440000",
  "filename": "arquivo_danificado.pdf",
  "status": "EXTRACTION_FAILED",
  "progress": 0.0,
  "message": "Falha durante o processamento documental.",
  "extraction": null,
  "error": {
    "code": "EXTRACTION_FAILED",
    "message": "Erro ao extrair conteudo do documento: Arquivo corrompido.",
    "details": {
      "stage": "pdfplumber_parsing",
      "error_class": "RuntimeError"
    },
    "timestamp": "2026-10-12T19:00:03Z"
  },
  "created_at": "2026-10-12T19:00:00Z",
  "updated_at": "2026-10-12T19:00:03Z"
}
```

#### Resposta Não Encontrado (`404 Not Found`)

```json
{
  "detail": "Documento nao encontrado."
}
```

---

## 3. Módulo de Conformidade e Regras (`/compliance`)

### `POST /api/v1/compliance/verify/{document_id}`

Executa a avaliação automatizada das regras do checklist BNDES contra o documento ingerido.
Exige chave pessoal de ANALISTA ou ADMIN; a chave de serviço (`API_KEY`) retorna `401`, pois o laudo precisa de autor humano.
Somente as regras da tipologia detectada (`document_type`) são avaliadas; as demais ficam
`NOT_APPLICABLE`. Tipologia não identificada resulta em `MANUAL_REVIEW_REQUIRED` sem regras
avaliadas. O laudo vigente é substituído e cada execução é registrada na trilha de auditoria.

**Resposta (`200 OK`):**

```json
{
  "document_id": "550e8400-e29b-41d4-a716-446655440000",
  "document_filename": "cnd_receita_federal.pdf",
  "document_type": "CND_FEDERAL",
  "overall_status": "COMPLIANT",
  "compliance_score": 1.0,
  "total_rules": 6,
  "evaluated_rules": 1,
  "compliant_rules": 1,
  "checks": [
    {
      "rule_id": "RULE-BNDES-001",
      "rule_title": "Certidão Negativa de Débitos Federais e Dívida Ativa da União",
      "category": "FISCAL",
      "status": "COMPLIANT",
      "confidence_score": 1.0,
      "checker_type": "DETERMINISTIC",
      "findings": "Todos os criterios deterministicos de conformidade foram atendidos.",
      "evidence": {"matched_keywords": ["..."], "validity_date": "31/12/2026"}
    }
  ]
}
```

Status por regra: `COMPLIANT`, `NON_COMPLIANT`, `MANUAL_REVIEW_REQUIRED` (inclui certidão sem
data de validade legível e regra híbrida sem LLM disponível) e `NOT_APPLICABLE`. O
`compliance_score` considera apenas regras aplicáveis.

### `GET /api/v1/compliance/rules`

Retorna todas as regras ativas configuradas no catálogo declarativo JSON Schema do BNDES.

---

### `GET /api/v1/compliance/results/{document_id}/pdf`

Baixa o laudo técnico vigente em PDF. No resultado do documento, selecione **Exportar laudo (PDF)**.
O controle de leitura é o mesmo do resultado em JSON. O backend retorna 404 quando ainda não há
verificação persistida. As regras, citações e decisões humanas vêm do registro vigente.
Os arquivos de origem com auditoria legada sem hash são identificados no laudo.

O mesmo registro produz os mesmos bytes. Uma nova avaliação ou revisão pode mudar o arquivo.
O layout é técnico e aguarda homologação institucional. A exportação não constitui assinatura
digital ou certificação por órgão externo. Caracteres fora da cobertura da fonte aparecem pelo
código Unicode entre colchetes.

#### Homologação do laudo pericial (RF11)

O responsável pelo produto no BNDES pode aprovar o modelo técnico existente ou fornecer um
modelo versionado, em PDF ou formato editável. Registre no aceite da
[#148](https://github.com/conformia-bndes/conformia-platform/issues/148):

| Decisão | O que registrar |
| :-- | :-- |
| Layout institucional | Versão do modelo aprovado, cabeçalho e rodapé, identificação do emissor e elementos visuais obrigatórios. |
| Metadados e recorte | Campos obrigatórios para auditoria externa e quais dados podem ser entregues a TCU/CGU. O modelo técnico inclui identificação do documento, tipologia, datas, hash de origem quando registrado, resultados, citações paginadas e histórico Maker-Checker. |
| Assinatura e carimbo | Dispensa formal ou indicação do padrão exigido, quem assina, em qual etapa e como validar a assinatura ou o carimbo. |

Para conferir o modelo, execute `make smoke` em uma instalação isolada e abra o resultado da
certidão sintética gerada pelo ensaio. Na aplicação, identifique-se como analista de teste e
selecione **Exportar laudo (PDF)**. Confira o formato aprovado, a correspondência entre PDF, JSON
e trilha de revisão e a localização das citações no original. Se houver assinatura ou carimbo
obrigatórios, valide-os com o procedimento aprovado no ambiente de homologação. Registre a
versão ou o SHA testado e o parecer do responsável na issue.

## 4. Revisão Humana Maker-Checker (`/compliance/reviews`)

Decisão humana sobre o laudo automatizado (RF09). Um analista propõe (Maker) e **outro**
analista confirma ou devolve (Checker). Os eventos são append-only e cada um gera um registro
na trilha de auditoria com o identificador do analista.

**Autenticação:** as operações de escrita exigem a chave pessoal de um usuário com perfil
`ANALISTA` em `X-API-Key` (ou `Authorization: Bearer`), em qualquer ambiente. A chave de
serviço (`API_KEY`) e o acesso anônimo de desenvolvimento não podem decidir. Perfis `AUDITOR`
e `ADMIN` apenas consultam.

A chave pessoal tem o formato `<user_id>:<segredo>`. O servidor guarda em `API_USERS` apenas o
hash PBKDF2-HMAC-SHA256 do segredo, com sal próprio (campo `key_hash`); gere a chave e a entrada
com `python backend/scripts/create_api_user.py <user_id> <perfil>`: a chave é gravada em
`<user_id>.key` (permissão só do dono, sem sobrescrever) e não aparece no terminal. O prefixo
`user_id` limita a verificação a um único hash por requisição.

| Método e rota | Função | Respostas de erro |
| :-- | :-- | :-- |
| `GET /api/v1/compliance/reviews/{document_id}` | Estado derivado e histórico | `404` documento |
| `POST /api/v1/compliance/reviews/{document_id}` | Propor `APPROVE`, `REJECT` ou `EXCEPTION` com `justification` (20 a 4000 caracteres) | `401`, `403` perfil, `404`, `409` sem laudo ou proposta pendente, `422` validação ou `APPROVE` de laudo `NON_COMPLIANT` |
| `POST /api/v1/compliance/reviews/{document_id}/{proposal_id}/confirm` | Confirmar proposta de outro analista (`comment`, 10 a 4000) | `403` autor da proposta, `404`, `409` já resolvida |
| `POST /api/v1/compliance/reviews/{document_id}/{proposal_id}/return` | Devolver proposta de outro analista | idem |

**Estados (`state`):** `NO_REVIEW`, `PENDING_CHECK`, `FINAL` (última resolução confirmou),
`RETURNED` (última proposta devolvida; nova proposta permitida). `final_decision` é a decisão
da proposta confirmada mais recente.

```bash
# Analista A propõe
curl -s -X POST http://localhost:8000/api/v1/compliance/reviews/<document_id> \
  -H "X-API-Key: <analista-a>:<segredo>" -H "Content-Type: application/json" \
  -d '{"decision": "APPROVE", "justification": "Validade e CNPJ conferidos contra o original."}'
# Analista B confirma
curl -s -X POST http://localhost:8000/api/v1/compliance/reviews/<document_id>/<proposal_id>/confirm \
  -H "X-API-Key: <analista-b>:<segredo>" -H "Content-Type: application/json" \
  -d '{"comment": "Conferido de forma independente."}'
```

## Carteira e alertas de vencimento (RF14)

Uma chave pessoal ADMIN pode cadastrar uma operação com `PUT /api/v1/portfolio/operations/{reference}`, corpo `{"active":true}`, e vincular ou desvincular uma certidão por `PUT` ou `DELETE` em `/api/v1/portfolio/operations/{reference}/documents/{document_id}`. Use identificadores técnicos de operação. Marque a operação inativa ao encerrar o acompanhamento.

A listagem `GET /api/v1/documents/expiring?active_only=true` separa as certidões de validade indeterminada. O prazo padrão é `EXPIRY_ALERT_DAYS=30` e a data de referência usa Brasília. O POST em `/api/v1/documents/expiring/alerts?active_only=true` registra os alertas no log local com `EXPIRY_CHANNEL=log`. Com `EXPIRY_CHANNEL=smtp`, ele reserva mensagens de documentos da carteira ativa para o destinatário institucional configurado, responde com `queued` e mantém `emitted=0`. A reserva usa documento, validade, estágio e destino.

Configure o relay institucional homologado usando `SMTP_HOST`, `SMTP_PORT`, `SMTP_TLS` (`ssl` ou `starttls`), `SMTP_FROM` e `SMTP_TO`. Para autenticação, forneça `SMTP_USERNAME` e `SMTP_PASSWORD` por gestão de segredos. O transporte valida o certificado TLS. O corpo usa somente o identificador técnico, a validade e o estágio.

Para homologar o canal, o responsável pela operação confirma o relay permitido, o remetente,
uma caixa institucional de teste e o método de autenticação. Se o relay exigir lista de IPs,
solicite a liberação da saída do worker para o host e a porta do relay. Se usar CA privada, a
cadeia de confiança deve estar disponível no contêiner antes do teste.

Em homologação, vincule uma certidão sintética com validade dentro da janela a uma
operação de teste ativa. Aguarde o Beat reservar e despachar o aviso. Confira o estado
`SENT` em `GET /api/v1/portfolio/deliveries`, o evento de auditoria
`EXPIRY_ALERT_SENT` e a chegada de uma única mensagem na caixa aprovada após ciclos
adicionais. Registre o Message-ID ou o protocolo sanitizado, o horário e a confirmação
do destinatário. O estado `SENT` registra o aceite do relay.

Depois de enfileirar e confirmar o destino homologado, o operador pode executar um lote de até vinte mensagens no backend com `docker compose --env-file .env -f infra/docker-compose.yml exec backend python -m app.services.delivery`. O Celery Beat agenda o despacho dos lotes a cada minuto. O comando manual permite antecipar um lote.

Acompanhe a caixa de saída em `GET /api/v1/portfolio/deliveries`. Rejeições temporárias inequívocas permitem até cinco tentativas com espera progressiva. Se o servidor puder ter aceitado a mensagem antes da perda da conexão ou de uma queda do worker, o envio fica em `UNCERTAIN` para conciliação. Um ADMIN consulta o relay pelo Message-ID e usa `POST /api/v1/portfolio/deliveries/{delivery_id}/resolve` com `{"action":"confirm_sent"}` ou `{"action":"retry"}`. Confirmar o aceite do relay exige evidência do provedor; entrega à caixa postal depende do canal SMTP.

## Revalidação periódica da carteira (RF15)

`make up` inicia o serviço `celery-beat`. Em desenvolvimento, produção e GHCR, ele agenda três tarefas nos workers existentes. A cada minuto, os workers reavaliam até `PORTFOLIO_BATCH_SIZE` documentos concluídos de operações ativas e despacham até esse mesmo número de avisos SMTP. A cada quinze minutos, reservam avisos para certidões vencidas ou dentro da janela configurada.

O dia de referência usa `America/Sao_Paulo`. Um bloqueio por documento no PostgreSQL distribui o lote entre workers concorrentes. A chave única documento/dia torna repetíveis os disparos e a recuperação após reinício. O resultado é um snapshot append-only por documento/dia com hash das regras, estado da revisão humana e decisão automática. A revalidação preserva o laudo corrente e as decisões dos analistas.

A cota periódica de chamadas de LLM é zero. A identificação de validade usa o texto e a evidência já extraídos; casos que exigem uma avaliação semântica seguem para revisão manual. Documentos legados com texto extraído e sem campos estruturados passam pelo parser existente. A equipe pode consultar o histórico com `GET /api/v1/portfolio/revalidations?skip=0&limit=50` ou na seção Revalidações da carteira. O comando `make ps` mostra o estado de saúde do processo Beat.

## Fontes governamentais

`GET /api/v1/government` lista a disponibilidade das fontes.
`POST /api/v1/government/{source}/documents/{document_id}` consulta uma fonte
usando o CNPJ extraído de um documento, com chave pessoal de ANALISTA ou ADMIN.

Use `GOVERNMENT_CONNECTOR_MODE=disabled` como padrão. O modo `sandbox` exibe
o retorno identificado de demonstração. O modo `live` exige configuração das
credenciais da RFB ou da CGU em ambiente homologado. Para RFB, configure
`RFB_CND_OAUTH_HOST` e `RFB_CND_PATH` segundo os destinos liberados no
convênio e `RFB_CND_AUTHORIZED_USERS` como um objeto JSON que associa o ID
pessoal de cada analista ao CPF homologado. Guarde esse mapeamento no
gerenciador de segredos. A API valida o vínculo e envia o CPF somente no
cabeçalho oficial da RFB. Uma solicitação pode emitir nova CND e exige
`authorize_issuance=true` a cada envio. Somente ADMIN pode enviar essa flag: ANALISTA recebe `403`. A flag e o perfil do ator ficam na trilha de auditoria (`GOVERNMENT_LOOKUP_REQUESTED`). Falha inesperada do conector retorna `503` com mensagem fixa, e a trilha registra `GOVERNMENT_LOOKUP_RESULT` com `error: connector_unavailable`. O status 7 retoma uma vez a consulta
com a mesma chave do provedor, sem repetir a solicitação inicial. A CGU consulta
CEIS e CNEP. Caixa, TST e Juntas aparecem indisponíveis no modo real até a
implementação de seus contratos conveniados. O status de cada consulta e seu
modo de operação ficam na auditoria. A consulta RFB em modo `live` devolve
`provider_environment` (`homologation` ou `production`) e registra o mesmo campo
nos eventos de solicitação e resultado. Um `request_id` correlaciona os eventos.
CNPJ, CPF, token e resposta bruta ficam fora da trilha.

### O que habilitar por fonte

| Fonte | Acesso e material de integração |
| --- | --- |
| RFB/PGFN · CND | O ponto focal institucional confirma a elegibilidade e o deferimento no Conecta. O gestor indicado assina o Termo de Responsabilidade e gera as chaves com e-CPF ICP-Brasil. A equipe de rede cadastra o IP de saída. O administrador configura no cofre o par de credenciais de cada ambiente e os vínculos dos analistas. Confirme com o provedor os endereços de OAuth e de consulta, a rota liberada e os dados de teste. O produto comercial requer contratação própria, e o adaptador atual usa o contrato Conecta. [Catálogo da CND](https://www.gov.br/conecta/catalogo/apis/consultar-certidao-negativa-de-debito) · [Manual de recepção de dados](https://gerenciador-conecta.readthedocs.io/manual_recebedor_dados.html) · [Serviço comercial](https://www.gov.br/pt-br/servicos/obter-solucao-de-consulta-de-dados-de-certidao-negativa-de-debito-cnd) |
| CGU · CEIS e CNEP | O titular autorizado solicita o token via gov.br e o recebe no e-mail cadastrado. A implantação lê o segredo `CGU_API_KEY` do cofre. Confirme com a instituição quais casos podem ser consultados para validar os dois registros. [Cadastro da chave](https://portaldatransparencia.gov.br/api-de-dados/cadastrar-email) · [OpenAPI da CGU](https://api.portaldatransparencia.gov.br/) |
| CAIXA · CRF/FGTS | A CAIXA publica o portal manual e prevê consulta por convênio. Obtenha a concessão institucional e o contrato técnico específico da consulta de regularidade/CRF, com endpoints, autenticação, estados de negócio e casos de homologação. [Manual da CAIXA, seção 2.5](https://www.caixa.gov.br/Downloads/fgts-manuais-e-cartilhas-operacionais/Manual_de_Regularidade_do_Empregador_v19.pdf#page=8) · [Portal do CRF](https://consulta-crf.caixa.gov.br/consultacrf/pages/consultaEmpregador.jsf) |
| TST · CNDT | O TST publica a emissão e a validação pelo portal. O ponto focal precisa obter do TST a confirmação do canal autorizado de integração, a especificação e as condições de homologação. Se o TST oferecer apenas o portal para o caso de uso, cabe ao responsável do produto aprovar a verificação manual e registrar a mudança de escopo. [Portal da CNDT](https://cndt-certidao.tst.jus.br/) |
| Juntas Comerciais · Registros mercantis | O responsável do produto define as UFs e os atos ou dados a consultar. Para cada fonte, obtenha a anuência da Junta, o credenciamento e o instrumento aplicável. Solicite as rotas, os campos autorizados, a autenticação e os exemplos de homologação. [Acordos de cooperação técnica do MEMP](https://www.gov.br/memp/pt-br/acesso-a-informacao/instrumento-e-parcerias/acordos-de-cooperacao-tecnica-acts) · [Protocolo do DREI](https://www.gov.br/empresas-e-negocios/pt-br/drei/legislacao/protocolo-de-recursos-oficios-e-consultas-ao-drei) |

O fluxo atual de consultas usa CNPJs numéricos. Para homologar a cobertura de CNPJs
alfanuméricos, obtenha a especificação atualizada e um caso autorizado de teste de cada
fonte que usa o identificador. [Comunicado da Receita Federal sobre a primeira emissão](https://www.gov.br/receitafederal/pt-br/assuntos/noticias/2026/julho/receita-federal-gera-o-primeiro-cnpj-em-formato-alfanumerico)

### Evidência de homologação

1. Registre o protocolo de habilitação, os ambientes liberados e o responsável
   por cada fonte. A autorização e o material de acesso devem permanecer no
   ambiente institucional.
2. A equipe de infraestrutura valida o destino e o IP de saída, a política de
   TLS 1.3 (RNF01) e a hospedagem e o processamento no Brasil (RNF05) no ambiente
   de homologação do BNDES.
3. Com os casos autorizados, verifique a observação esperada, a indisponibilidade
   e a revisão humana. Para RFB, cubra a autorização explícita de emissão e, se
   o cenário de teste estiver disponível, a continuação de uma consulta pendente.
   Para a CGU, confira CEIS e CNEP.
4. Registre a fonte, o ambiente, a versão, a data, o `request_id`, o resultado
   sanitizado e o aceite do responsável. Preserve credenciais, documentos e
   respostas integrais fora da issue.
