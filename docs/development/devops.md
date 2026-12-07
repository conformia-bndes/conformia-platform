# DevOps: Fluxo de Entrega e Operação

Como o código sai da máquina do desenvolvedor e chega à demonstração, com quais verificações
em cada etapa e como voltar atrás quando algo falha.

!!! info "Resumo"
    `feature/*` → PR para **`dev`** (integração) → PR de promoção para **`main`** →
    release-please abre o PR de versão → merge gera a tag `vX.Y.Z` e o GitHub Release.

---

## 1. Fluxo de branches

| Branch | Papel | Proteção |
| :-- | :-- | :-- |
| `main` | Versão estável e demonstrável; origem das releases | Ruleset `main-protection`: PR com 1 aprovação (descartada a cada novo push; quem fez o último push não aprova), branch atualizada e check **CI OK** verde, sem push forçado nem exclusão. Bypass do time `maintainers` |
| `dev` | Integração contínua do time | Ruleset `dev-protection`: PR obrigatório e check **CI OK** verde, sem push forçado nem exclusão. O time `maintainers` só ignora as regras ao mergear PRs: ninguém apaga `dev` nem faz push direto |
| `feat/*`, `fix/*`, `chore/*`, `docs/*` | Trabalho de uma issue | Abertas a partir de `dev` |

**Regras práticas**

1. Toda mudança começa em uma issue do [Project do MVP](https://github.com/orgs/conformia-bndes/projects/2).
2. O título do PR segue **Conventional Commits** (`feat:`, `fix:`, `docs:`, `sec:`...). O workflow
   `pr-title.yml` valida o título; o release-please usa os tipos para gerar o CHANGELOG.
3. PRs empilhados são permitidos: a base é o PR anterior e muda para `dev` após o merge dele.
4. Dependabot abre PRs em `dev`, com atualizações minor e patch agrupadas.

---

## 2. Pipelines (GitHub Actions)

O `ci.yml` é só o orquestrador. Cada área é um **workflow reutilizável** com estágios explícitos
(`needs`), e as áreas são independentes entre si. Back e front seguem o mesmo roteiro:
**lint, build, test e deploy**; o deploy não roda no CI de PR, só na release (seção abaixo).
Os jobs de uma área **não esperam uns pelos outros**: os testes operam sobre o código-fonte e não
dependem do build da imagem, então encadear só alongaria o caminho crítico. Os estágios são
lógicos (o que cada job verifica), e o tempo total é o do job mais lento.
O job **CI OK** consolida as áreas e é o único check obrigatório nos rulesets: área pulada (sem
mudança) aprova; falha ou cancelamento bloqueia o merge.

```mermaid
flowchart LR
    changes["Changes"] --> Backend & Frontend & Infra & docs
    subgraph Repo
        rc["Checks<br/>higiene + gitleaks"]
    end
    subgraph Backend
        direction LR
        bl["Lint<br/>black, flake8"]
        bb["Build<br/>imagem + Trivy"]
        bt["Test<br/>3.11 (+3.12 em push)"]
        be["Evals<br/>gate de regressão"]
        bf["Fuzz"]
        bs["Security<br/>pip-audit"]
    end
    subgraph Frontend
        direction LR
        fl["Lint<br/>ESLint, tsc"]
        fb["Build<br/>Vite + imagem + Trivy"]
        ft["Test<br/>Vitest"]
        fs["Security<br/>npm audit"]
    end
    subgraph Infra
        direction LR
        il["Lint<br/>workflows, compose, hadolint"]
        im["Stack<br/>smoke, contrato, carga, resiliência"]
    end
    Repo --> ok["CI OK"]
    Backend --> ok
    Frontend --> ok
    Infra --> ok
    docs["Docs<br/>build estrito"] --> ok
    ok -.->|release criada| cd["CD: Deploy<br/>imagens no GHCR"]
```

Dentro de uma área e entre áreas, tudo roda em paralelo; só o CI OK espera por todas.
**Matriz de Python:** em PR roda só o 3.11 (o do produto); o 3.12 entra em push para `main`/`dev`,
na execução semanal e quando mudam `pyproject.toml`, `uv.lock` ou os workflows.
O filtro por caminho (job `changes`) pula as áreas que o PR não toca; em push para `main`/`dev`,
execução manual e na execução semanal (segunda, 06:00 UTC) tudo roda.

| Área | Estágios | O que garante |
| :-- | :-- | :-- |
| Repo | Checks | Hooks de higiene do pre-commit (YAML, JSON, chaves privadas, espaços) e gitleaks no histórico completo |
| Backend | Lint, Security, Build, Test (matriz), Evals, Fuzz | black e flake8; pip-audit; build da imagem de produção com scan do Trivy; pytest com cobertura em Python 3.11 (produto) e 3.12; benchmark de regras com gate de regressão; fuzzing Atheris de 60 s |
| Frontend | Lint, Security, Build, Test | ESLint e typecheck; npm audit; build do bundle e da imagem de produção (nginx) com scan do Trivy; Vitest |
| Infra | Lint, Stack | estrutura dos workflows, actionlint, hadolint e `docker-compose.yml`; stack completa em Docker Compose com smoke (upload → fila → worker), fuzz de contrato da API, carga e resiliência |
| Docs | Docs | `mkdocs build --strict` com a verificação do site |

### Deploy (CD)

A imagem do frontend encaminha `/api/` ao serviço `backend` pela rede do Compose.
O navegador usa a mesma origem do frontend no perfil de produção.

A imagem já inclui versões gzip dos arquivos JavaScript, CSS e SVG gerados pelo Vite. O
Nginx seleciona a versão compatível com `Accept-Encoding` e envia `Vary: Accept-Encoding`.
O HTML é revalidado a cada acesso. Os arquivos com hash usam cache imutável de um ano,
e um arquivo ausente em `/assets/` recebe HTTP `404` sem cache imutável.

O estágio de deploy é o `cd.yml`. Quando você mergeia o PR de release do release-please, o
`release-please.yml` cria a tag `vX.Y.Z` e chama o CD, que constrói as imagens de produção do
backend (`target: runtime`) e do frontend (`target: production`, Nginx na porta `8080`) **a partir
da tag** e as publica no GitHub Container Registry:

| Imagem | Tags | Visibilidade |
| :-- | :-- | :-- |
| `ghcr.io/conformia-bndes/conformia-platform/backend` | `vX.Y.Z`, `latest` | Definida no pacote |
| `ghcr.io/conformia-bndes/conformia-platform/frontend` | `vX.Y.Z`, `latest` | Definida no pacote |

As imagens saem com provenance SLSA (`mode=max`) e SBOM anexados, rótulos OCI de origem, commit e
versão, e passam por validação em contêiner durante o próprio job (`import app.main` no backend e
resposta HTTP no Nginx do frontend). A chamada vem do `release-please.yml` porque tags criadas com
o `GITHUB_TOKEN` não disparam outros workflows.

**Validação pré-release (`workflow_dispatch` com `push=false` e gate de CI)**

Antes de publicar uma release ou ao alterar os `Dockerfile`s/`cd.yml`, execute **Actions → CD →
Run workflow** informando `tag=v1.0.0-rc.1` (ou a tag alvo), `push=false` e `verify_ci=true`
(padrão). O job `Gate de CI da tag` (`verify-ci`, via `scripts/verify_release_ci.py`) consulta a
API de check-runs do GitHub e **bloqueia o workflow se o check `CI OK` do SHA exato da tag não
estiver verde (`conclusion == "success"`)**. Com `push=true`, esse gate é obrigatório e não pode
ser desativado. Em seguida, os dois jobs da matriz (`Deploy (backend)` e `Deploy (frontend)`)
constroem as imagens com provenance e SBOM, carregam a imagem localmente no runner e validam a
inicialização do contêiner sem publicar no registro.

**Visibilidade dos pacotes no GHCR**

No GitHub Container Registry, novos pacotes **nascem privados por padrão** na primeira publicação
feita com `GITHUB_TOKEN`. A visibilidade do repositório não muda a dos pacotes. A versão
`v1.0.0` foi verificada com os dois pacotes privados. Enquanto estiverem privados, autentique
o Docker no GHCR com uma conta que tenha permissão de leitura do pacote e um token com
`read:packages`.

Para permitir pull anônimo, o responsável pelo pacote precisa autorizar e mudar sua
visibilidade para **Public** em **Package settings → Danger Zone → Change visibility**.
Verifique as duas imagens com `docker pull` em uma sessão sem credenciais antes de
registrar o critério de distribuição pública como concluído.

**Subindo as imagens publicadas com Docker Compose (frontend na porta 8080)**

O arquivo `infra/docker-compose.ghcr.yml` substitui o build local pelas imagens publicadas no GHCR,
remove os bind-mounts de código-fonte e o `--reload`, e expõe o frontend de produção (Nginx como
usuário não-root `101`) na porta **`8080`**, somente em `127.0.0.1` (o proxy de borda com TLS fica
na frente). PostgreSQL, Redis e MinIO não publicam portas no host:

```bash
make env
IMAGE_TAG=v0.3.0 docker compose --env-file .env \
  -f infra/docker-compose.yml \
  -f infra/docker-compose.ghcr.yml pull
IMAGE_TAG=v0.3.0 docker compose --env-file .env \
  -f infra/docker-compose.yml \
  -f infra/docker-compose.ghcr.yml up -d --wait
```

### Demonstração pública no Firebase Spark

A pasta `demo/` contém a demonstração estática. Ela permite avaliar certificados sintéticos,
conferir evidências e praticar a revisão Maker-Checker no navegador. A operação completa usa o
perfil Docker desta página, com API, OCR, fila e banco. Use apenas documentos sintéticos na demo.

O projeto `conformia-demo-publica` usa Firebase Hosting no plano Spark com faturamento desativado.
Antes de publicar, confirme `billingEnabled=False` em `gcloud billing projects describe conformia-demo-publica`.
Com acesso ao projeto, publique a partir da raiz do repositório:

```bash
npx firebase-tools@15.37.0 deploy --only hosting --project conformia-demo-publica
```

[Demonstração pública](https://conformia-demo-publica.web.app/) · [Cotas do Firebase Hosting](https://firebase.google.com/docs/hosting/usage-quotas-pricing)

### Relatórios de qualidade

Cada área publica artefatos `relatorio-*` (retenção de 30 dias): resultados de testes (JUnit),
cobertura (XML), benchmark de regras, estatísticas do fuzzing e auditorias de dependências. A
cobertura e o gate de regressão dos evals também aparecem no resumo de cada execução do CI.

O `docs.yml` é chamado pelo `ci.yml` (estágio de publicação) em push para `main`, depois do
`CI OK` verde e na mesma execução: o checkout é o do próprio commit e os artefatos são os desta
execução, sem checkout de SHA vindo de outro workflow. Ele baixa esses artefatos e o
hook `docs_hooks/relatorios.py` monta a página [Relatórios de Qualidade](../relatorios/index.md)
do site. Localmente, `make reports` gera os mesmos arquivos em `reports/` e `make docs` os exibe.
A publicação só acontece a partir de push em `main`, nunca de PR.

### Evitar CI quebrado por erro de estrutura

Os métodos de teste, o que cada um já encontrou e os números de desempenho estão em
[Testes e Robustez](../engineering/testing.md).

O job Infra / Lint roda `scripts/check_workflows.py` quando os workflows mudam. Ele confere o
que derruba o CI inteiro sem criar nenhum job: YAML válido com `jobs`, `needs` apontando para
jobs que existem, `uses` locais para arquivos com `workflow_call` e `with` compatível com os
inputs declarados. O actionlint complementa com a análise de expressões e das actions.

Outros workflows:

| Workflow | Gatilho | O que garante |
| :-- | :-- | :-- |
| `pr-title.yml` | abertura e edição de PR | Título do PR em Conventional Commits |
| `codeql.yml` | push, PR e semanal | Análise estática de segurança (Python, TypeScript e os próprios workflows) |
| `scorecard.yml` | push em `main` e semanal | OpenSSF Scorecard: práticas de segurança da cadeia de suprimentos |
| `release-please.yml` | push em `main` | PR de release com versão semântica e CHANGELOG; ao mergear o PR, cria a tag e chama o CD. Para o PR de release também disparar CI e CodeQL, configure um GitHub App (variável `RELEASE_APP_ID` e segredo `RELEASE_APP_PRIVATE_KEY`) ou, alternativamente, o segredo `RELEASE_PLEASE_TOKEN` (PAT); sem eles usa o token padrão, que não dispara outros workflows |
| `cd.yml` | release criada ou manual | Build e publicação das imagens de produção no GHCR (ver Deploy) |
| `docs.yml` | chamado pelo CI em push para `main`, ou manual em `main` | Publicação desta documentação, com os relatórios de qualidade, no GitHub Pages (artefato, sem branch `gh-pages`) |
| `llm-evals.yml` | manual | Testes do Maker-Checker com LLM real (promptfoo); consome créditos |

**Cadeia de suprimentos.** Todas as actions são fixadas por SHA de commit (com a versão em
comentário), as imagens Docker por digest e o binário do gitleaks por checksum. Cada workflow
declara permissões mínimas (`contents: read` por padrão). O Dependabot atualiza SHAs, digests e
o `uv.lock` em PRs agrupados para `dev`.

**Acrescentar um check.** Crie o job no workflow da área (`ci-<área>.yml`); o gate da área e o
**CI OK** já o consideram. Nenhuma regra de branch precisa ser alterada.

!!! warning "Permissão necessária para o release-please"
    O release-please abre PRs com o `GITHUB_TOKEN`. Em **Settings → Actions → General**, a opção
    *Allow GitHub Actions to create and approve pull requests* precisa estar habilitada (na
    organização e no repositório).

---

## 3. Verificações locais antes do push

```bash
make hooks        # uma vez por clone: instala os hooks pre-commit
make lint         # flake8, black e ESLint
make test         # pytest e Vitest
make eval         # benchmark de regras (0 falsos positivos obrigatório)
make docs-build   # documentação em modo estrito
```

Os hooks rodam black e flake8 com as versões do `uv.lock` (as mesmas do CI), além de gitleaks,
detecção de chaves privadas e validação de YAML/JSON.

---

## 4. Ambientes e configuração

| Ambiente | Como sobe | Observações |
| :-- | :-- | :-- |
| Local | `make up` + `make smoke` | `.env` gerado por `make env` com segredos aleatórios; nada versionado |
| CI | Serviços efêmeros do GitHub Actions | `.env` gerado a cada execução |
| Demonstração / Produção | `docker compose --env-file .env -f infra/docker-compose.yml -f infra/docker-compose.prod.yml up -d --wait` | Sem `--reload`, com `WEB_CONCURRENCY`, `CELERY_CONCURRENCY`, pool de conexões e frontend Nginx na porta `8080`; PostgreSQL, Redis e MinIO **sem portas publicadas no host** |

#### Bindings publicados por perfil

Os bindings abaixo foram conferidos com `docker compose config` (sem segredos impressos). A
coluna **Bind** é o endereço do host em que a porta é publicada.

| Perfil (arquivos `-f`) | Serviço | Porta | Bind |
| :-- | :-- | :-- | :-- |
| Desenvolvimento (`docker-compose.yml`) | postgres, redis, minio, backend, frontend | 5432, 6380, 9000/9001, 8000, 5173 | `0.0.0.0` (todas as interfaces; perfil de depuração local, não usado na demo) |
| Demonstração (`+ docker-compose.demo-isolated.yml`) | postgres, redis, minio, backend, frontend | 5432, 6380, 9000/9001, 8000, 5173 | `127.0.0.1` |
| Produção (`+ docker-compose.prod.yml`) | backend, frontend | 8000, 8080 | `127.0.0.1` |
| Produção (`+ docker-compose.prod.yml`) | postgres, redis, minio | nenhuma | sem porta publicada |
| GHCR (`+ docker-compose.ghcr.yml`) | backend, frontend | 8000, 8080 | `127.0.0.1` |
| GHCR (`+ docker-compose.ghcr.yml`) | postgres, redis, minio | nenhuma | sem porta publicada |

Portas em `127.0.0.1` são alcançáveis só pela própria máquina. Para expor fora dela, a borda
(proxy com TLS, ver a seção de TLS 1.3 abaixo) é o ponto de entrada; não altere o bind para `0.0.0.0`.

#### Origem da API e limite de taxa (`infra/nginx.conf`)

- A imagem de produção do frontend é construída sem `VITE_API_URL`: a API é relativa (`/api/`,
  roteada pelo Nginx para o backend), e `connect-src 'self'` basta. `VITE_API_URL` só afeta o build
  (o Vite embute o valor no bundle); ele não muda a CSP em tempo de execução.
- Se a API for servida em outra origem, troque `connect-src 'self'` pela origem exata (por exemplo
  `https://api.exemplo.gov.br`), gere a imagem novamente e valide a CSP no navegador. Não use
  curingas (`http:`, `https:`), porque elas permitem enviar dados a qualquer host.
- `/api/` tem limite de 10 requisições por segundo por IP, com rajada de 20; o excesso recebe `429`.
  Atrás de um proxy de borda, o IP visto pelo Nginx é o do proxy: antes de usar essa zona em
  produção, configure a origem real do cliente (`set_real_ip_from` e `real_ip_header`) no proxy
  e no Nginx, ou todos os usuários dividirão o mesmo limite.

### Isolamento dos serviços de dados e autenticação do Redis (#164)

| Item | Desenvolvimento (`docker-compose.yml`) | Produção (`+ docker-compose.prod.yml`) |
| :-- | :-- | :-- |
| PostgreSQL `5432`, Redis `6380`, MinIO `9000`/`9001` | Publicados no host para depuração | `ports: !reset []`: acessíveis só pela rede interna `conformia-net` |
| Autenticação do Redis | `requirepass` com `REDIS_PASSWORD` | Igual |
| Imagem do Redis | Fixada por digest (`redis:7-alpine@sha256:...`) | Igual |

- `REDIS_PASSWORD` vem do `.env` (gerado por `make env`, nunca versionado) e entra em `REDIS_URL`,
  `CELERY_BROKER_URL` e `CELERY_RESULT_BACKEND`. Em um `.env` criado antes desta mudança, rode
  `bash scripts/setup-env.sh --sync` para acrescentar a variável sem trocar as demais senhas.
- O job **Infra / Stack** confirma que `redis-cli ping` sem senha responde `NOAUTH`, e o job
  **Infra / Lint** valida `docker compose config` do perfil de produção.
- Para inspecionar o banco em produção, use `docker compose exec postgres psql ...` em vez de
  publicar a porta.
- A tarefa Celery `process_document` não confia no caminho recebido pelo broker: `file_path` precisa
  estar dentro de `UPLOAD_DIR` e pertencer ao `document_id`, e o `object_name` do MinIO é derivado
  do documento persistido.
- Fora do escopo do repositório (não verificado): regras de firewall/NAT do host.

### Concorrência, Pool de Conexões e Limites de Recursos

O `infra/docker-compose.yml` define limites explícitos de CPU e memória (`deploy.resources.limits`) para `backend`, `worker` e `frontend`, além de parametrizar a concorrência da API e do Celery:

| Variável | Padrão | Papel |
| :-- | :-- | :-- |
| `WEB_CONCURRENCY` | `2` | Processos do `uvicorn` por réplica no perfil de produção (`infra/docker-compose.prod.yml`, sem `--reload`) |
| `CELERY_CONCURRENCY` | `2` | Processos concorrentes do worker Celery (`--concurrency=${CELERY_CONCURRENCY:-2}`) |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `5` | Pool de conexões SQLAlchemy **por processo**; total máximo = `(WEB_CONCURRENCY + CELERY_CONCURRENCY) x (DB_POOL_SIZE + DB_MAX_OVERFLOW)` (40 conexões no padrão, abaixo do `max_connections=100` do PostgreSQL) |
| `BACKEND_CPU_LIMIT` / `BACKEND_MEMORY_LIMIT` | `2.0` / `1024M` | Limite de recursos do contêiner `backend` |
| `WORKER_CPU_LIMIT` / `WORKER_MEMORY_LIMIT` | `2.0` / `2048M` | Limite de recursos do contêiner `worker` (dimensionado para ~900 MB por processo OCR) |
| `FRONTEND_CPU_LIMIT` / `FRONTEND_MEMORY_LIMIT` | `1.0` / `512M` | Limite de recursos do contêiner `frontend` |
| `MAX_PDF_PAGES` | `50` | Limite máximo de páginas por PDF aceito no upload (HTTP `413`) e antes do OCR no extrator |
| `PROCESSING_TIMEOUT_SECONDS` | `900` | Prazo máximo (em segundos) para um documento permanecer em `PROCESSING` antes de expirar para `EXTRACTION_FAILED` |

!!! danger "Antes da demonstração"
    O `.env` gerado por `make env` vem do perfil de desenvolvimento local (`ENVIRONMENT=development`,
    `DEBUG=True`, `ALLOW_ANONYMOUS_ACCESS=true`), que aceita requisições sem chave (exceto a
    revisão humana). No ambiente de demonstração, ajuste esses três valores
    (`ENVIRONMENT=production`, `DEBUG=False`, `ALLOW_ANONYMOUS_ACCESS=false`) e cadastre os
    analistas em `API_USERS` (`python backend/scripts/create_api_user.py <user_id> ANALISTA`).
    Em `production`, a aplicação recusa iniciar com `DEBUG` ou acesso anônimo ativos e oculta
    a documentação interativa (`/docs`, `/redoc` e `/api/v1/openapi.json` retornam HTTP 404).

### Runbook: Documentação Interativa da API e Terminação TLS 1.3 (#172 / RNF01)

#### 1. Ocultação de `/docs`, `/redoc` e `/api/v1/openapi.json` em Produção (AUD-18b)

- **Decisão registrada:** com `ENVIRONMENT=production`, a fábrica `create_app()` em `backend/app/main.py` define `docs_url=None`, `redoc_url=None` e `openapi_url=None` (além de bloqueio em middleware HTTP retornando `404 Not Found` para `/docs`, `/redoc` e `/api/v1/openapi.json`).
- **Ambientes de desenvolvimento e CI (`development` e `test`):** os três endpoints permanecem ativos (`200 OK`), garantindo que a etapa **Fuzz de contrato da API (Schemathesis)** do workflow `ci-infra.yml` continue consumindo `http://127.0.0.1:8000/api/v1/openapi.json`.

#### 2. Localização e Administração da Terminação TLS 1.3 (AUD-18c / RNF01)

O Nginx interno do contêiner `frontend` (`infra/nginx.conf`) escuta somente HTTP na porta `8080` sem privilégio (`UID 101`) e não realiza terminação TLS. A terminação TLS 1.3 (requisito **RNF01**) ocorre na camada de borda externa conforme a topologia de cada ambiente:

| Ambiente / Superfície | Onde termina o TLS 1.3 | Quem administra | Destino interno (upstream) |
| :-- | :-- | :-- | :-- |
| **Portal de Documentação e Relatórios de Qualidade** (`https://conformia-bndes.github.io/conformia-platform/`) | Proxy/CDN de borda gerenciado do GitHub Pages (Fastly / certificado Let's Encrypt `CN=*.github.io` na porta `443/tcp`) | Time `@conformia-bndes/maintainers` (Tech Lead: `pedrohpsantos`) | Artefato estático publicado pelo workflow `docs.yml` |
| **Implantação / Demonstração Remota da Aplicação** (`docker-compose.yml` + `docker-compose.prod.yml`) | Proxy reverso / balanceador de borda externo do host ou nuvem (Nginx/Caddy/ALB na porta `443/tcp` com `ssl_protocols TLSv1.3;`) | Time `@conformia-bndes/devops` (`pedrohpsantos`, `arthurmgl99`) | `http://127.0.0.1:8080` (SPA) e `http://127.0.0.1:8000` (API FastAPI) |
| **Demonstração Local em Estação Única** ([Roteiro de Demonstração](../planning/demo-script.md)) | Sem tráfego em rede externa; comunicação restrita à interface de loopback (`127.0.0.1:8080` e `127.0.0.1:8000`) | Operador da estação / `@conformia-bndes/devops` | `127.0.0.1` (loopback local) |

#### 3. Procedimento de Verificação e Evidência (`openssl s_client`)

Para comprovar a negociação estrita de **TLS 1.3** em qualquer endpoint publicado na porta `443`:

```bash
openssl s_client -connect <host>:443 -servername <host> -tls1_3 </dev/null
```

Critérios de aprovação na saída do comando:

- `Protocol  : TLSv1.3` (ou `New, TLSv1.3, Cipher is TLS_AES_...`);
- `Verify return code: 0 (ok)`.

Evidência coletada contra o endpoint público publicado do projeto (`conformia-bndes.github.io:443`, sem segredos ou tickets de sessão):

```text
$ openssl s_client -connect conformia-bndes.github.io:443 -servername conformia-bndes.github.io -tls1_3 </dev/null
CONNECTED(0000019C)
depth=3 C=US, O=Internet Security Research Group, CN=ISRG Root X1
verify return:1
depth=2 C=US, O=ISRG, CN=Root YR
verify return:1
depth=1 C=US, O=Let's Encrypt, CN=YR1
verify return:1
depth=0 CN=*.github.io
verify return:1
---
Certificate chain
 0 s:CN=*.github.io
   i:C=US, O=Let's Encrypt, CN=YR1
   a:PKEY: RSA, 2048 (bit); sigalg: sha256WithRSAEncryption
   v:NotBefore: Sep 30 23:44:46 2026 GMT; NotAfter: Dec 29 23:44:45 2026 GMT
---
No client certificate CA names sent
Peer signing digest: SHA256
Peer signature type: rsa_pss_rsae_sha256
Negotiated TLS1.3 group: X25519MLKEM768
---
SSL handshake has read 5772 bytes and written 1556 bytes
Verification: OK
---
New, TLSv1.3, Cipher is TLS_AES_128_GCM_SHA256
Protocol: TLSv1.3
Server public key is 2048 bit
This TLS version forbids renegotiation.
Compression: NONE
Expansion: NONE
Verify return code: 0 (ok)
```

---

## 5. Runbook Reproduzível de Release e Rollback

**Runbook Reproduzível de Release**

1. **Conferir PRs e qualidade em `dev`:** garantir `gh pr list --state open` sem PRs bloqueadores
   pendentes e `CI OK` verde no HEAD de `dev`.
2. **Promover `dev` → `main` por PR:** abrir PR de `dev` para `main`, aguardar `CI OK` verde e
   obter aprovação de par (ou registrar exceção conforme [Governança](governance.md)).
3. **Revisar o PR automático do `release-please`:** conferir versão semântica (`pyproject.toml`,
   `backend/pyproject.toml`, `frontend/package.json`, `backend/app/core/config.py`) e `CHANGELOG.md`;
   confirmar `CI OK` verde no PR.
4. **Fazer merge do PR de release:** o `release-please.yml` cria a tag `vX.Y.Z`, publica o GitHub
   Release e aciona `cd.yml` com `push: true` e `verify_ci: true`.
5. **Validar gate de CI e publicação no GHCR:**
   - Confirmar job `Gate de CI da tag` (`verify-ci`) verde para o SHA exato da tag `vX.Y.Z`.
   - Confirmar `Deploy (backend)` e `Deploy (frontend)` verdes (build, validação em contêiner e
     `docker pull` das tags `vX.Y.Z` e `latest`).
   - Em simulação sem publicação (`workflow_dispatch`), executar `gh workflow run cd.yml -f tag=v1.0.0-rc.1 -f push=false -f verify_ci=true`.
6. **Sincronizar `main` → `dev`:** abrir PR de sincronização para manter versão e `CHANGELOG.md`
   alinhados em `dev`.

**Rollback**

| Situação | Ação |
| :-- | :-- |
| Defeito na aplicação | `git checkout <tag-anterior>` e `make up` no ambiente afetado |
| Migration problemática | `alembic downgrade -1` **somente** em banco descartável ou após backup; no ambiente de demo, restaurar o volume do PostgreSQL |
| Dependência quebrada | Reverter o PR do Dependabot (`git revert -m 1 <merge>`) |

---

## 6. Diagnóstico rápido

| Sintoma | Onde olhar |
| :-- | :-- |
| `make up` não fica saudável | `make ps`; `GET /api/v1/health` mostra qual dependência está `degraded` |
| Upload retorna 503 | Redis ou MinIO indisponível |
| Documento preso em `PROCESSING` | Logs do `worker` (`make logs`); estado em `GET /api/v1/documents/tasks/{task_id}` |
| Revisão humana retorna 401 | Usuário ausente em `API_USERS` ou chave errada |
| CI do PR não rodou | Base do PR precisa ser `main` ou `dev` |
