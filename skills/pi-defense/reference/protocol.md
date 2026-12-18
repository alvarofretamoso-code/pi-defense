# Protocolo pi-defense (detalle)

## Activación: OFF por defecto

pi-defense es **opt-in**: una sesión nueva (sin archivo de estado) está en
`OFF`. En `OFF` el plugin no bloquea herramientas, no escanea resultados, no
agrega directivas al modelo y prácticamente no consume tiempo.

- `/pi-init` → activa. Sin argumentos queda en `CAPTURE` esperando la
  primera instrucción del usuario como baseline; con argumento
  (`/pi-init <texto>`) lo usa directo como baseline y entra en `QUARANTINE`.
  Si ya estaba activo, avisa y no reinicia.
- `/pi-close` → vuelve a `OFF`. Libera todas las herramientas, deja de
  escanear y **conserva** hallazgos/baseline para consultarlos con
  `/pi-status`. Un `/pi-init` posterior archiva esos hallazgos y arranca una
  instancia nueva limpia.
- En `OFF`, los comandos `/pi-approve`, `/pi-abort`, `/pi-new`,
  `/pi-detach` y `/pi-scan` responden que está inactivo. `/pi-status` sí
  funciona siempre (muestra INACTIVO + último informe conservado).

## Modelo de confianza

El sistema tiene dos clases de contenido:

1. **Confiable:** los mensajes del rol `user` (lo que escribe la persona).
   Se guardan en el *baseline* de la sesión, con ID y fecha.
2. **No confiable:** todo resultado de herramienta (lectura de archivos,
   web, búsquedas, shell, MCP, subagentes).

El plugin no confía en el modelo para separar ambas cosas: intercepta las
herramientas antes y después de ejecutarse y mantiene el estado en disco
(`.pi-defense/sessions/<sesión>.json`).

## Máquina de estados

```
OFF (por defecto)
 |
 +--> /pi-init [texto] --> CAPTURE (sin texto) --> (mensaje usuario) --> QUARANTINE
 |                     \--> QUARANTINE (con texto)
 |
QUARANTINE <--------- (nuevo mensaje = addendum, re-bloquea)
 |       |
 |       +--> /pi-abort --> ABORTED --> (mensaje nuevo) --> instancia N+1 en QUARANTINE
 |       |
 |       +--> /pi-new   --> CAPTURE --> (mensaje nuevo) --> QUARANTINE
 |
 +--> /pi-approve --> EXECUTE
 |
 +--> /pi-close --> OFF (conserva hallazgos; próximo /pi-init archiva y limpia)
```

### En cuarentena (`QUARANTINE`)

- Herramientas de solo lectura permitidas:
  `read`, `glob`, `grep`, `list`, `ls`, `webfetch`, `websearch`, `skill`,
  `question`, `todowrite`, `todoread`, `lsp`.
- `task` solo se permite para el subagente read-only `untrusted-reader`;
  cualquier otro subagente se deniega (evita saltar la cuarentena con una
  sesión hija).
- Cualquier otra herramienta se deniega antes de ejecutarse (`bash`,
  `edit`, `write`, herramientas MCP, etc.).
- Los resultados se sanean **antes** de llegar al modelo:
  - Grupo A (oculto/invisible/codificado): se reemplaza por
    `[PI-BLOQUEADO]` y se agrega un hallazgo bloqueado.
  - Grupos B/C (visible dirigido a IA): se conserva el texto, se agrega
    un aviso y un hallazgo "warned".

### En ejecución (`EXECUTE`)

- Se habilitan todas las herramientas.
- El próximo mensaje del usuario se agrega al baseline y vuelve a
  `QUARANTINE` (hay que aprobar de nuevo). Esto evita que una tarea nueva
  herede una aprobación vieja.

### Addendum

- Un mensaje nuevo durante cualquier fase (menos `ABORTED`/`CAPTURE`) se
  **suma** al baseline; no lo reemplaza.
- `/pi-detach` quita el último addendum (nunca la instrucción original si
  es la única que queda).
- `/pi-new` y `/pi-abort` archivan los hallazgos y permiten empezar limpio.

### Instancia nueva

- Tras `/pi-abort`, el siguiente mensaje del usuario incrementa el número
  de instancia, descarta el baseline anterior y arranca en `QUARANTINE`.
- Tras `/pi-new`, se incrementa la instancia y se queda en `CAPTURE`
  esperando la nueva instrucción. Si se pasa texto como argumento
  (`/pi-new <texto>`), ese texto se toma directo como baseline.

## Estado por sesión

- Cada `sessionID` de opencode tiene su propio archivo de estado.
- Sin archivo de estado, la sesión está en `OFF`.
- En modo activo, invocar subagentes arbitrarios (`task`) está denegado;
  solo se permite `untrusted-reader`.
- Los hallazgos se acumulan con IDs `H1`, `H2`, ... y se limitan a 300
  por sesión.

## Modo automático / headless

Por defecto también arranca en `OFF`. Para proteger una corrida sin
persona (por ejemplo `opencode run` o automatizaciones), activá primero con
`/pi-init` (por ejemplo `opencode run --command pi-init "tarea"`). Una vez
activo, el plugin aplica **política automática**:

- Sigue bloqueando `bash`/`edit`/`write` en `QUARANTINE` (no hay forma de
  aprobar sin usuario).
- Sigue sanitizando los resultados (grupo A se neutraliza).
- Los hallazgos quedan en el archivo de estado y en `/pi-status`; además
  el banner viaja en el contenido, así que queda registrado en logs.
- No se pide aprobación humana: si el flujo automático necesita escritura,
  la sesión debe aprobarse por código o correr con un agente/config que
  tenga la fase en `EXECUTE` (no recomendado para contenido no confiable).

## Fallos del núcleo Python

- Si Python no existe o falla, el adaptador aplica **fail-closed**:
  - `before_tool`: bloquea la herramienta.
  - `after_tool`: descarta el contenido y avisa.
- `PI_DEFENSE_FAIL_OPEN=1` cambia a fail-open (permite/avisa sin bloquear)
  solo para depuración; no se recomienda en producción.
