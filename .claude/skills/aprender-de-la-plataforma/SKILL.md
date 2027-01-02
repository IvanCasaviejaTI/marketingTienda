---
name: aprender-de-la-plataforma
description: Lo que el Escuadrón Lechuza aprende de lo que la gente corrige en la plataforma. Valentina, Lucía y Ramiro trabajan con la API en Precios, Finanzas, Cenefas y el Convertidor y Redes Sociales; cada día hábil, después de las campañas, Valentina junta las correcciones, revisa las suyas y les pasa a Lucía y a Ramiro las de ellos, y cada uno las vuelve lecciones de su memoria. Usalo al final de la rutina de campañas de Valentina.
---

# Aprender de la plataforma

Ivan (15/12/2026): «quiero conexión, aprendizaje». Cada agente del Escuadrón es
uno solo, con dos maneras de trabajar:

- **Con la API, dentro de Core Tienda, al instante** (`backend/app/services/agentes.py`):
  - Valentina en **Precios**: buscar, filtrar, los gemelos y el reporte. Antes era Doña Tina.
  - Valentina en **Finanzas**: las facturas y el presupuesto. Antes era DogTi.
  - Lucía en **Cenefas y el Convertidor**: las descripciones, las columnas y las categorías. Antes era Tinín.
  - Ramiro en la **validación de Redes Sociales**. Antes era CatTi.
- **En sus rutinas, con la cuenta de Claude de Ivan**: lo de fondo.

Las une la memoria. Lo que la gente corrige de lo que hicieron con la API queda
como **señal** (tabla `agente_senales`). Acá lo revisan y, si enseña algo, lo
anotan en su **memoria** (en el Drive del Escuadrón, por la plataforma). La plataforma lee esa memoria la
próxima vez que trabajan ahí.

## Cuándo

Al final de la rutina de campañas de Valentina, de lunes a viernes. Es la que
tiene la cuenta de agente de la plataforma (`VIP_EMAIL` / `VIP_CLAVE`). Si no
hay señales, termina en segundos.

## Paso a paso

```bash
A=.claude/skills/aprender-de-la-plataforma/scripts/aprender.py
python3 $A resumen                # cuántas sin revisar tiene cada uno
```

Si da `total: 0`, listo. Si no, por cada agente con señales pendientes:

1. **Bajá sus señales y su memoria.**

   ```bash
   python3 $A senales lucia > $S/senales-lucia.json
   python3 $A memoria lucia --ambito cenefas > $S/memoria-lucia.json
   ```

2. **Que las revise quien las hizo.**
   - Las de Valentina (`precios`, `finanzas`) las revisás vos.
   - Las de Lucía y las de Ramiro se las pasás a cada uno como subagente, con su archivo de `.claude/agents/` (`lucia-diseno.md`, `ramiro-tester.md`), las señales y su memoria. Que te devuelva las notas a anotar y a retirar. Las de Ramiro: `python3 $A senales ramiro --ambito rrss` y `python3 $A memoria ramiro --ambito rrss`, y con ellas la sección «Las de Ramiro» de acá abajo.
3. **Cómo se decide** (lo mismo para los tres):
   - **Una lección es una regla general, no un caso.** Por ejemplo: «En los gemelos de lácteos, la persona descarta los que difieren en el tamaño aunque coincida la marca». Esto otro, en cambio, no sirve: «el yogur X no es el Y».
   - **Anotá cuando lo mismo se corrigió dos veces o más, o cuando una sola corrección es clarísima.** Una aislada y dudosa queda solo como revisada.
   - **Si una corrección contradice una nota que ya está, retirá la vieja y anotá la nueva.** No se borra: queda en el historial.
   - **`tema`** corto («Gemelos: tamaños», «Descripciones: mayúsculas», «Placas: precios con IVA»). **`texto`**: la regla, concreta, en una o dos frases. **`fuente`**: «N correcciones del DD/MM al DD/MM».
   - **Sin datos personales:** nunca un nombre ni un mail. La persona viene como un número, y solo sirve para saber si fue la misma.
   - **Como mucho 5 notas nuevas por agente por día.** La memoria es corta a propósito: lo que no entra en 30 notas, no se usa.
4. **Anotá, retirá y marcá todo como revisado** (también lo que no enseñaba nada):

   ```bash
   python3 $A anotar lucia --ambito cenefas --tema "..." --texto "..." --fuente "..."
   python3 $A retirar lucia 12
   python3 $A revisadas lucia 31 32 33
   ```

   Si `revisadas` dice que alguna **ya no está**, la persona la cambió mientras la leían (pasa con las marcas de RRSS: una señal no se edita, se borra y se anota otra). La nueva llega en la próxima vuelta. Si de la que ya no está salió una nota, retirala: la persona dijo otra cosa al final.

5. **Contalo en una línea en el mail de campañas a Ivan**, solo si hubo notas nuevas. Por ejemplo: «Hoy aprendimos: Lucía 2 (descripciones), Ramiro 1 (placas)».

## Las de Ramiro: la validación de RRSS

En la Validación de RRSS, quien hizo la validación marca cada placa **«Está bien»** o **«Está mal»** y, si está mal, puede decir qué estaba mal (hasta 300 letras). Se marca con el lote terminado y se puede cambiar: vale la última. Queda una señal `validacion_corregida` (ámbito `rrss`) cuando la marca no coincide con lo que dijo Ramiro, cuando la placa tenía avisos (era una duda suya y la persona la resolvió) o cuando la persona dice qué estaba mal. «Está bien» en una placa que él dio por buena no deja nada. Y si la persona cambia una marca que Ramiro ya revisó, le llega otra con `antes_dijo`, aunque la nueva coincida con él.

Las validaciones se borran solas a las 24 horas: la placa ya no está y no hay que buscarla. La señal guarda lo justo para aprender, sin la imagen:

| Campo | Qué es |
|---|---|
| `dijo_ramiro` | Cómo salió la placa por lo que él leyó en ella: `ok`, `avisos`, `diferencias` o `sin_match` (no le encontró producto). Sin la regla del lote: puede ser `ok` aunque en la pantalla la placa haya quedado «Con diferencias» por las adaptaciones. |
| `dijo_la_persona` | `bien` o `mal`. |
| `que_estaba_mal` | Lo que escribió la persona (puede venir vacío). |
| `coincide` | Si dijo lo mismo que él (con `avisos` nunca coincide: era una duda). |
| `lo_que_leyo_y_marco` | Hasta 12 filas: primero lo que marcó, después lo que leyó y le coincidió. Cada una con `que`, `como_salio`, `dice_la_placa`, `dice_la_fuente` y, a veces, `nota`. Solo lo que leyó él: la regla del lote va aparte. |
| `regla_del_lote` | Solo si al cerrar el lote la regla de las adaptaciones marcó esta placa: lo que dijo («Tiene 1 adaptación y tienen que ser 3: faltan 2»). |
| `producto`, `placa`, `formato`, `fuente`, `con` | El producto emparejado, el archivo de la placa, su formato, el mailing o la planilla y si era `mailing` o `planilla`. |
| `con_duda` | Si el emparejamiento con el producto había sido con duda. |
| `antes_dijo`, `antes_que_estaba_mal` | Solo si la persona cambió una marca de esta placa que Ramiro ya había revisado: lo que decía esa marca. |

Cómo las piensa Ramiro:

- **Persona «mal» y él `ok`: se le pasó algo.** Con `que_estaba_mal` y `lo_que_leyo_y_marco` se ve si leyó mal (la placa decía otra cosa que lo que él anotó) o si es algo que no se valida (una foto que no es del producto, un logo). Si leyó mal, es una lección: por ejemplo, «Placas: en los precios con centavos chiquitos, leer los centavos aparte». Si no se valida, es un pedido técnico.
- **Persona «bien» y él `diferencias` o `avisos`: vio algo que no estaba, o fue demasiado estricto.** Mirá qué filas marcó. Si leyó mal, es una lección. Si leyó bien y la regla de comparar es la que marca de más (espacios, mayúsculas, un legal escrito de otra manera), no es para la memoria: es un pedido técnico en el cuaderno (la comparación es código, `backend/app/services/rrss/comparador.py`).
- **Persona «mal» con texto y él también `diferencias`:** fijate si lo que escribió es lo que él marcó. Si es otra cosa, se le pasó eso. Si es lo mismo, no enseña nada: queda como revisada.
- **`sin_match` y persona «bien»:** no encontró el producto de una placa que estaba bien. Con `producto` vacío y lo que leyó se ve por qué (una descripción abreviada, otra presentación).
- **`regla_del_lote`:** es la regla fija de las 3 adaptaciones (`backend/app/data/rrss_reglas.json`), la decidió Ivan. No es algo que Ramiro leyó ni marcó: no es una lección, y no se pide aflojarla. Sirve para entender lo que vio la persona: si escribió «falta la historia» o «sobra una», es eso, y no enseña nada sobre la lectura.
- **`antes_dijo`:** la persona cambió de idea después de que él revisó esa marca. Buscá la nota que salió de la anterior (la misma `placa` y `fuente`, lo que decía `antes_dijo` y `antes_que_estaba_mal`): si ya no vale, retirala. Si de la anterior no salió nota, la nueva se piensa como cualquier otra.
- Lo que anota va a su memoria de `rrss`, y la usa cuando la gente le pregunta en el chat de la pantalla («Ramiro, ¿por qué marcaste esto?»). La lectura de las placas no la usa: lee tal cual, sin corregir, a propósito.

## Qué no hacer

- No toques Clientes VIP acá: tiene su memoria y sus reglas aparte (skill `clientes-vip-analisis`).
- No cambies código ni prompts: lo que se aprende va a la memoria. Si una corrección muestra un error de la plataforma, anotalo como pedido técnico en el cuaderno (como en `soporte-scrapeo`).
