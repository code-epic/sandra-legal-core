"""
DOCX Parser - Parser para archivos Microsoft Word
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from typing import Dict, List, Any, Optional
from pathlib import Path
import time

try:
    from docx import Document
    from docx.shared import Inches
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

from .base_parser import BaseParser, ParseResult
from .chunk_metadata import ChunkMetadataExtractor
from core.kelsen_classifier import KelsenClassifier


class DOCXParser(BaseParser):
    """
    Parser para archivos DOCX (Microsoft Word).
    
    Extrae:
    - Texto completo preservando estructura
    - Metadatos del documento (autor, título, etc.)
    - Información de estilos (encabezados)
    """
    
    SUPPORTED_EXTENSIONS = ['.docx']
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self.classifier = KelsenClassifier()
        
        if not DOCX_AVAILABLE:
            raise ImportError(
                "python-docx no está instalado. "
                "Instálalo con: pip install python-docx"
            )
    
    def parse(self, file_path: str, **kwargs) -> ParseResult:
        """
        Parsea un archivo DOCX.
        
        Args:
            file_path: Ruta al archivo DOCX
            **kwargs:
                - include_headers: Incluir texto de encabezados/pies
                - extract_tables: Extraer contenido de tablas
                
        Returns:
            ParseResult con texto y metadatos
        """
        start_time = time.time()
        
        try:
            file_info = self.get_file_info(file_path)
            
            # Abrir documento
            doc = Document(file_path)
            
            # Extraer texto
            text_parts = []
            
            # Extraer de párrafos
            for para in doc.paragraphs:
                if para.text.strip():
                    # Incluir información de estilo si es encabezado
                    if para.style.name.startswith('Heading'):
                        level = para.style.name.replace('Heading ', '')
                        text_parts.append(f"\n[ENCABEZADO {level}]\n{para.text}")
                    else:
                        text_parts.append(para.text)
            
            # Extraer de tablas si se solicita
            if kwargs.get('extract_tables', True):
                for i, table in enumerate(doc.tables, 1):
                    text_parts.append(f"\n[TABLA {i}]\n")
                    for row in table.rows:
                        row_text = ' | '.join([cell.text.strip() for cell in row.cells])
                        text_parts.append(row_text)
            
            full_text = '\n'.join(text_parts)
            
            # Extraer metadatos del documento
            doc_metadata = {
                'author': doc.core_properties.author,
                'title': doc.core_properties.title,
                'subject': doc.core_properties.subject,
                'created': str(doc.core_properties.created) if doc.core_properties.created else None,
                'modified': str(doc.core_properties.modified) if doc.core_properties.modified else None,
                'paragraphs_count': len(doc.paragraphs),
                'tables_count': len(doc.tables),
            }
            
            # Clasificar documento
            classification = self.classifier.classify(full_text)
            
            # Extraer chunks y enriquecer con metadata
            raw_chunks = self.chunk_text(full_text)
            structured_chunks = ChunkMetadataExtractor.enrich_chunks(
                text=full_text,
                chunks=raw_chunks,
                document_type=classification.document_type,
                kelsen_level=classification.level.value,
            )
            
            # Agregar source_file a cada chunk
            source_filename = file_info['filename']
            for chunk in structured_chunks:
                chunk['chunk_id'] = f"{Path(file_path).stem}_{chunk['chunk_id']}"
                chunk['metadata']['source_file'] = source_filename
            
            # Preparar metadatos del documento
            metadata = {
                **file_info,
                'docx_metadata': doc_metadata,
                'classification': {
                    'level': classification.level.value,
                    'level_name': classification.level_name,
                    'document_type': classification.document_type,
                    'confidence': classification.confidence,
                },
                **classification.metadata_extracted,
            }
            
            duration = (time.time() - start_time) * 1000
            
            return ParseResult(
                text=full_text,
                metadata=metadata,
                chunks=structured_chunks,
                file_type='DOCX',
                file_path=file_path,
                parse_success=True,
                parse_duration_ms=duration
            )
            
        except Exception as e:
            return ParseResult(
                text="",
                metadata={'error': str(e)},
                file_type='DOCX',
                file_path=file_path,
                parse_success=False,
                error_message=str(e),
                parse_duration_ms=(time.time() - start_time) * 1000
            )
