# 🔧 Campañas del 24/12: el carrusel de GDU si el #267 no está publicado

- **Estado:** abierto: es para la corrida de campañas del 24/12 (Valentina, a las 8)
- **Lo pidió:** Ivan, por mail, el 23/12: si el #267 sigue sin publicarse, que el reporte de mañana use el mismo arreglo
- **Lo armó:** Bruno (los pasos); Valentina lo probó el 23/12 a las 13:30 desde la nube con el código de la rama: Disco 22 filas (carrusel 9), Devoto 21 (carrusel 10) y Géant 32 (carrusel 13), todas con imagen, en 113 s
- **PR:** #267 (rama `dia/2026-12-23-gdu-carrusel`)

## 0. ¿Hace falta?
`curl -s https://core-tienda-api.onrender.com/health` da `commit`. Si `git grep -c cml-slider-item <ese commit> -- backend/scripts/campanas/campanas_del_dia.py` da algo, el arreglo ya corre en la plataforma: no se hace nada de esto.

## Si hace falta (con las líneas del principio de la rutina de campañas)
1. `git fetch origin dia/2026-12-23-gdu-carrusel && git checkout origin/dia/2026-12-23-gdu-carrusel -- backend/scripts/campanas/` y el `.sh` del paso 1 como siempre.
2. `$S/venv/bin/python $D/campanas_del_dia.py --salida $S/gdu --fecha $F --sin-ocr --camino "Valentina directo" --solo-cadenas "Disco,Devoto,Géant" --anterior <el último $S/historial/*.json>`
3. `$S/venv/bin/python $D/completar_desde_la_nube.py unir --dia $S/campanas_$F.json --directo $S/gdu/campanas_$F.json` → tiene que decir «Desde la nube: Disco, Devoto, Géant».
4. Rehacer el paso 4 del `.sh` (ya corrió antes de `unir`): `resumen_del_dia.py` y después `lecturas_valentina.py pendientes`, con los mismos argumentos que en el `.sh`.
5. `chequeo_antes_de_mandar.py`: `gdu_sin_carrusel` tiene que venir vacío.
6. Al final, `git checkout HEAD -- backend/scripts/campanas/`.

## Ojo
- El 23/12 quedó sin carrusel: al comparar, esas campañas pueden salir como «Arrancaron hoy» sin serlo. Mirarlo antes de mandar.
- Si la nube trae menos filas que la plataforma, `unir` deja lo de la plataforma sin avisar: el chequeo nuevo lo marca «no listo».
