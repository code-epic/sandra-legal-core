# Sandra Legal Core (SLC) v0.3.0

Sistema de Gestión Documental Legal con IA basado en la **Pirámide de Kelsen** con búsqueda semántica, LLM multi-provider, enrutamiento inteligente de consultas y exploración estructurada de documentos.

## 🏛️ Jerarquía Normativa (Pirámide de Kelsen)

```
        Nivel 1: Constitución
                 ↓
      Nivel 2: Tratados Internacionales
                 ↓
          Nivel 3: Leyes Orgánicas/Ordinarias
                 ↓
       Nivel 4: Decretos y Providencias
                 ↓
          Nivel 5: Resoluciones / Manuales / Instructivos
                 ↓
      Nivel 6: Actos Administrativos Individuales
```

## ✨ Características

- **📊 Clasificación automática** por nivel Kelsen (6 niveles)
- **🔍 Búsqueda híbrida**: exacta (por artículo) + semántica (embeddings)
- **🧠 Enrutamiento inteligente**: detecta automáticamente consultas de validación, legales, organizacionales y exploración
- **🎯 Modificadores de intención**: "no resumas", "cita la fuente", "detallado" — ajustan dinámicamente el prompt del LLM
- **📖 Parent-Child Retrieval**: expande artículos con contexto de vecinos (±N artículos anteriores y posteriores)
- **🔗 Resolución de citas Base Legal**: conecta manuales/instructivos con leyes y decretos de nivel superior
- **🗺️ Explorador estructurado**: 7 modos de navegación (docs, articles, tree, dept, evaluate, article, manual)
- **📄 Soporte multi-formato**: PDF, DOCX, TXT, MD, CSV, imágenes (OCR)
- **🏢 Metadatos organizacionales**: extrae unidad administrativa, alcance, destinatarios, base legal de manuales e instructivos
- **🏛️ Instituciones pre-configuradas**: IPSFA, BDV, SENIAT, FANB, MPPD, TSJ, AN, CGR, MP, BANFANB, SAIME, IVSS
- **📋 Códigos MNP**: Soporte para patrones `XX-XX-X-XX-X` (e.g., `IN-PA-P-13-0`)
- **🔄 Gestión de versiones**: Seguimiento de reformas y derogaciones
- **📰 Descomposición de Gacetas**: Extrae normas individuales de Gacetas Oficiales
- **🤖 LLM multi-provider**: Google Gemini (cloud) y Ollama (local) con detección automática
- **📡 Servidor MCP**: Expone herramientas de búsqueda para opencode y otros clientes MCP
- **🎨 Streaming coloreado**: Respuestas LLM con paleta Sandra y parsing incremental de Markdown
- **⚡ Contexto optimizado**: Límite de 10K chars para evitar truncamiento del LLM
- **📦 Semantic Legal Wrapper**: Enriquece embeddings con jerarquía completa (Ley → Título → Capítulo → Artículo)

## 🚀 Instalación

### Desde Binario (Recomendado)

#### Homebrew (macOS)

```bash
brew tap code-epic/sandra
brew install sandralc

# Verificar instalación
sandralc --version
slc --version
```

#### Linux (CentOS 8/9)

```bash
# Descargar binario
curl -LO https://github.com/code-epic/sandra-legal-core/releases/latest/download/sandralc-v0.2.0-linux-centos9-x86_64.tar.gz
tar xzf sandralc-v0.2.0-linux-centos9-x86_64.tar.gz
sudo mv sandralc /opt/sandralc
sudo ln -s /opt/sandralc/sandralc /usr/local/bin/sandralc
sudo ln -s /opt/sandralc/sandralc /usr/local/bin/slc
```

### Desde Fuente

```bash
# Clonar repositorio
git clone https://github.com/code-epic/sandra-legal-core.git
cd sandra-legal-core

# Instalar dependencias
pip install -e ".[dev]"

# O con UV (recomendado)
uv sync
```

### Requisitos Adicionales

```bash
# Tesseract OCR (macOS)
brew install tesseract tesseract-lang

# Tesseract OCR (Ubuntu/Debian)
sudo apt-get install tesseract-ocr tesseract-ocr-spa

# ChromaDB (Docker)
docker run -d -p 8200:8000 chromadb/chroma:latest
```

## 📖 Uso

### Indexar Documentos

```bash
# Indexar un archivo
sandralc index ./documentos/ley.pdf

# Indexar directorio recursivamente
sandralc index ./biblioteca/ --recursive

# Reiniciar e indexar
sandralc index ./biblioteca/ --reset
```

### Buscar Documentos

```bash
# Búsqueda legal simple
sandralc search "jubilación militar"

# Búsqueda con respuesta LLM (Gemini)
sandralc search "pensión militar" -a
sandralc search "pensión militar" -a -t gemini-2.5-flash

# Búsqueda con modelo local (Ollama)
sandralc search "pensión militar" -a -t gemma3:4b

# Filtrar por nivel Kelsen
sandralc search "presupuesto" --level leyes
sandralc search "reglamento" --level decretos

# Filtrar por institución
sandralc search "beneficio" --institution IPSFA

# Combinar filtros
sandralc search "pensión" --level leyes --vigency vigente

# Buscar por código MNP
sandralc search "procedimiento" --mnp IN-PA-P-13-0

# Salida JSON (para integración programática)
sandralc search "IPSFA" -j

# Solo contexto (para LLM externo)
sandralc search "IPSFA" -c

# Modo silencioso + JSON
sandralc search "pensión" -q -j

# Texto plano sin marco visual
sandralc search "pensión" -p

# Expandir artículo con contexto de vecinos (±2 artículos)
sandralc search "Artículo 8" -e 2
sandralc search "Artículo 80" -e 3

# Validar procedimiento con resolución de Base Legal
sandralc search "evalúa cumplimiento del procedimiento" -v
sandralc search "verifica requisitos de pensión" -v
```

### Explorador Estructurado

El comando `explore` ofrece 7 modos de navegación jerárquica:

```bash
# A) Lista documentos indexados con metadata
sandralc explore docs
sandralc explore docs -j                    # Salida JSON

# B) Lista artículos de un documento (orden numérico)
sandralc explore articles
sandralc explore articles "Ley-Negro"
sandralc explore articles -j                # Salida JSON

# C) Muestra jerarquía completa (Ley → Título → Capítulo → Artículo)
sandralc explore tree
sandralc explore tree "Ley-Negro"

# D) Busca departamento/gerencia con actividades extraídas
sandralc explore dept "Departamento de Recursos Humanos"
sandralc explore dept "Gerencia de Planificación" -j

# E) Evalúa procedimiento resolviendo Base Legal
sandralc explore evaluate "procedimiento de jubilación"
sandralc explore evaluate "requisitos de pensión" -j

# F) Contexto expandido de artículo (±N vecinos)
sandralc explore article "8"
sandralc explore article "80" -w 3          # Ventana de ±3 artículos

# G) Extrae estructura de Manual/Instructivo
sandralc explore manual
sandralc explore manual "Manual-Normas" -j
```

### Consultas Organizacionales

El sistema detecta automáticamente cuando buscas sobre manuales, lineamientos o instructivos:

```bash
# Detecta modo organizacional automáticamente
sandralc search "departamento de recursos humanos" -a
sandralc search "manual de procedimientos" -a
sandralc search "gerencia de operaciones" -a
sandralc search "unidad administrativa de auditoría" -a
```

### Modificadores de Intención

Puedes ajustar cómo el LLM responde usando frases naturales:

```bash
# Respuesta completa sin resumir
sandralc search "Artículo 8" -a "no resumas"
sandralc search "Artículo 8" -a "sin resumir"
sandralc search "Artículo 8" -a "contenido completo"

# Citar fuentes explícitamente
sandralc search "pensión" -a "cita la fuente"
sandralc search "pensión" -a "de dónde"

# Respuesta detallada
sandralc search "procedimiento" -a "detallado"
sandralc search "procedimiento" -a "paso a paso"

# Combinar modificadores
sandralc search "Artículo 8" -a "no resumas y cita la fuente"
```

### Servidor MCP

```bash
# Iniciar servidor MCP para opencode
sandralc serve
```

Herramientas MCP disponibles:
- `search_legal` — Búsqueda semántica con respuesta LLM opcional
- `get_article` — Búsqueda exacta por número de artículo
- `get_kelsen_stats` — Estadísticas por nivel Kelsen
- `list_documents` — Lista todos los documentos indexados

### Gestión de Versiones

```bash
# Ver historial
sandralc versions ley_12345

# Comparar versiones
sandralc compare ley_12345 v1 v2
```

### Estadísticas

```bash
sandralc stats
sandralc stats --json-output
```

## 🏗️ Arquitectura

```
sandra-legal-core/
├── core/                    # Núcleo del sistema
│   ├── kelsen_classifier.py    # Clasificador jerárquico 6 niveles
│   ├── metadata_schema.py      # Esquema de metadatos + ParteOrganizacional
│   ├── file_inventory.py       # Inventario de archivos (deduplicación MD5)
│   └── utils.py                # Utilidades (MD5, embeddings)
├── parsers/                 # Parsers multi-formato
│   ├── base_parser.py
│   ├── pdf_parser.py
│   ├── docx_parser.py
│   ├── text_parser.py
│   ├── csv_parser.py
│   ├── image_parser.py
│   ├── parser_factory.py
│   └── chunk_metadata.py     # Extractor de metadata + SemanticLegalWrapper
├── extractors/              # Extractores de metadatos
│   ├── base_extractor.py
│   ├── ley_extractor.py
│   ├── decreto_extractor.py
│   ├── circular_extractor.py
│   ├── manual_extractor.py
│   ├── gaceta_extractor.py
│   └── sentencia_extractor.py
├── indexers/                # Indexación en ChromaDB
│   ├── chroma_indexer.py     # Integra SemanticLegalWrapper en embeddings
│   └── version_store.py
├── search/                  # Motor de búsqueda mejorado
│   ├── kelsen_searcher.py        # Buscador con filtros Kelsen
│   ├── search_filters.py         # KelsenLevel enum, SearchFilters
│   ├── legal_router.py           # Enrutamiento inteligente por intención
│   ├── parent_child_retriever.py # Expansión de contexto ±N artículos
│   └── cross_reference_resolver.py # Resolución de citas Base Legal
├── cli/                     # Interfaz de línea de comandos
│   ├── main.py
│   └── commands/
│       ├── search_cmd.py         # Integración LegalRouter + Parent-Child
│       ├── index_cmd.py
│       ├── stats_cmd.py
│       ├── version_cmd.py
│       └── explore_cmd.py        # 7 modos de exploración estructurada
├── config/                  # Configuración
│   ├── kelsen_config.yaml
│   └── institutions.json
├── tests/                   # Tests unitarios
│   └── test_search.py        # 56 tests: routing, intents, prompts, providers
├── mcp_server.py            # Servidor MCP para opencode
├── sandralc.spec            # Configuración PyInstaller
└── pyproject.toml           # Configuración del proyecto
```

## 📦 Binarios y Releases

Los binarios se generan automáticamente al crear un tag:

```bash
# Crear release
git tag v0.2.0
git push origin v0.2.0
```

Esto dispara GitHub Actions que compila para:
- **Linux CentOS 8** (x86_64)
- **Linux CentOS 9** (x86_64)
- **macOS Intel** (amd64)
- **macOS Apple Silicon** (arm64)

## 🧪 Testing

```bash
# Ejecutar todos los tests
pytest

# Con cobertura
pytest --cov=sandra-legal-core --cov-report=html

# Tests específicos
pytest tests/test_search.py -v
```

## 🔧 Configuración

### Variables de Entorno

```bash
# ChromaDB
export SLC_CHROMA_HOST=localhost
export SLC_CHROMA_PORT=8200
export SLC_COLLECTION=documentos_legales

# LLM
export SLC_LLM_MODEL=gemini-2.5-flash
export GEMINI_API_KEY=tu-api-key
export OLLAMA_HOST=http://localhost:11434

# Embeddings
export EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# OCR
export TESSERACT_CMD=/usr/local/bin/tesseract

# Output
export SLC_PLAIN_OUTPUT=false
```

## 📊 Performance

- **Embeddings**: 384 dimensiones (all-MiniLM-L6-v2) con Semantic Legal Wrapper opcional
- **Contexto LLM**: Máximo 10,000 chars para evitar truncamiento
- **Chunks por documento**: Máximo 5 relevantes para mantener contexto manejable
- **Parent-Child Retrieval**: Ventana configurable ±N artículos (default: 2)
- **Resolución de citas**: Cache por documento para evitar re-procesamiento
- **OCR**: Fallback automático cuando texto < 200 caracteres
- **Batch processing**: Soporte para indexación masiva

## 🤝 Contribuir

1. Fork el repositorio
2. Crea una rama (`git checkout -b feature/nueva-funcionalidad`)
3. Commit tus cambios (`git commit -am 'Agregar funcionalidad'`)
4. Push a la rama (`git push origin feature/nueva-funcionalidad`)
5. Abre un Pull Request

## 📝 Licencia

MIT License - ver [LICENSE](LICENSE) para más detalles.

## 👥 Autor

**Code Epic Technologies** - Sandra Ecosystem

---

<p align="center">
  <sub>Built with ❤️ for the Venezuelan legal system</sub>
</p>
