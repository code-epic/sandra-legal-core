from __future__ import annotations

"""
Parser mejorado para documentos legales con OCR y logs detallados.
Procesa PDFs escaneados extrayendo texto via OCR y detectando estructura legal.
"""
import warnings
warnings.filterwarnings('ignore')
from dataclasses import dataclass, field
import re
import unicodedata
import fitz  # PyMuPDF
from collections import Counter
from typing import List, Tuple, Dict, Optional
import os
import pytesseract
from PIL import Image
import io


# --- CLASES DE DATOS ---
@dataclass
class Literal:
    """Representa un literal o numeral dentro de un artículo."""
    num: str
    text: str


@dataclass
class Articulo:
    """Representa un artículo completo de la ley."""
    num: str
    titulo: str | None = None
    text: str = ""
    literales: list[Literal] = field(default_factory=list)
    page_number: int = 0


@dataclass
class Capitulo:
    """Representa un capítulo de la ley."""
    num: str | None = None
    titulo: str = ""
    articulos: list[Articulo] = field(default_factory=list)


@dataclass
class Categoria:
    """Representa un título principal de la ley."""
    num: str
    titulo: str = ""
    capitulos: list[Capitulo] = field(default_factory=list)


@dataclass
class Ley:
    """Clase principal que contiene toda la estructura de la ley."""
    titulo: str
    categorias: list[Categoria] = field(default_factory=list)


class ParserDebug:
    """
    Parser con logs detallados para analizar documentos PDF legales.
    Usa OCR cuando es necesario.
    """
    
    # Expresiones regulares mejoradas
    RE_CAT = re.compile(r'^\s*T[IÍ]TULO\s+([IVXLCDM]+|[0-9]+)\s*$', re.IGNORECASE | re.MULTILINE)
    RE_CAP = re.compile(r'^\s*CAP[IÍ]TULO\s+([IVXLCDM]+|[0-9]+)\s*$', re.IGNORECASE | re.MULTILINE)
    RE_ART = re.compile(r'^\s*Art[íi]culo\s+(\d+[\w\s]*)[.:]?\s*(.*)', re.IGNORECASE | re.MULTILINE)
    RE_LIT = re.compile(r'^(\d{1,2})\.\s*(.+)', re.MULTILINE)
    RE_PAR = re.compile(r'^(Párrafo|Parágrafo)\s+[úu]nico[.:]?\s*(.+)', re.IGNORECASE | re.MULTILINE)
    RE_DISP = re.compile(r'^\s*(DISPOSICIONES\s+)?(TRANSITORIAS|FINALES|ESPECIALES)\s*$', re.IGNORECASE | re.MULTILINE)

    def __init__(self, path: str, verbose: bool = True):
        self.path = path
        self.verbose = verbose
        self.doc = fitz.open(path)
        self.ley = Ley(titulo=self._titulo_from_portada())
        
        # Logs de depuración
        self.logs: List[str] = []
        self.stats = {
            'paginas_total': len(self.doc),
            'paginas_con_texto': 0,
            'paginas_con_imagenes': 0,
            'lineas_procesadas': 0,
            'titulos_encontrados': 0,
            'capitulos_encontrados': 0,
            'articulos_encontrados': 0
        }
        
        # Atributos de estado
        self.cat_actual = None
        self.cap_actual = None
        self.art_actual = None
        self.buffer_art = []
        self.preamble_text = []
        self.pagina_actual = 0
        
    def _log(self, message: str, level: str = "INFO"):
        """Registra un mensaje de log."""
        prefix = {"INFO": "[ℹ]", "OK": "[✓]", "WARN": "[!]", "ERROR": "[✗]", "DEBUG": "[→]"}
        log_msg = f"{prefix.get(level, '[?]')} {message}"
        self.logs.append(log_msg)
        if self.verbose:
            print(log_msg)

    def _extract_text_with_ocr(self, page_num: int) -> str:
        """Extrae texto de una página, usando OCR si es necesario."""
        page = self.doc[page_num]
        
        # Intentar obtener texto directo
        text = page.get_text()
        text_len = len(text.strip())
        
        self._log(f"Página {page_num + 1}: Texto directo = {text_len} caracteres", "DEBUG")
        
        # Si hay muy poco texto, usar OCR
        if text_len < 200:
            self._log(f"Página {page_num + 1}: Texto insuficiente, aplicando OCR...", "WARN")
            
            # Renderizar página como imagen
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))  # 2x para mejor calidad OCR
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data))
            
            # Aplicar OCR
            ocr_text = pytesseract.image_to_string(img, lang='spa')
            ocr_len = len(ocr_text.strip())
            
            self._log(f"Página {page_num + 1}: OCR extrajo {ocr_len} caracteres", "OK")
            
            if ocr_len > text_len:
                text = ocr_text
                self.stats['paginas_con_imagenes'] += 1
        else:
            self.stats['paginas_con_texto'] += 1
        
        return text

    def _filter_lines(self, lines: List[Tuple[int, str]]) -> List[Tuple[int, str]]:
        """Filtra líneas repetitivas (encabezados/pies de página)."""
        # Contar ocurrencias de cada línea
        line_counts = Counter(line.strip() for _, line in lines if line.strip())
        
        # Umbral: si una línea aparece más de 2 veces, es probablemente un encabezado/pie
        filtered = []
        for page_num, line in lines:
            line_stripped = line.strip()
            if not line_stripped:
                continue
            # Mantener líneas largas o que no se repiten mucho
            if line_counts[line_stripped] <= 2 or len(line_stripped) > 50:
                filtered.append((page_num, line))
        
        self._log(f"Filtrado: {len(lines)} líneas → {len(filtered)} líneas útiles", "INFO")
        return filtered

    def parse(self) -> Ley:
        """Analiza el documento PDF completo."""
        self._log(f"Iniciando parsing de: {os.path.basename(self.path)}", "INFO")
        self._log(f"Total de páginas: {len(self.doc)}", "INFO")
        
        # Extraer texto de todas las páginas
        all_lines = []
        for page_num in range(len(self.doc)):
            text = self._extract_text_with_ocr(page_num)
            lines = text.split('\n')
            for line in lines:
                all_lines.append((page_num + 1, line))
        
        self._log(f"Total de líneas extraídas: {len(all_lines)}", "INFO")
        
        # Filtrar líneas repetitivas
        self.page_and_lines = self._filter_lines(all_lines)
        self.stats['lineas_procesadas'] = len(self.page_and_lines)
        
        # Inicializar con categoría por defecto
        self.cat_actual = Categoria(num='I', titulo='Título Único')
        self.cap_actual = Capitulo()
        preamble_finished = False
        
        # Procesar línea por línea
        for page_num, line_text in self.page_and_lines:
            line = line_text.strip()
            self.pagina_actual = page_num
            
            if not line:
                continue
            
            # Verificar si es un encabezado legal
            is_legal_heading = (
                self.RE_CAT.match(line) or 
                self.RE_CAP.match(line) or 
                self.RE_ART.match(line) or
                self.RE_DISP.match(line)
            )
            
            # Preámbulo
            if not preamble_finished and not is_legal_heading:
                self.preamble_text.append(line)
                continue
            
            if is_legal_heading:
                preamble_finished = True
            
            # Nuevo Título
            if m := self.RE_CAT.match(line):
                self._handle_new_category(m, line_text, page_num)
                continue
            
            # Nuevo Capítulo
            if m := self.RE_CAP.match(line):
                self._handle_new_chapter(m, line_text, page_num)
                continue
            
            # Nueva Disposición
            if m := self.RE_DISP.match(line):
                self._handle_new_disposicion(m, line_text, page_num)
                continue
            
            # Nuevo Artículo
            if m := self.RE_ART.match(line):
                self._handle_new_article(m, page_num)
                continue
            
            # Contenido dentro de un artículo
            if self.art_actual:
                if m := self.RE_LIT.match(line):
                    self.art_actual.literales.append(Literal(num=m.group(1), text=m.group(2)))
                    continue
                
                if m := self.RE_PAR.match(line):
                    self.buffer_art.append(f"Párrafo único: {m.group(2)}")
                    continue
                
                self.buffer_art.append(line)
        
        # Guardar últimos elementos
        self._save_current_article()
        self._save_current_chapter()
        self._save_current_category()
        
        self._print_stats()
        self.doc.close()
        return self.ley

    def _handle_new_category(self, match: re.Match, line_text: str, page_num: int):
        """Maneja un nuevo Título."""
        self._save_current_article()
        self._save_current_chapter()
        self._save_current_category()
        
        titulo_cat = self._get_next_line_title(line_text, page_num)
        num_cat = match.group(1).upper()
        
        self.cat_actual = Categoria(num=num_cat, titulo=titulo_cat)
        self.stats['titulos_encontrados'] += 1
        
        self._log(f"Pág {page_num}: TÍTULO {num_cat} - {titulo_cat}", "OK")
        
        self.cap_actual = Capitulo()
        self.art_actual = None
        self.buffer_art = []

    def _handle_new_chapter(self, match: re.Match, line_text: str, page_num: int):
        """Maneja un nuevo Capítulo."""
        # Guardar artículo actual PRIMERO
        self._save_current_article()
        # Luego guardar el capítulo actual
        self._save_current_chapter()
        
        titulo_cap = self._get_next_line_title(line_text, page_num)
        num_cap = match.group(1).upper()
        
        # Crear nuevo capítulo
        self.cap_actual = Capitulo(num=num_cap, titulo=titulo_cap)
        self.stats['capitulos_encontrados'] += 1
        
        self._log(f"Pág {page_num}: CAPÍTULO {num_cap} - {titulo_cap}", "OK")
        
        # Resetear artículo actual
        self.art_actual = None
        self.buffer_art = []

    def _handle_new_disposicion(self, match: re.Match, line_text: str, page_num: int):
        """Maneja Disposiciones Transitorias/Finales."""
        self._save_current_article()
        self._save_current_chapter()
        
        tipo = match.group(2).upper() if match.group(2) else "ESPECIALES"
        self.cap_actual = Capitulo(num=f"DISP_{tipo}", titulo=f"DISPOSICIONES {tipo}")
        
        self._log(f"Pág {page_num}: DISPOSICIONES {tipo}", "OK")
        
        self.art_actual = None
        self.buffer_art = []

    def _handle_new_article(self, match: re.Match, page_num: int):
        """Maneja un nuevo Artículo."""
        # Primero guardar el artículo anterior si existe
        if self.art_actual:
            self._save_current_article()
        
        art_num = match.group(1).strip()
        initial_text = match.group(2).strip() if match.group(2) else None
        
        # Crear nuevo artículo
        self.art_actual = Articulo(num=art_num, page_number=page_num)
        self.stats['articulos_encontrados'] += 1
        
        self.buffer_art = []
        if initial_text:
            self.buffer_art.append(initial_text)
        
        # Log cada 10 artículos para no saturar
        if self.stats['articulos_encontrados'] % 10 == 1 or int(art_num) <= 10:
            self._log(f"Pág {page_num}: Artículo {art_num}...", "DEBUG")

    def _get_next_line_title(self, line_text: str, page_num: int) -> str:
        """Obtiene el título de la siguiente línea."""
        try:
            # Buscar la línea actual en la lista
            for idx, (pg, line) in enumerate(self.page_and_lines):
                if pg == page_num and line.strip() == line_text.strip():
                    # La siguiente línea debería ser el título
                    if idx + 1 < len(self.page_and_lines):
                        next_line = self.page_and_lines[idx + 1][1].strip()
                        # Verificar que no sea otro elemento de jerarquía
                        if not (self.RE_CAT.match(next_line) or 
                                self.RE_CAP.match(next_line) or 
                                self.RE_ART.match(next_line)):
                            return next_line
        except Exception:
            pass
        return ""

    def _save_current_article(self):
        """Guarda el artículo actual."""
        if self.art_actual and self.cap_actual:
            self.art_actual.text = '\n'.join(self.buffer_art).strip()
            self.cap_actual.articulos.append(self.art_actual)
            self.art_actual = None

    def _save_current_chapter(self):
        """Guarda el capítulo actual."""
        if self.cap_actual and self.cap_actual.articulos and self.cat_actual:
            self.cat_actual.capitulos.append(self.cap_actual)
            self.cap_actual = Capitulo()

    def _save_current_category(self):
        """Guarda la categoría actual."""
        if self.cat_actual and self.cat_actual.capitulos:
            self.ley.categorias.append(self.cat_actual)
            self.cat_actual = None

    def _titulo_from_portada(self) -> str:
        """Extrae el título desde la primera página."""
        txt = self.doc[0].get_text()
        for line in txt.splitlines():
            if "LEY" in line.upper() or "REGLAMENTO" in line.upper():
                return line.strip()
        return "Ley sin título"

    def _print_stats(self):
        """Imprime estadísticas del parsing."""
        self._log("=" * 60, "INFO")
        self._log("RESUMEN DEL PARSING", "INFO")
        self._log("=" * 60, "INFO")
        self._log(f"Páginas procesadas: {self.stats['paginas_total']}", "INFO")
        self._log(f"Páginas con texto: {self.stats['paginas_con_texto']}", "INFO")
        self._log(f"Páginas con OCR: {self.stats['paginas_con_imagenes']}", "INFO")
        self._log(f"Líneas procesadas: {self.stats['lineas_procesadas']}", "INFO")
        self._log(f"Títulos encontrados: {self.stats['titulos_encontrados']}", "OK")
        self._log(f"Capítulos encontrados: {self.stats['capitulos_encontrados']}", "OK")
        self._log(f"Artículos encontrados: {self.stats['articulos_encontrados']}", "OK")
        self._log("=" * 60, "INFO")

    def export_as_dicts(self) -> List[Dict]:
        """Exporta los datos a lista de diccionarios."""
        articles_as_dicts = []
        
        # Preámbulo
        if self.preamble_text:
            preamble_chunk = {
                'text': '\n'.join(self.preamble_text).strip(),
                'metadata': {
                    'document_type': 'Normativa OCR',
                    'page_number': self.pagina_actual,
                    'section_title': 'Encabezado',
                    'category_title': 'Gaceta',
                    'article_title': 'Preámbulo',
                    'is_preamble': True
                }
            }
            articles_as_dicts.append(preamble_chunk)
        
        # Estructura legal
        for categoria in self.ley.categorias:
            for capitulo in categoria.capitulos:
                for articulo in capitulo.articulos:
                    full_category_title = f"TÍTULO {categoria.num}. {categoria.titulo}" if categoria.titulo else f"TÍTULO {categoria.num}"
                    
                    # Handle None chapter number (default chapter)
                    if capitulo.num and capitulo.titulo:
                        full_section_title = f"CAPÍTULO {capitulo.num}. {capitulo.titulo}"
                    elif capitulo.num:
                        full_section_title = f"CAPÍTULO {capitulo.num}"
                    elif capitulo.titulo:
                        full_section_title = f"CAPÍTULO {capitulo.titulo}"
                    else:
                        full_section_title = ''
                    
                    articles_as_dicts.append({
                        'text': f"Artículo {articulo.num}. {articulo.text}\n\n{full_category_title}\n{full_section_title}",
                        'metadata': {
                            'document_type': 'Normativa',
                            'page_number': articulo.page_number,
                            'section_title': full_section_title,
                            'category_title': full_category_title,
                            'article_title': articulo.num,
                            'is_preamble': False
                        }
                    })
        
        return articles_as_dicts


# Función auxiliar para limpiar texto OCR
def limpiar_texto_ocr(texto_ocr: str) -> str:
    """Limpia y formatea texto de OCR."""
    # Reemplazar errores comunes
    texto_limpio = texto_ocr.replace("ANO CI MES IX", "AÑO CI — MES IX")
    texto_limpio = texto_limpio.replace("ETA OFICIA", "GACETA OFICIAL")
    
    # Normalizar
    texto_limpio = unicodedata.normalize('NFKD', texto_limpio).encode('utf-8', 'ignore').decode('utf-8')
    
    # Corregir palabras divididas
    texto_limpio = re.sub(r'-\s*\n\s*', '', texto_limpio)
    
    return texto_limpio
