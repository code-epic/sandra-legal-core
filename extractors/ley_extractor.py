"""
Ley Extractor - Extractor de metadatos para Leyes (Nivel 2-3)
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re
from typing import Dict, List, Any

from .base_extractor import BaseExtractor, ExtractionResult


class LeyExtractor(BaseExtractor):
    """
    Extractor especializado para Leyes (Orgánicas y Ordinarias).
    
    Extrae:
    - Número de ley
    - Fecha de emisión/publicación
    - Gaceta Oficial
    - Título completo
    - Objeto/pretensión
    - Títulos y capítulos
    """
    
    def extract(self, text: str, file_path: str = "") -> ExtractionResult:
        """
        Extrae metadatos de una ley.
        
        Args:
            text: Texto de la ley
            file_path: Ruta al archivo
            
        Returns:
            ExtractionResult con metadatos
        """
        metadata = {}
        errors = []
        found_fields = 0
        total_fields = 6
        
        try:
            # Extraer número de ley
            numero = self._extract_ley_number(text)
            if numero:
                metadata['numero_ley'] = numero
                found_fields += 1
            
            # Extraer título completo
            titulo = self._extract_titulo(text)
            if titulo:
                metadata['titulo_completo'] = titulo
                metadata['nombre_corto'] = self._extract_nombre_corto(text)
                found_fields += 1
            
            # Extraer fechas
            fechas = self._extract_dates(text)
            if fechas:
                metadata['fechas_detectadas'] = fechas[:3]  # Máximo 3 fechas
                found_fields += 1
            
            # Extraer Gaceta Oficial
            gaceta = self._extract_gaceta(text)
            if gaceta:
                metadata['gaceta_oficial'] = gaceta
                found_fields += 1
            
            # Extraer objeto/pretensión
            objeto = self._extract_objeto(text)
            if objeto:
                metadata['objeto'] = objeto
                found_fields += 1
            
            # Extraer estructura (títulos y capítulos)
            estructura = self._extract_estructura(text)
            if estructura:
                metadata['estructura'] = estructura
                found_fields += 1
            
            confidence = self._calculate_confidence(found_fields, total_fields)
            
            return ExtractionResult(
                success=True,
                metadata=metadata,
                errors=errors,
                confidence=confidence,
                extractor_name=self.extractor_name
            )
            
        except Exception as e:
            errors.append(str(e))
            return ExtractionResult(
                success=False,
                metadata=metadata,
                errors=errors,
                confidence=0.0,
                extractor_name=self.extractor_name
            )
    
    def _extract_ley_number(self, text: str) -> str:
        """Extrae número de ley o decreto"""
        patterns = [
            r'(?:Ley|Decreto)\s+N[°º]?\s*([0-9.,]+)',
            r'Decreto\s+N[°º]?\s*(\d+(?:\.\d+)?)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1)
        
        return ""
    
    def _extract_titulo(self, text: str) -> str:
        """Extrae título completo de la ley"""
        # Buscar en primeras 10 líneas
        lines = text.split('\n')[:10]
        
        for line in lines:
            line = line.strip()
            if len(line) > 30 and (
                'ley' in line.lower() or 
                'decreto' in line.lower() or
                'orgánica' in line.lower()
            ):
                return line
        
        return ""
    
    def _extract_nombre_corto(self, text: str) -> str:
        """Extrae nombre corto de la ley"""
        # Buscar entre comillas o conocidos
        nombres_conocidos = [
            r'["\']?(Ley Negro Primero)["\']?',
            r'["\']?(Ley Orgánica de [^"\']+)["\']?',
        ]
        
        for pattern in nombres_conocidos:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1)
        
        return ""
    
    def _extract_gaceta(self, text: str) -> Dict[str, str]:
        """Extrae información de Gaceta Oficial"""
        gaceta = {}
        
        # Número de Gaceta
        match = re.search(r'Gaceta\s+Oficial\s+N[°º]?\s*(\d+)', text, re.IGNORECASE)
        if match:
            gaceta['numero'] = match.group(1)
        
        # Tipo (Extraordinario/Ordinario)
        match = re.search(r'Gaceta\s+Oficial.*?(Extraordinario|Ordinario)', text, re.IGNORECASE)
        if match:
            gaceta['tipo'] = match.group(1)
        
        # Año y mes romanos
        match = re.search(r'AÑO\s+([CDILMVX]+)\s+-\s+MES\s+([IVX]+)', text, re.IGNORECASE)
        if match:
            gaceta['año_romano'] = match.group(1)
            gaceta['mes_romano'] = match.group(2)
        
        return gaceta
    
    def _extract_objeto(self, text: str) -> str:
        """Extrae el objeto o pretensión de la ley"""
        patterns = [
            r'tiene\s+por\s+objeto\s+(.+?)(?:\.|;)',
            r'Objeto[:.]\s*(.+?)(?:\n|$)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                return match.group(1).strip()[:200]  # Limitar a 200 chars
        
        return ""
    
    def _extract_estructura(self, text: str) -> Dict[str, Any]:
        """Extrae estructura de títulos y capítulos"""
        estructura = {
            'titulos': [],
            'capitulos': [],
            'total_articulos': 0
        }
        
        # Extraer títulos
        titulos = re.findall(r'TÍTULO\s+([IVX]+)[.:]?\s*(.+?)(?=\n|$)', text, re.IGNORECASE)
        for num, titulo in titulos:
            estructura['titulos'].append({
                'numero': num,
                'titulo': titulo.strip()
            })
        
        # Extraer capítulos
        capitulos = re.findall(r'CAPÍTULO\s+([IVX]+)[.:]?\s*(.+?)(?=\n|$)', text, re.IGNORECASE)
        for num, cap in capitulos:
            estructura['capitulos'].append({
                'numero': num,
                'titulo': cap.strip()
            })
        
        # Contar artículos
        articulos = re.findall(r'Artículo\s+\d+', text, re.IGNORECASE)
        estructura['total_articulos'] = len(articulos)
        
        return estructura
