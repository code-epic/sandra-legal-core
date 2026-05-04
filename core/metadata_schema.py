"""
Metadata Schema - Esquema de metadatos extendido para documentos legales
Define la estructura de metadatos para almacenamiento en ChromaDB
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Any, Optional
from datetime import datetime
from enum import Enum


class DocumentStatus(Enum):
    """Estados de vigencia de un documento"""
    VIGENTE = "vigente"
    DEROGADA = "derogada"
    REFORMADA = "reformada"
    EXPIRADA = "expirada"
    SUSPENDIDA = "suspendida"
    PROYECTO = "proyecto"


class RelationType(Enum):
    """Tipos de relaciones entre documentos"""
    DERoga = "deroga"
    MODIFICA = "modifica"
    REGLAMENTA = "reglamenta"
    CITA = "cita"
    COMPLEMENTA = "complementa"
    INTERPRETA = "interpreta"


@dataclass
class GacetaOficial:
    """Metadatos de publicación en Gaceta Oficial"""
    numero: str
    tipo: str  # Extraordinario, Ordinario
    fecha: str
    año_romano: str
    mes_romano: str


@dataclass
class NormativeMetadata:
    """Metadatos normativos específicos"""
    tipo: str  # LEY, DECRETO, CIRCULAR, etc.
    numero: str
    nombre_corto: str
    fecha_emision: str
    fecha_publicacion: str
    fecha_efectiva: str
    gaceta: Optional[GacetaOficial] = None
    ente_emisor: str = ""


@dataclass
class JerarquiaKelsen:
    """Información de jerarquía Kelsen"""
    nivel: int  # 1-6
    nivel_nombre: str
    path: str  # Ej: "1/2/4"
    parent_document: Optional[str] = None
    child_documents: List[str] = field(default_factory=list)


@dataclass
class EstructuraInterna:
    """Estructura interna del documento"""
    titulos: List[str] = field(default_factory=list)
    capitulos: int = 0
    articulos_total: int = 0
    articulos_range: str = ""  # "1-112"
    disposiciones_transitorias: int = 0
    disposiciones_finales: int = 0
    tiene_preambulo: bool = False


@dataclass
class ParteOrganizacional:
    """
    Metadatos organizacionales de manuales, lineamientos e instructivos.
    
    Estructura típica de documentos administrativos venezolanos:
    - Unidad Administrativa
    - Adscrita a
    - Asunto
    - Objetivo
    - Normas Generales
    - Párrafo
    - Objetivos específicos
    """
    unidad_administrativa: str = ""
    adscrita_a: str = ""
    asunto: str = ""
    objetivo_general: str = ""
    normas_generales: str = ""
    parrafo: str = ""
    objetivos_especificos: List[str] = field(default_factory=list)
    base_legal: str = ""
    alcance: str = ""
    destinatarios: str = ""
    definiciones: List[str] = field(default_factory=list)
    # Campos adicionales para búsqueda organizacional
    org_keywords: List[str] = field(default_factory=list)  # Departamento, Gerencia, etc.
    mnp_tipo: str = ""  # "Manual", "Normas de Procedimiento", "Instructivo"
    documento_nombre: str = ""
    documento_ruta: str = ""


@dataclass
class DocumentMetadata:
    """
    Esquema completo de metadatos para un documento legal.
    
    Esta clase define todos los campos de metadatos que se almacenan
    en ChromaDB para cada documento indexado.
    """
    
    # Identificación básica
    document_id: str
    document_title: str
    document_filename: str
    document_hash_md5: str
    document_type: str
    
    # Jerarquía Kelsen
    kelsen_level: int
    kelsen_level_name: str
    jerarquia: JerarquiaKelsen = field(default_factory=lambda: JerarquiaKelsen(0, "", ""))
    
    # Metadatos normativos
    normativa: NormativeMetadata = field(default_factory=lambda: NormativeMetadata("", "", "", "", ""))
    
    # Estado y versionado
    estado_version: str = DocumentStatus.VIGENTE.value
    version_id: str = "v1.0"
    fecha_indexacion: str = field(default_factory=lambda: datetime.now().isoformat())
    
    # Estructura interna
    estructura: EstructuraInterna = field(default_factory=EstructuraInterna)
    
    # Parte organizacional (manuales, lineamientos, instructivos)
    parte_organizacional: ParteOrganizacional = field(default_factory=ParteOrganizacional)
    
    chunks_count: int = 0
    
    # Institucional
    institucion_aplicable: List[str] = field(default_factory=list)
    ambito_geografico: str = "NACIONAL"
    tags: List[str] = field(default_factory=list)
    materia: str = ""
    submateria: str = ""
    
    # Indexación técnica
    parser_version: str = "2.0.0"
    ocr_applied: bool = False
    classification_confidence: float = 0.0
    
    # Referencias cruzadas
    cita_a: List[str] = field(default_factory=list)
    citada_por: List[str] = field(default_factory=list)
    relacionada_con: List[str] = field(default_factory=list)
    
    # Metadatos específicos MNP
    mnp_code: Optional[str] = None
    mnp_version: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convierte el objeto a diccionario para JSON/ChromaDB"""
        return asdict(self)
    
    def to_chroma_metadata(self) -> Dict[str, Any]:
        """
        Convierte a formato compatible con ChromaDB.
        ChromaDB solo acepta strings, ints, floats y lists de strings.
        """
        return {
            'document_id': self.document_id,
            'document_title': self.document_title,
            'document_filename': self.document_filename,
            'document_type': self.document_type,
            'kelsen_level': self.kelsen_level,
            'kelsen_level_name': self.kelsen_level_name,
            'norma_tipo': self.normativa.tipo,
            'norma_numero': self.normativa.numero,
            'norma_nombre_corto': self.normativa.nombre_corto,
            'fecha_emision': self.normativa.fecha_emision,
            'ente_emisor': self.normativa.ente_emisor,
            'estado_version': self.estado_version,
            'instituciones': ','.join(self.institucion_aplicable),
            'ambito_geografico': self.ambito_geografico,
            'materia': self.materia,
            'tags': ','.join(self.tags[:10]),  # Limitar para ChromaDB
            'chunks_count': self.chunks_count,
            'ocr_applied': self.ocr_applied,
            'classification_confidence': self.classification_confidence,
            'mnp_code': self.mnp_code or '',
            # Parte organizacional
            'unidad_administrativa': self.parte_organizacional.unidad_administrativa,
            'adscrita_a': self.parte_organizacional.adscrita_a,
            'asunto': self.parte_organizacional.asunto,
            'objetivo_general': self.parte_organizacional.objetivo_general,
            'normas_generales': self.parte_organizacional.normas_generales,
            'alcance': self.parte_organizacional.alcance,
            'destinatarios': self.parte_organizacional.destinatarios,
            # Campos organizacionales extendidos
            'org_keywords': ','.join(self.parte_organizacional.org_keywords[:20]),
            'mnp_tipo': self.parte_organizacional.mnp_tipo,
            'documento_nombre': self.parte_organizacional.documento_nombre,
            'documento_ruta': self.parte_organizacional.documento_ruta,
        }
    
    @classmethod
    def from_classification(cls, classification_result: Any, file_path: str, 
                          file_hash: str, chunks_count: int = 0) -> 'DocumentMetadata':
        """
        Crea metadatos desde el resultado de clasificación.
        
        Args:
            classification_result: Resultado de KelsenClassifier
            file_path: Ruta al archivo
            file_hash: Hash MD5 del archivo
            chunks_count: Número de chunks generados
        """
        from pathlib import Path
        
        meta = classification_result.metadata_extracted
        
        # Crear jerarquía
        jerarquia = JerarquiaKelsen(
            nivel=classification_result.level.value,
            nivel_nombre=classification_result.level_name,
            path=str(classification_result.level.value),
        )
        
        # Crear metadatos normativos
        normativa = NormativeMetadata(
            tipo=classification_result.document_type,
            numero=meta.get('numero_norma', ''),
            nombre_corto=meta.get('nombre_corto', ''),
            fecha_emision=meta.get('fecha_texto', ''),
            fecha_publicacion='',
            ente_emisor=meta.get('institucion', ''),
        )
        
        # Detectar instituciones aplicables
        instituciones = []
        if meta.get('institucion'):
            instituciones.append(meta['institucion'])
        if meta.get('mnp_institucion'):
            instituciones.append(meta['mnp_institucion'])
        
        # Generar document_id único
        doc_id = f"{classification_result.document_type}_{meta.get('numero_norma', 'unknown')}_{file_hash[:8]}"
        
        # Construir parte organizacional si existe
        parte_org = ParteOrganizacional(
            unidad_administrativa=meta.get('org_unidad_administrativa', ''),
            adscrita_a=meta.get('org_adscrita_a', ''),
            asunto=meta.get('org_asunto', ''),
            objetivo_general=meta.get('org_objetivo_general', ''),
            normas_generales=meta.get('org_normas_generales', ''),
            parrafo=meta.get('org_parrafo', ''),
            alcance=meta.get('org_alcance', ''),
            destinatarios=meta.get('org_destinatarios', ''),
            base_legal=meta.get('org_base_legal', ''),
        )
        
        return cls(
            document_id=doc_id,
            document_title=meta.get('titulo', Path(file_path).stem),
            document_filename=Path(file_path).name,
            document_hash_md5=file_hash,
            document_type=classification_result.document_type,
            kelsen_level=classification_result.level.value,
            kelsen_level_name=classification_result.level_name,
            jerarquia=jerarquia,
            normativa=normativa,
            institucion_aplicable=list(set(instituciones)),
            chunks_count=chunks_count,
            classification_confidence=classification_result.confidence,
            mnp_code=meta.get('mnp_code'),
            mnp_version=meta.get('mnp_number') if meta.get('mnp_code') else None,
            parte_organizacional=parte_org,
        )
    
    def update_relations(self, relation_type: RelationType, target_doc_id: str):
        """Actualiza relaciones con otros documentos"""
        if relation_type == RelationType.CITA:
            if target_doc_id not in self.cita_a:
                self.cita_a.append(target_doc_id)
        elif relation_type == RelationType.DERoga:
            self.estado_version = DocumentStatus.DEROGADA.value
            if target_doc_id not in self.cita_a:
                self.cita_a.append(f"DEROGADA_POR:{target_doc_id}")
        elif relation_type == RelationType.MODIFICA:
            if target_doc_id not in self.cita_a:
                self.cita_a.append(f"MODIFICADA_POR:{target_doc_id}")


class MetadataSchema:
    """
    Gestor del esquema de metadatos.
    Proporciona validación y utilidades para metadatos.
    """
    
    REQUIRED_FIELDS = [
        'document_id',
        'document_title',
        'document_filename',
        'kelsen_level',
        'document_type',
    ]
    
    @classmethod
    def validate(cls, metadata: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Valida que los metadatos tengan todos los campos requeridos.
        
        Returns:
            Tupla (es_válido, lista_de_errores)
        """
        errors = []
        
        for field in cls.REQUIRED_FIELDS:
            if field not in metadata or not metadata[field]:
                errors.append(f"Campo requerido faltante: {field}")
        
        # Validar nivel Kelsen
        if 'kelsen_level' in metadata:
            level = metadata['kelsen_level']
            if not isinstance(level, int) or level < 1 or level > 6:
                errors.append(f"Nivel Kelsen inválido: {level} (debe ser 1-6)")
        
        return len(errors) == 0, errors
    
    @classmethod
    def create_empty(cls, document_id: str) -> DocumentMetadata:
        """Crea metadatos vacíos mínimos"""
        return DocumentMetadata(
            document_id=document_id,
            document_title="",
            document_filename="",
            document_hash_md5="",
            document_type="DESCONOCIDO",
            kelsen_level=0,
            kelsen_level_name="DESCONOCIDO",
        )


if __name__ == "__main__":
    # Ejemplo de uso
    print("Esquema de Metadatos Model.Legal")
    print("=" * 60)
    
    # Crear metadatos de ejemplo
    meta = DocumentMetadata(
        document_id="LEY_2166_abc123",
        document_title="Ley Orgánica de Seguridad Social FANB",
        document_filename="decreto-2166.pdf",
        document_hash_md5="abc123...",
        document_type="DECRETO_LEY",
        kelsen_level=2,
        kelsen_level_name="Ley Orgánica",
        normativa=NormativeMetadata(
            tipo="DECRETO_LEY",
            numero="2.166",
            nombre_corto="Ley Negro Primero",
            fecha_emision="29 de diciembre de 2015",
            ente_emisor="Presidencia de la República"
        ),
        institucion_aplicable=["FANB", "IPSFA"],
        materia="Seguridad Social",
        tags=["pensiones", "militar", "prestaciones"],
    )
    
    print("\nMetadatos creados:")
    print(f"ID: {meta.document_id}")
    print(f"Título: {meta.document_title}")
    print(f"Nivel Kelsen: {meta.kelsen_level} - {meta.kelsen_level_name}")
    print(f"Tipo: {meta.document_type}")
    print(f"Instituciones: {', '.join(meta.institucion_aplicable)}")
    
    print("\nFormato ChromaDB:")
    chroma_format = meta.to_chroma_metadata()
    for key, value in chroma_format.items():
        print(f"  {key}: {value}")
