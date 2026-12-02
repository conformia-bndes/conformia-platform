# Governança do Repositório e Ferramentas

Como o time se organiza no GitHub e quais ferramentas garantem qualidade, segurança e
rastreabilidade. Atualizado em 29/10/2026.

---

## 1. Organização e responsabilidades

**Tech lead:** Pedro Henrique (`pedrohpsantos`): maintainer de todos os times e administrador
da organização.

| Time | Membros | Acesso ao repositório | Responsabilidade (CODEOWNERS) |
| :-- | :-- | :-- | :-- |
| `maintainers` | pedrohpsantos | Admin | Governança, `.github/`, `rules/`, `docs/` |
| `devops` | pedrohpsantos, arthurmgl99 | Maintain | `infra/`, CI/CD |
| `backend` | pedrohpsantos, LuizaCarvalho691 | Write | API, banco, IDP, regras |
| `frontend` | Mateiki, lucaspaulaleal, pedrohpsantos | Write | `frontend/` |
| `ai-evals` | Mateiki, alanafeitosa-ui, pedrohpsantos | Write | `backend/app/ai/`, `evals/`, `.agents/` |
| `qa` | Mateiki, pedrohpsantos | Write | `backend/tests/`, documentação |

!!! note "Por que os times precisam de acesso ao repositório"
    O GitHub só solicita revisão automática de um time listado no `CODEOWNERS` se o time tiver
    permissão de escrita. Até 29/10 os times não tinham acesso, e o roteamento de revisão não
    funcionava.

---

## 2. Planejamento visível

| Recurso | Uso |
| :-- | :-- |
| [Project do MVP](https://github.com/orgs/conformia-bndes/projects/2) | Visões **Kanban** (por status), **Roadmap** (por Início e Entrega) e **Backlog** (tabela) |
| Milestones M1-M6 | Marcos do plano de entrega, de 04/11 a 05/12/2026 |
| Labels `P0`/`P1`/`P2` | Prioridade (P0 bloqueia a entrega) |
| Labels `area: *` | Área técnica responsável |
| Label `decision` | Decisão humana pendente |

Status do Kanban: **Backlog → A fazer → Em andamento → Em revisão → Concluído**.

!!! tip "Roadmap"
    Se a visão Roadmap abrir sem datas, selecione **Início** e **Entrega** em
    *Date fields* (menu da visão). A API do GitHub ainda não permite configurar isso.

---

## 3. Ferramentas adotadas

| Ferramenta | Problema que resolve | Onde |
| :-- | :-- | :-- |
| **pre-commit** | Erros de formatação, segredos e YAML/JSON inválidos chegavam ao CI | `.pre-commit-config.yaml`, `make hooks` |
| **Conventional Commits no título do PR** | Histórico sem padrão impedia CHANGELOG automático | `pr-title.yml` (`amannn/action-semantic-pull-request`) |
| **actionlint** | Erros em workflows só apareciam ao executar | Job "Infra / Lint" do CI |
| **CodeQL** | Não havia análise estática de segurança (SAST) | `codeql.yml` |
| **OpenSSF Scorecard** | Sem medição das práticas de segurança da cadeia de suprimentos | `scorecard.yml` |
| **Dependabot agrupado em `dev`** | PRs de dependência isolados e direto em `main` | `.github/dependabot.yml` |
| **release-please** | Versões e CHANGELOG manuais | `release-please.yml`, `release-please-config.json` |
| **MLflow (local)** | Resultados de evals não eram comparáveis entre execuções | `evals/eval_pipeline.py --mlflow` |
| **promptfoo** | Comportamento do LLM sem teste reproduzível | `evals/promptfoo/`, `llm-evals.yml` |
| **GitHub Projects v2** | Planejamento só em Markdown | Project do MVP |

---

## 4. Avaliadas e não adotadas agora

| Ferramenta | Motivo |
| :-- | :-- |
| Renovate | Dependabot já atende; trocar agora não traz ganho antes de 05/12 |
| SonarCloud / Codecov | Serviços externos com cadastro e token; CodeQL e a cobertura do pytest cobrem o MVP |
| DVC | Datasets atuais são pequenos e gerados de forma determinística; reavaliar com PDFs reais |
| Langfuse / observabilidade de LLM | Exige servidor; o LLM ainda não é usado em produção |
| Trivy (scan de imagem) | Planejado junto da imagem reprodutível (issue de Docker no milestone M2) |
| Assinatura e proveniência (SLSA, cosign) | Sem publicação de imagens em registry no MVP |

---

## 5. Configuração do repositório

| Configuração | Estado |
| :-- | :-- |
| Ruleset `main-protection` | PR com 1 aprovação, descartada a cada novo push e que não pode vir de quem fez o último push; branch atualizada com `main`; check **CI OK** obrigatório; sem push forçado nem exclusão |
| Ruleset `dev-protection` | PR obrigatório, check **CI OK** obrigatório, sem push forçado nem exclusão; o bypass dos `maintainers` vale só para merge de PR |
| *Allow GitHub Actions to create and approve pull requests* | Habilitado na organização e no repositório (necessário ao release-please) |
| Code scanning (CodeQL) | Habilitado via `codeql.yml` |
| Secret scanning e push protection | Habilitados |

Somente o time `maintainers` pode ignorar os rulesets, e apenas para correções emergenciais. Em `dev`, esse bypass vale só para merge de PR: ninguém consegue apagar a branch nem fazer push direto, o que evita apagá-la pelo botão "Delete branch" após a promoção para `main`.

### Exceções ao congelamento de funcionalidades

Durante a janela de 26/11 a 09/12/2026 inclusive (UTC), o check de título bloqueia PRs `feat`.
Para antecipar uma funcionalidade, registre a aprovação formal, o motivo, o escopo e a branch de
destino no PR. Após a aprovação, um administrador pode cadastrar o par exato na variável de
repositório `CODE_FREEZE_APPROVED_PRS` em **Settings → Secrets and variables → Actions → Variables**.
Cada linha contém o nome da branch de destino, o caractere `#` e o número do PR, sem espaços.
Uma variável vazia mantém todas as funcionalidades sob o congelamento.

Reexecute o workflow **PR Title** após a alteração e confira os checks de qualidade e segurança no
SHA vigente. A promoção para `main` exige sua própria decisão se ocorrer durante o congelamento.
Remova a entrada ao integrar, fechar ou revogar a exceção. Mudanças no próprio workflow exigem
conferência do diff pelos responsáveis de governança antes da integração.

### Revisão por pares, Política de Bypass e Exceções (Issue `#171` / `AUD-17b`)

- **Quem revisa:** o time dono da área, conforme a tabela da seção 1 e o `.github/CODEOWNERS`. Em `main`, a aprovação vem de alguém que não fez o último push.
- **Nível de proteção de `main`:** decisão registrada no [ADR-004](../architecture/adr-004-protecao-main-e-revisao.md).
- **Política de bypass em `main-protection` (`id: 24061709`):**
  1. **Modo alvo (`bypass_mode: pull_request`):** restringir o bypass do time `maintainers` exclusivamente ao merge de Pull Request (alinhado ao `dev-protection`), eliminando qualquer possibilidade de push direto em `main` (`always` → `pull_request`).
  2. **Proteção inviolável do `CI OK`:** nenhum merge em `main` nem publicação de release (`cd.yml`) pode ocorrer sem o check `CI OK` verde no SHA exato do commit. O bypass de revisão nunca dispensa o CI verde.
  3. **Política de exceções (mantenedor único):** o bypass de revisão de par só é permitido em emergência ou indisponibilidade comprovada de revisores perto de entrega, devendo registrar comentário explícito no PR com motivo, SHA avaliado e solicitação de auditoria posterior ao time `devops` (`@arthurmgl99`), mitigando o conflito de interesse do mantenedor único.
- **Verificação e atualização do ruleset (`#171`, aplicado e validado em `29/11/2026` com `bypass_mode: "pull_request"` em `id: 24061709`):**

```bash
# Inspecionar o estado atual do ruleset main-protection (somente leitura)
gh api repos/conformia-bndes/conformia-platform/rulesets/24061709 \
  --jq '{id, name, enforcement, bypass_actors}'

# Aplicar bypass_mode="pull_request" (executar somente apos aprovacao formal da politica)
# Ajusta apenas bypass_actors preservando todas as demais regras de main-protection.
gh api repos/conformia-bndes/conformia-platform/rulesets/24061709 \
  | jq '{name, target, enforcement, conditions, rules, bypass_actors: (.bypass_actors | map(.bypass_mode = "pull_request"))}' \
  | gh api -X PUT repos/conformia-bndes/conformia-platform/rulesets/24061709 --input -
```

- **OpenSSF Best Practices:** projeto cadastrado em [bestpractices.dev](https://www.bestpractices.dev/projects/16430), com o selo no `README.md`.
