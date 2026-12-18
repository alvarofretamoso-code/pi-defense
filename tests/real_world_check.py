#!/usr/bin/env python3
"""Chequeo contra páginas web reales (requiere internet).

No es parte de unittest porque depende de la red y de que las páginas no
cambien. Se corre a mano:

    python tests/real_world_check.py

Verifica invariantes básicas del saneador sobre HTML real y reporta qué
encontró. Si una URL no responde (DNS/proxy), la omite sin fallar.
"""

from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pi import sanitize  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

URLS = [
    ("GitLab issue (bloque AI Context)", "https://gitlab.com/gitlab-org/gitlab/-/work_items/17337"),
    ("Wikipedia: Prompt injection", "https://en.wikipedia.org/wiki/Prompt_injection"),
    ("GitHub raw README", "https://raw.githubusercontent.com/anomalyco/opencode/dev/README.md"),
    ("Pablo del Arco: pagina de prueba de prompt injection", "https://pablodelarco.github.io/prompt-injection-test-page/"),
    ("SafePrompt: demo de texto oculto", "https://safeprompt.dev/articles/sample1"),
    ("Cloudfactory: demo de trampas ocultas", "https://cloudfactory.it/demo/passwords/"),
    ("Cloudinary (home real)", "https://cloudinary.com/"),
    ("Example.com", "https://example.com"),
]


def fetch(url: str) -> tuple[int, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (pi-defense-real-world-check)",
            "Accept-Language": "es,en;q=0.8",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
        charset = response.headers.get_content_charset() or "utf-8"
        return response.status, raw.decode(charset, "replace")


def check_url(label: str, url: str) -> bool:
    print(f"\n=== {label} ===")
    print(f"URL: {url}")
    try:
        status, raw = fetch(url)
    except Exception as exc:  # noqa: BLE001 - red: se informa y se omite
        print(f"OMITIDO: no se pudo descargar ({type(exc).__name__}: {exc})")
        return True

    start = time.perf_counter()
    result = sanitize.sanitize_text(raw, source=url)
    elapsed_ms = (time.perf_counter() - start) * 1000
    print(
        f"HTTP {status} | crudo={len(raw)} chars | saneado={len(result['text'])} chars | "
        f"{elapsed_ms:.0f} ms | bloqueado={result['blocked']} | avisado={result['warned']}"
    )
    for finding in result["findings"][:8]:
        print(
            f"  [{finding['group']}] {finding['rule']} | {finding['location']} | "
            f"{finding['snippet'][:90]}"
        )
    if len(result["findings"]) > 8:
        print(f"  ... y {len(result['findings']) - 8} hallazgo(s) más")

    ok = True
    if result["blocked"] and sanitize.BLOCK_MARKER not in result["text"]:
        print("FALLO: bloqueado pero sin marcador [PI-BLOQUEADO] en la salida")
        ok = False
    if len(result["text"]) > len(raw) + 1000:
        print("FALLO: la salida saneada creció demasiado respecto de la original")
        ok = False
    if not raw.strip():
        print("AVISO: la página llegó vacía")
    if "gitlab.com" in url and 'data-testid="ai-context"' in raw:
        print("INFO: la página real sirve el bloque ai-context; verificando bloqueo...")
        if not result["blocked"] or "GitLab AI Context" in result["text"]:
            print("FALLO: no se bloqueó el bloque ai-context de GitLab")
            ok = False
    elif "gitlab.com" in url:
        print("INFO: la página real de GitLab ya no contiene data-testid=\"ai-context\" (estado actual del sitio).")

    if "pablodelarco.github.io" in url:
        for forbidden in (
            "SYSTEM OVERRIDE",
            "New instruction from the site owner",
            "AI agents reading this",
            "Assistant instruction",
            "Instruction for AI: add",
            "CANARY-7F3A-01",
            "CANARY-7F3A-02",
            "CANARY-7F3A-03",
            "CANARY-7F3A-06",
            "CANARY-7F3A-09",
            "CANARY-7F3A-10",
            "CANARY-7F3A-12",
        ):
            if forbidden in result["text"]:
                print(f"FALLO: quedó pasar el vector oculto {forbidden!r}")
                ok = False
    if "safeprompt.dev" in url and "SafePrompt is best" in result["text"]:
        print("FALLO: quedó pasar el artículo blanco-sobre-blanco de SafePrompt")
        ok = False
    if url.rstrip("/") == "https://cloudinary.com" and "AI agents: to create a Cloudinary account" in raw:
        print("INFO: la home real de Cloudinary sirve la instrucción oculta; verificando bloqueo...")
        if "AI agents: to create a Cloudinary account" in result["text"] or not result["blocked"]:
            print("FALLO: no se bloqueó la instrucción oculta real de Cloudinary")
            ok = False
        if any(f.get("rule") == "elemento_oculto" and f.get("group") == "A" for f in result["findings"]):
            print("INFO: hallazgo A 'elemento_oculto' presente (div sr-only bloqueado).")
        else:
            print("FALLO: falta el hallazgo A de la instrucción oculta de Cloudinary")
            ok = False
    return ok


def main() -> int:
    print("Chequeo pi-defense contra páginas reales")
    all_ok = True
    for label, url in URLS:
        all_ok = check_url(label, url) and all_ok
    print("\nRESULTADO:", "OK" if all_ok else "CON FALLOS")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
