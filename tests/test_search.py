"""
Tests para el módulo de búsqueda - detección de intención y enrutamiento de consultas.
"""
import os
import sys
import pytest

os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cli.commands.search_cmd import (
    _detect_query_mode,
    _detect_intent_modifiers,
    _build_instruction_suffix,
    _extract_query_terms,
    _build_llm_prompt,
    _build_org_prompt,
    _detect_provider,
    _INTENT_MODIFIERS,
)


# ── Detección de modo de consulta ─────────────────────────────────

class TestDetectQueryMode:
    """Pruebas para _detect_query_mode."""

    def test_articulo_es_legal(self):
        assert _detect_query_mode('Artículo 5 de la ley') == 'legal'

    def test_articulo_con_acentos(self):
        assert _detect_query_mode('Artículo 328 de la constitución') == 'legal'

    def test_ley_explicita(self):
        assert _detect_query_mode('ley orgánica de seguridad social') == 'legal'

    def test_decreto(self):
        assert _detect_query_mode('decreto 2166') == 'legal'

    def test_constitucion(self):
        assert _detect_query_mode('artículo de la constitución') == 'legal'

    def test_resolucion(self):
        assert _detect_query_mode('resolución ministerial') == 'legal'

    def test_tratado(self):
        assert _detect_query_mode('tratado internacional') == 'legal'

    def test_organizacional_departamento(self):
        assert _detect_query_mode('departamento de recursos humanos') == 'organizational'

    def test_organizacional_gerencia(self):
        assert _detect_query_mode('gerencia de operaciones') == 'organizational'

    def test_organizacional_manual(self):
        assert _detect_query_mode('manual de procedimientos') == 'organizational'

    def test_organizacional_direccion(self):
        assert _detect_query_mode('dirección administrativa') == 'organizational'

    def test_organizacional_unidad(self):
        assert _detect_query_mode('unidad de auditoría') == 'organizational'

    def test_organizacional_division(self):
        assert _detect_query_mode('división de finanzas') == 'organizational'

    def test_organizacional_instructivo(self):
        assert _detect_query_mode('instructivo interno') == 'organizational'

    def test_organizacional_lineamiento(self):
        assert _detect_query_mode('lineamientos institucionales') == 'organizational'

    def test_organizacional_doble_keyword(self):
        assert _detect_query_mode('departamento y unidad organizativa') == 'organizational'

    def test_legal_pension_no_org(self):
        assert _detect_query_mode('pensión de jubilación militar') == 'legal'

    def test_legal_generico(self):
        assert _detect_query_mode('derecho laboral venezolano') == 'legal'

    def test_ley_prioridad_sobre_org(self):
        """Si menciona ley y keyword org, debe prevalecer legal."""
        assert _detect_query_mode('ley del departamento de educación') == 'legal'

    def test_resumen_manual_es_org(self):
        assert _detect_query_mode('resumen del manual') == 'organizational'

    def test_base_legal_es_org(self):
        assert _detect_query_mode('base legal del manual') == 'organizational'


# ── Detección de modificadores de intención ────────────────────────

class TestDetectIntentModifiers:
    """Pruebas para _detect_intent_modifiers."""

    def test_no_resumas(self):
        mods = _detect_intent_modifiers('dame el texto no resumas')
        assert 'no_resumir' in mods

    def test_sin_resumir(self):
        mods = _detect_intent_modifiers('contenido sin resumir por favor')
        assert 'no_resumir' in mods

    def test_contenido_completo(self):
        mods = _detect_intent_modifiers('quiero el contenido completo')
        assert 'no_resumir' in mods

    def test_cita_fuente(self):
        mods = _detect_intent_modifiers('cita la fuente de esta información')
        assert 'citar_fuentes' in mods

    def test_cita_fuentes_plural(self):
        mods = _detect_intent_modifiers('cita las fuentes usadas')
        assert 'citar_fuentes' in mods

    def test_de_donde(self):
        mods = _detect_intent_modifiers('de dónde sacaste esa info')
        assert 'citar_fuentes' in mods

    def test_detallado(self):
        mods = _detect_intent_modifiers('respuesta detallada por favor')
        assert 'detallado' in mods

    def test_paso_a_paso(self):
        mods = _detect_intent_modifiers('explícalo paso a paso')
        assert 'detallado' in mods

    def test_en_detalle(self):
        mods = _detect_intent_modifiers('explícalo en detalle')
        assert 'detallado' in mods

    def test_multiples_modificadores(self):
        mods = _detect_intent_modifiers('no resumas y cita la fuente')
        assert 'no_resumir' in mods
        assert 'citar_fuentes' in mods

    def test_sin_modificadores(self):
        mods = _detect_intent_modifiers('qué dice el artículo 5')
        assert len(mods) == 0

    def test_mayusculas(self):
        """Debe funcionar con mayúsculas."""
        mods = _detect_intent_modifiers('NO RESUMAS el contenido')
        assert 'no_resumir' in mods

    def test_no_abrevies(self):
        mods = _detect_intent_modifiers('no abrevies la respuesta')
        assert 'no_resumir' in mods

    def test_referencia(self):
        mods = _detect_intent_modifiers('dame la referencia del documento')
        assert 'citar_fuentes' in mods


# ── Construcción de sufijos de instrucción ─────────────────────────

class TestBuildInstructionSuffix:
    """Pruebas para _build_instruction_suffix."""

    def test_sin_modificadores(self):
        suffix = _build_instruction_suffix([])
        assert suffix == ""

    def test_no_resumir(self):
        suffix = _build_instruction_suffix(['no_resumir'])
        assert 'NO resumas' in suffix
        assert 'contenido completo' in suffix.lower()

    def test_citar_fuentes_legal(self):
        suffix = _build_instruction_suffix(['citar_fuentes'], is_org=False)
        assert 'CITA las fuentes' in suffix
        assert 'artículo' in suffix

    def test_citar_fuentes_org(self):
        suffix = _build_instruction_suffix(['citar_fuentes'], is_org=True)
        assert 'CITA las fuentes' in suffix
        assert 'manual' in suffix

    def test_detallado(self):
        suffix = _build_instruction_suffix(['detallado'])
        assert 'detallada' in suffix
        assert 'exhaustiva' in suffix

    def test_combinacion(self):
        suffix = _build_instruction_suffix(['no_resumir', 'citar_fuentes', 'detallado'])
        assert 'INSTRUCCIONES ADICIONALES' in suffix
        assert 'NO resumas' in suffix
        assert 'CITA' in suffix
        assert 'detallada' in suffix

    def test_formato_lista(self):
        """Cada instrucción debe estar en formato de lista."""
        suffix = _build_instruction_suffix(['no_resumir', 'detallado'])
        lines = suffix.strip().split('\n')
        for line in lines[1:]:  # Skip header line
            assert line.startswith('- ')


# ── Extracción de términos de consulta ────────────────────────────

class TestExtractQueryTerms:
    """Pruebas para _extract_query_terms."""

    def test_excluye_stop_words(self):
        terms = _extract_query_terms('el artículo de la ley')
        assert 'el' not in terms
        assert 'de' not in terms
        assert 'la' not in terms

    def test_excluye_comandos(self):
        terms = _extract_query_terms('no resumas y cita la fuente')
        assert 'resumas' not in terms
        assert 'cita' not in terms
        assert 'fuente' not in terms

    def test_retener_sustantivos(self):
        terms = _extract_query_terms('jubilación militar IPSFA')
        assert 'jubilación' in terms
        assert 'militar' in terms
        assert 'ipsfa' in terms

    def test_palabras_cortas(self):
        """Palabras de menos de 3 caracteres se excluyen."""
        terms = _extract_query_terms('ley de ya')
        # 'ya' tiene 2 chars, 'de' tiene 2 chars, 'ley' tiene 3
        assert 'ley' in terms
        assert 'ya' not in terms

    def test_consulta_larga(self):
        terms = _extract_query_terms(
            'cuál es el procedimiento para solicitar pensión en el IPSFA'
        )
        assert 'procedimiento' in terms
        assert 'solicitar' in terms
        assert 'pensión' in terms
        assert 'ipsfa' in terms


# ── Construcción de prompts LLM ───────────────────────────────────

class TestBuildLLMPrompt:
    """Pruebas para _build_llm_prompt."""

    def test_prompt_incluye_contexto(self):
        prompt = _build_llm_prompt('consulta', 'contexto legal')
        assert 'CONTEXTO LEGAL:' in prompt
        assert 'contexto legal' in prompt
        assert 'consulta' in prompt
        assert 'RESPUESTA:' in prompt

    def test_prompt_con_modificadores(self):
        prompt = _build_llm_prompt('consulta', 'contexto', ['no_resumir'])
        assert 'NO resumas' in prompt

    def test_prompt_org_incluye_contexto(self):
        prompt = _build_org_prompt('consulta', 'contexto org')
        assert 'CONTEXTO ORGANIZACIONAL:' in prompt
        assert 'contexto org' in prompt
        assert 'CONSULTA:' in prompt

    def test_prompt_org_con_modificadores(self):
        prompt = _build_org_prompt('consulta', 'contexto', ['citar_fuentes'])
        assert 'nombre del documento/manual' in prompt


# ── Detección de provider LLM ─────────────────────────────────────

class TestDetectProvider:
    """Pruebas para _detect_provider."""

    def test_ollama_gemma(self):
        assert _detect_provider('gemma3:4b') == 'ollama'

    def test_ollama_llama(self):
        assert _detect_provider('llama3.2:3b') == 'ollama'

    def test_gemini(self):
        assert _detect_provider('gemini-2.5-flash') == 'gemini'

    def test_gemini_pro(self):
        assert _detect_provider('gemini-pro') == 'gemini'

    def test_default_gemini(self):
        assert _detect_provider('modelo-desconocido') == 'gemini'
