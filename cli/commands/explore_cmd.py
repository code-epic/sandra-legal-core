"""
Explore Command - Navegación estructurada de documentos legales
7 sub-modos (A-G) para exploración jerárquica:

A) Lista documentos indexados con metadata
B) Lista artículos de un documento específico (orden numérico)
C) Muestra jerarquía completa de un documento (Ley → Título → Capítulo → Artículo)
D) Busca departamento/gerencia con actividades extraídas
E) Evalúa procedimiento con Base Legal resuelta
F) Muestra contexto expandido de un artículo (±2 vecinos)
G) Extrae estructura de Manual/Instructivo
"""

from __future__ import annotations

import warnings
warnings.filterwarnings("ignore")

import os
import re
import json
import time
from typing import List, Optional, Dict, Any

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.tree import Tree

import chromadb
from chromadb.config import Settings

from parsers.chunk_metadata import normalize_article_number

console = Console()

KELSEN_NAMES = {
    "1": "Constitución",
    "2": "Ley Orgánica",
    "3": "Ley Ordinaria",
    "4": "Reglamento",
    "5": "Manual/Instructivo",
    "6": "Acto Administrativo",
}


def _connect_chroma(host: str = None, port: int = None, collection_name: str = "documentos_legales"):
    """Conecta a ChromaDB."""
    host = host or os.getenv("MODEL_LEGAL_CHROMA_HOST", "localhost")
    port = port or int(os.getenv("MODEL_LEGAL_CHROMA_PORT", "8200"))
    client = chromadb.HttpClient(host=host, port=port, settings=Settings(allow_reset=True))
    collection = client.get_collection(name=collection_name)
    return client, collection


def _get_all_documents(collection, limit: int = 500) -> List[Dict[str, Any]]:
    """Obtiene todos los documentos únicos indexados."""
    all_chunks = collection.get(limit=limit, include=["metadatas", "documents"])

    if not all_chunks or not all_chunks["ids"]:
        return []

    doc_map = {}
    for doc_id, text, meta in zip(
        all_chunks["ids"], all_chunks["documents"], all_chunks["metadatas"]
    ):
        source = meta.get("source_file", "Desconocido")
        if source not in doc_map:
            doc_map[source] = {
                "source_file": source,
                "document_id": meta.get("document_id", ""),
                "kelsen_level": meta.get("kelsen_level", ""),
                "document_type": meta.get("document_type", ""),
                "institution": meta.get("institution", ""),
                "chunk_count": 0,
                "has_articles": False,
                "has_org_fields": False,
                "org_unidad": meta.get("org_unidad_administrativa", ""),
                "mnp_tipo": meta.get("mnp_tipo", ""),
                "mnp_code": meta.get("mnp_code", ""),
            }
        doc_map[source]["chunk_count"] += 1
        if meta.get("article_title"):
            doc_map[source]["has_articles"] = True
        if meta.get("org_unidad_administrativa"):
            doc_map[source]["has_org_fields"] = True

    return sorted(doc_map.values(), key=lambda x: x["source_file"])


def _list_articles(collection, doc_filter: str = None) -> List[Dict[str, Any]]:
    """Lista todos los artículos de un documento, ordenados numéricamente."""
    all_chunks = collection.get(limit=3000, include=["metadatas", "documents"])

    if not all_chunks or not all_chunks["ids"]:
        return []

    articles = []
    for text, meta in zip(all_chunks["documents"], all_chunks["metadatas"]):
        article = meta.get("article_title", "")
        if not article:
            continue

        source = meta.get("source_file", "")
        if doc_filter and doc_filter.lower() not in source.lower():
            continue

        articles.append({
            "article": article,
            "normalized": normalize_article_number(article),
            "text": text[:200],
            "source": source,
            "title_desc": meta.get("title_desc", ""),
            "chapter_desc": meta.get("chapter_desc", ""),
        })

    articles.sort(key=lambda x: (x["source"], x["normalized"]))
    return articles


def _build_hierarchy_tree(collection, doc_filter: str = None) -> Tree:
    """Construye árbol jerárquico de un documento."""
    all_chunks = collection.get(limit=2000, include=["metadatas"])

    if not all_chunks or not all_chunks["ids"]:
        return Tree("Sin documentos")

    hierarchy = {}

    for meta in all_chunks["metadatas"]:
        source = meta.get("source_file", "Desconocido")
        if doc_filter and doc_filter.lower() not in source.lower():
            continue

        title = meta.get("title_desc", "Sin Título")
        chapter = meta.get("chapter_desc", "Sin Capítulo")
        article = meta.get("article_title", "")

        if source not in hierarchy:
            hierarchy[source] = {}
        if title not in hierarchy[source]:
            hierarchy[source][title] = {}
        if chapter not in hierarchy[source][title]:
            hierarchy[source][title][chapter] = []

        if article:
            hierarchy[source][title][chapter].append(article)

    tree = Tree("📚 Estructura Documental")

    for source, titles in hierarchy.items():
        doc_branch = tree.add(f"📄 {source}")

        for title, chapters in titles.items():
            title_branch = doc_branch.add(f"📑 {title}")

            for chapter, arts in chapters.items():
                chapter_branch = title_branch.add(f"📋 {chapter}")

                unique_arts = sorted(set(arts), key=normalize_article_number)
                for art in unique_arts:
                    chapter_branch.add(f"⚖️ Artículo {art}")

    return tree


def _search_department(collection, query: str) -> List[Dict[str, Any]]:
    """Busca departamento/gerencia y extrae actividades."""
    all_chunks = collection.get(limit=3000, include=["metadatas", "documents"])

    if not all_chunks or not all_chunks["ids"]:
        return []

    query_lower = query.lower()
    results = []

    for text, meta in zip(all_chunks["documents"], all_chunks["metadatas"]):
        score = 0

        org_fields = [
            meta.get("org_unidad_administrativa", ""),
            meta.get("org_objetivo_general", ""),
            meta.get("org_asunto", ""),
            meta.get("org_alcance", ""),
            meta.get("documento_nombre", ""),
            meta.get("org_keywords", ""),
        ]

        for field in org_fields:
            if query_lower in field.lower():
                score += 30

        terms = [w for w in re.findall(r'\b\w{3,}\b', query_lower)
                 if w not in {"de", "del", "la", "los", "las", "en", "para", "por", "con"}]
        for term in terms:
            for field in org_fields:
                if term in field.lower():
                    score += 15

        if score > 0:
            activities = _extract_activities(text)
            results.append({
                "source": meta.get("source_file", ""),
                "unidad": meta.get("org_unidad_administrativa", ""),
                "objetivo": meta.get("org_objetivo_general", ""),
                "asunto": meta.get("org_asunto", ""),
                "activities": activities,
                "text": text[:300],
                "score": min(score, 100),
            })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:20]


def _extract_activities(text: str) -> List[str]:
    """Extrae actividades/funciones de un texto usando patrones verbales."""
    activities = []

    verb_patterns = [
        r"(?:debe|deberá|tiene\s+que|es\s+responsable\s+de|le\s+corresponde|se\s+encarga\s+de)\s+([^\n\.]{10,100})",
        r"(?:realizar|ejecutar|administrar|gestionar|controlar|supervisar|coordinar|dirigir|procesar|verificar|autorizar|aprobar|registrar|elaborar|presentar|informar|evaluar|planificar|organizar)\s+([^\n\.]{10,100})",
    ]

    for pattern in verb_patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            activity = match.group(0).strip()
            if len(activity) > 10 and activity not in activities:
                activities.append(activity[:150])

    return activities[:10]


def _evaluate_procedure(collection, query: str) -> Dict[str, Any]:
    """Evalúa un procedimiento resolviendo Base Legal."""
    from search.legal_router import LegalRouter
    from search.cross_reference_resolver import CrossReferenceResolver, CitationParser

    router = LegalRouter()
    citation_parser = CitationParser()
    resolver = CrossReferenceResolver(collection)

    all_chunks = collection.get(limit=2000, include=["metadatas", "documents"])

    if not all_chunks or not all_chunks["ids"]:
        return {"status": "error", "message": "No hay documentos indexados"}

    results = []
    citations_found = []

    for text, meta in zip(all_chunks["documents"], all_chunks["metadatas"]):
        query_lower = query.lower()
        score = 0

        if query_lower in text.lower():
            score += 20

        terms = [w for w in re.findall(r'\b\w{3,}\b', query_lower)
                 if w not in {"de", "del", "la", "los", "las", "en", "para", "por", "con"}]
        for term in terms:
            if term in text.lower():
                score += 5

        if score > 0:
            citations = citation_parser.parse_base_legal_section(text)
            if not citations:
                citations = citation_parser.parse_inline_citations(text)

            if citations:
                citations_found.extend(citations)

            results.append({
                "source": meta.get("source_file", ""),
                "text": text[:500],
                "score": score,
                "citations": citations,
            })

    results.sort(key=lambda x: x["score"], reverse=True)

    resolved_citations = []
    for citation in citations_found[:5]:
        res = resolver._resolve_single(citation)
        if res:
            resolved_citations.append(res)

    cross_ref_context = resolver.format_cross_reference_context(resolved_citations)

    return {
        "status": "complete",
        "results": results[:10],
        "citations_found": len(citations_found),
        "resolved_citations": len(resolved_citations),
        "cross_reference_context": cross_ref_context,
        "evaluation_prompt": router.build_prompt(
            query,
            router.detect_intent(query),
            cross_ref_context + "\n\n" + "\n".join([r["text"] for r in results[:5]]),
        ),
    }


def _expand_article_context(collection, article_query: str, window: int = 2, truncate: int = 0) -> str:
    """
    Expande un artículo con contexto de vecinos (±N artículos).
    Por defecto muestra el contenido completo. Use truncate=N para limitar.
    """
    all_chunks = collection.get(limit=3000, include=["metadatas", "documents"])

    if not all_chunks or not all_chunks["ids"]:
        return "No se encontraron documentos."

    target_num = 0
    target_source = ""
    target_text = ""

    for text, meta in zip(all_chunks["documents"], all_chunks["metadatas"]):
        art = meta.get("article_title", "")
        if not art:
            continue

        art_num = normalize_article_number(art)
        if art_num == 0:
            continue

        # Compara normalizado
        query_num = normalize_article_number(article_query)
        if query_num > 0 and art_num == query_num:
            target_num = art_num
            target_source = meta.get("source_file", "")
            target_text = text
            break

    if target_num == 0:
        return f"No se encontró el artículo '{article_query}'."

    neighbors = {"before": [], "after": []}

    for text, meta in zip(all_chunks["documents"], all_chunks["metadatas"]):
        art = meta.get("article_title", "")
        if not art or meta.get("source_file", "") != target_source:
            continue

        art_num = normalize_article_number(art)
        if art_num == 0 or art_num == target_num:
            continue

        diff = art_num - target_num
        if 0 < diff <= window:
            neighbors["after"].append({"article": art, "text": text, "distance": diff})
        elif -window <= diff < 0:
            neighbors["before"].append({"article": art, "text": text, "distance": abs(diff)})

    neighbors["before"].sort(key=lambda x: x["distance"])
    neighbors["after"].sort(key=lambda x: x["distance"])

    def fmt_text(text: str, prefix: str = "   ") -> str:
        if truncate > 0 and len(text) > truncate:
            return f"{prefix}{text[:truncate]}..."
        return f"{prefix}{text}"

    parts = [f"📄 Documento: {target_source}", ""]

    for n in neighbors["before"]:
        parts.append(f"🔙 Art. {n['article']} (anterior)")
        parts.append(fmt_text(n['text']))
        parts.append("")

    parts.append(f"⭐ ARTÍCULO {article_query} (completo)")
    parts.append(fmt_text(target_text))
    parts.append("")

    for n in neighbors["after"]:
        parts.append(f"🔜 Art. {n['article']} (posterior)")
        parts.append(fmt_text(n['text']))
        parts.append("")

    return "\n".join(parts)


def _extract_manual_structure(collection, doc_filter: str = None) -> Dict[str, Any]:
    """Extrae estructura completa de un Manual/Instructivo."""
    all_chunks = collection.get(limit=2000, include=["metadatas", "documents"])

    if not all_chunks or not all_chunks["ids"]:
        return {}

    structure = {
        "document_name": "",
        "mnp_tipo": "",
        "mnp_code": "",
        "unidad_administrativa": "",
        "objetivo_general": "",
        "base_legal": "",
        "sections": [],
        "articles": [],
    }

    for meta in all_chunks["metadatas"]:
        source = meta.get("source_file", "")
        if doc_filter and doc_filter.lower() not in source.lower():
            continue

        if not structure["document_name"]:
            structure["document_name"] = source
            structure["mnp_tipo"] = meta.get("mnp_tipo", "")
            structure["mnp_code"] = meta.get("mnp_code", "")
            structure["unidad_administrativa"] = meta.get("org_unidad_administrativa", "")
            structure["objetivo_general"] = meta.get("org_objetivo_general", "")
            structure["base_legal"] = meta.get("org_base_legal", "")

        title = meta.get("title_desc", "")
        chapter = meta.get("chapter_desc", "")
        article = meta.get("article_title", "")

        section_key = f"{title} → {chapter}" if title and chapter else (title or chapter or "General")

        existing = next((s for s in structure["sections"] if s["name"] == section_key), None)
        if not existing:
            structure["sections"].append({
                "name": section_key,
                "articles": [],
                "content_preview": "",
            })

        if article:
            entry = {"article": article, "normalized": normalize_article_number(article)}
            if entry not in structure["articles"]:
                structure["articles"].append(entry)

                for section in structure["sections"]:
                    if section["name"] == section_key:
                        section["articles"].append(article)

    structure["articles"].sort(key=lambda x: x["normalized"])
    return structure


@click.group(name="explore")
def explore():
    """
    Explorador estructurado de documentos legales.

    7 modos de exploración:
      docs       Lista documentos indexados con metadata
      articles   Lista artículos de un documento (orden numérico)
      tree       Muestra jerarquía (Ley → Título → Capítulo → Artículo)
      dept       Busca departamento/gerencia con actividades
      evaluate   Evalúa procedimiento con Base Legal
      article    Contexto expandido de artículo (±2 vecinos)
      manual     Estructura de Manual/Instructivo
    """
    pass


@explore.command(name="docs")
@click.option("--host", default=None, help="Host de ChromaDB")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB")
@click.option("--json", "-j", "json_output", is_flag=True, help="Salida JSON")
def explore_docs(host: Optional[str], port: Optional[int], json_output: bool):
    """Lista documentos indexados con metadata."""
    _, collection = _connect_chroma(host, port)
    docs = _get_all_documents(collection)

    if json_output:
        click.echo(json.dumps(docs, indent=2, ensure_ascii=False))
        return

    table = Table(title=f"📚 Documentos Indexados ({len(docs)})")
    table.add_column("#", style="cyan")
    table.add_column("Documento", style="green")
    table.add_column("Tipo", style="yellow")
    table.add_column("Kelsen", style="magenta")
    table.add_column("Chunks", style="blue")
    table.add_column("Unidad", style="dim")

    for i, doc in enumerate(docs, 1):
        kelsen_name = KELSEN_NAMES.get(str(doc["kelsen_level"]), str(doc["kelsen_level"]))
        table.add_row(
            str(i),
            doc["source_file"][:40],
            doc.get("mnp_tipo", doc["document_type"])[:20] or "-",
            kelsen_name[:15],
            str(doc["chunk_count"]),
            doc.get("org_unidad", "")[:25] or "-",
        )

    console.print(table)


@explore.command(name="articles")
@click.argument("doc_filter", required=False)
@click.option("--host", default=None, help="Host de ChromaDB")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB")
@click.option("--json", "-j", "json_output", is_flag=True, help="Salida JSON")
def explore_articles(doc_filter: Optional[str], host: Optional[str], port: Optional[int], json_output: bool):
    """Lista artículos de un documento específico (orden numérico)."""
    _, collection = _connect_chroma(host, port)
    articles = _list_articles(collection, doc_filter)

    if json_output:
        click.echo(json.dumps(articles, indent=2, ensure_ascii=False))
        return

    if not articles:
        console.print("[yellow]No se encontraron artículos[/yellow]")
        return

    table = Table(title=f"⚖️ Artículos ({len(articles)})")
    table.add_column("#", style="cyan")
    table.add_column("Artículo", style="green")
    table.add_column("Documento", style="yellow")
    table.add_column("Título", style="dim")
    table.add_column("Capítulo", style="dim")

    for i, art in enumerate(articles, 1):
        table.add_row(
            str(i),
            f"Art. {art['article']}",
            art["source"][:35],
            art["title_desc"][:30] or "-",
            art["chapter_desc"][:30] or "-",
        )

    console.print(table)


@explore.command(name="tree")
@click.argument("doc_filter", required=False)
@click.option("--host", default=None, help="Host de ChromaDB")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB")
def explore_tree(doc_filter: Optional[str], host: Optional[str], port: Optional[int]):
    """Muestra jerarquía completa (Ley → Título → Capítulo → Artículo)."""
    _, collection = _connect_chroma(host, port)
    tree = _build_hierarchy_tree(collection, doc_filter)
    console.print(tree)


@explore.command(name="dept")
@click.argument("query")
@click.option("--host", default=None, help="Host de ChromaDB")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB")
@click.option("--json", "-j", "json_output", is_flag=True, help="Salida JSON")
def explore_dept(query: str, host: Optional[str], port: Optional[int], json_output: bool):
    """Busca departamento/gerencia con actividades extraídas."""
    _, collection = _connect_chroma(host, port)
    results = _search_department(collection, query)

    if json_output:
        click.echo(json.dumps(results, indent=2, ensure_ascii=False))
        return

    if not results:
        console.print(f"[yellow]No se encontraron resultados para '{query}'[/yellow]")
        return

    console.print(f"\n[bold cyan]🏢 Resultados para: {query}[/bold cyan]\n")

    for i, res in enumerate(results, 1):
        panel_lines = []
        if res["unidad"]:
            panel_lines.append(f"[bold]Unidad:[/bold] {res['unidad']}")
        if res["objetivo"]:
            panel_lines.append(f"[bold]Objetivo:[/bold] {res['objetivo'][:150]}")
        if res["asunto"]:
            panel_lines.append(f"[bold]Asunto:[/bold] {res['asunto'][:150]}")

        if res["activities"]:
            panel_lines.append("[bold]Actividades:[/bold]")
            for act in res["activities"][:5]:
                panel_lines.append(f"  • {act[:100]}")

        panel_lines.append(f"[dim]Fuente: {res['source']}[/dim]")

        console.print(Panel("\n".join(panel_lines), title=f"[{i}] Score: {res['score']}"))


@explore.command(name="evaluate")
@click.argument("query")
@click.option("--host", default=None, help="Host de ChromaDB")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB")
@click.option("--json", "-j", "json_output", is_flag=True, help="Salida JSON")
def evaluate_procedure_cmd(query: str, host: Optional[str], port: Optional[int], json_output: bool):
    """Evalúa procedimiento resolviendo Base Legal."""
    start = time.time()
    _, collection = _connect_chroma(host, port)
    result = _evaluate_procedure(collection, query)

    if json_output:
        output = {
            "query": query,
            "status": result["status"],
            "citations_found": result["citations_found"],
            "resolved_citations": result["resolved_citations"],
            "results": [{"source": r["source"], "score": r["score"]} for r in result["results"]],
            "elapsed": round(time.time() - start, 2),
        }
        click.echo(json.dumps(output, indent=2, ensure_ascii=False))
        return

    console.print(f"\n[bold cyan]🔍 Evaluación: {query}[/bold cyan]\n")
    console.print(f"[dim]Citas encontradas: {result['citations_found']} | Resueltas: {result['resolved_citations']}[/dim]\n")

    for i, res in enumerate(result["results"][:5], 1):
        console.print(f"[bold]{i}. {res['source']}[/bold] (score: {res['score']})")
        console.print(f"[dim]{res['text'][:200]}...[/dim]\n")

    if result["cross_reference_context"]:
        console.print(Panel(result["cross_reference_context"], title="📎 Base Legal Resuelta", border_style="cyan"))


@explore.command(name="article")
@click.argument("article_query")
@click.option("--window", "-w", default=2, type=int, help="Ventana de artículos vecinos")
@click.option("--host", default=None, help="Host de ChromaDB")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB")
def explore_article(article_query: str, window: int, host: Optional[str], port: Optional[int]):
    """Muestra contexto expandido de artículo (±N vecinos)."""
    _, collection = _connect_chroma(host, port)
    context = _expand_article_context(collection, article_query, window)

    console.print(Panel(context, title=f"📖 Art. {article_query} (ventana ±{window})", border_style="green"))


@explore.command(name="manual")
@click.argument("doc_filter", required=False)
@click.option("--host", default=None, help="Host de ChromaDB")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB")
@click.option("--json", "-j", "json_output", is_flag=True, help="Salida JSON")
def explore_manual(doc_filter: Optional[str], host: Optional[str], port: Optional[int], json_output: bool):
    """Extrae estructura completa de Manual/Instructivo."""
    _, collection = _connect_chroma(host, port)
    structure = _extract_manual_structure(collection, doc_filter)

    if json_output:
        click.echo(json.dumps(structure, indent=2, ensure_ascii=False))
        return

    if not structure.get("document_name"):
        console.print("[yellow]No se encontró manual[/yellow]")
        return

    console.print(f"\n[bold cyan]📋 {structure['document_name']}[/bold cyan]\n")

    if structure["mnp_tipo"]:
        console.print(f"[bold]Tipo:[/bold] {structure['mnp_tipo']}")
    if structure["mnp_code"]:
        console.print(f"[bold]Código:[/bold] {structure['mnp_code']}")
    if structure["unidad_administrativa"]:
        console.print(f"[bold]Unidad:[/bold] {structure['unidad_administrativa']}")
    if structure["objetivo_general"]:
        console.print(f"[bold]Objetivo:[/bold] {structure['objetivo_general'][:150]}")

    console.print(f"\n[bold]Secciones ({len(structure['sections'])}):[/bold]\n")

    for section in structure["sections"]:
        arts = section["articles"]
        console.print(f"  📑 {section['name']}")
        if arts:
            arts_str = ", ".join([f"Art. {a}" for a in arts[:10]])
            console.print(f"     {arts_str}")
        console.print("")

    console.print(f"[dim]Total artículos: {len(structure['articles'])}[/dim]")
