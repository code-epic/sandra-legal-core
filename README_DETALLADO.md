# sandralc - Sistema de Gestión Documental Legal Jerárquica

[![Python](https://img.shields.io/badge/Python-3.14%2B-blue)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-0.5%2B-orange)](https://trychroma.com)
[![Code Epic](https://img.shields.io/badge/Code%20Epic-Sandra%20Ecosystem-purple)](https://code-epic.com)

> Sistema avanzado de gestión, clasificación y búsqueda de documentos legales basado en la **Pirámide de Kelsen** con enrutamiento inteligente, LLM multi-provider, Parent-Child Retrieval y resolución de citas Base Legal.

**Versión**: 0.3.0

---

## 📚 Tabla de Contenidos

1. [Visión General](#visión-general)
2. [Arquitectura del Sistema](#arquitectura-del-sistema)
3. [Semantic Legal Wrapper](#-semantic-legal-wrapper)
4. [Parent-Child Retrieval](#-parent-child-retrieval-expansión-de-contexto)
5. [Resolución de Citas Base Legal](#-resolución-de-citas-base-legal)
6. [LegalRouter - Enrutamiento Inteligente](#-legalrouter---enrutamiento-inteligente-por-intención)
7. [Document Explorer](#️-document-explorer---7-modos-de-navegación)
8. [Enrutamiento Inteligente de Consultas](#enrutamiento-inteligente-de-consultas)
9. [Sistema de Modificadores de Intención](#sistema-de-modificadores-de-intención)
10. [Gestión de Contexto LLM](#gestión-de-contexto-llm)
11. [Búsqueda Organizacional](#-búsqueda-organizacional)
12. [LLM Multi-Provider](#llm-multi-provider)
13. [Streaming con Paleta Sandra](#streaming-con-paleta-sandra)
14. [Servidor MCP](#servidor-mcp)
15. [Instalación](#instalación)
16. [Configuración](#configuración)
17. [Uso del CLI](#uso-del-cli)
18. [Especificaciones Técnicas](#especificaciones-técnicas)
19. [Testing](#testing)
20. [Contribuir](#contribuir)

---

## 🎯 Visión General

### ¿Qué es sandralc?

`sandralc` es un sistema integral diseñado para gestionar documentos legales venezolanos aplicando la **teoría de la pirámide normativa de Hans Kelsen**. El sistema permite:

- **Clasificación automática** de documentos según su jerarquía normativa (6 niveles)
- **Búsqueda semántica** con comprensión contextual del contenido legal
- **Enrutamiento inteligente** entre pipeline legal y pipeline organizacional
- **Modificadores de intención** dinámicos que ajustan el prompt del LLM según la fraseología del usuario
- **Procesamiento multi-formato** (PDF, DOCX, imágenes escaneadas)
- **Gestión de versiones** para seguimiento de reformas y derogaciones
- **Extracción inteligente** de metadatos específicos por tipo de documento
- **Servidor MCP** para integración con opencode y otros clientes MCP

### Casos de Uso

- **Instituciones Gubernamentales**: IPSFA, BDV, SENIAT, FANB
- **Sector Legal**: Estudios jurídicos, bufetes, consultoras
- **Academia**: Investigación legal, tesis, análisis comparativo
- **Empresas**: Cumplimiento normativo, due diligence, gestión de contratos

---

## 🏛️ Arquitectura del Sistema

### Flujo de Procesamiento Completo

```mermaid
flowchart TB
    subgraph Input["📥 Capa de Ingesta"]
        A1[PDFs]
        A2[DOCX]
        A3[Imágenes]
        A4[TXT/CSV]
    end

    subgraph Processing["⚙️ Capa de Procesamiento"]
        B1[ParserFactory]
        B2[OCR Engine]
        B3[Text Chunker]
        B4[ChunkMetadataExtractor]
        B5[SemanticLegalWrapper]
    end

    subgraph Classification["🎯 Capa de Clasificación"]
        C1[KelsenClassifier]
        C2[MetadataExtractor]
        C3[OrgFieldExtractor]
        C4[HierarchyExtractor]
    end

    subgraph Storage["💾 Capa de Almacenamiento"]
        D1[(ChromaDB)]
        D2[(FileInventory)]
        D3[(VersionStore)]
    end

    subgraph Search["🔍 Capa de Búsqueda"]
        E1[LegalRouter]
        E2[LegalPipeline]
        E3[OrgPipeline]
        E4[ParentChildRetriever]
        E5[CrossReferenceResolver]
        E6[CitationParser]
        E7[PromptBuilder]
    end

    subgraph Output["📤 Capa de Presentación"]
        F1[CLI con LLM Streaming]
        F2[Explore Command (7 modos)]
        F3[MCP Server]
        F4[JSON/Context Output]
    end

    A1 & A2 & A3 & A4 --> B1
    B1 --> B2
    B2 --> B3
    B3 --> B4
    B4 --> B5
    B5 --> C1
    C1 --> C2
    C2 --> C3
    C3 --> C4
    C4 --> D1
    C4 --> D2
    D1 --> E1
    E1 --> E2
    E1 --> E3
    E2 --> E4
    E3 --> E5
    E6 --> E5
    E4 & E5 --> E7
    E7 --> F1
    E7 --> F2
    E7 --> F3
    E7 --> F4
```

### Componentes Clave

| Componente | Archivo | Responsabilidad |
|------------|---------|-----------------|
| KelsenClassifier | `core/kelsen_classifier.py` | Clasificación en 6 niveles con patrones regex |
| ChunkMetadataExtractor | `parsers/chunk_metadata.py` | Extrae artículos, secciones, campos `org_*`, jerarquía |
| SemanticLegalWrapper | `parsers/chunk_metadata.py` | Envuelve chunks con contexto jerárquico |
| ChromaIndexer | `indexers/chroma_indexer.py` | Indexación con deduplicación MD5 + Semantic Wrapper |
| LegalRouter | `search/legal_router.py` | Detección de intención (5 tipos) y routing |
| ParentChildRetriever | `search/parent_child_retriever.py` | Expansión de artículo ±N vecinos |
| CrossReferenceResolver | `search/cross_reference_resolver.py` | Resolución de citas Base Legal |
| QueryRouter | `cli/commands/search_cmd.py:_detect_query_mode()` | Legal vs organizacional (legacy) |
| IntentDetector | `cli/commands/search_cmd.py:_detect_intent_modifiers()` | Detecta "no resumas", "cita la fuente" |
| PromptBuilder | `search/legal_router.py:build_prompt()` | Construye prompts por intención |
| ContextCapper | `cli/commands/search_cmd.py:_format_org_context()` | Límite 10K chars |
| LLMStream | `cli/commands/search_cmd.py:_LLMRender` | Streaming con paleta Sandra |
| ExploreCmd | `cli/commands/explore_cmd.py` | 7 modos de exploración estructurada |
| MCPServer | `mcp_server.py` | Herramientas MCP para opencode |

---

## 🔀 Enrutamiento Inteligente de Consultas

El sistema detecta automáticamente el tipo de consulta y enruta al pipeline correspondiente.

### Función: `_detect_query_mode(query: str) -> str`

**Pipeline Legal** (default):
- Detecta "Artículo X" → siempre legal
- Detecta "ley", "decreto", "constitución", "resolución", "tratado" → legal
- Consulta genérica → legal

**Pipeline Organizacional**:
- ≥2 keywords organizacionales → organizacional
- 1 keyword fuerte (departamento, gerencia, dirección, unidad, división, manual, lineamiento, instructivo) → organizacional
- 1 tipo de documento organizacional → organizacional

```python
# Ejemplos de detección
_detect_query_mode('Artículo 5 de la ley')              → 'legal'
_detect_query_mode('ley orgánica de seguridad social')  → 'legal'
_detect_query_mode('pensión de jubilación militar')     → 'legal'

_detect_query_mode('departamento de recursos humanos')  → 'organizational'
_detect_query_mode('manual de procedimientos')          → 'organizational'
_detect_query_mode('gerencia de operaciones')           → 'organizational'
_detect_query_mode('resumen del manual')                → 'organizational'
```

### Flujo de Decisión

```
Consulta del usuario
    ↓
¿Contiene "Artículo X"?
    ├── Sí → Pipeline Legal
    └── No → ¿Contiene ley/decreto/constitución/resolución/tratado?
                ├── Sí → Pipeline Legal
                └── No → Contar keywords organizacionales
                            ├── ≥2 keywords → Pipeline Organizacional
                            ├── 1 keyword fuerte → Pipeline Organizacional
                            ├── 1 tipo doc org → Pipeline Organizacional
                            └── Default → Pipeline Legal
```

---

## 🎯 Sistema de Modificadores de Intención

El sistema detecta frases naturales en la consulta del usuario y ajusta dinámicamente las instrucciones del LLM.

### Modificadores Disponibles

| Modificador | Frases de Detección | Efecto |
|-------------|---------------------|--------|
| `no_resumir` | "no resumas", "sin resumir", "contenido completo", "no abrevies", "no simplifiques" | Instruye al LLM a proporcionar contenido completo sin omitir información |
| `citar_fuentes` | "cita la fuente", "cita las fuentes", "de dónde", "referencia", "menciona la fuente" | Exige citar explícitamente artículos, capítulos, documentos |
| `detallado` | "detallado", "en detalle", "paso a paso", "minucioso" | Respuesta exhaustiva sin omitir información del contexto |

### Implementación

```python
_INTENT_MODIFIERS = {
    'no_resumir': [
        'no resumas', 'no resuma', 'sin resumir', 'sin resumen',
        'contenido completo', 'texto completo', 'todo el contenido',
        'no abrevies', 'no abrevie', 'no simplifiques', 'no simplifique',
    ],
    'citar_fuentes': [
        'cita la fuente', 'cita las fuentes', 'citar fuentes',
        'menciona la fuente', 'menciona las fuentes',
        'indica la fuente', 'indica las fuentes',
        'referencia', 'de donde', 'de dónde',
    ],
    'detallado': [
        'detallado', 'detallada', 'en detalle', 'de forma detallada',
        'paso a paso', 'punto por punto', 'minucioso',
    ],
}
```

### Construcción Dinámica del Prompt

```python
def _build_instruction_suffix(modifiers: list[str], is_org: bool = False) -> str:
    """Construye instrucciones adicionales basadas en modificadores detectados."""
    suffixes = []

    if 'no_resumir' in modifiers:
        suffixes.append(
            "IMPORTANTE: NO resumas. Proporciona el contenido completo y detallado "
            "del contexto sin omitir información relevante. Extiéndete en la respuesta."
        )

    if 'citar_fuentes' in modifiers:
        if is_org:
            suffixes.append(
                "CITA las fuentes explícitamente: nombre del documento/manual, "
                "unidad administrativa, sección y cualquier referencia identificable."
            )
        else:
            suffixes.append(
                "CITA las fuentes explícitamente: artículo, capítulo, ley, decreto "
                "y cualquier referencia identificable del contexto."
            )

    if suffixes:
        return "\n\nINSTRUCCIONES ADICIONALES:\n" + "\n".join(f"- {s}" for s in suffixes)
    return ""
```

---

## 📐 Gestión de Contexto LLM

Para evitar que el LLM trunque respuestas por límite de contexto, se implementan dos mecanismos:

### 1. Límite de Contexto Total: `_format_org_context()`

- **`max_total_chars = 10000`**: Límite duro de caracteres para todo el contexto
- Verificación acumulativa: si `current_chars + len(section_text) > max_total_chars`, trunca y marca `[contexto truncado]`
- Estructura jerárquica por documento con campos `org_*` primero, luego contenido

### 2. Límite de Chunks por Documento: `_group_by_document()`

- **`max_chunks_per_doc = 5`**: Máximo 5 chunks relevantes por documento
- Si hay `query_terms`, filtra chunks que contienen los términos de búsqueda
- Si no hay chunks relevantes por término, usa los primeros chunks disponibles
- Evita saturar el contexto con documentos que tienen muchos chunks

```python
def _group_by_document(results, collection, n_results=10,
                       query_terms=None, max_chunks_per_doc=5):
    """Agrupa resultados por documento y obtiene contexto relevante."""
    # ...
    if query_terms:
        relevant = [chunk for chunk in all_chunks
                    if any(term in chunk.text.lower() for term in query_terms)]
        if not relevant:
            relevant = all_chunks[:max_chunks_per_doc]
        else:
            relevant = relevant[:max_chunks_per_doc]
```

---

## 🔗 Parent-Child Retrieval (Expansión de Contexto)

### Concepto

Cuando se busca un artículo específico, el sistema puede expandir la respuesta incluyendo los artículos vecinos (anteriores y posteriores) para proporcionar contexto completo.

### Implementación: `ParentChildRetriever`

```python
class ParentChildRetriever:
    """Recupera contexto vecino de artículos (ventana deslizante)."""

    def __init__(self, collection, window_size: int = 2):
        # Ej: Art. 8 → trae Art. 6, 7, 9, 10 (window_size=2)
```

### Cómo Funciona

1. **Detección del artículo objetivo**: Extrae número de artículo del resultado de búsqueda
2. **Normalización**: Convierte "8º", "8°", "8ª" a entero (8) usando `normalize_article_number()`
3. **Búsqueda de vecinos**: Recorre todos los chunks del mismo documento
4. **Filtrado por distancia**: Selecciona artículos dentro de ±N posiciones
5. **Ordenamiento**: Antes (descendente) → Objetivo → Después (ascendente)

### Uso

```bash
# Expandir artículo 8 con ±2 vecinos
sandralc search "Artículo 8" -e 2

# Expandir artículo 80 con ±3 vecinos
sandralc search "Artículo 80" -e 3

# Explorador estructurado
sandralc explore article "8" -w 2
```

---

## ⚖️ Resolución de Citas Base Legal

### Concepto

Los manuales, instructivos y lineamientos contienen referencias a leyes y decretos de nivel superior (Base Legal). El sistema parsea estas citas y las resuelve buscando los chunks correspondientes en ChromaDB.

### Componentes

**`CitationParser`**: Extrae citas de texto
- Patrones para "Artículo X de la Ley Y"
- Detección de Gaceta Oficial N°
- Resolución de abreviaciones (LOAFSP, LOTTT, CRBV, etc.)

**`CrossReferenceResolver`**: Resuelve citas contra ChromaDB
- Búsqueda semántica por nombre de ley
- Filtrado por número de artículo
- Cache por documento para evitar re-procesamiento

### Leyes Conocidas

```python
_KNOWN_LAWS = [
    "Ley Orgánica de la Administración Financiera del Sector Público",
    "Ley Orgánica de la Administración Pública",
    "Ley Orgánica del Trabajo, los Trabajadores y las Trabajadoras",
    "Ley del Estatuto de la Función Pública",
    "Constitución de la República Bolivariana de Venezuela",
    # ... más leyes
]
```

### Uso

```bash
# Evaluar procedimiento con resolución automática
sandralc search "evalúa cumplimiento" -v

# Explorador
sandralc explore evaluate "procedimiento de jubilación"
```

---

## 🧭 LegalRouter - Enrutamiento Inteligente por Intención

### Tipos de Intención (`SearchIntent`)

| Intención | Detección | Estrategia |
|-----------|-----------|------------|
| `VALIDATION` | "evalúa", "cumple", "verifica", "conflicto", "requisito" | Multi-capa con resolución de citas |
| `PURE_LEGAL` | Default, búsqueda genérica | Semántica directa + contexto |
| `LISTING` | "lista", "todos los artículos", "índice" | Extracción estructurada |
| `ORGANIZATIONAL` | ≥2 keywords org | Búsqueda por metadata |
| `EXPLORATION` | "explora", "muéstrame artículos" | Navegación jerárquica |

### Prompts Adaptativos

Cada intención genera un prompt específico para el LLM:

- **VALIDATION**: "Evalúa si el procedimiento CUMPLE con la normativa..."
- **LISTING**: "Presenta la estructura del documento de forma organizada..."
- **ORGANIZATIONAL**: "Analiza los documentos organizacionales..."
- **EXPLORATION**: "Ayuda al usuario a explorar la estructura..."
- **PURE_LEGAL**: "Responde basándote ÚNICAMENTE en el contexto legal..."

---

## 🗺️ Document Explorer - 7 Modos de Navegación

### Comandos

| Comando | Descripción | Ejemplo |
|---------|-------------|---------|
| `explore docs` | Lista documentos indexados | `sandralc explore docs -j` |
| `explore articles` | Artículos ordenados numéricamente | `sandralc explore articles "Ley"` |
| `explore tree` | Jerarquía Ley→Título→Capítulo→Artículo | `sandralc explore tree` |
| `explore dept` | Búsqueda departamental + actividades | `sandralc explore dept "RRHH"` |
| `explore evaluate` | Evaluación con Base Legal resuelta | `sandralc explore evaluate "pensión"` |
| `explore article` | Contexto expandido ±N vecinos | `sandralc explore article "8" -w 2` |
| `explore manual` | Estructura de Manual/Instructivo | `sandralc explore manual "Normas"` |

### Extracción de Actividades

El comando `explore dept` extrae automáticamente actividades/funciones de los textos usando patrones verbales:

```python
verb_patterns = [
    r"(?:debe|deberá|tiene\s+que|es\s+responsable\s+de)\s+([^\n\.]{10,100})",
    r"(?:realizar|ejecutar|administrar|gestionar|controlar|supervisar)\s+([^\n\.]{10,100})",
]
```

---

## 📦 Semantic Legal Wrapper

### Concepto

Enriquece el texto de los chunks antes de generar embeddings, agregando contexto jerárquico completo:

```
LEY: Ley Orgánica de Seguridad Social | Título I: Disposiciones Fundamentales |
Capítulo I: Disposiciones Generales | NIVEL KELSEN: 2 - Ley Orgánica |
ARTÍCULO: 8º | TIPO: Ley Orgánica

CONTENIDO: Son familiares inmediatos calificados del personal militar...
```

### Aplicación Condicional

Solo se aplica si el documento tiene estructura jerárquica detectada:
- Tiene `title_desc` o `chapter_title`
- Tiene `article_title` o `mnp_tipo`

### Integración en Indexación

```python
# chroma_indexer.py
hierarchy = ChunkMetadataExtractor.extract_hierarchy(full_text)

if SemanticLegalWrapper.should_apply(chunk["metadata"]):
    chunk_text_for_embedding = SemanticLegalWrapper.wrap_chunk(
        chunk["text"], chunk["metadata"], hierarchy
    )

embedding = generate_vector(chunk_text_for_embedding)
```

---

## 🏢 Búsqueda Organizacional

### Pipeline Organizacional vs Legal

| Aspecto | Pipeline Legal | Pipeline Organizacional |
|---------|---------------|------------------------|
| Búsqueda | Semántica + Exacta (artículo) | Metadata-based en campos `org_*` |
| Resultados | Chunks individuales | Documentos agrupados |
| Contexto | `format_results_context()` | `_format_org_context()` |
| Prompt | `_build_llm_prompt()` | `_build_org_prompt()` |
| Campos | article_title, section_title | org_unidad_administrativa, org_asunto, etc. |

### Campos Organizacionales (`org_*`)

```python
_ORG_FIELDS = [
    'org_unidad_administrativa',  # Unidad o departamento
    'org_adscrita_a',             # Entidad de la cual depende
    'org_asunto',                 # Tema principal
    'org_objetivo_general',       # Propósito del documento
    'org_normas_generales',       # Reglas y normativas
    'org_alcance',                # Ámbito de aplicación
    'org_destinatarios',          # A quién va dirigido
    'org_base_legal',             # Fundamento jurídico
]
```

### Extracción de Campos Organizacionales

Los campos se extraen en dos niveles:

1. **Nivel documento** (`parsers/chunk_metadata.py:_extract_org_fields()`):
   - Patrones regex para cada campo (`UNIDAD ADMINISTRATIVA:`, `ASUNTO:`, etc.)
   - Se aplican al texto completo del documento una sola vez
   - Se asignan al primer chunk del documento

2. **Nivel chunk** (`indexers/chroma_indexer.py`):
   - Cada chunk almacena los campos `org_*` en metadatos de ChromaDB
   - Permite búsqueda por metadata: `collection.get(where={'org_unidad_administrativa': {'$contains': 'RRHH'}})`

### Flujo de Búsqueda Organizacional

```
Consulta: "departamento de recursos humanos"
    ↓
_detect_query_mode() → 'organizational'
    ↓
_search_organizational()
    - Extrae términos: ['departamento', 'recursos', 'humanos']
    - Obtiene documentos MANUAL, LINEAMIENTO, INSTRUCTIVO, NORMATIVA
    - Filtra en Python por coincidencia en campos org_*
    - Score: +20 por término en campo org_*, +5 por término en texto
    ↓
_group_by_document()
    - Agrupa por document_id
    - Obtiene hasta max_chunks_per_doc=5 chunks relevantes
    ↓
_format_org_context()
    - Estructura: DOCUMENTO → org_fields → CONTENIDO
    - Límite: max_total_chars=10000
    ↓
_build_org_prompt()
    - Prompt con instrucciones adaptativas (si hay modificadores)
    ↓
LLM Response (streaming con paleta Sandra)
```

---

## 🤖 LLM Multi-Provider

### Detección Automática de Provider

```python
def _detect_provider(model: str) -> str:
    if ':' in model:        # gemma3:4b, llama3.2:3b
        return 'ollama'
    if model.startswith('gemini'):
        return 'gemini'
    return 'gemini'         # Default
```

### Providers Soportados

| Provider | Modelos Ejemplo | Configuración |
|----------|----------------|---------------|
| Google Gemini | `gemini-2.5-flash`, `gemini-pro` | `GEMINI_API_KEY` |
| Ollama (local) | `gemma3:4b`, `llama3.2:3b`, `mistral:7b` | `OLLAMA_HOST` (default: `http://localhost:11434`) |

### Configuración de Modelos

```bash
# Modelo por defecto
export MODEL_LEGAL_LLM_MODEL=gemini-2.5-flash

# Override por comando
model-legal search "pensión" -a -t gemma3:4b          # Ollama
model-legal search "pensión" -a -t gemini-2.5-flash   # Gemini
```

### Streaming con Thinking Tags

El sistema detecta y maneja tags de razonamiento de modelos como DeepSeek o QwQ:

```python
_THINKING_OPEN = '<think>'
_THINKING_CLOSE = '</think>'

# Si el modelo genera thinking, se muestra en estilo "dim" y se separa de la respuesta
```

---

## 🎨 Streaming con Paleta Sandra

### Clase `_LLMRender`

Streaming LLM con resaltado de Markdown y colores del ecosistema Sandra:

| Elemento | Color Sandra | Estilo |
|----------|-------------|--------|
| Título H1 | `#00BCD4` (Secundario) | **Bold + Underline** |
| Título H2 | `#00BCD4` (Secundario) | Underline |
| Título H3 | `#80DEEA` | Normal |
| Código inline | `#FF9800` (Advertencia) | Monospace |
| Bloque de código | `#FF9800` (Advertencia) | — código — |
| Texto bold | `#E8E8E8` | **Bold** |
| Links | `#64B5F6` | Normal |
| Listas | `#4CAF93` (Éxito) | • item |
| Separadores | `#2A2A3E` | ━━━━━━━━━ |
| Thinking | `#9878C8` | Dim/Italic |

### Paleta de Colores

```python
class _Color:
    PRIMARIO    = '#1A237E'   # Azul oscuro
    SECUNDARIO  = '#00BCD4'   # Cyan
    EXITO       = '#4CAF93'   # Verde
    ADVERTENCIA = '#FF9800'   # Naranja
    ERROR       = '#F44336'   # Rojo
    TEXTO       = '#E8E8E8'   # Gris claro
    DIM         = '#888888'   # Gris dim
```

---

## 📡 Servidor MCP

El servidor MCP expone herramientas de búsqueda para `opencode` y otros clientes MCP compatibles.

### Herramientas Disponibles

#### `search_legal(query, n_results, kelsen_level, model)`

Búsqueda semántica con respuesta LLM opcional.

```json
// Request
{
  "query": "pensión militar",
  "n_results": 5,
  "kelsen_level": "leyes",
  "model": "gemini-2.5-flash"
}

// Response
{
  "query": "pensión militar",
  "total_results": 3,
  "results": [...],
  "answer": "La pensión militar está regulada por...",
  "model": "gemini-2.5-flash",
  "provider": "gemini"
}
```

#### `get_article(article_number, source_file)`

Búsqueda exacta por número de artículo.

#### `get_kelsen_stats()`

Estadísticas de documentos indexados por nivel Kelsen.

#### `list_documents()`

Lista todos los documentos fuente indexados en ChromaDB.

---

## 🛠️ Instalación

### Requisitos del Sistema

```yaml
Hardware Mínimo:
  CPU: 2 cores (4 recomendados)
  RAM: 4 GB (8 GB recomendados)
  Disco: 10 GB libres
  Red: Conexión a internet para embeddings

Software:
  Python: 3.14 o superior
  Docker: 20.10+ (para ChromaDB)
  Tesseract: 4.1+ (para OCR)
```

### Paso a Paso

```bash
# 1. Clonar repositorio
git clone https://github.com/code-epic/sandralc.git
cd sandralc

# 2. Crear entorno virtual
python3.14 -m venv .venv
source .venv/bin/activate

# 3. Instalar dependencias
pip install -e ".[dev]"

# 4. Instalar Tesseract OCR (macOS)
brew install tesseract tesseract-lang

# 5. Iniciar ChromaDB
docker run -d -p 8200:8000 chromadb/chroma:latest

# 6. Configurar variables de entorno
cp .env.example .env
# Editar .env con GEMINI_API_KEY, etc.

# 7. Verificar instalación
model-legal --help
```

### Variables de Entorno Completas

```env
# ============================================
# CHROMADB
# ============================================
MODEL_LEGAL_CHROMA_HOST=localhost
MODEL_LEGAL_CHROMA_PORT=8200
MODEL_LEGAL_COLLECTION=documentos_legales

# ============================================
# LLM
# ============================================
MODEL_LEGAL_LLM_MODEL=gemini-2.5-flash
GEMINI_API_KEY=tu-api-key-aqui
OLLAMA_HOST=http://localhost:11434
MODEL_LEGAL_PLAIN_OUTPUT=false

# ============================================
# EMBEDDINGS
# ============================================
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# ============================================
# OCR
# ============================================
TESSERACT_CMD=/usr/local/bin/tesseract
TESSERACT_LANG=spa
```

---

## 💻 Uso del CLI

### Comando: `search`

```bash
model-legal search [OPTIONS] QUERY
```

#### Opciones

| Opción | Corto | Descripción |
|--------|-------|-------------|
| `--level` | `-l` | Filtrar por nivel Kelsen: constitucion, tratados, leyes, decretos, resoluciones, actos |
| `--institution` | `-i` | Filtrar por institución (IPSFA, BDV, SENIAT, etc.) |
| `--vigency` | | Estado: vigente, derogada, todas |
| `--n-results` | `-n` | Número de resultados (default: 10) |
| `--answer` | `-a` | Generar respuesta con LLM |
| `--model` | `-t` | Modelo LLM: gemini-2.5-flash (default), gemma3:4b (ollama) |
| `--json` | `-j` | Salida JSON programática |
| `--context` | `-c` | Solo contexto para LLM externo |
| `--quiet` | `-q` | Sin output decorativo |
| `--plain` | `-p` | Texto plano sin marco visual |
| `--logs` | | Mostrar tabla de resultados |

### Ejemplos Completos

```bash
# Búsqueda legal con respuesta Gemini
model-legal search "jubilación militar FANB" -a

# Búsqueda organizacional automática
model-legal search "departamento de contabilidad" -a

# Con modelo local Ollama
model-legal search "Artículo 8 de la ley negro primero" -a -t gemma3:4b

# Con modificadores de intención
model-legal search "Artículo 8" -a "no resumas y cita la fuente"

# Salida JSON para integración
model-legal search "IPSFA pensiones" -j

# Solo contexto para LLM externo
model-legal search "manual de procedimientos" -c

# Modo silencioso + JSON (para scripts)
model-legal search "presupuesto" -q -j

# Con filtro de nivel Kelsen
model-legal search "seguridad social" --level leyes --vigency vigente

# Con filtro de institución
model-legal search "beneficios" --institution IPSFA -a
```

---

## 📊 Especificaciones Técnicas

### Rendimiento

| Métrica | Valor | Condiciones |
|---------|-------|-------------|
| Tiempo de indexación | ~2-5 seg/página | PDF nativo |
| Tiempo de indexación (OCR) | ~10-15 seg/página | PDF escaneado |
| Búsqueda semántica | <500ms | Colección < 10k docs |
| Embeddings por segundo | ~50 docs | Batch size 32, CPU |
| Memoria base | ~500MB | Sin modelos cargados |

### Límites de Contexto

| Parámetro | Valor | Propósito |
|-----------|-------|-----------|
| `max_total_chars` | 10,000 | Límite total de contexto para LLM |
| `max_chunks_per_doc` | 5 | Máximo chunks relevantes por documento |
| `n_results * 2` | 20 | Documentos candidatos iniciales |
| `max_output_tokens` | 800 | Límite de generación del LLM |

### Esquema de Embeddings

```yaml
Modelo: sentence-transformers/all-MiniLM-L6-v2
Dimensiones: 384
Normalización: L2
Longitud máxima: 512 tokens
Dispositivo: CPU (CUDA opcional)
```

### Metadatos ChromaDB

Cada chunk almacena:

```python
{
    'document_id': str,
    'chunk_id': str,
    'source_file': str,
    'kelsen_level': str,
    'document_type': str,
    'article_title': str,
    'category_title': str,
    'section_title': str,
    'page_number': int,
    'is_preamble': bool,
    # Campos organizacionales
    'org_unidad_administrativa': str,
    'org_adscrita_a': str,
    'org_asunto': str,
    'org_objetivo_general': str,
    'org_normas_generales': str,
    'org_parrafo': str,
    'org_alcance': str,
    'org_destinatarios': str,
    'org_base_legal': str,
}
```

---

## 🧪 Testing

### Suite de Tests

56 tests unitarios cubriendo:

| Categoría | Tests | Cobertura |
|-----------|-------|-----------|
| Detección de modo de consulta | 21 | Legal vs organizacional |
| Detección de modificadores | 13 | no_resumir, citar_fuentes, detallado |
| Construcción de sufijos | 7 | Instrucciones dinámicas |
| Extracción de términos | 5 | Stop words, sustantivos |
| Construcción de prompts | 4 | Legal y organizacional |
| Detección de provider | 5 | Gemini, Ollama, default |

### Ejecutar Tests

```bash
# Todos los tests
pytest tests/test_search.py -v

# Con cobertura
pytest tests/test_search.py -v --cov=cli.commands.search_cmd

# Test específico
pytest tests/test_search.py -v -k test_ley_prioridad_sobre_org
```

### Ejemplo de Test

```python
def test_ley_prioridad_sobre_org(self):
    """Si menciona ley y keyword org, debe prevalecer legal."""
    assert _detect_query_mode('ley del departamento de educación') == 'legal'

def test_multiples_modificadores(self):
    mods = _detect_intent_modifiers('no resumas y cita la fuente')
    assert 'no_resumir' in mods
    assert 'citar_fuentes' in mods
```

---

## 📂 Estructura de Archivos

```
sandralc/
├── cli/
│   └── commands/
│       ├── search_cmd.py          # Enrutamiento, intents, LLM streaming + expand/validate
│       ├── explore_cmd.py         # 7 modos de exploración estructurada (~650 líneas)
│       ├── index_cmd.py
│       ├── stats_cmd.py
│       └── version_cmd.py
├── core/
│   ├── kelsen_classifier.py       # Clasificación 6 niveles (444 líneas)
│   ├── metadata_schema.py         # Esquema de metadatos + ParteOrganizacional (380 líneas)
│   ├── file_inventory.py          # Inventario de archivos (deduplicación MD5)
│   └── utils.py                   # Utilidades (MD5, embeddings)
├── parsers/
│   ├── chunk_metadata.py          # Extractor metadata + SemanticLegalWrapper (~580 líneas)
│   ├── parser_factory.py          # Factory de parsers multi-formato
│   └── [pdf, docx, text, csv, image]_parser.py
├── extractors/
│   └── [ley, decreto, circular, manual, gaceta, sentencia]_extractor.py
├── indexers/
│   └── chroma_indexer.py          # Indexación con SemanticLegalWrapper integrado
├── search/
│   ├── kelsen_searcher.py         # Buscador con filtros Kelsen
│   ├── search_filters.py          # KelsenLevel enum, SearchFilters
│   ├── legal_router.py            # Enrutamiento inteligente por intención (~250 líneas)
│   ├── parent_child_retriever.py  # Expansión de contexto ±N artículos (~160 líneas)
│   └── cross_reference_resolver.py # Resolución de citas Base Legal (~280 líneas)
├── tests/
│   └── test_search.py             # 56 tests unitarios
├── config/
│   ├── kelsen_config.yaml         # Configuración de niveles Kelsen
│   └── institutions.json          # Catálogo de instituciones
├── mcp_server.py                  # Servidor MCP (359 líneas)
├── pyproject.toml                 # Configuración del proyecto
├── sandralc.spec                  # Configuración PyInstaller (con nuevos módulos)
├── .gitignore                     # Excluye .venv, documents, temp, etc.
└── README.md / README_DETALLADO.md
```

---

## 🐛 Solución de Problemas

### Error: "ChromaDB connection refused"

```bash
docker ps | grep chromadb
docker start chromadb
```

### Error: "GEMINI_API_KEY no configurada"

```bash
export GEMINI_API_KEY=tu-api-key
# O en .env
```

### Error: "No se encontraron resultados"

1. Verificar que ChromaDB tenga documentos indexados: `model-legal stats`
2. Usar `-c` para ver el contexto raw: `model-legal search "query" -c`
3. Verificar que los documentos tengan los campos `org_*` si es consulta organizacional

### LLM trunca respuestas

- El contexto está limitado a 10K chars por diseño
- Usar "no resumas" para instruir al LLM a extenderse
- Si el contexto es insuficiente, el LLM lo indicará

---

## 🤝 Contribuir

### Guías de Contribución

1. Fork el repositorio
2. Crea una rama (`git checkout -b feature/nueva-funcionalidad`)
3. Commit tus cambios (`git commit -am 'Agregar nueva funcionalidad'`)
4. Push a la rama (`git push origin feature/nueva-funcionalidad`)
5. Abre un Pull Request

### Estándares de Código

```bash
# Formatear código
black .

# Linting
ruff check .

# Type checking
mypy .

# Ejecutar tests
pytest tests/test_search.py -v
```

### Agregar Nuevos Modificadores

1. Agregar patrones a `_INTENT_MODIFIERS` en `cli/commands/search_cmd.py`
2. Agregar lógica de sufijo en `_build_instruction_suffix()`
3. Agregar tests en `tests/test_search.py`

### Agregar Nuevos Campos Organizacionales

1. Agregar patrón regex a `_ORG_PATTERNS` en `parsers/chunk_metadata.py`
2. Agregar campo a `ParteOrganizacional` en `core/metadata_schema.py`
3. Agregar campo a `_ORG_FIELDS` en `cli/commands/search_cmd.py`
4. Actualizar `_format_org_context()` para mostrar el nuevo campo

### Agregar Nuevos Modos de Exploración

1. Crear función `_explore_<modo>()` en `cli/commands/explore_cmd.py`
2. Agregar sub-comando con `@explore.command(name="<modo>")`
3. Registrar en `cli/main.py` (automático al importar explore)
4. Actualizar documentación en README

### Agregar Nuevas Intenciones al LegalRouter

1. Agregar valor a `SearchIntent` enum en `search/legal_router.py`
2. Agregar patrones de detección en `detect_intent()`
3. Implementar `_build_<intention>_prompt()`
4. Agregar lógica en `build_prompt()`

---

## 📝 Licencia

MIT License - ver [LICENSE](LICENSE) para más detalles.

---

## 👥 Autores

**Code Epic Technologies** - Sandra Ecosystem
- Arquitectura: Carlos Peña
- Desarrollo: Equipo Sandra AI (Eira, Odin, Valquiria)

---

<div align="center">
  <sub>Built with ❤️ for the Venezuelan legal system</sub>
  <br>
  <sub>Part of the <a href="https://code-epic.com">Sandra Ecosystem</a></sub>
</div>
