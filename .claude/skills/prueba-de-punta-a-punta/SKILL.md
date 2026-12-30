---
name: prueba-de-punta-a-punta
description: El oficio del Escuadrón Lechuza para saber qué anda y qué no de Core Tienda — cada mañana, la prueba de humo en producción con la cuenta de pruebas y la IA de verdad (Validación de RRSS, una cenefa, el Convertidor, Buscar precios, «Solo este producto», las listas y cada pantalla), y cada noche, en la copia, una sesión para romper un área distinta del mapa de pruebas, como usuarios (Martina) y como testers (Ramiro). Qué hacer cuando algo falla (pizarra, mail corto a Ivan, arreglo en el día) y cómo mantener el mapa al día. Usalo en la rutina «Escuadrón Lechuza: prueba de punta a punta», en el paso 2 de la noche y cada vez que sale una pantalla, una ruta o un trabajo de fondo nuevo.
---

# La prueba de punta a punta

Ivan (22/12/2026): «el Escuadrón es un equipo dedicado a la plataforma y a Tienda Inglesa; tienen que probar toda la
app, como usuarios, como testers, romperla de todas las maneras, probar cada rincón de la aplicación y tener la
seguridad de qué anda y qué no anda».

Ese día se supo que nadie sabía si la Validación de RRSS andaba: la noche recorría una copia con la IA simulada y nunca
producción con la IA de verdad. Desde entonces hay tres piezas:

| Pieza | Dónde | Para qué |
|---|---|---|
| **El mapa de pruebas** | `backend/app/data/mapa_de_pruebas.json` (y `docs/equipo-nocturno/MAPA_DE_PRUEBAS.md`, que se genera) | Todo lo que hay que probar: cada pantalla, cada función y cada trabajo de fondo del servidor, con quién la usa, el camino feliz, los casos borde, cómo romperla, si usa IA, qué crea y cómo se limpia, qué tan crítica es y **dónde se puede probar** (`produccion`, `solo_lectura_en_produccion` o `solo_copia`). |
| **La prueba de la mañana** | `scripts/humo.py` (con `registro.py`, `pasos.py` y `plataforma.py`) | Producción, la IA de verdad, como una persona, cada día hábil. |
| **El panel «Salud de la plataforma»** | `/escuadron#salud` (GET y POST `/escuadron/salud`) | Qué anda, qué no, qué no se pudo probar y qué hay que volver a probar, desde cuándo, con la captura. Ivan lo ve sin preguntar. |

## La regla de producción

Producción se toca **solo así**:

- Con la **cuenta de pruebas del Escuadrón** (`ESCUADRON_PRUEBAS_EMAIL` y `ESCUADRON_PRUEBAS_CLAVE`, en las variables
  de la rutina; nunca en el repo, en un mail ni en el cuaderno). Es una «Cuenta automática» sin rol y con
  **exactamente** los permisos de `registro.PERMISOS_DE_LA_CUENTA` (la misma lista está en el servidor): si `/auth/me`
  le muestra **uno solo** que no esté ahí (admin, Clientes VIP, la oficina, pedir cambios, editar o borrar, el
  Diccionario compartido, tareas del calendario, la Triada…), `humo.py` no corre. Es la única cuenta que anota lo de
  producción en el panel: el servidor no deja que la de agente lo haga.
- **Por la pantalla, como una persona** (Playwright), y con la API para comprobar lo que no se ve y para limpiar.
- **Solo lo que el mapa deja** (`donde`): nada `solo_copia`; lo `solo_lectura_en_produccion`, solo mirando.
- **Limpiando lo que crea**: todo lleva «ESCUADRÓN PRUEBA», **se anota para limpiar antes de crearlo** (en
  `informe.json`, por su nombre) y se borra (las validaciones de RRSS, las listas). Si algo se corta, la fase de
  cierre lo encuentra por el nombre y lo borra. Las corridas de cenefas no se pueden borrar: el informe de producción
  no cuenta las que tienen el Excel «ESCUADRÓN-PRUEBA-…» (por el nombre, no por quién la hizo).
- **Nunca**: «Salió bien» en una cenefa, confirmar alias del Convertidor, marcar placas de RRSS (le enseña a Ramiro),
  mandar avisos o mails a personas, abrir un mes de Redexpres, confirmar facturas, logout (invalida los pases de la
  cuenta), archivos enormes, 429 a propósito, bloquear la cuenta, `/campanas/correr` ni `/precios-semana/correr`.
- **El login se intenta una sola vez por día** con la misma cuenta y clave: si falla (401, 403 o 429), queda una marca
  en la carpeta temporal (sin la clave) y ni las otras fases ni `salud.py` vuelven a intentar (al quinto error la
  cuenta se bloquea 15 minutos y el contador no vuelve a cero hasta que entre bien). Se arregla la clave en la rutina,
  no se insiste.
- **Las capturas de producción tienen datos reales**: van solo al Storage privado (bucket «salud-plataforma») por el
  POST de resultados. Nunca al cuaderno, al repo, a un artefacto de GitHub ni a un mail. Cuando la función vuelve a
  andar se borran, y lo de más de 30 días se borra solo al terminar cada corrida.
- **Lo justo de IA**: la prueba diaria gasta entre US$ 0,25 y 0,45 (se ve en el panel y en Administración → Uso de IA,
  a nombre de la cuenta de pruebas). Lo que paga IA no se reintenta.

## Cada mañana (la rutina, de lunes a viernes a las 6:40 de Montevideo)

```bash
K=.claude/skills/prueba-de-punta-a-punta/scripts
pip install -q playwright pillow openpyxl python-pptx && python -m playwright install chromium
python $K/humo.py --fase preparar   --salida $S/humo     # el servidor y entrar (1 a 2 min)
python $K/humo.py --fase pantallas  --salida $S/humo     # cada pantalla, y las críticas en el celular (4 a 6 min)
python $K/humo.py --fase rrss       --salida $S/humo     # RRSS con planilla y con mailing, la IA de verdad (3 a 4 min)
python $K/humo.py --fase precios    --salida $S/humo     # Buscar precios, «Solo este producto», Comparar con Tienda, una lista
python $K/humo.py --fase materiales --salida $S/humo     # la cenefa chica, el Convertidor y la IA del día
python $K/humo.py --fase cierre     --salida $S/humo --publicar   # limpia, lo de fondo, y publica (una sola vez)
cat $S/humo/informe.md
```

- **Cada fase entra en 8 minutos** (el Bash de la rutina corta a los 10): cada paso tiene su tope (`tope_s` en
  `registro.py`; pasado, los pedidos cortan solos y la pantalla deja de esperar) y la suma de los topes de cada fase
  no pasa de 8 minutos (lo controla `backend/tests/test_prueba_de_humo.py`). Si igual una fase pasa los 9 minutos, el
  guardián de `humo.py` guarda lo que hay, marca el paso en curso como «no anda: se cortó» y sale con código 3: no
  se pierde nada, y lo que había creado lo borra el cierre.
- **`informe.json` se guarda después de cada paso** (y lo que hay que limpiar, apenas cambia). Las fases se juntan ahí;
  lo que una fase necesita de otra (los productos de la búsqueda para «Solo este producto», las listas y la IA del
  jueves) también pasa por ahí. Se publica **una sola vez**, con la de cierre (si no, una falla contaría dos veces).
- Una **conexión cortada o un tope pasado** es «no anda» con el motivo («no contestó en 120 s», «se cortó la
  conexión»), no «no se pudo probar»: si la IA se cuelga leyendo el mailing, es rojo y se avisa. «No se pudo probar»
  queda para lo que de verdad no se probó (sin cuenta, sin permiso, sin navegador, porque falló un paso anterior).
- Los lunes, antes de `--fase rrss`, mirá con la cuenta de agente `GET /precios-semana/estado`: si el scrapeo de los
  lunes sigue corriendo, esperá hasta 20 minutos (no se pisan en Render).
- La primera vez (o si cambió el entorno): `python $K/humo.py --preparar` comprueba que llega a la web, a la API, que
  arranca Chromium y que la cuenta tiene exactamente sus permisos, y crea la lista fija de la cuenta («ESCUADRÓN
  PRUEBA · fija, no borrar», para mirar el chequeo diario de las listas). Si no llega a la web desde la nube:
  `--sin-navegador` (las pantallas quedan en gris con el motivo) y un solo mail a Ivan diciendo qué dominio falta.
- **Repetir un paso**: `--solo rrss-planilla` (cualquier día). Va aparte (`repaso.json` y `repaso.md`, nunca pisa el
  informe de la mañana) y, con `--publicar`, se anota como corrida «manual» (no es la prueba de la mañana: no apaga el
  cartel de «no corrió»). Contra la plataforma local o la copia: `--en-seco` (usa la cuenta de la copia,
  `escuadron-pruebas@example.com` con `CLAVE_ESCUADRON_PRUEBAS`, y nunca corre contra producción).

**Qué significa cada estado** (en `informe.md` y en el panel):

- 🟢 **anda**: pasaron todas las comprobaciones. Nada da verde sin comprobar lo que tiene que salir: un 200 de la IA
  con «errores», una respuesta que empieza con «No pude…», una columna o mecánica que ya estaba aprendida (no llamó a
  la IA) o un 4xx de la API al abrir una pantalla son 🔴.
- 🔴 **no anda**: falló una comprobación, hubo un 5xx o un 4xx de nuestra API (salvo 401, 403 de una parte que pide
  otro permiso, 429 y la foto que ya no está, que son avisos), una excepción en la pantalla, no contestó a tiempo, se
  cortó o quedó girando. Si después **no se pudo volver a probar**, sigue en rojo (con desde cuándo y sus fallas
  seguidas) y un aviso de por qué esa vez no se probó.
- ⚪ **no se pudo probar**: siempre con su motivo («falta el permiso X», «sin navegador», «dependía de Y», «en seco: sin
  la IA de verdad»). **Nunca cuenta como que anda.** Las pantallas que la cuenta no puede abrir a propósito (Clientes
  VIP, Administración, las de superusuario, el Diccionario) quedan grises y se comprueba que no dejen entrar; si la
  cuenta entra (también en las de superusuario), es 🔴 (un agujero de permisos).
- 🕒 **hay que volver a probar**: anduvo, pero hace demasiado (más de un día hábil lo que se prueba todos los días; más
  de 8 días lo que se prueba una vez por semana; 14 si se usa poco). No cuenta como que anda.
- Los **avisos** no cambian el color: «lento», «falló una vez y se reintentó», «en el celular se sale de costado».

Los pasos de cada día (`registro.py`): servidor, entrar, pantallas, link vencido, **RRSS con planilla por la pantalla**
(las placas 01 y 02 de `backend/evals/ejemplos/ramiro_rrss` como yerba y aceite y un CSV de 3 filas: la yerba con el
precio bien, el aceite con diferencias, «1 producto sin placa», el Excel con la fila del aceite y su imagen, «Las de hoy»
y borrarla), **RRSS con mailing por la API**, **Buscar precios** en Ta-Ta y El Dorado por la pantalla (elegidas en el
panel «Fuentes», como una persona; los chips, el modal de marcas, «Más barato», el Excel), **la búsqueda de Productos
de TI** («dulce de leche» por la API, sin IA: separa «el catálogo no baja» de «falla la IA de Comparar»; si no anda,
el informe dice primero el motivo que da el 503, como «el catálogo de Tienda Inglesa no baja: el e-commerce tardó
demasiado en responder»; un 503 en menos de 2 s es la espera de 15 min tras un fallo, no un intento; Comparar queda
«no se pudo» con el mismo motivo; es crítica: va a la pizarra como arreglo del día y con mail a Ivan), **«Solo
este producto» y «Comparar con Tienda Inglesa»** (se usan todos los días: se prueban todos los días), una **lista** (crear, ver, borrar
y la fija), una **cenefa chica** de Redexpres (preview, confirmar con «No guardar» y el PPTX con el precio), el
**Convertidor** (3 filas, Lucía propone 2 descripciones sin aprobarlas, el Excel), **lo de fondo** (la purga de RRSS,
la retención de cenefas con la corrida de la prueba de ayer, la cotización, Mi competencia, las campañas del día hábil
que ya tenía que terminar, el auto-sync, la guía, la campanita, el soporte de cadenas) y **la IA del día**:

| Día | La IA de verdad |
|---|---|
| Lunes | Mi competencia (sugerir el perfil: tiene que usar la IA) y Don Tino (que conteste del calendario) |
| Martes | Ramiro (una pregunta) y Valentina en Listas |
| Miércoles | Lucía con las columnas y la mecánica (con nombres nuevos cada día, así la IA se llama de verdad; sin confirmar) |
| Jueves | Valentina en Precios |
| Viernes | Martina a ciegas en producción: una consigna del flujo más crítico de la semana (hoy, RRSS), con la cuenta de pruebas; lo que vea lo anota con `salud.py anotar --entorno produccion --origen manual --quien martina` (salud.py usa sola la cuenta de pruebas para lo de producción) |

Las campañas: a las 6:40 la corrida de hoy todavía no arrancó (corre 7:30), así que se mira la del **día hábil
anterior**, que tiene que estar «terminada»; corrida más tarde con `--solo fondo`, después de las 7:45, se mira la de
hoy.

Al publicar, en la oficina queda la entrega de Ramiro «Prueba de la mañana: N andan, M no» con el link a `#salud`, y
el propio panel queda probado: `humo.py` mira que muestre la corrida que acaba de publicar y lo anota
(`escuadron.salud`).

## Cuando algo no anda

`--publicar` contesta qué **empezó a fallar**, qué **sigue** fallando y qué **volvió** a andar (`informe.md`, línea
«Publicado»). Se avisa solo de eso, una vez:

1. **Repetí ese paso una sola vez** (`--solo <paso>`): si anda, es un aviso, no una falla. Lo que paga IA, solo si fue
   un 502 del proxy de Render. El catálogo (`productos-ti.buscar`) no se repite: va en un paso que paga IA y, por 15
   minutos, el servidor contesta la espera con el mismo motivo.
2. **Si sigue fallando y es crítico** (crítica «alta» en el mapa, la entrada o RRSS):
   - **A la pizarra**, como arreglo del día: `python $K/salud.py falla --clave <clave> --error "<qué pasó>"` (lado plan,
     a nombre de Ramiro, «No anda: …», en curso, con qué se probó, desde cuándo y el link a `/escuadron#salud`). La
     rutina de pedidos de día lo construye esa misma jornada en `dia/AAAA-MM-DD-arreglo-<clave>` con sus pruebas; lo
     que se publica lo sigue decidiendo Ivan con el botón.
   - **Un mail corto a Ivan** por el buzón de la plataforma (skill `correo-del-equipo`, `CORREO_ENVIO=plataforma`):
     uno por corrida, solo con lo que empezó a fallar o volvió a andar. Asunto `No anda: <función> · DD/MM` (45
     caracteres como mucho). Sin capturas: el link al panel.
   - El cartel de Ramiro en la oficina lo pone solo `--publicar`.
3. **Si no es crítico**: a la pizarra como «anotado» (`salud.py falla`, que decide el estado por la criticidad) para la
   noche, y al cuaderno (skill `cuaderno-de-hallazgos`) **sin capturas de producción**: el link al panel. Sin mail.
4. **Cuando vuelve a andar**: `python $K/salud.py volvio --fila <id>` (la fila de la pizarra pasa a «hecho») y, si hubo
   mail, una línea en el mismo hilo.
5. **Si la prueba no pudo correr** (la cuenta no entra, no es automática, tiene un permiso de más, no llega a la web):
   un solo mail a Ivan con qué falta. Nunca reintentes la clave.

## Cada noche: romper un área (en la copia)

En la copia (la plataforma levantada en la nube o el entorno de pruebas) se puede romper de verdad: archivos enormes,
429, permisos, doble clic, sin conexión, la IA que tarda o falla. Cada noche, un área distinta del mapa, para cubrir
todo en la semana:

| Noche | Áreas |
|---|---|
| Lunes | calendario, tareas, tablero (con la agencia) y packaging |
| Martes | rrss, cenefas y convertidor |
| Miércoles | redexpres, finanzas, medios y clientes-vip (solo permisos y pantallas vacías) |
| Jueves | precios, listas, productos-ti y competencia |
| Viernes | admin, entrada, escuadron, chats y general |

```bash
python $K/salud.py area-de-hoy          # las áreas de esta noche
python $K/salud.py proximas --n 15      # de esas, las que hace más días que no se prueban (las críticas primero)
```

- Primero las críticas «alta» del área; después las de `proximas`. Las entradas de tipo **fondo** (los trabajos del
  servidor: la curaduría de Lucía, el archivado de tarjetas, las purgas, mantener despierto, los resúmenes VIP…) se
  prueban mirando su efecto (el camino feliz de cada una).
- **Martina, como usuaria** (agente `martina-usuaria`, biblioteca `biblioteca-martina`): 2 consignas del camino feliz
  del área, una en el celular, a ciegas.
- **Ramiro, como tester** (agente `ramiro-tester`, biblioteca `biblioteca-ramiro`): los casos borde y «cómo romperla» de
  cada función del mapa; los permisos por la API con las cuentas de la copia y cuentas creadas en su `/admin`.
- Los dos anotan **todo lo que probaron de una vez** (una sola entrada: el login tiene un tope de 10 por minuto y la
  cuenta se bloquea al quinto error):

  ```bash
  # noche.json: [{"clave": "tablero.mover", "estado": "no_anda", "error": "…", "captura": "x.jpg"}, …]
  python $K/salud.py anotar --archivo noche.json --entorno copia --origen exploratoria --quien ramiro
  ```

  (la cuenta de agente, `VIP_*`, que anota solo en la copia; `--clave … --estado …` para una suelta). Lo de la copia
  cuenta en el panel: lo que solo se prueba de noche deja de estar «sin probar». Lo que encuentran va además al
  cuaderno, con su captura (de la copia, sí).
- Lo que conviene volver a mirar en producción va a `cuaderno/salud/manana.txt` (una clave por renglón): la rutina
  de la mañana, después del cierre, corre los pasos que lo cubren con `humo.py --repetir manana.txt --publicar` (va
  aparte, como «manual») y lo vacía.
- **Cada caso que encontró algo se vuelve un paso** (o una comprobación de un paso) en `pasos.py`: así la prueba de
  la mañana crece con lo que se rompió.

## Mantener el mapa

- **Toda pantalla, ruta o trabajo de fondo nuevo lleva su entrada en el mismo PR**: `backend/tests/test_mapa_de_pruebas.py`
  se pone en rojo si falta (cada `page.tsx`, cada ruta de la API, cada `asyncio.create_task(run_…)` de
  `app/main.py`, que va en `trabajos` de una entrada de tipo `fondo`), si el mapa nombra algo que ya no existe o si
  una entrada no tiene sus casos borde.
- `RUTAS_POR_LLEGAR` (en `backend/scripts/mapa_de_pruebas.py`) tiene las rutas de las ramas que estaban abiertas
  cuando entró el mapa (el uso del Escuadrón y Clientes VIP etapa 6): cuentan como
  cubiertas para que esos PR no se pongan en rojo. Cuando una entra, la noche de su área le escribe su entrada y la
  saca de ahí.
- Si cambia el camino feliz de un paso diario, se toca `pasos.py` (y su prueba en `backend/tests/test_prueba_de_humo.py`).
  Si un paso nuevo hace pasar una fase de 8 minutos, va en otra fase (la prueba lo controla).
- Después de tocar el JSON: `python backend/scripts/mapa_de_pruebas.py --md` (el Markdown lo controla la misma prueba).
- **Las claves no se renombran nunca** (son la historia del panel). Si una función desaparece, su entrada se borra.
- Los campos de cada entrada están en el propio JSON; `humo` dice qué paso de la mañana la cubre y tiene que coincidir
  con `registro.py` (la prueba lo controla, y que ningún paso de producción toque algo `solo_copia`).

## Costos y tiempos

| Fase | Tiempo (tope) | IA de la plataforma |
|---|---|---|
| Preparar | 1 a 2 min (3,5) | — |
| Pantallas (42, y 7 en el celular) | 4 a 6 min (8) | — |
| RRSS (planilla por la pantalla y mailing por la API) | 3 a 4 min (8) | unos US$ 0,17 |
| Precios (buscar en 2 cadenas, «Solo este», Comparar con Tienda, una lista) | 3 a 4 min (8) | unos US$ 0,04 |
| Materiales (cenefa chica, Convertidor y la IA del día) | 3 a 5 min (8) | US$ 0,03 a 0,16 |
| Cierre (limpiar, lo de fondo, publicar) | 1 a 2 min (5,5) | — |
| **Total** | **15 a 23 min** | **US$ 0,25 a 0,45 por día** |
