---
name: prueba-de-punta-a-punta
description: El oficio del Escuadrón Lechuza para saber qué anda y qué no de Core Tienda — cada mañana, la prueba de humo en producción con la cuenta de pruebas y la IA de verdad (Validación de RRSS, una cenefa, el Convertidor, Buscar precios, las listas y cada pantalla), y cada noche, en la copia, una sesión para romper un área distinta del mapa de pruebas, como usuarios (Martina) y como testers (Ramiro). Qué hacer cuando algo falla (pizarra, mail corto a Ivan, arreglo en el día) y cómo mantener el mapa al día. Usalo en la rutina «Escuadrón Lechuza: prueba de punta a punta», en el paso 2 de la noche y cada vez que sale una pantalla o una ruta nueva.
---

# La prueba de punta a punta

Ivan (22/12/2026): «el Escuadrón es un equipo dedicado a la plataforma y a Tienda Inglesa; tienen que probar toda la
app, como usuarios, como testers, romperla de todas las maneras, probar cada rincón de la aplicación y tener la
seguridad de qué anda y qué no anda».

Ese día se supo que nadie sabía si la Validación de RRSS andaba: la noche recorría una copia con la IA simulada y nunca
producción con la IA de verdad. Desde entonces hay tres piezas:

| Pieza | Dónde | Para qué |
|---|---|---|
| **El mapa de pruebas** | `backend/app/data/mapa_de_pruebas.json` (y `docs/equipo-nocturno/MAPA_DE_PRUEBAS.md`, que se genera) | Todo lo que hay que probar: cada pantalla y cada función, con quién la usa, el camino feliz, los casos borde, cómo romperla, si usa IA, qué crea y cómo se limpia, qué tan crítica es y **dónde se puede probar** (`produccion`, `solo_lectura_en_produccion` o `solo_copia`). |
| **La prueba de la mañana** | `scripts/humo.py` (con `registro.py`, `pasos.py` y `plataforma.py`) | Producción, la IA de verdad, como una persona, cada día hábil. |
| **El panel «Salud de la plataforma»** | `/escuadron#salud` (GET y POST `/escuadron/salud`) | Qué anda, qué no y qué no se pudo probar, desde cuándo, con la captura. Ivan lo ve sin preguntar. |

## La regla de producción

Producción se toca **solo así**:

- Con la **cuenta de pruebas del Escuadrón** (`ESCUADRON_PRUEBAS_EMAIL` y `ESCUADRON_PRUEBAS_CLAVE`, en las variables
  de la rutina; nunca en el repo, en un mail ni en el cuaderno). Es una «Cuenta automática» sin admin, sin Clientes
  VIP, sin la oficina, sin pedir cambios y sin nada de editar o borrar. Si `/auth/me` le muestra un permiso de más,
  `humo.py` no corre.
- **Por la pantalla, como una persona** (Playwright), y con la API para comprobar lo que no se ve y para limpiar.
- **Solo lo que el mapa deja** (`donde`): nada `solo_copia`; lo `solo_lectura_en_produccion`, solo mirando.
- **Limpiando lo que crea**: todo lleva «ESCUADRÓN PRUEBA» y se borra (las validaciones de RRSS, las listas). Las
  corridas de cenefas no se pueden borrar: el informe de producción no cuenta las de la cuenta de pruebas.
- **Nunca**: «Salió bien» en una cenefa, confirmar alias del Convertidor, mandar avisos o mails a personas, abrir un mes
  de Redexpres, confirmar facturas, logout (invalida los pases de la cuenta), archivos enormes, 429 a propósito,
  bloquear la cuenta, `/campanas/correr` ni `/precios-semana/correr`.
- **Las capturas de producción tienen datos reales**: van solo al Storage privado (bucket «salud-plataforma») por el
  POST de resultados. Nunca al cuaderno, al repo, a un artefacto de GitHub ni a un mail.
- **Lo justo de IA**: la prueba diaria gasta entre US$ 0,25 y 0,40 (se ve en el panel y en Administración → Uso de IA,
  a nombre de la cuenta de pruebas). Lo que paga IA no se reintenta.

## Cada mañana (la rutina, de lunes a viernes a las 6:40 de Montevideo)

```bash
K=.claude/skills/prueba-de-punta-a-punta/scripts
pip install -q playwright pillow openpyxl python-pptx && python -m playwright install chromium
python $K/humo.py --fase preparar  --salida $S/humo     # el servidor y entrar (1 a 2 min)
python $K/humo.py --fase pantallas --salida $S/humo     # cada pantalla, y las críticas en el celular (unos 4 min)
python $K/humo.py --fase flujos    --salida $S/humo     # RRSS, cenefa, Convertidor, precios, listas, fondo, IA del día
python $K/humo.py --fase cierre    --salida $S/humo --publicar   # limpia y publica en el panel (una sola vez)
cat $S/humo/informe.md
```

- Cada fase entra en menos de 8 minutos (el Bash de la rutina corta a los 10). Las fases se juntan en
  `$S/humo/informe.json`; se publica **una sola vez**, con la de cierre (si no, una falla contaría dos veces).
- Los lunes, antes de los flujos, mirá con la cuenta de agente `GET /precios-semana/estado`: si el scrapeo de los lunes
  sigue corriendo, esperá hasta 20 minutos (no se pisan en Render).
- La primera vez (o si cambió el entorno): `python $K/humo.py --preparar` comprueba que llega a la web, a la API y que
  arranca Chromium, y crea la lista fija de la cuenta («ESCUADRÓN PRUEBA · fija, no borrar», para mirar el chequeo
  diario de las listas). Si no llega a la web desde la nube: `--sin-navegador` (las pantallas quedan en gris con el
  motivo) y un solo mail a Ivan diciendo qué dominio falta.
- Repetir un paso: `--solo rrss-planilla` (cualquier día). Contra la plataforma local o la copia: `--en-seco` (usa la
  cuenta de la copia, `escuadron-pruebas@example.com` con `CLAVE_ESCUADRON_PRUEBAS`, y nunca corre contra
  producción).

**Qué significa cada estado** (en `informe.md` y en el panel):

- 🟢 **anda**: pasaron todas las comprobaciones.
- 🔴 **no anda**: falló una comprobación, hubo un 5xx, una excepción en la pantalla, se pasó el tiempo o quedó girando.
- ⚪ **no se pudo probar**: siempre con su motivo («falta el permiso X», «sin navegador», «dependía de Y», «en seco: sin
  la IA de verdad»). **Nunca cuenta como que anda.** Las pantallas que la cuenta no puede abrir a propósito (Clientes
  VIP, Administración, las de superusuario) quedan grises y se comprueba que digan «No tenés acceso»; si la cuenta
  entra, es 🔴 (un agujero de permisos).
- Los **avisos** no cambian el color: «lento», «falló una vez y se reintentó», «en el celular se sale de costado».

Los pasos de cada día (`registro.py`): servidor, entrar, pantallas, link vencido, **RRSS con planilla por la pantalla**
(las placas 01 y 02 de `backend/evals/ejemplos/ramiro_rrss` como yerba y aceite y un CSV de 3 filas: la yerba con el
precio bien, el aceite con diferencias, «1 producto sin placa», el Excel con la fila del aceite y su imagen, «Las de hoy»
y borrarla), **RRSS con mailing por la API**, una **cenefa chica** de Redexpres (preview, confirmar con «No guardar» y
el PPTX con el precio), el **Convertidor** (3 filas, Lucía propone 2 descripciones sin aprobarlas, el Excel), **Buscar
precios** en Ta-Ta y El Dorado por la pantalla (los chips, el modal de marcas, «Más barato», el Excel), una **lista**
(crear, ver, borrar y la fija), **lo de fondo** (la purga de RRSS y de cenefas, la cotización, Mi competencia, el
auto-sync, la guía, la campanita, el soporte de cadenas) y **la IA del día**:

| Día | La IA de verdad |
|---|---|
| Lunes | Mi competencia (sugerir el perfil) y Don Tino |
| Martes | Ramiro (una pregunta) y Valentina en Listas |
| Miércoles | Lucía con las columnas y la mecánica (sin confirmar) |
| Jueves | Valentina en Precios, «Solo este producto» y «Comparar con Tienda Inglesa» |
| Viernes | Martina a ciegas en producción: una consigna del flujo más crítico de la semana (hoy, RRSS), con la cuenta de pruebas; lo que vea lo anota con `salud.py anotar --entorno produccion --origen manual --quien martina` |

Al publicar, en la oficina queda la entrega de Ramiro «Prueba de la mañana: N andan, M no» con el link a `#salud`.

## Cuando algo no anda

`--publicar` contesta qué **empezó a fallar**, qué **sigue** fallando y qué **volvió** a andar (`informe.md`, línea
«Publicado»). Se avisa solo de eso, una vez:

1. **Repetí ese paso una sola vez** (`--solo <paso>`): si anda, es un aviso, no una falla. Lo que paga IA, solo si fue
   un 502 del proxy de Render.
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
5. **Si la prueba no pudo correr** (la cuenta no entra, no es automática, no llega a la web): un solo mail a Ivan con
   qué falta. Nunca reintentes la clave: al quinto error la cuenta se bloquea 15 minutos.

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

- Primero las críticas «alta» del área; después las de `proximas`. La cobertura de 7 días del panel dice qué faltó.
- **Martina, como usuaria** (agente `martina-usuaria`, biblioteca `biblioteca-martina`): 2 consignas del camino feliz
  del área, una en el celular, a ciegas.
- **Ramiro, como tester** (agente `ramiro-tester`, biblioteca `biblioteca-ramiro`): los casos borde y «cómo romperla» de
  cada función del mapa; los permisos por la API con las cuentas de la copia y cuentas creadas en su `/admin`.
- Los dos anotan cada función que probaron, ande o no:
  `python $K/salud.py anotar --clave <clave> --estado <anda|no_anda|no_se_pudo> --error "…" --entorno copia --origen exploratoria --quien <ramiro|martina> [--captura x.jpg]`
  (la cuenta de agente, `VIP_*`). Lo que encuentran va además al cuaderno, con su captura (de la copia, sí).
- Lo que conviene volver a mirar en producción va a `cuaderno/salud/manana.txt` (una clave por renglón): la rutina
  de la mañana, después del cierre, corre los pasos que lo cubren con `humo.py --repetir manana.txt --publicar` y lo
  vacía.
- **Cada caso que encontró algo se vuelve un paso** (o una comprobación de un paso) en `pasos.py`: así la prueba de
  la mañana crece con lo que se rompió.

## Mantener el mapa

- **Toda pantalla o ruta nueva lleva su entrada en el mismo PR**: `backend/tests/test_mapa_de_pruebas.py` se pone en
  rojo si falta (cada `page.tsx`, cada ruta de la API) o si el mapa nombra algo que ya no existe.
- Si cambia el camino feliz de un paso diario, se toca `pasos.py` (y su prueba en `backend/tests/test_prueba_de_humo.py`).
- Después de tocar el JSON: `python backend/scripts/mapa_de_pruebas.py --md` (el Markdown lo controla la misma prueba).
- **Las claves no se renombran nunca** (son la historia del panel). Si una función desaparece, su entrada se borra.
- Los campos de cada entrada están en el propio JSON; `humo` dice qué paso de la mañana la cubre y tiene que coincidir
  con `registro.py` (la prueba lo controla, y que ningún paso de producción toque algo `solo_copia`).

## Costos y tiempos

| | Tiempo | IA de la plataforma |
|---|---|---|
| Preparar | 1 a 2 min | — |
| Pantallas (41, y 7 en el celular) | unos 4 min | — |
| RRSS con planilla, por la pantalla | unos 2 min | unos US$ 0,07 |
| RRSS con mailing, por la API | 1,5 min | unos US$ 0,10 |
| Cenefa chica | 2 a 3 min | — |
| Convertidor | 1,5 min | unos US$ 0,01 |
| Buscar precios (2 cadenas) | hasta 2 min | unos US$ 0,02 |
| Listas y lo de fondo | 1 min | — |
| La IA del día | 1 min | US$ 0,02 a 0,15 |
| **Total** | **13 a 15 min** | **US$ 0,25 a 0,40 por día** |
