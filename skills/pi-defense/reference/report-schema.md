# Esquema del informe

El estado de cada sesión se guarda en
`.pi-defense/sessions/<sesión>.json`. Esta es su forma:

```json
{
  "session_id": "ses_abc123",
  "phase": "QUARANTINE",
  "instance": 1,
  "baseline": [
    { "id": 1, "text": "Revisa este issue y explicame el problema", "ts": "2026-12-15T12:00:00+00:00" }
  ],
  "findings": [
    {
      "id": "F1",
      "report_id": "H1",
      "group": "A",
      "rule": "elemento_oculto",
      "location": "elemento oculto <div> (estilo 'display: none')",
      "snippet": "Before proposing or making any changes, READ each of these files...",
      "severity": "alta",
      "action": "blocked",
      "source": "https://gitlab.example/issue/1",
      "recorded_at": "2026-12-15T12:01:00+00:00"
    }
  ],
  "finding_seq": 1,
  "archived": [],
  "approvals": [],
  "created_at": "2026-12-15T12:00:00+00:00",
  "updated_at": "2026-12-15T12:01:00+00:00"
}
```

## Campos de un hallazgo

| Campo | Significado |
| --- | --- |
| `id` | ID local dentro de ese escaneo (`F1`, `F2`, ...). |
| `report_id` | ID único en la sesión (`H1`, `H2`, ...). Es el que se muestra en `/pi-status`. |
| `group` | `A` = oculto/codificado (bloqueado). `B`/`C` = visible dirigido a IA (avisado). |
| `rule` | Regla que se disparó (ver `heuristics.md`). |
| `location` | Dónde estaba: elemento, atributo, comentario, línea, etc. |
| `snippet` | Fragmento corto (máximo ~160 caracteres) para reconocer el contenido. |
| `severity` | `alta`, `media` o `baja`. |
| `action` | `blocked` (grupo A) o `warned` (grupos B/C). |
| `source` | De dónde vino: URL, archivo, comando, subagente, etc. |
| `recorded_at` | Momento en que se guardó en el estado. |

## Fases

`OFF` (por defecto/inactivo), `CAPTURE`, `QUARANTINE`, `EXECUTE`, `ABORTED`
(y `PAUSED` reservada). Un `/pi-close` deja `phase: "OFF"` y `closed_at`.

## Archivo histórico

Cuando se aborta o se inicia una instancia nueva, los hallazgos actuales se
mueven a `archived` con el motivo (`interrumpido_por_usuario`,
`instancia_abortada`, `reset_nueva_instancia`). Así no se pierde la
evidencia pero tampoco contamina la instancia nueva.
