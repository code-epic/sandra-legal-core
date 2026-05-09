"""
Chunk Metadata Extractor - Extrae metadata de cada chunk de texto
Compatible con documentos que tienen artículos y los que no
"""

from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")

import re
from typing import Dict, Any, List

# Mapa de números ordinales en español
_ORDINAL_MAP = {
    'primero': 1, 'segundo': 2, 'tercero': 3, 'cuarto': 4, 'quinto': 5,
    'sexto': 6, 'septimo': 7, 'séptimo': 7, 'octavo': 8, 'noveno': 9,
    'decimo': 10, 'décimo': 10, 'undecimo': 11, 'undécimo': 11,
    'duodecimo': 12, 'duodécimo': 12, 'decimo tercero': 13, 'décimo tercero': 13,
}

# Patrones para extraer artículos y secciones
_ARTICLE_PATTERNS = [
    # "Artículo 8°", "Artículo 8º", "Artículo 8ª", "Art. 15", "ARTÍCULO 123"
    re.compile(r"(?:Art[ií]culo|Art\.?)\s+(\d+[°ºª]?)(?:\s|$|[\.:])", re.IGNORECASE),
    # "Artículo Primero", "Artículo Décimo", "Artículo Undécimo"
    re.compile(
        r"(?:Art[ií]culo)\s+(Primero|Segundo|Tercero|Cuarto|Quinto|Sexto|S[eé]ptimo|Octavo|Noveno|D[eé]cimo|Und[eé]cimo|Duod[eé]cimo|Decimo\s+[Tt]ercero|D[eé]cimo\s+[Tt]ercero)",
        re.IGNORECASE,
    ),
]


def normalize_article_number(art: str) -> int:
    """
    Convierte número de artículo a entero para ordenamiento.
    Soporta: '8º', '8°', '8ª', 'Primero', '10', etc.
    """
    art_clean = art.lower().strip()
    
    # Quitar símbolos ordinales
    art_clean = art_clean.replace('º', '').replace('°', '').replace('ª', '').strip()
    
    # Verificar si es ordinal escrito
    if art_clean in _ORDINAL_MAP:
        return _ORDINAL_MAP[art_clean]
    
    # Intentar convertir a número
    try:
        return int(re.search(r'\d+', art_clean).group())
    except (AttributeError, ValueError):
        return 0

# Patrones para secciones/capítulos
_SECTION_PATTERNS = [
    re.compile(r"(?:Cap[ií]tulo|Cap\.?)\s+([IVXLCDM]+|\d+)", re.IGNORECASE),
    re.compile(r"(?:T[ií]tulo|T[ií]t\.?)\s+([IVXLCDM]+|\d+)", re.IGNORECASE),
    re.compile(r"(?:Secci[oó]n|Secci[oó]n)\s+(\d+|[IVXLCDM]+)", re.IGNORECASE),
    re.compile(r"(?:P[aá]rrafo)\s+(\d+|[IVXLCDM]+)", re.IGNORECASE),
]

# Patrones para TITULO y CAPITULO con descripción completa
# Captura: número y descripción (permitiendo salto de línea opcional)
_TITULO_DESC_PATTERN = re.compile(
    r'T[ií]tulo\s+([IVXLCDM]+|\d+)\s*[:.)]?\s*([^\n]+(?:\n[^\n]+)*)',
    re.IGNORECASE
)
_CAPITULO_DESC_PATTERN = re.compile(
    r'Cap[ií]tulo\s+([IVXLCDM]+|\d+)\s*[:.)]?\s*([^\n]+(?:\n[^\n]+)*)',
    re.IGNORECASE
)
_CAPITULO_DESC_PATTERN = re.compile(
    r"Cap[ií]tulo\s+([IVXLCDM]+|\d+)\s*[:.)]?\s*([^\n]+)", re.IGNORECASE
)

# Patrones para cabecera organizacional (manuales, lineamientos, instructivos)
_ORG_PATTERNS = {
    "unidad_administrativa": re.compile(
        r"UNIDAD\s+ADMINISTRATIVA\s*[:\.]?\s*(.+?)(?=\n{2}|ADSCRITA|ASUNTO|OBJETIVO|NORMAS|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "adscrita_a": re.compile(
        r"ADSCRITA\s+A\s*[:\.]?\s*(.+?)(?=\n{2}|ASUNTO|OBJETIVO|NORMAS|UNIDAD|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "asunto": re.compile(
        r"ASUNTO\s*[:\.]?\s*(.+?)(?=\n{2}|OBJETIVO|NORMAS|ADSCRITA|ALCANCE|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "objetivo_general": re.compile(
        r"OBJETIVO(?:\s+GENERAL)?\s*[:\.]?\s*(.+?)(?=\n{2}(?:NORMAS|OBJETIVOS|ALCANCE|DESTINATARIOS|BASE\s+LEGAL|DEFINICIONES)|OBJETIVOS\s+ESPEC[IÍ]FICOS|NORMAS\s+GENERALES|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "normas_generales": re.compile(
        r"NORMAS\s+GENERALES\s*[:\.]?\s*(.+?)(?=\n{2}(?:OBJETIVO|ALCANCE|BASE\s+LEGAL|ART[IÍ]CULO|CAP[IÍ]TULO)|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "parrafo": re.compile(
        r"(?:P[AÁ]RRAFO|PAR[AÁ]FO)\s*[:\.]?\s*(.+?)(?=\n{2}|OBJETIVO|NORMAS|ASUNTO|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "alcance": re.compile(
        r"ALCANCE\s*[:\.]?\s*(.+?)(?=\n{2}|OBJETIVO|NORMAS|DESTINATARIOS|BASE\s+LEGAL|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "destinatarios": re.compile(
        r"DESTINATARIOS\s*[:\.]?\s*(.+?)(?=\n{2}|OBJETIVO|NORMAS|BASE\s+LEGAL|DEFINICIONES|$)",
        re.IGNORECASE | re.DOTALL,
    ),
    "base_legal": re.compile(
        r"BASE\s+LEGAL\s*[:\.]?\s*(.+?)(?=\n{2}|OBJETIVO|NORMAS|DEFINICIONES|ART[IÍ]CULO|$)",
        re.IGNORECASE | re.DOTALL,
    ),
}

# Patrones para objetivos específicos (listas numeradas o con viñetas)
_OBJETIVOS_ESPECIFICOS = re.compile(
    r"(?:OBJETIVOS\s+ESPEC[IÍ]FICOS|OBJETIVOS\s+PARTICULARES)\s*[:\.]?\s*\n(.+?)(?=\n{2}(?:NORMAS|ALCANCE|BASE\s+LEGAL|ART[IÍ]CULO)|$)",
    re.IGNORECASE | re.DOTALL,
)

# Patrones para encabezados tipo manual MNP
_MNP_PATTERNS = [
    re.compile(r"\b([A-Z]{2}-[A-Z]{2}-[A-Z]-[0-9]{2}-[0-9])\b"),
    re.compile(r"(?:C[oó]digo|N[°º])\s*:?\s*([A-Z0-9-]+)"),
]

# Patrones para tipos de documento no articulados
_DOC_TYPE_PATTERNS = [
    ("CONSTITUCION", re.compile(r"Constituci[oó]n.*?Rep[uú]blica", re.IGNORECASE)),
    ("GACETA", re.compile(r"Gaceta\s+Oficial", re.IGNORECASE)),
    ("LINEAMIENTO", re.compile(r"(?:Lineamiento|Manual|Norma|Procedimiento)", re.IGNORECASE)),
    ("RESOLUCION", re.compile(r"Resoluci[oó]n\s+N[°º]", re.IGNORECASE)),
    ("DECRETO", re.compile(r"Decreto\s+N[°º]", re.IGNORECASE)),
]

# Patrones para detectar tipo MNP
_MNP_TYPE_PATTERNS = [
    (
        "Manual de Normas y Procedimiento",
        re.compile(r"manual\s+de\s+normas\s+y\s+procedimiento", re.IGNORECASE),
    ),
    ("Manual de Procedimiento", re.compile(r"manual\s+de\s+procedimiento", re.IGNORECASE)),
    ("Manual", re.compile(r"manual\s+(?:administrativo|operativo|interno)", re.IGNORECASE)),
    ("Normas de Procedimiento", re.compile(r"normas\s+y\s+procedimiento", re.IGNORECASE)),
    ("Instructivo", re.compile(r"instructivo", re.IGNORECASE)),
    ("Lineamiento", re.compile(r"lineamiento", re.IGNORECASE)),
]

# Keywords organizacionales
_ORG_KEYWORDS_PATTERNS = [
    "departamento",
    "gerencia",
    "dirección",
    "direccion",
    "unidad",
    "coordinación",
    "coordinacion",
    "división",
    "division",
    "sección",
    "seccion",
    "oficina",
    "superintendencia",
    "intendencia",
    "comisión",
    "comision",
    "comité",
    "comite",
]


class ChunkMetadataExtractor:
    """
    Extrae metadata estructurada de chunks de texto.

    Funciona con cualquier tipo de documento legal:
    - Leyes con artículos → extrae número de artículo
    - Decretos → extrae considerandos y resuelve
    - Manuales MNP → extrae código y sección
    - Constituciones → extrae título/sección
    """

    @classmethod
    def extract(cls, text: str, document_type: str = "", kelsen_level: int = 0) -> Dict[str, Any]:
        """
        Extrae metadata de un chunk de texto.

        Args:
            text: Texto del chunk
            document_type: Tipo de documento (opcional)
            kelsen_level: Nivel Kelsen (opcional)

        Returns:
            Diccionario con metadata extraída
        """
        metadata = {
            "kelsen_level": kelsen_level,
            "document_type": document_type,
            "article_title": "",
            "section_title": "",
            "chapter_title": "",
            "is_article": False,
            "is_preamble": False,
        }

        # Extraer artículo si existe
        article = cls._extract_article(text)
        if article:
            metadata["article_title"] = article
            metadata["is_article"] = True

        # Extraer sección/capítulo
        section = cls._extract_section(text)
        if section:
            metadata["section_title"] = section

        chapter = cls._extract_chapter(text)
        if chapter:
            metadata["chapter_title"] = chapter

        # Extraer campos organizacionales (manuales, lineamientos, instructivos)
        org_fields = cls._extract_org_fields(text)
        if org_fields:
            metadata.update(org_fields)

        # Si no tiene artículo, determinar si es preámbulo o contenido
        if not article:
            metadata["is_preamble"] = cls._is_preamble(text)

        # Extraer código MNP si aplica
        mnp_code = cls._extract_mnp_code(text)
        if mnp_code:
            metadata["mnp_code"] = mnp_code

        # Determinar tipo de documento si no se proporcionó
        if not document_type:
            doc_type = cls._detect_doc_type(text)
            metadata["document_type"] = doc_type

        return metadata

    @classmethod
    def _extract_article(cls, text: str) -> str:
        """Extrae número de artículo del texto."""
        for pattern in _ARTICLE_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group(1).strip()
        return ""

    @classmethod
    def _extract_section(cls, text: str) -> str:
        """Extrae sección del texto."""
        for pattern in _SECTION_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group(1).strip()
        return ""

    @classmethod
    def _extract_chapter(cls, text: str) -> str:
        """Extrae capítulo del texto."""
        # Reutilizamos patrones de sección buscando "Capítulo"
        for pattern in _SECTION_PATTERNS[:1]:  # Solo el de capítulo
            match = pattern.search(text)
            if match:
                return match.group(1).strip()
        return ""

    @classmethod
    def _extract_title_desc(cls, text: str) -> str:
        """Extrae descripción completa del TÍTULO (número + texto)."""
        match = _TITULO_DESC_PATTERN.search(text)
        if match:
            return f"Título {match.group(1)}: {match.group(2).strip()}"
        return ""

    @classmethod
    def _extract_chapter_desc(cls, text: str) -> str:
        """Extrae descripción completa del CAPÍTULO (número + texto)."""
        match = _CAPITULO_DESC_PATTERN.search(text)
        if match:
            return f"Capítulo {match.group(1)}: {match.group(2).strip()}"
        return ""

    @classmethod
    def _extract_mnp_code(cls, text: str) -> str:
        """Extrae código MNP del texto."""
        for pattern in _MNP_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group(1).strip()
        return ""

    @classmethod
    def _extract_org_fields(cls, text: str) -> Dict[str, str]:
        """
        Extrae campos organizacionales de manuales, lineamientos e instructivos.

        Retorna diccionario con campos encontrados:
        unidad_administrativa, adscrita_a, asunto, objetivo_general,
        normas_generales, parrafo, alcance, destinatarios, base_legal
        """
        fields = {}
        for field_name, pattern in _ORG_PATTERNS.items():
            match = pattern.search(text)
            if match:
                # Limpiar valor: quitar saltos de línea excesivos y espacios
                value = match.group(1).strip()
                value = re.sub(r"\n\s*\n", "\n", value)
                value = re.sub(r"\s+", " ", value)
                if len(value) > 10:  # Mínimo 10 chars para evitar falsos positivos
                    fields[f"org_{field_name}"] = value[:500]  # Limitar longitud
        return fields

    @classmethod
    def _is_preamble(cls, text: str) -> bool:
        """Determina si el chunk es preámbulo (sin artículos)."""
        preamble_keywords = [
            "CONSTITUYE",
            "DECRETA",
            "RESUELVE",
            "CONSIDERANDO",
            "por cuanto",
            "VISTO",
            "CONSIDERANDO",
            "GACETA OFICIAL",
            "REPÚBLICA BOLIVARIANA",
            "decreta con rango",
            "ley orgánica",
        ]
        text_lower = text.lower()
        return any(kw.lower() in text_lower for kw in preamble_keywords)

    @classmethod
    def _detect_doc_type(cls, text: str) -> str:
        """Detecta el tipo de documento del chunk."""
        for doc_type, pattern in _DOC_TYPE_PATTERNS:
            if pattern.search(text):
                return doc_type
        return "GENERAL"

    @classmethod
    def enrich_chunks(
        cls,
        text: str,
        chunks: List[str],
        document_type: str = "",
        kelsen_level: int = 0,
        file_path: str = "",
    ) -> List[Dict[str, Any]]:
        """
        Enriquece una lista de chunks con metadata extraída.

        Args:
            text: Texto completo del documento
            chunks: Lista de strings (chunks de texto)
            document_type: Tipo de documento
            kelsen_level: Nivel Kelsen
            file_path: Ruta al archivo (opcional)

        Returns:
            Lista de chunks con metadata enriquecida
        """
        from pathlib import Path

        enriched = []

        # Estado actual para propagar contexto jerárquico
        current_title_desc = ""  # Descripción del TÍTULO actual
        current_chapter_desc = ""  # Descripción del CAPÍTULO actual
        current_article_num = ""  # Número de artículo actual

        # Extraer campos organizacionales del documento completo (una sola vez)
        org_fields = cls._extract_org_fields(text)

        # Extraer tipo MNP
        mnp_tipo = cls._detect_mnp_type(text)

        # Extraer keywords organizacionales
        org_keywords = cls._extract_org_keywords(text)

        # Nombre y ruta del documento
        doc_name = ""
        doc_ruta = ""
        if file_path:
            doc_name = Path(file_path).stem
            doc_ruta = str(Path(file_path).resolve())

        for i, chunk_text in enumerate(chunks):
            metadata = cls.extract(chunk_text, document_type, kelsen_level)

            # Actualizar contexto jerárquico
            # Título
            title_desc = cls._extract_title_desc(chunk_text)
            if title_desc:
                current_title_desc = title_desc

            # Capítulo
            chapter_desc = cls._extract_chapter_desc(chunk_text)
            if chapter_desc:
                current_chapter_desc = chapter_desc

            # Artículo
            article_num = cls._extract_article(chunk_text)
            if article_num:
                current_article_num = article_num

            # Propagar descripciones a chunks sin contexto propio
            if current_title_desc and "title_desc" not in metadata:
                metadata["title_desc"] = current_title_desc
            if current_chapter_desc and "chapter_desc" not in metadata:
                metadata["chapter_desc"] = current_chapter_desc

            # Si es un artículo, agregar contexto completo
            if metadata.get("is_article") and current_article_num:
                context_parts = [f"Artículo {current_article_num}"]
                if current_title_desc:
                    context_parts.append(current_title_desc)
                if current_chapter_desc:
                    context_parts.append(current_chapter_desc)
                metadata["article_context"] = ". ".join(context_parts)

            # Agregar campos organizacionales al primer chunk
            if i == 0:
                if org_fields:
                    metadata.update(org_fields)
                if mnp_tipo:
                    metadata["mnp_tipo"] = mnp_tipo
                if org_keywords:
                    metadata["org_keywords"] = "; ".join(org_keywords)
                if doc_name:
                    metadata["documento_nombre"] = doc_name
                if doc_ruta:
                    metadata["documento_ruta"] = doc_ruta

            enriched.append(
                {
                    "chunk_id": f"chunk_{i}",
                    "text": chunk_text,
                    "chunk_number": i,
                    "metadata": metadata,
                }
            )

        return enriched

    @classmethod
    def _detect_mnp_type(cls, text: str) -> str:
        """Detecta el tipo de documento MNP"""
        for mnp_type, pattern in _MNP_TYPE_PATTERNS:
            if pattern.search(text):
                return mnp_type
        return ""

    @classmethod
    def _extract_org_keywords(cls, text: str) -> List[str]:
        """Extrae keywords organizacionales del texto"""
        found = []
        text_lower = text.lower()

        for keyword in _ORG_KEYWORDS_PATTERNS:
            if keyword in text_lower:
                found.append(keyword.capitalize())

        return found[:10]

    @classmethod
    def extract_hierarchy(cls, text: str) -> Dict[str, str]:
        """
        Extrae jerarquía completa del documento: Ley → Título → Capítulo
        Para uso en Semantic Legal Wrapper
        """
        hierarchy = {
            "law_name": "",
            "law_number": "",
            "title_desc": "",
            "chapter_desc": "",
        }

        lines = text.split("\n")[:30]
        full_header = "\n".join(lines)

        # Detectar nombre de ley (primeras líneas)
        law_patterns = [
            r"(Ley\s+Org[aá]nica[^\.]+)",
            r"(Ley\s+[A-Z][a-z]+[^\.]+)",
            r"(Decreto\s+(?:con\s+Rango\s+de\s+)?Ley[^\.]+)",
            r"(Gaceta\s+Oficial[^\.]+)",
            r"(Constituci[oó]n[^\.]+(?:Rep[uú]blica)?)",
        ]
        for pattern in law_patterns:
            match = re.search(pattern, full_header, re.IGNORECASE)
            if match:
                hierarchy["law_name"] = match.group(1).strip()
                break

        # Detectar número de ley
        number_patterns = [
            r"N[°º]\s*([\d\.,]+)",
            r"(?:Ley|Decreto)\s+(?:N[°º]\s*)?([\d\.,]+)",
        ]
        for pattern in number_patterns:
            match = re.search(pattern, full_header, re.IGNORECASE)
            if match:
                hierarchy["law_number"] = match.group(1).strip()
                break

        return hierarchy


class SemanticLegalWrapper:
    """
    Envuelve chunks con contexto jerárquico completo para mejores embeddings.
    Solo aplica si el documento tiene estructura jerárquica detectada.
    """

    KELSEN_NAMES = {
        1: "Constitución",
        2: "Ley Orgánica",
        3: "Ley Ordinaria",
        4: "Reglamento",
        5: "Manual/Instructivo",
        6: "Acto Administrativo",
    }

    @classmethod
    def wrap_chunk(cls, chunk_text: str, metadata: Dict, hierarchy: Dict = None) -> str:
        """
        Crea texto enriquecido para embedding con contexto jerárquico
        """
        context_parts = []

        # Jerarquía superior
        if hierarchy and hierarchy.get("law_name"):
            context_parts.append(f"LEY: {hierarchy['law_name']}")
        if hierarchy and hierarchy.get("title_desc"):
            context_parts.append(hierarchy["title_desc"])
        if hierarchy and hierarchy.get("chapter_desc"):
            context_parts.append(hierarchy["chapter_desc"])

        # Nivel Kelsen
        kelsen_level = metadata.get("kelsen_level", 0)
        kelsen_name = cls.KELSEN_NAMES.get(kelsen_level, "Desconocido")
        context_parts.append(f"NIVEL KELSEN: {kelsen_level} - {kelsen_name}")

        # Artículo
        article = metadata.get("article_title", "")
        if article:
            context_parts.append(f"ARTÍCULO: {article}")

        # Tipo de documento
        doc_type = metadata.get("document_type", "")
        if doc_type:
            context_parts.append(f"TIPO: {doc_type}")

        # Contexto de artículo (si existe)
        article_context = metadata.get("article_context", "")
        if article_context:
            context_parts.append(f"CONTEXTO: {article_context}")

        # Para MNP
        if metadata.get("mnp_tipo"):
            context_parts.append(f"MANUAL: {metadata['mnp_tipo']}")
        if metadata.get("org_unidad_administrativa"):
            context_parts.append(f"UNIDAD: {metadata['org_unidad_administrativa']}")

        header = " | ".join(context_parts)
        return f"{header}\n\nCONTENIDO: {chunk_text}"

    @classmethod
    def should_apply(cls, metadata: Dict) -> bool:
        """Determina si aplicar wrapper basado en metadatos"""
        has_hierarchy = (
            metadata.get("title_desc")
            or metadata.get("chapter_title")
            or metadata.get("title_title")
        )
        is_structured = metadata.get("article_title") or metadata.get("mnp_tipo")
        return has_hierarchy or is_structured
