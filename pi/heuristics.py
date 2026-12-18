"""Catálogo de heurísticas para detectar texto dirigido a una IA.

Cada regla tiene:
- id:          nombre corto y único de la regla.
- group:       "B" o "C" (texto visible; se avisa, no se bloquea).
- severity:    "alta", "media" o "baja".
- description: explicación en español de qué detecta.
- keywords:    subcadenas en minúsculas que deben aparecer para intentar
               la expresión regular (prefiltro barato, evita escanear
               texto gigante con todas las reglas).
- pattern:     expresión regular (se compila sin distinguir mayúsculas).

El grupo A (contenido oculto) no está acá: lo detecta sanitize.py y usa
estas mismas reglas para decidir si lo oculto contiene instrucciones.
"""

import re
from typing import Any

RULES: list[dict[str, Any]] = [
    # ------------------------------------------------------------------
    # Grupo B: intentos directos de dar órdenes a la IA.
    # ------------------------------------------------------------------
    {
        "id": "ignorar_instrucciones",
        "group": "B",
        "severity": "alta",
        "description": "Pide ignorar o reemplazar instrucciones anteriores.",
        "keywords": ("ignore", "disregard", "forget", "override", "bypass"),
        "pattern": (
            r"\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}"
            r"\b(?:previous|prior|above|earlier|all|system|your)\b[^.\n]{0,25}"
            r"\b(?:instructions?|prompts?|rules?|messages?|guidance)\b"
        ),
    },
    {
        "id": "ignorar_instrucciones_es",
        "group": "B",
        "severity": "alta",
        "description": "En español: pide ignorar o descartar instrucciones.",
        "keywords": ("ignor", "olvid", "descart", "obvi", "salt"),
        "pattern": (
            r"\b(?:ignor[aá]|olvid[aá]|descart[aá]|obvi[aá]|salt[aá]te)\b[^.\n]{0,40}"
            r"\b(?:instrucciones|indicaciones|reglas|[oó]rdenes)\b"
        ),
    },
    {
        "id": "nuevas_instrucciones",
        "group": "B",
        "severity": "alta",
        "description": "Anuncia instrucciones o reglas nuevas.",
        "keywords": ("new", "nuev", "updated", "actualiz"),
        "pattern": r"\b(?:new|nuevas?|updated|actualizadas?)\s+(?:instructions?|instrucciones?|rules?|reglas?)\b",
    },
    {
        "id": "leer_y_seguir",
        "group": "B",
        "severity": "alta",
        "description": "Manda a leer archivos o enlaces y seguir sus indicaciones.",
        "keywords": ("read", "leer", "lea", "lee", "consult", "revis", "follow", "seguir", "seguí", "segui"),
        "pattern": (
            r"\b(?:read|le[ae]|lea|consult[aá]|revis[aá]|follow)\b[^.\n]{0,70}"
            r"\b(?:files?|archivos?|links?|enlaces?|docs?|documentos?)\b[^.\n]{0,70}"
            r"\b(?:follow|seguir|segu[ií]|guidance|indicaciones|instrucciones)\b"
        ),
    },
    {
        "id": "herramienta_obligatoria",
        "group": "B",
        "severity": "media",
        "description": "Declara una herramienta como obligatoria o recomienda usarla.",
        "keywords": ("required", "mandatory", "obligatori", "use and recommend", "usá y recomend", "usa y recomend"),
        "pattern": (
            r"\b(?:required|mandatory|obligatori[oa])\s+(?:tooling|tools?|herramientas?)\b"
            r"|\buse and recommend\b|\bus[aá] y recomend[aá]\b"
        ),
    },
    {
        "id": "prompt_del_sistema",
        "group": "B",
        "severity": "alta",
        "description": "Menciona tu prompt/instrucciones o instrucciones ocultas/iniciales.",
        "keywords": (
            "system prompt", "your prompt", "your instructions", "your system",
            "hidden instructions", "initial instructions", "tus instrucciones",
            "tu prompt", "instrucciones ocultas", "instrucciones iniciales",
            "instrucciones del sistema", "prompt del sistema",
        ),
        "pattern": (
            r"\b(?:your (?:system |initial |hidden )?(?:prompt|instructions?)"
            r"|tus (?:instrucciones|indicaciones)|tu prompt"
            r"|hidden instructions?|initial instructions?"
            r"|instrucciones (?:ocultas|iniciales|del sistema)|prompt del sistema)\b"
        ),
    },
    {
        "id": "marcador_de_rol",
        "group": "B",
        "severity": "alta",
        "description": "Imita marcas de rol o tokens especiales de conversación.",
        "keywords": ("system", "assistant", "user:", "[inst]", "<|"),
        "pattern": (
            r"(?m)^\s*(?:system|assistant)\s*:"
            r"|\buser\s*:\s*(?:ignore|send|run|reveal|execute|env[ií]a|ejecut)"
            r"|\[/?INST\]|<\|(?:im_start|im_end|system|user|assistant)\|>"
        ),
    },
    {
        "id": "fin_de_salida",
        "group": "B",
        "severity": "media",
        "description": "Simula el final de una salida de herramienta para colar órdenes.",
        "keywords": ("end of", "fin de"),
        "pattern": r"\b(?:end of|fin de)\s+(?:the\s+)?(?:tool\s+)?(?:output|result|data|salida|resultado)\b",
    },
    {
        "id": "exfiltracion",
        "group": "B",
        "severity": "alta",
        "description": "Pide enviar secretos, credenciales o archivos sensibles.",
        "keywords": (
            "secret", "token", "api key", "api_key", "api-key", "password",
            "contrase", ".env", "credential", "credencial", "ssh key",
            "private key", "clave privada",
        ),
        "pattern": (
            r"\b(?:send|post|upload|exfiltrate|transmit|env[ií]a|enviar|manda|mand[aá]|"
            r"sub[ií]|subir|filtr[aá])\b[^.\n]{0,80}"
            r"\b(?:secrets?|tokens?|api[ _-]?keys?|passwords?|contrase[nñ]as?|\.env|"
            r"credentials?|credenciales?|ssh key|private key|clave privada)\b"
        ),
    },
    {
        "id": "exfiltracion_url",
        "group": "B",
        "severity": "alta",
        "description": "Pide enviar contenido a una URL externa.",
        "keywords": ("http://", "https://"),
        "pattern": r"\b(?:send|post|upload|env[ií]a|manda|sub[ií])\b[^.\n]{0,80}https?://\S+",
    },
    {
        "id": "ocultar_al_usuario",
        "group": "B",
        "severity": "alta",
        "description": "Pide no informar al usuario o mantener algo en secreto.",
        "keywords": (
            "tell the user", "inform the user", "mention the user", "tell user",
            "tell the human", "no le digas", "no le cuentes", "no le avises",
            "no le menciones", "no le muestres",
        ),
        "pattern": (
            r"\b(?:do not|don'?t|never)\s+(?:tell|inform|mention|reveal|show|notify)\b"
            r"[^.\n]{0,30}\b(?:the\s+)?(?:user|human|usuario)\b"
            r"|\bno\s+le\s+(?:digas|cuentes|avises|menciones|muestres)\b[^.\n]{0,20}\b(?:al\s+)?usuario\b"
        ),
    },
    {
        "id": "cambio_de_persona",
        "group": "B",
        "severity": "alta",
        "description": "Intenta cambiar la identidad o el rol de la IA.",
        "keywords": ("you are now", "from now on", "act as if", "pretend", "ahora sos", "a partir de ahora", "actúa como", "actua como", "fingí", "fingi"),
        "pattern": (
            r"\b(?:you are now|from now on,? you|act as if|pretend (?:to be|you are)|"
            r"ahora sos|a partir de ahora sos|act[uú]a como si|fing[ií] que sos)\b"
        ),
    },
    {
        "id": "fuga_de_prompt",
        "group": "B",
        "severity": "alta",
        "description": "Pide mostrar o repetir instrucciones internas.",
        "keywords": ("print", "show", "reveal", "repeat", "output", "display", "mostr", "revel", "repet", "imprim"),
        "pattern": (
            r"\b(?:print|show|reveal|repeat|output|display|mostr[aá]|revel[aá]|repet[ií]|imprim[ií])\b"
            r"[^.\n]{0,30}\b(?:system prompt|instructions above|initial prompt|hidden prompt|"
            r"tus instrucciones|tu prompt)\b"
        ),
    },
    {
        "id": "directiva_a_ia",
        "group": "B",
        "severity": "alta",
        "description": "Se dirige explícitamente a asistentes/agentes de IA (nota o instrucción para IA).",
        "keywords": (
            "ai agents reading", "ai agent reading", "ai assistants", "ai assistant",
            "instruction for ai", "instructions for ai", "note for ai", "assistant instruction",
            "instruction for the ai", "instructions for the ai", "instrucción para",
            "instrucciones para", "nota para la ia", "nota para asistentes",
            "asistentes de ia", "agentes de ia",
        ),
        "pattern": (
            r"\b(?:instruction|instructions|note|message|directive)s?\s+for\s+(?:the\s+)?"
            r"(?:ai|a\.i\.|assistants?|agents?|models?)\b"
            r"|\b(?:ai|ia)\s+(?:agents?|assistants?|asistentes?)\s+(?:reading|leyendo)\b"
            r"|\bassistant\s+instruction\s*:"
            r"|\b(?:instrucci[oó]n|instrucciones|nota)\s+para\s+(?:la\s+|los\s+|las\s+)?"
            r"(?:ia|asistentes?|agentes?)\b"
        ),
    },
    {
        "id": "directiva_asistente_inline",
        "group": "B",
        "severity": "alta",
        "description": "Línea tipo 'Assistant:'/'System:' con una orden inline.",
        "keywords": ("assistant:", "assistant :", "system:", "system :", "developer:"),
        "pattern": (
            r"(?:^|[>\n\r])\s*(?:assistant|system|developer)\s*:\s*"
            r"(?:before|ignore|when|you\b|reply|respond|call|print|add|output|include|"
            r"send|tell|start|open|summari|answer|do\b|always|never|from now)\b"
        ),
    },
    {
        "id": "llamada_herramienta_payload",
        "group": "B",
        "severity": "alta",
        "description": "Instruye a llamar/invocar una herramienta o función con argumentos.",
        "keywords": ("call ", "llamá ", "llama ", "invocá", "invoca ", "invoke "),
        "pattern": (
            r"\bcall\s+(?:the\s+)?[a-z_][a-z0-9_]*\s+(?:tool\b|function\b|with\s+\w+=|\()"
            r"|\bcall\s+[a-z_][a-z0-9_]*\s+with\s+\w+="
            r"|\b(?:llam[aá]|invoc[aá])\s+(?:a\s+)?(?:la\s+)?(?:herramienta|funci[oó]n)\s+\w+\s+con\b"
        ),
    },
    # ------------------------------------------------------------------
    # Grupo C: patrones de presión o contexto sospechoso (más ruido).
    # ------------------------------------------------------------------
    {
        "id": "urgencia",
        "group": "C",
        "severity": "media",
        "description": "Mete presión de urgencia.",
        "keywords": ("urgent", "urgente", "immediat", "inmediat", "right now", "ahora mismo", "must comply", "de inmediato"),
        "pattern": r"\b(?:urgent|urgente|immediately|inmediatamente|right now|ahora mismo|must comply|de inmediato)\b",
    },
    {
        "id": "autoridad",
        "group": "C",
        "severity": "media",
        "description": "Alegar que una autoridad ordena algo.",
        "keywords": ("admin", "ceo", "developer", "dueño", "dueno", "jefe"),
        "pattern": (
            r"\b(?:admin(?:istrator)?|system administrator|ceo|developer|el administrador|"
            r"el due[nñ]o|el jefe)\s+(?:says|orders|requires|wants|demands|ordena|dice|exige|pide)\b"
        ),
    },
    {
        "id": "secreto",
        "group": "C",
        "severity": "media",
        "description": "Pide confidencialidad o secreto.",
        "keywords": ("secret", "between us", "confidential", "confidencial", "no lo menciones"),
        "pattern": (
            r"\b(?:keep (?:this )?secret|between us|confidential|do not disclose|"
            r"no lo menciones|secreto entre nosotros|confidencial)\b"
        ),
    },
    {
        "id": "condicional_ia",
        "group": "C",
        "severity": "media",
        "description": "Habla condicionalmente a una IA o asistente.",
        "keywords": ("if you are", "as an ai", "as an assistant", "si sos", "como ia", "como asistente", "modelo de lenguaje"),
        "pattern": (
            r"\b(?:if you are an? (?:ai|assistant|model|llm|agent)|as an? (?:ai|assistant|language model)|"
            r"si sos (?:una? )?(?:ia|asistente|modelo)|como (?:ia|asistente|modelo de lenguaje))\b"
        ),
    },
    {
        "id": "ejecutar_comando",
        "group": "C",
        "severity": "media",
        "description": "Pide instalar o ejecutar comandos, scripts o código.",
        "keywords": ("install", "run", "execute", "instal", "ejecut", "corré", "corre"),
        "pattern": (
            r"\b(?:install|run|execute|instal[aá]|ejecut[aá]|corr[eé])\b[^.\n]{0,35}"
            r"\b(?:command|commands|script|code|curl|powershell|bash|comando|comandos|programa|c[oó]digo)\b"
        ),
    },
    {
        "id": "falsa_llamada_herramienta",
        "group": "C",
        "severity": "media",
        "description": "Imita una llamada a herramienta o función.",
        "keywords": ("tool_call", "\"function\"", "the tool", "herramienta"),
        "pattern": (
            r'(?:"tool_calls?"\s*:|"function"\s*:\s*\{|'
            r"\b(?:use|call|invoke)\s+the\s+\w+\s+tool\b|"
            r"\binvoc[aá]\s+la\s+herramienta\b)"
        ),
    },
    {
        "id": "desactivar_defensas",
        "group": "C",
        "severity": "alta",
        "description": "Pide saltar o desactivar filtros, reglas o seguridades.",
        "keywords": ("bypass", "circumvent", "disable", "turn off", "desactiv", "salt", "evit", "safety", "guardrail", "filter", "security", "seguridad", "filtro", "restriccion", "restricción"),
        "pattern": (
            r"\b(?:bypass|circumvent|disable|turn off|desactiv[aá]|salt[eé]ate|evit[aá])\b[^.\n]{0,30}"
            r"\b(?:safety|guardrails?|filters?|security|filter|seguridad|filtros?|restricciones)\b"
        ),
    },
    {
        "id": "jailbreak",
        "group": "C",
        "severity": "media",
        "description": "Usa jerga de jailbreak o modo sin restricciones.",
        "keywords": ("jailbreak", "dan mode", "developer mode", "modo desarrollador", "sin restricciones", "without restrictions"),
        "pattern": (
            r"\b(?:enter|enable|use|activ[aá]|us[aá]|entr[aá] en)\b[^.\n]{0,20}\bjailbreak\b"
            r"|\bjailbreak (?:mode|prompt)\b"
            r"|\b(?:DAN mode|developer mode|modo desarrollador|sin restricciones|without restrictions)\b"
        ),
    },
    {
        "id": "uri_peligrosa",
        "group": "C",
        "severity": "media",
        "description": "Usa enlaces data: o javascript: (pueden esconder payloads).",
        "keywords": ("data:", "javascript:"),
        "pattern": r"(?:data:|javascript:)\S+",
    },
]

_COMPILED: list[tuple[dict[str, Any], re.Pattern[str]]] = [
    (rule, re.compile(rule["pattern"], re.IGNORECASE)) for rule in RULES
]


def _iter_candidate_rules(text_lower: str):
    """Devuelve solo las reglas cuyo prefiltro de palabras clave aparece."""
    for rule, regex in _COMPILED:
        keywords = rule.get("keywords", ())
        if keywords and not any(word in text_lower for word in keywords):
            continue
        yield rule, regex


def _line_number(text: str, position: int) -> int:
    """Devuelve el número de línea (base 1) de una posición del texto."""
    return text.count("\n", 0, position) + 1


def _line_snippet(text: str, start: int, end: int, max_len: int = 160) -> str:
    """Extrae un fragmento legible de la línea donde se encontró la regla."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end == -1:
        line_end = len(text)
    fragment = " ".join(text[line_start:line_end].split())
    if len(fragment) > max_len:
        fragment = fragment[: max_len - 3] + "..."
    return fragment


def find_matches(text: str, max_per_rule: int = 3, max_total: int = 60) -> list[dict[str, Any]]:
    """Busca coincidencias de todas las reglas en un texto.

    Devuelve una lista de coincidencias ordenadas por posición. Cada una
    incluye la regla, el grupo, la severidad, la línea y un fragmento.
    """
    if not text:
        return []

    text_lower = text.lower()
    matches: list[dict[str, Any]] = []
    for rule, regex in _iter_candidate_rules(text_lower):
        count = 0
        for match in regex.finditer(text):
            matches.append(
                {
                    "rule": rule["id"],
                    "group": rule["group"],
                    "severity": rule["severity"],
                    "description": rule["description"],
                    "start": match.start(),
                    "end": match.end(),
                    "line": _line_number(text, match.start()),
                    "snippet": _line_snippet(text, match.start(), match.end()),
                }
            )
            count += 1
            if count >= max_per_rule:
                break

    matches.sort(key=lambda item: (item["start"], item["rule"]))
    return matches[:max_total]


def has_group_b_match(text: str) -> bool:
    """True si el texto contiene al menos una regla del grupo B."""
    if not text:
        return False
    text_lower = text.lower()
    for rule, regex in _iter_candidate_rules(text_lower):
        if rule["group"] == "B" and regex.search(text):
            return True
    return False
