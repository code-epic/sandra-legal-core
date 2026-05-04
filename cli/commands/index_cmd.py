"""
Index Command - Indexación de documentos con deduplicación por MD5
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from pathlib import Path

import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from indexers.chroma_indexer import ChromaIndexer
from parsers.parser_factory import ParserFactory

console = Console()


@click.command(name='index')
@click.argument('path')
@click.option('--recursive', '-r', is_flag=True, help='Indexar recursivamente')
@click.option('--host', default='localhost', help='Host de ChromaDB')
@click.option('--port', default=8200, help='Puerto de ChromaDB')
@click.option('--reset', is_flag=True, help='Reiniciar colección antes de indexar')
@click.option('--force', '-f', is_flag=True, help='Forzar re-indexación si ya existe')
def index_directory(
    path: str,
    recursive: bool,
    host: str,
    port: int,
    reset: bool,
    force: bool,
):
    """
    Indexa documentos en ChromaDB.
    
    PATH: Ruta al archivo o directorio a indexar
    
    Examples:
        model.legal index ./documentos/ley.pdf
        model.legal index ./documentos/ --recursive
        model.legal index ./documentos/ --reset
        model.legal index ./documentos/ --force       # Re-indexar duplicados
    """
    try:
        indexer = ChromaIndexer(host=host, port=port)
        
        if reset:
            console.print("[yellow]Reiniciando colección...[/yellow]")
            indexer.reset_collection()
        
        target_path = Path(path)
        
        if target_path.is_file():
            # Indexar archivo único
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task(f"Indexando {target_path.name}...", total=None)
                result = indexer.index_file(str(target_path), force=force)
                progress.update(task, completed=True)
            
            _show_file_result(result)
                
        elif target_path.is_dir():
            # Indexar directorio
            console.print(f"[blue]Indexando directorio: {path}[/blue]")
            
            # Contar archivos soportados
            files_to_index = []
            pattern = '**/*' if recursive else '*'
            for file_path in target_path.glob(pattern):
                if file_path.is_file() and ParserFactory.can_parse(str(file_path)):
                    files_to_index.append(file_path)
            
            if not files_to_index:
                console.print("[yellow]No se encontraron archivos soportados[/yellow]")
                return
            
            console.print(f"Archivos encontrados: {len(files_to_index)}")
            
            # Indexar con progreso
            success_count = 0
            duplicate_count = 0
            error_count = 0
            
            with Progress(console=console) as progress:
                task = progress.add_task("Indexando...", total=len(files_to_index))
                
                for file_path in files_to_index:
                    result = indexer.index_file(str(file_path), force=force)
                    
                    if result.get('duplicate'):
                        duplicate_count += 1
                    elif result['success']:
                        success_count += 1
                    else:
                        error_count += 1
                        console.print(f"[red]✗[/red] {file_path.name}: {result.get('error', 'Unknown')}")
                    
                    progress.update(task, advance=1)
            
            summary = f"[green]✓ Completado:[/green] {success_count} nuevos"
            if duplicate_count:
                summary += f", [yellow]{duplicate_count} ya existentes[/yellow]"
            if error_count:
                summary += f", [red]{error_count} errores[/red]"
            console.print(f"\n{summary}")
            
            # Mostrar estadísticas
            stats = indexer.get_stats()
            console.print(f"\n[dim]Total documentos en colección: {stats['total_documents']}[/dim]")
            
        else:
            console.print(f"[red]Ruta no encontrada: {path}[/red]")
            
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))


def _show_file_result(result: dict):
    """Muestra el resultado de indexar un archivo único."""
    if result.get('duplicate'):
        existing = result.get('existing_document', {})
        console.print(f"[yellow]⚠ Ya indexado[/yellow] {result.get('file', '')}")
        console.print(f"  MD5: [dim]{result.get('md5', '')}[/dim]")
        console.print(f"  Documento: {existing.get('file_name', '')}")
        console.print(f"  Chunks: {existing.get('chunks', 0)}")
        console.print(f"  Indexado: {existing.get('indexed_at', '')[:19]}")
        console.print(f"\n[dim]Usa --force para re-indexar[/dim]")
    elif result['success']:
        console.print(f"[green]✓[/green] Indexado: {result['document_id']}")
        console.print(f"  Chunks: {result['chunks_indexed']}")
        classification = result.get('classification', {})
        if classification:
            console.print(f"  Nivel: {classification.get('level_name', '')} ({classification.get('level', '')})")
            console.print(f"  Tipo: {classification.get('document_type', '')}")
    else:
        console.print(f"[red]✗[/red] Error: {result.get('error', 'Unknown')}")


@click.command(name='index-file')
@click.argument('file_path')
@click.option('--host', default='localhost', help='Host de ChromaDB')
@click.option('--port', default=8200, help='Puerto de ChromaDB')
@click.option('--force', '-f', is_flag=True, help='Forzar re-indexación')
def index_file(file_path: str, host: str, port: int, force: bool):
    """
    Indexa un único archivo (alias de 'index').
    
    FILE_PATH: Ruta al archivo
    """
    ctx = click.get_current_context()
    ctx.invoke(index_directory, path=file_path, recursive=False, host=host, port=port, reset=False, force=force)


@click.command(name='inventory')
@click.option('--host', default='localhost', help='Host de ChromaDB')
@click.option('--port', default=8200, help='Puerto de ChromaDB')
def show_inventory(host: str, port: int):
    """
    Muestra el inventario de archivos indexados.
    """
    try:
        indexer = ChromaIndexer(host=host, port=port)
        entries = indexer.inventory.list_all()
        stats = indexer.inventory.stats()
        
        if not entries:
            console.print("[yellow]Inventario vacío[/yellow]")
            return
        
        console.print(f"[blue]Inventario de archivos indexados[/blue]")
        console.print()
        
        table = Table()
        table.add_column("#", style="cyan")
        table.add_column("Archivo", style="green")
        table.add_column("Chunks", justify="right")
        table.add_column("MD5", style="dim")
        table.add_column("Nivel K.", style="yellow")
        table.add_column("Tipo", style="blue")
        table.add_column("Indexado")
        
        for i, entry in enumerate(entries, 1):
            table.add_row(
                str(i),
                entry.get('file_name', ''),
                str(entry.get('chunks_count', 0)),
                entry.get('md5', '')[:12] + '...',
                str(entry.get('kelsen_level', '')),
                entry.get('document_type', '')[:20],
                entry.get('indexed_at', '')[:19],
            )
        
        console.print(table)
        console.print()
        console.print(f"[dim]Total: {stats['total_files']} archivos | {stats['total_chunks']} chunks | {stats['total_size_mb']} MB[/dim]")
        
        # Detectar duplicados por nombre diferente
        duplicates = indexer.inventory.get_duplicate_candidates()
        if duplicates:
            console.print(f"\n[yellow]⚠ Posibles duplicados (mismo MD5, diferente nombre):[/yellow]")
            for md5, names in duplicates.items():
                console.print(f"  MD5: {md5[:12]}...")
                for name in names:
                    console.print(f"    - {name}")
        
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))
