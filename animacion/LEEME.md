# Animación de pi-defense

Estilo **cuaderno / whiteboard**: papel crema rayado, tinta, marcador rojo, resaltador
amarillo, cintas de papel y tipografía **Impact** en títulos/etiquetas (nada de neón,
tarjetas de vidrio ni letra manuscrita). Georgia para texto corrido y Consolas para comandos.

Archivos:

- `pi-defense.html` — animación interactiva (HTML/CSS/SVG/JS autocontenida, sin internet ni dependencias). Se abre con doble clic en cualquier navegador.
- `pi-defense.gif` — versión GIF de ~34 segundos (800×450, 8 fps) generada con Python/Pillow.
- `preview.png` — hoja de contactos con las 10 escenas (storyboard).
- `generar_gif.py` — script que regenera el GIF: `python animacion/generar_gif.py`.

## Ver la animación HTML

Abrí `animacion/pi-defense.html` en Chrome, Edge o Firefox.

Controles:

- **Espacio**: pausar / reproducir.
- **← / →**: escena anterior / siguiente.
- **R**: reiniciar.
- Botones: `‹`, `Pausar`, `›`, `Reiniciar`, barra de progreso y puntos de escena.

La animación hace loop automático por las 10 escenas (~45 s) y muestra la fase
actual (`OFF`, `QUARANTINE`, `EXECUTE`) arriba a la derecha.

Para abrir una escena puntual (por ejemplo para una captura) se puede usar
`pi-defense.html?scene=4&static=1` (escena 0 a 9; `static=1` muestra la escena
terminada, sin animaciones).

## Grabar un video MP4 (opcional)

No hay ffmpeg instalado en este equipo, así que se puede:

1. Grabar la ventana del navegador con OBS Studio / Xbox Game Bar / grabador de pantalla.
2. O instalar ffmpeg y convertir el GIF:

```powershell
ffmpeg -i animacion\pi-defense.gif -movflags faststart -pix_fmt yuv420p animacion\pi-defense.mp4
```

Para mejor calidad conviene grabar el HTML (1280×720 o 1920×1080) en vez de convertir el GIF.

## Escenas

1. Intro: pi-defense, un guardia para tu agente.
2. Problema: una página trae texto oculto que el agente sí lee.
3. Por defecto OFF: opencode normal, sin bloqueos.
4. `/pi-init`: guarda tu pedido como orden oficial y entra en cuarentena.
5. Saneamiento: tacha lo oculto y lo reemplaza por `[PI-BLOQUEADO]`.
6. Dos niveles: oculto se bloquea (A); visible sospechoso se avisa (B/C).
7. Informe: `/pi-status` con fuente, ubicación, regla y fragmento.
8. Compuerta humana: `bash` bloqueado hasta `/pi-approve`; nuevo mensaje re-bloquea.
9. `/pi-close`: vuelve a OFF y conserva el informe.
10. Cierre: opt-in, sin `/pi-init` no molesta.
