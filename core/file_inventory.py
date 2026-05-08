"""
File Inventory - Control de archivos indexados con deduplicación por MD5
Almacenado como colección separada en ChromaDB.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

import chromadb
from chromadb.config import Settings


class FileInventory:
    """
    Registro de archivos ya indexados en ChromaDB.
    Usa una colección separada (__inventory) para evitar archivos JSON externos.

    Cada documento del inventario:
      - ID: MD5 del archivo (clave única natural)
      - embedding: vector de 384 zeros (no se busca semánticamente)
      - metadata: file_name, abs_path, file_size, document_id, chunks_count, etc.
    """

    INVENTORY_COLLECTION = "inventory_files"
    # Embedding dummy para no gastar en modelo (no se usa para búsqueda)
    _DUMMY_EMBEDDING = [0.0] * 384

    def __init__(self, host: str = "localhost", port: int = 8200):
        self.host = host
        self.port = port
        self.client = None
        self.collection = None
        self._lock = threading.Lock()

    def connect(self):
        """Conecta a ChromaDB y obtiene/crea la colección de inventario."""
        if self.client is None:
            self.client = chromadb.HttpClient(
                host=self.host,
                port=self.port,
                settings=Settings(allow_reset=True),
            )
            try:
                self.collection = self.client.get_collection(name=self.INVENTORY_COLLECTION)
            except Exception:
                self.collection = self.client.create_collection(
                    name=self.INVENTORY_COLLECTION,
                    metadata={"description": "Inventario de archivos indexados"},
                )

    def _ensure_collection(self):
        if self.collection is None:
            self.connect()

    def check_md5(self, md5_hash: str) -> Optional[dict]:
        """Retorna los datos del archivo si ya fue indexado por este MD5."""
        self._ensure_collection()
        try:
            results = self.collection.get(ids=[md5_hash], include=["metadatas"])
            if results and results["ids"]:
                meta = results["metadatas"][0]
                # Reconstruir registro completo
                return {
                    "md5": meta.get("md5", md5_hash),
                    "file_name": meta.get("file_name", ""),
                    "abs_path": meta.get("abs_path", ""),
                    "file_size": meta.get("file_size", 0),
                    "document_id": meta.get("document_id", ""),
                    "chunks_count": meta.get("chunks_count", 0),
                    "kelsen_level": meta.get("kelsen_level", 0),
                    "document_type": meta.get("document_type", ""),
                    "indexed_at": meta.get("indexed_at", ""),
                    "status": meta.get("status", "indexed"),
                }
        except Exception:
            pass
        return None

    def check_file(self, file_path: str) -> Optional[dict]:
        """
        Verifica si un archivo (por ruta absoluta) ya está indexado.
        Escanea toda la colección (OK para cientos de archivos).
        """
        self._ensure_collection()
        abs_path = str(Path(file_path).resolve())
        try:
            results = self.collection.get(include=["metadatas"])
            if results and results["metadatas"]:
                for meta in results["metadatas"]:
                    if meta.get("abs_path") == abs_path:
                        return {
                            "md5": meta.get("md5", ""),
                            "file_name": meta.get("file_name", ""),
                            "abs_path": meta.get("abs_path", ""),
                            "file_size": meta.get("file_size", 0),
                            "document_id": meta.get("document_id", ""),
                            "chunks_count": meta.get("chunks_count", 0),
                            "kelsen_level": meta.get("kelsen_level", 0),
                            "document_type": meta.get("document_type", ""),
                            "indexed_at": meta.get("indexed_at", ""),
                            "status": meta.get("status", "indexed"),
                        }
        except Exception:
            pass
        return None

    def register(self, md5_hash: str, metadata: dict) -> dict:
        """Registra un archivo como indexado."""
        with self._lock:
            self._ensure_collection()
            abs_path = str(Path(metadata.get("abs_path", "")).resolve())
            entry = {
                "md5": md5_hash,
                "file_name": metadata.get("file_name", ""),
                "abs_path": abs_path,
                "file_size": metadata.get("file_size", 0),
                "document_id": metadata.get("document_id", ""),
                "chunks_count": metadata.get("chunks_count", 0),
                "kelsen_level": metadata.get("kelsen_level", 0),
                "document_type": metadata.get("document_type", ""),
                "indexed_at": datetime.now().isoformat(),
                "status": metadata.get("status", "indexed"),
            }
            # upsert: si ya existe lo reemplaza
            self.collection.upsert(
                ids=[md5_hash],
                embeddings=[self._DUMMY_EMBEDDING],
                metadatas=[entry],
                documents=[f"{entry['file_name']} ({md5_hash[:8]})"],
            )
            return entry

    def remove(self, md5_hash: str) -> bool:
        """Elimina un archivo del inventario."""
        with self._lock:
            self._ensure_collection()
            try:
                self.collection.delete(ids=[md5_hash])
                return True
            except Exception:
                return False

    def remove_by_document_id(self, document_id: str) -> Optional[str]:
        """Elimina un archivo por document_id. Retorna el MD5 eliminado."""
        with self._lock:
            self._ensure_collection()
            try:
                results = self.collection.get(include=["metadatas"])
                if results and results["metadatas"]:
                    for meta in results["metadatas"]:
                        if meta.get("document_id") == document_id:
                            md5 = meta.get("md5", "")
                            if md5:
                                self.collection.delete(ids=[md5])
                                return md5
            except Exception:
                pass
            return None

    def list_all(self) -> List[dict]:
        """Lista todos los archivos registrados."""
        self._ensure_collection()
        entries = []
        try:
            results = self.collection.get(include=["metadatas"])
            if results and results["metadatas"]:
                for meta in results["metadatas"]:
                    entries.append(
                        {
                            "md5": meta.get("md5", ""),
                            "file_name": meta.get("file_name", ""),
                            "abs_path": meta.get("abs_path", ""),
                            "file_size": meta.get("file_size", 0),
                            "document_id": meta.get("document_id", ""),
                            "chunks_count": meta.get("chunks_count", 0),
                            "kelsen_level": meta.get("kelsen_level", 0),
                            "document_type": meta.get("document_type", ""),
                            "indexed_at": meta.get("indexed_at", ""),
                            "status": meta.get("status", "indexed"),
                        }
                    )
        except Exception:
            pass
        return entries

    def stats(self) -> dict:
        """Estadísticas del inventario."""
        self._ensure_collection()
        try:
            total = self.collection.count()
        except Exception:
            total = 0

        entries = self.list_all()
        total_chunks = sum(e.get("chunks_count", 0) for e in entries)
        total_size = sum(e.get("file_size", 0) for e in entries)

        levels = {}
        for e in entries:
            lvl = str(e.get("kelsen_level", "?"))
            levels[lvl] = levels.get(lvl, 0) + 1

        return {
            "total_files": total,
            "total_chunks": total_chunks,
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "by_kelsen_level": levels,
        }

    def get_duplicate_candidates(self) -> dict:
        """Detecta archivos con diferente ruta pero mismo MD5."""
        entries = self.list_all()
        md5_paths: Dict[str, List[str]] = {}
        for entry in entries:
            md5 = entry["md5"]
            md5_paths.setdefault(md5, []).append(entry.get("file_name", ""))
        return {md5: paths for md5, paths in md5_paths.items() if len(paths) > 1}

    def reset(self):
        """Elimina toda la colección de inventario."""
        self._ensure_collection()
        try:
            self.client.delete_collection(name=self.INVENTORY_COLLECTION)
        except Exception:
            pass
        self.collection = self.client.create_collection(
            name=self.INVENTORY_COLLECTION,
            metadata={"description": "Inventario de archivos indexados"},
        )
