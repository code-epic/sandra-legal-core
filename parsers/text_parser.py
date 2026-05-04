"""
Text Parser - Parser para archivos de texto plano (TXT, MD)
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from typing import Dict, List, Any, Optional
from pathlib import Path
import time
import re

from .base_parser import BaseParser, ParseResult
from .chunk_metadata import ChunkMetadataExtractor
from core.kelsen_classifier import KelsenClassifier


class TextParser(BaseParser):
    """
    Parser para archivos de texto plano (TXT, MD).
    
    Soporta:
    - Archivos .txt (texto plano)
    - Archivos .md (Markdown)
    - Detección de codificación automática
    """
    
    SUPPORTED_EXTENSIONS = ['.txt', '.md', '.markdown']
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self.classifier = KelsenClassifier()
        self.default_encoding = config.get('encoding', 'utf-8') if config else 'utf-8'
    
    def parse(self, file_path: str, **kwargs) -> ParseResult:
        """
        Parsea un archivo de texto.
        
        Args:
            file_path: Ruta al archivo
            **kwargs:
                - encoding: Codificación específica
                - detect_markdown: Detectar estructura Markdown
                
        Returns:
            ParseResult con texto y metadatos
        """
        start_time = time.time()
        
        try:
            file_info = self.get_file_info(file_path)
            
            # Determinar codificación
            encoding = kwargs.get('encoding', self.default_encoding)
            
            # Intentar leer con codificación especificada
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    text = f.read()
            except UnicodeDecodeError:
                # Intentar con codificación alternativa
                with open(file_path, 'r', encoding='latin-1') as f:
                    text = f.read()
            
            # Detectar estructura Markdown
            is_markdown = file_path.endswith(('.md', '.markdown'))
            md_structure = None
            
            if is_markdown or kwargs.get('detect_markdown', False):
                md_structure = self._extract_markdown_structure(text)
            
            # Clasificar documento
            classification = self.classifier.classify(text)
            
            # Extraer chunks y enriquecer con metadata
            raw_chunks = self.chunk_text(text)
            structured_chunks = ChunkMetadataExtractor.enrich_chunks(
                text=text,
                chunks=raw_chunks,
                document_type=classification.document_type,
                kelsen_level=classification.level.value,
            )
            
            # Agregar source_file a cada chunk
            source_filename = file_info['filename']
            for chunk in structured_chunks:
                chunk['chunk_id'] = f"{Path(file_path).stem}_{chunk['chunk_id']}"
                chunk['metadata']['source_file'] = source_filename
            
            # Preparar metadatos
            metadata = {
                **file_info,
                'encoding': encoding,
                'is_markdown': is_markdown,
                'markdown_structure': md_structure,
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
                text=text,
                metadata=metadata,
                chunks=structured_chunks,
                file_type='TXT' if not is_markdown else 'MARKDOWN',
                file_path=file_path,
                parse_success=True,
                parse_duration_ms=duration
            )
            
        except Exception as e:
            return ParseResult(
                text="",
                metadata={'error': str(e)},
                file_type='TXT',
                file_path=file_path,
                parse_success=False,
                error_message=str(e),
                parse_duration_ms=(time.time() - start_time) * 1000
            )
    
    def _extract_markdown_structure(self, text: str) -> Dict[str, Any]:
        """
        Extrae estructura de documento Markdown.
        
        Args:
            text: Texto Markdown
            
        Returns:
            Diccionario con estructura detectada
        """
        structure = {
            'headers': [],
            'links_count': 0,
            'lists_count': 0,
            'code_blocks_count': 0,
        }
        
        # Detectar encabezados (# ## ###)
        headers = re.findall(r'^(#{1,6})\s+(.+)$', text, re.MULTILINE)
        structure['headers'] = [
            {'level': len(h[0]), 'text': h[1].strip()}
            for h in headers
        ]
        
        # Contar enlaces
        structure['links_count'] = len(re.findall(r'\[([^\]]+)\]\(([^)]+)\)', text))
        
        # Contar listas
        structure['lists_count'] = len(re.findall(r'^[\s]*[-*+]\s', text, re.MULTILINE))
        
        # Contar bloques de código
        structure['code_blocks_count'] = len(re.findall(r'```', text)) // 2
        
        return structure
