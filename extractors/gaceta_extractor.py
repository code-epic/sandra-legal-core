"""
Gaceta Extractor - Extractor y descomponedor de Gacetas Oficiales
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re
from typing import List, Dict, Any

from .base_extractor import BaseExtractor, ExtractionResult


class GacetaExtractor(BaseExtractor):
    """Extractor para Gacetas Oficiales - descompone en normas individuales"""
    
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """Extrae metadatos de Gaceta y descompone en normas"""
        metadata = {}
        
        # Número de Gaceta
        match = re.search(r'Gaceta\s+Oficial\s+N[°º]?\s*(\d+)', text, re.IGNORECASE)
        if match:
            metadata['numero_gaceta'] = match.group(1)
        
        # Tipo (Extraordinario/Ordinario)
        match = re.search(r'Gaceta\s+Oficial.*?(Extraordinario|Ordinario)', text, re.IGNORECASE)
        if match:
            metadata['tipo'] = match.group(1)
        
        # Fecha
        match = re.search(r'(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})', text, re.IGNORECASE)
        if match:
            metadata['fecha'] = f"{match.group(1)} de {match.group(2)} de {match.group(3)}"
        
        # Año y mes romanos
        match = re.search(r'AÑO\s+([CDILMVX]+)\s+-\s+MES\s+([IVX]+)', text, re.IGNORECASE)
        if match:
            metadata['año_romano'] = match.group(1)
            metadata['mes_romano'] = match.group(2)
        
        # Descomponer en normas
        normas = self._descomponer_normas(text)
        metadata['normas_contenidas'] = normas
        metadata['total_normas'] = len(normas)
        
        confidence = 0.9 if metadata.get('numero_gaceta') else 0.3
        
        return ExtractionResult(
            success=True,
            metadata=metadata,
            confidence=confidence,
            extractor_name=self.extractor_name
        )
    
    def _descomponer_normas(self, text: str) -> List[Dict[str, Any]]:
        """Descompone la Gaceta en normas individuales"""
        normas = []
        
        # Patrones para detectar inicio de normas
        patrones_inicio = [
            (r'(Decreto\s+N[°º]?\s*\d+.+?)(?=Decreto|Ley|Resolución|$)', 'DECRETO'),
            (r'(Ley\s+.+?)(?=Decreto|Ley|Resolución|$)', 'LEY'),
            (r'(Resolución\s+N[°º]?\s*\d+.+?)(?=Decreto|Ley|Resolución|$)', 'RESOLUCION'),
        ]
        
        for patron, tipo in patrones_inicio:
            matches = re.findall(patron, text, re.IGNORECASE | re.DOTALL)
            for match in matches:
                # Extraer número
                num_match = re.search(r'N[°º]?\s*(\d+)', match)
                numero = num_match.group(1) if num_match else ""
                
                normas.append({
                    'tipo': tipo,
                    'numero': numero,
                    'extracto': match[:200].replace('\n', ' ')
                })
        
        return normas
