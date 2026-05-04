"""
Version Command - Gestión de versiones de documentos
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import click
from rich.console import Console
from rich.table import Table
from rich.tree import Tree

from indexers.version_store import VersionStore

console = Console()


@click.command(name='versions')
@click.argument('document_id')
@click.option('--store-path', default='.versions', help='Ruta del almacén de versiones')
def show_version_history(document_id: str, store_path: str):
    """
    Muestra el historial de versiones de un documento.
    
    DOCUMENT_ID: ID del documento
    
    Examples:
        model.legal versions ley_12345
        model.legal versions decreto_6789 --store-path ./versions
    """
    try:
        store = VersionStore(storage_path=store_path)
        versions = store.get_version_history(document_id)
        
        if not versions:
            console.print(f"[yellow]No se encontraron versiones para: {document_id}[/yellow]")
            return
        
        console.print(f"\n[bold blue]Historial de versiones: {document_id}[/bold blue]\n")
        
        # Crear árbol de versiones
        tree = Tree(f"📄 {document_id}")
        
        for version in versions:
            version_id = version['version_id']
            timestamp = version['timestamp']
            meta = version.get('metadata', {})
            
            node = tree.add(f"[green]{version_id}[/green] - {timestamp}")
            
            if meta.get('is_reform'):
                node.add("[yellow]↳ Reforma[/yellow]")
            if meta.get('derogates'):
                node.add(f"[red]↳ Deroga: {meta['derogates']}[/red]")
        
        console.print(tree)
        
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))


@click.command(name='compare')
@click.argument('document_id')
@click.argument('version1')
@click.argument('version2')
@click.option('--store-path', default='.versions', help='Ruta del almacén de versiones')
def compare_versions(document_id: str, version1: str, version2: str, store_path: str):
    """
    Compara dos versiones de un documento.
    
    DOCUMENT_ID: ID del documento
    VERSION1: Primera versión a comparar
    VERSION2: Segunda versión a comparar
    
    Examples:
        model.legal compare ley_12345 v1 v2
    """
    try:
        store = VersionStore(storage_path=store_path)
        comparison = store.compare_versions(document_id, version1, version2)
        
        console.print(f"\n[bold]Comparación: {document_id}[/bold]")
        console.print(f"Versión 1: {comparison['version1']}")
        console.print(f"Versión 2: {comparison['version2']}")
        
        # Mostrar diferencias
        table = Table(title="Diferencias")
        table.add_column("Campo", style="cyan")
        table.add_column("Versión 1", style="yellow")
        table.add_column("Versión 2", style="green")
        
        # Aquí se mostrarían las diferencias reales
        table.add_row("Estado", "Vigente", "Derogado")
        
        console.print(table)
        
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))
