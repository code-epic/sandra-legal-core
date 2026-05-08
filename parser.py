from __future__ import annotations
from dataclasses import dataclass, field
import re
import unicodedata
import fitz  # PyMuMuPDF
from collections import Counter


# --- CLASES DE DATOS ---
@dataclass
class Literal:
    """Representa un literal o numeral dentro de un artículo."""

    num: str
    text: str


@dataclass
class Articulo:
    """
    Representa un artículo completo de la ley.
    Se añade el 'page_number' para la exportación.
    """

    num: str
    titulo: str | None = None
    text: str = ""
    literales: list[Literal] = field(default_factory=list)
    page_number: int = 0


@dataclass
class Capitulo:
    """Representa un capítulo de la ley, con su título y artículos."""

    num: str | None = None
    titulo: str = ""
    articulos: list[Articulo] = field(default_factory=list)


@dataclass
class Categoria:
    """
    Representa una categoría o título principal de la ley, que contiene capítulos.
    Este es el nuevo nivel de jerarquía que hemos añadido.
    """

    num: str
    titulo: str = ""
    capitulos: list[Capitulo] = field(default_factory=list)


@dataclass
class Ley:
    """La clase principal que contiene toda la estructura de la ley."""

    titulo: str
    categorias: list[Categoria] = field(default_factory=list)


# --- CLASE PRINCIPAL Parser ---
class Parser:
    """
    Clase para analizar y estructurar el contenido de un documento PDF
    que contiene una ley o reglamento.
    """

    # Expresiones regulares para identificar los diferentes elementos
    RE_CAT = re.compile(r"^TÍTULO\s+([IVXLCDM]+)\s*$", re.I)
    RE_CAP = re.compile(r"^CAPÍTULO\s+([IVXLCDM]+)\s*$", re.I)
    RE_ART = re.compile(r"^Artículo\s*(\d+(?:\s+\w+)?)[.:°\']?\s*(.*)", re.I)

    RE_LIT = re.compile(r"^(\d{1,2})\.\s*(.+)", re.I)
    RE_PAR = re.compile(r"^(Párrafo|Parágrafo)\s*único[.:]?\s*(.+)", re.I)

    def __init__(self, path: str):
        self.doc = fitz.open(path)
        self.ley = Ley(titulo=self._titulo_from_portada())
        self.page_and_lines = self._get_page_and_lines()
        self.page_and_lines = self._filter_repeating_lines(self.page_and_lines)
        # print(self.page_and_lines)
        self.pagina_actual = 0

        # Atributos de estado para el parsing
        self.cat_actual = None
        self.cap_actual = None
        self.art_actual = None
        self.buffer_art = []
        self.preamble_text = []

    def parse(self) -> Ley:
        """
        Analiza el documento PDF y estructura su contenido.

        Retorna:
            Ley: Un objeto 'Ley' con todos los datos extraídos.
        """
        # Inicializar una categoría y capítulo por defecto si la ley no tiene
        # títulos explícitos, para manejar el contenido desde el inicio.
        self.cat_actual = Categoria(num="I", titulo="Título Único")
        self.cap_actual = Capitulo()
        preamble_finished = False

        for page_num, line_text in self.page_and_lines:
            line = line_text.strip()
            self.pagina_actual = page_num
            if not line:
                continue

            # Verificar si la línea actual es un encabezado legal para detener el preámbulo
            is_legal_heading = (
                self.RE_CAT.match(line) or self.RE_CAP.match(line) or self.RE_ART.match(line)
            )

            if not preamble_finished and not is_legal_heading:
                self.preamble_text.append(limpiar_texto_ocr(line))
                continue

            if is_legal_heading:
                preamble_finished = True

            # Nuevo título de categoría
            if m := self.RE_CAT.match(line):
                self._handle_new_category(m, line_text, page_num)
                continue

            # Nuevo capítulo
            if m := self.RE_CAP.match(line):
                self._handle_new_chapter(m, line_text, page_num)
                continue

            # Nuevo artículo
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

        # Guardar los últimos elementos
        self._save_current_article()
        self._save_current_chapter()
        self._save_current_category()

        self.doc.close()
        return self.ley

    def _filter_repeating_lines(
        self, lines_with_pages: list[tuple[int, str]]
    ) -> list[tuple[int, str]]:
        """
        Filtra las líneas que se repiten en múltiples páginas, asumiendo que son cabeceras o pies de página.
        """
        line_counts = Counter(line.strip() for pg_num, line in lines_with_pages)

        REPETITION_THRESHOLD = 2

        filtered_lines = [
            (pg_num, line)
            for pg_num, line in lines_with_pages
            if line_counts[line.strip()] <= REPETITION_THRESHOLD or len(line.strip()) > 50
        ]

        return filtered_lines

    def _handle_new_category(self, match: re.Match, line_text: str, page_num: int):
        """
        Maneja la lógica para un nuevo Título/Categoría.
        Guarda los elementos previos y crea el nuevo objeto Categoria.
        """
        self._save_current_article()
        self._save_current_chapter()
        self._save_current_category()

        # Intentar leer el título de la categoría desde la siguiente línea
        titulo_cat = ""
        try:
            current_idx = self.page_and_lines.index((page_num, line_text))
            if current_idx + 1 < len(self.page_and_lines):
                next_line = self.page_and_lines[current_idx + 1][1].strip()
                # Asegurarse de que no sea otro elemento de jerarquía
                if (
                    not self.RE_CAP.match(next_line)
                    and not self.RE_ART.match(next_line)
                    and not self.RE_CAT.match(next_line)
                ):
                    titulo_cat = next_line
        except ValueError:
            pass

        self.cat_actual = Categoria(num=match.group(1).upper(), titulo=titulo_cat)
        self.cap_actual = Capitulo()
        self.art_actual = None
        self.buffer_art = []

    def _handle_new_chapter(self, match: re.Match, line_text: str, page_num: int):
        """
        Maneja la lógica para un nuevo capítulo.
        """
        self._save_current_article()
        self._save_current_chapter()

        titulo_cap = ""
        try:
            current_idx = self.page_and_lines.index((page_num, line_text))
            if current_idx + 1 < len(self.page_and_lines):
                next_line = self.page_and_lines[current_idx + 1][1].strip()
                if not self.RE_ART.match(next_line) and not self.RE_CAT.match(next_line):
                    titulo_cap = next_line
        except ValueError:
            pass

        self.cap_actual = Capitulo(num=match.group(1).upper(), titulo=titulo_cap)
        self.art_actual = None
        self.buffer_art = []

    def _handle_new_article(self, match: re.Match, page_num: int):
        """Maneja la lógica para un nuevo artículo."""
        self._save_current_article()

        # Capturamos el número y el título/texto inicial
        art_num = match.group(1).strip()
        initial_text = match.group(2).strip() or None

        # Creamos el nuevo objeto Artículo
        self.art_actual = Articulo(num=art_num, page_number=page_num)

        # Si hay texto inicial, lo agregamos al buffer del artículo
        self.buffer_art = []
        if initial_text:
            self.buffer_art.append(initial_text)

    def _save_current_article(self):
        """Guarda el artículo actual si existe y tiene un capítulo."""
        if self.art_actual and self.cap_actual:
            self.art_actual.text = "\n".join(self.buffer_art).strip()
            self.cap_actual.articulos.append(self.art_actual)
            self.art_actual = None

    def _save_current_chapter(self):
        """Guarda el capítulo actual si tiene artículos y una categoría."""
        if self.cap_actual and self.cap_actual.articulos and self.cat_actual:
            self.cat_actual.capitulos.append(self.cap_actual)
            self.cap_actual = Capitulo()

    def _save_current_category(self):
        """Guarda la categoría actual si tiene capítulos."""
        if self.cat_actual and self.cat_actual.capitulos:
            self.ley.categorias.append(self.cat_actual)
            self.cat_actual = None

    def export_as_dicts(self) -> list[dict]:
        """
        Exporta los datos de la ley a una lista de diccionarios con el formato
        solicitado, incluyendo los títulos completos en los metadatos.
        """
        articles_as_dicts = []
        # Manejar el chunk del preámbulo primero
        if self.preamble_text:
            preamble_chunk = {
                "text": "\n".join(self.preamble_text).strip(),
                "metadata": {
                    "document_type": "Normativa OCR",
                    "page_number": self.pagina_actual,  # Usar 0 para indicar que es un preámbulo
                    "section_title": "Encabezado",
                    "category_title": "Gaceta",
                    "article_title": "Preámbulo",
                },
            }
            articles_as_dicts.append(preamble_chunk)

        for categoria in self.ley.categorias:
            for capitulo in categoria.capitulos:
                for articulo in capitulo.articulos:

                    # Aplica la lógica condicional para que el título completo sea una cadena vacía si no existe.
                    full_category_title = (
                        f"TÍTULO {categoria.num}. {categoria.titulo}" if categoria.titulo else ""
                    )
                    full_section_title = (
                        f"CAPÍTULO {capitulo.num}. {capitulo.titulo}" if capitulo.titulo else ""
                    )

                    articles_as_dicts.append(
                        {
                            "text": f"Artículo {articulo.num}. {articulo.text} {full_category_title} {full_section_title} ",
                            "metadata": {
                                "document_type": "Normativa",
                                "page_number": articulo.page_number,
                                "section_title": full_section_title,
                                "category_title": full_category_title,
                                "article_title": articulo.num,
                            },
                        }
                    )
        return articles_as_dicts

    def _get_page_and_lines(self) -> list[tuple[int, str]]:
        """Extrae todas las líneas de texto del documento, junto con su número de página."""
        lines_with_pages = []
        for page_num, page in enumerate(self.doc, start=1):
            for line in page.get_text().splitlines():
                lines_with_pages.append((page_num, line))
        return lines_with_pages

    def _titulo_from_portada(self) -> str:
        """Extrae el título de la ley desde la primera página."""
        txt = self.doc[0].get_text()
        for line in txt.splitlines():
            if "LEY" in line.upper() or "REGLAMENTO" in line.upper():
                return line.strip()
        return "Ley sin título"

    def parse_text(self, text: str, page_number: int = 0) -> list[dict]:
        """
        Analiza texto plano (procedente de OCR, por ejemplo) y devuelve
        chunks legales si encuentra artículos. Si no, lista vacía.
        """
        # Reiniciamos estado para no mezclar con análisis previo
        self.ley = Ley(titulo="Texto OCR")
        self.cat_actual = Categoria(num="I", titulo="Título Único")
        self.cap_actual = Capitulo()
        self.art_actual = None
        self.buffer_art = []
        self.preamble_text = []  # <-- LÍNEA NUEVA
        preamble_finished = False

        # Simulamos la lista que normalmente construye _get_page_and_lines
        lines_with_pages = [(page_number, line) for line in text.splitlines()]

        for page_num, line_text in lines_with_pages:
            self.pagina_actual = page_num
            line = line_text.strip()
            if not line:
                continue

            # Verificar si la línea actual es un encabezado legal para detener el preámbulo
            is_legal_heading = (
                self.RE_CAT.match(line) or self.RE_CAP.match(line) or self.RE_ART.match(line)
            )

            if not preamble_finished and not is_legal_heading:
                self.preamble_text.append(limpiar_texto_ocr(line))
                continue

            if is_legal_heading:
                preamble_finished = True

            if m := self.RE_CAT.match(line):
                self._handle_new_category(m, line_text, page_num)
                continue
            if m := self.RE_CAP.match(line):
                self._handle_new_chapter(m, line_text, page_num)
                continue
            if m := self.RE_ART.match(line):
                self._handle_new_article(m, page_num)
                continue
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

        # Devolvemos igual que export_as_dicts
        return self.export_as_dicts()

    import re


# Función para limpiar texto con errores de OCR
def limpiar_texto_ocr(texto_ocr):
    """
    Formatea un texto de Gaceta Oficial proveniente de un OCR para hacerlo más legible.
    Args:
        texto_ocr (str): El texto original sin procesar del OCR.
    Returns:
        str: El texto limpio y formateado.
    """

    # 1. Limpieza y normalización de caracteres
    # Reemplaza los errores de OCR conocidos
    texto_limpio = texto_ocr.replace("LU si Id", "").replace("ETA OFICIA", "GACETA OFICIAL")
    texto_limpio = texto_limpio.replace("ANO CI MES IX", "AÑO CI — MES IX")

    # Normaliza el texto a un formato estandarizado
    texto_limpio = (
        unicodedata.normalize("NFKD", texto_limpio).encode("ascii", "ignore").decode("utf-8")
    )

    # Corrige palabras que fueron divididas por un guion
    texto_limpio = re.sub(r"-\s*\n\s*", "", texto_limpio)

    # 2. Reconstrucción de la estructura
    lineas = texto_limpio.strip().split("\n")
    texto_formateado = []

    for i, linea in enumerate(lineas):
        linea_limpia = linea.strip()
        if not linea_limpia:
            continue

        # Determina si una línea debe ser un nuevo párrafo.
        es_nuevo_parrafo = (
            linea_limpia.isupper()
            or any(
                kw in linea_limpia.upper() for kw in ["SUMARIO", "DECRETO", "LEY", "PRESIDENCIA"]
            )
            or linea_limpia.endswith(":")
            or (i > 0 and lineas[i - 1].strip().endswith("."))
        )

        if es_nuevo_parrafo:
            # Agrega un salto de línea antes de la nueva sección
            texto_formateado.append("\n" + linea_limpia)
        else:
            if texto_formateado and not texto_formateado[-1].endswith((":", ".")):
                # Si la línea no es un nuevo párrafo, se une a la anterior
                texto_formateado[-1] += " " + linea_limpia
            else:
                texto_formateado.append(linea_limpia)

    # El resultado final se une en un solo string y se normalizan los saltos de línea
    resultado = re.sub(r"\n{3,}", "\n\n", "\n".join(texto_formateado).strip())

    return resultado
