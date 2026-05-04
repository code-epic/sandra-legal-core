"""
Parser Factory - Fábrica de parsers
Selecciona el parser apropiado según el tipo de archivo
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from typing import Dict, Type, Optional
from pathlib import Path

from .base_parser import BaseParser, ParseResult
from .pdf_parser import PDFParser
from .docx_parser import DOCXParser
from .text_parser import TextParser
from .csv_parser import CSVParser
from .image_parser import ImageParser


class ParserFactory:
    """
    Fábrica de parsers.
    
    Selecciona y crea el parser adecuado según la extensión del archivo.
    """
    
    # Mapeo de extensiones a clases de parser
    _parsers: Dict[str, Type[BaseParser]] = {
        '.pdf': PDFParser,
        '.docx': DOCXParser,
        '.txt': TextParser,
        '.md': TextParser,
        '.markdown': TextParser,
        '.csv': CSVParser,
        '.jpg': ImageParser,
        '.jpeg': ImageParser,
        '.png': ImageParser,
        '.tiff': ImageParser,
        '.tif': ImageParser,
        '.bmp': ImageParser,
        '.gif': ImageParser,
    }
    
    @classmethod
    def get_parser(cls, file_path: str, config: Optional[Dict] = None) -> BaseParser:
        """
        Obtiene el parser apropiado para un archivo.
        
        Args:
            file_path: Ruta al archivo
            config: Configuración opcional para el parser
            
        Returns:
            Instancia del parser apropiado
            
        Raises:
            ValueError: Si el tipo de archivo no está soportado
        """
        extension = Path(file_path).suffix.lower()
        
        if extension not in cls._parsers:
            raise ValueError(
                f"Tipo de archivo no soportado: {extension}\n"
                f"Extensiones soportadas: {', '.join(cls._parsers.keys())}"
            )
        
        parser_class = cls._parsers[extension]
        return parser_class(config)
    
    @classmethod
    def can_parse(cls, file_path: str) -> bool:
        """
        Verifica si existe un parser para el archivo.
        
        Args:
            file_path: Ruta al archivo
            
        Returns:
            True si existe parser para el archivo
        """
        extension = Path(file_path).suffix.lower()
        return extension in cls._parsers
    
    @classmethod
    def get_supported_extensions(cls) -> list:
        """
        Retorna lista de extensiones soportadas.
        
        Returns:
            Lista de extensiones
        """
        return list(cls._parsers.keys())
    
    @classmethod
    def parse_file(cls, file_path: str, config: Optional[Dict] = None, **kwargs) -> ParseResult:
        """
        Parsea un archivo usando el parser apropiado.
        
        Este es un método de conveniencia que selecciona el parser
        y parsea el archivo en un solo paso.
        
        Args:
            file_path: Ruta al archivo
            config: Configuración del parser
            **kwargs: Argumentos adicionales para el parser
            
        Returns:
            ParseResult con el resultado del parsing
        """
        try:
            parser = cls.get_parser(file_path, config)
            return parser.parse(file_path, **kwargs)
        except Exception as e:
            return ParseResult(
                text="",
                metadata={'error': str(e)},
                file_type=Path(file_path).suffix.upper(),
                file_path=file_path,
                parse_success=False,
                error_message=str(e)
            )
    
    @classmethod
    def register_parser(cls, extension: str, parser_class: Type[BaseParser]):
        """
        Registra un nuevo parser para una extensión.
        
        Args:
            extension: Extensión de archivo (ej: '.pdf')
            parser_class: Clase del parser
        """
        extension = extension.lower()
        if not extension.startswith('.'):
            extension = '.' + extension
        
        cls._parsers[extension] = parser_class


# Función de conveniencia para uso directo
def parse_document(file_path: str, config: Optional[Dict] = None, **kwargs) -> ParseResult:
    """
    Parsea un documento automáticamente según su extensión.
    
    Args:
        file_path: Ruta al documento
        config: Configuración del parser
        **kwargs: Argumentos adicionales
        
    Returns:
        ParseResult con el resultado
        
    Example:
        >>> result = parse_document('documento.pdf')
        >>> print(result.text[:100])
        >>> print(result.metadata['classification'])
    """
    return ParserFactory.parse_file(file_path, config, **kwargs)
