#!/bin/bash
#======================================================================
# BUILD PYINSTALLER - Crea ejecutable standalone
# Autor: Code Epic Technologies
# Versión: 1.0.0
#======================================================================
set -e

# Colores
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Directorios
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="${PROJECT_ROOT}/build"
DIST_DIR="${PROJECT_ROOT}/dist"

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}  Build PyInstaller - model.legal${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Verificar entorno
echo -e "${YELLOW}→ Verificando entorno...${NC}"
if [ ! -d "${PROJECT_ROOT}/.venv" ]; then
    echo -e "${RED}✗ Error: Entorno virtual no encontrado${NC}"
    exit 1
fi

# Activar entorno
source "${PROJECT_ROOT}/.venv/bin/activate"

# Verificar PyInstaller
if ! command -v pyinstaller &> /dev/null; then
    echo -e "${YELLOW}→ Instalando PyInstaller...${NC}"
    pip install pyinstaller
fi

# Limpiar builds anteriores
echo -e "${YELLOW}→ Limpiando builds anteriores...${NC}"
rm -rf "${BUILD_DIR}" "${DIST_DIR}"

# Ejecutar PyInstaller
echo -e "${YELLOW}→ Compilando ejecutable...${NC}"
echo -e "${BLUE}  Esto puede tardar varios minutos...${NC}"
echo ""

pyinstaller \
    --clean \
    --noconfirm \
    --name "model.legal" \
    --add-data "config/institutions.json:config" \
    --add-data "config/kelsen_config.yaml:config" \
    --hidden-import chromadb \
    --hidden-import chromadb.config \
    --hidden-import sentence_transformers \
    --hidden-import pymupdf \
    --hidden-import docx \
    --hidden-import PIL \
    --hidden-import pytesseract \
    --hidden-import click \
    --hidden-import rich \
    --hidden-import yaml \
    --hidden-import sklearn.utils._typedefs \
    --hidden-import sklearn.neighbors._partition_nodes \
    --hidden-import torch \
    --hidden-import transformers \
    --collect-all chromadb \
    --collect-all sentence_transformers \
    --collect-all click \
    --collect-all rich \
    --exclude-module matplotlib \
    --exclude-module tkinter \
    --exclude-module pytest \
    "${PROJECT_ROOT}/model_legal.py"

# Verificar resultado
if [ -f "${DIST_DIR}/model.legal" ] || [ -f "${DIST_DIR}/model.legal.exe" ]; then
    echo ""
    echo -e "${GREEN}========================================${NC}"
    echo -e "${GREEN}  ✓ Build exitoso!${NC}"
    echo -e "${GREEN}========================================${NC}"
    echo ""
    echo -e "${BLUE}Ejecutable creado en:${NC}"
    ls -lh "${DIST_DIR}/model.legal"* 2>/dev/null || true
    echo ""
    echo -e "${YELLOW}Tamaño del ejecutable:${NC}"
    du -h "${DIST_DIR}/model.legal"* 2>/dev/null | head -1 || true
    echo ""
    echo -e "${BLUE}Para probar:${NC}"
    echo "  ${DIST_DIR}/model.legal --version"
    echo ""
    echo -e "${YELLOW}Para instalar en el sistema:${NC}"
    echo "  sudo cp ${DIST_DIR}/model.legal /usr/local/bin/"
    echo "  sudo chmod +x /usr/local/bin/model.legal"
else
    echo -e "${RED}✗ Error: No se encontró el ejecutable${NC}"
    exit 1
fi
