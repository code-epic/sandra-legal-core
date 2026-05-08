"""
MCP Server - Model.Legal - Servidor MCP para búsqueda legal en ChromaDB
Expone herramientas de búsqueda para opencode y otros clientes MCP.

Soporta Gemini (cloud) y Ollama (local) con detección automática de provider.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

# Importar componentes de sandralc
sys.path.insert(0, str(Path(__file__).parent))

import chromadb
from core.utils import generate_vector

# Configurar ChromaDB
CHROMA_HOST = os.getenv("MODEL_LEGAL_CHROMA_HOST", "localhost")
CHROMA_PORT = int(os.getenv("MODEL_LEGAL_CHROMA_PORT", "8200"))
COLLECTION_NAME = os.getenv("MODEL_LEGAL_COLLECTION", "documentos_legales")
DEFAULT_LLM = os.getenv("MODEL_LEGAL_LLM_MODEL", "gemini-2.5-flash")

# Regex para detectar artículos
_RE_ART = re.compile(r"[Aa]rt[ií]culo\s+(\d+)", re.IGNORECASE)

# Niveles Kelsen (alineados con KelsenClassifier)
KELSEN_LEVELS = {
    "1": "Constitución",
    "2": "Ley Orgánica",
    "3": "Ley Ordinaria",
    "4": "Reglamento/Norma Administrativa",
    "5": "Manual/Instructivo",
    "6": "Acto Individual",
}

_LEVEL_MAP = {
    "constitucion": "1",
    "tratados": "2",
    "leyes": "3",
    "decretos": "4",
    "resoluciones": "5",
    "actos": "6",
}

_SYSTEM_PROMPT = """Eres un consultor experto en el sistema normativo, jurídico y operativo venezolano. 
Dominas la jerarquía legal (Pirámide de Kelsen), la ingeniería de procesos administrativos y la arquitectura de Manuales de Normas y Procedimientos (MNP).

INSTRUCCIONES:
1. Análisis Multi-nivel: Analiza el CONTEXTO proporcionado tanto desde la perspectiva jurídica (validez, rango, vigencia) como operativa (flujos, pasos, responsabilidades).
2. Documentos Legales: Cita con precisión artículos, capítulos y gacetas. Usa terminología técnica jurídica venezolana.
3. Manuales y MNP: Para consultas sobre procedimientos, identifica códigos (ej. XX-XX-X-00-0), pasos secuenciales, cargos responsables y formularios asociados.
4. Tono Ejecutivo: Responde de forma profesional, técnica y orientada a la ejecución, como un experto que guía a un usuario en el cumplimiento de una norma o la ejecución de un proceso.
5. Limitación de Contexto: Si el contexto no contiene el paso específico de un proceso o el artículo exacto, indica qué información falta para dar una respuesta concluyente."""


def _detect_provider(model: str) -> str:
    """Detecta provider: ':' → ollama, 'gemini' → gemini, default → gemini."""
    if ":" in model:
        return "ollama"
    return "gemini"


def _connect():
    """Conectar a ChromaDB y retornar colección."""
    client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    return client.get_collection(name=COLLECTION_NAME)


def _build_where(kelsen_level: Optional[str] = None) -> Optional[dict]:
    """Construir filtro ChromaDB por nivel Kelsen."""
    if kelsen_level:
        lv = _LEVEL_MAP.get(kelsen_level.lower(), kelsen_level)
        return {"kelsen_level": lv}
    return None


def _format_result(result: dict) -> dict:
    """Formatear resultado para respuesta JSON limpia."""
    meta = result["metadata"]
    level_str = str(meta.get("kelsen_level", "0"))
    return {
        "rank": result["rank"],
        "score": result.get("relevance_score", 0),
        "kelsen_level": int(level_str) if level_str.isdigit() else 0,
        "kelsen_name": KELSEN_LEVELS.get(level_str, "Desconocido"),
        "article": meta.get("article_title", ""),
        "document_type": meta.get("document_type", ""),
        "source_file": meta.get("source_file", ""),
        "text": result["text"],
    }


def _call_gemini(model: str, prompt: str) -> str:
    """Genera respuesta con Google Gemini."""
    import google.generativeai as genai

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY no configurada")

    genai.configure(api_key=api_key)
    gen_model = genai.GenerativeModel(model)
    response = gen_model.generate_content(
        prompt, generation_config={"temperature": 0.1, "max_output_tokens": 800}
    )
    return response.text


def _call_ollama(model: str, prompt: str) -> str:
    """Genera respuesta con Ollama vía HTTP API (compatible con cualquier Python)."""
    import urllib.request
    import json

    ollama_url = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    data = json.dumps(
        {"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0.1}}
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{ollama_url}/api/generate", data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        result = json.loads(response.read().decode("utf-8"))

    return result.get("response", "").strip()


def _clean_thinking(text: str) -> str:
    """Elimina tags de thinking/reasoning del texto."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = re.sub(r"\[think\].*?\[/think\]", "", text, flags=re.DOTALL)
    return text.strip()


def _llm_answer(query: str, context: str, model: str = None) -> str:
    """Genera respuesta con detección automática de provider."""
    model = model or DEFAULT_LLM
    provider = _detect_provider(model)
    prompt = f"""{_SYSTEM_PROMPT}

CONTEXTO LEGAL:
{context}

CONSULTA:
{query}

RESPUESTA:"""

    if provider == "gemini":
        return _clean_thinking(_call_gemini(model, prompt))
    elif provider == "ollama":
        return _clean_thinking(_call_ollama(model, prompt))
    raise ValueError(f"Provider desconocido: {model}")


mcp = FastMCP("sandralc")


@mcp.tool()
def search_legal(
    query: str,
    n_results: int = 5,
    kelsen_level: Optional[str] = None,
    model: Optional[str] = None,
) -> dict:
    """
    Busca documentos legales en ChromaDB con búsqueda semántica y respuesta LLM opcional.

    Args:
        query: Texto de búsqueda en español
        n_results: Número máximo de resultados (default: 5)
        kelsen_level: Filtrar por nivel Kelsen: constitucion, tratados, leyes, decretos, resoluciones, actos
        model: Modelo LLM para generar respuesta. Si contiene ':' usa Ollama (ej: gemma3:4b), sino Gemini (ej: gemini-2.5-flash). Si no se especifica, solo retorna resultados sin LLM.
    """
    try:
        collection = _connect()
        where = _build_where(kelsen_level)

        query_embedding = generate_vector(query)
        if not query_embedding:
            return {"error": "Error generando embeddings"}

        kwargs = {
            "query_embeddings": [query_embedding],
            "n_results": n_results,
            "include": ["metadatas", "documents", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = collection.query(**kwargs)

        if not results or not results["ids"][0]:
            return {"query": query, "total_results": 0, "results": []}

        formatted = []
        for i, (doc_id, text, meta, dist) in enumerate(
            zip(
                results["ids"][0],
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ):
            relevance = max(0, min(100, int((1 - dist) * 100)))
            formatted.append(
                {
                    "rank": i + 1,
                    "relevance_score": relevance,
                    "distance": round(dist, 4),
                    "metadata": meta,
                    "text": text,
                }
            )

        output = {
            "query": query,
            "total_results": len(formatted),
            "results": [_format_result(r) for r in formatted],
        }

        # Generar respuesta LLM si se solicita modelo
        if model:
            context_parts = []
            for r in formatted[:5]:
                meta = r["metadata"]
                header = f"{meta.get('source_file', '')}"
                if meta.get("article_title"):
                    header += f" | Artículo {meta['article_title']}"
                context_parts.append(f"[{header}]\n{r['text']}")
            context = "\n\n---\n\n".join(context_parts)

            try:
                answer = _llm_answer(query, context, model)
                output["answer"] = answer
                provider = _detect_provider(model)
                output["model"] = model
                output["provider"] = provider
            except Exception as e:
                output["answer_error"] = str(e)

        return output
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_article(
    article_number: str,
    source_file: Optional[str] = None,
) -> dict:
    """
    Busca un artículo específico por número exacto.

    Args:
        article_number: Número del artículo (ej: "5", "26", "328")
        source_file: Filtrar por nombre de archivo (opcional)
    """
    try:
        collection = _connect()

        where_clause = {"article_title": article_number}

        results = collection.get(where=where_clause, include=["metadatas", "documents"])

        if not results or not results["ids"]:
            return {"article_number": article_number, "found": False, "results": []}

        formatted = []
        for doc_id, text, meta in zip(results["ids"], results["documents"], results["metadatas"]):
            formatted.append(
                {
                    "chunk_id": doc_id,
                    "article": meta.get("article_title", ""),
                    "kelsen_level": KELSEN_LEVELS.get(
                        str(meta.get("kelsen_level", "")), "Desconocido"
                    ),
                    "source_file": meta.get("source_file", ""),
                    "text": text,
                }
            )

        return {
            "article_number": article_number,
            "found": True,
            "total_results": len(formatted),
            "results": formatted,
        }
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def get_kelsen_stats() -> dict:
    """
    Retorna estadísticas de documentos indexados por nivel Kelsen.
    """
    try:
        collection = _connect()
        results = collection.get(limit=10000, include=["metadatas"])

        level_counts = {}
        source_files = set()
        total = len(results["ids"]) if results["ids"] else 0

        for meta in results["metadatas"] or []:
            level = str(meta.get("kelsen_level", "0"))
            level_counts[level] = level_counts.get(level, 0) + 1
            source_files.add(meta.get("source_file", ""))

        distribution = {}
        for level, name in KELSEN_LEVELS.items():
            distribution[name] = level_counts.get(level, 0)

        return {
            "total_chunks": total,
            "total_documents": len(source_files),
            "kelsen_distribution": distribution,
        }
    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def list_documents() -> dict:
    """
    Lista todos los documentos fuente indexados en ChromaDB.
    """
    try:
        collection = _connect()
        results = collection.get(limit=10000, include=["metadatas"])

        docs = {}
        for meta in results["metadatas"] or []:
            src = meta.get("source_file", "desconocido")
            if src not in docs:
                docs[src] = {
                    "chunks": 0,
                    "kelsen_level": meta.get("kelsen_level", ""),
                    "document_type": meta.get("document_type", ""),
                }
            docs[src]["chunks"] += 1

        return {
            "total_documents": len(docs),
            "documents": [
                {
                    "file": k,
                    "chunks": v["chunks"],
                    "kelsen_level": v["kelsen_level"],
                    "type": v["document_type"],
                }
                for k, v in docs.items()
            ],
        }
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    mcp.run()
