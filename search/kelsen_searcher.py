"""
Kelsen Searcher - Motor de búsqueda jerárquica
"""

from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")

import re
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

import chromadb
from chromadb.config import Settings

from .search_filters import SearchFilters, KelsenLevel
from core.utils import generate_vector


@dataclass
class SearchResult:
    """Resultado de búsqueda"""

    id: str
    text: str
    metadata: Dict[str, Any]
    distance: float
    score: float


class KelsenSearcher:
    """
    Motor de búsqueda con filtros jerárquicos.

    Permite buscar documentos filtrando por:
    - Nivel Kelsen (jerarquía normativa)
    - Institución emisora
    - Rango de fechas
    - Tipo de documento
    - Estado de vigencia
    - Códigos MNP
    - Búsqueda organizacional (Departamento, Gerencia)
    """

    ORG_KEYWORDS = [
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

    def __init__(
        self, host: str = "localhost", port: int = 8200, collection_name: str = "documentos_legales"
    ):
        """
        Inicializa el buscador.

        Args:
            host: Host de ChromaDB
            port: Puerto de ChromaDB
            collection_name: Nombre de la colección
        """
        self.host = host
        self.port = port
        self.collection_name = collection_name
        self.client = None
        self.collection = None

    def connect(self):
        """Conecta a ChromaDB"""
        if self.client is None:
            self.client = chromadb.HttpClient(
                host=self.host, port=self.port, settings=Settings(allow_reset=True)
            )
            self.collection = self.client.get_collection(name=self.collection_name)

    def is_organizational_query(self, query: str) -> bool:
        """
        Detecta si la consulta es de tipo organizacional.

        Args:
            query: Texto de la consulta

        Returns:
            True si es una consulta organizacional
        """
        query_lower = query.lower()

        # Verificar keywords organizacionales
        for keyword in self.ORG_KEYWORDS:
            if keyword in query_lower:
                return True

        # Verificar patrones como "manual de", "normas de", "procedimiento de"
        org_patterns = [
            r"manual\s+de",
            r"normas\s+(?:y\s+)?procedimiento",
            r"instructivo",
            r"lineamiento",
            r"procedimiento\s+de",
        ]

        for pattern in org_patterns:
            if re.search(pattern, query_lower):
                return True

        return False

    def search_organizational(
        self,
        query: str,
        n_results: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Búsqueda organizacional con contexto completo.

        Cuando el usuario busca "Departamento X" o "Gerencia Y",
        devuelve todos los documentos relacionados con el mayor contexto posible.

        Args:
            query: Texto de búsqueda organizacional
            n_results: Número máximo de resultados

        Returns:
            Lista de documentos organizacionales con contexto completo
        """
        self.connect()

        query_lower = query.lower()

        # Extraer entidad buscada (nombre del departamento/gerencia)
        entity_name = self._extract_org_entity(query)

        # Construir filtros para búsqueda por metadatos
        where_conditions = []

        # Buscar en org_keywords
        for keyword in self.ORG_KEYWORDS:
            if keyword in query_lower:
                where_conditions.append({"org_keywords": {"$contains": keyword.capitalize()}})

        # Buscar en unidad_administrativa
        if entity_name:
            where_conditions.append({"org_unidad_administrativa": {"$contains": entity_name}})
            where_conditions.append({"documento_nombre": {"$contains": entity_name}})

        # Si hay condiciones, buscar por metadatos
        org_results = []
        if where_conditions:
            try:
                # Buscar con OR de condiciones
                for condition in where_conditions:
                    try:
                        results = self.collection.get(
                            where=condition, include=["documents", "metadatas"], limit=n_results
                        )
                        if results and results["ids"]:
                            for i, doc_id in enumerate(results["ids"]):
                                # Evitar duplicados
                                if not any(r["id"] == doc_id for r in org_results):
                                    org_results.append(
                                        {
                                            "id": doc_id,
                                            "text": (
                                                results["documents"][i]
                                                if results["documents"]
                                                else ""
                                            ),
                                            "metadata": (
                                                results["metadatas"][i]
                                                if results["metadatas"]
                                                else {}
                                            ),
                                            "source": "metadata",
                                        }
                                    )
                    except Exception:
                        continue
            except Exception:
                pass

        # También hacer búsqueda semántica para complementar
        try:
            query_embedding = generate_vector(query)
            if query_embedding:
                semantic_results = self.collection.query(
                    query_embeddings=[query_embedding],
                    n_results=n_results,
                    include=["documents", "metadatas", "distances"],
                )

                if semantic_results and semantic_results["ids"]:
                    for i, doc_id in enumerate(semantic_results["ids"][0]):
                        # Evitar duplicados
                        if not any(r["id"] == doc_id for r in org_results):
                            distance = (
                                semantic_results["distances"][0][i]
                                if semantic_results["distances"]
                                else 0.0
                            )
                            score = 1.0 - min(distance, 1.0)
                            org_results.append(
                                {
                                    "id": doc_id,
                                    "text": (
                                        semantic_results["documents"][0][i]
                                        if semantic_results["documents"]
                                        else ""
                                    ),
                                    "metadata": (
                                        semantic_results["metadatas"][0][i]
                                        if semantic_results["metadatas"]
                                        else {}
                                    ),
                                    "score": score,
                                    "source": "semantic",
                                }
                            )
        except Exception:
            pass

        return org_results[:n_results]

    def _extract_org_entity(self, query: str) -> str:
        """
        Extrae el nombre de la entidad organizacional de la consulta.

        Ejemplo: "Departamento de Recursos Humanos" -> "Recursos Humanos"

        Args:
            query: Texto de la consulta

        Returns:
            Nombre de la entidad extraída
        """
        query_lower = query.lower()

        # Patrones para extraer entidad
        patterns = [
            r"(?:departamento|gerencia|dirección|direccion|unidad|coordinación|coordinacion)\s+(?:de|del)?\s+(.+?)(?:\s+y|\s+en|\s+para|\s+de\s+la|$)",
        ]

        for pattern in patterns:
            match = re.search(pattern, query_lower)
            if match:
                return match.group(1).strip().title()

        # Si no hay patrón específico, devolver la consulta limpia
        return query.strip()

    def search(
        self, query: str, filters: Optional[SearchFilters] = None, n_results: int = 10, **kwargs
    ) -> List[SearchResult]:
        """
        Busca documentos con filtros jerárquicos.

        Args:
            query: Texto de búsqueda
            filters: Filtros de búsqueda
            n_results: Número de resultados
            **kwargs: Opciones adicionales

        Returns:
            Lista de resultados
        """
        self.connect()

        # Si es consulta organizacional, usar búsqueda especializada
        if self.is_organizational_query(query):
            org_results = self.search_organizational(query, n_results)
            # Convertir a SearchResult
            search_results = []
            for r in org_results:
                score = r.get("score", 0.8)
                distance = 1.0 - score
                search_results.append(
                    SearchResult(
                        id=r["id"],
                        text=r["text"],
                        metadata=r["metadata"],
                        distance=distance,
                        score=score,
                    )
                )
            return search_results

        # Generar embedding de la consulta
        query_embedding = generate_vector(query)

        if not query_embedding:
            return []

        # Preparar filtros
        where_clause = filters.to_chroma_where() if filters else None

        # Ejecutar búsqueda
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where_clause,
            include=["documents", "metadatas", "distances"],
        )

        # Formatear resultados
        search_results = []

        if results and results["ids"]:
            for i, doc_id in enumerate(results["ids"][0]):
                distance = results["distances"][0][i] if results["distances"] else 0.0
                # Convertir distancia a score (0-1)
                score = 1.0 - min(distance, 1.0)

                result = SearchResult(
                    id=doc_id,
                    text=results["documents"][0][i] if results["documents"] else "",
                    metadata=results["metadatas"][0][i] if results["metadatas"] else {},
                    distance=distance,
                    score=score,
                )
                search_results.append(result)

        return search_results

    def search_by_level(
        self, query: str, level: KelsenLevel, n_results: int = 10
    ) -> List[SearchResult]:
        """
        Busca en un nivel Kelsen específico.

        Args:
            query: Texto de búsqueda
            level: Nivel Kelsen
            n_results: Número de resultados

        Returns:
            Lista de resultados
        """
        filters = SearchFilters(kelsen_levels=[level])
        return self.search(query, filters, n_results)

    def search_by_institution(
        self, query: str, institution: str, n_results: int = 10
    ) -> List[SearchResult]:
        """
        Busca por institución.

        Args:
            query: Texto de búsqueda
            institution: Código de institución
            n_results: Número de resultados

        Returns:
            Lista de resultados
        """
        filters = SearchFilters(institutions=[institution])
        return self.search(query, filters, n_results)

    def search_by_mnp(self, mnp_code: str, n_results: int = 10) -> List[SearchResult]:
        """
        Busca por código MNP.

        Args:
            mnp_code: Código MNP
            n_results: Número de resultados

        Returns:
            Lista de resultados
        """
        filters = SearchFilters(mnp_codes=[mnp_code])
        # Búsqueda por código no necesita query textual
        return self.search(mnp_code, filters, n_results)

    def get_document_by_id(self, doc_id: str) -> Optional[SearchResult]:
        """
        Obtiene un documento por su ID.

        Args:
            doc_id: ID del documento

        Returns:
            Resultado o None
        """
        self.connect()

        try:
            result = self.collection.get(ids=[doc_id], include=["documents", "metadatas"])

            if result and result["ids"]:
                return SearchResult(
                    id=result["ids"][0],
                    text=result["documents"][0] if result["documents"] else "",
                    metadata=result["metadatas"][0] if result["metadatas"] else {},
                    distance=0.0,
                    score=1.0,
                )
        except Exception:
            pass

        return None

    def get_hierarchy_path(self, doc_id: str) -> List[Dict[str, Any]]:
        """
        Obtiene la ruta jerárquica de un documento.

        Traza desde el documento hasta la Constitución.

        Args:
            doc_id: ID del documento

        Returns:
            Lista de documentos en la ruta (de más específico a más general)
        """
        self.connect()

        path = []
        current_id = doc_id

        # Evitar bucles infinitos
        max_iterations = 10
        iteration = 0

        while current_id and iteration < max_iterations:
            doc = self.get_document_by_id(current_id)
            if not doc:
                break

            path.append(
                {
                    "id": doc.id,
                    "level": doc.metadata.get("kelsen_level", "unknown"),
                    "title": doc.metadata.get("title", "Unknown"),
                    "type": doc.metadata.get("document_type", "unknown"),
                }
            )

            # Buscar documento padre
            parent_id = doc.metadata.get("parent_id")
            if not parent_id or parent_id == current_id:
                break

            current_id = parent_id
            iteration += 1

        return path
