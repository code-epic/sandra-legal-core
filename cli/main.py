"""
CLI Main - Punto de entrada de la interfaz de línea de comandos
"""

from __future__ import annotations

import sys
import logging
import os
import warnings

warnings.filterwarnings("ignore")

# --info como env var ANTES de cualquier import (se activa al detectar en argv)
if "--info" in sys.argv:
    os.environ["SLC_VERBOSE"] = "1"

import click
from rich.console import Console

from cli.commands.search_cmd import search_documents
from cli.commands.index_cmd import index_directory, show_inventory, delete_document
from cli.commands.version_cmd import show_version_history, compare_versions
from cli.commands.stats_cmd import show_statistics
from cli.commands.explore_cmd import explore

console = Console()

VERSION = "0.2.0"


@click.group()
@click.version_option(version=VERSION, prog_name="sandralc")
@click.option("--info", is_flag=True, help="Mostrar logs INFO de carga y sistema")
@click.pass_context
def cli(ctx, info: bool):
    """
    Sandra Legal Core - Sistema de Gestión Documental Legal con IA

    Sistema basado en la Pirámide de Kelsen para gestión, clasificación
    y búsqueda de documentos legales con soporte multi-formato.

    Commands:
        search      Buscar documentos con filtros jerárquicos
        index       Indexar documentos en ChromaDB
        inventory   Ver inventario de archivos indexados
        versions    Ver historial de versiones
        compare     Comparar versiones de documentos
        stats       Estadísticas del sistema
        explore     Explorador estructurado (docs, articles, tree, dept, evaluate, article, manual)
        serve       Iniciar servidor MCP
    """
    ctx.ensure_object(dict)

    if info:
        logging.getLogger().setLevel(logging.INFO)
        logging.getLogger("sentence_transformers").setLevel(logging.INFO)
        logging.getLogger("core.utils").setLevel(logging.INFO)


# Register commands
cli.add_command(search_documents)
cli.add_command(index_directory, name="index")
cli.add_command(show_inventory, name="inventory")
cli.add_command(delete_document, name="delete")
cli.add_command(show_version_history, name="versions")
cli.add_command(compare_versions, name="compare")
cli.add_command(show_statistics, name="stats")
cli.add_command(explore, name="explore")


if __name__ == "__main__":
    cli()
