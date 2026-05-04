"""
Kelsen Searcher - Motor de búsqueda jerárquica
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import os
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
    """
    
    def __init__(self, host: str = "localhost", port: int = 8200,
                 collection_name: str = "documentos_legales"):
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
                host=self.host,
                port=self.port,
                settings=Settings(allow_reset=True)
            )
            self.collection = self.client.get_collection(name=self.collection_name)
    
    def search(
        self,
        query: str,
        filters: Optional[SearchFilters] = None,
        n_results: int = 10,
        **kwargs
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
            include=["documents", "metadatas", "distances"]
        )
        
        # Formatear resultados
        search_results = []
        
        if results and results['ids']:
            for i, doc_id in enumerate(results['ids'][0]):
                distance = results['distances'][0][i] if results['distances'] else 0.0
                # Convertir distancia a score (0-1)
                score = 1.0 - min(distance, 1.0)
                
                result = SearchResult(
                    id=doc_id,
                    text=results['documents'][0][i] if results['documents'] else "",
                    metadata=results['metadatas'][0][i] if results['metadatas'] else {},
                    distance=distance,
                    score=score
                )
                search_results.append(result)
        
        return search_results
    
    def search_by_level(
        self,
        query: str,
        level: KelsenLevel,
        n_results: int = 10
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
        self,
        query: str,
        institution: str,
        n_results: int = 10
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
    
    def search_by_mnp(
        self,
        mnp_code: str,
        n_results: int = 10
    ) -> List[SearchResult]:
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
            result = self.collection.get(
                ids=[doc_id],
                include=["documents", "metadatas"]
            )
            
            if result and result['ids']:
                return SearchResult(
                    id=result['ids'][0],
                    text=result['documents'][0] if result['documents'] else "",
                    metadata=result['metadatas'][0] if result['metadatas'] else {},
                    distance=0.0,
                    score=1.0
                )
        except Exception:
            pass
        
        return None
    
    def get_hierarchy_path(
        self,
        doc_id: str
    ) -> List[Dict[str, Any]]:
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
            
            path.append({
                'id': doc.id,
                'level': doc.metadata.get('kelsen_level', 'unknown'),
                'title': doc.metadata.get('title', 'Unknown'),
                'type': doc.metadata.get('document_type', 'unknown'),
            })
            
            # Buscar documento padre
            parent_id = doc.metadata.get('parent_id')
            if not parent_id or parent_id == current_id:
                break
            
            current_id = parent_id
            iteration += 1
        
        return path
