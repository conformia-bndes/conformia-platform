# ==============================================================================
# Conform.IA BNDES Platform - Automacao de Tarefas e Infraestrutura
# ==============================================================================

COMPOSE_FILE := infra/docker-compose.yml
DEMO_OVERLAY := infra/docker-compose.demo-isolated.yml
UPGRADE_STAMP ?= $(shell date -u +%F)
# Projeto e volumes isolados da demo. Sem -p, o compose base usa volumes nomeados
# conformia_postgres_data / conformia_redis_data / conformia_minio_data, que sao do ambiente
# de desenvolvimento e nao podem ser reutilizados por esta stack.
# --env-file .env: o compose resolve .env relativo a infra/, entao apontamos a raiz explicitamente
DOCKER_COMPOSE := docker compose --env-file .env -p conformia-demo -f $(COMPOSE_FILE) -f $(DEMO_OVERLAY)

# Deteccao automatica do Astral uv
UV := $(shell command -v uv 2> /dev/null)
PYTHON := $(if $(UV),uv run python,python)
PYTEST := $(if $(UV),uv run pytest,pytest)
BLACK := $(if $(UV),uv run black,black)
FLAKE8 := $(if $(UV),uv run flake8,flake8)
MKDOCS := $(if $(UV),uv run --frozen mkdocs,mkdocs)

.PHONY: load resilience scan eval-baseline reports help env setup up smoke down restart logs ps test lint format eval eval-report eval-pdfs eval-mlflow llm-eval hooks docs docs-build clean uv-sync uv-lock migrate

help:
	@echo "Comandos disponiveis no Conform.IA BNDES:"
	@echo "  make env        - Gera .env com segredos aleatorios (nao sobrescreve o existente)"
	@echo "  make setup      - Gera .env e sincroniza dependencias (uv ou pip/npm)"
	@echo "  make uv-sync    - Sincroniza ambiente virtual do workspace via uv"
	@echo "  make uv-lock    - Atualiza o uv.lock (fonte unica de versoes)"
	@echo "  make up         - Constroi, sobe os servicos e espera ficarem saudaveis"
	@echo "  make smoke      - Teste de fumaca: upload -> fila -> worker -> estado da tarefa"
	@echo "  make down       - Encerra e remove todos os conteineres da stack"
	@echo "  make restart    - Reinicia a stack completa"
	@echo "  make logs       - Visualiza logs unificados da aplicacao"
	@echo "  make ps         - Lista status dos conteineres da stack"
	@echo "  make test       - Executa testes automatizados (pytest e vitest)"
	@echo "  make eval       - Executa o pipeline de regressao e Harness Evals"
	@echo "  make eval-report - Executa os evals e grava evals/reports/eval_report.json"
	@echo "  make eval-pdfs   - Mede extracao, OCR e regras com PDFs sinteticos"
	@echo "  make eval-mlflow - Executa os evals e registra a execucao no MLflow (mlflow.db)"
	@echo "  make llm-eval   - Testes do Maker-Checker com LLM real via promptfoo (OPENAI_API_KEY)"
	@echo "  make hooks      - Instala os hooks pre-commit no clone local"
	@echo "  make lint       - Executa verificacoes de linter (Flake8, Black e ESLint)"
	@echo "  make format     - Formata o codigo do backend com Black"
	@echo "  make load       - Teste de carga (k6) contra a stack no ar"
	@echo "  make resilience - Derruba Redis, MinIO e Postgres e confere degradacao e recuperacao"
	@echo "  make scan       - Constroi as imagens de producao e roda o Trivy (HIGH/CRITICAL)"
	@echo "  make eval-baseline - Aceita o resultado atual dos evals como nova linha de base"
	@echo "  make reports    - Gera testes, cobertura e evals em reports/ (exibidos por make docs)"
	@echo "  make docs       - Inicia servidor local de documentacao MkDocs"
	@echo "  make docs-build - Compila documentacao estatica MkDocs"
	@echo "  make clean      - Limpa arquivos temporarios, caches e volumes locais"

env:
	@bash scripts/setup-env.sh
	@$(PYTHON) backend/scripts/smoke_test.py --setup-env .env

setup: env
	@echo "Instalando dependencias locais..."
	$(if $(UV),uv sync --all-packages --all-extras,pip install -e ./backend || true)
	cd frontend && (npm install || true)

uv-sync:
	uv sync --all-packages --all-extras

uv-lock:
	uv lock

up: env
	$(DOCKER_COMPOSE) up --build -d --wait --wait-timeout 300
	@echo ""
	@echo "======================================================================"
	@echo "Plataforma Conform.IA BNDES inicializada com sucesso."
	@echo "Frontend SPA:      http://localhost:5173"
	@echo "Backend API Docs:  http://localhost:8000/docs"
	@echo "MinIO Console:     http://localhost:9001  (credenciais em .env: MINIO_ROOT_USER/PASSWORD)"
	@echo "Valide o ambiente: make smoke"
	@echo "======================================================================"

smoke:
	$(DOCKER_COMPOSE) exec -T backend python scripts/smoke_test.py

down:
	$(DOCKER_COMPOSE) down --remove-orphans

restart: down up

logs:
	$(DOCKER_COMPOSE) logs -f

ps:
	$(DOCKER_COMPOSE) ps

migrate:
	PYTHONPATH=backend $(PYTHON) -m app.db.migrate

test:
	$(PYTEST) backend/tests/ -v --cov=backend/app --cov-fail-under=70 --cov-report=term-missing
	cd frontend && npm test

eval:
	$(PYTHON) evals/eval_pipeline.py

eval-report:
	mkdir -p evals/reports
	$(PYTHON) evals/eval_pipeline.py --json-report evals/reports/eval_report.json

eval-pdfs:
	$(PYTHON) evals/eval_pdfs.py --json-report evals/reports/pdf_eval_report.json

eval-mlflow:
	mkdir -p evals/reports
	uv run --with mlflow==3.17.2 python evals/eval_pipeline.py --mlflow --json-report evals/reports/eval_report.json

llm-eval:
	mkdir -p evals/reports
	uv run --frozen npx --yes promptfoo@0.125.1 eval -c evals/promptfoo/promptfooconfig.yaml -o evals/reports/promptfoo.json

hooks:
	uvx pre-commit install --install-hooks

lint:
	$(FLAKE8) backend/ docs_hooks/ evals/ scripts/ --count --max-line-length=100 --statistics
	$(BLACK) --check backend/ docs_hooks/ evals/ scripts/
	cd frontend && npm run lint

format:
	$(BLACK) backend/ docs_hooks/ evals/ scripts/

load:
	docker run --rm -i -e BASE_URL=http://host.docker.internal:8000 --add-host host.docker.internal:host-gateway grafana/k6 run --quiet - < tests/load/api.js

resilience:
	bash scripts/resilience_test.sh

scan:
	docker build -q --build-arg UPGRADE_STAMP=$(UPGRADE_STAMP) -f infra/Dockerfile.backend --target runtime -t scan/backend:local .
	docker build -q --build-arg UPGRADE_STAMP=$(UPGRADE_STAMP) -f infra/Dockerfile.frontend --target production -t scan/frontend:local .
	# Sem socket do Docker: a imagem e exportada para tarball e o Trivy le o arquivo.
	mkdir -p scan-tmp
	for image in scan/backend:local scan/frontend:local; do \
		tar_name=$$(echo $$image | tr '/:' '__').tar; \
		docker save -o scan-tmp/$$tar_name $$image && \
		docker run --rm -v "$$(pwd)/scan-tmp:/work" aquasec/trivy image --input /work/$$tar_name --scanners vuln,secret --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 || exit 1; \
	done
	rm -rf scan-tmp

eval-baseline:
	mkdir -p reports
	$(PYTHON) evals/eval_pipeline.py --json-report reports/eval_report.json
	$(PYTHON) evals/compare_baseline.py reports/eval_report.json --update

reports:
	mkdir -p reports/relatorio-backend-tests reports/relatorio-backend-quality
	$(PYTEST) backend/tests/ -q --junitxml=reports/relatorio-backend-tests/junit-backend.xml 		--cov=backend/app --cov-report=xml:reports/relatorio-backend-tests/coverage.xml
	$(PYTHON) evals/eval_pipeline.py --json-report reports/relatorio-backend-quality/eval_report.json

docs:
	$(MKDOCS) serve -a 127.0.0.1:8001

docs-build:
	$(MKDOCS) build --strict

clean:
	# Sem -v: remover volumes apagaria dados da demo. Para apagar volumes, use um procedimento
	# manual e explicito, fora deste alvo.
	$(DOCKER_COMPOSE) down --remove-orphans
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .pytest_cache .coverage htmlcov frontend/dist site 2>/dev/null || true
