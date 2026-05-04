#!/usr/bin/env python3
"""
model.legal - Sistema de Gestión Documental Legal Jerárquica

Punto de entrada principal para el CLI.
"""
from __future__ import annotations

import warnings
warnings.filterwarnings('ignore')

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from cli.main import cli

if __name__ == '__main__':
    cli()
