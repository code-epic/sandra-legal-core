"""
Chroma Indexer - Indexador mejorado con soporte Kelsen, versiones y deduplicacin
"""

from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")

import os
from typing import Dict, List, Any
from pathlib import Path

import chromadb
from chromadb.config import Settings

from core.kelsen_classifier import KelsenClassifier
from core.file_inventory import FileInventory
from core.utils import calculate_md5, generate_vector
from parsers.parser_factory import ParserFactory
from parsers.chunk_metadata import ChunkMetadataExtractor, SemanticLegalWrapper


class ChromaIndexer:
    """
    Indexador de documentos en ChromaDB con soporte completo Kelsen.

    Caractersticas:
    - Indexacin jerrquica por nivel Kelsen
    - Soporte multi-formato (PDF, DOCX, TXT, CSV, imgenes)
    - Extraccin automtica de metadatos
    - Generacin de embeddings
    - Deduplicacin por MD5 (inventario de archivos)
    """

    def __init__(
        self, host: str = "localhost", port: int = 8200, collection_name: str = "documentos_legales"
    ):
        """
        Inicializa el indexador.

        Args:
            host: Host de ChromaDB
            port: Puerto de ChromaDB
            collection_name: Nombre de la colección
        """
        self.host = host
        self.port = port
        self.collection_name = collection_name
        self.client = None
        self.collection = None
        self.classifier = KelsenClassifier()
        self.inventory = FileInventory(host=host, port=port)

    def connect(self):
        """Conecta a ChromaDB"""
        if self.client is None:
            self.client = chromadb.HttpClient(
                host=self.host, port=self.port, settings=Settings(allow_reset=True)
            )

            # Obtener o crear colección
            try:
                self.collection = self.client.get_collection(name=self.collection_name)
            except Exception:
                self.collection = self.client.create_collection(
                    name=self.collection_name,
                    metadata={"description": "Documentos legales indexados con jerarquía Kelsen"},
                )

    def index_file(self, file_path: str, **kwargs) -> Dict[str, Any]:
        """
        Indexa un archivo en ChromaDB.

        Args:
            file_path: Ruta al archivo
            **kwargs: Opciones adicionales
                - force: Ignorar inventario y re-indexar (bool)

        Returns:
            Resultado de la indexacin
        """
        self.connect()

        abs_path = str(Path(file_path).resolve())
        force = kwargs.get("force", False)

        # --- Verificacin de duplicados por MD5 (antes de parsear) ---
        file_md5 = calculate_md5(abs_path)

        if not force:
            existing = self.inventory.check_md5(file_md5)
            if existing:
                return {
                    "success": False,
                    "duplicate": True,
                    "md5": file_md5,
                    "message": f"Archivo ya indexado (MD5: {file_md5})",
                    "existing_document": {
                        "file_name": existing.get("file_name", ""),
                        "document_id": existing.get("document_id", ""),
                        "chunks": existing.get("chunks_count", 0),
                        "indexed_at": existing.get("indexed_at", ""),
                    },
                    "file": file_path,
                }

        # --- Re-indexar: eliminar chunks antiguos del mismo MD5 ---
        if force:
            old_doc_id = None
            existing = self.inventory.check_md5(file_md5)
            if existing:
                old_doc_id = existing.get("document_id", "")

            # Eliminar chunks antiguos de ChromaDB
            if old_doc_id:
                self._delete_document_chunks(old_doc_id)
            self.inventory.remove(file_md5)

        # --- Parsear archivo ---
        try:
            parse_result = ParserFactory.parse_file(file_path)

            if not parse_result.parse_success:
                return {"success": False, "error": parse_result.error_message, "file": file_path}

            # Generar ID nico
            doc_id = f"{Path(file_path).stem}_{file_md5[:8]}"
            classification = parse_result.metadata.get("classification", {})

            # Extraer jerarquía del documento completo (una sola vez)
            full_text = parse_result.full_text if hasattr(parse_result, 'full_text') else ""
            hierarchy = ChunkMetadataExtractor.extract_hierarchy(full_text) if full_text else {}

            # Indexar chunks
            indexed_chunks = 0
            for chunk in parse_result.chunks:
                # Aplicar Semantic Legal Wrapper si el documento tiene estructura jerárquica
                chunk_text_for_embedding = chunk["text"]
                if hierarchy and SemanticLegalWrapper.should_apply(chunk["metadata"]):
                    chunk_text_for_embedding = SemanticLegalWrapper.wrap_chunk(
                        chunk["text"], chunk["metadata"], hierarchy
                    )

                # Generar embedding
                embedding = generate_vector(chunk_text_for_embedding)

                if embedding:
                    # Preparar metadatos para ChromaDB
                    chroma_metadata = {
                        "document_id": doc_id,
                        "chunk_id": chunk["chunk_id"],
                        "source_file": Path(file_path).name,
                        "kelsen_level": str(chunk["metadata"].get("kelsen_level", 0)),
                        "document_type": chunk["metadata"].get("document_type", "unknown"),
                        "article_title": chunk["metadata"].get("article_title", ""),
                        # Campos jerárquicos del parser estructurado
                        "title_desc": chunk["metadata"].get("title_desc", ""),
                        "chapter_desc": chunk["metadata"].get("chapter_desc", ""),
                        "category_title": chunk["metadata"].get("category_title", ""),
                        "section_title": chunk["metadata"].get("section_title", ""),
                        "page_number": chunk["metadata"].get("page_number", 0),
                        "is_preamble": chunk["metadata"].get("is_preamble", False),
                        # Parte organizacional (manuales, lineamientos, instructivos)
                        "org_unidad_administrativa": chunk["metadata"].get(
                            "org_unidad_administrativa", ""
                        ),
                        "org_adscrita_a": chunk["metadata"].get("org_adscrita_a", ""),
                        "org_asunto": chunk["metadata"].get("org_asunto", ""),
                        "org_objetivo_general": chunk["metadata"].get("org_objetivo_general", ""),
                        "org_normas_generales": chunk["metadata"].get("org_normas_generales", ""),
                        "org_parrafo": chunk["metadata"].get("org_parrafo", ""),
                        "org_alcance": chunk["metadata"].get("org_alcance", ""),
                        "org_destinatarios": chunk["metadata"].get("org_destinatarios", ""),
                        "org_base_legal": chunk["metadata"].get("org_base_legal", ""),
                        # Nuevos campos organizacionales extendidos
                        "org_keywords": chunk["metadata"].get("org_keywords", ""),
                        "mnp_tipo": chunk["metadata"].get("mnp_tipo", ""),
                        "documento_nombre": chunk["metadata"].get("documento_nombre", ""),
                        "documento_ruta": chunk["metadata"].get("documento_ruta", ""),
                        # Jerarquía del documento
                        "law_name": hierarchy.get("law_name", ""),
                    }

                    # Enriquecer texto del chunk con nombre del documento y ruta para embeddings
                    enriched_text = self._enrich_chunk_text(
                        chunk["text"], file_path, chunk["metadata"]
                    )

                    # Insertar en ChromaDB con texto enriquecido
                    self.collection.add(
                        ids=[chunk["chunk_id"]],
                        embeddings=[embedding],
                        documents=[enriched_text],
                        metadatas=[chroma_metadata],
                    )
                    indexed_chunks += 1

            # --- Registrar en inventario ---
            self.inventory.register(
                file_md5,
                {
                    "file_name": Path(file_path).name,
                    "abs_path": abs_path,
                    "file_size": os.path.getsize(abs_path),
                    "document_id": doc_id,
                    "chunks_count": indexed_chunks,
                    "kelsen_level": classification.get("level", 0),
                    "document_type": classification.get("document_type", ""),
                    "mnp_tipo": classification.get("mnp_tipo", ""),
                    "unidad_administrativa": classification.get("unidad_administrativa", ""),
                    "org_keywords": classification.get("org_keywords", ""),
                    "status": "indexed",
                },
            )

            return {
                "success": True,
                "document_id": doc_id,
                "file": file_path,
                "chunks_indexed": indexed_chunks,
                "classification": classification,
            }

        except Exception as e:
            return {"success": False, "error": str(e), "file": file_path}

    def _delete_document_chunks(self, document_id: str):
        """Elimina todos los chunks de un documento de ChromaDB."""
        if not self.collection:
            return

        try:
            results = self.collection.get(where={"document_id": document_id}, include=[])
            if results and results["ids"]:
                self.collection.delete(ids=results["ids"])
        except Exception:
            pass

    def _enrich_chunk_text(self, chunk_text: str, file_path: str, metadata: dict) -> str:
        """
        Enriquece el texto del chunk con nombre del documento y ruta para mejorar embeddings.

        Args:
            chunk_text: Texto original del chunk
            file_path: Ruta al archivo
            metadata: Metadatos del chunk

        Returns:
            Texto enriquecido con contexto organizacional
        """
        from pathlib import Path

        parts = []

        # Agregar nombre del documento
        doc_name = metadata.get("documento_nombre", "") or Path(file_path).stem
        if doc_name:
            parts.append(f"Documento: {doc_name}")

        # Agregar ruta relativa
        try:
            rel_path = Path(file_path).relative_to(Path.cwd())
            parts.append(f"Ruta: {rel_path}")
        except ValueError:
            parts.append(f"Ruta: {file_path}")

        # Agregar tipo MNP si existe
        mnp_tipo = metadata.get("mnp_tipo", "")
        if mnp_tipo:
            parts.append(f"Tipo: {mnp_tipo}")

        # Agregar unidad administrativa si existe
        unidad = metadata.get("org_unidad_administrativa", "")
        if unidad:
            parts.append(f"Unidad: {unidad}")

        # Agregar keywords organizacionales
        org_keywords = metadata.get("org_keywords", "")
        if org_keywords:
            parts.append(f"Keywords: {org_keywords}")

        # Unir todo con el texto original
        enriched = " | ".join(parts) + f" | Contenido: {chunk_text}"
        return enriched

    def index_directory(self, directory: str, **kwargs) -> List[Dict[str, Any]]:
        """
        Indexa todos los archivos de un directorio.

        Args:
            directory: Ruta al directorio
            **kwargs: Opciones adicionales

        Returns:
            Lista de resultados
        """
        results = []

        for root, dirs, files in os.walk(directory):
            for file in files:
                file_path = os.path.join(root, file)

                # Verificar si es soportado
                if ParserFactory.can_parse(file_path):
                    result = self.index_file(file_path, **kwargs)
                    results.append(result)

        return results

    def get_stats(self) -> Dict[str, Any]:
        """Obtiene estadsticas de la coleccin"""
        self.connect()

        inv_stats = self.inventory.stats()

        return {
            "collection_name": self.collection_name,
            "total_documents": self.collection.count(),
            "host": self.host,
            "port": self.port,
            "inventory": inv_stats,
        }

    def reset_collection(self):
        """Elimina y recrea la colección y el inventario"""
        self.connect()

        try:
            self.client.delete_collection(name=self.collection_name)
        except Exception:
            pass

        # Resetear inventario también
        try:
            self.inventory.reset()
        except Exception:
            pass

        self.collection = self.client.create_collection(
            name=self.collection_name,
            metadata={"description": "Documentos legales indexados con jerarquía Kelsen"},
        )
