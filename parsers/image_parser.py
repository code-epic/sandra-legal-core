"""
Image Parser - Parser para imágenes con OCR
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

from typing import Dict, List, Any, Optional
from pathlib import Path
import time

try:
    from PIL import Image
    import pytesseract
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from .base_parser import BaseParser, ParseResult
from core.kelsen_classifier import KelsenClassifier


class ImageParser(BaseParser):
    """
    Parser para archivos de imagen (JPG, PNG, TIFF).
    
    Utiliza OCR (Tesseract) para extraer texto de imágenes escaneadas.
    """
    
    SUPPORTED_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.tiff', '.tif', '.bmp', '.gif']
    
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self.classifier = KelsenClassifier()
        self.ocr_language = config.get('ocr_language', 'spa') if config else 'spa'
        self.preprocess = config.get('preprocess', True) if config else True
        
        if not PIL_AVAILABLE:
            raise ImportError(
                "PIL/Pillow no está instalado. "
                "Instálalo con: pip install Pillow"
            )
    
    def parse(self, file_path: str, **kwargs) -> ParseResult:
        """
        Parsea una imagen usando OCR.
        
        Args:
            file_path: Ruta a la imagen
            **kwargs:
                - ocr_language: Idioma para OCR
                - preprocess: Aplicar preprocesamiento de imagen
                
        Returns:
            ParseResult con texto extraído
        """
        start_time = time.time()
        
        try:
            file_info = self.get_file_info(file_path)
            
            # Abrir imagen
            image = Image.open(file_path)
            
            # Obtener información de la imagen
            img_info = {
                'format': image.format,
                'mode': image.mode,
                'size': image.size,
                'width': image.width,
                'height': image.height,
            }
            
            # Preprocesar si está habilitado
            if kwargs.get('preprocess', self.preprocess):
                image = self._preprocess_image(image)
            
            # Aplicar OCR
            language = kwargs.get('ocr_language', self.ocr_language)
            text = pytesseract.image_to_string(image, lang=language)
            
            # Obtener datos de confianza del OCR
            ocr_data = pytesseract.image_to_data(image, lang=language, output_type=pytesseract.Output.DICT)
            confidence_scores = [int(conf) for conf in ocr_data['conf'] if int(conf) > 0]
            avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0
            
            # Clasificar documento
            classification = self.classifier.classify(text)
            
            # Extraer chunks
            chunks = self.chunk_text(text)
            
            # Preparar metadatos
            metadata = {
                **file_info,
                'image_info': img_info,
                'ocr_metadata': {
                    'language': language,
                    'average_confidence': avg_confidence,
                    'words_detected': len([w for w in ocr_data['text'] if w.strip()]),
                    'preprocessed': kwargs.get('preprocess', self.preprocess),
                },
                'classification': {
                    'level': classification.level.value,
                    'level_name': classification.level_name,
                    'document_type': classification.document_type,
                    'confidence': classification.confidence,
                },
                **classification.metadata_extracted,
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
                        'ocr_confidence': avg_confidence,
                    }
                })
            
            duration = (time.time() - start_time) * 1000
            
            return ParseResult(
                text=text,
                metadata=metadata,
                chunks=structured_chunks,
                file_type='IMAGE',
                file_path=file_path,
                parse_success=True,
                parse_duration_ms=duration
            )
            
        except Exception as e:
            return ParseResult(
                text="",
                metadata={'error': str(e)},
                file_type='IMAGE',
                file_path=file_path,
                parse_success=False,
                error_message=str(e),
                parse_duration_ms=(time.time() - start_time) * 1000
            )
    
    def _preprocess_image(self, image: Image.Image) -> Image.Image:
        """
        Preprocesa la imagen para mejorar OCR.
        
        Args:
            image: Imagen PIL
            
        Returns:
            Imagen procesada
        """
        # Convertir a escala de grises
        if image.mode != 'L':
            image = image.convert('L')
        
        # Aumentar contraste
        from PIL import ImageEnhance
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(2.0)
        
        # Aumentar nitidez
        enhancer = ImageEnhance.Sharpness(image)
        image = enhancer.enhance(2.0)
        
        return image
