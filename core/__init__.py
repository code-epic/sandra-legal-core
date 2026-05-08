"""
Core module for Model.Legal
Sistema de clasificación jerárquica basado en Pirámide de Kelsen
"""

from .kelsen_classifier import KelsenClassifier, ClassificationResult
from .metadata_schema import MetadataSchema, DocumentMetadata
from .utils import generate_vector, calculate_md5, chunk_text

__all__ = [
    "KelsenClassifier",
    "ClassificationResult",
    "MetadataSchema",
    "DocumentMetadata",
    "generate_vector",
    "calculate_md5",
    "chunk_text",
]
