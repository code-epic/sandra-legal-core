"""
Stats Command - Estadísticas del sistema
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import json
from pathlib import Path
from collections import Counter

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

import chromadb
from indexers.chroma_indexer import ChromaIndexer

console = Console()


@click.command(name='stats')
@click.option('--host', default='localhost', help='Host de ChromaDB')
@click.option('--port', default=8200, help='Puerto de ChromaDB')
@click.option('--json-output', '-j', is_flag=True, help='Salida en formato JSON')
@click.option('--with-inventory', '-i', is_flag=True, help='Incluir inventario resumido')
def show_statistics(host: str, port: int, json_output: bool, with_inventory: bool):
    """
    Muestra estadísticas del sistema de documentos.
    
    Examples:
        sandralc stats
        sandralc stats --json-output
        sandralc stats --with-inventory
    """
    try:
        indexer = ChromaIndexer(host=host, port=port)
        stats = indexer.get_stats()
        
        # Obtener distribución por nivel Kelsen
        client = chromadb.HttpClient(host=host, port=port)
        collection = client.get_collection(name=indexer.collection_name)
        results = collection.get(limit=10000, include=['metadatas'])
        
        level_counts = Counter()
        for meta in results['metadatas']:
            level = meta.get('kelsen_level', '0')
            level_counts[level] += 1
        
        if json_output:
            output = {
                **stats,
                'kelsen_distribution': {
                    level: level_counts.get(level, 0)
                    for level in ['1', '2', '3', '4', '5', '6']
                }
            }
            console.print(json.dumps(output, indent=2, default=str))
            return
        
        # Panel de estadísticas
        console.print(Panel.fit(
            f"[bold blue]Estadísticas de sandralc[/bold blue]\n\n"
            f"Colección: {stats['collection_name']}\n"
            f"Total documentos: {stats['total_documents']}\n"
            f"Host: {stats['host']}:{stats['port']}",
            title="Sistema",
            border_style="blue"
        ))
        
        # Tabla de distribución por nivel Kelsen
        table = Table(title="Distribución por Nivel Kelsen")
        table.add_column("Nivel", style="cyan")
        table.add_column("Nombre", style="white")
        table.add_column("Cantidad", justify="right", style="green")
        
        levels = [
            ("1", "Constitución", level_counts.get('1', 0)),
            ("2", "Tratados Internacionales", level_counts.get('2', 0)),
            ("3", "Leyes", level_counts.get('3', 0)),
            ("4", "Decretos", level_counts.get('4', 0)),
            ("5", "Resoluciones", level_counts.get('5', 0)),
            ("6", "Actos Administrativos", level_counts.get('6', 0)),
        ]
        
        for level, name, count in levels:
            table.add_row(level, name, str(count))
        
        console.print(table)
        
        # Inventario resumido si se solicita
        if with_inventory:
            _show_inventory_summary(indexer)
        
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))


def _show_inventory_summary(indexer: ChromaIndexer):
    """Muestra un resumen del inventario en stats."""
    entries = indexer.inventory.list_all()
    inv_stats = indexer.inventory.stats()
    
    if not entries:
        console.print(f"\n[yellow]Inventario vacío[/yellow]")
        return
    
    console.print(f"\n[bold]Resumen del Inventario:[/bold]")
    console.print(f"  Archivos indexados: {inv_stats['total_files']}")
    console.print(f"  Total chunks: {inv_stats['total_chunks']}")
    console.print(f"  Tamaño total: {inv_stats['total_size_mb']} MB")
    
    # Contar por tipo MNP
    mnp_types = Counter()
    unidades = Counter()
    
    for entry in entries:
        mnp_tipo = entry.get('mnp_tipo', '') or 'No MNP'
        mnp_types[mnp_tipo] += 1
        
        unidad = entry.get('unidad_administrativa', '')
        if unidad:
            for u in unidad.split(';'):
                u = u.strip()
                if u:
                    unidades[u] += 1
    
    if mnp_types:
        console.print(f"\n[bold]Documentos por Tipo MNP:[/bold]")
        table = Table()
        table.add_column("Tipo", style="yellow")
        table.add_column("Cantidad", justify="right", style="green")
        
        for tipo, count in mnp_types.most_common():
            table.add_row(tipo, str(count))
        
        console.print(table)
    
    if unidades:
        console.print(f"\n[bold]Unidades Organizacionales:[/bold]")
        table = Table()
        table.add_column("Unidad", style="cyan")
        table.add_column("Documentos", justify="right", style="green")
        
        for unidad, count in unidades.most_common(10):
            table.add_row(unidad, str(count))
        
        console.print(table)
        if len(unidades) > 10:
            console.print(f"[dim]  ... y {len(unidades) - 10} unidades más[/dim]")
