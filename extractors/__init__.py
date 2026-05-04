"""
Extractors module - Extractores de metadatos por tipo de documento
"""

from .base_extractor import BaseExtractor, ExtractionResult
from .ley_extractor import LeyExtractor
from .decreto_extractor import DecretoExtractor
from .circular_extractor import CircularExtractor
from .manual_extractor import ManualExtractor
from .gaceta_extractor import GacetaExtractor
from .sentencia_extractor import SentenciaExtractor

__all__ = [
    'BaseExtractor',
    'ExtractionResult',
    'LeyExtractor',
    'DecretoExtractor',
    'CircularExtractor',
    'ManualExtractor',
    'GacetaExtractor',
    'SentenciaExtractor',
]
