#======================================================================
# Makefile - model.legal
# Autor: Code Epic Technologies
# Comandos de build y desarrollo
#======================================================================

.PHONY: help install dev build build-pyinstaller build-shiv clean test lint format

# Variables
PYTHON := python3
VENV := .venv
VENV_BIN := $(VENV)/bin
PROJECT_NAME := model.legal
VERSION := $(shell grep 'version' pyproject.toml | head -1 | cut -d'"' -f2)

# Colores
BLUE := \033[36m
GREEN := \033[32m
YELLOW := \033[33m
RED := \033[31m
NC := \033[0m

#======================================================================
# COMANDOS PRINCIPALES
#======================================================================

help: ## Muestra esta ayuda
	@echo "$(BLUE)model.legal $(VERSION) - Comandos disponibles:$(NC)"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-20s$(NC) %s\n", $$1, $$2}'

install: ## Instala el paquete en modo desarrollo
	@echo "$(BLUE)→ Instalando en modo desarrollo...$(NC)"
	$(VENV_BIN)/pip install -e .
	@echo "$(GREEN)✓ Instalado. Usa: model.legal --help$(NC)"

dev: ## Configura entorno de desarrollo completo
	@echo "$(BLUE)→ Configurando entorno de desarrollo...$(NC)"
	$(PYTHON) -m venv $(VENV)
	$(VENV_BIN)/pip install --upgrade pip
	$(VENV_BIN)/pip install -r requirements.txt
	$(VENV_BIN)/pip install -e ".[dev]"
	@echo "$(GREEN)✓ Entorno configurado$(NC)"
	@echo "$(YELLOW)Activa con: source $(VENV)/bin/activate$(NC)"

#======================================================================
# BUILD / COMPILACIÓN
#======================================================================

build: ## Build por defecto (pip install)
	$(MAKE) install

build-pip: ## Instala como paquete pip editable
	$(MAKE) install

build-pyinstaller: ## Crea ejecutable standalone con PyInstaller
	@echo "$(BLUE)→ Creando ejecutable con PyInstaller...$(NC)"
	@chmod +x scripts/build_pyinstaller.sh
	@./scripts/build_pyinstaller.sh

build-shiv: ## Crea archivo .pyz con Shiv
	@echo "$(BLUE)→ Creando archivo .pyz con Shiv...$(NC)"
	@chmod +x scripts/build_shiv.sh
	@./scripts/build_shiv.sh

build-all: ## Crea todos los formatos de distribución
	@echo "$(BLUE)→ Creando todos los formatos...$(NC)"
	@chmod +x scripts/build_all.sh
	@./scripts/build_all.sh all

#======================================================================
# DESARROLLO
#======================================================================

test: ## Ejecuta tests
	@echo "$(BLUE)→ Ejecutando tests...$(NC)"
	$(VENV_BIN)/pytest tests/ -v

test-cov: ## Ejecuta tests con cobertura
	@echo "$(BLUE)→ Ejecutando tests con cobertura...$(NC)"
	$(VENV_BIN)/pytest tests/ --cov=model.legal --cov-report=html

lint: ## Ejecuta linting
	@echo "$(BLUE)→ Ejecutando linting...$(NC)"
	$(VENV_BIN)/ruff check .

format: ## Formatea el código
	@echo "$(BLUE)→ Formateando código...$(NC)"
	$(VENV_BIN)/black .
	$(VENV_BIN)/ruff check --fix .

type-check: ## Verifica tipos con mypy
	@echo "$(BLUE)→ Verificando tipos...$(NC)"
	$(VENV_BIN)/mypy core/ parsers/ extractors/ indexers/ search/ cli/

#======================================================================
# UTILIDADES
#======================================================================

clean: ## Limpia archivos temporales y builds
	@echo "$(YELLOW)→ Limpiando...$(NC)"
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -rf htmlcov/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	@echo "$(GREEN)✓ Limpieza completada$(NC)"

clean-all: clean ## Limpieza completa incluyendo entorno virtual
	@echo "$(YELLOW)→ Eliminando entorno virtual...$(NC)"
	rm -rf $(VENV)/
	@echo "$(GREEN)✓ Limpieza completa$(NC)"

run: ## Ejecuta el CLI
	$(VENV_BIN)/model.legal

shell: ## Abre shell de Python con el proyecto cargado
	$(VENV_BIN)/ipython

#======================================================================
# DOCKER
#======================================================================

docker-chroma-up: ## Inicia ChromaDB con Docker
	@echo "$(BLUE)→ Iniciando ChromaDB...$(NC)"
	docker run -d \
		--name chromadb \
		-p 8200:8000 \
		-v chroma_data:/chroma/chroma \
		--restart unless-stopped \
		chromadb/chroma:latest
	@echo "$(GREEN)✓ ChromaDB iniciado en localhost:8200$(NC)"

docker-chroma-down: ## Detiene ChromaDB
	@echo "$(YELLOW)→ Deteniendo ChromaDB...$(NC)"
	docker stop chromadb || true
	docker rm chromadb || true
	@echo "$(GREEN)✓ ChromaDB detenido$(NC)"

docker-chroma-logs: ## Muestra logs de ChromaDB
	docker logs -f chromadb

#======================================================================
# RELEASE
#======================================================================

version: ## Muestra la versión actual
	@echo "$(PROJECT_NAME) $(VERSION)"

tag: ## Crea un tag de git para la versión actual
	@echo "$(BLUE)→ Creando tag v$(VERSION)...$(NC)"
	git tag -a "v$(VERSION)" -m "Release v$(VERSION)"
	@echo "$(GREEN)✓ Tag creado. Pushea con: git push origin v$(VERSION)$(NC)"

release: clean build-all ## Prepara release completo
	@echo "$(BLUE)→ Preparando release v$(VERSION)...$(NC)"
	@mkdir -p releases/
	@cp dist/model.legal releases/model.legal-$(VERSION)-$(shell uname -s | tr '[:upper:]' '[:lower:]')
	@echo "$(GREEN)✓ Release preparado en releases/$(NC)"

#======================================================================
# INFO
#======================================================================

info: ## Muestra información del proyecto
	@echo "$(BLUE)========================================$(NC)"
	@echo "$(BLUE)  $(PROJECT_NAME) v$(VERSION)$(NC)"
	@echo "$(BLUE)========================================$(NC)"
	@echo "Python: $(shell $(PYTHON) --version)"
	@echo "Virtualenv: $(VENV)"
	@echo ""
	@echo "Comandos disponibles:"
	@echo "  make dev          - Configurar entorno"
	@echo "  make install      - Instalar paquete"
	@echo "  make build-all    - Crear ejecutables"
	@echo "  make test         - Ejecutar tests"
	@echo "  make clean        - Limpiar builds"
