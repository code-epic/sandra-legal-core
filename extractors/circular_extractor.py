"""
Circular Extractor - Extractor para Circulares
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re

from .base_extractor import BaseExtractor, ExtractionResult


class CircularExtractor(BaseExtractor):
    """Extractor para Circulares de instituciones"""
    
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """Extrae metadatos de circulares"""
        metadata = {}
        
        # Número de circular
        match = re.search(r'Circular\s+(?:N[°º]?\s*)?(\d+[-]?\d*)', text, re.IGNORECASE)
        if match:
            metadata['numero_circular'] = match.group(1)
        
        # Año
        match = re.search(r'(?:año|year)[\s.:]+(\d{4})', text, re.IGNORECASE)
        if match:
            metadata['año'] = match.group(1)
        
        # Destinatarios
        match = re.search(r'(?:Dirigida|Destinatarios?)[:\s]+(.+?)(?=\n|Objeto)', text, re.IGNORECASE)
        if match:
            metadata['destinatarios'] = match.group(1).strip()
        
        # Objeto
        match = re.search(r'Objeto[:\s]+(.+?)(?=\n|$)', text, re.IGNORECASE)
        if match:
            metadata['objeto'] = match.group(1).strip()[:200]
        
        confidence = 0.8 if metadata.get('numero_circular') else 0.4
        
        return ExtractionResult(
            success=True,
            metadata=metadata,
            confidence=confidence,
            extractor_name=self.extractor_name
        )
