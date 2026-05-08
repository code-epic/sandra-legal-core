import os
import json
import uuid
import psycopg2
from typing import Dict, Any
from parser import Parser
from core.utils import calculate_md5, generate_vector, chunk_text, extract_content_from_pdf
from ui import UI


class DocumentIndexer:
    """
    Clase para gestionar el proceso de indexación de documentos.
    Encapsula la lógica de conexión a la base de datos,
    análisis de archivos y la inserción de datos.
    """

    def __init__(self, db_config: dict, pdf_folder: str, ui: UI):
        """
        Inicializa la clase con la ruta de la carpeta de PDFs.

        Args:
            pdf_folder: La ruta a la carpeta que contiene los archivos PDF.
        """
        self.db_config = db_config
        self.pdf_folder = pdf_folder
        self.ui = ui
        self.conn = None
        self.cur = None

    def _connect(self):
        """Establece la conexión a la base de datos."""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            self.cur = self.conn.cursor()
            self.ui.print_success(" Conexión establecida.")
        except (Exception, psycopg2.DatabaseError) as error:
            self.ui.print_error(f"Error al conectar a la base de datos: {error}")
            self.conn = None
            self.cur = None
            raise

    def _disconnect(self):
        """Cierra la conexión a la base de datos."""
        if self.cur:
            self.cur.close()
        if self.conn:
            self.conn.close()
            self.ui.print_info("Conexión a la base de datos cerrada.")

    def _insert_chunk(
        self, chunk_data: Dict[str, Any], document_metadata: Dict[str, Any], chunk_number: int
    ):
        """
        Inserta un fragmento de documento en la base de datos.

        Args:
            chunk_data: Diccionario con el texto y metadatos del fragmento.
            document_metadata: Diccionario con metadatos del documento completo.
            chunk_number: El número de orden del fragmento.
        """
        try:
            vector = generate_vector(chunk_data["text"], self.ui)
            if not vector:
                # print(f"  - Advertencia: No se pudo generar el vector para el fragmento {chunk_number}.")
                self.ui.print_warning(
                    f"  - Advertencia: No se pudo generar el vector para el fragmento {chunk_number}."
                )
                return

            chunk_id = str(uuid.uuid4())
            sql = """
            INSERT INTO public.repositorio_chunks (
                chunk_id, document_id, file_name, file_size_bytes, file_md5,
                chunk_text, chunk_number, vector, article_title, section_title, 
                page_number, document_type, category_title
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (chunk_id) DO NOTHING;
            """
            data = (
                chunk_id,
                document_metadata["document_id"],
                document_metadata["file_name"],
                document_metadata["file_size"],
                document_metadata["file_md5"],
                chunk_data["text"],
                chunk_number,
                json.dumps(vector),
                chunk_data["metadata"].get("article_title", ""),
                chunk_data["metadata"].get("section_title", ""),
                chunk_data["metadata"].get("page_number", 0),
                chunk_data["metadata"].get("document_type", "general"),
                chunk_data["metadata"].get("category_title", ""),
            )
            self.cur.execute(sql, data)
            self.ui.print_on_line(f"  - Fragmento {chunk_number} insertado.")
        except Exception as e:
            self.ui.print_error(f"  - Error al insertar el fragmento {chunk_number}: {e}")

    def index_documents(self):
        """
        Recorre la carpeta de PDFs, procesa cada archivo e inserta los datos
        en la base de datos.
        """
        try:
            self._connect()
            if not self.conn:
                return

            if not os.path.isdir(self.pdf_folder):
                self.ui.print_error(f"La carpeta '{self.pdf_folder}' no existe. Creando...")
                os.makedirs(self.pdf_folder)
                self.ui.print_warning(
                    f"Por favor, coloca tus archivos PDF en la carpeta '{self.pdf_folder}' y vuelve a ejecutar el script."
                )
                return

            # self.ui.print_progress(f"Comenzando la indexación en: '{self.pdf_folder}'")
            for root, dirs, files in os.walk(self.pdf_folder):
                for file_name in files:
                    if file_name.lower().endswith(".pdf"):
                        file_path = os.path.join(root, file_name)
                        self.ui.print_info(f"\nProcesando archivo: '{file_name}'")

                        file_md5 = calculate_md5(file_path)

                        prs = Parser(file_path)
                        prs.parse()
                        structured_chunks = prs.export_as_dicts()

                        if structured_chunks:
                            self.ui.print_info("  - Documento identificado estructura legal. ")
                            # Se extrajeron {len(structured_chunks)} fragmentos estructurados.")
                        else:
                            self.ui.print_info(
                                "  - Documento no legal o el análisis falló. Se procesará de forma tradicional."
                            )
                            full_text, legal_image_chunks = extract_content_from_pdf(
                                file_path, self.ui
                            )

                            if legal_image_chunks:
                                print(
                                    f"  - Se agregan {len(legal_image_chunks)} chunks legales provenientes de imágenes."
                                )
                                structured_chunks.extend(legal_image_chunks)
                            else:
                                if full_text is None:
                                    continue

                                structured_chunks = [
                                    {
                                        "text": c,
                                        "metadata": {
                                            "document_type": "general",
                                            "article_title": "",
                                            "page_number": 0,
                                            "section_title": "",
                                            "category_title": "",
                                        },
                                    }
                                    for c in chunk_text(full_text)
                                ]

                        document_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, file_path))
                        file_size = os.path.getsize(file_path)
                        document_metadata = {
                            "document_id": document_id,
                            "file_name": file_name,
                            "file_size": file_size,
                            "file_md5": file_md5,
                        }

                        for i, chunk_data in enumerate(structured_chunks):
                            self._insert_chunk(chunk_data, document_metadata, i)

            self.conn.commit()
            self.ui.print_success(
                "\nIndexación completada. Todos los documentos y fragmentos han sido insertados."
            )

        except (Exception, psycopg2.DatabaseError) as error:
            self.ui.print_error(f"Error general en el proceso de indexación: {error}")
        finally:
            self._disconnect()
