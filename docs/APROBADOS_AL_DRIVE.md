# Lo aprobado, al Drive — diseño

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
  y que todo el pedido quede por debajo de ~90 MB (lo que no entra va sin original y queda dicho). El servidor copia
  cada original a un temporal de a 1 MB con su SHA-256 (sin tenerlo entero en memoria) y lo sube al Drive con el
  almacén (área nueva `Entregas/Originales`, subida reanudable de a tramos si pasa de 5 MB) **mientras** sigue con lo
  demás de la entrega (medir, nombrar, renombrar el ZIP, la IA): casi no suma tiempo. La referencia (~250 bytes) va a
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
  a Finalizado), todo el envío cuando se aprueba. Pasar la tarjeta a Finalizado «a mano» (sin decisión) no guarda
  nada.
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
- «Ver lo aprobado en el Drive» (abre el link en otra pestaña) en la ficha de la acción (`PanelAccion`, debajo del
  encabezado) y arriba en la tarjeta (`VistaEntregas`, Resumen), con «12 archivos», «Guardando 2 en el Drive…» o
  «1 sin el original: pedíselo a la agencia». Sin nada guardado, no se muestra.

## 4. Lo aprobado antes de esto

`python -m scripts.aprobados_al_drive` (sin cambiar nada: qué haría) y `--aplicar`. Busca lo aprobado sin fila en
`calendario_aprobados_drive` (veredictos «aprobada» de envíos decididos; envíos `aprobada` de la forma de antes).
**Decisión:** lo que sale de un ZIP guardado se guarda (es el original); las sueltas de antes solo tienen la vista
previa de 1600 px, **no se guardan** y se listan (acción, tarjeta, archivo) para pedirle el original a la agencia:
una vista previa achicada y recomprimida en la carpeta de lo aprobado se termina publicando por error. Con
`--con-vistas-previas` se guardan igual, con « (vista previa)» en el nombre. `--reintentar` vuelve a poner en la fila
lo `fallido`. En producción hoy hay 8 imágenes y 1 ZIP de entregas: es poco.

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

## Qué falta (31/12/2026)

Ya está en esta rama:

- El diseño (este archivo).
- La migración **0143**, la columna `original` en el modelo y los modelos nuevos registrados.
- El barrido de huérfanos conoce los originales (`CON_REFERENCIAS` de `scripts/archivos_al_drive.py`).
- El servicio `backend/app/services/aprobados_drive.py`. Todavía no lo usa ninguna ruta, así que no cambia nada.
- `tests/test_aprobados_drive.py`: 13 pruebas puras y con el Drive de mentira. Cubren la subcarpeta, el nombre de la carpeta, el « (2)», qué se guarda con cada decisión, qué pasa a anteriores, crear, compartir y reusar la carpeta, copiar, mover a «Versiones anteriores», lo que no se pudo mover, la carpeta que borraron a mano y sacar del ZIP.

Falta:

1. Probar la 0143 contra un Postgres (en el CI o con el de prueba local).
2. El almacén: áreas `Entregas/Originales` y `Entregas/ZIP`, `guardar_ruta` (subir desde un temporal, con la huella
   ya calculada), `en_hilo` público. Mirar antes `almacen_drive.py` del PR #339 (etapa 3) para no duplicar.
3. Las rutas: `originales` en `entregar` y `sumar_archivos`; el ZIP al Drive; `_hay_lugar_para_el_zip` contando solo
   bytes de verdad; «Bajar el ZIP» con referencia; `anotar` en `_aplicar_decision` y la pasada en segundo plano en
   `decidir` y `mover`; las dos rutas del botón; la vuelta en el lifespan.
4. (Hecho: `CON_REFERENCIAS`.)
5. El script `scripts/aprobados_al_drive.py`.
6. La pantalla: `original` en `ImagenLista` y en el borrador (IndexedDB), `originales` en el formulario y en «Sumar
   archivos» (con el tope de 25 MB y el del pedido), el componente del botón en la acción y en la tarjeta,
   `aprobadosApi`.
7. Pruebas: las de la pasada con la base (reintenta, `sin-original`, lo anotado en la decisión), de API como `test_tablero_agencia_api.py` (entregar con
   originales, aprobar imagen por imagen y de la forma de antes, el botón, la agencia sin link) y de la pantalla
   (`lib/calendario/aprobados.test.ts` en `test:calendario`), type-check y lint.
8. Capturas a 1440 y 390 del botón (front local con la API simulada, en 127.0.0.1) en la rama
   `equipo-nocturno/cuaderno`, `cuaderno/recorridos/2026-12-31/`.

## Para decidir (Ivan)

- **La agencia no ve el link** (la carpeta junta lo aprobado de todas las agencias de la acción). ¿Está bien así?
- **Copiar y no mover** el original al aprobarlo: más claro y no rompe el almacén, pero ocupa el doble en la casilla
  (15 GB compartidos con el Gmail y los precios). Con el uso estimado (25 tarjetas por mes) son unos 250 MB por mes.
- **Una pieza reabierta** (venía aprobada y ahora tiene cambios) sigue en la carpeta hasta que se apruebe la que la
  reemplaza; recién ahí pasa a «Versiones anteriores».
- **Finalizado a mano** (sin decisión) no guarda nada en el Drive.
