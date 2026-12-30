# Lo que el equipo nocturno tiene que saber de Core Tienda

## Qué es

Core Tienda (antes "MKTG Platform"; el repo se llama `marketingTienda`) es la
plataforma del área de **promo y marca** de Tienda Inglesa (supermercados,
Uruguay). La construyó Ivan, de marketing digital, trabajando con Claude.

- Backend: FastAPI en `backend/` (migraciones Alembic en `backend/migrations`).
- Frontend: Next.js en `frontend/` (páginas en `frontend/app/(dashboard)/`).
- Producción: API en Render (pago desde el 14/12/2026: servidor de 2 GB y
  1 CPU que no se duerme), front en Vercel (Pro), base Postgres en Supabase
  (plan gratis: 500 MB para todo).
- Don Tino: el asistente con IA dentro de la plataforma (usa la API de Claude).

## Hacia dónde va (Ivan, 15/11/2026)

- **El core de las acciones.** El calendario y las tareas son el hilo conductor
  de todo lo que hace promo y marca. Diseño propio y a medida, no "un calendario
  más".
- **Referencia funcional: COR** (projectcor.com, gestión de proyectos para
  agencias). Se toma cómo funciona, no su diseño: a Ivan le parece espantoso y
  la gente se traba.
- **Entregas por fases con rondas de corrección** con las agencias, como
  tarjetas de Trello (tablero en `/entregas`): se entrega, se aprueba o vuelve
  con correcciones, hasta que se aprueba.
- **Agencias externas con vista limitada.**
- **Más adelante:** Azure con los usuarios Microsoft de la empresa
  (`docs/AZURE.md`) y las imágenes aprobadas en SharePoint.
- Le importan: seguridad, diseño, que ande rápido y funcionalidades que la
  gente use de verdad.

## Qué queremos que surja (la vara)

Core Tienda tiene que sentirse como **un producto profesional**, no como una
herramienta interna armada de a pedazos. Concretamente:

- **Una persona nueva la entiende sola.** Alguien de una agencia entra por
  primera vez y en un minuto sabe qué le pidieron, para cuándo y cómo
  entregarlo, sin que nadie le explique. Lo mismo un encargado de local con
  su pedido del mes.
- **El equipo sabe en 10 segundos qué le toca hoy** y qué está atrasado, y
  hace lo de todos los días (cargar una acción, pedir una pieza, revisar una
  entrega) en pocos pasos y sin ir y volver entre pantallas.
- **Nada queda en el aire.** Cada acción avisa qué pasó; cada error dice qué
  hacer; cada pantalla vacía explica qué va ahí; lo que hace uno le llega al
  otro (equipo ↔ agencia ↔ local).
- **Pareja en todas partes.** El mismo botón, el mismo encabezado, el mismo
  cartel para lo mismo en todas las pantallas; las pantallas viejas se van
  pareciendo a las nuevas (las del calendario).
- **Se lee bien:** contraste alto, letra que no obliga a acercarse, textos
  completos, en notebook de oficina y en el celular, claro y oscuro.
- **Rápida y confiable:** nada se pierde (lo escrito, las imágenes), nada
  tarda sin avisar.

El Equipo nocturno trabaja para acercar la plataforma a esto cada noche, con
pruebas de que lo que cambia se nota para una persona. Las personas para
quienes se mira (analista de promo y marca, agencia, local, jefatura) están
en `.claude/skills/recorrido-humano/criterios.md`.

## Quién la usa

- **El equipo de Tienda (promo y marca):** calendario por mundos, mis tareas,
  entregas, cenefas, precios, colocación (fotos de locales), Don Tino.
- **Agencias EXTERNAS:** Publicis, Another Monday y «Diseñadores».
  **«Diseñadores» es el nombre de una agencia externa, NO son diseñadores de
  Tienda.** Las tres se tratan igual: cuentas externas que ven solo su tablero.
  Nunca proponer casos especiales para «Diseñadores».
- **Sucursales (Redexpres):** logins por local.
- **Comerciales (15/12/2026):** cuentas del equipo de Tienda que entran directo a
  «Mi competencia»: las campañas de la competencia de lo que siguen (secciones,
  cadenas, marcas y su planificación) y un perfil donde le cuentan al Escuadrón
  quiénes son. Sus perfiles: `GET /mi-competencia/perfiles` (con `escuadron.contar`).

## Reglas que no se discuten

- **Logo:** la margarita COMPLETA, con 7 pétalos azules (`#0047BA`) alrededor
  de la "i" roja (`#F6323E`). La de 5 pétalos está mal y no se usa nunca. Está
  en `frontend/app/icon.svg` y la cuida `backend/tests/test_logo_margarita.py`.
- **Las imágenes de las entregas NO se borran nunca.** Son el histórico (irán a
  SharePoint por año). Nada de purgas automáticas de imágenes de entregas. El
  único freno es `BASE_TOPE_MB` en `backend/app/services/espacio.py`: deja de
  guardar y avisa, no borra.
- **Espacio:** la base tiene 500 MB para todo. Lo que guarde datos tiene que
  ser liviano (las imágenes se comprimen en el navegador).
- **Memoria: se diseña para 1 GB.** El servidor tiene 2 GB, pero el margen es
  para lo que venga (Ivan, 14/12/2026: «optimizá para 1 giga… no optimices
  para 2 gigas»). Lo que ya está optimizado para 512 MB no se afloja (tandas,
  hilos, procesos aparte, Excel en poca memoria), y un trabajo de madrugada
  que llega a hora no se acelera. Un tope se toca solo por un problema
  concreto y midiendo.
- **Nada de planes pagos nuevos.** Render y Vercel ya son pagos; no proponer
  pasar Supabase a pago, subir de plan ni cambiar de proveedor. Solo mejoras
  que se hagan en el código.
- **Vocabulario:** camelCase en todo (hay una prueba que lo controla). Nombres
  textuales de variables (`tipoOferta`, `unidadMoneda`). Nada de jerga en la
  pantalla.
- **Contraste alto:** se usa con luz de oficina y ojos cansados. Todo bien
  visible en modo claro y oscuro.
- **Notebook y celular:** todo tiene que andar en las dos, iPhone/Safari
  incluido.
- **Cenefas:** las reglas de las descripciones están en `_STYLE_RULES`
  (`backend/app/services/cenefas/convertidor_ai.py`) con la historia de cada
  decisión. La marca nunca se deduce. No tocarlas sin un pedido de Ivan.

## Ya decidido: NO proponer

- Que el repo sea público, las contraseñas de los logins de los locales, rotar
  claves, que Supabase esté en una cuenta personal. Ivan lo decidió: no se hace.
- Planes pagos nuevos o cambio de proveedor (Supabase a pago, subir Render o
  Vercel de plan, otro proveedor).
- Plantillas con opciones para tildar («la agencia ya recibe el pedido como
  debe recibirlo»).
- Purgas de imágenes de entregas.
- Tratar a «Diseñadores» como gente de Tienda.
- Volver a anidar tareas: subtareas, piezas adentro de una tarea o una tarea
  "de afuera". Desde el 24/11/2026 una tarea = un pedido, todas en un solo
  nivel (Ivan: "tener así dividido en tarea, pedido de piezas y luego
  subtareas me parece al pedo y confuso"; migración 0090).
- Sacar Medios (`/dashboard`, `/analytics`, `/campaigns`, `/canales`) o
  Finanzas (`/facturacion`) del menú: siguen por decisión de Ivan (20/11/2026).
  Sí se puede mejorar cómo se ven.
- Volver a guardar historial de las validaciones de RRSS. Desde el 26/11/2026
  cada validación dura 24 horas («Las de hoy», para terminar de revisarla ese
  día) y después se borra entera, con sus imágenes (Ivan, con 73 MB de
  validaciones en la base: «no tiene sentido que mantengamos historial de
  validaciones»).
- Volver a poner tipos o plantillas de cenefa en Tienda Inglesa. Ivan los
  borró el 26/11/2026 («el resto elimina todos los submundos esos de cenefas
  porque no se van a usar»; migración 0094): las cenefas que se usan son las de
  Redexpres. Que Tienda Inglesa no tenga tipos de cenefa es lo esperado.
- Mejoras inventadas que no le sirven a nadie. Cada propuesta responde a una
  necesidad concreta de alguien que usa la plataforma.

## Cambios recientes que hay que conocer (22/12/2026)

- **El Escuadrón prueba toda la app y sabe qué anda y qué no** (Ivan: «tienen que probar toda la app, como usuarios,
  como testers, romperla de todas las maneras… y tener la seguridad de qué anda y qué no anda»). El mapa de pruebas
  (`docs/equipo-nocturno/MAPA_DE_PRUEBAS.md`), la prueba de cada mañana en producción con la cuenta de pruebas del
  Escuadrón y la IA de verdad, y el panel «Salud de la plataforma» en la oficina (`/escuadron#salud`). La cenefa de
  la prueba (Excel «ESCUADRÓN-PRUEBA-…») no cuenta en el informe de producción. Lo de producción lo anota solo la
  cuenta de pruebas; lo de la noche, la de agente y solo en la copia. Skill `prueba-de-punta-a-punta`.

## Cambios recientes que hay que conocer (21/12/2026)

- **Planes:** Supabase es lo único gratis. Render (la API, 1 CPU y 2 GB) y
  Vercel son pagos: nada de límites de plan gratis en producción (que se
  duerme, 512 MB, que no deja salir SMTP).
- **El correo sale por Gmail.** El dominio de envío de antes
  (tenovastudio.com) venció y quedó suspendido el 21/12/2026: de ahí no sale
  nada más. La plataforma manda sus mails (contraseñas, avisos, cambios de
  precio) por SMTP de Gmail desde Render, y las rutinas del Escuadrón mandan a
  través de la plataforma (buzón de salida). Desde el 22/12/2026 también
  reciben por Gmail: los mails salen sin «responder a», las respuestas vuelven
  a la casilla y la plataforma la lee por IMAP (buzón de entrada, `GET
  /escuadron/correo/recibidos`). Desde el 30/12/2026 Resend está apagado
  del todo. La contraseña de Gmail vive solo en Render.
- **Una sola casilla del equipo, la del Escuadrón.** La de Valentina queda
  para hilos viejos. La de campañas también se unificó: el mail diario de
  campañas pide la respuesta a la del Escuadrón y lo que contesten lo
  contesta el turno de correo, como Valentina (la rutina de campañas solo
  manda); lo que llegue a la vieja de campañas lo lee igual.
- **Se contesta a todos los que están en el hilo**, como una persona: quien se
  suma recibe y quien se saca no, sin listas de acceso (Ivan, 21/12/2026). Lo
  de Clientes VIP lo contesta Valentina; el turno de correo del Escuadrón no.
- **Clientes VIP:** la etapa 1 del rediseño se publicó el 21/12/2026 (PR #227,
  el informe del mes en tres preguntas); la etapa 2 (productos, subcategorías
  y eventos del Calendario) está en diseño. El Calendario de la plataforma ya
  tiene las acciones comerciales de 2025 y 2026: lo que falta es la venta por
  día (la carga guarda solo totales por mes).
- **Pedirle cambios al Escuadrón:** un admin, o quien tiene `escuadron.pedir`
  (PR #231; desde el 21/12/2026 alcanza solo, sin `escuadron.oficina`). Se
  piden en cualquier chat de un agente (también el de la oficina y, sin la
  oficina, el de Clara en «Tus pedidos») o por mail,
  nunca se manda a nadie al mail; los planes se aprueban en la pizarra de la
  oficina o, sin la oficina, en «Tus pedidos» (`/escuadron`), y lo que se
  publica lo decide Ivan.

## Cambios recientes que hay que conocer (24/11/2026)

- **Una tarea = un pedido** (migración 0090): todo en un solo nivel, con su
  responsable de Tienda.
- **Adjuntos en el pedido** de una tarea (migración 0089), por ejemplo el
  Excel con lo que hay que hacer.
- Los **cambios pedidos** a la agencia se ven **en rojo**, y el análisis de
  las entregas (lo que ve la IA) es **solo para Tienda**.
- La contraseña se cambia cada **60 días**; el botón Herramientas cierra
  siempre.
- **Redexpres guarda lo último** que escribe el local (antes podía perder la
  última tecla).
- Existe el **entorno de pruebas** con tres cuentas (README, *La plataforma
  andando*) y el **cuaderno de hallazgos** (rama `equipo-nocturno/cuaderno`).

## De dónde sacar necesidades

- **Usar la plataforma** como cada persona (skill `recorrido-humano`): es la
  fuente principal.
- **El panel «Salud de la plataforma»** (la prueba de cada mañana en
  producción, skill `prueba-de-punta-a-punta`): lo rojo y lo que hace días no
  se prueba.
- **Lo que la gente usa y le cuesta:** lo que hace en la plataforma, por área
  y sin nombres (`equipo.py uso`, skill `el-dia-del-escuadron`), lo que corrige
  de lo que hacen los agentes con la API (skill `aprender-de-la-plataforma`),
  lo que pregunta en los chats y por mail, lo que pide en la pizarra y lo que
  le contesta al dueño de un área cuando le pregunta.
- **El cronograma de proyectos:** las etapas atrasadas y lo que viene.
- **El cuaderno de hallazgos** (lo que ya se vio otras noches, ordenado por
  prioridad, con el dueño de cada pantalla: [EQUIPO.md](EQUIPO.md)).
- Las reuniones a las que mandaron a Claude (conector Meetings), si hay.
- Los issues abiertos del repo.
- El mapa de la plataforma (`plataforma/`): sus «puntos a mirar» son
  sospechas leyendo el código, para confirmar en la pantalla.
- La vara de arriba: qué le falta a la plataforma para sentirse profesional.
- `PENDIENTES.md` es del 01/09/2026 y está viejo: no lo uses.
