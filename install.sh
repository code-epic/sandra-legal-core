#!/bin/bash
#======================================================================
# install.sh - Script de instalación para sandra-legal-core
# Instala todas las dependencias del proyecto
#======================================================================

set -e

# Colores
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}  Instalación de sandra-legal-core${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Verificar que estamos en el directorio correcto
if [ ! -f "requirements.txt" ]; then
    echo -e "${RED}Error: No se encontró requirements.txt${NC}"
    echo "Ejecuta este script desde el directorio del proyecto"
    exit 1
fi

# Activar entorno virtual
echo -e "${YELLOW}→ Activando entorno virtual...${NC}"
source .venv/bin/activate

# Actualizar pip
echo -e "${YELLOW}→ Actualizando pip...${NC}"
pip install --upgrade pip

# Instalar dependencias
echo -e "${YELLOW}→ Instalando dependencias (esto puede tomar varios minutos)...${NC}"
echo -e "${YELLOW}  Descargando PyTorch (~74MB) y otras librerías...${NC}"
echo ""

pip install -r requirements.txt

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  ¡Instalación completada!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo "Paquetes instalados:"
pip list | grep -E "(torch|sentence|google|psycopg|pytesseract|Pillow|PyMuPDF)" || true
echo ""
echo -e "${BLUE}Siguiente paso:${NC} Configura tu archivo .env con la API key de Gemini"
echo "  cp .env.example .env"
echo "  nano .env  # o usa tu editor favorito"
