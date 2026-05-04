import warnings
warnings.filterwarnings('ignore')
warnings.filterwarnings('ignore', module='huggingface_hub')
warnings.filterwarnings('ignore', message='.*HF Hub.*')

import os
import sys

# Silenciar SentenceTransformer y librerías ANTES de cualquier import
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["SENTENCE_TRANSFORMERS_VERBOSITY"] = "error"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
os.environ["HF_HUB_OFFLINE"] = "1"

_verbose = os.environ.get('MODEL_LEGAL_VERBOSE', '0') == '1'

import logging
logging.basicConfig(level=logging.INFO if _verbose else logging.WARNING, format='%(levelname)s: %(message)s', force=True)
_root = logging.getLogger()
_root.setLevel(logging.INFO if _verbose else logging.WARNING)
_level = logging.INFO if _verbose else logging.WARNING
for _n in ['sentence_transformers', 'chromadb', 'httpcore', 'httpx', 'urllib3', 'torch', 'transformers', 'huggingface_hub', 'PIL']:
    _l = logging.getLogger(_n)
    _l.setLevel(logging.ERROR if not _verbose else _level)
    _l.handlers = []

from typing import Any, List, Tuple, Optional
logger = logging.getLogger(__name__)

try:
    import pytesseract
    from PIL import Image
    PYTESSERACT_AVAILABLE = True
except ImportError:
    PYTESSERACT_AVAILABLE = False
    logger.warning("pytesseract no disponible. OCR deshabilitado.")

try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    logger.warning("sentence_transformers no disponible. Embeddings deshabilitados.")

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning("pymupdf no disponible. Procesamiento de PDFs deshabilitado.")

import hashlib

TEMP_IMAGES_FOLDER = "temp_images"

# Inicializar modelo de embeddings
model = None
if SENTENCE_TRANSFORMERS_AVAILABLE:
    try:
        model = SentenceTransformer('all-MiniLM-L6-v2')
        logger.info("Modelo de Sentence-Transformer cargado correctamente.")
    except Exception as e:
        logger.error(f"Error al cargar modelo de embeddings: {e}")


def calculate_md5(file_path: str) -> str:
    """
    Calcula el hash MD5 de un archivo para verificar su integridad.
    """
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()


def process_image_with_tesseract(image_path: str) -> str:
    """
    Extrae texto de una imagen usando Tesseract OCR.
    """
    if not PYTESSERACT_AVAILABLE:
        logger.error("Tesseract no está disponible. Instálalo con: pip install pytesseract")
        return ""
    
    try:
        text = pytesseract.image_to_string(Image.open(image_path), lang='spa')
        return text
    except pytesseract.TesseractNotFoundError:
        logger.error("Error: Tesseract no está instalado o no se encuentra en el PATH.")
        return ""
    except Exception as e:
        logger.error(f"Error al procesar la imagen con Tesseract: {e}")
        return ""


def extract_content_from_pdf(pdf_path: str) -> Tuple[Optional[str], List[Any]]:
    """
    Extrae todo el texto e imágenes de un archivo PDF usando PyMuPDF.
    Procesa las imágenes con Tesseract para obtener su descripción textual.
    Retorna todo el contenido textual combinado.
    """
    if not PYMUPDF_AVAILABLE:
        logger.error("PyMuPDF no está disponible. Instálalo con: pip install pymupdf")
        return None, []
    
    text = ""
    legal_chunks = []

    try:
        doc = fitz.open(pdf_path)
        total_pages = len(doc)
        total_images = sum(len(page.get_images()) for page in doc)
        processed_images = 0
        
        logger.info(f"Analizando documento de {total_pages} páginas y {total_images} imágenes...")
        
        for page_num in range(total_pages):
            page = doc[page_num]
            text += page.get_text()
            
            # Extraer y procesar imágenes de la página
            for img_index, img_info in enumerate(page.get_images(full=True)):
                xref = img_info[0]
                base_image = doc.extract_image(xref)
                image_bytes = base_image["image"]
                image_ext = base_image["ext"]
                
                # Guardar la imagen temporalmente
                if not os.path.exists(TEMP_IMAGES_FOLDER):
                    os.makedirs(TEMP_IMAGES_FOLDER)
                image_filename = f"{os.path.basename(pdf_path)}_p{page_num+1}_i{img_index}.{image_ext}"
                image_path = os.path.join(TEMP_IMAGES_FOLDER, image_filename)
                with open(image_path, "wb") as img_file:
                    img_file.write(image_bytes)
                
                # Procesar imagen
                processed_images += 1
                progress = int((processed_images / total_images) * 100) if total_images > 0 else 100
                logger.info(f"Procesando imagen {processed_images}/{total_images} ({progress}%)")
                
                ocr_text = process_image_with_tesseract(image_path)
                os.remove(image_path)  # Eliminar la imagen temporal
                
                # Agregar texto OCR al contenido
                if ocr_text.strip():
                    legal_chunks.append({
                        'text': ocr_text,
                        'page': page_num + 1,
                        'type': 'ocr'
                    })
                    text += "\n" + ocr_text
        
        doc.close()
        return text, legal_chunks
    except Exception as e:
        logger.error(f"Error al leer el archivo PDF {pdf_path}: {e}")
        return None, []


def generate_vector(text: str, show_progress: bool = False) -> Optional[List[float]]:
    """
    Genera un vector de incrustación para un texto dado.
    """
    if not SENTENCE_TRANSFORMERS_AVAILABLE or model is None:
        logger.error("Sentence Transformers no está disponible.")
        return None
    
    try:
        embeddings = model.encode(text, convert_to_tensor=False, show_progress_bar=show_progress)
        return embeddings.tolist()
    except Exception as e:
        logger.error(f"Error al generar el vector: {e}")
        return None


def chunk_text(text: str, max_chars: int = 1_000, overlap_chars: int = 100) -> List[str]:
    """
    Devuelve chunks de ~1 000 caracteres (overlap 100) para all-MiniLM-L6-v2.
    """
    if not text:
        return []
    chunks = []
    start = 0
    text_len = len(text)

    while start < text_len:
        # Corte preferible en fin de oración
        end = min(start + max_chars, text_len)
        if end < text_len:
            # Busca fin de oración dentro de los últimos 100 caracteres
            split_pos = text.rfind('.', end - 100, end)
            if split_pos == -1:
                split_pos = text.rfind('\n', end - 100, end)
            if split_pos != -1:
                end = split_pos + 1

        chunks.append(text[start:end].strip())
        if end >= text_len:
            break
        start = end - overlap_chars

    return chunks
