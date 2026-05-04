"""
CSV Parser - Parser para archivos CSV
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from typing import Dict, List, Any, Optional
from pathlib import Path
import time
import csv
import io

from .base_parser import BaseParser, ParseResult
from core.kelsen_classifier import KelsenClassifier


class CSVParser(BaseParser):
    """
    Parser para archivos CSV.
    
    Convierte tablas CSV a texto estructurado para indexación.
    """
    
    SUPPORTED_EXTENSIONS = ['.csv']
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self.classifier = KelsenClassifier()
        self.delimiter = config.get('delimiter', ',') if config else ','
        self.encoding = config.get('encoding', 'utf-8') if config else 'utf-8'
    
    def parse(self, file_path: str, **kwargs) -> ParseResult:
        """
        Parsea un archivo CSV.
        
        Args:
            file_path: Ruta al archivo CSV
            **kwargs:
                - delimiter: Delimitador personalizado
                - include_header: Incluir nombres de columnas
                
        Returns:
            ParseResult con texto tabular
        """
        start_time = time.time()
        
        try:
            file_info = self.get_file_info(file_path)
            
            # Determinar delimitador
            delimiter = kwargs.get('delimiter', self.delimiter)
            encoding = kwargs.get('encoding', self.encoding)
            include_header = kwargs.get('include_header', True)
            
            # Leer CSV
            rows = []
            headers = []
            
            with open(file_path, 'r', encoding=encoding, newline='') as f:
                # Detectar dialecto
                sample = f.read(4096)
                f.seek(0)
                
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=delimiter)
                except:
                    dialect = csv.excel
                    dialect.delimiter = delimiter
                
                reader = csv.reader(f, dialect=dialect)
                
                # Leer encabezados
                try:
                    headers = next(reader)
                except StopIteration:
                    headers = []
                
                # Leer filas
                for row in reader:
                    rows.append(row)
            
            # Convertir a texto
            text_parts = []
            
            if include_header and headers:
                text_parts.append(f"Columnas: {', '.join(headers)}")
                text_parts.append("")
            
            # Convertir filas a texto descriptivo
            for i, row in enumerate(rows, 1):
                if headers and len(row) == len(headers):
                    # Formato clave: valor
                    row_text = f"Registro {i}: " + ", ".join(
                        [f"{headers[j]}: {row[j]}" for j in range(len(headers))]
                    )
                else:
                    row_text = f"Registro {i}: " + ", ".join(row)
                
                text_parts.append(row_text)
            
            full_text = '\n'.join(text_parts)
            
            # Extraer metadatos del CSV
            csv_metadata = {
                'delimiter': delimiter,
                'encoding': encoding,
                'total_rows': len(rows),
                'total_columns': len(headers) if headers else (len(rows[0]) if rows else 0),
                'headers': headers,
                'sample_data': rows[:3] if rows else [],
            }
            
            # Clasificar (CSVs generalmente son datos/normas técnicas)
            classification = self.classifier.classify(full_text)
            
            # Para CSVs, si no se clasifica bien, asignar nivel 4 (Reglamento/Norma técnica)
            if classification.confidence < 0.3:
                classification.level = classification.level.REGLAMENTO
                classification.level_name = "Norma Técnica/Tabla"
                classification.document_type = "TABLA_DATOS"
                classification.confidence = 0.5
            
            # Extraer chunks
            chunks = self.chunk_text(full_text)
            
            # Preparar metadatos
            metadata = {
                **file_info,
                'csv_metadata': csv_metadata,
                'classification': {
                    'level': classification.level.value,
                    'level_name': classification.level_name,
                    'document_type': classification.document_type,
                    'confidence': classification.confidence,
                },
            }
            
            # Crear chunks estructurados
            structured_chunks = []
            for i, chunk_text in enumerate(chunks):
                structured_chunks.append({
                    'chunk_id': f"{Path(file_path).stem}_chunk_{i}",
                    'text': chunk_text,
                    'chunk_number': i,
                    'metadata': {
                        'kelsen_level': classification.level.value,
                        'document_type': classification.document_type,
                        'source_file': file_info['filename'],
                        'record_range': f"{i*10+1}-{min((i+1)*10, len(rows))}",
                    }
                })
            
            duration = (time.time() - start_time) * 1000
            
            return ParseResult(
                text=full_text,
                metadata=metadata,
                chunks=structured_chunks,
                file_type='CSV',
                file_path=file_path,
                parse_success=True,
                parse_duration_ms=duration
            )
            
        except Exception as e:
            return ParseResult(
                text="",
                metadata={'error': str(e)},
                file_type='CSV',
                file_path=file_path,
                parse_success=False,
                error_message=str(e),
                parse_duration_ms=(time.time() - start_time) * 1000
            )
