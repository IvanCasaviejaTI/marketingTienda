# Lo aprobado, al Drive — diseño y cómo quedó

> Ivan (31/12/2026): «Cuando nosotros aprobamos una imagen, que se guarde automáticamente en el Drive. Se debe crear
> la carpeta con el nombre de la acción si no está creada ya; muchas veces tendrás muchas tareas distintas que son de
> la misma acción, por eso es importante que esté bien relacionada la acción con la tarea. Adentro de esa carpeta
> ordenaríamos con subcarpetas: Banners, RRSS, etc.» Sobre quién lo ve, «ok con link»: un botón «Ver lo aprobado en
> el Drive» en cada acción, con un link que abre cualquiera que lo tenga (sin cuenta de Google). El link aparece solo
> adentro de la plataforma.

## Cómo queda en el Drive del Escuadrón

```
Materiales aprobados/                              privada: la ve solo la casilla
    Ciberlunes 2026/                               cualquiera con el link puede verla (el botón de la acción)
        Banners/
            BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg
            BANNER-CHECKOUT_Ciberlunes_2026-11.png
        RRSS/
            RRSS-FEED_Ciberlunes_2026-11.jpg
        KV/
            KV_Ciberlunes_2026-11.png
        Versiones anteriores/
            Banners/
                BANNER-HEADER-WEB_Ciberlunes_2026-11 (aprobada el 20-11-2026).jpg
    Navidad 2026 (Redexpres)/                      una acción de otro mundo lleva el nombre del mundo
    Sin acción - Folleto de verano 2027/           una tarjeta sin acción tiene su propia carpeta
```

- **La carpeta de la acción**: «<Acción> <año del inicio de la acción>» (Ciberlunes 2026 y Ciberlunes 2027 no se
  mezclan; si el nombre ya trae el año, no se repite). Todas las tareas de una acción (`calendario_tareas.barra_id`)
  van a la misma carpeta. Se crea con el primer archivo aprobado; si ya existe una con ese nombre, se reusa. Su id y
  su link quedan anotados (`calendario_carpetas_drive`): si después cambia el nombre de la acción, la carpeta sigue.
- **La subcarpeta**: el material de la nomenclatura (#333). Primero el que dice el nombre del archivo (un KV en una
  tarjeta de banners va a KV), si no el del tipo de la tarjeta. BANNER→Banners, RRSS→RRSS, MAILING→Mailing, POP→POP,
  CENEFA→Cenefas, DESTACADO→Destacados, KV→KV, EMM→Email marketing, y los demás con el nombre del catálogo; sin
  material, «Otros».
- **El nombre**: el de la nomenclatura, tal cual lo guardó la plataforma. Si otra tarjeta de la misma acción ya tiene
  uno igual, el nuevo lleva « (2)»: nunca se pisa una con otra.
- **Lo reemplazado**: si una pieza ya aprobada se reemplaza y se aprueba la nueva, la nueva queda en su lugar y la de
  antes pasa a «Versiones anteriores/<Subcarpeta>», con la fecha en que se había aprobado en el nombre. «La de antes»
  es la de la historia de la pieza (`anterior_id`, #335) o, en la misma tarjeta, una con el mismo nombre (otra fase,
  otro envío). De otra tarjeta, nunca.
- **El link**: solo la carpeta de la acción se comparte («cualquiera con el link puede ver», `compartir_con_link` de
  `drive_escuadron.py`). «Materiales aprobados» queda privada.

## 1. Los originales llegan al servidor (al entregar)

Hoy el servidor recibe de cada imagen suelta solo la vista previa de 1600 px (el navegador la achica,
`frontend/lib/calendario/entregas.ts`) y el principio del original (`cabeceras`). Lo aprobado tiene que ser el
**original**:

- **Sueltas.** El navegador manda además `originales` (uno por cada imagen que viaja, en el orden de `imagenes`; un
  Blob vacío en las que salieron del ZIP, como `cabeceras`), en `entregar` y en `sumar_archivos`. Hasta 25 MB cada uno
  y que todo el pedido quede por debajo de ~90 MB (lo que no entra va sin original y el formulario lo dice antes de
  mandar: `lib/calendario/aprobados.ts`). El servidor copia cada original a un temporal de a 1 MB con su SHA-256 (sin
  tenerlo entero en memoria: `almacen.a_temporal`), controla que empiece con su cabecera (es el archivo que se midió y
  se nombró; si no, no se guarda) y lo sube al Drive con el almacén (área nueva `Entregas/Originales`,
  `almacen.guardar_ruta`, subida reanudable de a tramos si pasa de 5 MB) **mientras** sigue con lo demás de la entrega
  (medir, nombrar, renombrar el ZIP): casi no suma tiempo. La referencia (~250 bytes) va a
  una columna nueva, `calendario_version_archivos.original` (`deferred`). Si el Drive no anduvo, los bytes van a la
  base como hace el almacén, con el mismo tope que los ZIP (ZIP_TOPE_MB) y adentro de `_guardar_el_zip`
  (`_UN_ZIP_POR_VEZ` + `_zips_sin_confirmar`); si no entran, el archivo queda sin original. Las vistas previas siguen
  como hoy (son las que se miran y se marcan).
- **ZIP.** Va al Drive (área `Entregas/ZIP`) apenas se renombra, en paralelo con lo que sigue; en
  `calendario_version_zips.datos` queda la referencia. Si el Drive no anduvo, como hoy: los bytes si entran en
  ZIP_TOPE_MB. Ese tope cuenta solo los bytes que de verdad están en la base (`octet_length(datos) >=
  almacen.TOPE_REFERENCIA`), así que **los 100 MB dejan de frenar** a los ZIP que están en el Drive. «Bajar el ZIP»
  lee la referencia con `almacen.leer_para_servir`. El tope de 40 MB por ZIP queda (memoria).
- **Importante (huérfanos):** `scripts/archivos_al_drive.py --huerfanos` borra lo del almacén que ninguna fila nombra.
  Hay que sumar a `CON_REFERENCIAS` `("calendario_version_archivos", "original")` y `("calendario_version_zips",
  "datos")`, y a los nombrados los `drive_id` de `calendario_aprobados_drive`. Si no, el barrido borraría los
  originales.

## 2. Al aprobar (en segundo plano)

- **Qué se guarda.** Cuando el envío queda decidido (`resultado` en aprobada / cambios / avanzar; si pasa al siguiente
  aprobador de la cadena, todavía nada): imagen por imagen (#335), lo que quedó «Aprobada» (lo arrastrado apunta a su
  archivo de verdad con `veredictos.origen` y no se guarda dos veces); de la forma de antes (o arrastrando la tarjeta
  a Finalizado), todo el envío cuando se aprueba. Pasar la tarjeta a Finalizado «a mano» (sin decisión, quien no está
  en la cadena) también guarda (Ivan, 01/01/2027): lo aprobado que faltaba y lo que esperaba revisión, porque la
  tarjeta se da por aprobada (`anotar_lo_aprobado`). Lo que volvió con cambios, no.
- **Nunca se pierde una aprobación.** `_aplicar_decision` anota en su misma transacción una fila por archivo en
  `calendario_aprobados_drive` (estado `pendiente`, `ON CONFLICT DO NOTHING` por archivo). Aprobar sigue siendo
  instantáneo. Después de contestar, `decidir` y `mover` dejan corriendo `archivar_pendientes(tarea)` (BackgroundTasks).
- **El trabajo con el Drive**, de a uno en todo el proceso (un `asyncio.Lock`), en tres pasos cortos para no tener una
  conexión de la base tomada mientras se espera a Google: leer de la base → hacer en el Drive (en los hilos del
  almacén) → anotar.
  - Suelta con el original en el Drive: `files.copy` del lado de Google (no baja ni sube nada) a la subcarpeta, con
    `appProperties.origen = core-tienda-aprobados` (fuera del barrido de huérfanos).
  - Suelta con el original en la base, o un archivo del ZIP: se saca del ZIP (por su lugar en el índice,
    `indice_zip`) a un temporal y se sube de a tramos.
  - Sin original (una entrega de antes, una de más de 25 MB): estado `sin-original`, no se reintenta, y la acción lo
    dice («pedíselo a la agencia»). La vista previa nunca se guarda sola.
  - Lo de antes de esa pieza pasa a «Versiones anteriores» (`files.update` con addParents/removeParents y el nombre
    nuevo). Si eso falla, lo nuevo igual queda (su `drive_id` anotado) y en la próxima vuelta se termina de mover.
- **Reintentos.** Si algo falla: `intentos+1`, el error sin secretos y el próximo intento a los 5, 10, 20… minutos
  (hasta 6 h). Una vuelta cada 10 minutos (`run_aprobados_al_drive_loop`, en el lifespan con los demás) reintenta lo
  vencido y lo que quedó de un reinicio. Después de 8 intentos, `fallido` (el script lo vuelve a poner en la fila).
  Si la carpeta de la acción ya no está (la borraron a mano), se vuelve a buscar o crear una vez.
- Sin Drive (una PC, `ARCHIVOS_EN_DRIVE=0`) lo anotado espera.

## 3. El botón

- `GET /calendario/barras/{id}/aprobados` (la ficha de la acción, `_barra_o_404`) y `GET
  /calendario/tareas/{id}/aprobados` (la tarjeta, `_tarea_y_barra`): `{link, carpeta, archivados, pendientes,
  fallidos, sinOriginal: [nombres], tarea: {…lo mismo, de esa tarjeta}}`. Solo el equipo: una cuenta externa recibe
  403 (la carpeta tiene lo de todas las agencias de la acción).
- «Ver lo aprobado en el Drive» (abre el link en otra pestaña) en la ficha de la acción (`PanelAccion`, arriba de las
  tareas; también en la de un envío) y arriba en la tarjeta (`VistaEntregas`, Resumen), con «12 archivos»,
  «Guardando 2 en el Drive…» o «1 sin el original: pedíselo a la agencia» (`components/calendario/LoAprobadoEnElDrive.tsx`,
  lo puro en `lib/calendario/aprobados.ts`). Sin nada guardado, no se muestra; mientras algo se guarda, vuelve a
  preguntar cada 15 s. A una cuenta externa no se le muestra (y el servidor le da 403).

## 4. Lo aprobado antes de esto

`python -m scripts.aprobados_al_drive` (sin cambiar nada: qué haría) y `--aplicar`. Busca lo aprobado sin fila en
`calendario_aprobados_drive` (veredictos «aprobada» de envíos decididos; envíos `aprobada` de la forma de antes; la
misma búsqueda que Finalizado a mano, `lo_aprobado_sin_anotar`). **Decisión:** lo que sale de un ZIP guardado se
guarda (es el original); las sueltas de antes solo tienen la vista previa de 1600 px, **no se guardan** y se listan
(acción, tarjeta, archivo) para pedirle el original a la agencia (con `--aplicar` quedan anotadas «sin el original»:
la tarjeta lo dice). Una vista previa achicada y recomprimida en la carpeta de lo aprobado se termina publicando por
error. Con `--con-vistas-previas` se guardan igual, con « (vista previa)» en el nombre (también las que ya estaban
«sin el original»). `--reintentar` vuelve a poner en la fila lo `fallido`. Un envío de antes del 02/12/2026 no tiene
sus archivos anotados: se cuenta y no se guarda. En producción hoy hay 8 imágenes y 1 ZIP de entregas: es poco.

## La base (migración 0143, detrás de la 0142)

- `calendario_version_archivos.original` (bytea, admite vacío): la referencia al Drive o, si no anduvo, los bytes.
- `calendario_aprobados_drive`: archivo (único), tarea, envío, carpeta (`carpeta_clave`: el id de la acción o
  `tarea:<id>`), estado, subcarpeta, nombre, `drive_id`, `de_vista_previa`, intentos, error, próximo intento, quién
  aprobó y las fechas.
- `calendario_carpetas_drive`: clave, acción, nombre, `drive_id`, link.
- Seguridad por fila prendida y sin permisos para `anon` ni `authenticated`, como la 0142. Postgres no reescribe la
  tabla de archivos (una columna que admite vacío).

## Lo que se mide

Con el Drive de mentira con demora (como en `docs/ARCHIVOS_AL_DRIVE.md`): lo que suma la subida de los originales a
la entrega (tiene que ser casi nada: va en paralelo) y lo que tarda aprobar antes y después (igual: el Drive va
después de contestar).

Medido el 01/01/2027 (API del worktree contra un Postgres local, Drive de mentira con 0,5 s por pedido, 3 sueltas y un
ZIP, mediana de 3): entregar con los originales, 1,00 s; sin ellos (una pantalla de antes), 1,02 s. Aprobar: 0,03 s.
Sin Drive, los originales van a la base y cada uno mira el tope (una suma y el tamaño de la base): ese camino es solo
el respaldo.

## Cómo quedó (01/01/2027)

Todo lo de arriba está hecho en esta rama (PR #342):

- **El almacén** (`app/services/almacen.py`, el de la etapa 1; no se duplicó nada): áreas `Entregas/Originales` y
  `Entregas/ZIP`, `guardar_ruta` (sube desde un temporal con la huella ya calculada; lo grande, de a tramos con la
  subida reanudable de `drive_escuadron`), `a_temporal` y `en_hilo` público. `scripts/almacen_drive.py` (los baldes
  del Storage, por clave) no sirve para esto: acá son columnas de filas, que es lo que hace `almacen.py`.
- **Las rutas** (`app/api/routes/entregas.py`): `originales` en `entregar` y `sumar_archivos`; el ZIP al Drive en
  paralelo; `_bytes_en_la_base` (el tope de los ZIP cuenta solo lo que de verdad está en la base, ZIP y originales);
  «Bajar el ZIP» con la referencia; `anotar` en `_aplicar_decision`; la pasada en segundo plano en `decidir` y
  `mover`; Finalizado a mano; `GET /calendario/barras/{id}/aprobados` y `GET /calendario/tareas/{id}/aprobados`; la
  vuelta de cada 10 minutos en el lifespan (`app/main.py`).
- **El script** `scripts/aprobados_al_drive.py`.
- **La pantalla**: `original` en `ImagenLista` y en el borrador, `originales` en el formulario y en «Sumar archivos»
  (con el aviso de lo que va sin original), el botón en la acción y en la tarjeta, `aprobadosApi`.
- **Pruebas**: `tests/test_aprobados_drive.py` (puras), `tests/test_aprobados_drive_api.py` (7, con la base y los dos
  Drive de mentira: imagen por imagen con el ZIP, sueltas con su original y «Versiones anteriores», el Drive caído y
  los reintentos, el original que no es el medido o pasa del tope, sumar archivos, Finalizado a mano y el script),
  las de `test_tablero_agencia_api.py` al día con el tope nuevo, `lib/calendario/aprobados.test.ts` en
  `test:calendario`. La 0143 se probó contra un Postgres local (subir, bajar y volver a subir).
- El mapa de pruebas tiene las dos rutas y la vuelta (`tablero.lo-aprobado-en-el-drive`, `tablero.aprobados-al-drive`).

### Después de publicar (en este orden)

1. La migración 0143 la corre el arranque (como todas). Mirar en el registro de Render «Running upgrade 0142 -> 0143» y
   «aprobados: vuelta iniciada».
2. En la consola de Render, desde `backend/`: `python -m scripts.aprobados_al_drive` (qué haría, sin cambiar nada) y
   después `python -m scripts.aprobados_al_drive --aplicar` (lo aprobado de antes).
3. Probar con una tarjeta de prueba: aprobar una imagen y abrir «Ver lo aprobado en el Drive».
4. Si se corre el barrido de huérfanos (`python -m scripts.archivos_al_drive --huerfanos`), ya conoce los originales y
   los ZIP (`CON_REFERENCIAS`).

## Decidido (Ivan, 01/01/2027)

- **La agencia no ve el link** (la carpeta junta lo aprobado de todas las agencias de la acción).
- **Copiar y no mover** el original al aprobarlo: más claro y no rompe el almacén, aunque ocupa el doble en la casilla
  (15 GB compartidos con el Gmail y los precios; con el uso estimado, unos 250 MB por mes).
- **Una pieza reabierta** (venía aprobada y ahora tiene cambios) sigue en la carpeta hasta que se apruebe la que la
  reemplaza; recién ahí pasa a «Versiones anteriores».
- **Finalizado a mano** también guarda lo aprobado (y lo que esperaba revisión: la tarjeta se da por aprobada).
