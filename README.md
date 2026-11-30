# Post "Photos con Santa FREE" por tienda

Video horizontal 1920×1080, 25 s, 30 fps (MP4 H.264), uno por tienda.
Carrusel de fotos de Santa con movimiento (zoom/paneo + fundido), nieve cayendo,
"Photos con SANTA", sello FREE, nombre de la tienda, fecha y hora.

1. Pon las fotos de Santa en `photos/` (jpg/png). Opcional: `photos/<Nombre tienda>/` para fotos propias de una tienda.
2. Edita `stores.csv` (columnas: tienda, fecha, hora).
3. Opcional: `music.mp3` en la raíz para agregar música.
4. `python3 make_santa_post.py` → videos en `output/`
   (`--preview` genera solo un PNG; `--only "texto"` filtra tiendas).
