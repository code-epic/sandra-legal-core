"""
Base Parser - Clase base para todos los parsers
"""

from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from pathlib import Path
from datetime import datetime
import re


@dataclass
class ParseResult:
    """Resultado del parsing de un documento"""

    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    chunks: List[Dict[str, Any]] = field(default_factory=list)
    file_type: str = ""
    file_path: str = ""
    parse_success: bool = True
    error_message: str = ""
    parse_duration_ms: float = 0.0


class BaseParser(ABC):
    """
    Clase base abstracta para todos los parsers.

    Define la interfaz común que todos los parsers deben implementar.
    """

    SUPPORTED_EXTENSIONS = []

    def __init__(self, config: Optional[Dict] = None):
        """
        Inicializa el parser.

        Args:
            config: Configuración opcional del parser
        """
        self.config = config or {}
        self.parser_name = self.__class__.__name__

    @abstractmethod
    def parse(self, file_path: str, **kwargs) -> ParseResult:
        """
        Parsea un archivo y extrae texto y metadatos.

        Args:
            file_path: Ruta al archivo a parsear
            **kwargs: Argumentos adicionales específicos del parser

        Returns:
            ParseResult con texto, metadatos y chunks
        """
        pass

    def can_parse(self, file_path: str) -> bool:
        """
        Verifica si el parser puede procesar el archivo.

        Args:
            file_path: Ruta al archivo

        Returns:
            True si puede parsear el archivo
        """
        path = Path(file_path)
        return path.suffix.lower() in self.SUPPORTED_EXTENSIONS

    def get_file_info(self, file_path: str) -> Dict[str, Any]:
        """
        Obtiene información básica del archivo.

        Args:
            file_path: Ruta al archivo

        Returns:
            Diccionario con información del archivo
        """
        path = Path(file_path)
        stat = path.stat()

        return {
            "filename": path.name,
            "extension": path.suffix.lower(),
            "size_bytes": stat.st_size,
            "size_human": self._human_readable_size(stat.st_size),
            "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "absolute_path": str(path.absolute()),
        }

    def _human_readable_size(self, size_bytes: int) -> str:
        """Convierte bytes a formato legible"""
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} TB"

    def chunk_text(self, text: str, max_chars: int = 1000, overlap: int = 100) -> List[str]:
        """
        Divide texto en chunks superpuestos.
        
        Args:
            text: Texto a dividir
            max_chars: Tamaño máximo de cada chunk
            overlap: Caracteres de superposición
        
        Returns:
            Lista de chunks
        """
        if not text:
            return []
        
        chunks = []
        start = 0
        text_len = len(text)
        
        while start < text_len:
            end = min(start + max_chars, text_len)
            
            # Intentar cortar al final de una oración
            if end < text_len:
                # Buscar fin de oración en los últimos 100 caracteres
                search_start = max(end - 100, start)
                sentence_end = text.rfind(".", search_start, end)
                if sentence_end != -1:
                    end = sentence_end + 1
            
            chunks.append(text[start:end].strip())
            
            if end >= text_len:
                break
            
            start = end - overlap
        
        return chunks

    def chunk_by_articles(self, text: str) -> List[str]:
        """
        Divide texto en chunks por artículos (Art. X hasta antes de Art. X+1).
        Usa regex PARA detectar inicio de artículos (solo al inicio de línea).
        
        Args:
            text: Texto completo del documento
            
        Returns:
            Lista de chunks, cada uno conteniendo un artículo completo
        """
        if not text:
            return []
        
        # Patrón ESTRICTO para detectar inicio de artículo
        # SOLO reconoce: "Artículo Xº" o "Art. X" al INICIO de línea
        # NO confunde con numerales internos (1., 2., a., b.)
        article_pattern = re.compile(
            r'^[ \t]*(?:Art[ií]culo|Art\.?)\s+(\d+[°º]?)\s*[.,]',
            re.IGNORECASE | re.MULTILINE
        )
        
        # Encontrar todas las posiciones de inicio de artículos
        matches = list(article_pattern.finditer(text))
        
        if not matches:
            # Si no hay artículos, usar chunking normal
            return self.chunk_text(text)
        
        chunks = []
        num_matches = len(matches)
        
        for i, match in enumerate(matches):
            start_pos = match.start()
            
            # El chunk termina donde empieza el siguiente artículo
            if i < num_matches - 1:
                end_pos = matches[i + 1].start()
            else:
                # Último artículo: hasta el final del texto
                end_pos = len(text)
            
            article_text = text[start_pos:end_pos].strip()
            if article_text:
                chunks.append(article_text)
        
        return chunks

    def extract_basic_metadata(self, text: str) -> Dict[str, Any]:
        """
        Extrae metadatos básicos del texto.

        Args:
            text: Texto del documento

        Returns:
            Diccionario con metadatos básicos
        """
        lines = text.split("\n")
        words = text.split()

        return {
            "total_chars": len(text),
            "total_lines": len(lines),
            "total_words": len(words),
            "avg_words_per_line": len(words) / len(lines) if lines else 0,
            "first_100_chars": text[:100].replace("\n", " "),
        }
