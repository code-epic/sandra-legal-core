"""
Citation Parser & Cross-Reference Resolver - Resuelve citas de Base Legal
de Manuales/Instructivos a Leyes/Decretos de nivel superior.
"""

from __future__ import annotations

import re
from typing import Dict, List, Any, Optional
from dataclasses import dataclass


@dataclass
class Citation:
    """Representa una cita legal extraída."""
    article_number: str = ""
    article_normalized: int = 0
    law_name: str = ""
    law_type: str = ""
    gaceta_number: str = ""
    raw_text: str = ""
    citation_type: str = "inline"
    confidence: float = 0.0


@dataclass
class ResolvedCitation:
    """Cita resuelta con chunks encontrados en ChromaDB."""
    citation: Citation
    found_chunks: List[Dict[str, Any]]
    context_text: str
    resolution_status: str = "resolved"


_BASE_LEGAL_SECTION_RE = re.compile(
    r"BASE\s+LEGAL\s*[:\.]?\s*\n?(.+?)(?=\n{2,}(?:NORMAS|ART[IÍ]CULO|CAP[IÍ]TULO|OBJETIVO|ALCANCE|DEFINICIONES)|$)",
    re.IGNORECASE | re.DOTALL,
)

_ARTICLE_CITATION_RE = re.compile(
    r"(?:Art[ií]culo|Art\.?)\s+(\d+[°ºª]?)",
    re.IGNORECASE,
)

_LAW_CITATION_RE = re.compile(
    r"(?:Ley|Decreto(?:\s+con\s+Rango\s+de\s+Ley)?|Resolución|Constitución(?:\s+de\s+la\s+Rep[uú]blica)?)\s+"
    r"((?:Org[aá]nica\s+)?(?:de|sobre|para|[A-ZÁÉÍÓÚa-záéíóú]+[\s\w]*){1,8})",
    re.IGNORECASE,
)

_GACETA_RE = re.compile(
    r"Gaceta\s+Oficial\s+(?:N[°º]\s*)?([\d\.,]+)",
    re.IGNORECASE,
)

_KNOWN_LAWS = [
    "Ley Orgánica de la Administración Financiera del Sector Público",
    "Ley Orgánica de la Administración Pública",
    "Ley Orgánica del Trabajo, los Trabajadores y las Trabajadoras",
    "Ley del Estatuto de la Función Pública",
    "Ley Orgánica de la Contraloría General de la República",
    "Ley de Presupuesto",
    "Ley Orgánica de Procedimientos Administrativos",
    "Constitución de la República Bolivariana de Venezuela",
    "Ley Orgánica del Poder Popular",
    "Ley Orgánica de Educación",
    "Ley de Impuesto Sobre la Renta",
    "Ley Orgánica del Sistema de Seguridad Social",
    "Ley del Seguro Social",
]

_LAW_ABBREVIATIONS = {
    "loafsp": "Ley Orgánica de la Administración Financiera del Sector Público",
    "loap": "Ley Orgánica de la Administración Pública",
    "lottt": "Ley Orgánica del Trabajo, los Trabajadores y las Trabajadoras",
    "efp": "Ley del Estatuto de la Función Pública",
    "locgrsn": "Ley Orgánica de la Contraloría General de la República",
    "lop": "Ley Orgánica de Procedimientos Administrativos",
    "crbv": "Constitución de la República Bolivariana de Venezuela",
}


class CitationParser:
    """
    Parser de citas legales. Extrae referencias a leyes, artículos y gacetas
    de texto Base Legal.
    """

    def parse_base_legal_section(self, text: str) -> List[Citation]:
        """
        Parsea la sección Base Legal completa de un documento.
        """
        match = _BASE_LEGAL_SECTION_RE.search(text)
        if not match:
            return []

        base_text = match.group(1)
        citations = []

        # Dividir por líneas o puntos
        lines = re.split(r'[;.\n]+', base_text)

        for line in lines:
            line = line.strip()
            if len(line) < 10:
                continue

            citation = self._parse_single_citation(line)
            if citation:
                citations.append(citation)

        return citations

    def _parse_single_citation(self, text: str) -> Optional[Citation]:
        """Parsea una única línea de cita."""
        citation = Citation(raw_text=text[:200])

        # Detectar número de artículo
        art_match = _ARTICLE_CITATION_RE.search(text)
        if art_match:
            citation.article_number = art_match.group(1)
            citation.article_normalized = self._normalize_article(art_match.group(1))

        # Detectar nombre de ley
        law_match = _LAW_CITATION_RE.search(text)
        if law_match:
            law_text = law_match.group(1).strip()
            citation.law_name = self._resolve_law_name(law_text)

        # Detectar gaceta
        gaceta_match = _GACETA_RE.search(text)
        if gaceta_match:
            citation.gaceta_number = gaceta_match.group(1)

        # Calcular confianza
        confidence = 0.0
        if citation.article_number:
            confidence += 0.4
        if citation.law_name:
            confidence += 0.4
        if citation.gaceta_number:
            confidence += 0.2

        citation.confidence = min(confidence, 1.0)

        if citation.confidence < 0.3:
            return None

        return citation

    def _normalize_article(self, art_str: str) -> int:
        """Normaliza número de artículo a entero."""
        cleaned = art_str.replace('º', '').replace('°', '').replace('ª', '').strip()
        try:
            return int(re.search(r'\d+', cleaned).group())
        except (AttributeError, ValueError):
            return 0

    def _resolve_law_name(self, partial: str) -> str:
        """
        Intenta resolver nombre parcial de ley a nombre completo conocido.
        """
        partial_lower = partial.lower().strip()

        # Buscar en abreviaciones
        for abbr, full_name in _LAW_ABBREVIATIONS.items():
            if abbr in partial_lower or partial_lower.startswith(abbr):
                return full_name

        # Buscar coincidencia parcial en leyes conocidas
        for known in _KNOWN_LAWS:
            known_lower = known.lower()
            # Verificar si al menos 3 palabras clave coinciden
            partial_words = set(partial_lower.split())
            known_words = set(known_lower.split())
            common = partial_words & known_words
            if len(common) >= 2:
                return known

        # Si no hay match, devolver el texto original limpio
        return partial.strip()

    def parse_inline_citations(self, text: str) -> List[Citation]:
        """
        Extrae citas inline de cualquier texto.
        Útil para encontrar referencias cruzadas dentro del contenido.
        """
        citations = []

        # Buscar patrones "Artículo X de la Ley Y"
        pattern = re.compile(
            r"(Art[ií]culo|Art\.?)\s+(\d+[°ºª]?)\s+(?:de\s+)?(?:la\s+)?(Ley|Decreto|Resolución|Constitución)\s+"
            r"((?:Org[aá]nica\s+)?(?:de|sobre|para|[\w\s]+){1,6})",
            re.IGNORECASE,
        )

        for match in pattern.finditer(text):
            citation = Citation(
                article_number=match.group(2),
                article_normalized=self._normalize_article(match.group(2)),
                law_name=self._resolve_law_name(match.group(4)),
                law_type=match.group(3),
                raw_text=match.group(0)[:150],
                citation_type="inline_cross_reference",
                confidence=0.7,
            )
            citations.append(citation)

        return citations


class CrossReferenceResolver:
    """
    Resuelve citas de Base Legal buscando los chunks referenciados
    en ChromaDB y construyendo contexto cruzado.
    """

    def __init__(self, collection):
        self.collection = collection
        self.parser = CitationParser()
        self._cache: Dict[str, List[ResolvedCitation]] = {}

    def resolve_base_legal(self, document_text: str, doc_id: str = "") -> List[ResolvedCitation]:
        """
        Resuelve todas las citas Base Legal de un documento.

        Args:
            document_text: Texto completo del documento MNP
            doc_id: ID del documento para caché

        Returns:
            Lista de citas resueltas con chunks encontrados
        """
        if doc_id and doc_id in self._cache:
            return self._cache[doc_id]

        citations = self.parser.parse_base_legal_section(document_text)

        if not citations:
            citations = self.parser.parse_inline_citations(document_text)

        resolved = []
        for citation in citations:
            res = self._resolve_single(citation)
            if res:
                resolved.append(res)

        if doc_id:
            self._cache[doc_id] = resolved

        return resolved

    def _resolve_single(self, citation: Citation) -> Optional[ResolvedCitation]:
        """Resuelve una única cita buscando en ChromaDB."""
        found_chunks = []
        context_parts = []

        # Estrategia 1: Buscar por nombre de ley
        if citation.law_name:
            try:
                results = self.collection.query(
                    query_embeddings=[self._get_embedding(citation.law_name)],
                    n_results=10,
                    include=["documents", "metadatas", "distances"],
                )

                if results and results["ids"] and results["ids"][0]:
                    for i, (doc_id, text, meta, dist) in enumerate(
                        zip(
                            results["ids"][0],
                            results["documents"][0],
                            results["metadatas"][0],
                            results["distances"][0],
                        )
                    ):
                        if dist < 0.8:
                            found_chunks.append({
                                "id": doc_id,
                                "text": text,
                                "metadata": meta,
                                "distance": dist,
                            })
                            context_parts.append(text[:300])
            except Exception:
                pass

        # Estrategia 2: Si tiene artículo, filtrar por número
        if citation.article_number and found_chunks:
            for chunk in found_chunks:
                art = chunk["metadata"].get("article_title", "")
                if art and self._articles_match(art, citation.article_number):
                    chunk["match_type"] = "article_exact"
                else:
                    chunk["match_type"] = "law_match"

        if not found_chunks:
            status = "not_found"
        elif len(found_chunks) > 0:
            status = "resolved"
        else:
            status = "partial"

        return ResolvedCitation(
            citation=citation,
            found_chunks=found_chunks,
            context_text="\n---\n".join(context_parts),
            resolution_status=status,
        )

    def _get_embedding(self, text: str) -> List[float]:
        """Genera embedding para texto."""
        try:
            from core.utils import generate_vector
            embedding = generate_vector(text)
            return embedding or []
        except Exception:
            return []

    def _articles_match(self, art1: str, art2: str) -> bool:
        """Compara dos números de artículo."""
        from parsers.chunk_metadata import normalize_article_number
        return normalize_article_number(art1) == normalize_article_number(art2)

    def format_cross_reference_context(self, resolved: List[ResolvedCitation]) -> str:
        """
        Formatea citas resueltas en contexto para el LLM.
        """
        if not resolved:
            return ""

        parts = ["\n═══ BASE LEGAL - REFERENCIAS CRUZADAS ═══\n"]

        for i, res in enumerate(resolved, 1):
            cit = res.citation
            parts.append(f"\n[{i}] CITA: {cit.raw_text}")

            if res.resolution_status == "resolved":
                parts.append(f"    Estado: RESUELVA ({len(res.found_chunks)} chunks encontrados)")

                for j, chunk in enumerate(res.found_chunks[:3], 1):
                    source = chunk["metadata"].get("source_file", "Desconocido")
                    article = chunk["metadata"].get("article_title", "")
                    if article:
                        parts.append(f"    → Art. {article} ({source})")
                    else:
                        parts.append(f"    → {source}")

                    parts.append(f"      {chunk['text'][:200]}...")
            else:
                parts.append(f"    Estado: {res.resolution_status.upper()}")

        parts.append("\n" + "═" * 50 + "\n")
        return "\n".join(parts)
