# Los archivos al Drive del Escuadrón — plan por etapas

> Ivan (31/12/2026): «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive sin
> problemas, y luego se mudará a Azure. Clientes VIP será de Salesforce.»

**La regla:** los **archivos y la historia** van al Drive ahora; las **tablas que la gente edita a la vez**
(usuarios, permisos, tarjetas, fases, comentarios, pedidos de Redexpres, calendario) se quedan en Postgres hasta
Azure. El Drive no tiene transacciones (dos personas guardando a la vez → se pierde un cambio), cada pedido tarda
(100 a 300 ms contra 1 a 5 ms de la base) y tiene topes de uso.

## El inventario (producción, 31/12/2026, consultas de solo lectura)

La base pesa **257 MB** en **123 tablas**. Lo de Clientes VIP (`vip_*`, unos 115 MB) se queda donde está.

### Las columnas con archivos adentro (bytea)

| Tabla.columna | Filas con archivo | Ocupa | Quién lo usa | Destino |
| --- | --- | --- | --- | --- |
| `fotos_de_cadenas.jpeg` | 1.480 | 3,3 MB (tabla 4,4 MB) | Productos relacionados (`GET /relacionados/foto`) | **Drive, etapa 1** + memoria |
| `facturacion_documentos.file_bytes` | 12 | 2,1 MB (tabla 2,0 MB) | Finanzas: subir y revisar facturas | **Drive, etapa 1** |
| `cenefa_templates_v2.source_pptx` | 6 | 0,8 MB (tabla 1,2 MB) | Cenefas: el render y «bajar el PPTX» | **Drive, etapa 1** + memoria |
| `cenefa_jobs.result_bytes` | 2 de 956 | 0,4 MB (tabla 2,3 MB) | Cenefas: «Descargar» y el ZIP del lote | **Drive, etapa 1** (lo nuevo; lo de antes se borra solo a las 24 h) |
| `calendario_adjuntos.datos` | 2 | 0,2 MB | Calendario: archivos del pedido y de los comentarios | **Drive, etapa 1** |
| `colocacion_fotos.datos` | 0 | — | Foto de colocación (la grande) | **Drive, etapa 1** |
| `colocacion_fotos.miniatura` | 0 | — | El tablero (pide 60 de una) | Postgres (miniatura: rápido primero) |
| `cenefa_jobs.staged_source_pptx`, `staged_excel_bytes` | 0 | — | Entre el preview y confirmar | Postgres hasta Azure (temporal: se vacía al confirmar) |
| `rrss_validacion_paginas.imagen`, `rrss_validacion_imagenes.vista` | 0 | — | Validación de RRSS (24 h) | Postgres hasta Azure (temporal; se muestran en lote) |
| `cenefa_templates.file_bytes` (v1) | 0 | tabla 176 kB | nadie (vieja) | se puede borrar la tabla |
| `calendario_version_imagenes.datos` / `.miniatura` | 8 | 0,4 MB (tabla 0,6 MB) | Entregas de las agencias | **etapa 2** (otros agentes la están rehaciendo) |
| `calendario_version_zips.datos` | 1 | 0,7 MB (tabla 0,8 MB) | Entregas de las agencias | **etapa 2** |

### Las tablas grandes que no son de Clientes VIP

| Tabla | Filas | Ocupa | Destino |
| --- | --- | --- | --- |
| `notificaciones` | 196.602 | 59 MB | **etapa 2**: lo leído de más de N días a un archivo de historia por mes en el Drive (JSON Lines comprimido); la campanita sigue en Postgres |
| `watchlist_items` | 39.425 | 23 MB | Postgres hasta Azure (listas que la gente edita y el scrapeo actualiza) |
| `watchlist_precio_historial` | 74.453 | 9,6 MB | **etapa 2**: historia por mes al Drive (CSV o JSON Lines); en Postgres las últimas 12 semanas |
| `relaciones` | 11.744 | 9,5 MB | Postgres hasta Azure (se confirman a mano) |
| `fichas_cadenas` | 23.420 | 7,2 MB | Postgres hasta Azure (se consulta por SKU en cada carga) |
| `sku_descripciones` | 10.423 | 2,4 MB | Postgres hasta Azure |
| `ai_usage_logs` | 12.149 | 1,9 MB | **etapa 2**: historia al Drive |
| `audit_logs` | 5.532 | 1,2 MB | **etapa 2**: historia al Drive (solo se agrega) |
| `escuadron_archivo` | 216 | 0,5 MB | las lecciones las está pasando otro agente (rama `feat/biblioteca-en-el-drive`); lo demás, Postgres |
| `salud_plataforma` | 177 | 0,2 MB | **etapa 2**: historia al Drive |
| usuarios, permisos, calendario (barras, tareas, comentarios), pizarra, pedidos de Redexpres | — | chicas | Postgres hasta Azure |

### El Storage de Supabase (también se va con Supabase)

`precios-semana` 38 MB (6), `precios-plataforma` 27 MB (133), `campanas-competencia` 23 MB (301),
`packaging-archivos` 3,8 MB (2), `salud-plataforma` 0,6 MB (13). Los Excel de los precios ya van también al Drive
desde el 29/12 (`backend/scripts/drive_escuadron.py`). **Etapa 3**: lo demás, con el mismo almacén.

## Etapa 1 (esta): los archivos

**`backend/app/services/almacen.py`**: guardar, leer y borrar bytes por clave en
«Core Tienda/<área>/<AAAA-MM>/…» del Drive del Escuadrón (privado, nunca con link), con memoria LRU para las
lecturas (64 MB, `ARCHIVOS_CACHE_MB`; hasta 8 MB por archivo), plazos, errores claros y un Drive de mentira para las
pruebas. Usa el cliente de siempre (`drive_escuadron.py`, sin cambiarlo) y el mismo permiso (`drive.file`).

**Sin migración.** La columna de bytes de siempre guarda o los bytes (lo de antes, o si el Drive no anduvo) o una
**referencia** de unos 160 bytes (`\x00ct-almacen/1\x00` + id, clave, tamaño y SHA-256). Ningún archivo real empieza
así. Leer: referencia → memoria o Drive (y se comprueba el SHA-256); bytes → tal cual. Guardar: si hay Drive, sube
y guarda la referencia; si no hay, si está apagado o si Google no contesta, guarda los bytes como siempre.

- Lo nuevo sube al Drive en cuanto se publique (Render ya tiene `DRIVE_ESCUADRON_*`).
- **`ARCHIVOS_EN_DRIVE=0`** en Render apaga las subidas nuevas sin tocar código (lo que ya está se sigue leyendo).
- Facturación sube el PDF **mientras** Valentina lo lee (no suma tiempo); los adjuntos suben todos a la vez; el
  resultado de una cenefa queda en memoria y la descarga que sigue no espera al Drive.
- Lo que se borra de la base se saca del Drive (sacar un adjunto, una foto de colocación, una plantilla, la purga
  de cenefas a las 24 h). Lo que se va en cascada (se borra la tarea) lo encuentra el barrido de huérfanos.

**Lo que se midió** (sin red, con el Drive de mentira y la API de Drive en memoria de las pruebas): el almacén suma 0,05 ms a una foto de 3 KB, 0,3 ms a
una factura de 300 KB y 8 ms a un archivo de 10 MB (el SHA-256); leer de la memoria, 0,001 ms. La primera subida
de un proceso hace 8 pedidos (permiso + 3 carpetas + el archivo); las siguientes, **1 pedido** hasta 5 MB (más
grande: subida reanudable, 4 pedidos para 10 MB). Con 150 ms por pedido, 8 fotos suben en 260 ms (a la vez) en vez
de 1,2 s.

**Lo que se estima en producción** (a confirmar con el primer uso): Render → Google, 100 a 300 ms por pedido; una
foto o una factura en frío, 150 a 400 ms (una vez por arranque del servidor: después, memoria, y el navegador las
guarda una semana); subir una factura, 0,3 a 0,8 s, en paralelo con la lectura de Valentina (que tarda segundos).
Topes de Drive (según la documentación de Google, a confirmar): unas 12.000 consultas por minuto y unas 3
escrituras por segundo sostenidas por cuenta, 750 GB de subida por día; los 15 GB de la casilla se comparten con el
Gmail del Escuadrón y los Excel de los precios (unos 2,4 GB con 12 semanas).

### Qué hay que correr y en qué orden

1. Publicar este PR (lo nuevo empieza a ir al Drive solo).
2. En la consola de Render (`core-tienda-api` → Shell), desde `backend/`:
   - `python -m scripts.archivos_al_drive` — qué copiaría (no cambia nada).
   - `python -m scripts.archivos_al_drive --aplicar` — copia (unos 10 minutos: 1.500 filas, con pausa de 0,35 s).
     Se puede cortar y volver a correr: sigue desde donde quedó.
   - `python -m scripts.archivos_al_drive --aplicar --compactar` — si quedó todo, devuelve el lugar a la base
     (VACUUM FULL de esas tablas, segundos cada una).
3. Cada tanto: `python -m scripts.archivos_al_drive --huerfanos` (y con `--aplicar`, borra lo que sobra).

## Etapa 2: las entregas de las agencias y la historia

- `calendario_version_imagenes` y `calendario_version_zips` con el mismo almacén, cuando terminen los cambios de
  las entregas (0141). La miniatura de cada imagen puede quedar en Postgres (el tablero las pide en lote).
- La historia: `notificaciones`, `watchlist_precio_historial`, `ai_usage_logs`, `audit_logs`, `salud_plataforma`
  — un archivo por mes en el Drive (JSON Lines comprimido o CSV; el permiso `drive.file` alcanza, una Google Sheet
  no hace falta), escrito por una tarea de cada noche que borra de Postgres solo lo ya copiado y comprobado.

## Etapa 3: el Storage de Supabase y Azure

Los baldes del Storage (precios, campañas, packaging, salud) al mismo almacén. En Azure el almacén cambia de
destino (Blob Storage) sin tocar las pantallas: la clave de cada archivo ya está guardada en la referencia y en el
Drive (`appProperties.clave`), así que se copia de un lado al otro con un script como el de la etapa 1.
