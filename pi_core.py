#!/usr/bin/env python3
"""Punto de entrada CLI de pi-defense.

El adaptador de opencode (TypeScript) invoca este archivo pasando un JSON
por la entrada estándar y recibe otro JSON por la salida estándar.

Subcomandos:
  sanitize       Analiza un texto y devuelve texto saneado + hallazgos.
  chat_message   Registra un mensaje del usuario (baseline / addendum).
  before_tool    Decide si una herramienta puede ejecutarse.
  after_tool     Sanea el resultado de una herramienta y guarda hallazgos.
  command        Ejecuta un comando de control (/pi-approve, /pi-abort, ...).
  report         Devuelve el informe de la sesión en Markdown o JSON.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from pi import fsm, report, sanitize

# En Windows la consola suele usar cp1252; forzamos UTF-8 para el JSON.
if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _read_payload() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("el payload debe ser un objeto JSON")
    return data


def _state_dir(payload: dict[str, Any]) -> str:
    value = payload.get("state_dir")
    if not value:
        raise ValueError("falta 'state_dir' en el payload")
    return str(value)


def _dispatch(command: str, payload: dict[str, Any]) -> dict[str, Any]:
    if command == "sanitize":
        result = sanitize.sanitize_text(
            payload.get("text", ""),
            source=str(payload.get("source", "")),
            tool=str(payload.get("tool", "")),
        )
        result["ok"] = True
        return result

    if command == "chat_message":
        state = fsm.on_user_message(
            _state_dir(payload),
            str(payload.get("session_id", "default")),
            str(payload.get("text", "")),
        )
        return {
            "ok": True,
            "phase": state["phase"],
            "instance": state["instance"],
            "baseline_count": len(state.get("baseline", [])),
        }

    if command == "before_tool":
        result = fsm.check_tool(
            _state_dir(payload),
            str(payload.get("session_id", "default")),
            str(payload.get("tool", "")),
            payload.get("args"),
        )
        result["ok"] = True
        return result

    if command == "after_tool":
        state_dir = _state_dir(payload)
        session_id = str(payload.get("session_id", "default"))
        tool = str(payload.get("tool", ""))
        args = payload.get("args", {})
        output = payload.get("output", "")

        if not isinstance(output, str) or not output:
            return {
                "ok": True,
                "skipped": True,
                "text": output if isinstance(output, str) else "",
                "findings": [],
                "blocked": False,
                "warned": False,
                "banner": "",
            }

        # En OFF no se escanea nada (el adaptador ya sale antes; esto es
        # defensa extra si se invoca el CLI directamente).
        state = fsm.load_state(state_dir, session_id)
        if state.get("phase", "OFF") == "OFF":
            return {
                "ok": True,
                "skipped": True,
                "skip_reason": "inactivo",
                "text": output,
                "findings": [],
                "blocked": False,
                "warned": False,
                "banner": "",
            }

        skip, reason = fsm.should_skip_scan(tool, args)
        if skip:
            return {
                "ok": True,
                "skipped": True,
                "skip_reason": reason,
                "text": output,
                "findings": [],
                "blocked": False,
                "warned": False,
                "banner": "",
            }

        source = fsm.describe_source(tool, args)
        result = sanitize.sanitize_text(output, source=source, tool=tool)
        recorded = fsm.record_findings(state_dir, session_id, result["findings"], source=source)
        banner = report.build_banner(result, source)
        text = f"{banner}\n{result['text']}" if banner else result["text"]
        return {
            "ok": True,
            "skipped": False,
            "text": text,
            "findings": recorded,
            "blocked": result["blocked"],
            "warned": result["warned"],
            "banner": banner,
        }

    if command == "command":
        result = fsm.run_command(
            _state_dir(payload),
            str(payload.get("session_id", "default")),
            str(payload.get("command", "")),
            str(payload.get("args", "")),
        )
        return result

    if command == "report":
        state_dir = _state_dir(payload)
        session_id = str(payload.get("session_id", "default"))
        state = fsm.load_state(state_dir, session_id)
        fmt = str(payload.get("format", "markdown")).lower()
        text = report.render_json(state) if fmt == "json" else report.render_markdown(state)
        return {"ok": True, "format": fmt, "report": text, "phase": state.get("phase")}

    return {"ok": False, "error": f"subcomando desconocido: {command}"}


def main() -> int:
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "falta el subcomando"}))
        return 0

    command = sys.argv[1]
    try:
        payload = _read_payload()
        result = _dispatch(command, payload)
    except Exception as exc:  # noqa: BLE001 - devolvemos el error como JSON
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
