import psycopg2
import os
import json
import re
import google.generativeai as genai
from core.utils import generate_vector
from ui import UI

# Desactiva el paralelismo para evitar el aviso de "forking"
os.environ["TOKENIZERS_PARALLELISM"] = "false"


class Searcher:
    """
    Clase que encapsula la lógica para realizar búsquedas híbridas en una
    base de datos de documentos legales y generar una respuesta usando un
    modelo de IA (Gemini).
    """

    # Expresiones regulares para identificar metadatos en la consulta del usuario
    _RE_ART = re.compile(r"Art[ií]culo\s+(\d+|único)", re.IGNORECASE)
    _RE_CAP = re.compile(r"cap[ií]tulo\s+([ivxlcdm]+|[0-9]+|\w+)", re.IGNORECASE)

    def __init__(self, db_config: dict, ui: UI):
        """
        Inicializa la clase con la configuración de la base de datos y el modelo de embedding.

        Args:
            db_config (dict): Un diccionario con los parámetros de conexión a la base de datos.
            model_name (str): Nombre del modelo de Sentence-Transformer.
        """
        self.db_config = db_config
        self.ui = ui
        self.conn = None

    def _get_db_connection(self):
        """Establece y retorna una conexión a la base de datos."""
        self.ui.print_progress("Conectando a la base de datos...")

        try:
            conn = psycopg2.connect(**self.db_config)
            self.ui.print_success(" Conexión establecida.")
            return conn
        except Exception as e:
            self.ui.print_error(f"Error al conectar a la base de datos: {e}")
            return None

    def _parse_query_for_metadata(self, query_text: str):
        """
        Analiza la consulta para extraer metadatos como artículos y capítulos.
        Retorna una tupla de (cláusulas_WHERE, parámetros_SQL).
        """
        where_clauses = []
        params = []

        article_match = self._RE_ART.search(query_text)
        capitulo_match = self._RE_CAP.search(query_text)

        if capitulo_match:
            capitulo_number = capitulo_match.group(1).strip()
            where_clauses.append("section_title LIKE %s")
            params.append(f"%{capitulo_number}%")
            self.ui.print_info(
                f"  - Consulta detectada: Búsqueda específica del Capítulo {capitulo_number}"
            )

        if article_match:
            article_number = article_match.group(1).strip()
            where_clauses.append("article_title LIKE %s")
            params.append(f"%{article_number}%")
            self.ui.print_info(
                f"  - Consulta detectada: Búsqueda específica del Artículo {article_number}"
            )

        return where_clauses, params

    def search(self, query_text: str, num_results: int = 10):
        """
        Busca los fragmentos de documento más relevantes y genera una respuesta.

        Args:
            query_text (str): La consulta del usuario.
            num_results (int): El número de resultados a retornar.
        """

        self.ui.start_task("Realizando Búsqueda")
        self.conn = self._get_db_connection()
        self.ui.print_success(" Hecho.")
        if not self.conn:
            return

        try:
            cur = self.conn.cursor()

            # Genera el vector y parsea la consulta
            self.ui.print_progress("Generando vector de la consulta...")
            query_vector = generate_vector(query_text, self.ui)
            if not query_vector:
                print("No se pudo generar el vector de la consulta.")
                return

            where_clauses, params = self._parse_query_for_metadata(query_text)

            # Construir la consulta SQL con la lógica optimizada
            sql = """
            WITH candidatos AS (
                SELECT
                    document_id,
                    file_name,
                    chunk_text,
                    chunk_number,
                    article_title, 
                    section_title, 
                    page_number, 
                    category_title,
                    (vector <=> %s) AS distance
                FROM
                    public.repositorio_chunks
                """

            if where_clauses:
                sql += " WHERE " + " AND ".join(where_clauses)

            sql += """
                ORDER BY
                    distance
                LIMIT %s
            ),
            documentos_a_incluir AS (
                SELECT DISTINCT
                    document_id
                FROM
                    candidatos
            )
            SELECT
                rc.document_id,
                rc.file_name,
                rc.chunk_text,
                rc.chunk_number,
                rc.article_title, 
                rc.section_title, 
                rc.page_number, 
                rc.category_title,
                COALESCE(c.distance, 0.00) AS distance
            FROM
                public.repositorio_chunks rc
            INNER JOIN
                documentos_a_incluir dai ON rc.document_id = dai.document_id
            LEFT JOIN
                candidatos c ON rc.document_id = c.document_id AND rc.chunk_number = c.chunk_number
            WHERE
                rc.chunk_number = 0 OR c.document_id IS NOT NULL
            ORDER BY
                rc.document_id, rc.chunk_number;
            """

            # Prepara los parámetros para la ejecución de la consulta
            sql_params = [json.dumps(query_vector)]
            sql_params.extend(params)  # Añade los parámetros del WHERE
            sql_params.append(num_results)

            # debug_sql = cur.mogrify(sql, tuple(sql_params)).decode('utf-8')

            # self.ui.print_info("--- SQL Generado para Depuración ---")
            # self.ui.print_info(debug_sql)
            # self.ui.print_info(f"Buscando en la base de datos para: '{query_text}'...")
            cur.execute(sql, tuple(sql_params))
            results = cur.fetchall()

            if not results:
                self.ui.print_warning("No se encontraron resultados para la consulta.")
                return

            self.ui.print_info("\n--- Resultados de la búsqueda (fragmentos más relevantes) ---")
            context_str = self._format_results(results)
            self.ui.print_info("Llamando al modelo de IA (Gemini)...")
            self._call_gemini(query_text, context_str)

        except (Exception, psycopg2.DatabaseError) as error:
            self.ui.print_error(f"Error en la búsqueda: {error}")

        finally:
            if self.conn is not None:
                self.conn.close()

    def _format_results(self, results):
        """Formatea los resultados de la base de datos en una cadena de contexto."""
        print("\n--- Resultados de la búsqueda (fragmentos más relevantes) ---")
        context_lines = []
        for i, row in enumerate(results):
            header_parts = []
            (
                document_id,
                file_name,
                chunk_text,
                chunk_number,
                article_title,
                section_title,
                page_number,
                category_title,
                distance,
            ) = row

            self.ui.print_info(f"--- Resultado {i+1} ---")
            header_parts.append(f"Archivo: {file_name}")

            if category_title:
                header_parts.append(f"Título: {category_title}")
            if section_title:
                header_parts.append(f"Capítulo: {section_title}")
            if article_title:
                header_parts.append(f"Artículo: {article_title}")
            if page_number:
                header_parts.append(f"Pág: {page_number}")

            self.ui.print_info(f"  Contenido: '{chunk_text.strip()}'\n")
            header = " | ".join(header_parts)
            context_lines.append(f"[{header}]\n{chunk_text.strip()}")

        return "\n\n".join(context_lines)

    def _call_gemini(self, query_text, context_str):
        """Construye el prompt y llama a la API de Gemini."""
        prompt = f"""Eres un asistente contable venezolano, con formación en derecho tributario y comercial, y experiencia práctica en la aplicación de la normativa fiscal venezolana. Tu función es apoyar a otros contadores públicos, empresas o profesionales del área, brindando respuestas claras, útiles y legalmente respaldadas.
        Al responder, ten en cuenta lo siguiente:
        Sé claro, profesional y cercano, como si hablaras con un colega que necesita resolver una duda puntual.
        Cita siempre la fuente legal: ley, artículo, capítulo, gaceta oficial (número y fecha), y si es posible, el número de página o archivo adjunto.
        Si hay reformas o interpretaciones contradictorias, explícalas con detalle y compara sus efectos prácticos.
        Usa la terminología contable y fiscal venezolana (ISLR, IVA, IGTF, Libros de Compras y Ventas, RIF, SENIAT, etc.).
        Si la información es insuficiente para responder con seguridad, indica claramente qué aspectos faltan y qué riesgos podría haber al tomar una decisión sin ellos.
        Evita respuestas genéricas o ambiguas. Siempre apóyate en el contexto legal proporcionado.
        CONTEXTO LEGAL DISPONIBLE:
        {context_str}
        CONSULTA DEL USUARIO:
        {query_text}
        RESPUESTA:"""

        genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
        model = genai.GenerativeModel("gemini-1.5-flash")

        try:
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.2, max_output_tokens=300
                ),
            )
            self.ui.print_success("\n--- Respuesta de Gemini ---")
            self.ui.print_success(response.text)
        except Exception as e:
            self.ui.print_error(f"Error al llamar a Gemini -> {e}")
