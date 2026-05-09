"""
Parent-Child Retriever - Recupera contexto vecino de artículos para búsqueda expandida
"""

from __future__ import annotations

import warnings
warnings.filterwarnings("ignore")

from typing import Dict, List, Any

from parsers.chunk_metadata import normalize_article_number


class ParentChildRetriever:
    """
    Recupera contexto vecino de artículos (ventana deslizante).
    Ej: Art. 8 → trae Art. 6, 7, 9, 10 (window_size=2)
    """

    def __init__(self, collection, window_size: int = 2):
        self.collection = collection
        self.window_size = window_size

    def expand_article_context(self, article_chunk: Dict) -> str:
        """
        Expande artículo encontrado con vecinos numéricos
        """
        doc_id = article_chunk["metadata"].get("document_id", "")
        article_num = article_chunk["metadata"].get("article_title", "")

        if not article_num or not doc_id:
            return article_chunk["text"]

        target_num = normalize_article_number(article_num)
        if target_num == 0:
            return article_chunk["text"]

        all_chunks = self.collection.get(
            where={"document_id": doc_id},
            include=["metadatas", "documents"]
        )

        if not all_chunks or not all_chunks["ids"]:
            return article_chunk["text"]

        neighbors = {"before": [], "after": []}

        for chunk_id, text, meta in zip(
            all_chunks["ids"], all_chunks["documents"], all_chunks["metadatas"]
        ):
            art = meta.get("article_title", "")
            if not art:
                continue

            art_num = normalize_article_number(art)
            if art_num == 0:
                continue

            diff = art_num - target_num

            if 0 < diff <= self.window_size:
                neighbors["after"].append({
                    "article": art,
                    "text": text,
                    "distance": diff
                })
            elif -self.window_size <= diff < 0:
                neighbors["before"].append({
                    "article": art,
                    "text": text,
                    "distance": abs(diff)
                })

        neighbors["before"].sort(key=lambda x: x["distance"])
        neighbors["after"].sort(key=lambda x: x["distance"])

        context_parts = []

        # Metadatos del documento
        source = article_chunk["metadata"].get("source_file", "")
        if source:
            context_parts.append(f"📋 DOCUMENTO: {source}")

        title_desc = article_chunk["metadata"].get("title_desc", "")
        if title_desc:
            context_parts.append(f"📑 {title_desc}")

        chapter_desc = article_chunk["metadata"].get("chapter_desc", "")
        if chapter_desc:
            context_parts.append(f"📄 {chapter_desc}")

        # Artículos anteriores
        for neighbor in neighbors["before"]:
            context_parts.append(f"\n🔙 Art. {neighbor['article']} (anterior):")
            context_parts.append(neighbor["text"][:500])

        # Artículo principal
        context_parts.append(f"\n⭐ ARTÍCULO OBJETIVO (Art. {article_num}):")
        context_parts.append(article_chunk["text"])

        # Artículos posteriores
        for neighbor in neighbors["after"]:
            context_parts.append(f"\n🔜 Art. {neighbor['article']} (posterior):")
            context_parts.append(neighbor["text"][:500])

        return "\n".join(context_parts)

    def get_chapter_summary(self, doc_id: str, chapter_title: str) -> str:
        """Obtiene resumen del capítulo (primeros chunks del capítulo)"""
        if not chapter_title:
            return ""

        try:
            results = self.collection.get(
                where={
                    "$and": [
                        {"document_id": doc_id},
                        {"chapter_title": chapter_title}
                    ]
                },
                include=["documents"],
                limit=3
            )

            if results and results["documents"]:
                return "Resumen del capítulo:\n" + "\n".join(results["documents"])
        except Exception:
            pass

        return ""

    def get_document_articles(self, doc_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Extrae todos los artículos de un documento específico.
        Retorna lista ordenada numéricamente.
        """
        results = self.collection.get(
            where={"document_id": doc_id},
            include=["metadatas", "documents"],
            limit=limit
        )

        if not results or not results["ids"]:
            return []

        articles = []
        for text, meta in zip(results["documents"], results["metadatas"]):
            article_num = meta.get("article_title", "")
            if article_num:
                articles.append({
                    "article": article_num,
                    "article_normalized": normalize_article_number(article_num),
                    "text": text,
                    "title_desc": meta.get("title_desc", ""),
                    "chapter_desc": meta.get("chapter_desc", ""),
                })

        articles.sort(key=lambda x: x["article_normalized"])
        return articles
