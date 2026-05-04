"""
Searcher mejorado usando ChromaDB con estrategia de búsqueda híbrida.
Búsqueda exacta + semántica + filtrado local para máxima precisión.
"""
import warnings
warnings.filterwarnings('ignore')

import os
import re
from typing import List, Dict, Any, Optional, Tuple

import chromadb
import google.generativeai as genai

from core.utils import generate_vector
from ui import UI


os.environ["TOKENIZERS_PARALLELISM"] = "false"


class Searcher:
    """
    Motor de búsqueda híbrido usando ChromaDB.
    Combina búsqueda exacta, semántica y filtrado local.
    """

    # Expresiones regulares para extraer filtros
    _RE_ART = re.compile(r'Art[ií]culo\s+(\d+)', re.IGNORECASE)
    _RE_CAP = re.compile(r'[Cc]ap[ií]tulo\s+([IVXLCDM]+|\d+)', re.IGNORECASE)
    _RE_TIT = re.compile(r'[Tt][ií]tulo\s+([IVXLCDM]+|\d+)', re.IGNORECASE)

    def __init__(self, chroma_config: dict, ui: UI):
        """
        Inicializa el buscador.

        Args:
            chroma_config: Configuracion de ChromaDB
            ui: Instancia de UI
        """
        self.chroma_config = chroma_config
        self.ui = ui
        self.client = None
        self.collection = None
        self._init_gemini()

    def _init_gemini(self):
        """Inicializa la configuracion de Gemini."""
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            self.ui.print_warning("GEMINI_API_KEY no configurada.")
        else:
            genai.configure(api_key=api_key)

    def _connect(self):
        """Conecta a ChromaDB."""
        try:
            self.client = chromadb.HttpClient(
                host=self.chroma_config['host'],
                port=self.chroma_config['port']
            )
            
            collection_name = self.chroma_config.get('collection_name', 'documentos_legales')
            self.collection = self.client.get_collection(name=collection_name)
            
            count = self.collection.count()
            self.ui.print_success(f" Conectado a ChromaDB ({count} chunks indexados)")
            
        except Exception as e:
            self.ui.print_error(f"Error conectando a ChromaDB: {e}")
            raise

    def _extract_article_number(self, query: str) -> Optional[str]:
        """Extrae número de artículo de la consulta."""
        match = self._RE_ART.search(query)
        if match:
            return match.group(1).strip()
        return None

    def search_by_article(self, article_number: str) -> Optional[Dict]:
        """
        Búsqueda EXACTA por número de artículo.
        
        Args:
            article_number: Número del artículo (ej: "8", "15", "22")
            
        Returns:
            El artículo exacto o None si no existe
        """
        try:
            self._connect()
            
            self.ui.print_info(f"Buscando Artículo {article_number} (búsqueda exacta)...")
            
            # Usar get() para búsqueda exacta por metadatos
            results = self.collection.get(
                where={"article_title": article_number},
                include=["metadatas", "documents"]
            )
            
            if results and results['ids'] and len(results['ids']) > 0:
                # Tomar el primer resultado (debería ser único)
                return {
                    'chunk_id': results['ids'][0],
                    'text': results['documents'][0],
                    'metadata': results['metadatas'][0],
                    'found_by': 'exact'
                }
            
            return None
            
        except Exception as e:
            self.ui.print_error(f"Error en búsqueda exacta: {e}")
            return None

    def search_semantic(
        self, 
        query: str, 
        n_results: int = 20
    ) -> List[Dict]:
        """
        Búsqueda SEMÁNTICA con embeddings.
        
        Args:
            query: Texto de consulta
            n_results: Número de resultados
            
        Returns:
            Lista de resultados ordenados por relevancia
        """
        try:
            # Generar embedding
            query_embedding = generate_vector(query, self.ui)
            
            if not query_embedding:
                return []
            
            # Consultar ChromaDB (sin filtros para obtener todos los candidatos)
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                include=["metadatas", "documents", "distances"]
            )
            
            if not results or not results['ids'][0]:
                return []
            
            # Formatear resultados
            formatted = []
            for i, (doc_id, text, meta, dist) in enumerate(
                zip(results['ids'][0], results['documents'][0], 
                    results['metadatas'][0], results['distances'][0])
            ):
                relevance = max(0, min(100, int((1 - dist) * 100)))
                
                formatted.append({
                    'rank': i + 1,
                    'chunk_id': doc_id,
                    'text': text,
                    'relevance_score': relevance,
                    'distance': dist,
                    'metadata': {
                        'file_name': meta.get('file_name', 'N/A'),
                        'article_title': meta.get('article_title', ''),
                        'section_title': meta.get('section_title', ''),
                        'category_title': meta.get('category_title', ''),
                        'page_number': meta.get('page_number', 0),
                        'document_type': meta.get('document_type', 'general'),
                    },
                    'found_by': 'semantic'
                })
            
            return formatted
            
        except Exception as e:
            self.ui.print_error(f"Error en búsqueda semántica: {e}")
            return []

    def search(
        self, 
        query: str, 
        n_results: int = 10,
        use_gemini: bool = True
    ) -> List[Dict]:
        """
        Búsqueda HÍBRIDA combinando estrategias.
        
        Estrategia:
        1. Si la consulta incluye "Artículo X", primero busca EXACTO
        2. Si no encuentra o no hay número, hace búsqueda SEMÁNTICA
        3. Filtra y ordena resultados
        4. Opcionalmente genera respuesta con Gemini
        
        Args:
            query: Texto de consulta
            n_results: Número de resultados a retornar
            use_gemini: Si es True, genera respuesta con Gemini
            
        Returns:
            Lista de resultados
        """
        self.ui.start_task(f"Buscando: {query}")
        
        try:
            self._connect()
            all_results = []
            
            # PASO 1: Detectar si busca un artículo específico
            article_number = self._extract_article_number(query)
            
            if article_number:
                self.ui.print_info(f"Detectado: Artículo {article_number}")
                
                # Intentar búsqueda EXACTA primero
                exact_result = self.search_by_article(article_number)
                
                if exact_result:
                    self.ui.print_success(f"✓ Artículo {article_number} encontrado (exacto)")
                    all_results.append(exact_result)
                else:
                    self.ui.print_warning(f"Artículo {article_number} no encontrado exacto, probando semántica...")
            
            # PASO 2: Búsqueda SEMÁNTICA (siempre, para complementar)
            self.ui.print_progress("Realizando búsqueda semántica...")
            semantic_results = self.search_semantic(query, n_results=n_results * 2)
            
            # Filtrar duplicados (si ya encontramos exacto)
            if all_results:
                exact_id = all_results[0]['chunk_id']
                semantic_results = [r for r in semantic_results if r['chunk_id'] != exact_id]
            
            all_results.extend(semantic_results)
            
            # PASO 3: Filtrar por artículo si se especificó
            if article_number:
                # Priorizar resultados que contengan el número en el texto o metadatos
                filtered = []
                for r in all_results:
                    # Coincidencia exacta en metadatos
                    if r['metadata'].get('article_title') == article_number:
                        r['relevance_score'] = 100  # Máxima prioridad
                        filtered.insert(0, r)
                    # Coincidencia en texto
                    elif f"Artículo {article_number}" in r['text'] or f"Artículo {article_number}" in r['text']:
                        r['relevance_score'] = 95
                        filtered.insert(0, r)
                    else:
                        filtered.append(r)
                
                all_results = filtered
            
            # PASO 4: Ordenar por score (descendente)
            all_results.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)
            
            # Actualizar ranking
            for i, r in enumerate(all_results, 1):
                r['rank'] = i
            
            # Limitar resultados
            all_results = all_results[:n_results]
            
            if not all_results:
                self.ui.print_warning("No se encontraron resultados")
                return []
            
            self.ui.print_success(f"✓ {len(all_results)} resultados encontrados")
            
            # Mostrar resultados
            self._display_results(all_results)
            
            # Generar respuesta con Gemini
            if use_gemini and os.getenv("GEMINI_API_KEY") and all_results:
                context = self._build_context(all_results)
                self._generate_gemini_response(query, context)
            
            return all_results
            
        except Exception as e:
            self.ui.print_error(f"Error en búsqueda: {e}")
            return []

    def _display_results(self, results: List[Dict]):
        """Muestra los resultados formateados."""
        self.ui.print_info("\n" + "="*70)
        self.ui.print_info("RESULTADOS ENCONTRADOS")
        self.ui.print_info("="*70)
        
        for i, result in enumerate(results, 1):
            meta = result['metadata']
            score = result.get('relevance_score', 0)
            found_by = result.get('found_by', '')
            
            print(f"\n[{i}] Score: {score}% ({found_by})")
            print(f"    Archivo: {meta.get('file_name', 'N/A')}")
            
            if meta.get('category_title'):
                print(f"    {meta['category_title']}")
            if meta.get('section_title'):
                print(f"    {meta['section_title']}")
            if meta.get('article_title'):
                print(f"    → Artículo: {meta['article_title']} ←")
            if meta.get('page_number'):
                print(f"    Página: {meta['page_number']}")
            
            # Mostrar inicio del texto
            text_preview = result['text'][:250].replace('\n', ' ')
            print(f"    {text_preview}...")
        
        print("\n" + "="*70)

    def _build_context(self, results: List[Dict]) -> str:
        """Construye contexto para Gemini."""
        context_parts = []
        
        for result in results[:5]:  # Top 5 para contexto
            meta = result['metadata']
            
            header_parts = [f"Archivo: {meta.get('file_name', 'N/A')}"]
            
            if meta.get('category_title'):
                header_parts.append(meta['category_title'])
            if meta.get('section_title'):
                header_parts.append(meta['section_title'])
            if meta.get('article_title'):
                header_parts.append(f"Artículo {meta['article_title']}")
            
            header = " | ".join(header_parts)
            context_parts.append(f"[{header}]\n{result['text']}")
        
        return "\n\n---\n\n".join(context_parts)

    def _generate_gemini_response(self, query: str, context: str):
        """Genera respuesta con Gemini."""
        try:
            self.ui.print_info("\nGenerando respuesta con Gemini...")
            
            prompt = f"""Eres un asistente legal experto en normativa venezolana.

INSTRUCCIONES:
1. Responde basándote en el CONTEXTO LEGAL proporcionado
2. Cita fuentes específicas: artículo, capítulo, ley cuando sea posible
3. Usa terminología legal venezolana
4. Si el contexto es insuficiente, indícalo claramente
5. Mantén un tono profesional

CONTEXTO LEGAL:
{context}

CONSULTA:
{query}

RESPUESTA:"""

            model = genai.GenerativeModel("gemini-2.5-flash")
            
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.1,
                    max_output_tokens=800
                )
            )
            
            self.ui.print_success("\n" + "="*70)
            self.ui.print_success("RESPUESTA DE GEMINI")
            self.ui.print_success("="*70)
            print(f"\n{response.text}\n")
            self.ui.print_success("="*70)
            
        except Exception as e:
            self.ui.print_error(f"Error con Gemini: {e}")

    def list_documents(self) -> List[Dict]:
        """Lista documentos indexados."""
        try:
            self._connect()
            
            results = self.collection.get(include=["metadatas"])
            
            if not results or not results['ids']:
                return []
            
            docs = {}
            for meta in results['metadatas']:
                doc_id = meta.get('document_id')
                if doc_id and doc_id not in docs:
                    docs[doc_id] = {
                        'document_id': doc_id,
                        'file_name': meta.get('file_name', 'N/A'),
                        'total_chunks': meta.get('total_chunks', 0),
                        'indexed_at': meta.get('indexed_at', 'N/A')
                    }
            
            return list(docs.values())
            
        except Exception as e:
            self.ui.print_error(f"Error listando documentos: {e}")
            return []

    def get_stats(self) -> Dict:
        """Obtiene estadísticas de la colección."""
        try:
            self._connect()
            
            count = self.collection.count()
            
            # Obtener distribución de artículos
            all_data = self.collection.get(include=["metadatas"])
            
            articles = set()
            preambles = 0
            
            for meta in all_data['metadatas']:
                if meta.get('is_preamble'):
                    preambles += 1
                elif meta.get('article_title'):
                    articles.add(meta['article_title'])
            
            return {
                'total_chunks': count,
                'total_articles': len(articles),
                'preambles': preambles,
                'collection_name': self.chroma_config.get('collection_name'),
            }
            
        except Exception as e:
            self.ui.print_error(f"Error obteniendo stats: {e}")
            return {}
