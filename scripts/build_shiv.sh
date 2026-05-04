#!/bin/bash
#======================================================================
# BUILD SHIV - Crea ejecutable .pyz
#======================================================================
set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "${PROJECT_ROOT}/dist"

echo "🏗️  Creando ejecutable Shiv..."

source "${PROJECT_ROOT}/.venv/bin/activate"

# Instalar el paquete en el entorno
pip install -e "${PROJECT_ROOT}"

# Verificar shiv
if ! command -v shiv &> /dev/null; then
    pip install shiv
fi

# Obtener versión de Python
PYTHON_VERSION=$(python --version | cut -d' ' -f2 | cut -d'.' -f1-2)
SITE_PACKAGES="${PROJECT_ROOT}/.venv/lib/python${PYTHON_VERSION}/site-packages"

# Crear el archivo .pyz
shiv \
    --site-packages "${SITE_PACKAGES}" \
    --compressed \
    --compile-pyc \
    --extend-pythonpath \
    --output-file "${PROJECT_ROOT}/dist/model.legal.pyz" \
    --console-script model.legal \
    --python "/usr/bin/env python3"

# Hacer ejecutable
chmod +x "${PROJECT_ROOT}/dist/model.legal.pyz"

echo "✅ Ejecutable creado: dist/model.legal.pyz"
echo ""
echo "Uso:"
echo "  ./dist/model.legal.pyz --help"
echo ""
echo "O instalar globalmente:"
echo "  sudo cp dist/model.legal.pyz /usr/local/bin/model.legal"
