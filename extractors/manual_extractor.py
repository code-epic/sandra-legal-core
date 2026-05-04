"""
Manual Extractor - Extractor para Manuales MNP y documentos organizacionales
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re
from typing import List

from .base_extractor import BaseExtractor, ExtractionResult


class ManualExtractor(BaseExtractor):
    """Extractor para Manuales de Normas y Procedimientos (MNP)"""
    
    MNP_PATTERNS = {
        'manual': r'[Mm]anual\s+(?:de\s+)?',
        'normas_procedimiento': r'[Nn]ormas\s+(?:y\s+)?[Pp]rocedimiento',
        'instructivo': r'[Ii]nstructivo',
        'lineamiento': r'[Ll]ineamiento',
        'procedimiento': r'[Pp]rocedimiento',
    }
    
    ORG_KEYWORDS = [
        'departamento', 'gerencia', 'dirección', 'direccion', 'unidad',
        'coordinación', 'coordinacion', 'división', 'division', 'sección',
        'seccion', 'oficina', 'superintendencia', 'intendencia',
        'comisión', 'comision', 'comité', 'comite',
    ]
    
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """Extrae metadatos de manuales MNP y documentos organizacionales"""
        metadata = {}
        
        # Detectar tipo MNP
        mnp_tipo = self._detect_mnp_type(text)
        if mnp_tipo:
            metadata['mnp_tipo'] = mnp_tipo
        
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
        match = re.search(r'(?:Área|Dirección|Direccion|Departamento|Gerencia)\s+Responsable[:\s]+(.+?)(?=\n|$)', text, re.IGNORECASE)
        if match:
            metadata['area_responsable'] = match.group(1).strip()
        
        # Extraer palabras clave organizacionales (Departamento, Gerencia, etc.)
        org_keywords = self._extract_org_keywords(text)
        if org_keywords:
            metadata['org_keywords'] = org_keywords
        
        # Extraer nombres de departamento/gerencia específicos
        depto_gerencia = self._extract_depto_gerencia(text)
        if depto_gerencia:
            metadata['unidad_administrativa'] = depto_gerencia.get('unidad', '')
            metadata['destinatarios'] = depto_gerencia.get('destinatarios', '')
        
        # Nombre del documento y ruta
        if file_path:
            from pathlib import Path
            metadata['documento_nombre'] = Path(file_path).stem
            metadata['documento_ruta'] = str(Path(file_path).resolve())
        
        # Calcular confianza
        confidence = 0.0
        if metadata.get('mnp_code'):
            confidence = 0.95
        elif metadata.get('mnp_tipo'):
            confidence = 0.85
        elif metadata.get('org_keywords'):
            confidence = 0.7
        else:
            confidence = 0.5
        
        return ExtractionResult(
            success=True,
            metadata=metadata,
            confidence=confidence,
            extractor_name=self.extractor_name
        )
    
    def _detect_mnp_type(self, text: str) -> str:
        """Detecta el tipo de documento MNP"""
        text_lower = text[:2000].lower()  # Revisar primeras 2000 chars
        
        if re.search(r'manual\s+de\s+normas\s+y\s+procedimiento', text_lower):
            return 'Manual de Normas y Procedimiento'
        elif re.search(r'manual\s+de\s+procedimiento', text_lower):
            return 'Manual de Procedimiento'
        elif re.search(r'manual\s+(?:administrativo|operativo|interno)', text_lower):
            return 'Manual'
        elif re.search(r'normas\s+y\s+procedimiento', text_lower):
            return 'Normas de Procedimiento'
        elif re.search(r'instructivo', text_lower):
            return 'Instructivo'
        elif re.search(r'lineamiento', text_lower):
            return 'Lineamiento'
        
        return ''
    
    def _extract_org_keywords(self, text: str) -> List[str]:
        """Extrae palabras clave organizacionales del texto"""
        found = []
        text_lower = text.lower()
        
        for keyword in self.ORG_KEYWORDS:
            if keyword in text_lower:
                found.append(keyword.capitalize())
        
        return found[:10]  # Limitar a 10 keywords
    
    def _extract_depto_gerencia(self, text: str) -> dict:
        """Extrae nombres específicos de departamentos y gerencias"""
        result = {'unidad': '', 'destinatarios': ''}
        
        # Patrones para capturar nombres de unidades organizacionales
        patterns_unidad = [
            r'(?:Departamento|departamento)\s+(?:de|del|De|Del)?\s+([A-ZÁÉÍÓÚÑa-záéíóúñ\s]+?)(?:\n|,|\.)',
            r'(?:Gerencia|gerencia)\s+(?:de|del|De|Del)?\s+([A-ZÁÉÍÓÚÑa-záéíóúñ\s]+?)(?:\n|,|\.)',
            r'(?:Dirección|Direccion|dirección|direccion)\s+(?:de|del|De|Del)?\s+([A-ZÁÉÍÓÚÑa-záéíóúñ\s]+?)(?:\n|,|\.)',
            r'(?:Unidad|unidad)\s+(?:de|del|De|Del)?\s+([A-ZÁÉÍÓÚÑa-záéíóúñ\s]+?)(?:\n|,|\.)',
            r'(?:Coordinación|Coordinacion|coordinación|coordinacion)\s+(?:de|del|De|Del)?\s+([A-ZÁÉÍÓÚÑa-záéíóúñ\s]+?)(?:\n|,|\.)',
        ]
        
        unidades = []
        for pattern in patterns_unidad:
            matches = re.findall(pattern, text)
            for match in matches:
                cleaned = match.strip()
                if len(cleaned) > 3 and len(cleaned) < 80:
                    unidades.append(cleaned)
        
        if unidades:
            result['unidad'] = '; '.join(list(set(unidades))[:5])
        
        # Extraer destinatarios
        match = re.search(r'[Dd]estinat[ariosario]*[:\s]+([^\n]{10,100})', text)
        if match:
            result['destinatarios'] = match.group(1).strip()
        
        return result
