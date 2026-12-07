# Isolamento da stack de demonstracao

Este documento registra como a stack `conformia-demo` fica separada de outros ambientes
Docker do mesmo host (em especial da stack `conformia-release112`). Os valores abaixo foram
coletados em 2026-12-07 com `docker ps`, `docker network` e `docker volume`, sem segredos.

## Projeto Compose e arquivos

| Item | Valor |
| --- | --- |
| Nome do projeto | `conformia-demo` (`-p conformia-demo`) |
| Arquivos | `infra/docker-compose.yml` + `infra/docker-compose.demo-isolated.yml` |
| Env | `.env` da raiz (gitignored) |
| Tarefas | `scripts/demo.ps1` ou `scripts/demo.sh` (ver o runbook) |

O override `docker-compose.demo-isolated.yml` renomeia os tres volumes nomeados. Sem ele, a
stack usaria `conformia_postgres_data`, `conformia_redis_data` e `conformia_minio_data`, que sao
os volumes de desenvolvimento.

## Portas no host

| Servico | Conteiner | Porta do host | Bind | Projeto |
| --- | --- | --- | --- | --- |
| backend API | `conformia-backend` | 8000 | 127.0.0.1 | conformia-demo |
| frontend | `conformia-frontend` | 5173 | 127.0.0.1 | conformia-demo |
| PostgreSQL | `conformia-postgres` | 5432 | 127.0.0.1 | conformia-demo |
| Redis | `conformia-redis` | 6380 | 127.0.0.1 | conformia-demo |
| MinIO API | `conformia-minio` | 9000 | 127.0.0.1 | conformia-demo |
| MinIO console | `conformia-minio` | 9001 | 127.0.0.1 | conformia-demo |
| backend release112 | `conformia-release112-backend` | 38000 | 127.0.0.1 | conformia-release112 |
| frontend release112 | `conformia-release112-frontend` | 38080 | 127.0.0.1 | conformia-release112 |

Os servicos internos do release112 (PostgreSQL, Redis, MinIO, worker e beat) nao publicam
porta no host. Nenhuma porta publicada pela demo coincide com as do release112. As portas 38000
e 38080 ficam reservadas ao release112: o preflight (`RELEASE112_PORTS` em
`scripts/demo_preflight.py`) bloqueia a demo se alguma delas for configurada.

O preflight (`scripts/demo_preflight.py`) confere essas regras a cada execucao: uma porta
publicada por outro projeto ou por um processo fora do Docker bloqueia a demonstracao.

## Redes

| Rede | Conteineres | Projeto |
| --- | --- | --- |
| `conformia-network` (bridge) | conformia-backend, conformia-worker, conformia-demo-celery-beat-1, conformia-postgres, conformia-redis, conformia-minio, conformia-frontend | conformia-demo |
| `conformia_release112_network` | conformia-release112-backend, -worker, -beat, -frontend, -postgres, -redis, -minio | conformia-release112 |

Nenhum conteiner da demo esta na rede do release112, e o inverso tambem vale. Os nomes de rede
sao distintos: `conformia-network` vem de `name:` no compose base, e o release112 usa o nome
derivado do projeto.

## Volumes

| Volume | Uso | Projeto |
| --- | --- | --- |
| `conformia_demo_postgres_data` | dados PostgreSQL da demo | conformia-demo |
| `conformia_demo_redis_data` | AOF do Redis da demo | conformia-demo |
| `conformia_demo_minio_data` | objetos MinIO da demo | conformia-demo |
| `conformia_release112_postgres` | dados PostgreSQL do release112 | conformia-release112 |
| `conformia_release112_redis` | dados Redis do release112 | conformia-release112 |
| `conformia_release112_minio` | objetos MinIO do release112 | conformia-release112 |

Nenhum volume e compartilhado entre as duas stacks. Os volumes de desenvolvimento
`conformia_postgres_data`, `conformia_redis_data` e `conformia_minio_data` nao sao usados pela
demo.

## Regras operacionais

- Nunca executar `docker compose ... down -v` na demo. A tarefa `down` do script nao usa `-v`.
- Nunca executar `docker system prune` ou remover volumes que nao pertencam ao projeto
  `conformia-demo`.
- Bancos descartaveis de teste usam conteineres `conformia-e2e-*`, sem volume nomeado, em
  portas fora de 5432, 6379, 6380, 9000, 8000 e 3000. Sao removidos com `docker rm -f -v`
  ao final (o postgres:16 cria um volume anonimo proprio do conteiner).
- Filtrar sempre por projeto ao consultar o Docker:

```bash
docker ps --filter "label=com.docker.compose.project=conformia-demo" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
docker volume ls --filter name=conformia_demo
docker network ls --filter name=conformia
```

## Pontos de atencao

- As portas da demo sao publicadas somente em `127.0.0.1`, pelo override
  `docker-compose.demo-isolated.yml` (`!override`), e os conteineres em execucao confirmam
  esse bind (`docker ps`, 2026-12-07). Expor a demo na rede local exige alterar o override de
  forma explicita e recriar os conteineres; essa decisao cabe ao dono da demonstracao.
- O perfil de desenvolvimento (`docker-compose.yml` sem override) ainda publica em `0.0.0.0`.
  Ele nao e usado pela demo; ver `devops.md`, secao "Bindings por perfil".
- Os volumes da demo nao sao copias do desenvolvimento: uma migracao pendente no banco da demo
  aparece como `UNAVAILABLE` no componente `database` da prontidao (ver o runbook).
