"""
Base Extractor - Clase base para extractores de metadatos
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from datetime import datetime


@dataclass
class ExtractionResult:
    """Resultado de la extracción de metadatos"""
    success: bool
    metadata: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    confidence: float = 0.0
    extractor_name: str = ""


class BaseExtractor(ABC):
    """
    Clase base para extractores de metadatos.
    
    Los extractores especializados heredan de esta clase
    para implementar extracción específica por tipo de documento.
    """
    
    def __init__(self, config: Optional[Dict] = None):
        """
        Inicializa el extractor.
        
        Args:
            config: Configuración opcional
        """
        self.config = config or {}
        self.extractor_name = self.__class__.__name__
    
    @abstractmethod
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """
        Extrae metadatos del texto.
        
        Args:
            text: Texto del documento
            file_path: Ruta al archivo (opcional)
            
        Returns:
            ExtractionResult con metadatos extraídos
        """
        pass
    
    def _extract_dates(self, text: str) -> List[str]:
        """
        Extrae fechas del texto.
        
        Args:
            text: Texto a analizar
            
        Returns:
            Lista de fechas encontradas
        """
        import re
        
        patterns = [
            # 29 de diciembre de 2015
            r'\d{1,2}\s+de\s+\w+\s+de\s+\d{4}',
            # 29/12/2015
            r'\d{1,2}/\d{1,2}/\d{4}',
            # 2015-12-29
            r'\d{4}-\d{2}-\d{2}',
        ]
        
        dates = []
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            dates.extend(matches)
        
        return list(set(dates))  # Eliminar duplicados
    
    def _extract_numbers(self, text: str, prefix: str) -> List[str]:
        """
        Extrae números con un prefijo específico.
        
        Args:
            text: Texto a analizar
            prefix: Prefijo a buscar (ej: 'N°', 'Número')
            
        Returns:
            Lista de números encontrados
        """
        import re
        
        pattern = rf'{prefix}\s*[.:]?\s*([0-9.,]+)'
        matches = re.findall(pattern, text, re.IGNORECASE)
        
        return [m.strip() for m in matches]
    
    def _extract_article_references(self, text: str) -> List[Dict[str, str]]:
        """
        Extrae referencias a artículos de otras leyes.
        
        Args:
            text: Texto a analizar
            
        Returns:
            Lista de referencias {"ley": "...", "articulo": "..."}
        """
        import re
        
        references = []
        
        # Patrón: Artículo X de la Ley Y
        pattern = r'Art[ií]culo\s+(\d+).*?(?:de\s+la)?\s*Ley\s+([0-9.]+)'
        matches = re.findall(pattern, text, re.IGNORECASE)
        
        for match in matches:
            references.append({
                'articulo': match[0],
                'ley': match[1]
            })
        
        return references
    
    def _calculate_confidence(self, found_fields: int, total_fields: int) -> float:
        """
        Calcula nivel de confianza basado en campos encontrados.
        
        Args:
            found_fields: Campos encontrados
            total_fields: Total de campos esperados
            
        Returns:
            Confianza entre 0 y 1
        """
        if total_fields == 0:
            return 0.0
        
        return min(found_fields / total_fields, 1.0)
