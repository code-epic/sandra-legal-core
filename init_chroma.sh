#!/bin/bash
#======================================================================
# init_chroma.sh - Script para inicializar coleccion en ChromaDB
#======================================================================

set -e

CHROMA_HOST="${CHROMA_HOST:-localhost}"
CHROMA_PORT="${CHROMA_PORT:-8200}"
COLLECTION_NAME="${CHROMA_COLLECTION:-documentos_legales}"

echo "Inicializando coleccion en ChromaDB..."
echo "Host: $CHROMA_HOST:$CHROMA_PORT"
echo "Coleccion: $COLLECTION_NAME"
echo ""

# Crear coleccion
curl -X POST "http://$CHROMA_HOST:$CHROMA_PORT/api/v2/collections" \
     -H "Content-Type: application/json" \
     -d "{\"name\": \"$COLLECTION_NAME\", \"metadata\": {\"descripcion\": \"Documentos legales indexados\", \"version\": \"1.0\"}}"

echo ""
echo "Coleccion creada exitosamente!"
