"""
Search Command - Búsqueda jerárquica de documentos con modelo LLM multi-provider
Soporta Gemini (cloud) y Ollama (local) con detección automática.

Providers detectados:
  - Modelos con ':' (ej: gemma3:4b) → Ollama
  - Modelos gemini-* → Google Gemini
  - Default → gemini-2.5-flash
"""

from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")

import os
import re
import sys
import json as _json
import logging
import threading
import time
from pathlib import Path
from typing import List, Optional, Dict, Any

import click
from rich.console import Console
from rich.table import Table

import chromadb
from chromadb.config import Settings

from core.utils import generate_vector

from search.legal_router import LegalRouter, SearchIntent
from search.parent_child_retriever import ParentChildRetriever
from search.cross_reference_resolver import CrossReferenceResolver

# Cargar variables de entorno desde .env
try:
    from dotenv import load_dotenv

    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
except ImportError:
    pass

console = Console()

# Regex para detectar artículos en consultas
_RE_ART = re.compile(r"[Aa]rt[ií]culo\s+(\d+)", re.IGNORECASE)

# Niveles Kelsen (alineados con KelsenClassifier)
KELSEN_LEVELS = {
    "1": "Constitución",
    "2": "Ley Orgánica",
    "3": "Ley Ordinaria",
    "4": "Reglamento/Norma Administrativa",
    "5": "Manual/Instructivo",
    "6": "Acto Individual",
}

KELSEN_SHORT = {
    "1": "Const.",
    "2": "Ley Org.",
    "3": "Ley Ord.",
    "4": "Reglam.",
    "5": "Manual",
    "6": "Acto",
}

# ── Detección de consultas organizacionales ────────────────────
_ORG_KEYWORDS = [
    "departamento",
    "unidad",
    "gerencia",
    "dirección",
    "direccion",
    "división",
    "division",
    "sección",
    "seccion",
    "manual",
    "lineamiento",
    "instructivo",
    "procedimiento",
    "administrativo",
    "administrativa",
    "adscrita",
    "adscrito",
    "asunto",
    "objetivo",
    "alcance",
    "destinatarios",
    "normas generales",
    "base legal",
    "definiciones",
    "resumen del",
    "resumen de la",
    "resumen de los",
]

_STRONG_ORG_KEYWORDS = [
    "departamento",
    "gerencia",
    "dirección",
    "unidad",
    "división",
    "manual",
    "lineamiento",
    "instructivo",
]

_ORG_TYPE_INDICATORS = [
    "manual",
    "lineamiento",
    "instructivo",
    "procedimiento",
    "normativa interna",
]

# Default LLM
DEFAULT_MODEL = os.getenv("MODEL_LEGAL_LLM_MODEL", "gemini-2.5-flash")

_SYSTEM_PROMPT = """Eres un asistente legal experto en normativa venezolana.

INSTRUCCIONES:
1. Responde basándote ÚNICAMENTE en el CONTEXTO LEGAL proporcionado
2. Cita fuentes específicas: artículo, capítulo, ley cuando sea posible
3. Usa terminología legal venezolana
4. Si el contexto es insuficiente, indícalo claramente
5. Mantén un tono profesional y conciso"""


def _detect_provider(model: str) -> str:
    """
    Detecta el provider basado en el nombre del modelo.

    - Si contiene ':' (ej: gemma3:4b, llama3.2:3b) → ollama
    - Si empieza con 'gemini' → gemini
    - Default → gemini
    """
    if ":" in model:
        return "ollama"
    if model.lower().startswith("gemini"):
        return "gemini"
    return "gemini"


_INTENT_MODIFIERS = {
    "no_resumir": [
        "no resumas",
        "no resuma",
        "no resuma",
        "sin resumir",
        "sin resumen",
        "contenido completo",
        "texto completo",
        "todo el contenido",
        "contenido extenso",
        "mayor contenido",
        "sin abreviar",
        "no abrevies",
        "no abrevie",
        "no simplifiques",
        "no simplifique",
    ],
    "citar_fuentes": [
        "cita la fuente",
        "cita las fuentes",
        "citar fuentes",
        "cita el documento",
        "cita los documentos",
        "menciona la fuente",
        "menciona las fuentes",
        "indica la fuente",
        "indica las fuentes",
        "referencia",
        "de donde",
        "de dónde",
    ],
    "detallado": [
        "detallado",
        "detallada",
        "en detalle",
        "de forma detallada",
        "paso a paso",
        "punto por punto",
        "minucioso",
    ],
}


def _detect_intent_modifiers(query: str) -> list[str]:
    """Detecta modificadores de intención en la consulta del usuario."""
    query_lower = query.lower()
    detected = []
    for modifier, patterns in _INTENT_MODIFIERS.items():
        if any(p in query_lower for p in patterns):
            detected.append(modifier)
    return detected


def _build_instruction_suffix(modifiers: list[str], is_org: bool = False) -> str:
    """Construye instrucciones adicionales basadas en modificadores detectados."""
    suffixes = []

    if "no_resumir" in modifiers:
        suffixes.append(
            "IMPORTANTE: NO resumas. Proporciona el contenido completo y detallado "
            "del contexto sin omitir información relevante. Extiéndete en la respuesta."
        )

    if "citar_fuentes" in modifiers:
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

    if "detallado" in modifiers:
        suffixes.append(
            "Proporciona una respuesta detallada y exhaustiva. "
            "No omitas información del contexto proporcionado."
        )

    if suffixes:
        return "\n\nINSTRUCCIONES ADICIONALES:\n" + "\n".join(f"- {s}" for s in suffixes)
    return ""


_SYSTEM_PROMPT_ORG = """Eres un analista organizacional experto en normativa institucional venezolana.

INSTRUCCIONES:
1. Analiza los documentos organizacionales proporcionados (manuales, lineamientos, instructivos)
2. Agrupa la información relevante por departamento/unidad/gerencia
3. Si hay procedimientos, normas u objetivos, inclúyelos de forma estructurada
4. Si el contexto es insuficiente, indícalo claramente"""


def _build_org_prompt(query: str, context: str, modifiers: list[str] = None) -> str:
    """Construye el prompt para consultas organizacionales."""
    modifiers = modifiers or []
    suffix = _build_instruction_suffix(modifiers, is_org=True)
    return f"""{_SYSTEM_PROMPT_ORG}{suffix}

CONTEXTO ORGANIZACIONAL:
{context}

CONSULTA:
{query}

RESPUESTA:"""


def _build_llm_prompt(query: str, context: str, modifiers: list[str] = None) -> str:
    """Construye el prompt para el LLM con instrucciones adaptativas."""
    modifiers = modifiers or []
    suffix = _build_instruction_suffix(modifiers, is_org=False)
    return f"""{_SYSTEM_PROMPT}{suffix}

CONTEXTO LEGAL:
{context}

CONSULTA:
{query}

RESPUESTA:"""


def _detect_query_mode(query: str) -> str:
    """
    Detecta si la consulta es de tipo organizacional o legal normal.

    Returns:
        'organizational' o 'legal'
    """
    query_lower = query.lower()

    # Si la consulta busca artículos → siempre modo legal
    if _RE_ART.search(query):
        return "legal"

    # Si menciona leyes específicas → modo legal (prioridad sobre org)
    legal_patterns = [
        r"\bley\b",
        r"\bdecreto\b",
        r"\bconstitución\b",
        r"\bresolución\b",
        r"\btratado\b",
    ]
    for pattern in legal_patterns:
        if re.search(pattern, query_lower):
            return "legal"

    # Contar coincidencias de palabras clave organizacionales
    org_matches = sum(1 for kw in _ORG_KEYWORDS if kw in query_lower)
    type_matches = sum(1 for kw in _ORG_TYPE_INDICATORS if kw in query_lower)
    strong_matches = sum(1 for kw in _STRONG_ORG_KEYWORDS if kw in query_lower)

    # Si tiene ≥2 keywords organizacionales, 1 strong keyword, o 1 tipo → organizacional
    if org_matches >= 2 or strong_matches >= 1 or type_matches >= 1:
        return "organizational"

    # Default: legal
    return "legal"


def _extract_query_terms(query: str) -> list[str]:
    """Extrae términos significativos de la consulta para filtrado."""
    query_lower = query.lower()
    stop_words = {
        "el",
        "la",
        "los",
        "las",
        "de",
        "del",
        "en",
        "un",
        "una",
        "que",
        "es",
        "son",
        "para",
        "por",
        "con",
        "sin",
        "sobre",
        "como",
        "cual",
        "cuales",
        "su",
        "sus",
        "al",
        "o",
        "y",
        "resumen",
        "dame",
        "muestra",
        "informacion",
        "información",
        "genera",
        "generar",
        "no",
        "resumas",
        "resuma",
        "resumir",
        "cita",
        "citar",
        "fuente",
        "fuentes",
        "el",
        "la",
        "y",
        "los",
        "las",
        "un",
        "una",
        "de",
        "del",
        "en",
    }
    terms = [w for w in re.findall(r"\b\w{3,}\b", query_lower) if w not in stop_words]
    return terms


def _call_gemini_stream(model: str, prompt: str, quiet: bool = False) -> str:
    """Genera respuesta con Google Gemini mostrando tokens en tiempo real."""
    import google.generativeai as genai

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY no configurada")

    _start_spinner(f"generando con {model}...")

    genai.configure(api_key=api_key)
    gen_model = genai.GenerativeModel(model)
    response = gen_model.generate_content(
        prompt, generation_config={"temperature": 0.1, "max_output_tokens": 800}, stream=True
    )

    buffer = []
    first = True
    _LLMRender.start("gemini", model)

    for chunk in response:
        if hasattr(chunk, "text") and chunk.text:
            text = chunk.text
            buffer.append(text)
            if first:
                first = False
                _stop_spinner()
            if not quiet:
                _LLMRender.stream(text)

    if not quiet:
        _LLMRender.render()

    return "".join(buffer).strip()


def _call_ollama_stream(model: str, prompt: str, quiet: bool = False) -> str:
    """Genera respuesta con Ollama vía HTTP streaming."""
    import urllib.request
    import json

    ollama_url = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    data = json.dumps(
        {"model": model, "prompt": prompt, "stream": True, "options": {"temperature": 0.1}}
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{ollama_url}/api/generate", data=data, headers={"Content-Type": "application/json"}
    )

    _start_spinner(f"generando con {model}...")

    buffer = []
    first = True
    _LLMRender.start("ollama", model)

    with urllib.request.urlopen(req, timeout=180) as response:
        for line in response:
            if not line:
                continue
            try:
                chunk = json.loads(line.decode("utf-8"))
            except json.JSONDecodeError:
                continue

            token = chunk.get("response", "")
            if token:
                buffer.append(token)
                if first:
                    first = False
                    _stop_spinner()
                if not quiet:
                    _LLMRender.stream(token)

    if not quiet:
        _LLMRender.render()

    return "".join(buffer).strip()


_SPINNER_CHARS = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
_spinner_stop = threading.Event()

# Tags para thinking en modelos razonadores
_THINKING_OPEN = "<think>"
_THINKING_CLOSE = "</think>"


# ── Paleta Sandra ──────────────────────────────────────────────
class _Color:
    """Paleta de colores del ecosistema Sandra."""

    PRIMARIO = "#1A237E"
    SECUNDARIO = "#00BCD4"
    EXITO = "#4CAF93"
    ADVERTENCIA = "#FF9800"
    ERROR = "#F44336"
    TEXTO = "#E8E8E8"
    DIM = "#888888"


_DIM = "\033[2m"
_RESET = "\033[0m"
_BOLD = "\033[1m"
_ITALIC = "\033[3m"
_UNDERLINE = "\033[4m"


def _ansi_hex(hex_color: str) -> str:
    """Convierte hex RGB a escape ANSI 24-bit."""
    r = int(hex_color[1:3], 16)
    g = int(hex_color[3:5], 16)
    b = int(hex_color[5:7], 16)
    return f"\033[38;2;{r};{g};{b}m"


_CLR_TITLE = _ansi_hex(_Color.SECUNDARIO)
_CLR_H1 = _ansi_hex(_Color.SECUNDARIO)
_CLR_H2 = _ansi_hex("#00BCD4")
_CLR_H3 = _ansi_hex("#80DEEA")
_CLR_CODE = _ansi_hex("#FF9800")
_CLR_LINK = _ansi_hex("#64B5F6")
_CLR_BOLD_TXT = _ansi_hex("#E8E8E8")
_CLR_TEXT = "\033[38;2;200;200;210m"
_CLR_DIM = "\033[2;38;2;120;120;130m"
_CLR_LIST = _ansi_hex(_Color.EXITO)
_CLR_SEPARATOR = _ansi_hex("#2A2A3E")
_CLR_THINKING = "\033[2;38;2;150;120;200m"
_EXITO_CLR = _ansi_hex(_Color.EXITO)

_MARGIN = "    "


class _MDState:
    """Parser incremental de Markdown para streaming con colores."""

    _IN_CODE_BLOCK = False
    _IN_HEADING = False
    _IN_LIST = False
    _IN_BOLD = False
    _IN_ITALIC = False
    _IN_INLINE_CODE = False
    _HEADING_LEVEL = 0
    _BOLD_COUNT = 0
    _ITALIC_COUNT = 0

    @classmethod
    def reset(cls):
        cls._IN_CODE_BLOCK = False
        cls._IN_HEADING = False
        cls._IN_LIST = False
        cls._IN_BOLD = False
        cls._IN_ITALIC = False
        cls._IN_INLINE_CODE = False
        cls._HEADING_LEVEL = 0
        cls._BOLD_COUNT = 0
        cls._ITALIC_COUNT = 0


class _LLMRender:
    """Streaming LLM con resaltado de Markdown y colores Sandra.

        - Spinner en stderr mientras espera primer token
        - Tokens se colorean según contexto Markdown (headers, code, bold…)
        - Muestra contenido de pensamiento (
    </think>

    ) en estilo dim
        - Margen izquierdo elegante, sin marcos
    """

    _buffer: List[str] = []
    _started = False
    _plain = False
    _provider = ""
    _model = ""
    _md = _MDState()
    _first_token = True
    _was_newline = True
    _thinking = False
    _thinking_buffer: List[str] = []

    @classmethod
    def reset(cls):
        cls._buffer = []
        cls._started = False
        cls._plain = os.getenv("MODEL_LEGAL_PLAIN_OUTPUT", "").lower() in ("1", "true", "yes")
        cls._provider = ""
        cls._model = ""
        cls._md.reset()
        cls._first_token = True
        cls._was_newline = True
        cls._thinking = False
        cls._thinking_buffer = []

    @classmethod
    def start(cls, provider: str, model: str):
        cls.reset()
        cls._provider = provider
        cls._model = model
        cls._started = True

    @classmethod
    def _render_token(cls, token: str) -> str:
        """Aplica colores según contexto Markdown del token."""
        out = []
        i = 0
        chars = list(token)

        while i < len(chars):
            ch = chars[i]
            rest = "".join(chars[i:])

            # ── Bloques de código ``` ──
            if not cls._md._IN_HEADING and rest.startswith("```"):
                if cls._md._IN_CODE_BLOCK:
                    cls._md._IN_CODE_BLOCK = False
                    i += 3
                    continue
                else:
                    cls._md._IN_CODE_BLOCK = True
                    out.append(f"\n{_MARGIN}{_DIM}— código —{_RESET}\n")
                    i += 3
                    # Skip optional language hint
                    while i < len(chars) and chars[i] != "\n":
                        i += 1
                    if i < len(chars):
                        i += 1
                    continue

            # ── Dentro de bloque de código ──
            if cls._md._IN_CODE_BLOCK:
                if ch == "\n":
                    out.append(f"{_CLR_CODE}\\n{_RESET}")
                    cls._was_newline = True
                else:
                    out.append(f"{_CLR_CODE}{ch}{_RESET}")
                    cls._was_newline = False
                i += 1
                continue

            # ── Nueva línea: detectar encabezados y listas ──
            if ch == "\n":
                out.append("\n")
                cls._was_newline = True
                cls._md._IN_HEADING = False
                cls._md._HEADING_LEVEL = 0
                cls._md._IN_BOLD = False
                cls._md._BOLD_COUNT = 0
                cls._md._IN_INLINE_CODE = False
                i += 1
                continue

            # ── Inicio de línea: encabezados ──
            if cls._was_newline and not cls._md._IN_BOLD and not cls._md._IN_ITALIC:
                if rest.startswith("### "):
                    cls._md._IN_HEADING = True
                    cls._md._HEADING_LEVEL = 3
                    out.append(f"\n{_MARGIN}{_CLR_H3}▸ ")
                    i += 4
                    cls._was_newline = False
                    continue
                elif rest.startswith("## "):
                    cls._md._IN_HEADING = True
                    cls._md._HEADING_LEVEL = 2
                    out.append(f"\n{_MARGIN}{_UNDERLINE}{_CLR_H2}")
                    i += 3
                    cls._was_newline = False
                    continue
                elif rest.startswith("# "):
                    cls._md._IN_HEADING = True
                    cls._md._HEADING_LEVEL = 1
                    out.append(f"\n{_MARGIN}{_BOLD}{_UNDERLINE}{_CLR_H1}")
                    i += 2
                    cls._was_newline = False
                    continue
                elif rest.startswith("- ") or rest.startswith("* "):
                    out.append(f"{_MARGIN}{_CLR_LIST}• {_CLR_TEXT}")
                    cls._md._IN_LIST = True
                    i += 2
                    cls._was_newline = False
                    continue
                elif rest.startswith("1.") or rest.startswith("2.") or rest.startswith("3."):
                    # Numerated lists
                    num = ""
                    j = i
                    while j < len(chars) and chars[j] not in ("\n",):
                        num += chars[j]
                        j += 1
                    parts = num.split(". ", 1)
                    if len(parts) == 2:
                        out.append(f"{_MARGIN}{_CLR_LIST}{parts[0]}. {_CLR_TEXT}")
                        i = j - len(parts[1])
                        cls._was_newline = False
                        continue

                # Margen para texto normal al inicio de línea
                out.append(_MARGIN)
                cls._was_newline = False

            # ── Inline code ──
            if ch == "`" and not cls._md._IN_HEADING:
                if cls._md._IN_INLINE_CODE:
                    cls._md._IN_INLINE_CODE = False
                    out.append(f"{_CLR_CODE}{_RESET}{_CLR_TEXT}")
                else:
                    cls._md._IN_INLINE_CODE = True
                    out.append(f"{_CLR_CODE}")
                i += 1
                continue

            if cls._md._IN_INLINE_CODE:
                out.append(f"{_CLR_CODE}{ch}{_RESET}")
                i += 1
                continue

            # ── Bold ** ──
            if rest.startswith("**"):
                if cls._md._IN_BOLD:
                    cls._md._IN_BOLD = False
                    out.append(f"{_RESET}{_CLR_TEXT}")
                else:
                    cls._md._IN_BOLD = True
                    out.append(f"{_BOLD}{_CLR_BOLD_TXT}")
                i += 2
                continue

            # ── Italic * o _ ──
            if ch == "*" and not cls._md._IN_BOLD and i + 1 < len(chars) and chars[i + 1] != "*":
                if cls._md._IN_ITALIC:
                    cls._md._IN_ITALIC = False
                    out.append(f"{_RESET}{_CLR_TEXT}")
                else:
                    cls._md._IN_ITALIC = True
                    out.append(f"{_ITALIC}")
                i += 1
                continue

            # ── Links [text](url) simplificado ──
            if ch == "[" and "]" in rest and "(" in rest:
                close_bracket = rest.index("]")
                if close_bracket < len(rest) - 1 and rest[close_bracket + 1] == "(":
                    link_text = rest[1:close_bracket]
                    close_paren = rest.index(")", close_bracket)
                    out.append(f"{_CLR_LINK}{link_text}{_RESET}")
                    i = close_paren + 1
                    continue

            # ── Separador --- ──
            if cls._was_newline and rest.startswith("---"):
                out.append(f'{_MARGIN}{_CLR_SEPARATOR}{"━" * 50}{_RESET}\n')
                i += 3
                cls._was_newline = True
                continue

            # ── Caracter normal ──
            if cls._md._IN_BOLD:
                out.append(f"{_BOLD}{_CLR_BOLD_TXT}{ch}{_RESET}")
            elif cls._md._IN_ITALIC:
                out.append(f"{_ITALIC}{_CLR_TEXT}{ch}{_RESET}")
            elif cls._md._IN_HEADING:
                if cls._md._HEADING_LEVEL == 1:
                    out.append(f"{_BOLD}{_UNDERLINE}{_CLR_H1}{ch}{_RESET}")
                elif cls._md._HEADING_LEVEL == 2:
                    out.append(f"{_UNDERLINE}{_CLR_H2}{ch}{_RESET}")
                else:
                    out.append(f"{_CLR_H3}{ch}{_RESET}")
            else:
                out.append(f"{_CLR_TEXT}{ch}{_RESET}")

            cls._was_newline = False
            i += 1

        return "".join(out)

    @classmethod
    def stream(cls, token: str):
        if cls._plain:
            sys.stdout.write(token)
            sys.stdout.flush()
            return

        if not cls._started:
            return

        cls._buffer.append(token)

        if cls._first_token:
            _stop_spinner()
            sys.stdout.write(
                f"\n{_DIM}┄ {_CLR_TITLE}{cls._provider}/{cls._model}{_DIM} ┄{_RESET}\n\n"
            )
            cls._first_token = False

        # Detectar entrada/salida de pensamiento
        if not cls._thinking and (_THINKING_OPEN in token):
            cls._thinking = True
            cls._thinking_buffer = []
            sys.stdout.write(
                f"{_MARGIN}{_CLR_THINKING}━━━━━━━━ pensando ━━━━━━━━{_RESET}\n{_MARGIN}"
            )
            sys.stdout.flush()

        if cls._thinking:
            if _THINKING_CLOSE in token:
                cls._thinking = False
                before_close = token.split(_THINKING_CLOSE)[0]
                cls._thinking_buffer.append(before_close)
                thinking_text = "".join(cls._thinking_buffer).strip()
                sys.stdout.write(f"{_CLR_THINKING}{thinking_text}{_RESET}\n\n")
                sys.stdout.flush()
                after_close = token.split(_THINKING_CLOSE, 1)[1]
                if after_close.strip():
                    rendered = cls._render_token(after_close)
                    sys.stdout.write(rendered)
                    sys.stdout.flush()
            else:
                cls._thinking_buffer.append(token)
                sys.stdout.write(f"{_CLR_THINKING}{token}{_RESET}")
                sys.stdout.flush()
            return

        rendered = cls._render_token(token)
        sys.stdout.write(rendered)
        sys.stdout.flush()

    @classmethod
    def render(cls):
        if cls._plain:
            sys.stdout.write("\n")
            sys.stdout.flush()
            cls._started = False
            return

        if not cls._started:
            return

        _stop_spinner()

        full = "".join(cls._buffer).strip()
        if not full:
            cls._started = False
            return

        sys.stdout.write(f"\n{_DIM}┄ {_EXITO_CLR}✓ generado{_DIM} ┄{_RESET}\n")
        sys.stdout.flush()
        cls._started = False


_SPIN_CLR = _ansi_hex(_Color.SECUNDARIO)


def _start_spinner(message: str):
    """Inicia spinner en thread de fondo (escribe a stderr para no interferir con streaming)."""
    _spinner_stop.clear()

    def _spin():
        i = 0
        while not _spinner_stop.is_set():
            sys.stderr.write(
                f"\r{_SPIN_CLR}{_SPINNER_CHARS[i % len(_SPINNER_CHARS)]} {_DIM}{message}{_RESET}"
            )
            sys.stderr.flush()
            time.sleep(0.08)
            i += 1
        sys.stderr.write("\r" + " " * (len(message) + 10) + "\r")
        sys.stderr.flush()

    t = threading.Thread(target=_spin, daemon=True)
    t.start()
    return t


def _stop_spinner():
    """Detiene el spinner."""
    _spinner_stop.set()


def generate_llm_response(
    query: str,
    context: str,
    model: str = None,
    quiet: bool = False,
    plain: bool = False,
    prompt: str = None,
) -> str:
    """
    Genera respuesta LLM con streaming en tiempo real.
    Muestra spinner en stderr mientras espera primera token, luego streamea
    el texto en stdout progresivamente.

    Args:
        query: Consulta del usuario
        context: Contexto legal formateado
        model: Nombre del modelo (detecta provider automáticamente)
               - gemma3:4b → ollama
               - gemini-2.5-flash → gemini
               - None → usa MODEL_LEGAL_LLM_MODEL env o default
        quiet: Si True, no imprimir tokens en pantalla
        prompt: Prompt pre-construido (opcional, override query+context)
    """
    model = model or DEFAULT_MODEL
    provider = _detect_provider(model)
    if prompt is None:
        prompt = _build_llm_prompt(query, context)

    if plain:
        _LLMRender._plain = True

    try:
        if provider == "gemini":
            return _call_gemini_stream(model, prompt, quiet)
        elif provider == "ollama":
            return _call_ollama_stream(model, prompt, quiet)
        else:
            raise ValueError(f"Provider desconocido: {model}")
    except Exception as e:
        if not quiet:
            console.print(f"\n[dim]{provider} no disponible: {e}[/dim]")
        return ""


def _connect_chroma(
    host: str = None, port: int = None, collection_name: str = "documentos_legales"
):
    """Conecta a ChromaDB. Usa env vars si no se proveen argumentos."""
    host = host or os.getenv("MODEL_LEGAL_CHROMA_HOST", "localhost")
    port = port or int(os.getenv("MODEL_LEGAL_CHROMA_PORT", "8200"))
    client = chromadb.HttpClient(host=host, port=port, settings=Settings(allow_reset=True))
    collection = client.get_collection(name=collection_name)
    return client, collection


def _build_where_filter(
    level: str = None, institution: str = None, vigency: str = "todas"
) -> Optional[Dict]:
    """Construye filtro $and para ChromaDB."""
    conditions = []

    if level:
        level_map = {
            "constitucion": "1",
            "tratados": "2",
            "leyes": "3",
            "decretos": "4",
            "resoluciones": "5",
            "actos": "6",
        }
        conditions.append({"kelsen_level": level_map.get(level, level)})

    if institution:
        conditions.append({"institution": {"$contains": institution.upper()}})

    if vigency and vigency != "todas":
        conditions.append({"vigency": vigency})

    if conditions:
        return {"$and": conditions} if len(conditions) > 1 else conditions[0]
    return None


def _get_article_variants(article_number: str) -> List[str]:
    """
    Genera todas las variantes posibles de un número de artículo.
    Ej: "8" → ["8", "8º", "8°", "8ª", "8 ", " 8"]
    """
    from parsers.chunk_metadata import normalize_article_number

    variants = set()

    # Número limpio
    normalized = normalize_article_number(article_number)
    if normalized > 0:
        base = str(normalized)
        variants.add(base)

        # Agregar variantes ordinales
        for suffix in ["º", "°", "ª", " "]:

            variants.add(f"{base}{suffix}")
            variants.add(f" {base}{suffix}")

    # También agregar el original si tiene símbolos
    variants.add(article_number)
    variants.add(f" {article_number}")

    return list(variants)


def _search_exact(
    collection, article_number: str, where_filter: Optional[Dict] = None
) -> Optional[Dict[str, Any]]:
    """Búsqueda exacta por número de artículo (con variantes ordinales)."""
    variants = _get_article_variants(article_number)

    for variant in variants:
        try:
            query_where = {"article_title": variant}
            if where_filter:
                query_where = {"$and": [where_filter, query_where]}

            results = collection.get(where=query_where, include=["metadatas", "documents"])
            if results and results["ids"] and len(results["ids"]) > 0:
                return {
                    "chunk_id": results["ids"][0],
                    "text": results["documents"][0],
                    "metadata": results["metadatas"][0],
                    "found_by": f"exacto ({variant})",
                    "relevance_score": 100,
                }
        except Exception:
            continue

    return None


def _search_semantic(
    collection, query: str, n_results: int = 20, where_filter: Optional[Dict] = None
) -> List[Dict[str, Any]]:
    """Búsqueda semántica con embeddings."""
    query_embedding = generate_vector(query)
    if not query_embedding:
        return []

    kwargs = {
        "query_embeddings": [query_embedding],
        "n_results": n_results,
        "include": ["metadatas", "documents", "distances"],
    }
    if where_filter:
        kwargs["where"] = where_filter

    results = collection.query(**kwargs)

    if not results or not results["ids"][0]:
        return []

    formatted = []
    for i, (doc_id, text, meta, dist) in enumerate(
        zip(
            results["ids"][0],
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        )
    ):
        relevance = max(0, min(100, int((1 - dist) * 100)))

        formatted.append(
            {
                "rank": i + 1,
                "chunk_id": doc_id,
                "text": text,
                "relevance_score": relevance,
                "distance": round(dist, 4),
                "metadata": meta,
                "found_by": "semántico",
            }
        )

    return formatted


def _merge_and_rank_results(
    exact_result, semantic_results, article_number: str = None, n_results: int = 10
) -> List[Dict[str, Any]]:
    """Combina y ordena resultados (exacto primero, luego semántico)."""
    all_results = []
    if exact_result:
        all_results.append(exact_result)
        exact_id = exact_result["chunk_id"]
        semantic_results = [r for r in semantic_results if r["chunk_id"] != exact_id]

    all_results.extend(semantic_results)

    if article_number:
        from parsers.chunk_metadata import normalize_article_number
        target_norm = normalize_article_number(article_number)

        prioritized = []
        for r in all_results:
            art = r["metadata"].get("article_title", "")
            art_norm = normalize_article_number(art)

            if art_norm == target_norm and art_norm > 0:
                r["relevance_score"] = 100
                prioritized.insert(0, r)
            elif f"Artículo {article_number}" in r.get("text", "") or f"Art. {article_number}" in r.get("text", ""):
                r["relevance_score"] = 95
                prioritized.insert(0, r)
            elif art_norm == target_norm:
                r["relevance_score"] = 100
                prioritized.insert(0, r)
            else:
                prioritized.append(r)
        all_results = prioritized

    all_results.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
    all_results = all_results[:n_results]

    for i, r in enumerate(all_results, 1):
        r["rank"] = i

    return all_results


def _prioritize_article_number(results: List[Dict], article_number: str) -> List[Dict]:
    """
    Re-ordena resultados priorizando artículos con el mismo número.
    Útil cuando la búsqueda exacta falló pero la semántica trajo resultados.
    """
    from parsers.chunk_metadata import normalize_article_number

    target_norm = normalize_article_number(article_number)
    if target_norm == 0:
        return results

    prioritized = []
    others = []

    for r in results:
        art = r["metadata"].get("article_title", "")
        art_norm = normalize_article_number(art)

        if art_norm == target_norm:
            r["relevance_score"] = 100
            r["found_by"] = "priorizado_numero"
            prioritized.insert(0, r)
        else:
            others.append(r)

    # Si encontramos resultados, colocar al inicio
    if prioritized:
        others = prioritized + others
    else:
        # Buscar en texto del chunk
        for r in results:
            art_text = r.get("text", "")
            # Buscar "Artículo X" o "Art. X" en el texto
            patterns = [
                rf"Artículo\s+{re.escape(article_number)}",
                rf"Art\.?\s+{re.escape(article_number)}",
            ]
            for pattern in patterns:
                if re.search(pattern, art_text, re.IGNORECASE):
                    r["relevance_score"] = 95
                    r["found_by"] = "priorizado_texto"
                    prioritized.append(r)
                    break

        if prioritized:
            for p in prioritized:
                if p in others:
                    others.remove(p)
            others = prioritized + others
        else:
            others = results

    return others[:20]


def _search_by_article_text(collection, article_number: str, where_filter: Optional[Dict] = None) -> Optional[Dict[str, Any]]:
    """
    Búsqueda por texto: busca chunks que contengan "Artículo X" en el texto.
    Útil cuando el metadata article_title no coincide exactamente.
    """
    from parsers.chunk_metadata import normalize_article_number

    target_norm = normalize_article_number(article_number)
    if target_norm == 0:
        return None

    try:
        all_chunks = collection.get(
            limit=3000,
            where=where_filter,
            include=["metadatas", "documents"]
        )

        if not all_chunks or not all_chunks["ids"]:
            return None

        for doc_id, text, meta in zip(
            all_chunks["ids"], all_chunks["documents"], all_chunks["metadatas"]
        ):
            art = meta.get("article_title", "")
            art_norm = normalize_article_number(art)

            if art_norm == target_norm:
                return {
                    "chunk_id": doc_id,
                    "text": text,
                    "metadata": meta,
                    "found_by": "texto_exacto",
                    "relevance_score": 100,
                }

    except Exception:
        pass

    return None


# ── Búsqueda organizacional ─────────────────────────────────────────
_ORG_FIELDS = [
    "org_unidad_administrativa",
    "org_adscrita_a",
    "org_asunto",
    "org_objetivo_general",
    "org_normas_generales",
    "org_alcance",
    "org_destinatarios",
    "org_base_legal",
]

# Nuevos campos organizacionales extendidos
_ORG_EXTENDED_FIELDS = [
    "org_keywords",
    "mnp_tipo",
    "documento_nombre",
    "documento_ruta",
]


def _search_organizational(collection, query: str, n_results: int = 20) -> List[Dict[str, Any]]:
    """
    Búsqueda por metadata organizacional mejorada.

    Cuando el usuario busca "Departamento X" o "Gerencia Y",
    busca en todos los campos organizacionales incluyendo:
    - unidad_administrativa, destinatarios, alcance
    - org_keywords (departamento, gerencia, dirección, etc.)
    - mnp_tipo (Manual, Normas de Procedimiento, etc.)
    - documento_nombre y documento_ruta

    ChromaDB no soporta $contains para substring search, así que filtramos
    en Python después de obtener los documentos organizacionales.
    """
    query_lower = query.lower()

    # Extraer entidad buscada (nombre del departamento/gerencia)
    entity_name = _extract_org_entity(query)

    # Extraer palabras significativas (excluyendo stop words)
    stop_words = {
        "el",
        "la",
        "los",
        "las",
        "de",
        "del",
        "en",
        "un",
        "una",
        "que",
        "es",
        "son",
        "para",
        "por",
        "con",
        "sin",
        "sobre",
        "como",
        "cual",
        "cuales",
        "su",
        "sus",
        "al",
        "o",
        "y",
        "resumen",
        "dame",
        "muestra",
        "informacion",
        "información",
    }
    terms = [w for w in re.findall(r"\b\w{3,}\b", query_lower) if w not in stop_words]

    if not terms and not entity_name:
        return []

    # Obtener documentos organizacionales y legales (más amplio)
    try:
        all_chunks = collection.get(limit=3000, include=["metadatas", "documents"])

        if not all_chunks or not all_chunks["ids"]:
            return []

        # Filtrar en Python por coincidencia en campos organizacionales
        formatted = []
        rank = 1
        for doc_id, text, meta in zip(
            all_chunks["ids"], all_chunks["documents"], all_chunks["metadatas"]
        ):
            score = 0

            # Buscar en campos organizacionales principales
            for field in _ORG_FIELDS:
                field_val = meta.get(field, "").lower()
                for term in terms:
                    if term in field_val:
                        score += 25  # Mayor peso a campos org

                # Si hay entidad específica, buscar también
                if entity_name and entity_name.lower() in field_val:
                    score += 40

            # Buscar en campos extendidos (org_keywords, mnp_tipo, documento_nombre)
            for field in _ORG_EXTENDED_FIELDS:
                field_val = meta.get(field, "").lower()
                for term in terms:
                    if term in field_val:
                        score += 20

                if entity_name and entity_name.lower() in field_val:
                    score += 30

            # Bonus por coincidencia en texto completo
            for term in terms:
                if term in text.lower():
                    score += 3

            # Bonus extra si la consulta menciona "departamento" o "gerencia" literalmente
            for kw in ["departamento", "gerencia", "dirección", "direccion", "unidad"]:
                if kw in query_lower and kw in text.lower():
                    score += 10

            if score > 0:
                formatted.append(
                    {
                        "rank": rank,
                        "chunk_id": doc_id,
                        "text": text,
                        "relevance_score": min(score, 100),
                        "metadata": meta,
                        "found_by": "organizacional",
                    }
                )
                rank += 1

        # Ordenar por score descendente y limitar
        formatted.sort(key=lambda x: x["relevance_score"], reverse=True)
        return formatted[:n_results]

    except Exception:
        return []


def _extract_org_entity(query: str) -> str:
    """
    Extrae el nombre de la entidad organizacional de la consulta.

    Ejemplo: "Departamento de Recursos Humanos" -> "Recursos Humanos"

    Args:
        query: Texto de la consulta

    Returns:
        Nombre de la entidad extraída
    """
    query_lower = query.lower()

    # Patrones para extraer entidad
    patterns = [
        r"(?:departamento|gerencia|dirección|direccion|unidad|coordinación|coordinacion)\s+(?:de|del)?\s+(.+?)(?:\s+y|\s+en|\s+para|\s+de\s+la|$)",
        r"(?:manual|normas|procedimiento|instructivo)\s+(?:de|del)?\s+(.+?)(?:\s+y|\s+en|\s+para|$)",
    ]

    for pattern in patterns:
        match = re.search(pattern, query_lower)
        if match:
            return match.group(1).strip().title()

    # Si no hay patrón específico, devolver la consulta limpia
    return query.strip()


def _group_by_document(
    results: List[Dict[str, Any]],
    collection,
    n_results: int = 10,
    query_terms: list[str] = None,
    max_chunks_per_doc: int = 5,
) -> List[Dict[str, Any]]:
    """
    Agrupa resultados por documento y obtiene contexto relevante.

    En vez de TODOS los chunks, solo obtiene los que coinciden con
    los términos de búsqueda para mantener el contexto manejable.
    """
    query_terms = query_terms or []

    doc_groups = {}
    for r in results:
        doc_id = r["metadata"].get("document_id", "unknown")
        if doc_id not in doc_groups:
            doc_groups[doc_id] = {
                "document_id": doc_id,
                "source_file": r["metadata"].get("source_file", ""),
                "document_type": r["metadata"].get("document_type", ""),
                "kelsen_level": r["metadata"].get("kelsen_level", ""),
                "chunks": [],
                "org_fields": {},
            }
        doc_groups[doc_id]["chunks"].append(r)

        if not doc_groups[doc_id]["org_fields"]:
            for field in _ORG_FIELDS:
                val = r["metadata"].get(field, "")
                if val:
                    doc_groups[doc_id]["org_fields"][field] = val

    # Limitar a top n_results documentos
    doc_list = sorted(doc_groups.values(), key=lambda d: len(d["chunks"]), reverse=True)
    doc_list = doc_list[:n_results]

    enriched_docs = []
    for doc in doc_list:
        try:
            all_chunks = collection.get(
                where={"document_id": doc["document_id"]}, include=["metadatas", "documents"]
            )

            doc["total_chunks"] = len(all_chunks["ids"]) if all_chunks["ids"] else 0

            # Si hay query_terms, filtrar chunks relevantes
            if query_terms:
                relevant = []
                for text, meta in zip(all_chunks["documents"], all_chunks["metadatas"]):
                    text_lower = text.lower()
                    if any(term in text_lower for term in query_terms):
                        relevant.append((text, meta))

                # Si no hay chunks relevantes por término, usar los primeros
                if not relevant:
                    relevant = list(zip(all_chunks["documents"], all_chunks["metadatas"]))

                # Limitar
                relevant = relevant[:max_chunks_per_doc]
                doc["all_texts"] = [t for t, _ in relevant]
                doc["all_metadatas"] = [m for _, m in relevant]
            else:
                # Sin términos: usar primeros chunks
                doc["all_texts"] = all_chunks["documents"][:max_chunks_per_doc]
                doc["all_metadatas"] = all_chunks["metadatas"][:max_chunks_per_doc]

        except Exception:
            doc["total_chunks"] = len(doc["chunks"])
            doc["all_texts"] = [c["text"] for c in doc["chunks"]][:max_chunks_per_doc]
            doc["all_metadatas"] = [c["metadata"] for c in doc["chunks"]][:max_chunks_per_doc]

        enriched_docs.append(doc)

    return enriched_docs


def _format_org_context(docs: List[Dict[str, Any]], query_terms: list[str] = None) -> str:
    """
    Formatea contexto organizacional estructurado para el LLM.
    """
    query_terms = query_terms or []
    max_total_chars = 10000  # Límite total de contexto
    current_chars = 0
    parts = []

    for doc in docs:
        org = doc.get("org_fields", {})

        header = f"{'═' * 45}\n"
        header += f"DOCUMENTO: {doc['source_file']}\n"
        header += f"{'═' * 45}\n"
        header += f"Tipo: {doc['document_type']}\n"
        header += f"Total secciones: {doc.get('total_chunks', 0)}\n"

        org_lines = []
        if org.get("org_unidad_administrativa"):
            org_lines.append(f"Unidad Administrativa: {org['org_unidad_administrativa']}")
        if org.get("org_adscrita_a"):
            org_lines.append(f"Adscrita a: {org['org_adscrita_a']}")
        if org.get("org_asunto"):
            org_lines.append(f"Asunto: {org['org_asunto']}")
        if org.get("org_objetivo_general"):
            org_lines.append(f"Objetivo General: {org['org_objetivo_general']}")
        if org.get("org_normas_generales"):
            org_lines.append(f"Normas Generales: {org['org_normas_generales']}")
        if org.get("org_alcance"):
            org_lines.append(f"Alcance: {org['org_alcance']}")
        if org.get("org_destinatarios"):
            org_lines.append(f"Destinatarios: {org['org_destinatarios']}")
        if org.get("org_base_legal"):
            org_lines.append(f"Base Legal: {org['org_base_legal']}")

        if org_lines:
            header += "─" * 40 + "\n"
            header += "\n".join(org_lines)
            header += "\n"

        header += "─" * 40 + "\n"
        header += "CONTENIDO:\n\n"

        current_chars += len(header)
        if current_chars >= max_total_chars:
            parts.append(header + "  [contexto truncado por límite de tamaño]\n")
            break

        texts = doc.get("all_texts", [])
        metas = doc.get("all_metadatas", [])

        doc_content = []
        for i, (text, meta) in enumerate(zip(texts, metas)):
            section = meta.get("section_title", "") or meta.get("category_title", "")
            if section:
                doc_content.append(f"  [{i+1}] Sección: {section}")
            doc_content.append(f"  {text.strip()}")
            doc_content.append("")

        section_text = "\n".join(doc_content)

        # Verificar límite total
        if current_chars + len(section_text) > max_total_chars:
            remaining = max_total_chars - current_chars
            section_text = section_text[:remaining] + "\n  [contexto truncado]\n"
            parts.append(header + section_text)
            break

        parts.append(header + section_text)
        current_chars += len(section_text)

    return "\n\n".join(parts)


def format_results_table(results: List[Dict]) -> str:
    """Formato tabla Rich para terminal."""
    table = Table()
    table.add_column("#", style="cyan", justify="right")
    table.add_column("Score", style="green")
    table.add_column("Nivel", style="magenta")
    table.add_column("Artículo", style="yellow")
    table.add_column("Tipo", style="blue")
    table.add_column("Fuente", style="dim")

    for result in results:
        meta = result["metadata"]
        level_str = str(meta.get("kelsen_level", "?"))
        level_name = KELSEN_SHORT.get(level_str, level_str)

        table.add_row(
            str(result["rank"]),
            f"{result['relevance_score']}%",
            level_name,
            meta.get("article_title", "")[:15] or "-",
            meta.get("document_type", "")[:15],
            meta.get("source_file", "")[:30],
        )

    return table


def format_results_json(results: List[Dict], query: str, article_number: str = None) -> str:
    """Formato JSON para consumo programático."""
    output = {
        "query": query,
        "total_results": len(results),
        "article_exact_match": article_number if article_number else None,
        "results": [],
    }

    for r in results:
        meta = r["metadata"]
        level_str = str(meta.get("kelsen_level", "0"))
        output["results"].append(
            {
                "rank": r["rank"],
                "score": r["relevance_score"],
                "found_by": r["found_by"],
                "kelsen_level": int(level_str) if level_str.isdigit() else 0,
                "kelsen_name": KELSEN_LEVELS.get(level_str, "Desconocido"),
                "article": meta.get("article_title", ""),
                "document_type": meta.get("document_type", ""),
                "source_file": meta.get("source_file", ""),
                "text": r["text"],
            }
        )

    return _json.dumps(output, indent=2, ensure_ascii=False)


def format_results_context(results: List[Dict]) -> str:
    """Formato contexto plano para LLM (sin metadatos extra)."""
    context_parts = []
    for result in results[:10]:
        meta = result["metadata"]
        header_parts = []
        if meta.get("source_file"):
            header_parts.append(meta["source_file"])
        if meta.get("article_title"):
            header_parts.append(f"Artículo {meta['article_title']}")
        level_str = str(meta.get("kelsen_level", ""))
        if level_str:
            header_parts.append(KELSEN_LEVELS.get(level_str, ""))
        # Agregar contexto organizacional si existe
        org_parts = []
        if meta.get("org_unidad_administrativa"):
            org_parts.append(f"Unidad: {meta['org_unidad_administrativa']}")
        if meta.get("org_asunto"):
            org_parts.append(f"Asunto: {meta['org_asunto']}")
        if meta.get("org_objetivo_general"):
            org_parts.append(f"Objetivo: {meta['org_objetivo_general']}")
        if org_parts:
            header_parts.append(" | ".join(org_parts))
        header = " | ".join(filter(None, header_parts))
        context_parts.append(f"[{header}]\n{result['text']}")
    return "\n\n---\n\n".join(context_parts)


def _format_elapsed(seconds: float) -> str:
    """Formatea tiempo transcurrido en formato legible."""
    if seconds < 1:
        return f"{seconds*1000:.0f}ms"
    elif seconds < 60:
        return f"{seconds:.1f}s"
    else:
        mins = int(seconds // 60)
        secs = seconds % 60
        return f"{mins}m {secs:.1f}s"


@click.command(name="search")
@click.argument("query")
@click.option(
    "--level",
    "-l",
    type=click.Choice(["constitucion", "tratados", "leyes", "decretos", "resoluciones", "actos"]),
    help="Nivel Kelsen para filtrar",
)
@click.option("--institution", "-i", help="Institución emisora")
@click.option(
    "--vigency",
    type=click.Choice(["vigente", "derogada", "todas"]),
    default="todas",
    help="Estado de vigencia",
)
@click.option("--n-results", "-n", default=10, help="Número de resultados")
@click.option("--answer", "-a", is_flag=True, help="Generar respuesta con LLM")
@click.option(
    "--model",
    "-t",
    default=None,
    help="Modelo LLM: gemini-2.5-flash (default), gemma3:4b (ollama), llama3.2:3b (ollama)",
)
@click.option("--host", default=None, help="Host de ChromaDB (default: env o localhost)")
@click.option("--port", default=None, type=int, help="Puerto de ChromaDB (default: env o 8200)")
@click.option("--json", "-j", "json_output", is_flag=True, help="Salida JSON (programático)")
@click.option(
    "--context", "-c", "context_output", is_flag=True, help="Solo contexto para LLM (sin formato)"
)
@click.option("--quiet", "-q", is_flag=True, help="Sin output decorativo (solo resultados)")
@click.option("--plain", "-p", is_flag=True, help="Texto plano sin marco visual")
@click.option("--logs", is_flag=True, help="Mostrar INFO logs y tabla de resultados")
@click.option(
    "--expand", "-e",
    type=int, default=0,
    help="Expandir artículo con N vecinos (Parent-Child Retrieval)"
)
@click.option(
    "--validate", "-v", "validate_mode", is_flag=True,
    help="Modo validación: resuelve Base Legal y evalúa cumplimiento"
)
def search_documents(
    query: str,
    level: Optional[str],
    institution: Optional[str],
    vigency: str,
    n_results: int,
    answer: bool,
    model: Optional[str],
    host: Optional[str],
    port: Optional[int],
    json_output: bool,
    context_output: bool,
    quiet: bool,
    plain: bool,
    logs: bool,
    expand: int,
    validate_mode: bool,
):
    """
    Busca documentos legales con búsqueda híbrida (exacta + semántica).

    QUERY: Texto de búsqueda. Si incluye "Artículo X", busca exacto primero.

    Examples:
        model-legal search "Artículo 8 de la ley negro primero"
        model-legal search "jubilación militar" -a
        model-legal search "presupuesto" -l leyes
        model-legal search "mnp" -j                  # JSON para opencode
        model-legal search "IPSFA" -c                # Solo contexto para LLM
        model-legal search "pensión" -q -j           # Silencioso + JSON
        model-legal search "manual pace" -t gemma3:4b # Con modelo local ollama
        model-legal search "ley" -t gemini-2.5-flash  # Forzar gemini
        model-legal search "pensión" -p               # Texto plano sin marco
        model-legal search "Artículo 8" -e 2          # Expandir ±2 artículos
        model-legal search "evalúa cumplimiento" -v   # Validar con Base Legal

    Variables de entorno:
        MODEL_LEGAL_CHROMA_HOST:    Host de ChromaDB (default: env o localhost)
        MODEL_LEGAL_CHROMA_PORT:    Puerto de ChromaDB (default: env o 8200)
        MODEL_LEGAL_LLM_MODEL:      Modelo default (default: gemini-2.5-flash)
        MODEL_LEGAL_LLM_PROVIDER:   Provider default: gemini u ollama
        GEMINI_API_KEY:             API key para Google Gemini
    """
    start_time = time.time()
    try:
        # Suprimir logs INFO por defecto; solo mostrar con --logs
        if not logs:
            logging.getLogger().setLevel(logging.WARNING)
            for logger_name in ["chromadb", "sentence_transformers", "httpcore", "httpx"]:
                logging.getLogger(logger_name).setLevel(logging.WARNING)

        _, collection = _connect_chroma(host, port)

        where_filter = _build_where_filter(level, institution, vigency)

        # Detectar artículo en consulta
        article_match = _RE_ART.search(query)
        article_number = article_match.group(1) if article_match else None

        # ── Detección automática de modo de consulta ──────────────
        query_mode = _detect_query_mode(query)

        # ── Detección de modificadores de intención ───────────────
        modifiers = _detect_intent_modifiers(query)

        # ── Extraer términos de consulta para filtrado ────────────
        query_terms = _extract_query_terms(query)

        if query_mode == "organizational":
            # Pipeline organizacional: metadata → agrupación → contexto estructurado
            org_results = _search_organizational(collection, query, n_results=n_results * 2)

            if not org_results:
                # Fallback a búsqueda semántica si no hay resultados por metadata
                semantic_results = _search_semantic(
                    collection, query, n_results=n_results * 2, where_filter=where_filter
                )
                all_results = _merge_and_rank_results(None, semantic_results, None, n_results)
            else:
                all_results = _merge_and_rank_results(None, org_results, None, n_results)
                # Agrupar por documento con contexto relevante
                org_docs = _group_by_document(
                    all_results,
                    collection,
                    n_results=n_results,
                    query_terms=query_terms,
                    max_chunks_per_doc=5,
                )
        else:
            # Pipeline legal: exacta → fallback texto → semántica
            exact_result = None
            text_result = None

            if article_number:
                # Búsqueda exacta con variantes (8, 8º, 8°, 8ª)
                exact_result = _search_exact(collection, article_number, where_filter)

                # Si falla, buscar por texto contenido
                if not exact_result:
                    text_result = _search_by_article_text(collection, article_number, where_filter)

            # Búsqueda semántica
            semantic_results = _search_semantic(
                collection, query, n_results=n_results * 2, where_filter=where_filter
            )

            # Combinar: exacto/texto primero, luego semántico re-ordenado
            all_results = _merge_and_rank_results(
                exact_result or text_result, semantic_results, article_number, n_results
            )

            # Si hay artículo en consulta y ninguno fue encontrado por número,
            # re-ordenar resultados semánticos priorizando artículos con mismo número
            if article_number and not exact_result:
                all_results = _prioritize_article_number(all_results, article_number)

            org_docs = None

        # ── Parent-Child Retrieval: expandir artículo con vecinos ────
        expanded_context = None
        if expand > 0 and all_results:
            retriever = ParentChildRetriever(collection, window_size=expand)
            for result in all_results:
                if result.get("metadata", {}).get("article_title"):
                    expanded_context = retriever.expand_article_context(result)
                    break

        # ── Validation Mode: resolver Base Legal ─────────────────────
        validation_context = None
        if validate_mode and all_results:
            router = LegalRouter()
            resolver = CrossReferenceResolver(collection)

            first_result = all_results[0]
            full_doc_text = ""
            try:
                doc_chunks = collection.get(
                    where={"document_id": first_result["metadata"].get("document_id", "")},
                    include=["documents"],
                    limit=50,
                )
                if doc_chunks and doc_chunks["documents"]:
                    full_doc_text = "\n".join(doc_chunks["documents"][:10])
            except Exception:
                pass

            if full_doc_text:
                resolved = resolver.resolve_base_legal(full_doc_text)
                validation_context = resolver.format_cross_reference_context(resolved)
                if not logs:
                    console.print(f"[dim]Citas Base Legal encontradas: {len(resolved)}[/dim]")

        if not all_results:
            if json_output:
                click.echo(
                    _json.dumps(
                        {"query": query, "total_results": 0, "results": []}, ensure_ascii=False
                    )
                )
            else:
                console.print("[yellow]No se encontraron resultados[/yellow]")
            return

        # Output JSON (programático)
        if json_output:
            output = format_results_json(all_results, query, article_number)
            click.echo(output)
            return

        # Output contexto (para LLM)
        if context_output:
            if expanded_context:
                click.echo(expanded_context)
            elif validation_context:
                click.echo(validation_context)
            elif query_mode == "organizational" and org_docs:
                click.echo(_format_org_context(org_docs, query_terms))
            else:
                click.echo(format_results_context(all_results))
            return

        # Output terminal: logs y tabla solo con --logs
        if logs:
            if query_mode == "organizational":
                console.print("[cyan]Modo: organizacional[/cyan]")
            elif article_number:
                console.print(f"[cyan]Detectado: Artículo {article_number}[/cyan]")
                if exact_result:
                    console.print(
                        f"[green]Artículo {article_number} encontrado (búsqueda exacta)[/green]"
                    )
            console.print("[dim]Búsqueda semántica...[/dim]")
            table = format_results_table(all_results)
            table.title = f"Resultados para: '{query}'"
            console.print(table)
            console.print(f"\n[dim]Total: {len(all_results)} resultados[/dim]")

        # Generar respuesta con LLM
        use_llm = answer or os.getenv("GEMINI_API_KEY")
        if use_llm:
            llm_model = model or DEFAULT_MODEL
            router = LegalRouter()
            intent = router.detect_intent(query)

            if query_mode == "organizational" and org_docs:
                context = _format_org_context(org_docs, query_terms)
                llm_prompt = _build_org_prompt(query, context, modifiers)
            elif expanded_context:
                context = expanded_context
                llm_prompt = router.build_prompt(query, intent, context)
            elif validation_context:
                context = validation_context + "\n\n" + format_results_context(all_results)
                llm_prompt = router.build_prompt(
                    query, SearchIntent.VALIDATION, context,
                    metadata={"base_legal_citations": []}
                )
            else:
                context = format_results_context(all_results)
                llm_prompt = router.build_prompt(query, intent, context)

            generate_llm_response(query, context, llm_model, quiet, plain, prompt=llm_prompt)

    except Exception as e:
        if json_output:
            click.echo(_json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            console.print(f"[red]Error: {e}[/red]")
        raise click.ClickException(str(e))
    finally:
        elapsed = time.time() - start_time
        if not json_output and not context_output:
            console.print(f"\n[dim]⏱️  {_format_elapsed(elapsed)}[/dim]")
