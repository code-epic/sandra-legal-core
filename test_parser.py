#!/usr/bin/env python3
"""
Script de prueba para analizar el parser mejorado.
Procesa un PDF y muestra logs detallados.
"""
import warnings
warnings.filterwarnings('ignore')

import os
import sys

# Asegurar que estamos en el directorio correcto
os.chdir('/Users/macbook/dev/python/sandra-legal-core')

from parser_debug import ParserDebug

# Procesar el PDF
pdf_path = "/Users/macbook/dev/python/sandra-legal-core/documents/decreto-n0-2166-mediante-el-cual-se-dicta-el-decreto-con-rango-valor-y-fuerza-de-ley-organica-de-seguridad-social-de-la-fuerza-armada-nacional-bolivariana-ley-negro-primero-20211025151724.pdf"

print("="*80)
print("ANÁLISIS DE PDF LEGAL")
print("="*80)
print(f"Archivo: {os.path.basename(pdf_path)}")
print()

# Crear parser con logs
parser = ParserDebug(pdf_path, verbose=True)

# Parsear
ley = parser.parse()

# Mostrar resultados
print("\n" + "="*80)
print("RESULTADOS DEL PARSING")
print("="*80)

# Exportar como diccionarios
chunks = parser.export_as_dicts()

print(f"\nTotal de chunks generados: {len(chunks)}")
print("\nDetalle de chunks:")

for i, chunk in enumerate(chunks[:10], 1):  # Mostrar primeros 10
    meta = chunk['metadata']
    print(f"\n{i}. TIPO: {meta['document_type']}")
    print(f"   Título: {meta.get('category_title', 'N/A')}")
    print(f"   Capítulo: {meta.get('section_title', 'N/A')}")
    print(f"   Artículo: {meta.get('article_title', 'N/A')}")
    print(f"   Página: {meta.get('page_number', 'N/A')}")
    print(f"   Texto (primeros 150 chars): {chunk['text'][:150]}...")

if len(chunks) > 10:
    print(f"\n... y {len(chunks) - 10} chunks más")

# Guardar logs en archivo
log_file = "/Users/macbook/dev/python/sandra-legal-core/parser_debug.log"
with open(log_file, 'w', encoding='utf-8') as f:
    f.write("\n".join(parser.logs))
print(f"\n\nLogs guardados en: {log_file}")
