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
transformers_data = collect_data_files('sentence_transformers', include_py_files=True)
mcp_data = collect_data_files('mcp', include_py_files=True)

a = Analysis(
    ['model_legal.py'],
    pathex=[],
    binaries=[],
    datas=[
        *chroma_data,
        *transformers_data,
        *mcp_data,
    ],
    hiddenimports=[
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
        'distutils',
        'distutils.util',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'scipy',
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
