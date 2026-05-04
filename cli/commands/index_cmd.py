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
        sandralc index ./documentos/ley.pdf
        sandralc index ./documentos/ --recursive
        sandralc index ./documentos/ --reset
        sandralc index ./documentos/ --force       # Re-indexar duplicados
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
@click.option('--detail', '-d', is_flag=True, help='Mostrar inventario detallado con información organizacional')
def show_inventory(host: str, port: int, detail: bool):
    """
    Muestra el inventario de archivos indexados.
    
    Con --detail muestra información organizacional completa:
    unidad administrativa, tipo MNP, keywords, ruta del documento.
    """
    try:
        indexer = ChromaIndexer(host=host, port=port)
        entries = indexer.inventory.list_all()
        stats = indexer.inventory.stats()
        
        if not entries:
            console.print("[yellow]Inventario vacío[/yellow]")
            return
        
        if detail:
            _show_inventory_detail(entries, stats)
        else:
            _show_inventory_summary(entries, stats)
        
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))


def _show_inventory_summary(entries: list, stats: dict):
    """Muestra inventario resumen (default)."""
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


def _show_inventory_detail(entries: list, stats: dict):
    """Muestra inventario detallado con información organizacional."""
    from rich.panel import Panel
    from rich.table import Table
    
    console.print(f"[blue]Inventario Detallado de Archivos Indexados[/blue]")
    console.print()
    
    # Tabla principal con información organizacional
    table = Table()
    table.add_column("#", style="cyan")
    table.add_column("Archivo", style="green")
    table.add_column("Tipo MNP", style="yellow")
    table.add_column("Unidad Administrativa", style="blue")
    table.add_column("Keywords", style="magenta")
    table.add_column("Ruta", style="dim")
    table.add_column("Chunks", justify="right")
    
    for i, entry in enumerate(entries, 1):
        mnp_tipo = entry.get('mnp_tipo', '') or '-'
        unidad = entry.get('unidad_administrativa', '') or '-'
        keywords = entry.get('org_keywords', '') or '-'
        ruta = entry.get('abs_path', '') or '-'
        
        # Truncar valores largos
        if len(mnp_tipo) > 25:
            mnp_tipo = mnp_tipo[:22] + '...'
        if len(unidad) > 30:
            unidad = unidad[:27] + '...'
        if len(keywords) > 25:
            keywords = keywords[:22] + '...'
        if len(ruta) > 35:
            ruta = '...' + ruta[-32:]
        
        table.add_row(
            str(i),
            entry.get('file_name', ''),
            mnp_tipo,
            unidad,
            keywords,
            ruta,
            str(entry.get('chunks_count', 0)),
        )
    
    console.print(table)
    console.print()
    console.print(f"[dim]Total: {stats['total_files']} archivos | {stats['total_chunks']} chunks | {stats['total_size_mb']} MB[/dim]")
    
    # Mostrar documentos por tipo MNP
    mnp_types = {}
    for entry in entries:
        tipo = entry.get('mnp_tipo', '') or 'No MNP'
        if tipo not in mnp_types:
            mnp_types[tipo] = []
        mnp_types[tipo].append(entry.get('file_name', ''))
    
    if mnp_types:
        console.print(f"\n[bold]Documentos por Tipo MNP:[/bold]")
        for tipo, files in sorted(mnp_types.items()):
            console.print(f"  [yellow]{tipo}[/yellow]: {len(files)} documento(s)")
            for f in files[:3]:  # Mostrar primeros 3
                console.print(f"    - {f}")
            if len(files) > 3:
                console.print(f"    ... y {len(files) - 3} más")
    
    # Mostrar unidades organizacionales
    unidades = {}
    for entry in entries:
        unidad = entry.get('unidad_administrativa', '')
        if unidad:
            for u in unidad.split(';'):
                u = u.strip()
                if u:
                    if u not in unidades:
                        unidades[u] = []
                    unidades[u].append(entry.get('file_name', ''))
    
    if unidades:
        console.print(f"\n[bold]Unidades Organizacionales:[/bold]")
        for unidad, files in sorted(unidades.items()):
            console.print(f"  [cyan]{unidad}[/cyan]: {len(files)} documento(s)")


@click.command(name='delete')
@click.argument('identifier')
@click.option('--by', type=click.Choice(['md5', 'filename', 'document_id']), default='md5',
              help='Tipo de identificador')
@click.option('--host', default='localhost', help='Host de ChromaDB')
@click.option('--port', default=8200, help='Puerto de ChromaDB')
@click.option('--force', '-f', is_flag=True, help='Confirmar eliminación sin preguntar')
@click.option('--dry-run', is_flag=True, help='Mostrar qué se eliminaría sin ejecutar')
def delete_document(
    identifier: str,
    by: str,
    host: str,
    port: int,
    force: bool,
    dry_run: bool,
):
    """
    Elimina un documento del inventario y de ChromaDB.
    
    IDENTIFIER: MD5, nombre de archivo o ID del documento
    
    Examples:
        sandralc delete abc123def456                          # Por MD5 (default)
        sandralc delete ley_2166_abc12345 --by document_id   # Por document_id
        sandralc delete decreto-2166.pdf --by filename       # Por nombre de archivo
        sandralc delete abc123def456 --dry-run               # Vista previa
    """
    try:
        indexer = ChromaIndexer(host=host, port=port)
        
        # Buscar documento a eliminar
        if by == 'md5':
            entry = indexer.inventory.check_md5(identifier)
            if not entry:
                console.print(f"[red]No se encontró documento con MD5: {identifier}[/red]")
                return
            document_id = entry.get('document_id', '')
            file_name = entry.get('file_name', '')
            md5 = identifier
        elif by == 'filename':
            entries = indexer.inventory.list_all()
            entry = None
            for e in entries:
                if e.get('file_name', '') == identifier:
                    entry = e
                    break
            if not entry:
                console.print(f"[red]No se encontró documento con nombre: {identifier}[/red]")
                return
            document_id = entry.get('document_id', '')
            file_name = entry.get('file_name', '')
            md5 = entry.get('md5', '')
        elif by == 'document_id':
            entries = indexer.inventory.list_all()
            entry = None
            for e in entries:
                if e.get('document_id', '') == identifier:
                    entry = e
                    break
            if not entry:
                console.print(f"[red]No se encontró documento con ID: {identifier}[/red]")
                return
            document_id = identifier
            file_name = entry.get('file_name', '')
            md5 = entry.get('md5', '')
        else:
            console.print(f"[red]Tipo de identificador no válido: {by}[/red]")
            return
        
        # Mostrar información del documento a eliminar
        console.print(f"[yellow]Documento a eliminar:[/yellow]")
        console.print(f"  Archivo: {file_name}")
        console.print(f"  MD5: {md5}")
        console.print(f"  Document ID: {document_id}")
        console.print(f"  Chunks: {entry.get('chunks_count', 0)}")
        console.print(f"  Indexado: {entry.get('indexed_at', '')[:19]}")
        
        if dry_run:
            console.print(f"\n[yellow]DRY RUN: No se eliminó nada[/yellow]")
            return
        
        # Confirmar eliminación
        if not force:
            confirm = click.confirm(f"\n¿Eliminar este documento y sus {entry.get('chunks_count', 0)} chunks de ChromaDB?")
            if not confirm:
                console.print("[dim]Operación cancelada[/dim]")
                return
        
        # Eliminar chunks de ChromaDB
        console.print(f"[blue]Eliminando chunks de ChromaDB...[/blue]")
        indexer._delete_document_chunks(document_id)
        
        # Eliminar del inventario
        console.print(f"[blue]Eliminando del inventario...[/blue]")
        indexer.inventory.remove(md5)
        
        console.print(f"[green]✓ Documento eliminado exitosamente[/green]")
        console.print(f"  Archivo: {file_name}")
        console.print(f"  Chunks eliminados de ChromaDB")
        
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))
