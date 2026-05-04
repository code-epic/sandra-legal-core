"""
Sentencia Extractor - Extractor para Sentencias Judiciales
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re

from .base_extractor import BaseExtractor, ExtractionResult


class SentenciaExtractor(BaseExtractor):
    """Extractor para Sentencias y actos judiciales"""
    
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """Extrae metadatos de sentencias"""
        metadata = {}
        
        # Número de expediente
        match = re.search(r'Expediente[:\s]+([A-Z0-9-]+)', text, re.IGNORECASE)
        if match:
            metadata['expediente'] = match.group(1)
        
        # Número de sentencia
        match = re.search(r'Sentencia[:\s]+(?:N[°º]?\s*)?([0-9/-]+)', text, re.IGNORECASE)
        if match:
            metadata['numero_sentencia'] = match.group(1)
        
        # Juzgado/Sala
        match = re.search(r'(?:Juzgado|Sala)[:\s]+(.+?)(?=\n|$)', text, re.IGNORECASE)
        if match:
            metadata['juzgado'] = match.group(1).strip()
        
        # Magistrado/Juez
        match = re.search(r'(?:Magistrado|Juez)[\sA-Za-z]+[:\s]+(.+?)(?=\n|$)', text, re.IGNORECASE)
        if match:
            metadata['magistrado_ponente'] = match.group(1).strip()
        
        # Partes (demandante/demandado)
        match = re.search(r'(?:Demandante|Actor)[:\s]+(.+?)(?=\n|$)', text, re.IGNORECASE)
        if match:
            metadata['demandante'] = match.group(1).strip()
        
        match = re.search(r'(?:Demandado|Demandada)[:\s]+(.+?)(?=\n|$)', text, re.IGNORECASE)
        if match:
            metadata['demandado'] = match.group(1).strip()
        
        # Fecha de sentencia
        fechas = self._extract_dates(text)
        if fechas:
            metadata['fecha_sentencia'] = fechas[0]
        
        confidence = 0.7 if metadata.get('expediente') else 0.4
        
        return ExtractionResult(
            success=True,
            metadata=metadata,
            confidence=confidence,
            extractor_name=self.extractor_name
        )
