"""
PDF Parser - Parser para archivos PDF con soporte OCR y parsing estructurado
"""

from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")

import fitz  # PyMuPDF
import pytesseract
from PIL import Image
import io
import re
from typing import Dict, List, Any, Optional
from pathlib import Path
import time
import sys

# Agregar ruta del proyecto para poder importar parser_debug
sys.path.insert(0, str(Path(__file__).parent.parent))

from .base_parser import BaseParser, ParseResult
from .chunk_metadata import ChunkMetadataExtractor
from core.kelsen_classifier import KelsenClassifier


class PDFParser(BaseParser):
    """
    Parser para archivos PDF.

    Soporta:
    - PDFs nativos (texto extraíble)
    - PDFs escaneados (OCR con Tesseract)
    - Extracción de imágenes embebidas
    - Parsing estructurado (artículos, capítulos, títulos)
    """

    SUPPORTED_EXTENSIONS = [".pdf"]

    def __init__(self, config: Optional[Dict] = None):
        super().__init__(config)
        self.ocr_enabled = config.get("ocr_enabled", True) if config else True
        self.ocr_language = config.get("ocr_language", "spa") if config else "spa"
        self.min_text_length = config.get("min_text_length", 200) if config else 200
        self.structured_parse = config.get("structured_parse", True) if config else True
        self.classifier = KelsenClassifier()

    def parse(self, file_path: str, **kwargs) -> ParseResult:
        """
        Parsea un archivo PDF.

        Args:
            file_path: Ruta al PDF
            **kwargs:
                - use_ocr: Forzar uso de OCR
                - page_range: Rango de páginas (start, end)

        Returns:
            ParseResult con texto y metadatos
        """
        start_time = time.time()

        try:
            file_info = self.get_file_info(file_path)

            # Abrir PDF
            doc = fitz.open(file_path)

            # Determinar rango de páginas
            page_range = kwargs.get("page_range", (0, len(doc)))
            start_page, end_page = page_range
            end_page = min(end_page, len(doc))

            all_text = []
            ocr_applied = False

            for page_num in range(start_page, end_page):
                page = doc[page_num]

                # Intentar extraer texto nativo
                text = page.get_text()

                # Si hay poco texto, usar OCR
                if len(text.strip()) < self.min_text_length and self.ocr_enabled:
                    text = self._extract_text_with_ocr(page)
                    ocr_applied = True

                all_text.append(f"\n--- Página {page_num + 1} ---\n{text}")

            full_text = "\n".join(all_text)
            # Limpiar marcadores de página para no interferir con regex
            full_text = re.sub(r'\n--- Página \d+ ---\n', '\n', full_text)
            total_pages = len(doc)
            doc.close()

            # Clasificar documento
            classification = self.classifier.classify(full_text)

            # Intentar parsing estructurado (preserva jerarquía Títulos → Capítulos → Artículos)
            structured_chunks = []
            if self.structured_parse:
                structured_chunks = self._try_structured_parse(file_path)

            if structured_chunks:
                # Usar chunks estructurados con metadata jerárquica
                source_filename = file_info["filename"]
                for chunk in structured_chunks:
                    chunk["chunk_id"] = f"{Path(file_path).stem}_{chunk['chunk_id']}"
                    chunk["metadata"]["source_file"] = source_filename
                    chunk["metadata"]["kelsen_level"] = classification.level.value
                    chunk["metadata"]["document_type"] = classification.document_type
                # Agregar campos organizacionales extendidos al primer chunk
                if structured_chunks:
                    first_chunk = structured_chunks[0]
                    if "mnp_tipo" not in first_chunk["metadata"]:
                        mnp_tipo = ChunkMetadataExtractor._detect_mnp_type(full_text)
                        if mnp_tipo:
                            first_chunk["metadata"]["mnp_tipo"] = mnp_tipo
                    if "org_keywords" not in first_chunk["metadata"]:
                        org_keywords = ChunkMetadataExtractor._extract_org_keywords(full_text)
                        if org_keywords:
                            first_chunk["metadata"]["org_keywords"] = "; ".join(org_keywords)
                    first_chunk["metadata"]["documento_nombre"] = file_info["filename"]
                    first_chunk["metadata"]["documento_ruta"] = str(Path(file_path).resolve())
            else:
                # Fallback: chunking naive con extracción de metadata
                # Para DECRETO_LEY usar chunking por artículos
                if classification.document_type == 'DECRETO_LEY':
                    raw_chunks = self.chunk_by_articles(full_text)
                else:
                    raw_chunks = self.chunk_text(full_text)
                structured_chunks = ChunkMetadataExtractor.enrich_chunks(
                    text=full_text,
                    chunks=raw_chunks,
                    document_type=classification.document_type,
                    kelsen_level=classification.level.value,
                    file_path=file_path,
                )
                source_filename = file_info["filename"]
                for chunk in structured_chunks:
                    chunk["chunk_id"] = f"{Path(file_path).stem}_{chunk['chunk_id']}"
                    chunk["metadata"]["source_file"] = source_filename

            # Preparar metadatos del documento
            metadata = {
                **file_info,
                "total_pages": total_pages,
                "pages_processed": end_page - start_page,
                "ocr_applied": ocr_applied,
                "structured_parsing": len(structured_chunks) > 0
                and "article_title" in structured_chunks[0].get("metadata", {}),
                "classification": {
                    "level": classification.level.value,
                    "level_name": classification.level_name,
                    "document_type": classification.document_type,
                    "confidence": classification.confidence,
                },
                **classification.metadata_extracted,
            }

            duration = (time.time() - start_time) * 1000

            return ParseResult(
                text=full_text,
                metadata=metadata,
                chunks=structured_chunks,
                file_type="PDF",
                file_path=file_path,
                parse_success=True,
                parse_duration_ms=duration,
            )

        except Exception as e:
            return ParseResult(
                text="",
                metadata={"error": str(e)},
                file_type="PDF",
                file_path=file_path,
                parse_success=False,
                error_message=str(e),
                parse_duration_ms=(time.time() - start_time) * 1000,
            )

    def _try_structured_parse(self, file_path: str) -> List[Dict]:
        """
        Intenta parsear el PDF usando el parser estructurado (ParserDebug).
        Retorna lista de chunks con metadata jerárquica o lista vacía si falla.
        """
        try:
            from parser_debug import ParserDebug

            prs = ParserDebug(file_path, verbose=False)
            prs.parse()
            chunks = prs.export_as_dicts()

            if chunks and len(chunks) > 1:
                # Renombrar chunk_id para evitar colisiones
                result = []
                for i, chunk in enumerate(chunks):
                    result.append(
                        {
                            "chunk_id": f"chunk_{i}",
                            "text": chunk["text"],
                            "chunk_number": i,
                            "metadata": {
                                "article_title": chunk["metadata"].get("article_title", ""),
                                "section_title": chunk["metadata"].get("section_title", ""),
                                "category_title": chunk["metadata"].get("category_title", ""),
                                "page_number": chunk["metadata"].get("page_number", 0),
                                "document_type": chunk["metadata"].get(
                                    "document_type", "Normativa"
                                ),
                                "is_preamble": chunk["metadata"].get("is_preamble", False),
                            },
                        }
                    )
                return result
        except Exception:
            pass

        return []

    def _extract_text_with_ocr(self, page: fitz.Page) -> str:
        """
        Extrae texto de una página usando OCR.

        Args:
            page: Página de PyMuPDF

        Returns:
            Texto extraído por OCR
        """
        try:
            # Renderizar página a imagen (2x para mejor calidad OCR)
            mat = fitz.Matrix(2, 2)
            pix = page.get_pixmap(matrix=mat)

            # Convertir a PIL Image
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data))

            # Aplicar OCR
            text = pytesseract.image_to_string(img, lang=self.ocr_language)

            return text

        except Exception as e:
            return f"[Error en OCR: {str(e)}]"

    def extract_images(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Extrae imágenes del PDF.

        Args:
            file_path: Ruta al PDF

        Returns:
            Lista de imágenes extraídas
        """
        images = []

        try:
            doc = fitz.open(file_path)

            for page_num in range(len(doc)):
                page = doc[page_num]
                img_list = page.get_images()

                for img_index, img in enumerate(img_list, start=1):
                    xref = img[0]
                    base_image = doc.extract_image(xref)

                    images.append(
                        {
                            "page": page_num + 1,
                            "index": img_index,
                            "extension": base_image["ext"],
                            "size_bytes": len(base_image["image"]),
                        }
                    )

            doc.close()

        except Exception as e:
            print(f"Error extrayendo imágenes: {e}")

        return images
