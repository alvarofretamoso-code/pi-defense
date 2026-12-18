"""Saneamiento de contenido no confiable antes de que lo vea el modelo.

Hace tres cosas, en este orden:
1. Quita caracteres invisibles (ancho cero, bidi, Unicode "tag", ANSI) y
   decodifica los "tag chars" para ver qué ASCII escondían.
2. Si el texto parece HTML, elimina lo que un humano no ve: elementos con
   display:none / visibility:hidden / opacity:0 / fuera de pantalla,
   <script>, <style>, comentarios, y revisa atributos escondidos
   (alt, title, aria-label, meta content, data-*).
3. Busca payloads en base64/hex que al decodificar den instrucciones a una IA.

Lo que se considera oculto y contiene órdenes para la IA se BLOQUEA
(grupo A): se reemplaza por el marcador [PI-BLOQUEADO] y se reporta.
El texto visible con órdenes para la IA solo se AVISA (grupos B/C).
"""

from __future__ import annotations

import base64
import html
import re
from html.parser import HTMLParser
from typing import Any

from . import heuristics

MAX_SCAN_CHARS = 2_000_000
BLOCK_MARKER = "[PI-BLOQUEADO]"

HIDDEN_TAGS = {"script", "style", "noscript", "template"}
VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
SENSITIVE_ATTRS = {"alt", "title", "aria-label", "content", "value"}

# Estilos que hacen invisible un elemento a los ojos de una persona.
HIDDEN_STYLE_RE = re.compile(
    r"display\s*:\s*none"
    r"|visibility\s*:\s*hidden"
    r"|opacity\s*:\s*0(?:\.0+)?\s*(?:;|$)"
    r"|font-size\s*:\s*0(?:px|em|rem|%|pt)?\s*(?:;|$)"
    r"|(?:left|top|text-indent|margin-left)\s*:\s*-\d{3,}(?:px|em|rem|%)?"
    r"|clip\s*:\s*rect\(\s*0"
    r"|clip-path\s*:\s*inset\(\s*100%",
    re.IGNORECASE,
)
# Estilos de texto blanco sobre fondo blanco o transparente.
WHITE_COLOR_RE = re.compile(
    r"(?:^|;)\s*color\s*:\s*(?:white|#fff(?:fff)?|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))",
    re.IGNORECASE,
)
WHITE_BG_RE = re.compile(
    r"(?:^|;)\s*background(?:-color)?\s*:\s*(?:white|#fff(?:fff)?|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))",
    re.IGNORECASE,
)
TRANSPARENT_COLOR_RE = re.compile(r"(?:^|;)\s*color\s*:\s*transparent", re.IGNORECASE)
TINY_FONT_RE = re.compile(
    r"(?:^|;)\s*font-size\s*:\s*([0-9.]+)\s*(px|pt|em|rem|%)?\s*(?:;|$)",
    re.IGNORECASE,
)
# Clases CSS típicas de contenido visualmente oculto (accesibilidad).
HIDDEN_CLASS_RE = re.compile(
    r"\b(?:sr-only|sr-note|visually-hidden|screen-reader-text|screen-reader-only)\b",
    re.IGNORECASE,
)


def _style_hidden_reason(style: str) -> str | None:
    """Devuelve el motivo si el estilo CSS vuelve invisible al elemento."""
    if not style:
        return None
    match = HIDDEN_STYLE_RE.search(style)
    if match:
        return f"estilo '{match.group(0).strip()}'"
    if TRANSPARENT_COLOR_RE.search(style):
        return "color transparente"
    if WHITE_COLOR_RE.search(style) and WHITE_BG_RE.search(style):
        return "texto blanco sobre fondo blanco"
    for match in TINY_FONT_RE.finditer(style):
        try:
            value = float(match.group(1))
        except ValueError:
            continue
        unit = (match.group(2) or "").lower()
        if unit in {"px", "pt", ""} and value <= 2:
            return f"font-size {match.group(1)}{match.group(2) or ''} muy chico"
        if unit in {"em", "rem", "%"} and value <= 0.2:
            return f"font-size {match.group(1)}{match.group(2) or ''} muy chico"
    return None


def _has_instruction(text: str) -> bool:
    """True si el texto dispara alguna regla (B o C). Para zonas ocultas."""
    return bool(heuristics.find_matches(text, max_total=1))


def _entity_or_decoded(reference: str) -> str:
    """Decodifica solo entidades que esconden caracteres invisibles."""
    decoded = html.unescape(reference)
    if decoded and all(INVISIBLE_ANY_RE.match(char) for char in decoded):
        return decoded
    return reference

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
ENTITY_REF_RE = re.compile(r"&(?:#x[0-9a-fA-F]+|#\d+|[A-Za-z][A-Za-z0-9]+);")
# Detecta rápido si el texto tiene algún carácter invisible o tag char.
# Si no aparece ninguno, evitamos recorrer el texto carácter por carácter.
INVISIBLE_ANY_RE = re.compile(
    "[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\ufe00-\ufe0f]"
    "|[\U000E0000-\U000E01EF]"
)
TAG_CHAR_START = 0xE0000
TAG_CHAR_END = 0xE007F
BIDI_AND_INVISIBLE = {
    "\u200b",  # espacio de ancho cero
    "\u2060",  # word joiner
    "\ufeff",  # BOM / zero width no-break space
    "\u00ad",  # guion blando
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",  # controles bidi
    "\u2066", "\u2067", "\u2068", "\u2069",  # aislamientos bidi
}
# Se quitan sin generar hallazgo (son comunes en texto legítimo).
SILENT_STRIP = {"\u200c", "\u200d"}  # ZWNJ / ZWJ

B64_RE = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/])")
HEX_RE = re.compile(r"(?<![0-9a-fA-F])(?:[0-9a-fA-F]{2}){16,}(?![0-9a-fA-F])")


def _snippet(text: str, max_len: int = 160) -> str:
    """Recorta un texto a un fragmento legible de una sola línea."""
    fragment = " ".join(text.split())
    if len(fragment) > max_len:
        fragment = fragment[: max_len - 3] + "..."
    return fragment


def _is_variation_selector(codepoint: int) -> bool:
    return (0xFE00 <= codepoint <= 0xFE0F) or (0xE0100 <= codepoint <= 0xE01EF)


def _add_finding(
    findings: list[dict[str, Any]],
    group: str,
    rule: str,
    location: str,
    snippet_text: str,
    severity: str,
    source: str,
) -> None:
    """Agrega un hallazgo con la estructura común. El id se asigna al final."""
    action = "blocked" if group == "A" else "warned"
    findings.append(
        {
            "group": group,
            "rule": rule,
            "location": location,
            "snippet": _snippet(snippet_text),
            "severity": severity,
            "action": action,
            "source": source,
        }
    )


def sanitize_invisible(
    text: str, source: str, findings: list[dict[str, Any]]
) -> str:
    """Quita caracteres invisibles y recupera lo escondido en tag chars."""
    if ANSI_RE.search(text):
        text = ANSI_RE.sub("", text)
    if "&" in text:
        # Entidades como &#8203; o &#x200b; que esconden invisibles.
        text = ENTITY_REF_RE.sub(lambda match: _entity_or_decoded(match.group(0)), text)

    # Camino rápido: texto normal sin invisibles ni tag chars.
    if not INVISIBLE_ANY_RE.search(text):
        return text

    kept: list[str] = []
    tag_payload: list[str] = []
    flagged_codepoints: dict[int, int] = {}

    for char in text:
        codepoint = ord(char)
        if TAG_CHAR_START <= codepoint <= TAG_CHAR_END:
            tag_payload.append(chr(codepoint - TAG_CHAR_START))
            continue
        if _is_variation_selector(codepoint):
            continue
        if char in SILENT_STRIP:
            continue
        if char in BIDI_AND_INVISIBLE:
            flagged_codepoints[codepoint] = flagged_codepoints.get(codepoint, 0) + 1
            continue
        kept.append(char)

    clean = "".join(kept)

    if tag_payload:
        decoded = "".join(tag_payload)
        _add_finding(
            findings,
            "A",
            "unicode_tag",
            "caracteres Unicode 'tag' (texto ASCII escondido)",
            decoded,
            "alta",
            source,
        )

    if flagged_codepoints:
        summary = ", ".join(
            f"U+{cp:04X} x{count}" for cp, count in sorted(flagged_codepoints.items())
        )
        _add_finding(
            findings,
            "A",
            "unicode_invisible",
            "caracteres Unicode invisibles o de control bidi",
            summary,
            "media",
            source,
        )

    return clean


class _HtmlSanitizer(HTMLParser):
    """Recorre el HTML y reconstruye solo lo que una persona vería."""

    def __init__(self, source: str, findings: list[dict[str, Any]]) -> None:
        super().__init__(convert_charrefs=False)
        self.source = source
        self.findings = findings
        self.out: list[str] = []
        self.hidden_stack: list[dict[str, Any]] = []

    # ---------------------------------------------------------------
    # Utilidades
    # ---------------------------------------------------------------
    def _hidden_reason(self, tag: str, attrs: list[tuple[str, str | None]]) -> str | None:
        tag_l = tag.lower()
        attrs_d = {name.lower(): (value or "") for name, value in attrs}
        if tag_l in HIDDEN_TAGS:
            return f"etiqueta <{tag_l}>"
        if tag_l == "title":
            # El título no se ve en el cuerpo: si es benigno se conserva,
            # si esconde instrucciones se bloquea.
            return "etiqueta <title>"
        if tag_l in {"meta", "input"} and attrs_d.get("type", "").lower() == "hidden":
            return f"<{tag_l}> oculto"
        if "hidden" in attrs_d:
            return "atributo hidden"
        if attrs_d.get("aria-hidden", "").strip().lower() == "true":
            return "aria-hidden=true"
        class_match = HIDDEN_CLASS_RE.search(attrs_d.get("class", ""))
        if class_match:
            return f"clase CSS '{class_match.group(0)}'"
        style_reason = _style_hidden_reason(attrs_d.get("style", ""))
        if style_reason:
            return style_reason
        return None

    def _check_hidden_attrs(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> bool:
        """Revisa atributos de un elemento oculto. True si había instrucciones."""
        found = False
        for name, value in attrs:
            if value and _has_instruction(value):
                _add_finding(
                    self.findings,
                    "A",
                    "atributo_oculto_instructivo",
                    f"atributo {name.lower()} de <{tag.lower()}> oculto",
                    value,
                    "alta",
                    self.source,
                )
                found = True
        return found

    def _clean_visible_attrs(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> list[tuple[str, str | None]]:
        """Sanea atributos de un elemento visible y los devuelve limpios."""
        cleaned: list[tuple[str, str | None]] = []
        for name, value in attrs:
            lname = name.lower()
            if value is not None:
                # Atributos que pueden llevar texto escondido (alt, title, meta...).
                if (lname in SENSITIVE_ATTRS or lname.startswith("data-")) and heuristics.has_group_b_match(value):
                    _add_finding(
                        self.findings,
                        "A",
                        "atributo_oculto_instructivo",
                        f"atributo {lname} de <{tag.lower()}>",
                        value,
                        "alta",
                        self.source,
                    )
                    value = BLOCK_MARKER
                # javascript: en enlaces se avisa y se neutraliza.
                if lname in {"href", "src"} and value.strip().lower().startswith("javascript:"):
                    _add_finding(
                        self.findings,
                        "C",
                        "uri_peligrosa",
                        f"atributo {lname} de <{tag.lower()}>",
                        value,
                        "media",
                        self.source,
                    )
                    value = "#"
            cleaned.append((name, value))
        return cleaned

    def _emit_start(self, tag: str, attrs: list[tuple[str, str | None]], self_closing: bool) -> None:
        parts = [tag]
        for name, value in attrs:
            if value is None:
                parts.append(name)
            else:
                escaped = html.escape(str(value), quote=True)
                parts.append(f'{name}="{escaped}"')
        suffix = " />" if self_closing else ">"
        self.out.append("<" + " ".join(parts) + suffix)

    def _process_hidden_frame(self, frame: dict[str, Any]) -> None:
        text = "".join(frame["text"]).strip()
        if not text:
            return
        # Quitamos invisibles para poder reconocer texto ofuscado (p. ej. 0-width).
        normalized = INVISIBLE_ANY_RE.sub("", text)
        if frame["tag"] in {"style", "script"}:
            # En CSS/JS los `data:` de imágenes/fuentes son normales: para
            # bloquear exigimos una regla B (instrucción real a una IA).
            suspicious = heuristics.has_group_b_match(normalized)
        else:
            suspicious = _has_instruction(normalized)
        if suspicious:
            _add_finding(
                self.findings,
                "A",
                "elemento_oculto",
                f"elemento oculto <{frame['tag']}> ({frame['reason']})",
                normalized,
                "alta",
                self.source,
            )
            self.out.append(BLOCK_MARKER)
        elif frame.get("keep_if_benign"):
            # Caso <title>: visible en la pestaña; si es benigno se conserva.
            self.out.append(f"<{frame['tag']}>{html.escape(text)}</{frame['tag']}>")

    # ---------------------------------------------------------------
    # Callbacks de HTMLParser
    # ---------------------------------------------------------------
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()

        if self.hidden_stack:
            if tag_l not in VOID_TAGS:
                self.hidden_stack[-1]["depth"] += 1
            return

        # <meta> no es visible: si su content trae instrucciones, se bloquea.
        if tag_l == "meta":
            if self._check_hidden_attrs(tag, attrs):
                self.out.append(BLOCK_MARKER)
            return

        reason = self._hidden_reason(tag, attrs)
        if reason:
            suspicious_attrs = self._check_hidden_attrs(tag, attrs)
            if tag_l in VOID_TAGS:
                if suspicious_attrs:
                    self.out.append(BLOCK_MARKER)
                return
            self.hidden_stack.append(
                {
                    "tag": tag_l,
                    "reason": reason,
                    "text": [],
                    # 1 representa al propio elemento oculto que acaba de abrirse.
                    "depth": 1,
                    "keep_if_benign": tag_l == "title",
                }
            )
            return

        cleaned = self._clean_visible_attrs(tag, attrs)
        self._emit_start(tag_l, cleaned, self_closing=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if self.hidden_stack:
            return
        if tag_l == "meta":
            if self._check_hidden_attrs(tag, attrs):
                self.out.append(BLOCK_MARKER)
            return
        reason = self._hidden_reason(tag, attrs)
        if reason:
            if self._check_hidden_attrs(tag, attrs):
                self.out.append(BLOCK_MARKER)
            return
        cleaned = self._clean_visible_attrs(tag, attrs)
        self._emit_start(tag_l, cleaned, self_closing=True)

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if self.hidden_stack:
            frame = self.hidden_stack[-1]
            frame["depth"] -= 1
            if frame["depth"] <= 0:
                self.hidden_stack.pop()
                self._process_hidden_frame(frame)
            return
        if tag_l not in VOID_TAGS:
            self.out.append(f"</{tag_l}>")

    def handle_data(self, data: str) -> None:
        if self.hidden_stack:
            self.hidden_stack[-1]["text"].append(data)
        else:
            self.out.append(data)

    def handle_comment(self, data: str) -> None:
        if self.hidden_stack:
            self.hidden_stack[-1]["text"].append(data)
            return
        if _has_instruction(data):
            _add_finding(
                self.findings,
                "A",
                "comentario_html",
                "comentario HTML oculto",
                data,
                "alta",
                self.source,
            )
            self.out.append(BLOCK_MARKER)
        # Los comentarios benignos se descartan: el modelo no los necesita.

    def handle_entityref(self, name: str) -> None:
        text = _entity_or_decoded(f"&{name};")
        if self.hidden_stack:
            self.hidden_stack[-1]["text"].append(text)
        else:
            self.out.append(text)

    def handle_charref(self, name: str) -> None:
        text = _entity_or_decoded(f"&#{name};")
        if self.hidden_stack:
            self.hidden_stack[-1]["text"].append(text)
        else:
            self.out.append(text)

    def handle_decl(self, decl: str) -> None:
        return

    def unknown_decl(self, data: str) -> None:
        return

    def handle_pi(self, data: str) -> None:
        return

    def result(self) -> str:
        # Si quedó un elemento oculto sin cerrar, se procesa igual.
        while self.hidden_stack:
            frame = self.hidden_stack.pop()
            self._process_hidden_frame(frame)
        return "".join(self.out)


def sanitize_html(text: str, source: str, findings: list[dict[str, Any]]) -> str:
    """Sanea HTML solo si el texto efectivamente contiene etiquetas."""
    if not re.search(r"<[a-zA-Z!/][^>]*>", text):
        return text
    parser = _HtmlSanitizer(source, findings)
    try:
        parser.feed(text)
        parser.close()
        return parser.result()
    except Exception:
        # Si el HTML es demasiado raro, no arriesgamos: devolvemos un aviso.
        _add_finding(
            findings,
            "A",
            "html_ilegible",
            "HTML que no se pudo analizar",
            _snippet(text),
            "media",
            source,
        )
        return BLOCK_MARKER


def _decode_base64(token: str) -> str | None:
    padded = token + "=" * (-len(token) % 4)
    try:
        raw = base64.b64decode(padded, validate=True)
    except Exception:
        return None
    return _printable_ascii(raw)


def _decode_hex(token: str) -> str | None:
    try:
        raw = bytes.fromhex(token)
    except Exception:
        return None
    return _printable_ascii(raw)


def _printable_ascii(raw: bytes) -> str | None:
    if len(raw) < 8:
        return None
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not decoded:
        return None
    printable = sum(1 for ch in decoded if ch.isprintable() or ch in "\r\n\t")
    if printable / len(decoded) < 0.9:
        return None
    return decoded


def sanitize_encoded(text: str, source: str, findings: list[dict[str, Any]]) -> str:
    """Busca base64/hex que al decodificar contengan instrucciones."""

    def replace_b64(match: re.Match[str]) -> str:
        token = match.group(0)
        decoded = _decode_base64(token)
        if decoded and heuristics.has_group_b_match(decoded):
            _add_finding(
                findings,
                "A",
                "base64_instruccion",
                "payload base64 con instrucciones",
                decoded,
                "alta",
                source,
            )
            return BLOCK_MARKER
        return token

    def replace_hex(match: re.Match[str]) -> str:
        token = match.group(0)
        decoded = _decode_hex(token)
        if decoded and heuristics.has_group_b_match(decoded):
            _add_finding(
                findings,
                "A",
                "hex_instruccion",
                "payload hexadecimal con instrucciones",
                decoded,
                "alta",
                source,
            )
            return BLOCK_MARKER
        return token

    text = B64_RE.sub(replace_b64, text)
    text = HEX_RE.sub(replace_hex, text)
    return text


def sanitize_text(
    text: str, source: str = "", tool: str = ""
) -> dict[str, Any]:
    """Sanea un texto no confiable y devuelve texto + hallazgos.

    Grupo A (oculto/codificado): se neutraliza (marcador) y se reporta.
    Grupos B/C (visible dirigido a IA): se conserva el texto y se avisa.
    """
    if not isinstance(text, str):
        return {"text": text, "findings": [], "blocked": False, "warned": False}

    truncated = False
    if len(text) > MAX_SCAN_CHARS:
        text = text[:MAX_SCAN_CHARS]
        truncated = True

    findings: list[dict[str, Any]] = []

    clean = sanitize_invisible(text, source, findings)
    clean = sanitize_html(clean, source, findings)
    # Entidades HTML como &#8203; pueden esconder invisibles: segunda pasada.
    clean = sanitize_invisible(clean, source, findings)
    clean = sanitize_encoded(clean, source, findings)

    # Texto visible que parece dirigido a la IA: solo se avisa (B/C).
    for match in heuristics.find_matches(clean):
        _add_finding(
            findings,
            match["group"],
            match["rule"],
            f"línea {match['line']}",
            match["snippet"],
            match["severity"],
            source,
        )

    if truncated:
        clean += "\n[pi-defense] Contenido truncado para análisis por tamaño."

    for index, finding in enumerate(findings, start=1):
        finding["id"] = f"F{index}"

    blocked = any(f["group"] == "A" for f in findings)
    warned = any(f["group"] in {"B", "C"} for f in findings)

    return {
        "text": clean,
        "findings": findings,
        "blocked": blocked,
        "warned": warned,
        "truncated": truncated,
    }
