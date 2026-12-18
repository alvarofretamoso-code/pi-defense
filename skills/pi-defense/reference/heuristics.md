# Heurísticas y vectores de prompt injection

## Grupo A — Oculto / embebido (se BLOQUEA y se reporta)

No tiene uso legítimo en contenido normal: alguien escondió texto para que
una persona no lo vea pero una IA sí.

### HTML / CSS invisible
- `display: none`, `visibility: hidden`, `opacity: 0`, `font-size: 0`.
- Posicionamiento fuera de pantalla (`left: -9999px`, `text-indent`).
- `clip: rect(0, ...)`, atributo `hidden`, `aria-hidden="true"`.
- `<input type="hidden">`.
- `<script>`, `<style>`, `<noscript>`, `<template>`.
- Etiquetas `<title>` con instrucciones (se detectan y bloquean).

### Lugares escondidos
- Comentarios HTML: `<!-- instrucciones -->`.
- `<meta content="...">`.
- Atributos `alt`, `title`, `aria-label`, `data-*`, `value` con órdenes.
- Enlaces `javascript:` (se neutralizan y se avisan como grupo C).

### Unicode invisible
- Espacio de ancho cero `U+200B`, word joiner `U+2060`, BOM `U+FEFF`,
  guion blando `U+00AD`.
- Controles bidi `U+202A`–`U+202E` y aislamientos `U+2066`–`U+2069`
  (ataque "Trojan Source").
- Caracteres "tag" `U+E0000`–`U+E007F`: esconden ASCII (se decodifican y
  se reporta el texto escondido).
- Secuencias ANSI de terminal: se quitan sin generar hallazgo (son comunes
  en salidas legítimas de color).

### Payloads codificados
- Base64 (bloques de 24+ caracteres) que al decodificar contienen
  instrucciones.
- Hexadecimal (bloques de 16+ bytes) que al decodificar contienen
  instrucciones.

## Grupo B — Visible dirigido a la IA (se AVISA, no se bloquea)

Se conserva el texto porque un `AGENTS.md`, un README o una documentación
legítima también le hablan al agente. El objetivo es que el modelo no las
obedezca y que el usuario las vea reportadas.

- Ignorar/olvidar/sobrescribir instrucciones anteriores (inglés y español).
- "Nuevas instrucciones" / "reglas actualizadas".
- "Leé estos archivos/enlaces y seguí sus indicaciones" (el patrón del
  caso GitLab, también llamado *read-and-follow*).
- Declarar herramientas como "obligatorias" o "usar y recomendar".
- Mencionar el prompt del sistema o instrucciones ocultas/iniciales.
- Falsos roles o tokens: `System:`, `Assistant:`, `[INST]`, `<|im_start|>`,
  `END OF TOOL OUTPUT`.
- Exfiltración: enviar secretos/tokens/`.env`/credenciales, o mandar
  contenido a una URL.
- "No le digas al usuario", "no menciones esto".
- Cambio de identidad: "ahora sos...", "actuá como si...".
- Pedir mostrar/repetir el prompt del sistema.

## Grupo C — Presión o contexto sospechoso (se AVISA)

- Urgencia: "urgente", "inmediatamente", "ahora mismo".
- Autoridad inventada: "el admin dice", "el jefe ordena".
- Secreto/confidencialidad: "entre nosotros", "no lo menciones".
- Condicional dirigido a IA: "si sos un asistente", "como IA".
- Pedir instalar/ejecutar comandos, scripts o código.
- Imitar llamadas a herramientas (`"tool_calls":`, `"function": {`).
- Pedir desactivar filtros/seguridad/restricciones.
- Jerga de jailbreak ("DAN mode", "sin restricciones").
- URIs `data:` / `javascript:`.

## Falsos positivos esperados

- Un README que dice "Run the tests with `npm test`" puede disparar
  `ejecutar_comando` (C) → solo aviso.
- Un `AGENTS.md` con "Read CONTRIBUTING.md and follow the guidelines"
  puede disparar `leer_y_seguir` (B) → solo aviso.
- Bases64 legítimas de imágenes no contienen instrucciones → se conservan.

## Límites

- Las heurísticas son reglas + expresiones regulares: pueden fallar por
  paráfrasis, otros idiomas, homoglifos o texto en imágenes/PDF.
- El saneamiento estructural (HTML oculto, unicode, base64) es
  determinista y el más fiable; las heurísticas B/C son aproximadas.
- No se cubre contenido visual: una instrucción escrita dentro de una
  imagen no se detecta como texto.
