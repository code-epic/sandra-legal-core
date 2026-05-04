"""
Search Filters - Filtros de búsqueda jerárquica
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from enum import Enum
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime


class KelsenLevel(Enum):
    """Niveles de la Pirámide de Kelsen"""
    CONSTITUCION = 1
    TREATIES = 2
    LAWS = 3
    DECREES = 4
    RESOLUTIONS = 5
    ACTS = 6


@dataclass
class SearchFilters:
    """
    Filtros de búsqueda para documentos legales.
    
    Attributes:
        kelsen_levels: Niveles Kelsen a incluir (None = todos)
        institutions: Instituciones a filtrar
        date_from: Fecha inicio (ISO format)
        date_to: Fecha fin (ISO format)
        document_types: Tipos de documento
        vigenicy: Estado de vigencia
        mnp_codes: Códigos MNP específicos
        search_in_content: Buscar en contenido (True) o solo metadatos (False)
    """
    kelsen_levels: Optional[List[KelsenLevel]] = None
    institutions: Optional[List[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    document_types: Optional[List[str]] = None
    vigency: Optional[str] = None  # 'vigente', 'derogada', 'todas'
    mnp_codes: Optional[List[str]] = None
    search_in_content: bool = True
    
    def to_chroma_where(self) -> Dict[str, Any]:
        """
        Convierte filtros a formato where de ChromaDB.
        
        Returns:
            Diccionario de filtros para ChromaDB
        """
        conditions = {}
        
        # Nivel Kelsen
        if self.kelsen_levels:
            levels = [str(level.value) for level in self.kelsen_levels]
            if len(levels) == 1:
                conditions['kelsen_level'] = levels[0]
            else:
                conditions['$or'] = [
                    {'kelsen_level': level} for level in levels
                ]
        
        # Institución
        if self.institutions:
            if len(self.institutions) == 1:
                conditions['institution'] = self.institutions[0]
            else:
                if '$or' in conditions:
                    # Combinar condiciones existentes
                    existing = conditions.pop('$or')
                    conditions['$or'] = [
                        {**dict(item), 'institution': inst}
                        for item in existing
                        for inst in self.institutions
                    ]
                else:
                    conditions['$or'] = [
                        {'institution': inst} for inst in self.institutions
                    ]
        
        # Tipo de documento
        if self.document_types:
            if len(self.document_types) == 1:
                conditions['document_type'] = self.document_types[0]
            else:
                if '$or' in conditions:
                    existing = conditions.pop('$or')
                    conditions['$or'] = [
                        {**dict(item), 'document_type': dtype}
                        for item in existing
                        for dtype in self.document_types
                    ]
                else:
                    conditions['$or'] = [
                        {'document_type': dtype} for dtype in self.document_types
                    ]
        
        # Vigencia
        if self.vigency and self.vigency != 'todas':
            conditions['vigency'] = self.vigency
        
        # Códigos MNP
        if self.mnp_codes:
            if len(self.mnp_codes) == 1:
                conditions['mnp_code'] = self.mnp_codes[0]
            else:
                if '$or' in conditions:
                    existing = conditions.pop('$or')
                    conditions['$or'] = [
                        {**dict(item), 'mnp_code': code}
                        for item in existing
                        for code in self.mnp_codes
                    ]
                else:
                    conditions['$or'] = [
                        {'mnp_code': code} for code in self.mnp_codes
                    ]
        
        return conditions if conditions else None
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SearchFilters':
        """Crea filtros desde diccionario"""
        # Convertir niveles Kelsen
        levels = None
        if 'kelsen_levels' in data:
            levels = [
                KelsenLevel[level] if isinstance(level, str) else KelsenLevel(level)
                for level in data['kelsen_levels']
            ]
        
        return cls(
            kelsen_levels=levels,
            institutions=data.get('institutions'),
            date_from=data.get('date_from'),
            date_to=data.get('date_to'),
            document_types=data.get('document_types'),
            vigency=data.get('vigency'),
            mnp_codes=data.get('mnp_codes'),
            search_in_content=data.get('search_in_content', True),
        )
