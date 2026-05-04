#!/bin/bash
#======================================================================
# BUILD ALL - Script maestro de compilación
# Autor: Code Epic Technologies
# Versión: 1.0.0
#======================================================================
set -e

# Colores
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# Variables
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_METHOD="${1:-pip}"
VERSION=$(grep 'version' "${PROJECT_ROOT}/pyproject.toml" | head -1 | cut -d'"' -f2)

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}  model.legal Build System${NC}"
echo -e "${BLUE}  Versión: ${VERSION}${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Verificar entorno
echo -e "${YELLOW}→ Verificando entorno...${NC}"
if [ ! -d "${PROJECT_ROOT}/.venv" ]; then
    echo -e "${RED}✗ Entorno virtual no encontrado${NC}"
    echo "  Ejecuta: python3 -m venv .venv"
    exit 1
fi

source "${PROJECT_ROOT}/.venv/bin/activate"
echo -e "${GREEN}✓ Entorno activado${NC}"
echo ""

# Función para cada método
build_pip() {
    echo -e "${CYAN}📦 MÉTODO: Instalación pip (editable)${NC}"
    echo "----------------------------------------"
    pip install -e "${PROJECT_ROOT}"
    echo ""
    echo -e "${GREEN}✓ Instalado como paquete editable${NC}"
    echo -e "${BLUE}Comando disponible:${NC} model.legal"
    echo ""
    model.legal --version
}

build_pyinstaller() {
    echo -e "${CYAN}🏗️  MÉTODO: PyInstaller (standalone)${NC}"
    echo "----------------------------------------"
    
    if ! command -v pyinstaller &> /dev/null; then
        pip install pyinstaller
    fi
    
    rm -rf "${PROJECT_ROOT}/build" "${PROJECT_ROOT}/dist"
    
    pyinstaller \
        --clean \
        --noconfirm \
        --name "model.legal" \
        --add-data "config/institutions.json:config" \
        --add-data "config/kelsen_config.yaml:config" \
        --hidden-import chromadb \
        --hidden-import sentence_transformers \
        --hidden-import pymupdf \
        --hidden-import docx \
        --hidden-import PIL \
        --hidden-import pytesseract \
        --hidden-import click \
        --hidden-import rich \
        --hidden-import yaml \
        --exclude-module matplotlib \
        --exclude-module tkinter \
        --exclude-module pytest \
        "${PROJECT_ROOT}/model_legal.py"
    
    echo ""
    echo -e "${GREEN}✓ Ejecutable creado${NC}"
    ls -lh "${PROJECT_ROOT}/dist/model.legal"*
}

build_shiv() {
    echo -e "${CYAN}📦 MÉTODO: Shiv (.pyz)${NC}"
    echo "----------------------------------------"
    
    pip install shiv 2>/dev/null || true
    pip install -e "${PROJECT_ROOT}"
    
    mkdir -p "${PROJECT_ROOT}/dist"
    
    PYTHON_VERSION=$(python --version | cut -d' ' -f2 | cut -d'.' -f1-2)
    
    shiv \
        --site-packages "${PROJECT_ROOT}/.venv/lib/python${PYTHON_VERSION}/site-packages" \
        --compressed \
        --compile-pyc \
        --extend-pythonpath \
        --output-file "${PROJECT_ROOT}/dist/model.legal.pyz" \
        --console-script model.legal 2>/dev/null || {
        echo -e "${YELLOW}⚠️  Shiv no disponible, saltando...${NC}"
        return
    }
    
    chmod +x "${PROJECT_ROOT}/dist/model.legal.pyz"
    
    echo ""
    echo -e "${GREEN}✓ Archivo creado:${NC} dist/model.legal.pyz"
}

build_pex() {
    echo -e "${CYAN}📦 MÉTODO: PEX (.pex)${NC}"
    echo "----------------------------------------"
    
    pip install pex 2>/dev/null || true
    
    mkdir -p "${PROJECT_ROOT}/dist"
    
    pex \
        "${PROJECT_ROOT}" \
        -r "${PROJECT_ROOT}/requirements.txt" \
        -e cli.main:cli \
        -o "${PROJECT_ROOT}/dist/model.legal.pex" \
        --python-shebang='/usr/bin/env python3' 2>/dev/null || {
        echo -e "${YELLOW}⚠️  PEX no disponible, saltando...${NC}"
        return
    }
    
    chmod +x "${PROJECT_ROOT}/dist/model.legal.pex"
    
    echo ""
    echo -e "${GREEN}✓ Archivo creado:${NC} dist/model.legal.pex"
}

# Menú de selección
case "${BUILD_METHOD}" in
    pip|editable|dev)
        build_pip
        ;;
    pyinstaller|standalone|exe)
        build_pyinstaller
        ;;
    shiv|pyz)
        build_shiv
        ;;
    pex)
        build_pex
        ;;
    all)
        build_pip
        echo ""
        build_pyinstaller
        echo ""
        build_shiv
        echo ""
        build_pex
        ;;
    help|--help|-h)
        echo "Uso: $0 [MÉTODO]"
        echo ""
        echo "Métodos disponibles:"
        echo "  pip|editable|dev     - Instalación como paquete Python (desarrollo)"
        echo "  pyinstaller|exe      - Ejecutable standalone con PyInstaller"
        echo "  shiv|pyz             - Archivo .pyz con Shiv"
        echo "  pex                  - Archivo .pex con PEX"
        echo "  all                  - Todos los métodos"
        echo ""
        echo "Ejemplos:"
        echo "  $0 pip               # Para desarrollo"
        echo "  $0 pyinstaller       # Para distribución"
        echo "  $0 shiv              # Formato .pyz"
        exit 0
        ;;
    *)
        echo -e "${RED}✗ Método desconocido: ${BUILD_METHOD}${NC}"
        echo "Ejecuta '$0 help' para ver opciones"
        exit 1
        ;;
esac

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  Build completado exitosamente!${NC}"
echo -e "${GREEN}========================================${NC}"
