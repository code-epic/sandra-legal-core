"""
Kelsen Classifier - Sistema de clasificación jerárquica de documentos legales
Basado en la Pirámide de Kelsen adaptada al derecho venezolano

Autor: Eira (Agente Python ML/DL)
Versión: 1.0.0
Fecha: 2024-05-02
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import re
import yaml
import json
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Any
from pathlib import Path
from enum import Enum


class KelsenLevel(Enum):
    """Niveles jerárquicos de la Pirámide de Kelsen (Venezuela)"""
    CONSTITUCION = 1
    LEY_ORGANICA = 2
    LEY_ORDINARIA = 3
    REGLAMENTO = 4
    MANUAL = 5
    ACTO_INDIVIDUAL = 6
    
    @property
    def name_es(self) -> str:
        """Nombre en español del nivel"""
        names = {
            1: "Constitución",
            2: "Ley Orgánica",
            3: "Ley Ordinaria",
            4: "Reglamento/Norma Administrativa",
            5: "Manual/Instructivo",
            6: "Acto Individual"
        }
        return names.get(self.value, "Desconocido")


@dataclass
class ClassificationResult:
    """Resultado de la clasificación de un documento"""
    level: KelsenLevel
    level_name: str
    document_type: str
    confidence: float
    matched_patterns: List[str] = field(default_factory=list)
    score_details: Dict[str, float] = field(default_factory=dict)
    metadata_extracted: Dict[str, Any] = field(default_factory=dict)
    
    def __str__(self) -> str:
        return f"Nivel {self.level.value}: {self.level_name} (confianza: {self.confidence:.2%})"


@dataclass
class MNPCode:
    """Código de Manual de Normas y Procedimientos"""
    raw_code: str
    institution: str
    area: str
    sub_area: str
    doc_type: str
    number: str
    version: str
    is_valid: bool
    
    def __str__(self) -> str:
        return self.raw_code


class KelsenClassifier:
    """
    Clasificador de documentos legales basado en la Pirámide de Kelsen.
    
    Detecta automáticamente el nivel jerárquico de un documento legal
    venezolano analizando patrones, estructura y contenido.
    
    Attributes:
        config: Configuración de niveles Kelsen cargada desde YAML
        institutions: Catálogo de instituciones venezolanas
        sample_size: Cantidad de caracteres a analizar del documento
    """
    
    def __init__(self, config_path: Optional[str] = None, sample_size: int = 5000):
        """
        Inicializa el clasificador Kelsen.
        
        Args:
            config_path: Ruta al archivo de configuración YAML
            sample_size: Número de caracteres a analizar del documento
        """
        self.sample_size = sample_size
        self.config = self._load_config(config_path)
        self.institutions = self._load_institutions()
        
        # Compilar patrones regex para mejor performance
        self._compiled_patterns = self._compile_patterns()
        
    def _load_config(self, config_path: Optional[str]) -> Dict:
        """Carga configuración desde archivo YAML"""
        if config_path is None:
            config_path = Path(__file__).parent.parent / "config" / "kelsen_config.yaml"
        
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except Exception as e:
            print(f"Error cargando config: {e}")
            return {}
    
    def _load_institutions(self) -> Dict:
        """Carga catálogo de instituciones"""
        inst_path = Path(__file__).parent.parent / "config" / "institutions.json"
        
        try:
            with open(inst_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return {inst['id']: inst for inst in data.get('institutions', [])}
        except Exception as e:
            print(f"Error cargando instituciones: {e}")
            return {}
    
    def _compile_patterns(self) -> Dict[int, List[Tuple[re.Pattern, int]]]:
        """Pre-compila patrones regex para cada nivel"""
        compiled = {}
        
        hierarchy = self.config.get('kelsen_hierarchy', {})
        for level_num in range(1, 7):
            level_key = f'level_{level_num}'
            level_config = hierarchy.get(level_key, {})
            patterns = level_config.get('patterns', [])
            
            compiled[level_num] = []
            for pattern in patterns:
                try:
                    regex = re.compile(pattern['regex'], re.IGNORECASE | re.MULTILINE)
                    compiled[level_num].append((regex, pattern['weight']))
                except re.error as e:
                    print(f"Error compilando regex: {pattern['regex']}: {e}")
        
        return compiled
    
    def classify(self, text: str) -> ClassificationResult:
        """
        Clasifica un documento en los 6 niveles de Kelsen.
        
        Args:
            text: Contenido del documento a clasificar
            
        Returns:
            ClassificationResult con nivel detectado y metadatos
        """
        # Normalizar texto: reemplazar saltos de línea por espacios para que
        # los patrones funcionen correctamente (el SUMARIO de Gacetas tiene
        # textos cortados en múltiples líneas)
        normalized = re.sub(r'\s+', ' ', text)
        
        # Usar solo una muestra del texto para análisis rápido
        sample = normalized[:self.sample_size].upper()
        
        scores = {level: 0.0 for level in range(1, 7)}
        matched_patterns = {level: [] for level in range(1, 7)}
        
        # Evaluar cada nivel
        for level_num in range(1, 7):
            score, patterns = self._evaluate_level(sample, level_num)
            scores[level_num] = score
            matched_patterns[level_num] = patterns
        
        # Detectar si es Gaceta Oficial (caso especial)
        # Las Gacetas se descomponen, pero NO deben short-circuit la clasificación.
        # Dentro de una Gaceta pueden haber Leyes Orgánicas (nivel 2), Leyes Ordinarias (nivel 3), etc.
        # Marcamos como gaceta pero dejamos que los patrones determinen el nivel real.
        is_gaceta = self._is_gaceta_oficial(sample)
        
        # Detectar código MNP
        mnp_code = self._detect_mnp_code(text)
        if mnp_code and mnp_code.is_valid:
            scores[5] += 15  # Bonus por ser MNP (Nivel 5)
            matched_patterns[5].append(f"MNP_CODE:{mnp_code.raw_code}")
        
        # Determinar nivel ganador
        best_level = max(scores, key=scores.get)
        best_score = scores[best_level]
        
        # Calcular confianza (normalizar a 0-1)
        max_possible = sum(max(w for _, w in self._compiled_patterns[level]) 
                          for level in range(1, 7))
        confidence = min(best_score / 20, 1.0)  # Normalizar, 20 pts = 100%
        
        # Extraer metadatos específicos
        metadata = self._extract_metadata(text, best_level, mnp_code)
        if is_gaceta:
            metadata['es_gaceta'] = True
        
        return ClassificationResult(
            level=KelsenLevel(best_level),
            level_name=KelsenLevel(best_level).name_es,
            document_type=self._determine_document_type(text, best_level),
            confidence=confidence,
            matched_patterns=matched_patterns[best_level],
            score_details=scores,
            metadata_extracted=metadata
        )
    
    def _evaluate_level(self, text: str, level_num: int) -> Tuple[float, List[str]]:
        """
        Evalúa un texto contra los patrones de un nivel específico.
        
        Args:
            text: Texto a evaluar
            level_num: Número de nivel (1-6)
            
        Returns:
            Tupla (score total, lista de patrones coincidentes)
        """
        score = 0.0
        matched = []
        
        patterns = self._compiled_patterns.get(level_num, [])
        
        for regex, weight in patterns:
            matches = regex.findall(text)
            if matches:
                count = len(matches) if isinstance(matches, list) else 1
                # Bonus por múltiples coincidencias pero con decaimiento
                bonus = min(count * 0.5, 3)  # Máximo bonus de 3
                score += weight + bonus
                matched.append(f"{regex.pattern[:30]}... (x{count}, +{weight+bonus:.1f})")
        
        return score, matched
    
    def _is_gaceta_oficial(self, text: str) -> bool:
        """Detecta si el texto es una Gaceta Oficial"""
        gaceta_patterns = [
            r'GACETA\s+OFICIAL',
            r'AÑO\s+[CDILMVX]+\s+-\s+MES',
            r'SUMARIO',
        ]
        
        matches = sum(1 for p in gaceta_patterns if re.search(p, text))
        return matches >= 2
    
    def _detect_mnp_code(self, text: str) -> Optional[MNPCode]:
        """
        Detecta y parsea códigos MNP en el texto.
        
        Patrón: XX-XX-X-XX-X (ej: IN-PA-P-13-0)
        """
        # Patrón estándar
        standard_pattern = r'\b([A-Z]{2})-([A-Z]{2})-([A-Z])-([0-9]{2})-([0-9])\b'
        
        match = re.search(standard_pattern, text)
        if match:
            code = match.group(0)
            return MNPCode(
                raw_code=code,
                institution=match.group(1),
                area=match.group(2),
                sub_area=match.group(3),
                doc_type=match.group(4),
                number=match.group(5),
                version="",
                is_valid=True
            )
        
        # Patrón extendido institucional
        extended_pattern = r'\b(IPSFA|BDV|FANB|BANFANB)-([0-9]+)-([0-9]{4})\b'
        match = re.search(extended_pattern, text)
        if match:
            code = match.group(0)
            return MNPCode(
                raw_code=code,
                institution=match.group(1),
                area="",
                sub_area="",
                doc_type="",
                number=match.group(2),
                version=match.group(3),
                is_valid=True
            )
        
        return None
    
    def _determine_document_type(self, text: str, level: int) -> str:
        """Determina el tipo específico de documento dentro del nivel"""
        text_upper = text.upper()
        
        if level == 1:
            if 'TRATADO' in text_upper or 'CONVENCIÓN' in text_upper:
                return 'TRATADO_DDHH'
            return 'CONSTITUCION'
        
        elif level == 2:
            if 'DECRETO CON RANGO' in text_upper or 'DECRETO LEY' in text_upper:
                return 'DECRETO_LEY'
            return 'LEY_ORGANICA'
        
        elif level == 3:
            if 'RESOLUCION LEGISLATIVA' in text_upper:
                return 'RESOLUCION_LEGISLATIVA'
            return 'LEY_ORDINARIA'
        
        elif level == 4:
            if 'CIRCULAR' in text_upper:
                return 'CIRCULAR'
            elif 'PROVIDENCIA' in text_upper:
                return 'PROVIDENCIA'
            elif 'ORDENANZA' in text_upper:
                return 'ORDENANZA'
            return 'REGLAMENTO'
        
        elif level == 5:
            if 'INSTRUCTIVO' in text_upper:
                return 'INSTRUCTIVO'
            elif 'GUIA' in text_upper:
                return 'GUIA'
            elif 'PROTOCOLO' in text_upper:
                return 'PROTOCOLO'
            elif 'LINEAMIENTO' in text_upper:
                return 'LINEAMIENTO'
            return 'MANUAL'
        
        elif level == 6:
            if 'SENTENCIA' in text_upper:
                return 'SENTENCIA'
            elif 'CONTRATO' in text_upper:
                return 'CONTRATO'
            elif 'ACTA' in text_upper:
                return 'ACTA'
            return 'ACTO_ADMINISTRATIVO'
        
        return 'DESCONOCIDO'
    
    def _extract_metadata(self, text: str, level: int, mnp_code: Optional[MNPCode]) -> Dict[str, Any]:
        """Extrae metadatos específicos según el nivel"""
        metadata = {
            'nivel_kelsen': level,
            'nivel_nombre': KelsenLevel(level).name_es,
        }
        
        # Extraer número de norma
        if level in [2, 3]:
            match = re.search(r'(?:LEY|DECRETO)\s+N[°º]?\s*(\d+(?:\.\d+)?)', text, re.IGNORECASE)
            if match:
                metadata['numero_norma'] = match.group(1)
        
        # Extraer Gaceta Oficial
        gaceta_match = re.search(r'GACETA\s+OFICIAL\s+N[°º]?\s*(\d+)', text, re.IGNORECASE)
        if gaceta_match:
            metadata['gaceta_numero'] = gaceta_match.group(1)
        
        # Extraer fecha
        fecha_match = re.search(r'(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})', text, re.IGNORECASE)
        if fecha_match:
            metadata['fecha_texto'] = f"{fecha_match.group(1)} de {fecha_match.group(2)} de {fecha_match.group(3)}"
        
        # Detectar institución
        for inst_id, inst_data in self.institutions.items():
            if inst_id in text.upper():
                metadata['institucion'] = inst_id
                metadata['institucion_nombre'] = inst_data.get('name', inst_id)
                break
        
        # Agregar código MNP si existe
        if mnp_code:
            metadata['mnp_code'] = mnp_code.raw_code
            metadata['mnp_institucion'] = mnp_code.institution
            metadata['mnp_area'] = mnp_code.area
        
        return metadata
    
    def get_level_info(self, level: KelsenLevel) -> Dict[str, Any]:
        """Obtiene información detallada de un nivel"""
        level_key = f'level_{level.value}'
        return self.config.get('kelsen_hierarchy', {}).get(level_key, {})
    
    def validate_document(self, text: str, expected_level: Optional[KelsenLevel] = None) -> bool:
        """
        Valida si un documento cumple con la estructura de un nivel específico.
        
        Args:
            text: Contenido del documento
            expected_level: Nivel esperado (opcional)
            
        Returns:
            True si el documento es válido para el nivel
        """
        result = self.classify(text)
        
        if expected_level:
            return result.level == expected_level and result.confidence >= 0.6
        
        return result.confidence >= 0.6


# Funciones de utilidad

def quick_classify(text: str) -> str:
    """
    Función rápida para clasificar un texto sin inicializar la clase.
    
    Args:
        text: Texto del documento
        
    Returns:
        String con el nivel detectado
    """
    classifier = KelsenClassifier()
    result = classifier.classify(text)
    return f"Nivel {result.level.value}: {result.level_name} ({result.confidence:.1%})"


if __name__ == "__main__":
    # Prueba básica
    import sys
    
    if len(sys.argv) > 1:
        with open(sys.argv[1], 'r', encoding='utf-8') as f:
            text = f.read()
        
        classifier = KelsenClassifier()
        result = classifier.classify(text)
        
        print(f"\n{'='*60}")
        print(f"RESULTADO DE CLASIFICACIÓN")
        print(f"{'='*60}")
        print(f"Nivel: {result.level.value} - {result.level_name}")
        print(f"Tipo: {result.document_type}")
        print(f"Confianza: {result.confidence:.2%}")
        print(f"\nPatrones detectados:")
        for pattern in result.matched_patterns[:5]:
            print(f"  • {pattern}")
        print(f"\nMetadatos:")
        for key, value in result.metadata_extracted.items():
            print(f"  {key}: {value}")
    else:
        print("Uso: python kelsen_classifier.py <archivo.txt>")
