#!/usr/bin/env python3
"""
Model.Legal - Sistema RAG para documentos legales
Version ChromaDB - Punto de entrada principal

Uso:
    python load.py index          # Indexar documentos
    python load.py search "query" # Buscar en documentos
    python load.py stats          # Ver estadisticas
    python load.py list           # Listar documentos indexados
    python load.py reset          # Reiniciar coleccion (CUIDADO)
"""
import warnings
import os
import sys

# Suprimir warnings antes de cualquier import
warnings.filterwarnings('ignore', category=Warning)
warnings.filterwarnings('ignore', message='.*OpenSSL.*')
warnings.filterwarnings('ignore', message='.*Python version.*')
warnings.filterwarnings('ignore', message='.*google.generativeai.*')
warnings.filterwarnings('ignore', message='.*support.*ended.*')
os.environ['PYTHONWARNINGS'] = 'ignore'

from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv()

from ui import UI
from document_chroma import DocumentIndexer
from searcher_chroma import Searcher


def get_config():
    """Obtiene configuracion desde variables de entorno."""
    return {
        'chroma': {
            'host': os.getenv('CHROMA_HOST', 'localhost'),
            'port': int(os.getenv('CHROMA_PORT', '8200')),
            'collection_name': os.getenv('CHROMA_COLLECTION', 'documentos_legales')
        },
        'pdf_folder': os.getenv('PDF_FOLDER', 'documents')
    }


def cmd_index():
    """Comando: Indexar documentos."""
    ui = UI()
    config = get_config()
    
    ui.start_task("Indexacion de Documentos Legales")
    ui.print_info(f"Carpeta: {config['pdf_folder']}")
    ui.print_info(f"ChromaDB: {config['chroma']['host']}:{config['chroma']['port']}")
    ui.print_info(f"Coleccion: {config['chroma']['collection_name']}")
    
    indexer = DocumentIndexer(
        chroma_config=config['chroma'],
        pdf_folder=config['pdf_folder'],
        ui=ui
    )
    
    indexer.index_documents()
    ui.end_task()


def cmd_search(query: str = None):
    """Comando: Buscar en documentos."""
    ui = UI()
    config = get_config()
    
    # Si no hay query en argumentos, pedir interactivamente
    if not query:
        ui.start_task("Busqueda en Documentos")
        query = input("\nIngresa tu consulta: ").strip()
        if not query:
            ui.print_error("Consulta vacia")
            return
    else:
        ui.start_task(f"Busqueda: {query[:50]}...")
    
    searcher = Searcher(
        chroma_config=config['chroma'],
        ui=ui
    )
    
    results = searcher.search(query, n_results=10, use_gemini=True)
    
    if not results:
        ui.print_warning("No se encontraron resultados")
    
    ui.end_task()


def cmd_stats():
    """Comando: Ver estadisticas."""
    ui = UI()
    config = get_config()
    
    ui.start_task("Estadisticas de la Coleccion")
    
    indexer = DocumentIndexer(
        chroma_config=config['chroma'],
        pdf_folder=config['pdf_folder'],
        ui=ui
    )
    
    stats = indexer.get_stats()
    
    if stats:
        print(f"\nColeccion: {stats['collection_name']}")
        print(f"Total de chunks: {stats['total_chunks']}")
        print(f"Servidor: {stats['host']}:{stats['port']}")
    else:
        ui.print_error("No se pudieron obtener estadisticas")
    
    ui.end_task()


def cmd_list():
    """Comando: Listar documentos."""
    ui = UI()
    config = get_config()
    
    ui.start_task("Documentos Indexados")
    
    searcher = Searcher(
        chroma_config=config['chroma'],
        ui=ui
    )
    
    docs = searcher.list_documents()
    
    if docs:
        print(f"\nTotal de documentos: {len(docs)}\n")
        for i, doc in enumerate(docs, 1):
            print(f"{i}. {doc['file_name']}")
            print(f"   ID: {doc['document_id'][:8]}...")
            print(f"   Chunks: {doc['total_chunks']}")
            print(f"   Indexado: {doc['indexed_at'][:10] if doc['indexed_at'] != 'N/A' else 'N/A'}")
            print()
    else:
        ui.print_warning("No hay documentos indexados")
    
    ui.end_task()


def cmd_reset():
    """Comando: Reiniciar coleccion (BORRA TODOS LOS DATOS)."""
    ui = UI()
    config = get_config()
    
    ui.start_task("REINICIO DE COLECCION")
    ui.print_warning("ESTA ACCION ELIMINARA TODOS LOS DOCUMENTOS INDEXADOS")
    
    confirmacion = input("\nEscribe 'BORRAR' para confirmar: ")
    if confirmacion != "BORRAR":
        ui.print_info("Operacion cancelada")
        return
    
    indexer = DocumentIndexer(
        chroma_config=config['chroma'],
        pdf_folder=config['pdf_folder'],
        ui=ui
    )
    
    indexer.reset_collection()
    ui.end_task()


def show_help():
    """Muestra ayuda."""
    print("""
Model.Legal - Sistema RAG para Documentos Legales
=================================================

Uso: python load.py <comando> [opciones]

Comandos:
    index              Indexar todos los PDFs en la carpeta 'documents/'
    search [consulta]  Buscar en los documentos indexados
    stats              Ver estadisticas de la coleccion
    list               Listar documentos indexados
    reset              ELIMINAR todos los datos (CUIDADO)
    help               Mostrar esta ayuda

Ejemplos:
    python load.py index
    python load.py search "Prevalecen las garantias de credito"
    python load.py search "Articulo 5 del ISLR"
    python load.py stats

Variables de entorno (archivo .env):
    GEMINI_API_KEY          API key de Google Gemini
    CHROMA_HOST            Host de ChromaDB (default: localhost)
    CHROMA_PORT            Puerto de ChromaDB (default: 8200)
    CHROMA_COLLECTION      Nombre de la coleccion (default: documentos_legales)
    PDF_FOLDER             Carpeta con PDFs (default: documents)
    """)


def main():
    """Punto de entrada principal."""
    if len(sys.argv) < 2:
        show_help()
        return
    
    comando = sys.argv[1].lower()
    
    if comando == "index":
        cmd_index()
    elif comando == "search":
        query = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else None
        cmd_search(query)
    elif comando == "stats":
        cmd_stats()
    elif comando == "list":
        cmd_list()
    elif comando == "reset":
        cmd_reset()
    elif comando in ("help", "-h", "--help"):
        show_help()
    else:
        print(f"Comando desconocido: {comando}")
        show_help()


if __name__ == '__main__':
    main()
