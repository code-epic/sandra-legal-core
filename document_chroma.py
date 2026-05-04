"""
Document Indexer usando solo ChromaDB.
Almacena documentos, chunks, vectores y metadatos en ChromaDB.
"""
import warnings
warnings.filterwarnings('ignore')

import os
import uuid
from typing import Dict, Any, List
from datetime import datetime

import chromadb
from chromadb.config import Settings

from parser_debug import ParserDebug
from core.utils import calculate_md5, generate_vector, chunk_text, extract_content_from_pdf
from ui import UI


class DocumentIndexer:
    """
    Indexador de documentos usando ChromaDB como unica base de datos.
    Almacena todo: metadatos, texto y vectores en colecciones de ChromaDB.
    """

    def __init__(self, chroma_config: dict, pdf_folder: str, ui: UI):
        """
        Inicializa el indexador.

        Args:
            chroma_config: Configuracion de ChromaDB
                {
                    'host': 'localhost',
                    'port': 8200,
                    'collection_name': 'documentos_legales'
                }
            pdf_folder: Ruta a la carpeta con PDFs
            ui: Instancia de UI
        """
        self.chroma_config = chroma_config
        self.pdf_folder = pdf_folder
        self.ui = ui
        self.client = None
        self.collection = None

    def _connect(self):
        """Conecta a ChromaDB y obtiene/crea la coleccion."""
        try:
            self.client = chromadb.HttpClient(
                host=self.chroma_config['host'],
                port=self.chroma_config['port']
            )
            
            collection_name = self.chroma_config.get('collection_name', 'documentos_legales')
            
            try:
                self.collection = self.client.get_collection(name=collection_name)
                count = self.collection.count()
                self.ui.print_info(f"Coleccion '{collection_name}' cargada ({count} documentos).")
            except Exception:
                self.collection = self.client.create_collection(
                    name=collection_name,
                    metadata={
                        "descripcion": "Documentos legales indexados con embeddings",
                        "creado": datetime.now().isoformat()
                    }
                )
                self.ui.print_success(f"Coleccion '{collection_name}' creada.")
                
        except Exception as error:
            self.ui.print_error(f"Error al conectar a ChromaDB: {error}")
            raise

    def _index_document_chunks(self, chunks: List[Dict], doc_metadata: Dict) -> int:
        """
        Indexa los chunks de un documento en ChromaDB.
        
        Args:
            chunks: Lista de chunks con texto y metadatos
            doc_metadata: Metadatos del documento completo
            
        Returns:
            Numero de chunks indexados
        """
        indexed_count = 0
        
        for i, chunk_data in enumerate(chunks):
            try:
                # Generar vector
                vector = generate_vector(chunk_data['text'], self.ui)
                if not vector:
                    self.ui.print_warning(f"  - No se pudo generar vector para chunk {i}")
                    continue
                
                # Crear ID unico para el chunk
                chunk_id = f"{doc_metadata['document_id']}_chunk_{i}"
                
                # Preparar metadatos completos
                metadata = {
                    # Metadatos del documento
                    'document_id': doc_metadata['document_id'],
                    'file_name': doc_metadata['file_name'],
                    'file_size_bytes': doc_metadata['file_size'],
                    'file_md5': doc_metadata['file_md5'],
                    'total_chunks': doc_metadata['total_chunks'],
                    'chunk_number': i,
                    'indexed_at': datetime.now().isoformat(),
                    
                    # Metadatos legales del chunk
                    'article_title': chunk_data['metadata'].get('article_title', ''),
                    'section_title': chunk_data['metadata'].get('section_title', ''),
                    'page_number': chunk_data['metadata'].get('page_number', 0),
                    'document_type': chunk_data['metadata'].get('document_type', 'general'),
                    'category_title': chunk_data['metadata'].get('category_title', ''),
                    'is_preamble': chunk_data['metadata'].get('is_preamble', False)
                }
                
                # Insertar en ChromaDB
                self.collection.add(
                    ids=[chunk_id],
                    embeddings=[vector],
                    documents=[chunk_data['text']],
                    metadatas=[metadata]
                )
                
                indexed_count += 1
                self.ui.print_on_line(f"  - Chunk {i+1}/{len(chunks)} indexado")
                
            except Exception as e:
                self.ui.print_error(f"  - Error indexando chunk {i}: {e}")
                continue
        
        print()  # Nueva linea despues de la barra de progreso
        return indexed_count

    def index_documents(self):
        """
        Recorre la carpeta de PDFs y los indexa en ChromaDB.
        """
        try:
            self._connect()

            if not os.path.isdir(self.pdf_folder):
                self.ui.print_error(f"La carpeta '{self.pdf_folder}' no existe. Creando...")
                os.makedirs(self.pdf_folder)
                self.ui.print_warning(f"Coloca tus archivos PDF en '{self.pdf_folder}' y vuelve a ejecutar.")
                return

            # Obtener lista de archivos
            pdf_files = []
            for root, dirs, files in os.walk(self.pdf_folder):
                for file_name in files:
                    if file_name.lower().endswith('.pdf'):
                        pdf_files.append(os.path.join(root, file_name))
            
            if not pdf_files:
                self.ui.print_warning(f"No se encontraron archivos PDF en '{self.pdf_folder}'")
                return
            
            self.ui.print_info(f"Se encontraron {len(pdf_files)} archivos PDF para indexar.\n")

            # Procesar cada archivo
            total_chunks_global = 0
            for idx, file_path in enumerate(pdf_files, 1):
                file_name = os.path.basename(file_path)
                self.ui.start_task(f"[{idx}/{len(pdf_files)}] Procesando: {file_name}")
                
                # Calcular MD5
                file_md5 = calculate_md5(file_path)
                file_size = os.path.getsize(file_path)
                
                # Parsear documento con el parser mejorado
                prs = ParserDebug(file_path, verbose=False)
                prs.parse()
                structured_chunks = prs.export_as_dicts()
                
                if structured_chunks:
                    self.ui.print_success(f"  Estructura legal detectada ({len(structured_chunks)} chunks)")
                else:
                    self.ui.print_info("  Procesando como documento general...")
                    full_text, legal_image_chunks = extract_content_from_pdf(file_path, self.ui)
                    
                    if legal_image_chunks:
                        structured_chunks.extend(legal_image_chunks)
                        self.ui.print_info(f"  Agregados {len(legal_image_chunks)} chunks de imagenes")
                    elif full_text:
                        structured_chunks = [
                            {
                                'text': c,
                                'metadata': {
                                    'document_type': 'general',
                                    'article_title': '',
                                    'page_number': 0,
                                    'section_title': '',
                                    'category_title': '',
                                    'is_preamble': False
                                }
                            }
                            for c in chunk_text(full_text)
                        ]
                    else:
                        self.ui.print_error(f"  No se pudo extraer texto del archivo")
                        continue
                
                # Preparar metadatos del documento
                document_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, file_path))
                doc_metadata = {
                    'document_id': document_id,
                    'file_name': file_name,
                    'file_size': file_size,
                    'file_md5': file_md5,
                    'total_chunks': len(structured_chunks)
                }
                
                # Indexar chunks
                indexed = self._index_document_chunks(structured_chunks, doc_metadata)
                total_chunks_global += indexed
                
                self.ui.print_success(f"  {indexed} chunks indexados exitosamente")

            self.ui.print_success(f"\nIndexacion completada!")
            self.ui.print_info(f"Total de chunks indexados: {total_chunks_global}")
            self.ui.print_info(f"Coleccion: {self.chroma_config.get('collection_name', 'documentos_legales')}")
            
        except Exception as error:
            self.ui.print_error(f"Error en indexacion: {error}")
            raise

    def get_stats(self) -> Dict:
        """Retorna estadisticas de la coleccion."""
        if not self.client:
            self._connect()
        
        try:
            count = self.collection.count()
            return {
                'total_chunks': count,
                'collection_name': self.chroma_config.get('collection_name'),
                'host': self.chroma_config['host'],
                'port': self.chroma_config['port']
            }
        except Exception as e:
            self.ui.print_error(f"Error obteniendo estadisticas: {e}")
            return {}

    def reset_collection(self):
        """Elimina y recrea la coleccion (CUIDADO: borra todos los datos)."""
        try:
            self._connect()
            collection_name = self.chroma_config.get('collection_name', 'documentos_legales')
            
            self.ui.print_warning(f"Eliminando coleccion '{collection_name}'...")
            self.client.delete_collection(name=collection_name)
            
            self.ui.print_info("Recreando coleccion...")
            self.collection = self.client.create_collection(
                name=collection_name,
                metadata={
                    "descripcion": "Documentos legales indexados con embeddings",
                    "creado": datetime.now().isoformat(),
                    "reset": True
                }
            )
            
            self.ui.print_success(f"Coleccion '{collection_name}' reiniciada.")
            
        except Exception as e:
            self.ui.print_error(f"Error al resetear coleccion: {e}")
            raise
