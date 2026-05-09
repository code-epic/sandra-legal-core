# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for Sandra Legal Core (sandralc)

Build: pyinstaller sandralc.spec
"""
import sys
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules, collect_data_files

block_cipher = None

# Collect all dependencies
chroma_data = collect_data_files('chromadb', include_py_files=True)
sentence_transformers_all = collect_all('sentence_transformers')
mcp_data = collect_data_files('mcp', include_py_files=True)

# Collect all pkg_resources and setuptools submodules
pkg_resources_submodules = collect_submodules('pkg_resources')
setuptools_submodules = collect_submodules('setuptools')

a = Analysis(
    ['sandralc.py'],
    pathex=['.'],
    binaries=[
        *sentence_transformers_all[1],  # binaries
    ],
    datas=[
        *chroma_data,
        *sentence_transformers_all[0],  # datas
        *mcp_data,
        ('config/kelsen_config.yaml', 'config'),
        ('config/institutions.json', 'config'),
    ],
    hiddenimports=[
        # Local modules
        'cli',
        'cli.main',
        'cli.commands',
        'cli.commands.index_cmd',
        'cli.commands.search_cmd',
        'cli.commands.stats_cmd',
        'cli.commands.version_cmd',
        'cli.commands.explore_cmd',
        'extractors',
        'extractors.base_extractor',
        'extractors.ley_extractor',
        'extractors.decreto_extractor',
        'extractors.circular_extractor',
        'extractors.manual_extractor',
        'extractors.gaceta_extractor',
        'extractors.sentencia_extractor',
        'parsers',
        'parsers.base_parser',
        'parsers.pdf_parser',
        'parsers.docx_parser',
        'parsers.text_parser',
        'parsers.image_parser',
        'parsers.csv_parser',
        'parsers.parser_factory',
        'parsers.chunk_metadata',
        'indexers',
        'indexers.chroma_indexer',
        'indexers.version_store',
        'search',
        'search.kelsen_searcher',
        'search.search_filters',
        'search.legal_router',
        'search.parent_child_retriever',
        'search.cross_reference_resolver',
        'core',
        'core.kelsen_classifier',
        'core.metadata_schema',
        'core.file_inventory',
        'core.utils',
        # sentence_transformers full
        *sentence_transformers_all[2],  # pure modules
        # pytesseract
        'pytesseract',
        # scipy (required by sentence_transformers)
        'scipy',
        'scipy.spatial',
        'scipy.spatial.distance',
        # pkg_resources and setuptools
        *pkg_resources_submodules,
        *setuptools_submodules,
        # chromadb
        'chromadb',
        'chromadb.api',
        'chromadb.api.models.Collection',
        'chromadb.config',
        'chromadb.db',
        'chromadb.db.impl.sqlite',
        'chromadb.telemetry',
        'chromadb.utils.embedding_functions',
        'chromadb.types',
        'chromadb.api.segment',
        'chromadb.segment',
        'chromadb.segment.impl.metadata.sqlite',
        'chromadb.segment.impl.vector.local_persistent_hnsw',
        # hnswlib
        'hnswlib',
        # sentence-transformers
        'sentence_transformers',
        'sentence_transformers.SentenceTransformer',
        'sentence_transformers.models',
        'sentence_transformers.util',
        # transformers
        'transformers',
        'transformers.models',
        'transformers.models.auto',
        'transformers.tokenization_utils',
        # PyMuPDF
        'fitz',
        'pymupdf',
        # MCP
        'mcp',
        'mcp.server',
        'mcp.server.stdio',
        'mcp.types',
        # google-generativeai
        'google.generativeai',
        'google.generativeai.types',
        # Standard library that might be missed
        'sqlite3',
        'sqlite3.dbapi2',
        'multiprocessing',
        'concurrent.futures',
        'importlib.metadata',
        'pkg_resources',
        'pkg_resources.extern',
        'distutils',
        'distutils.util',
        # jaraco (required by pkg_resources)
        'jaraco',
        'jaraco.functools',
        'jaraco.context',
        'jaraco.collections',
        'jaraco.text',
        # platformdirs (required by pkg_resources)
        'platformdirs',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'jupyter',
        'notebook',
        'IPython',
        'pytest',
        'setuptools',
        'distutils',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='sandralc',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='sandralc',
)
