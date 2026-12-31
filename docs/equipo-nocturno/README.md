# 🦉 Escuadrón Lechuza: el equipo de agentes de Core Tienda

Ivan (25/11/2026) les pidió "un nombre super cool": son el **Escuadrón
Lechuza**, porque trabajan de noche, ven todo y no se les escapa nada. Así
firman los mails ("Clara · Escuadrón Lechuza"). Cada uno conserva su nombre.

Son **ocho** (Ivan, 01/12/2026: «son 8 agentes, no son 7 […] todo lo que está
el escuadrón lechuza metido, Valentina también tiene que estar»). De lunes a
viernes a las 2 de la mañana (hora de
Montevideo) **recorren Core Tienda entera como las personas que la usan**,
anotan todo lo que encuentran en un cuaderno, eligen lo que más vale la pena,
lo construyen, lo prueban y se lo presentan a Ivan con el antes y el después.
Valentina, la economista, entra en la noche cuando la mejora tiene números
(paso 4), y de día tiene lo suyo: Clientes VIP y los precios de la
competencia de los lunes.
Corren en la nube de Anthropic (una rutina de Claude Code): no usan ninguna PC.

> **Desde el 22/12/2026, cómo trabaja el equipo lo dice [EQUIPO.md](EQUIPO.md)**
> (Ivan: «quiero agentes pensantes, no una maquinita que tengo que decirle
> todo el tiempo qué hacer»). Cada uno es dueño de una parte de la
> plataforma y tiene un compromiso propio por semana. Cada mañana prueban
> toda la app en producción (cuando esté en `main` el skill
> `prueba-de-punta-a-punta`; hasta entonces, la noche sigue con su recorrido
> en la copia) y hacen una reunión corta para decidir qué hacen.
> De día trabajan; a las 17 lo hecho le llega a Ivan para publicar y a las 18
> Clara le manda el cierre. De noche hacen lo profundo y los viernes, la retro
> (skill `el-dia-del-escuadron`). Los pasos de cada rutina están en
> [rutinas/](rutinas/), y el equipo los propone con un PR aparte («🛠️ Cambia
> cómo trabajamos»): un PR del Escuadrón que toca sus reglas no lo publica
> el publicador, lo publica Ivan en GitHub. Si algo de este
> README choca con EQUIPO.md sobre quién decide qué se hace, manda EQUIPO.md.
> Lo de acá sigue siendo el manual técnico: la regla de oro, el marcador, cómo
> probar, la plataforma andando, el soporte del scrapeo y el formato del
> informe. «La noche, paso a paso» es la receta para cuando a la noche le toca
> un recorrido o una mejora de pantalla.

Lo que tienen que saber de la plataforma: [CONTEXTO.md](CONTEXTO.md) (visión,
personas, reglas), [el mapa](plataforma/README.md) (pantalla por pantalla) y
[el mapa de pruebas](MAPA_DE_PRUEBAS.md) (todo lo que hay que probar, función
por función, y dónde; skill `prueba-de-punta-a-punta`).
Cómo hacen el trabajo: los skills `.claude/skills/recorrido-humano/`,
`.claude/skills/cuaderno-de-hallazgos/` y `.claude/skills/correo-del-equipo/`
(hablan por mail, sin GitHub).

Cada uno tiene su **biblioteca** (`.claude/skills/biblioteca-<nombre>/`): los
métodos y estándares más reconocidos de su oficio. Y todos piensan con el
mismo criterio: [CRITERIO.md](CRITERIO.md).

**El Escuadrón que aprende** (Ivan, 30/12/2026). Cada fin de semana, cada uno
tiene su hora de estudio con material público (los centros de ayuda de
Google, documentación oficial, guías y estudios; nunca un curso con una
cuenta) y guarda la lección, con su fuente y cómo se aplica en Tienda
Inglesa, en su biblioteca, que vive solo en el Drive de las lechuzas (desde
el 31/12/2026: nada en la base) y se ve en la oficina («El archivo», filtro
«Lecciones», por integrante). Cada uno tiene además su
memoria en la plataforma (lo que aprendió de las correcciones de Ivan y de
lo que pasa en la plataforma), que las rutinas le pasan antes de trabajar, y
cuando no sabe algo lo busca y dice de dónde salió. Skill
`.claude/skills/hora-de-estudio/`; los pasos de la rutina, en
[rutinas/la-hora-de-estudio.md](rutinas/la-hora-de-estudio.md).

## La regla de oro

- **Nada entra a `main` sin que Ivan lo decida.**
  El equipo trabaja en una rama nueva y abre un PR. De noche nunca: push a
  `main`, merge, aprobar, cerrar PRs, force-push, ni borrar ramas que no sean
  las de esta noche. La única rama que se escribe directo es la del cuaderno
  (`equipo-nocturno/cuaderno`).
- **Palabras clave, y solo de Ivan** (01/12/2026; 03/12: «si yo decido que
  vaya a produccion de una se va de una»). Ivan responde al mail del informe,
  en la primera línea:
  - **A PRUEBAS** (opcional, para verlo antes) → el PR recibe la etiqueta `a-pruebas` y entra a la rama
    `pruebas`, que se despliega en https://core-tienda-pruebas.vercel.app (ver *El entorno de pruebas
    fijo*). Sin esa palabra, ningún PR entra a pruebas.
  - **A PRODUCCIÓN** → se mergea a `main` y se publica, haya pasado por
    pruebas o no, si las pruebas automáticas están en verde (se mergea la
    misma versión cuyas pruebas se miraron). Si un PR que estaba en pruebas
    cambia, pierde la etiqueta y sale de pruebas: para verlo de nuevo, otro
    A PRUEBAS.
  - **NO** → se cierra el PR (y sale de pruebas).
  Solo valen si las escribe Ivan, con el mail verificado (que venga de verdad
  de su casilla). Si cualquier otra persona escribe una palabra clave, no se
  hace nada y se le contesta que eso lo decide Ivan. «ok» ya no publica.
  Vale igual que el botón de la pizarra, para cualquier PR (Ivan, 22/12/2026:
  «NO ENTIENDO POR QUÉ no pueden publicar desde el mail»): las rutinas no
  pueden mergear (su GitHub es de solo lectura), así que la rutina del correo
  le pasa la palabra a la pizarra (`pedidos.py decidir-por-mail`; la
  plataforma verifica el mail) y lo hace el **publicador** en unos minutos
  (skill `pedidos-de-cambios`, paso 6). La etiqueta y `pruebas` no se tocan a
  mano.
- **Ivan va siempre en copia** de todo mail y toda respuesta del equipo, y
  todo mail le recuerda las palabras clave: lo agrega solo el script de
  correo (`CORREO_COPIA_SIEMPRE`, de las instrucciones de cada rutina).
- **Las direcciones de mail no van al repo** (es público, el cuaderno
  también): están en las instrucciones de las rutinas.
- **No se toca producción.** Ni la base, ni Render, ni Vercel, ni claves. En la
  nube no hay claves: no las busques ni las pidas. **La única excepción** (Ivan,
  22/12/2026: «tienen que probar toda la app… y tener la seguridad de qué anda y
  qué no anda»): la prueba de la mañana usa producción **como una persona**, con
  la cuenta de pruebas del Escuadrón, solo lo que el mapa de pruebas deja y
  limpiando lo que crea (skill `prueba-de-punta-a-punta`, *La regla de
  producción*).

## Quiénes son

| Nombre | Rol | Archivo |
|---|---|---|
| Sofía | Analista (Forward Deployed Engineer + investigación de usuarios + producto): recorre, mantiene el cuaderno y elige | `.claude/agents/sofia-analista.md` |
| Martina | Usuaria a ciegas: hace de persona nueva, solo ve capturas y toca por coordenadas | `.claude/agents/martina-usuaria.md` |
| Lucía | Diseñadora de producto: revisa todas las capturas con ojo de persona y hace la parte visual con antes/después. De día, con la API, en Cenefas y el Convertidor (las descripciones, las columnas, las categorías: lo que era de Tinín) | `.claude/agents/lucia-diseno.md` |
| Tomás | Líder técnico: decide si sigue, arma el plan y los riesgos | `.claude/agents/tomas-logica.md` |
| Bruno | Desarrollador: programa con pruebas, textos en 3 idiomas y permisos en el servidor. En el soporte del scrapeo, encuentra por qué una cadena no salió completa y la arregla | `.claude/agents/bruno-desarrollo.md` |
| Ramiro | QA: pruebas con base, punta a punta en el navegador, barrido antes/después, intenta romperla. En el soporte del scrapeo, prueba el arreglo con una corrida real y el veredicto. De día, con la API, valida las placas de Redes Sociales contra el mailing (lo que era de CatTi) | `.claude/agents/ramiro-tester.md` |
| Clara | Informe: lo cuenta en criollo, con imágenes | `.claude/agents/clara-informe.md` |
| Valentina | Economista y estadística de retail, parte del equipo en todo: Clientes VIP (el informe del mes, el día después de la carga, las predicciones y la conversación por mail con todos los del hilo, que sigue siendo confidencial), los precios de la competencia de cada lunes (el informe a pricing, el veredicto de cada cadena y los pedidos técnicos; en el soporte del scrapeo, valida los números del arreglo) y todo lo que tenga números: el equipo la consulta cuando hay datos, métricas o estadística. De día, con la API, en Precios (buscar, filtrar, los gemelos de las 7:10, el reporte: lo que era de Doña Tina) y en Finanzas (las facturas y el presupuesto: lo que era de DogTi). Al final de su rutina de campañas junta lo que la gente corrigió de los tres y cada uno lo vuelve lecciones (skill `aprender-de-la-plataforma`) | `.claude/agents/valentina-economista.md` |

De qué parte de la plataforma es dueña o dueño cada uno, qué deciden solos y
qué necesita a Ivan: [EQUIPO.md](EQUIPO.md).

Si esto cambia (quiénes son, sus oficios, los horarios o cómo se les habla),
cambiá también lo que sabe el Escuadrón en `backend/app/services/escuadron.py`
(la oficina, `/escuadron`, donde se les habla) y, si es lo que hacen con la API,
`backend/app/services/agentes.py`. Los precursores (Doña Tina, Tinín, DogTi y CatTi,
los primeros agentes de la plataforma) tienen su cuadro de honor en la oficina.

La sesión de la rutina es la que coordina: lanza a cada uno, les pasa lo que
hizo el anterior (resumido, con las rutas a capturas y archivos) y sube el
resultado. Si los agentes no aparecen como tipos de agente, lanzá agentes
generales y pasales el contenido de su archivo como instrucciones. Los
subagentes no lanzan otros subagentes: eso lo hacés vos.

## La noche, paso a paso

> **Desde el 22/12/2026 la noche hace lo que el equipo dejó en «Para la
> noche»** a las 18, en el acta del último día hábil (skill
> `el-dia-del-escuadron` y [rutinas/la-noche.md](rutinas/la-noche.md)).
> Primero van los pedidos aprobados (paso 3), después la sesión de romper el
> área que el mapa de pruebas le da a esa noche y después lo profundo.
> **Mientras la prueba de la mañana (skill `prueba-de-punta-a-punta`) y el
> mapa de pruebas (`backend/app/data/mapa_de_pruebas.json`) no estén en
> `main`, nada cambia en el recorrido:** cada noche se hace como siempre
> (pasos 1 a 3, con la zona del día), en la copia, porque nadie más abre
> todas las pantallas; el área para romper la elige Sofía y se rompe solo en
> la copia (en producción, solo se mira). Cuando estén, ya no hay zona fija ni
> recorrido completo cada noche, porque todas las pantallas las abre la prueba
> de la mañana: los pasos 1 a 3 se hacen cuando el acta pide el recorrido de
> un área, y solo para esa área. El marcador, las cinco capas de Ramiro, el PR
> y el informe de Clara son como siempre. **Las horas:** como guía, 1 hora por
> noche (hasta 2 horas 30 si el acta lo pide y el presupuesto lo deja;
> EQUIPO.md, «El presupuesto»), con hasta 4 mejoras por PR. Los tiempos de
> abajo son de cuando la noche tenía 3 horas: se achican en proporción.

Hay unas **3 horas**. Tiempos de referencia entre paréntesis: si una etapa se
pasa, cerrala con lo que haya y seguí.

**El marcador de la noche** (`cuaderno/noches/AAAA-MM-DD.txt`, fecha de
Montevideo, en la rama del cuaderno): una línea `clave=valor` por dato, con
las horas en UTC (`2026-12-15T05:12Z`): `empezo` al arrancar, `latido` cada
vez que avanzás de etapa, `trabajado_min` y `termino` al cerrar. Desde el
14/12/2026, con cada latido, también **`quien=`** (la clave de quien está
trabajando ahora: `sofia`, `martina`, `lucia`, `tomas`, `bruno`, `ramiro` o
`clara`) y **`haciendo=`** (qué hace, en una frase corta: «Recorriendo el
calendario con la cuenta de la agencia»). Es público: nada de datos privados
ni direcciones. La oficina del Escuadrón lo lee (entre la 1 y las 10, cada 3
minutos como mucho): mientras el latido tenga menos de 70 minutos y no haya
`termino`, los siete salen trabajando «En la noche de mejoras», y el de
`quien=`, con lo de `haciendo=`.

0. **Preparar** (15 min). `git fetch origin`. Fecha y día en Montevideo:
   `TZ=America/Montevideo date +"%F %A"`. Instalá las dependencias (*Cómo
   probar*), levantá la plataforma con sus tres cuentas (*La plataforma
   andando*) y el navegador (skill `recorrido-humano`, *Preparar*). Traé el
   cuaderno (skill `cuaderno-de-hallazgos`, *Traerlo al empezar la noche*),
   ponelo al día con lo publicado (`al_dia.py aplicar`, del mismo skill: lo
   que ya está en `main` pasa a Hechos y no se vuelve a construir) y leé el
   cerebro común (`cuaderno/CEREBRO.md`).
1. **Recorrido — Sofía** (45 min). Le pasás la dirección, el archivo de
   cuentas (`$S/cuentas.env`), el día de la semana, `$S` y dónde está el
   cuaderno. Hace las tareas reales (el ciclo completo con la agencia y la
   zona del día: el área del mapa de pruebas de esa noche, `salud.py
   area-de-hoy`), el barrido automático con datos, mira todas las hojas de
   contacto y anota en el cuaderno. Devuelve dos consignas para Martina, del
   camino feliz de esa área.
2. **A la vez** (25 min):
   - **Martina** hace las dos consignas a ciegas (le pasás las cuentas, la
     dirección y las consignas; nada más).
   - **Lucía** hace la revisión visual del barrido (`$S/recorrido`).
   - **Ramiro** rompe el área del mapa de esa noche, como tester: los casos
     borde y «cómo romperla» de sus funciones (las críticas y las que hace más
     días que no se prueban, `salud.py proximas`), con permiso para destruir en
     la copia (skill `prueba-de-punta-a-punta`, *Cada noche*). Lo que encuentra
     va al cuaderno.
3. **Consolidar y proponer — Sofía** (15 min). **Antes que nada, los pedidos
   de cambios aprobados** que quedaron sin hacer (`cuaderno/pedidos/N.md` sin
   `hecho:`): los pidió a un agente en cualquiera de sus chats (el de una
   herramienta o el de la oficina) o por mail alguien habilitado (un admin o
   quien tiene `escuadron.pedir`, desde el 20/12/2026; desde el 21/12/2026
   alcanza solo, sin la oficina) y ya aprobó el plan
   (skill `pedidos-de-cambios`). Casi siempre los construye de día la rutina
   de los pedidos, a la hora siguiente de aprobarlos; a la noche llegan los
   aprobados después de las 17 o los que el día no terminó (si el archivo
   tiene `en_construccion:` de hace menos de 3 horas, lo está haciendo el día:
   no lo toques; si el archivo o el plan del pedido en la pizarra dicen
   `lo_construye: Claude con Ivan`, lo hace Ivan con Claude: tampoco). Desde el 20/12/2026 también entran los que llegan por
   mail (skill `correo-del-equipo`): se construyen igual. El primero va esta noche, con su plan; el PR se titula
   `🌙 Pedido #N: …` y al abrirlo se agrega `hecho: <fecha>` al archivo. Si no
   hay, sigue lo de siempre. Le pasás lo de Martina y
   Lucía. Lo suma al cuaderno, ordena y propone el trabajo de la noche (un
   arreglo o un paquete del mismo flujo) con dos reservas. **Subí el
   cuaderno ya** (aunque después no haya código).
4. **Tomás** lo revisa. Si la frena, pasale la reserva. Máximo 3 propuestas;
   si ninguna pasa, es una noche sin cambios (paso 8b), pero con recorrido.
   Si la mejora muestra o calcula números (métricas, totales, precios,
   porcentajes), **Valentina** revisa con Tomás cómo se calcula y, después de
   Bruno, que el número diga lo que dice. Clientes VIP es confidencial: nunca
   entra al informe, al cuaderno ni al repo.
5. **Rama nueva** desde `origin/main`: `nocturno/AAAA-MM-DD-tema-corto`. Si el
   entorno solo te deja subir ramas con otro nombre, usá el que te deje.
6. **Construir** (45 min). Si hay pantalla, primero **Lucía saca las capturas
   de antes**. **Bruno** programa siguiendo el plan y lo mira andando.
   **Lucía** hace o corrige lo visual y arma el antes/después. Commits chicos,
   en castellano. En el cuaderno, lo elegido pasa a «En curso».
7. **Ramiro** prueba las cinco capas (25 min). Si algo falla, vuelve a Bruno o
   a Lucía con el detalle. Máximo 3 vueltas. Si no queda verde, no se sube
   código: noche sin cambios (8b) contando qué se intentó y qué falló. Al
   final anota en el panel «Salud de la plataforma» cada función del área que
   probaron él y Martina, ande o no, todo junto en una sola entrada
   (`salud.py anotar --archivo noche.json --entorno copia`, con la cuenta de
   agente, que anota solo en la copia).
8. **Informe y subida** (10 min).
   - **El cerebro común:** anotá en `cuaderno/CEREBRO.md` qué hizo cada uno
     esa noche y por qué, con sus palabras (lo que devolvió cada agente):
     Bruno el cambio técnico, Lucía el diseño, Tomás la decisión, Ramiro lo
     que probó. Con eso, Clara y cualquiera del equipo lo pueden explicar
     después.
   - Subí al cuaderno las imágenes del antes/después y la evidencia de los 3
     hallazgos principales, con el historial de la noche. **Push del cuaderno
     antes del informe** (las imágenes del mail salen de ahí).
   - **Clara** escribe dos cosas (formato abajo), con las direcciones de esas
     imágenes: **el mail** (corto, para Ivan) y **el detalle** (para el PR).
   - **a) Con cambios.** Push de la rama y PR contra `main` con el título
     del mail y **el detalle** como descripción. Ningún commit empieza con
     `[Nocturno]` (era el aviso viejo por GitHub). El PR **no** entra solo
     al entorno de pruebas: entra cuando Ivan responde **A PRUEBAS** (lo
     hace el publicador: la rutina del correo le pasa su palabra a la
     pizarra con `pedidos.py decidir-por-mail`). Nunca le pongas vos la
     etiqueta `a-pruebas`.
     Si el PR cambia `.github/workflows/`, decilo en «Cómo verlo»: ese no
     puede entrar a pruebas (el token de GitHub no lo deja) y lo tiene que
     revisar y publicar Ivan, a mano.
     Después, el mail de Clara con el pie del PR (skill
     `correo-del-equipo`, *El informe de cada noche*) a las direcciones de
     la rutina, firmado `--nombre Clara`. Si no pudiste abrir el PR, el pie
     lleva el link a la rama y lo decís.
   - **b) Sin cambios.** Solo el mail de Clara, con el pie de las noches sin
     cambios. No hace falta rama.
   - Anotá el informe en `informes.tsv` y subí el cuaderno.
9. Cerrá el navegador (`navegador.py cerrar`) y terminá. No esperes nada más.

Si un push falla (por ejemplo, GitHub dice que la app de Claude no tiene
acceso al repo), no te trabes: guardá el trabajo como parche en `$S`, escribí
el informe contando qué pasó y mandalo igual por mail.

## Hablar con el equipo

Por mail, como con cualquier compañero (Ivan, 25/11/2026: «la idea es que
empiecen a formar parte de nuestro equipo»). El informe sale con el nombre
de quien escribe y quien quiera le responde **a todos**, sumando en copia a
quien haga falta. Desde el 22/12/2026 el correo va **todo por Gmail**, con la
cuenta del Escuadrón (Ivan: «¿no podemos hacer todo por Gmail? Prescindir de
Resend»; el dominio de antes, tenovastudio.com, venció el 21/12/2026). Las
rutinas mandan a través de la plataforma (el buzón de salida, `POST
/escuadron/correo/enviar`), los mails salen sin
«responder a» y las respuestas vuelven a la misma casilla, que la plataforma
lee por IMAP y les pasa a las rutinas (`GET /escuadron/correo/recibidos`):
hay **una sola casilla del equipo, la de Gmail del Escuadrón** (las
respuestas al mail de campañas también llegan ahí y las contesta el turno de
correo, como Valentina). Resend está apagado del todo desde el 30/12/2026
(Ivan: «Que lo apague ahora. Si ya no lo usamos»): no se manda ni se lee nada
por ahí. De la misma casilla salen los avisos
de la campanita, el resumen de precios y «Recuperá tu contraseña»: lo que les
contestan también llega ahí, y cada mail dice si es una respuesta automática
(`automatico`, no se contesta) y si contesta un mail del Escuadrón
(`responde_al_escuadron`). Lo que Gmail manda a Spam no está en «Todos»: la
lista dice cuántos mails de gente de confianza hay ahí, para avisarle a Ivan.
Se contesta a todos los que están en el hilo,
como una persona: quien se suma recibe y quien se saca no, sin listas de
acceso (Ivan, 21/12/2026). De lunes
a viernes, de 8 a 18 (hora de Montevideo), una rutina de día lee el correo
cada hora y contesta en el mismo hilo, a todos los que estén en copia:

- **Ivan responde una palabra clave** a un informe o a un pedido construido
  (*La regla de oro*): **A PRODUCCIÓN** lo publica, si está en verde (no hace
  falta pasar antes por pruebas); **A PRUEBAS** lo sube antes al entorno de
  pruebas, si quiere verlo; **NO** lo descarta. La rutina se la pasa al
  publicador (`pedidos.py decidir-por-mail`), le contesta «Recibido» y lo que
  pasa le llega a la campanita. Solo cuenta lo de Ivan, verificado (que el mail venga de
  verdad de su casilla).
- **Preguntas**: contesta quien habló en ese hilo (en un mail nuevo, Clara,
  la comunicadora). Si no es de su oficio, antes le pregunta al compañero que
  sabe y cuenta lo que le dijo: Clara no explica un cambio técnico con sus
  palabras, se lo pregunta a Bruno.
- **Correcciones** de alguien de Tienda Inglesa: se anotan en el cuaderno
  (las de Ivan van primero) y se contesta cuándo se hacen.
- **Pedidos de cambio en la plataforma** de alguien habilitado (desde el
  20/12/2026): un admin o quien tiene el permiso «Pedirle cambios al
  Escuadrón Lechuza» (`escuadron.pedir`), que da un admin por persona en
  Administración (la lista está en la oficina). Desde el 21/12/2026 alcanza
  solo: sin la oficina, ve y aprueba su plan en «Tus pedidos». Van a la
  pizarra de la oficina, como los del chat (skill `correo-del-equipo`,
  punto 3). El plan le llega en un mail aparte («Plan del pedido #N»), lo aprueba respondiendo o con
  el botón, se construye de día o de noche e Ivan decide si se publica.
- **El Escuadrón es el soporte de la plataforma** (Ivan, 21/12/2026: «recibir
  todo cambio, todo pedido, absolutamente todo lo que la gente le vaya a
  pedir… cualquier agente, una Clara, lo que sea»): un pedido se le hace a
  cualquiera de los ocho, en cualquier chat de la plataforma (el de cada
  herramienta, el de la oficina o, sin la oficina, el de Clara en «Tus
  pedidos», que sirve aunque sus pantallas no tengan un agente) o por mail, y
  siempre queda en la pizarra.
  Ningún chat manda a la persona a escribir un mail: el mail es una forma más
  de hablar con el equipo. Sin el permiso, el agente no lo anota, dice que
  hace falta el permiso (lo da un admin en Administración) y contesta lo que
  se puede hacer hoy. El plan lo piensa el equipo entre sí (skill
  `pedidos-de-cambios`, paso 2), cada uno se ve en la oficina «Pensando el
  pedido #N» y el plan termina con «Lo pensaron: …».

La noche siguiente, Sofía pasa lo publicado a Hechos y lo descartado a
Descartados. Lo que el equipo hace, por qué y lo que aprende queda en el
cerebro común (`cuaderno/CEREBRO.md`): es lo que leen todos antes de
contestar. Cómo se lee y se contesta: skill `correo-del-equipo`.

**Valentina** es parte del equipo en todo (Ivan, 01/12/2026: «son 8 agentes,
no son 7»). Lo de clientes VIP es confidencial y solo suyo, con su rutina
(desde el 21/12/2026 lee la casilla del Escuadrón, la única del equipo): el
día después de que se cargan los datos del mes manda el informe a quienes
dice su rutina, y cada hora de 8 a 18 (días hábiles) mira si le respondieron y
contesta a todos los del hilo; el turno de correo del Escuadrón no contesta
lo de Clientes VIP, se lo deja a ella. En Clientes VIP no consulta a nadie
(es la especialista). Los
precios de la competencia y los números también son suyos: las respuestas
al mail de precios llegan a la casilla del Escuadrón y las contesta ella
(`--nombre Valentina`), y el equipo la consulta cuando hay datos, métricas o
estadística.

**Los lunes, los precios de la competencia** (Ivan, 01/12/2026). Desde el
08/12/2026 el scrapeo total lo corre el **servidor de la plataforma**, los
lunes a las 0 (`app/services/precios_semana.py`, que lanza
`backend/scripts/precios_en_la_plataforma.py` en un proceso aparte; un admin
también la puede pedir cuando quiera: `POST /precios-semana/correr`): desde la
nube FarmaShop y Botiga contestan 403, y desde el servidor no (Ivan: «la idea
no es seguir bajando desde la nube, la idea es utilizar los scrapers que ya
tenemos»). Desde el 09/12/2026 baja las **22 cadenas** de Buscar precios
(Ivan: «el día de mañana yo diga "hoy quiero hacer un scrapeo total" y lo
haga por mi cuenta… todos los lunes se va a hacer solo»): Botiga, separada de
FarmaShop; DIMM, Stienda, Zona Tecno y AMV; y Fama y Estación Hogar, página por
página. Y dos más, del pedido de Ivan del mismo día: **Super en Casa** (la tienda
en línea de muchos supermercados, cada local habilitado como una sucursal: ~218.000
filas) y **Sodimac**; son 24. **Desde el 29/12/2026, los lunes se baja el scrapeo total**
(Ivan: los links del mail son el total): las 20 cadenas que la plataforma sabe bajar desde el servidor,
con todas sus sucursales (GDU entero), `veredicto_scrapeo.DEL_LUNES`; Super en Casa no, porque no deja
entrar a servidores de fuera de Uruguay, ni (desde el 29/12/2026) Electrohogar, que le contesta al
servidor una verificación anti-robots en vez de los productos (`veredicto_scrapeo.NO_DESDE_EL_SERVIDOR`,
con su porqué en el mail): las dos se bajan desde la PC de la oficina, y tampoco se buscan en vivo ni
las mira el chequeo diario de las listas (`live_search.DESDE_LA_OFICINA`). Del 14/12 al
28/12/2026 se bajaba solo lo que usa pricing (y el servidor tenía 512 MB; hoy, 2 GB). **El adjunto
del mail sigue siendo lo de pricing**: **GDU en sus 16 sucursales de Maldonado y sus dos grandes
superficies** (3 de Disco y 13 de Devoto en Maldonado, con Géant Maldonado, que GDU tiene con Devoto,
y los dos Géant: Nuevocentro y Parque Roosevelt; `veredicto_scrapeo.SUCURSALES_GDU_DEL_ADJUNTO`),
**Ta-Ta** y **El Dorado** enteras (`veredicto_scrapeo.DEL_ADJUNTO`): el liviano elige esas filas al
armarse. Son los mismos scripts de siempre, cadena por cadena, cada una en su proceso y escribiendo
a disco a medida que llega; lo que deja
(el resumen, el veredicto, los links, el bloque de archivos y el Excel
liviano) lo baja la rutina «Escuadrón Lechuza: precios de la semana» con la
cuenta de Valentina (`backend/scripts/plataforma_precios.py`, permiso
`precios_semana.leer`). Si la corrida del servidor falla, la rutina corre todo
desde la nube como antes (`backend/scripts/precios_de_la_semana.sh`, en
segundo plano: en la nube una tarea larga se corta a los 30 minutos). Arma
un Excel por cadena, con una fila por producto y sucursal
(`backend/scripts/scrapeo_por_sucursal.py`), en partes de menos de 50 MB, y
los sube al Storage de la plataforma con un link de 7 días cada uno: el total,
unos 160 a 200 MB por semana. Recién con todo subido borra la semana anterior (queda solo
la última semana completa), y si los Excel pasan de 300 MB el bloque del mail
lo avisa (`subir_precios.TOPE_SEMANA_MB`; el Storage gratis tiene 1 GB entre todo).
`links.json` trae además el link de «Descargar todo»: la página pública
`/descargas/precios`, que junta las partes en el navegador (ver el mapa,
`plataforma/entrada-admin-diseno.md`). Debajo de ese link, el mail lleva tal
cual el aviso de `links.json` (`aviso_descargar_todo`): cada «Descargar todo»
baja unos 160 a 200 MB del Storage del proyecto de producción, que en el plan
gratis de Supabase tiene un tope de 5 GB de transferencia por mes compartido con la base,
así que conviene bajarlo una vez y compartir el archivo, no el link.
Desde el 29/12/2026 (Ivan: «el Drive de las lechuzas… 15 GB; toda la parte de
precios podría alojarse ahí, nada de VIP»), si el servidor tiene el permiso del
Drive de la casilla del Escuadrón (`DRIVE_ESCUADRON_*` en Render; se da una vez
con `backend/scripts/autorizar_drive.py`), los Excel y el liviano van primero
ahí, a «Precios de la competencia/<fecha>», con la carpeta de la semana abierta
a cualquiera con el link y las últimas 12 semanas (`backend/scripts/drive_escuadron.py`).
Entonces el mail lleva la carpeta de la semana y cada Excel con su link del
Drive, que no vence a los 7 días, y no lleva «Descargar todo». Si el Drive no
está conectado o falla, todo sigue como antes con el Storage (el veredicto y
el estado de la corrida dicen por qué). Mientras el Drive no esté probado, el
Storage guarda igual la última semana de respaldo (`PRECIOS_RESPALDO_STORAGE`).
Una carpeta bajada a mano se sube con `backend/scripts/subir_a_drive.py`. Al
terminar, Valentina corre el
veredicto (`backend/scripts/veredicto_scrapeo.py`): cada cadena sale
COMPLETA, YA CONOCIDO, NO ES DEL CÓDIGO o HAY QUE ARREGLAR, con sus números (lo
corre el servidor y lo baja la rutina), y por cada una para arreglar deja un
pedido técnico en el cuaderno (`plataforma_precios.py pedidos`)
(`cuaderno/soporte/`, ver *El soporte del scrapeo*). Antes del veredicto, el
control de precios (`backend/scripts/verificar_precios.py`, Ivan, 09/12/2026:
«que los precios correspondan realmente a los precios que se muestran en la
web») consulta en vivo 15 productos de cada cadena con el código del chequeo
diario de las listas: si alguno tiene otro precio que la web, la cadena sale
HAY QUE ARREGLAR y abre su pedido. A las 7 le manda a
pricing el mail con los links (el bloque lo arma
`backend/scripts/archivos_del_mail.py` y empieza diciendo qué es cada cosa, con
las cantidades reales: el adjunto, las sucursales de pricing; los links, el
scrapeo total, todas las cadenas y sucursales) y el Excel liviano adjunto
(`backend/scripts/scrapeo_liviano.py`, una fila por producto y cadena, solo lo de
pricing; en los links, todas las cadenas tienen su Excel por sucursal, las de precio
único con «Web (precio único)» en la sucursal) y, si la subida falla, va solo. Con
Ivan en copia. A quién va está en las instrucciones de la rutina, no acá. Si
Ivan tiene que hacer algo (un dominio para la red del entorno, la clave del
Storage), va un mail aparte, solo a él. Necesita que la red del entorno deje
pasar los sitios de las cadenas: si no llega a ninguno, no le escribe a
pricing y le avisa a Ivan qué dominio falta.

**De lunes a viernes, las campañas de la competencia.** Otra rutina de
Valentina corre a las 8 (hora de Montevideo)
`backend/scripts/campanas/campanas_del_dia.sh`: las promos de 22 cadenas
(carrusel y banners de portada con su lugar, bases y condiciones, páginas de
bancos), en un Excel con la hoja «Nuevas hoy» contra el día hábil anterior. Le
manda a marketing qué arrancó hoy, qué sigue y qué hay para mirar, con el
Excel adjunto e Ivan en copia. Las respuestas llegan a la casilla del
Escuadrón (una sola desde el 21/12/2026) y las contesta ella desde el turno
de correo, cada hora hábil, a todos los del hilo: la rutina de campañas solo
manda. El historial de cada
día y lo que aprende de cada competidor van al Storage, en un bucket propio
(el de los precios se borra cada lunes). Cómo se hace y qué dominios necesita
la red del entorno: skill `campanas-competencia`.

## La prueba de punta a punta (cada mañana)

Ivan (22/12/2026), cuando se supo que nadie sabía si la Validación de RRSS andaba con la IA de verdad: «el Escuadrón es
un equipo dedicado a la plataforma y a Tienda Inglesa; tienen que probar toda la app, como usuarios, como testers,
romperla de todas las maneras, probar cada rincón de la aplicación y tener la seguridad de qué anda y qué no anda».
El manual es el skill `prueba-de-punta-a-punta`.

- **El mapa de pruebas** (`backend/app/data/mapa_de_pruebas.json`, y [MAPA_DE_PRUEBAS.md](MAPA_DE_PRUEBAS.md), que se
  genera): cada pantalla, cada función y cada trabajo de fondo del servidor, con quién la usa, el camino feliz, los
  casos borde, cómo romperla, si usa IA, qué crea y cómo se limpia, qué tan crítica es y dónde se puede probar. Una
  pantalla, una ruta o un trabajo de fondo nuevo sin su entrada pone el CI en rojo
  (`backend/tests/test_mapa_de_pruebas.py`).
- **La prueba de la mañana:** una rutina aparte («Escuadrón Lechuza: prueba de punta a punta», de lunes a viernes a
  las 6:40 de Montevideo) entra a **producción** con la cuenta de pruebas del Escuadrón y recorre los caminos
  críticos como una persona, con la IA de verdad (`humo.py`, en seis fases de menos de 8 minutos): una Validación de
  RRSS con planilla por la pantalla y otra con mailing, una cenefa chica, el Convertidor, Buscar precios, «Solo este
  producto» y «Comparar con Tienda», una lista, cada pantalla (las críticas también en el celular), lo que corre de
  fondo y la IA del día. Mide cada cosa, saca captura de lo que falla, limpia lo que crea (aunque se corte) y gasta
  entre US$ 0,25 y 0,45 por día.
- **El panel «Salud de la plataforma»**, arriba de todo en la oficina (`/escuadron#salud`): cuántas funciones andan, no
  andan, no se pudieron probar, hay que volver a probar y nunca se probaron (con ícono y texto), lo que no anda con su
  detalle y su captura, lo que encontró el Escuadrón en la copia y cada área con «probado hace X» (lo que solo se
  prueba de noche, en la copia, cuenta). Si la prueba de la mañana no corrió, lo dice, y «todo anda» solo aparece si
  en las últimas 24 horas se probó algo en producción.
- **Si algo crítico no anda:** a la pizarra como arreglo del día (lo construye la rutina de los pedidos de día;
  publicar lo sigue decidiendo Ivan) y un mail corto a Ivan, solo cuando empieza a fallar o vuelve a andar.
- **De noche**, en la copia, Ramiro (como tester) y Martina (como usuaria) rompen un área distinta del mapa cada día,
  para cubrir todo en la semana, y lo anotan en el mismo panel.

## El soporte del scrapeo

Ivan (02/12/2026): «que pueda ser el equipo técnico de apoyo de Valentina por
si el scrapeo falla, para que ellos puedan reparar, programar la solución y
probarla». Una rutina aparte («Escuadrón Lechuza: soporte del scrapeo») corre
de lunes a viernes a las 7:30 (hora de Montevideo) y atiende un pedido técnico
por vuelta. El manual es el skill `soporte-scrapeo`.

1. El lunes, el veredicto deja un pedido por cada cadena que hay que arreglar
   (`cuaderno/soporte/AAAA-MM-DD-<cadena>.md`), uno solo por cadena: si ya
   tiene uno sin cerrar, le suma la fecha. Lo que quedó parado (Ivan dijo NO,
   tres vueltas sin éxito, una causa de afuera) no se reabre solo. Sin pedidos
   para trabajar (o con uno que solo espera el ok de Ivan en su PR), el soporte
   termina en segundos.
2. Bruno encuentra la causa con pruebas chicas contra el sitio y la arregla,
   con una prueba que repite la falla.
3. Ramiro lo prueba: las pruebas, una corrida real de esa cadena desde la nube
   y el veredicto de `main` (nunca el de la rama que se prueba), que tiene que
   dar completa.
4. Valentina valida los números.
5. Solo si todo da OK, el PR y el mail de Clara a Ivan. Si no, la rama queda y
   se sigue al otro día; a la tercera vuelta, Clara le cuenta a Ivan qué lo
   frena, sin pedirle ningún ok.

Desde el 03/12/2026 también los abre la plataforma: si una cadena no contesta
en la búsqueda en vivo (Buscar precios, Valentina en su chat, Don Tino) durante más de
media hora, el workflow «Pedidos de la plataforma» deja
`cuaderno/soporte/AAAA-MM-DD-<cadena>-en-vivo.md` y lo cierra solo cuando
vuelve a andar (Ivan: los agentes son el soporte de quien usa la plataforma;
Valentina le dice a la persona qué trajo y qué no, y la campanita le avisa
cuando se arregla). Se atienden igual, con la prueba en vivo en lugar de la
corrida del lunes (skill `soporte-scrapeo`, *Los pedidos de la plataforma*).
FarmaShop dejó de ser «ya conocido»: su 403 desde la nube abre pedido.

La noche no toma los pedidos de `cuaderno/soporte/`: no están en
`CUADERNO.md`. El mail con el arreglo se responde como cualquier informe, con
las palabras de siempre: **A PRUEBAS**, **A PRODUCCIÓN** o **NO**.

## Cómo probar

Frontend (desde `frontend/`):

```bash
npm ci
npm run lint
npm run type-check
npm run test:calendario
npm run test:externos
npm run test:redexpres
# si se tocó cenefas, el chat o colocación: npm run test:cenefas / test:chat / test:colocacion
# si se tocó una pantalla: NEXT_PUBLIC_API_URL=https://api.example.invalid/api/v1 npm run build
```

(Mirá `frontend/package.json`: todas las `test:*` que existan.)

Backend (desde `backend/`, con Python 3.11, en un venv para que no choque con
el sistema):

```bash
python3.11 -m venv $S/venv && . $S/venv/bin/activate
pip install -q --prefer-binary -r requirements.txt -r requirements-dev.txt
export APP_SECRET_KEY=ci-dummy-secret-not-used-in-prod
export ENCRYPTION_KEY="Y2q_vIGd2FgQ4CqY3Fh3du3ZehOWmx4pVHPfpJC44bA="
export REDIS_URL=redis://localhost:6379/0
export DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/core_pruebas
python -m compileall -q app migrations
python -c "import app.main"
python -m pytest tests/ -q
```

Sin base, las pruebas que la necesitan se saltean (y `import app.main` pide
`DATABASE_URL`, aunque sea de mentira). Con el Postgres de *La plataforma
andando*, creá otra base vacía solo para las pruebas (`createdb
core_tests`), corré `alembic upgrade head` con `DATABASE_URL` apuntando a ella
y después todas las pruebas con
`TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/core_tests`.
Si no se pudo levantar Postgres, decilo en el informe: el CI de GitHub las
corre con base cuando se abre el PR.

## La plataforma andando (entorno de pruebas)

Pedido de Ivan (24/11/2026): que el equipo no mire solo el código, que
**use** la plataforma como la usa la gente, también como la agencia, con
usuarios propios. Se levanta entera dentro de esta nube, desde cero cada
noche: base vacía, servidor, web y tres cuentas. Nada sale de acá ni toca
producción, y al terminar se borra sola.

| Cuenta | Usuario | Qué ve |
|---|---|---|
| Equipo nocturno (superadmin) | `equipo-nocturno@example.com` | Todo, como el equipo de Tienda (5 mundos) |
| Agencia de prueba (externa) | `agencia-de-prueba@example.com` | Solo su tablero y sus tareas, como Publicis |
| Local de prueba (Redexpres) | `local-de-prueba@example.com` | Lo de su local («Mi pedido», fotos) |
| Cuenta de pruebas del Escuadrón | `escuadron-pruebas@example.com` | Lo mismo que la de producción (skill `prueba-de-punta-a-punta`): con ella se corre `humo.py --en-seco` |

Las contraseñas se inventan cada noche (abajo); no van al repo ni al informe.
Las cuentas las crea `backend/scripts/cuentas_de_prueba.py`
(`app/services/cuentas_de_prueba.py`), que se niega a correr sin
`ENTORNO_DE_PRUEBAS=true`. Para ver la plataforma como alguien del equipo sin
superadmin, creá una cuenta desde `/admin` (ver el mapa).

```bash
S=<tu scratchpad>
# 1. Postgres. Si apt no anda, probá `pip install postgresql-wheel` (un
#    Postgres que se instala con pip) y si tampoco, seguí sin base y decilo.
apt-get update -qq && apt-get install -y -qq postgresql > $S/pg.log 2>&1
service postgresql start
su postgres -c "psql -qc \"ALTER USER postgres PASSWORD 'postgres'\""
su postgres -c "createdb core_pruebas"

# 2. Base y cuentas (desde backend/, con el venv de *Cómo probar* activo)
export APP_SECRET_KEY=solo-pruebas ENCRYPTION_KEY="Y2q_vIGd2FgQ4CqY3Fh3du3ZehOWmx4pVHPfpJC44bA="
export REDIS_URL=redis://localhost:6379/0
export DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/core_pruebas
alembic upgrade head
export ENTORNO_DE_PRUEBAS=true
for v in CLAVE_EQUIPO_NOCTURNO CLAVE_AGENCIA_DE_PRUEBA CLAVE_LOCAL_DE_PRUEBA CLAVE_ESCUADRON_PRUEBAS; do
  echo "$v=Np-$(python -c 'import secrets; print(secrets.token_urlsafe(12))')"
done > $S/cuentas.env
set -a; . $S/cuentas.env; set +a; python scripts/cuentas_de_prueba.py

# 3. El servidor, con la IA simulada: Don Tino y la revisión de piezas
#    contestan con reglas, sin clave y sin gastar (sirve para pantallas y
#    permisos, no para juzgar lo que diría Claude). Sin las variables del
#    almacenamiento de precios que trae la nube (PRECIOS_S3_*, AWS_*): con
#    ellas la copia lee y podría escribir el almacenamiento real (31/12/2026).
env -u PRECIOS_S3_ENDPOINT -u PRECIOS_S3_KEY_ID -u PRECIOS_S3_SECRET -u PRECIOS_S3_REGION -u PRECIOS_S3_BUCKET \
  -u AWS_ACCESS_KEY_ID -u AWS_SECRET_ACCESS_KEY \
APP_ENV=development APP_ALLOWED_ORIGINS=http://localhost:3000 MANTENIMIENTO_AL_ARRANCAR=false \
SYNC_INTERVAL_HOURS=0 WATCHLIST_CHECK_INTERVAL_HOURS=0 CAMPAIGN_ALERTS_CHECK_INTERVAL_HOURS=0 \
COTIZACION_AUTO_UPDATE=false CENEFAS_CURADURIA=false MANTENER_DESPIERTO_MIN=0 \
  nohup python scripts/servidor_ia_simulada.py --port 8000 > $S/backend.log 2>&1 &

# 4. La web (desde frontend/, con npm ci ya hecho), armada como en producción
#    para que cada pantalla abra rápido en el barrido. El cartel amarillo de
#    abajo dice que es el entorno de pruebas.
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 NEXT_PUBLIC_ENTORNO=pruebas npm run build > $S/build.log 2>&1
nohup npx next start -p 3000 > $S/frontend.log 2>&1 &

# 5. El navegador (skill recorrido-humano)
pip install -q playwright pillow && python -m playwright install --with-deps chromium
```

Después de cambiar código: frená la web (`pkill -f "next start"`), volvé a
correr el paso 4; si cambió el servidor, frenalo y volvé a correr el paso 3.

Se entra por `http://localhost:3000/login`. La base arranca vacía: lo que se
quiera ver hay que crearlo como lo haría la gente (ver `tareas.md` del skill
`recorrido-humano` y el mapa). Si el servidor o la web no levantan, mirá
`backend.log` / `build.log` / `frontend.log`, y si no se arregla en unos
minutos, seguí con el código y contalo en el informe.

### El entorno de pruebas fijo (desde el 01/12/2026)

Lo de arriba se borra al terminar la noche. Para que **Ivan** vea los cambios
antes de dar el ok, hay además un entorno de pruebas que queda andando:

| | Dónde | De qué rama |
|---|---|---|
| La web (con el cartel amarillo) | https://core-tienda-pruebas.vercel.app | `pruebas` (Vercel) |
| El servidor | https://core-tienda-api-pruebas.onrender.com | `pruebas` (Render, otro espacio de trabajo) |
| La base | un proyecto de Supabase aparte | nunca la de producción |

- **Qué tiene:** `main` + cada PR abierto contra `main` con la etiqueta
  `a-pruebas` (no borrador, de una rama de este repo). La etiqueta la pone
  solo el publicador (`.github/workflows/publicar-decisiones.yml`) cuando
  Ivan decide **A PRUEBAS**, con el botón de la pizarra o contestando el
  mail. Lo arma
  `.github/workflows/armar-pruebas.yml` cada vez que cambia `main`, un PR o
  una etiqueta; Render y Vercel lo despliegan solos (~5 a 10
  minutos). Un PR que choca con otro, que cambia workflows de GitHub o cuya
  migración se cruza con la de otro PR, queda afuera y se dice en el resumen
  de esa corrida (pestaña Actions). Si un PR con la etiqueta cambia (commits
  nuevos) o se reabre, la pierde solo y sale de pruebas hasta otro A PRUEBAS
  de Ivan (lo nuevo no lo vio).
- **La IA es simulada** (`backend/scripts/servidor_de_pruebas.py`, elección
  de Ivan): Don Tino, el dictado y la revisión de piezas contestan con reglas,
  sin gastar. Sirve para ver pantallas, permisos y flujos, no para juzgar lo
  que diría Claude. Lo que necesita otras claves (Meta, Google) acá no anda.
- **No manda mails** (no tiene servicio de correo): los avisos quedan en la
  campanita.
- **Se duerme:** solo este servidor de pruebas (`core-tienda-api-pruebas`) está
  en el plan gratis de Render, en un espacio de trabajo aparte. Producción
  (`core-tienda-api`) es paga desde el 14/12/2026 (1 CPU y 2 GB) y no se duerme;
  Vercel también es pago. A los 15 minutos sin uso este de pruebas se duerme y
  la primera vez tarda ~1 minuto en contestar. Para eso lleva
  `MANTENER_DESPIERTO_MIN=0`: sin esa variable, el servidor se pide `/health`
  cada 10 minutos y no se duerme nunca. Supabase pausa un proyecto gratis
  después de una semana sin uso: si pasa, se reactiva desde Supabase.
- **Las cuentas:** las tres de arriba se crean solas al arrancar
  (`ENTORNO_DE_PRUEBAS=true` y las `CLAVE_...` en las variables del servicio);
  `/health` dice `"entorno": "pruebas"`. Las claves están en las
  instrucciones de las rutinas, nunca en el repo ni en un mail.
- **Las variables del servidor de pruebas** (en Render, nunca en el repo):
  `ENTORNO_DE_PRUEBAS=true` y las tres `CLAVE_...`; `DATABASE_URL` de la base
  de pruebas; `APP_SECRET_KEY` y `ENCRYPTION_KEY` propias, no las de
  producción; `APP_ALLOWED_ORIGINS` = la web de pruebas;
  `MANTENER_DESPIERTO_MIN=0`, `SYNC_INTERVAL_HOURS=0`,
  `WATCHLIST_CHECK_INTERVAL_HOURS=0`, `CAMPAIGN_ALERTS_CHECK_INTERVAL_HOURS=0`,
  `COTIZACION_AUTO_UPDATE=false` y `CENEFAS_CURADURIA=false`. **Ninguna clave
  de producción** (ni de mail, ni de Meta, Google o Anthropic): el servidor
  corre código de PR que todavía nadie aprobó. Arranca con
  `python scripts/servidor_de_pruebas.py`.
- **El orden en que se armó:** el workflow y `servidor_de_pruebas.py`
  entraron a `main` antes de crear el servicio, porque un PR que cambia
  workflows no entra a pruebas (el que los trajo no se pudo ver ahí).
- **Si una migración de un PR descartado deja la base trabada** (el servidor
  no arranca: "Can't locate revision"), se avisa a Ivan: la base de pruebas se
  vacía y se vuelve a crear, no se arregla a mano. El resumen de «Armar
  pruebas» lo avisa cuando se va una migración que ya estaba en pruebas. Dos
  PR con migraciones colgadas de la misma no llegan a trabarla: el segundo
  queda afuera hasta rebasarlo sobre el primero.

## Límites

- **Un PR por noche,** con hasta 4 mejoras, terminadas. Lo del día tiene su
  propio PR, que sale a las 17 («☀️ Lo del día»). Mejor mediano y terminado
  que grande y a medias.
- **Probar no se saltea**, aunque la noche termine sin código. Hasta que la
  prueba de la mañana (skill `prueba-de-punta-a-punta`) y su mapa estén en
  `main`, es el recorrido de cada noche, en la copia. Después, es la prueba de
  cada mañana en producción, la sesión de romper de cada noche y el recorrido
  de un área cuando la reunión lo pide (EQUIPO.md).
- **Sin repetir.** No trabajes sobre algo que ya tiene una rama o un PR abierto
  (`git branch -r`), ni sobre lo que ya se propuso otra noche (ramas
  `origin/nocturno/*`, `cuaderno/correo/informes.tsv`, commits `[Nocturno]`
  de antes en `git log origin/main`, «En
  curso» y «Descartados» del cuaderno), ni sobre lo descartado en
  [CONTEXTO.md](CONTEXTO.md).
- **Migraciones: evitarlas.** Si hace falta una, el número es el siguiente al
  más alto en `backend/migrations/versions` de `main` y además que no lo use
  ninguna rama abierta. Va en el informe.
- **Gastar con cabeza.** Buscá con Grep en vez de leer el repo entero; a cada
  agente pasale solo lo que necesita (rutas a archivos y capturas, no su
  contenido). Las capturas se miran: no las describas de memoria.

## Formato del informe (Clara)

Ivan, 25/11/2026: "no se entiende el mail, le falta info, no me explican en
el cuerpo las cosas, el asunto está horrendamente largo". Por eso son dos
textos: **el mail**, para que Ivan entienda y decida en un minuto desde el
celular, y **el detalle**, para el PR, con todo lo técnico.

### El título (el asunto del mail)

`🌙 <de 2 a 5 palabras> · DD/MM`, **45 caracteres como máximo** en total.
Sin dos puntos ni explicaciones: lo que cambia y dónde, y la fecha de la
mañana en que llega. El PR lleva el mismo título.

- Bien: `🌙 Redexpres sin trabas · 26/11`, `🌙 Fotos panorámicas · 26/11`
- Mal: `🌙 Redexpres sin trabas: el local sabe qué pasa con su pedido y la Planilla queda a mano`

### El mail

Ivan lo lee en el celular (25/11/2026: "hacelo bonito… que de celular se vean
bien") o en Outlook en la PC. Hasta ~1500 caracteres sin contar las imágenes.
Frases cortas, como se lo contarías en persona. No está metido en lo que
hicimos (31/12/2026: «Estas explicaciones son muy vagas. Como no estoy metido
en el cambio que ellos están haciendo, no logro entender realmente cuál es el
cambio»): cada cosa lleva su título y **las cuatro partes**, cada una en su
línea y con su nombre en negrita: **Dónde** (la pantalla y quién la usa),
**Qué pasa hoy** (un ejemplo con los pasos de una persona y lo que ve), **Qué
cambia** (lo que esa persona va a ver distinto) y **Qué te pedimos** (una
pregunta de sí o no y qué pasa con cada respuesta). El mail se entiende solo:
nunca «mirá ese mail». Las reglas y dos ejemplos mal → bien están en la
biblioteca de Clara (`.claude/skills/biblioteca-clara/SKILL.md`, *Las cuatro
partes*). Los títulos de cada parte van con `###` y su
emoji, tal cual el molde: en el mail se ven como títulos grandes y separan
bien en una pantalla chica. Párrafos de 3 líneas como mucho; nada de tablas
(en el celular se cortan).

**Prohibido en el mail** (va en el detalle): emojis o colores de gravedad
(🔴🟠🟡), nombres de los agentes, palabras del proceso (cuaderno, recorrido,
zona, capas, «a ciegas», hallazgos), la jerga de adentro («la copia», «la
nube», «rutina», «entorno», «PATCH», «keepalive»), cuántas pantallas o
capturas se miraron, nombres de archivos, de variables o de ramas, ids de
commit, y links que no sean las imágenes o el del entorno de pruebas. Un
código de hallazgo (H-0xx), si sirve, solo al final de la cosa y entre
paréntesis.

```markdown
### ✨ <Qué cambia y dónde, en pocas palabras: «En "Mi pedido", el local ve si ya confirmó»>
**Dónde:** la pantalla y quién la usa, en una frase. Ej.: «"Mi pedido", la pantalla donde el encargado de cada local de Redexpres carga lo que necesita del mes.»
**Qué pasa hoy:** el caso, con los pasos de una persona y lo que ve. Ej.: «Probando como un encargado de local, quisimos corregir 300 a 30 cenefas y no se podía: el pedido ya estaba confirmado, pero la pantalla no lo decía ni a quién pedirle.»
**Qué cambia:** lo que esa persona va a ver distinto. Ej.: «Ahora ve un cartel verde que dice "Ya confirmaste el pedido" y a quién pedirle si necesita cambiar algo.»

![Antes y ahora en el celular del local: antes no decía nada; ahora, un cartel verde «Ya confirmaste el pedido»](https://raw.githubusercontent.com/.../equipo-nocturno/cuaderno/cuaderno/recorridos/AAAA-MM-DD/...-antes-despues.jpg)
_Antes: no decía que el pedido estaba confirmado. Ahora: lo dice y dice a quién pedirle un cambio._

**Qué te pedimos:** ¿lo publicamos? Con **A PRODUCCIÓN**, desde mañana <qué ve la persona>. Con **NO**, <qué le sigue pasando>.

### 👀 Cómo verlo
Si querés verlo antes, respondé **A PRUEBAS** y en unos minutos está en el
entorno de pruebas (https://core-tienda-pruebas.vercel.app): pantalla → qué tocar → qué vas a ver. Si el cambio necesita datos
(una acción, un pedido), decí cuáles hay que cargar para verlo.
**A PRODUCCIÓN** lo publica de una. Si no va a poder entrar a pruebas (cambia
workflows de GitHub), decilo acá en una línea.

### ✅ Probado
Una línea. Ej.: «Todo en verde, también en el celular.» Si algo no se pudo
probar, va acá.

### ⚠️ Ojo
Un riesgo en una línea, o «Nada que veamos».

### 🛠️ En qué anduvo el equipo
Una o dos frases: qué parte de la plataforma usaron esta noche y como quién.
Ej.: «Usamos Redexpres como un local y como el equipo, y armamos una pieza
con la agencia de punta a punta: anduvo bien.»

### 🔎 Además encontramos
- Hasta 3, una línea cada uno, con a quién le pasa y qué le pasa. Ej.: «El
  local no puede mandar una foto panorámica de la góndola: la rechaza.»
```

El antes y ahora va **solo si la diferencia se ve** a simple vista: recortado
a la zona que cambia, con el cambio marcado y el epígrafe «Antes: … / Ahora:
…». `evidencia.py` (skill `cuaderno-de-hallazgos`) lo cuida solo: si las dos
capturas son casi iguales no arma nada, y si cambia una parte chica recorta y
marca. Sin imagen, el cambio se cuenta con palabras en «Qué cambia». Las
imágenes del cuaderno la plataforma las mete adentro del mail, así se ven
también en Outlook de la PC.

Una noche sin cambios: `### 🌙 Esta noche no hubo cambios` y por qué en una
frase, y después **En qué anduvo el equipo** y **Además encontramos**.

Al pie va el pie fijo con el link al PR y cómo decidir (A PRUEBAS, A PRODUCCIÓN o NO), tal cual
el skill `correo-del-equipo`: Clara no lo escribe, lo agrega el coordinador.

### El detalle (descripción del PR)

Para quien quiera ver todo: acá sí van los códigos, los números y los nombres.

```markdown
**Qué cambia:** lo mismo que el mail, en una línea.

**Hallazgos que resuelve:** H-0xx (gravedad) — una línea cada uno, de dónde salió.

**Qué vio el recorrido:** N pantallas × cuentas × vistas; N hallazgos nuevos
(🔴 n · 🟠 n · 🟡 n); cómo le fue a Martina a ciegas.
[Cuaderno completo](https://github.com/.../blob/equipo-nocturno/cuaderno/cuaderno/CUADERNO.md)

**Qué se hizo, paso a paso:** 1. Sofía ... 2. Martina ... 3. Lucía ... 4. Tomás ... 5. Bruno ... 6. Ramiro ...

**Cómo se probó:** las cinco capas de Ramiro con números, y qué no se pudo probar y por qué.

**Migración:** no / sí (número).

**Lo que se descartó esta noche:** una línea por propuesta que Tomás frenó, con el motivo.
```
