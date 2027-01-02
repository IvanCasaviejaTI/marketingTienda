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

`precios-semana` 38 MB (6), `precios-plataforma` 27 MB (135), `campanas-competencia` 23 MB (301),
`packaging-archivos` 3,7 MB (2), `salud-plataforma` 0,6 MB (13). Los Excel de los precios ya van también al Drive
desde el 29/12 (`backend/scripts/drive_escuadron.py`). **Etapa 3** (abajo): lo demás.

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

### Etapa 2a (31/12/2026): la historia

**`backend/app/services/historia.py`**. Cada tabla que solo crece se queda en Postgres con lo que las pantallas y las
rutinas leen de verdad (su ventana); lo más viejo va a **un archivo por tabla y por mes** en el Drive, JSON Lines
comprimido (cada línea, la fila entera de `row_to_json`: se puede volver a cargar en Azure tal cual):
«Core Tienda/Historia/<Tabla>/<AAAA-MM>/v<n>-<tabla>-<AAAA-MM>.jsonl.gz». **El índice son las propiedades de cada
archivo** (mes, filas, primera y última fecha, primer y último número, versión, huella): un pedido al Drive dice qué
hay, sin tabla nueva (sin migración). Son archivos fijos del almacén (`ORIGEN_FIJO`): el barrido de huérfanos no los ve.

| Tabla | Queda en la base | Qué no se va nunca | Quién lee lo viejo | Se iría hoy (31/12) |
| --- | --- | --- | --- | --- |
| `notificaciones` | 14 días | todo lo que no es aviso de precio (tareas, entregas, pedidos: se buscan sin fecha para no avisar dos veces) y lo que falta mandar por mail | la lista de un aviso viejo (`aviso_de_precios._con_el_drive`) | 44.841 filas (8,1 MB de filas; con índices, ~14 MB de 59) |
| `watchlist_precio_historial` | 12 semanas | los dos últimos precios de cada producto y sucursal (el «precio de antes») | «El mes» de un mes viejo y el Excel de una lista finalizada | 8 filas (casi todo es de diciembre) |
| `ai_usage_logs` | 100 días | lo de Clientes VIP | Uso de IA de un período largo (la pantalla llega a 90 días: no lo necesita) | 834 filas (0,1 MB) |
| `audit_logs` | 180 días | los ingresos (cuántas veces entró cada uno), los mails del Escuadrón y sus decisiones, los PR reemplazados y lo de Clientes VIP | Auditoría al pasar de página | 3 filas |
| `salud_corridas` | 120 días | la última de cada origen y entorno (lo único que lee el panel) | nadie | 0 |

`salud_plataforma` no es historia: es el estado de cada función (una fila por función y entorno, con sus últimos 20
resultados adentro) y se queda. Los avisos de precio ya se borraban a los 30 días (watchlist_service): ahora van al
Drive a los 14 y el borrado de los 30 queda solo de respaldo (si el Drive no anduvo dos semanas).

**Mover** (cada noche a las 3:30 de Montevideo, `run_historia_loop`; la primera vez, el script): por tabla y por mes,
las filas viejas se escriben de a 5.000 en un archivo nuevo junto con las del archivo anterior del mes (sin repetir:
vale la de la base), se sube como versión nueva, se baja y se comprueba (tamaño, huella y que estén todas), se marca
`ok`, recién ahí se borran esas filas de la base y después la versión vieja. Cortable en cualquier paso: lo subido y
no borrado se vuelve a juntar; una versión sin `ok` no se lee y se borra en la pasada siguiente. Un candado de Redis
evita dos pasadas a la vez. `HISTORIA_EN_DRIVE=0` apaga las mudanzas; `HISTORIA_DIAS_<TABLA>` cambia una ventana.

**Leer**: cada pantalla mira primero si lo pedido empieza antes de la ventana; si no, hace lo de siempre (ni un
pedido al Drive). Si sí, junta los dos lados (lo de la base pisa lo del Drive) y, si el Drive no contesta, muestra lo
de la base con «Lo anterior al dd/mm/aaaa no está disponible ahora…» (en el JSON `aviso_historia`; en la auditoría y
el Excel, que son listas, el encabezado `X-Historia-Aviso`). Lo que sale de cada archivo queda en memoria (hasta
400.000 filas); el índice, 10 minutos. Sin Drive en el proceso (una PC), lo de siempre.

**Medido** (en una PC de la oficina, sin red, Drive de mentira con 150 ms por pedido; avisos de precio con el largo de
los de producción): un mes de 45.000 avisos (lo que se va hoy) comprime a 1 MB (13,8 veces) y la lista de un aviso
viejo de una persona sale en frío en 0,47 s (2 pedidos: índice y archivo) y después en 3 ms. Un mes lleno al ritmo de
diciembre (300.000 avisos, 90 MB de filas) comprime a 6,6 MB, la lectura en frío tarda 1,3 s y en memoria 3 ms; la
pasada de la noche que le suma 10.000 filas tarda unos 11 s de máquina (juntar 7 s y comprobar 4 s, en hilos aparte)
más la subida. Las pantallas de siempre no cambian de camino (la misma consulta, sobre una tabla más chica). En
producción, contar 100 a 300 ms por pedido a Google: una lectura en frío entre 0,4 y 1,5 s, una vez cada 10 minutos.

**Qué hay que correr** (consola de Render, desde `backend/`):

1. `python -m scripts.historia_al_drive` — qué se iría y cuánto ocupa cada tabla (no cambia nada).
2. `python -m scripts.historia_al_drive --aplicar --solo uso_de_ia --tope 200` — una prueba chica.
3. `python -m scripts.historia_al_drive --aplicar --compactar` — todo, y devuelve el lugar (VACUUM FULL con
   SKIP_LOCKED de las tablas de las que se borró). Si una tabla estaba en uso: `--compactar-solo notificaciones`.

## Etapa 3: el Storage de Supabase (31/12/2026)

### Qué hay en cada balde (producción, 31/12/2026, `storage.objects` de solo lectura)

| Balde | Ocupa | Qué guarda | Quién escribe / quién lee | Cuánto se guarda | Destino |
| --- | --- | --- | --- | --- | --- |
| `precios-semana` | 38,4 MB (6) | los Excel por sucursal de la semana del 28/12 y su `manifiesto.json` (respaldo de los del Drive) | `subir_precios.py` (con `PRECIOS_RESPALDO_STORAGE`, por defecto sí); los links firmados del mail y «Descargar todo» | una semana (se reemplaza cada lunes) | **no se copia**: los Excel ya están en «Precios de la competencia/<fecha>» del Drive, con su link abierto, desde el 29/12. Sin la clave, `subir_precios.py` deja de usarlo solo |
| `precios-plataforma` | 27,2 MB (135) | `semana/<fecha>/` (estado, resumen, veredicto, links, bloque del mail, Excel liviano de hasta 14 MB), `catalogo/<fecha>/` (el catálogo de la competencia, #322), `escuadron/correos/` (93 copias de los mails del Escuadrón) | la corrida de los lunes y `catalogo_competencia.py` / la API de los precios (Valentina), Mi competencia, el job del catálogo al día, la biblioteca de la oficina; `correo.py` desde las rutinas | un año (el liviano, 5 semanas; el detalle del catálogo, 4) | **Drive**, «Core Tienda/Precios de la semana/<semana · catalogo · escuadron>» |
| `campanas-competencia` | 22,9 MB (301) | los días (JSON, Excel, resumen, estado, secciones), 216 banners, las lecturas de Valentina, sus aprendizajes y los mails procesados | la corrida de las 7:30 / la API de campañas (Valentina), Mi competencia, el ecosistema del mes | un año; los banners, 7 días (menos los de la portada) | **Drive**, «Core Tienda/Campañas de la competencia/campanas» |
| `packaging-archivos` | 3,7 MB (2) | un archivo de un pedido y el manual de marca | las rutas de Packaging (subir, link de 10 minutos, borrar) | lo que diga el pedido | **Drive**, «Core Tienda/Packaging/<pedidos · manuales>»; el link pasa a ser de la API |
| `salud-plataforma` | 0,6 MB (13) | las capturas de las fallas (entorno «copia») | la salud de la plataforma (anotar y la captura del panel) | 3 por función, 30 días | **Drive**, «Core Tienda/Salud de la plataforma/<produccion · copia>»; las de Clientes VIP **no** (se quedan en el Storage mientras exista; después, no se guardan) |

### Cómo quedó

**`backend/scripts/almacen_drive.py`**: un balde del Storage en el Drive, con lo mismo que el Storage (leer,
guardar, listar con la fecha, borrar) para que `almacen_precios.py`, `almacen_campanas.py`, la salud, Packaging y la
biblioteca cambien de lugar sin cambiar lo demás. Cada archivo lleva en `appProperties` su origen
(`core-tienda-balde`: el barrido de huérfanos de la etapa 1 no lo ve), su balde, su grupo, su clave y su fecha; se
busca por eso, nunca por el nombre. Reemplazar es el mismo archivo (un pedido hasta 5 MB; más grande, reanudable).

- **Rápido primero:** lo que se lee queda en memoria (48 MB, hasta 8 MB por archivo) por id y md5; dónde está cada
  clave queda anotado 15 s. Leer lo que se acaba de listar es **un pedido**; leer de nuevo, **ninguno**; guardar una
  clave conocida, **uno**; una nueva, **dos** (buscar y crear). Las carpetas, una vez por proceso. Mi competencia
  en frío: listar + el día + las lecturas + las secciones (4 pedidos, 0,4 a 1,2 s con 100 a 300 ms por pedido) y
  después su caché de 10 minutos, como antes; un banner, una vez por arranque.
- **Nada se pierde en el camino:** con la clave del Storage todavía en el servidor, lo que no se copió se lee de
  allá; se escribe solo en el Drive; se listan los dos; se borra de los dos. Un Drive que no contesta no se
  confunde con «no está». **`ARCHIVOS_EN_DRIVE=0`** (el mismo interruptor de la etapa 1) da vuelta el orden: el
  Storage primero, como antes.
- **Packaging:** el Drive no da links firmados, así que `GET /packaging/archivos/{id}/enlace` y el del manual dan un
  link de la API (`GET /packaging/descarga?t=…`, firmado con la clave del servidor y de 10 minutos, sin sesión como
  el de antes) que baja el archivo del Drive, siempre como descarga. Lo del Storage que todavía no se copió sigue con
  el link firmado de allá.
- **Las copias de los mails:** `correo.py` las manda por la plataforma (`POST /escuadron/correo/copia`, solo la
  cuenta de agente, nunca Clientes VIP), que las deja en el Drive: las rutinas ya no necesitan la clave del Storage.
  Si el servidor todavía no tiene la ruta, usa la clave como antes.

### Qué hay que correr y en qué orden (etapa 3)

1. Publicar este PR: lo nuevo va al Drive solo y lo de antes se sigue leyendo del Storage.
2. En la consola de Render (`core-tienda-api` → Shell), desde `backend/`:
   - `python -m scripts.storage_al_drive` — qué copiaría (no cambia nada).
   - `python -m scripts.storage_al_drive --aplicar` — copia (unos 450 archivos, 54 MB: unos 10 minutos con la pausa
     de 0,35 s). Lo que el servidor ya escribió en el Drive (más nuevo) no se pisa. Compara tamaño y md5 al bajar del Storage y SHA-256 al volver a bajar del Drive; se puede cortar y
     volver a correr.
   - Otra vez sin `--aplicar`: tiene que decir «copiaría 0» en los cuatro baldes.
3. El lunes 4/1, con los links de los precios ya del Drive: sacar la clave del Storage (abajo).

### Dónde se usa todavía la clave del Storage (`PRECIOS_S3_*`)

Cuando la copia dé 0, se puede sacar de:

- **Render, `core-tienda-api`**: `PRECIOS_S3_ENDPOINT`, `PRECIOS_S3_REGION`, `PRECIOS_S3_KEY_ID`,
  `PRECIOS_S3_SECRET` y, si están, `PRECIOS_S3_BUCKET`, `PRECIOS_PLATAFORMA_S3_BUCKET`, `CAMPANAS_S3_BUCKET`,
  `PACKAGING_S3_BUCKET`, `SALUD_S3_BUCKET` y `PRECIOS_RESPALDO_STORAGE`. Sin ellas: los baldes son solo el Drive,
  `subir_precios.py` deja de guardar el respaldo de los Excel (y, si el Drive fallara un lunes, el mail sale con el
  liviano adjunto y sin links) y la página «Descargar todo» queda sin uso (solo entiende links del Storage).
- **El entorno de las rutinas en la nube** (lo que trae cada sesión): `PRECIOS_S3_*` y `AWS_ACCESS_KEY_ID` /
  `AWS_SECRET_ACCESS_KEY` (estas dos no las lee ningún código). Con esta etapa, `correo.py` ya no las usa.
- **El código que queda leyéndola** (y deja de hacer algo sin ella, sin romperse): `subir_precios.py` (respaldo y
  plan B de los Excel), `historial_campanas.py` (la línea de comandos de antes de que las campañas corrieran en el
  servidor: ya no la llama ninguna rutina), `precios_de_la_semana.sh` (el plan B desde la nube: instala boto3 si
  está la clave) y los `AlmacenS3` de `almacen_precios.py` / `almacen_campanas.py` / `packaging_archivos.py`
  (el respaldo de lectura). Cuando Supabase se vaya, se borran.

### La copia del catálogo del e-commerce (01/01/2027)

«Core Tienda/Catálogo de Tienda/catalogo-del-e-commerce.json.gz»: la última bajada buena del feed del e-commerce
(unos 53.000 productos, 1 a 3 MB comprimida), que se reemplaza entera cada vez que el feed baja bien (a lo sumo cada 5
horas) y que Productos Tienda Inglesa, «Comparar con Tienda», Relacionadas y Valentina usan cuando el feed no contesta
(pizarra, 63). Archivo fijo (`ORIGEN_FIJO`), nada en Postgres. Ver `backend/app/services/productos_ti.py`.

### Azure

En Azure el almacén cambia de destino (Blob Storage) sin tocar las pantallas: la clave de cada archivo ya está en
la referencia de la etapa 1 y en el Drive (`appProperties.clave`, o la descripción si es larga), así que se copia de
un lado al otro con un script como `storage_al_drive.py`.

## La memoria de los agentes (01/01/2027)

La biblioteca del Escuadrón ya estaba en el Drive desde el 31/12 (`app/services/biblioteca.py`). Ahora también la
**memoria de cada agente** (lo que aprendió: el oficio, lo que dejó para estudiar y lo de sus tareas con la API),
que eran filas de `agente_memoria`: **`backend/app/services/memoria_agentes.py`**.

- **Dónde:** «Memoria del Escuadrón/memoria.json» en el Drive de la casilla del Escuadrón (privado, nunca con link),
  un solo archivo con todas las notas, reescrito en el lugar (el mismo id: leerlo es un pedido y Drive guarda las
  versiones anteriores para volver atrás a mano). No es del almacén: el barrido de huérfanos no lo ve.
- **Las rutas no cambian** (las usan los skills `hora-de-estudio`, `aprender-de-la-plataforma` y `el-dia-del-escuadron`):
  `GET` y `POST /agentes/{agente}/memoria`, `POST …/memoria/{id}/retirar` y `GET /agentes/{agente}/lo-que-sabe`
  devuelven lo mismo. Cada nota conserva su número (las nuevas empiezan en 10.000, así no chocan con las de la base).
  La misma nota activa no se duplica si la rutina la reintenta (su script reintenta solo ante un 5xx).
- **Clientes VIP no se mueve:** la memoria de Valentina de Clientes VIP (ámbito `clientes_vip`, 28 notas) sigue en
  `agente_memoria`, con sus rutas (`/clientes-vip/memoria`). Al Drive no entra ni ese ámbito ni una nota que hable
  de Clientes VIP (422 con a dónde va). Las señales (`agente_senales`, lo que la gente corrige) también siguen en
  Postgres: la plataforma las escribe a la vez que guarda lo que se corrigió.
- **Rápido primero:** lo leído queda en memoria (1 minuto sin preguntar; hasta 30 se usa mientras se lee de fondo) y
  lo escrito también. Si el Drive no contesta: las rutas de la memoria dicen 503 «La memoria del Drive no contesta
  ahora» (nunca un 500); `lo-que-sabe` sigue sin lo que falte y lo dice; las tareas con la API (Precios, Finanzas,
  Cenefas, RRSS, Mi competencia) siguen sin la memoria o con la de antes, y esperan al Drive como mucho 3 s.
- **Roto** (memoria.json no es la memoria): no se lee ni se escribe encima; se vuelve a una versión anterior del
  archivo desde el Drive.

**Medido** (PC de la oficina, API de Drive falsa con 150 ms por pedido; `tests/test_memoria_agentes.py`): leer en
frío (al prender el servidor) 0,6 s (4 pedidos: permiso, carpeta, archivo y lo que tiene); después, de memoria,
0,2 µs (antes, cada lectura era una consulta a la base de 1 a 5 ms); `lo-que-sabe` en caliente 0,2 ms y en frío
0,46 s, porque lee la memoria y la biblioteca a la vez (una después de la otra eran 0,9 s); anotar o retirar, 0,3 s
(2 pedidos: leerla recién y reescribirla). Con 1.000 notas el archivo pesa 474 KB y los tiempos son los mismos. Hoy
hay 7 notas fuera de Clientes VIP (producción, 01/01/2027).

**Qué hay que correr** (una vez, después de publicar; consola de Render `core-tienda-api` → Shell o un job de
Render con el mismo comando, desde `backend/`, mejor de 19 a 1, fuera de las rutinas):

1. `python -m scripts.memoria_al_drive` — qué copiaría (no cambia nada).
2. `python -m scripts.memoria_al_drive --aplicar` — copia cada nota con su número y comprueba que quedaron. Se puede
   volver a correr: lo que ya está en el Drive no se pisa.
3. `python -m scripts.memoria_al_drive --medir` — cuánto tarda leerla del Drive de verdad (solo lee).

Las filas quedan en la base como respaldo hasta que se vaya Supabase (nadie las lee). Entre publicar y correr la
copia, las rutinas ven la memoria vacía (menos lo que anoten en ese rato).
