"""
model.legal - Sistema de Gestión Documental Legal Jerárquica
Basado en la Pirámide de Kelsen
"""

__version__ = "0.2.0"
__author__ = "Code Epic Technologies"

from core.kelsen_classifier import KelsenClassifier
from core.metadata_schema import DocumentMetadata

__all__ = [
    'KelsenClassifier',
    'DocumentMetadata',
]
