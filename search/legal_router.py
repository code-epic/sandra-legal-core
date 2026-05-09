"""
Legal Router - Detecta intención de consulta y selecciona estrategia de búsqueda
"""

from __future__ import annotations

import re
from typing import Dict, List, Any
from dataclasses import dataclass
from enum import Enum


class SearchIntent(Enum):
    VALIDATION = "validation"
    PURE_LEGAL = "pure_legal"
    LISTING = "listing"
    ORGANIZATIONAL = "organizational"
    EXPLORATION = "exploration"


class ValidationResult:
    PENDING = "pending"
    COMPLETE = "complete"
    FAILED = "failed"
    PARTIAL = "partial"


@dataclass
class SearchContext:
    """Contexto de búsqueda enriquecido para el LLM"""
    query: str
    intent: SearchIntent
    results: List[Dict[str, Any]]
    base_legal_citations: List[Dict[str, Any]]
    llm_prompt: str
    metadata: Dict[str, Any]


_VALIDATION_KEYWORDS = [
    "evalúa", "evalua", "evaluación", "evaluacion", "cumple", "cumplimiento",
    "verifica", "verificación", "verificacion", "revisa", "revisión",
    "conflict", "conflicto", "contradic", "incompatible", "colisión",
    "violación", "viola", "infringe", "infracción",
    "permite", "prohíbe", "autoriza", "faculta", "prohibe",
    "¿es legal", "¿es válido", "es valido", "puede",
    "conforme a", "de acuerdo a", "ampara", "respalda",
    "requisito", "requisitos", "condición", "condiciones",
    "procedure", "procedimiento", "paso", "pasos",
    "cómo", "como se", "forma de", "manera de",
    "sanción", "sancion", "pena", "penalidad", "multa",
]

_LISTING_KEYWORDS = [
    "lista", "listado", "todos los artículos", "todos los articulos",
    "índice", "indice", "tabla de contenido", "estructura",
    "resumen de la ley", "resumen del decreto", "resumen del manual",
    "cuáles son", "cuales son", "qué artículos", "que articulos",
    "artículos del", "articulos del",
]

_ORG_KEYWORDS = [
    "departamento", "gerencia", "dirección", "direccion", "unidad",
    "coordinación", "coordinacion", "división", "division", "sección",
    "seccion", "oficina", "superintendencia", "intendencia",
]

_EXPLORATION_PATTERNS = [
    r"(?:explore|explora|explorar)\s+",
    r"(?:ver\s+art[ií]culo|ver\s+cap[ií]tulo|ver\s+t[ií]tulo)",
    r"(?:muestrame|muéstrame|mostrar)\s+(?:los\s+)?art[ií]culos",
    r"(?:dame|da)\s+(?:el\s+)?contexto",
]

_ARTICLE_PATTERN = re.compile(r"[Aa]rt[ií]culo\s+(\d+[°ºª]?)", re.IGNORECASE)
_BASE_LEGAL_PATTERNS = [
    re.compile(r"[Bb]ase\s+[Ll]egal\s*[:\.]?\s*(.+?)(?=\n{2}|[A-Z]{2,}|$)", re.DOTALL),
    re.compile(r"(?:seg[uú]n|conforme\s+a|de\s+acuerdo\s+con|amparado\s+en)\s+(.+?)(?:art[ií]culo|ley|decreto|resolución)", re.IGNORECASE),
    re.compile(r"([Ll]ey\s+(?:Org[aá]nica\s+)?(?:de|sobre|para)[^\n]{5,})", re.IGNORECASE),
    re.compile(r"([Dd]ecreto\s+(?:con\s+[Rr]ango\s+de\s+)?[Ll]ey[^\n]{5,})"),
    re.compile(r"(Art[ií]culo\s+\d+[°ºª]?\s+(?:de\s+)?(?:la\s+)?(?:Ley|Decreto|Constituci[oó]n)[^\n]{5,})", re.IGNORECASE),
]

_CITATION_PATTERNS = [
    re.compile(r"(?:Art[ií]culo|Art\.?)\s+(\d+[°ºª]?)\s+(?:de\s+)?(?:la\s+)?(?:Ley|Decreto|Resolución|Constitución|Reglamento)(?:\s+(?:Org[aá]nica|de))?\s*([^\n,\.]{5,50})?", re.IGNORECASE),
    re.compile(r"(?:Ley|Decreto|Resolución)\s+(?:(?:Org[aá]nica|de|sobre|para)\s+)?([^\n,\.]{3,60})", re.IGNORECASE),
    re.compile(r"Gaceta\s+Oficial\s+(?:N[°º]\s*)?([\d\.,]+)", re.IGNORECASE),
]


class LegalRouter:
    """
    Detecta intención de consulta y selecciona estrategia de búsqueda.

    Estrategias:
    - VALIDATION: Búsqueda multi-capa con resolución de citas Base Legal
    - PURE_LEGAL: Búsqueda semántica directa + contexto de artículo
    - LISTING: Extracción estructurada de artículos/capítulos
    - ORGANIZATIONAL: Búsqueda por metadata organizacional
    - EXPLORATION: Navegación estructurada (Document Explorer)
    """

    def detect_intent(self, query: str) -> SearchIntent:
        """
        Detecta la intención de la consulta del usuario.
        """
        query_lower = query.lower()

        # Exploration (más específico primero)
        for pattern in _EXPLORATION_PATTERNS:
            if re.search(pattern, query_lower):
                return SearchIntent.EXPLORATION

        # Validation
        val_matches = sum(1 for kw in _VALIDATION_KEYWORDS if kw in query_lower)
        if val_matches >= 1:
            return SearchIntent.VALIDATION

        # Listing
        list_matches = sum(1 for kw in _LISTING_KEYWORDS if kw in query_lower)
        if list_matches >= 1:
            return SearchIntent.LISTING

        # Organizational
        org_matches = sum(1 for kw in _ORG_KEYWORDS if kw in query_lower)
        if org_matches >= 2:
            return SearchIntent.ORGANIZATIONAL

        # Default: pure legal
        return SearchIntent.PURE_LEGAL

    def extract_base_legal_citations(self, text: str) -> List[Dict[str, Any]]:
        """
        Extrae citas de Base Legal de un texto.
        """
        citations = []

        # Buscar sección Base Legal completa
        for pattern in _BASE_LEGAL_PATTERNS:
            matches = pattern.findall(text)
            for match in matches:
                citations.append({
                    "type": "base_legal_section",
                    "text": match.strip()[:200],
                    "source": "base_legal_field",
                })

        # Buscar citas específicas de artículos/leyes
        for pattern in _CITATION_PATTERNS:
            matches = pattern.findall(text)
            for match in matches:
                if isinstance(match, tuple):
                    citations.append({
                        "type": "citation",
                        "article": match[0].strip() if match[0] else "",
                        "law": match[1].strip() if len(match) > 1 and match[1] else "",
                        "source": "inline_citation",
                    })
                else:
                    citations.append({
                        "type": "citation",
                        "text": match.strip()[:150],
                        "source": "inline_citation",
                    })

        return citations

    def build_prompt(self, query: str, intent: SearchIntent, context: str, metadata: Dict = None) -> str:
        """
        Construye prompt optimizado para GEMMA4 según intención.
        """
        metadata = metadata or {}

        if intent == SearchIntent.VALIDATION:
            return self._build_validation_prompt(query, context, metadata)
        elif intent == SearchIntent.LISTING:
            return self._build_listing_prompt(query, context, metadata)
        elif intent == SearchIntent.ORGANIZATIONAL:
            return self._build_org_prompt(query, context, metadata)
        elif intent == SearchIntent.EXPLORATION:
            return self._build_exploration_prompt(query, context, metadata)
        else:
            return self._build_pure_legal_prompt(query, context, metadata)

    def _build_validation_prompt(self, query: str, context: str, metadata: Dict) -> str:
        base_citations = metadata.get("base_legal_citations", [])
        citations_text = ""
        if base_citations:
            citations_text = "\n\nCITAS BASE LEGAL DETECTADAS:\n"
            for i, cit in enumerate(base_citations, 1):
                citations_text += f"{i}. {cit.get('text', cit.get('article', ''))}\n"

        return f"""Eres un analista legal experto en normativa venezolana especializado en evaluación de cumplimiento.

INSTRUCCIONES:
1. Evalúa si el procedimiento o consulta CUMPLE con la normativa proporcionada
2. Cita artículos específicos que respalden o contradigan la evaluación
3. Si hay citas Base Legal, verifícalas contra el contexto
4. Identifica conflictos normativos si existen
5. Proporciona conclusión clara: CUMPLE, NO CUMPLE, o CUMPLE PARCIALMENTE
6. Justifica con referencias específicas

{citations_text}

CONTEXTO NORMATIVO:
{context}

CONSULTA DE EVALUACIÓN:
{query}

EVALUACIÓN:"""

    def _build_listing_prompt(self, query: str, context: str, metadata: Dict) -> str:
        return f"""Eres un asistente legal experto en estructura normativa venezolana.

INSTRUCCIONES:
1. Presenta la estructura del documento de forma organizada
2. Lista artículos, capítulos y títulos en orden numérico
3. Incluye breves descripciones cuando estén disponibles
4. Mantén formato claro y legible

CONTEXTO:
{context}

CONSULTA:
{query}

ESTRUCTURA:"""

    def _build_org_prompt(self, query: str, context: str, metadata: Dict) -> str:
        return f"""Eres un analista organizacional experto en normativa institucional venezolana.

INSTRUCCIONES:
1. Analiza los documentos organizacionales proporcionados
2. Agrupa información por departamento/unidad/gerencia
3. Incluye procedimientos, normas y objetivos de forma estructurada
4. Cita fuentes explícitamente

CONTEXTO ORGANIZACIONAL:
{context}

CONSULTA:
{query}

RESPUESTA:"""

    def _build_exploration_prompt(self, query: str, context: str, metadata: Dict) -> str:
        return f"""Eres un navegador legal experto en documentación venezolana.

INSTRUCCIONES:
1. Ayuda al usuario a explorar y entender la estructura del documento
2. Proporciona contexto jerárquico completo (Ley → Título → Capítulo → Artículo)
3. Navega de forma lógica por la documentación

CONTEXTO:
{context}

CONSULTA:
{query}

EXPLORACIÓN:"""

    def _build_pure_legal_prompt(self, query: str, context: str, metadata: Dict) -> str:
        return f"""Eres un asistente legal experto en normativa venezolana.

INSTRUCCIONES:
1. Responde basándote ÚNICAMENTE en el CONTEXTO LEGAL proporcionado
2. Cita fuentes específicas: artículo, capítulo, ley cuando sea posible
3. Usa terminología legal venezolana
4. Si el contexto es insuficiente, indícalo claramente
5. Mantén un tono profesional y conciso

CONTEXTO LEGAL:
{context}

CONSULTA:
{query}

RESPUESTA:"""
