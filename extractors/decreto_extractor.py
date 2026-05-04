"""
Decreto Extractor - Extractor para Decretos y Providencias
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re
from typing import Dict, List, Any

from .base_extractor import BaseExtractor, ExtractionResult


class DecretoExtractor(BaseExtractor):
    """Extractor para Decretos, Providencias y normas administrativas"""
    
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """Extrae metadatos de decretos"""
        metadata = {}
        
        # Número de decreto
        match = re.search(r'Decreto\s+N[°º]?\s*(\d+)', text, re.IGNORECASE)
        if match:
            metadata['numero_decreto'] = match.group(1)
        
        # Considerandos
        considerandos = re.findall(r'CONSIDERANDO[:\s]+([^\n]+)', text, re.IGNORECASE)
        if considerandos:
            metadata['considerandos'] = considerandos[:5]  # Primeros 5
        
        # Parte resolutiva
        match = re.search(r'RESUELVE[:\s]+(.+?)(?=Artículo|Dado|$)', text, re.IGNORECASE | re.DOTALL)
        if match:
            metadata['resuelve'] = match.group(1).strip()[:300]
        
        # Artículos
        articulos = re.findall(r'Artículo\s+(\d+)[.:]?\s*(.+?)(?=Artículo|\Z)', text, re.IGNORECASE | re.DOTALL)
        metadata['total_articulos'] = len(articulos)
        
        confidence = 0.7 if metadata.get('numero_decreto') else 0.3
        
        return ExtractionResult(
            success=True,
            metadata=metadata,
            confidence=confidence,
            extractor_name=self.extractor_name
        )
