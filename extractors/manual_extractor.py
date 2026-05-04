"""
Manual Extractor - Extractor para Manuales MNP
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re

from .base_extractor import BaseExtractor, ExtractionResult


class ManualExtractor(BaseExtractor):
    """Extractor para Manuales de Normas y Procedimientos (MNP)"""
    
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """Extrae metadatos de manuales MNP"""
        metadata = {}
        
        # Código MNP patrón XX-XX-X-XX-X
        match = re.search(r'\b([A-Z]{2}-[A-Z]{2}-[A-Z]-[0-9]{2}-[0-9])\b', text)
        if match:
            metadata['mnp_code'] = match.group(1)
            # Parsear código
            parts = match.group(1).split('-')
            metadata['area'] = parts[0]
            metadata['sub_area'] = parts[1]
            metadata['tipo_doc'] = parts[2]
            metadata['numero'] = parts[3]
            metadata['version'] = parts[4]
        
        # Versión del manual
        match = re.search(r'Versión[:\s]+([0-9.]+)', text, re.IGNORECASE)
        if match:
            metadata['version_manual'] = match.group(1)
        
        # Fecha de aprobación
        fechas = self._extract_dates(text)
        if fechas:
            metadata['fecha_aprobacion'] = fechas[0]
        
        # Área responsable
        match = re.search(r'(?:Área|Dirección|Departamento)\s+Responsable[:\s]+(.+?)(?=\n|$)', text, re.IGNORECASE)
        if match:
            metadata['area_responsable'] = match.group(1).strip()
        
        confidence = 0.9 if metadata.get('mnp_code') else 0.5
        
        return ExtractionResult(
            success=True,
            metadata=metadata,
            confidence=confidence,
            extractor_name=self.extractor_name
        )
