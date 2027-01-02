# El mapa de pruebas de Core Tienda

> Se genera desde `backend/app/data/mapa_de_pruebas.json` con `python backend/scripts/mapa_de_pruebas.py --md`. **No lo edites a mano**: cambiá el JSON.

Ivan (22/12/2026): «el Escuadrón es un equipo dedicado a la plataforma y a Tienda Inglesa; tienen que probar toda la app, como usuarios, como testers, romperla de todas las maneras, probar cada rincón de la aplicación y tener la seguridad de qué anda y qué no anda».

Son **313 funciones** en **20 áreas**: 81 críticas (las usa gente todos los días), 48 con IA y 114 que la prueba de la mañana prueba en producción. Cómo se usa: skill `prueba-de-punta-a-punta`. Qué anda y qué no, hoy: el panel «Salud de la plataforma» de la oficina (`/escuadron#salud`).

## Las áreas y su noche

Cada noche Ramiro (como tester) y Martina (como usuaria) rompen las áreas de su noche en la copia; en la semana se cubre todo.

| Área | Noche | Funciones | Críticas | Quién la usa |
|---|---|---|---|---|
| [General: inicio, Materiales, la Guía, la campanita y el servidor](#general) | viernes | 14 | 4 | Todo el equipo de Tienda Inglesa |
| [La entrada: entrar, contraseñas, mundos, perfil y sesión](#entrada) | viernes | 15 | 4 | Todas las personas con cuenta |
| [Administración: usuarios, permisos, roles, auditoría y uso de IA](#admin) | viernes | 22 | 2 | Ivan y los admins de la plataforma |
| [Calendario: acciones, piezas, avisos, headers y Retail Media](#calendario) | lunes | 29 | 7 | El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días |
| [Mis tareas](#tareas) | lunes | 3 | 2 | Cada persona del equipo, para ver lo que le toca |
| [Tablero de entregas (con la agencia)](#tablero) | lunes | 21 | 8 | El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores) |
| [Packaging: pedido y tablero](#packaging) | lunes | 6 | 0 | El equipo de packaging de Tienda Inglesa (sin ayudante con IA, por decisión de Ivan del 17/12) |
| [Redexpres: la planilla de pedidos y Mi pedido](#redexpres) | miércoles | 8 | 5 | Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular) |
| [Finanzas: presupuesto, canjes y facturas](#finanzas) | miércoles | 8 | 0 | Quien lleva el presupuesto de marketing |
| [Medios: dashboard, GA4, campañas, La Triada y conexiones](#medios) | miércoles | 11 | 0 | El equipo de medios y marketing digital |
| [Validación de RRSS](#rrss) | martes | 21 | 10 | El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas |
| [Cenefas: el generador, el editor v2, el informe y lo aprendido](#cenefas) | martes | 28 | 7 | El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda |
| [El Convertidor y el Diccionario](#convertidor) | martes | 20 | 8 | El equipo de marketing de Tienda Inglesa que arma los listados de cenefas |
| [Buscar precios y Buscar gemelos](#precios) | jueves | 22 | 7 | Pricing, Santiago y los comerciales de Tienda Inglesa |
| [Listas de monitoreo, Relacionadas, Buscar pares y Mi surtido](#listas) | jueves | 24 | 5 | Pricing y comerciales que siguen precios de la competencia |
| [Productos Tienda Inglesa y la ficha de cadenas](#productos-ti) | jueves | 5 | 1 | Pricing y quien necesita el catálogo del e-commerce |
| [Mi competencia, las campañas y los precios de la semana](#competencia) | jueves | 13 | 4 | Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta) |
| [Clientes VIP (confidencial)](#clientes-vip) | miércoles | 24 | 1 | Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso» |
| [La oficina del Escuadrón, la pizarra, la biblioteca y Tus pedidos](#escuadron) | viernes | 16 | 6 | Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente |
| [Los chats de los agentes](#chats) | viernes | 5 | 0 | Todas las personas, en el chat de cada herramienta |

Dónde se prueba cada cosa:

- **produccion**: Se prueba en producción con la cuenta de pruebas del Escuadrón (lo que crea, lo limpia).
- **solo_lectura_en_produccion**: En producción solo se mira; lo que escribe se prueba en la copia.
- **solo_copia**: Solo en la copia (de noche): en producción tocaría datos o personas reales.

<a id="general"></a>

## General: inicio, Materiales, la Guía, la campanita y el servidor

Noche: viernes.

### El servidor y la base (/health)

`general.salud` · crítica alta · api · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `servidor`

- **API:** `GET /health`
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** Ninguno (público)
- **Qué hace:** Dice si la API contesta, si la base y las migraciones están bien y qué commit está desplegado. Es lo primero que mira la prueba de la mañana: con el servidor caído, todo lo demás queda «no se pudo probar».
- **Camino feliz:** GET /health contesta 200 en menos de 3 s con status ok, db ok, migraciones ok y el commit.
- **Casos borde:**
  - El primer pedido después de un despliegue (puede tardar).
  - Un 502 con «CORS» en el navegador: es Render caído, no un problema de permisos.
- **Cómo intentar romperla:**
  - Pedirlo 100 veces seguidas (no tiene que tirar el servidor).

### La raíz (/)

`general.raiz` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/`
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** Ninguno
- **Qué hace:** Manda siempre a /login (también con la sesión abierta: ahí la pantalla de entrar no lleva sola al inicio).
- **Camino feliz:** Abrir /: termina en /login, con el formulario, sin pantalla en blanco.
- **Casos borde:**
  - Con la sesión abierta: hoy muestra el formulario igual (a revisar si conviene llevar directo al inicio).
- **Cómo intentar romperla:**
  - Recargar muchas veces seguidas; abrirla con el almacenamiento del navegador borrado.

### Inicio (/home)

`general.inicio` · crítica media · pantalla · usa IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/home`
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** Cualquier sesión del equipo (el chat de Don Tino, con ai.don_tino)
- **Qué hace:** La portada del equipo: accesos a las herramientas y el chat de Don Tino.
- **Camino feliz:** Abrir /home: carga en menos de 3 s, con los accesos y el chat a la vista.
- **Casos borde:**
  - Una cuenta sin herramientas: el inicio tiene que explicar qué hacer.
- **Cómo intentar romperla:**
  - Celular a 375 px y modo oscuro; recargar con la red cortada.

### Materiales (portada)

`general.materiales` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales`
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** cenefas.view o cenefas.edit, en el mundo Tienda Inglesa o Redexpres. No está en el menú.
- **Qué hace:** Portada con 4 tarjetas: Cenefas, Editor de plantillas, Convertidor y Diccionario. Las tarjetas se muestran sin mirar permisos ni mundo.
- **Camino feliz:** Entrar a /materiales, ver las 4 tarjetas en es, en y pt y abrir cada una sin error.
- **Casos borde:**
  - Cuenta sin cenefas.edit toca «Editor»: tiene que volver a /materiales/cenefas sin pantalla rota.
  - En el mundo Redexpres toca «Diccionario», que es solo de Tienda Inglesa.
- **Cómo intentar romperla:**
  - Celular a 375 px (la grilla pasa a una columna) y modo oscuro.

### La Guía (/ayuda)

`general.guia` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`, `fondo`

- **Dónde:** `/ayuda`
- **API:** `GET /api/v1/guia`
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** Cualquier sesión (también agencias y locales: cada uno ve sus secciones)
- **Qué hace:** La guía de uso con solo lo que la persona puede usar (el mismo texto que sabe Don Tino). Buscador y links a cada sección (/ayuda#seccion).
- **Camino feliz:** Abrir /ayuda, ver sus secciones, buscar «cenefa» y ver que filtra; /ayuda#<sección> baja a ella al cargar.
- **Casos borde:**
  - Cuenta externa: no ve secciones internas (precios, Clientes VIP).
  - Búsqueda sin resultados: estado vacío.
- **Cómo intentar romperla:**
  - Búsqueda con caracteres de regex («(», «*»); ancla inexistente; servidor caído («Reintentar» tiene que andar); celular y modo oscuro.

### Campanita de avisos

`general.campanita` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `fondo`

- **Dónde:** `(encabezado y barra de abajo del celular)`
- **API:** `GET /api/v1/notificaciones` · `GET /api/v1/notificaciones/no-leidas/count` · `POST /api/v1/notificaciones/{id}/marcar-leida` · `POST /api/v1/notificaciones/marcar-todas-leidas`
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** Cualquier sesión
- **Qué hace:** Los avisos recientes con el número de no leídos (los cambios de precio, todos juntos en un aviso; cadena arreglada, calendario, colocación, Redexpres, pedidos del Escuadrón, sugerencias). Cada aviso lleva a su lugar.
- **Camino feliz:** Con un aviso sin leer, tocar la campanita: aparece arriba; al tocarlo lleva a su pantalla y queda leído; «Marcar todas» deja el contador en 0.
- **Casos borde:**
  - 500 avisos (la lista y el contador).
  - Miles de productos con cambio de precio: un solo aviso, que en el número cuenta 1.
  - El día del link tiene que ser de Montevideo.
- **Cómo intentar romperla:**
  - Marcar leído un aviso de otra persona o inexistente (404); un origen_ref que no es número (no puede navegar a cualquier lado); celular.
- **Datos:** crea Marca avisos como leídos. · se limpia: Nada (la prueba de humo deja leídos los de la cuenta de pruebas).

### Sugerencias (/sugerencias)

`general.sugerencias` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/sugerencias`
- **API:** `GET /api/v1/sugerencias` · `POST /api/v1/sugerencias`
- **Quién:** Las agencias, el equipo de Tienda Inglesa y los locales: cualquiera con sesión
- **Permiso:** Cualquier sesión (también la agencia); ver todas y cambiarles el estado, sugerencias.gestionar
- **Qué hace:** Dejar una sugerencia (título corto, detalle y, si se quiere, de qué pantalla) desde «Sugerencias», al pie del menú (a la agencia, también arriba de su tablero), y ver las suyas con su estado: Recibida, En evaluación, Implementada o No por ahora (con el motivo), y la respuesta del equipo. Una cuenta de agencia ve también las de su agencia. Con /sugerencias?id=N (el aviso de la campanita) la marca.
- **Camino feliz:** Abrir /sugerencias: carga en menos de 3 s, con el formulario y la lista (vacía, con su explicación, si no dejó ninguna).
- **Casos borde:**
  - Sin título o sin detalle: lo dice en castellano, sin guardar.
  - Un título de más de 120 letras o un detalle de más de 4000.
  - Una cuenta de agencia con un compañero que ya dejó una: la ve con su nombre; la de otra agencia, no.
  - Más de 30 en un día: frena con «probá mañana».
- **Cómo intentar romperla:**
  - HTML o emojis en el título; una pantalla que no está en la lista (POST a mano); celular a 375 px y modo oscuro; /sugerencias?id=999999 y ?id=abc.
- **Datos:** crea Una sugerencia por envío (la prueba de la mañana solo abre la pantalla). · se limpia: En la copia: borrar las sugerencias de prueba.

### Sugerencias: verlas todas, cambiarles el estado y responderlas

`general.sugerencias-gestionar` · crítica baja · funcion · sin IA · solo en la copia

- **Dónde:** `/sugerencias (pestaña «Todas»)`
- **API:** `GET /api/v1/sugerencias/todas` · `PATCH /api/v1/sugerencias/{id}`
- **Quién:** Quien administra la plataforma
- **Permiso:** sugerencias.gestionar (viene con Admin; el superadmin siempre; una cuenta externa nunca)
- **Qué hace:** Todas las sugerencias, las más nuevas primero, con cuántas hay en cada estado y filtros por estado y por agencia (o las del equipo). Cuando entra una nueva, a quienes tienen el permiso (y al superadmin) les llega a la campanita, y el aviso lleva a «Todas» con esa marcada (/sugerencias?vista=todas&id=N). Cambiar el estado y dejar una respuesta: a quien la dejó le llega a la campanita (y por mail si lo tiene prendido), y lo ve en su lista.
- **Camino feliz:** Con una sugerencia nueva de otra cuenta, tocar su aviso en la campanita: abre «Todas» con esa marcada. Filtrar por «Recibida», pasarla a «En evaluación» con una respuesta y guardar: queda con su estado nuevo y a quien la dejó le llega el aviso, que lo lleva a su sugerencia.
- **Casos borde:**
  - «No por ahora» sin motivo: no deja guardar y dice por qué.
  - Dejar una propia: no se avisa a sí mismo de que entró (al superadmin sí).
  - A una cuenta sin el permiso, a una agencia o a una cuenta de agente no les llega el aviso de una nueva.
  - Cambiar una propia: no se avisa a sí mismo.
  - Guardar sin cambiar nada: no manda aviso.
  - Volver de «Implementada» a «En evaluación» (se equivocó).
- **Cómo intentar romperla:**
  - PATCH sin el permiso o desde una cuenta de agencia (403); un estado inventado (422); una sugerencia que no existe (404).
- **Datos:** crea Cambia el estado y la respuesta de una sugerencia y crea un aviso para quien la dejó. · se limpia: En la copia: borrar las sugerencias de prueba y sus avisos.

### Soporte de cadenas caídas (estado público)

`general.soporte-cadenas` · crítica baja · api · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `fondo`

- **API:** `GET /api/v1/soporte/cadenas`
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** Ninguno (a propósito: lo lee el workflow «Pedidos de la plataforma»)
- **Qué hace:** Las cadenas de la búsqueda en vivo que no contestan y las arregladas hace poco. Un proceso del servidor las vuelve a probar cada 15 minutos y, si a los 30 siguen caídas, el workflow abre el pedido a Bruno.
- **Camino feliz:** GET sin sesión contesta 200 con la lista (vacía si todas andan) y sin datos de personas, productos ni búsquedas.
- **Casos borde:**
  - Ninguna cadena caída: la lista vacía tiene que decirlo, no quedar en blanco.
  - Una cadena que se cae y se arregla entre dos vueltas de 15 minutos (aparece en «arregladas hace poco», sin aviso doble).
- **Cómo intentar romperla:**
  - 31 pedidos por minuto (429).
  - Revisar que nunca traiga mails, términos ni productos.

### Descargar todo (página pública de precios de la semana)

`general.descargar-todo` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/descargas/precios`
- **Quién:** Pricing, desde el link del mail de los lunes
- **Permiso:** Ninguno: la cuida el link firmado, que vence a los 7 días
- **Qué hace:** Baja las partes de la semana desde el Storage, las une en el navegador y entrega un Excel único, de todo o de una cadena. No guarda nada.
- **Camino feliz:** Sin ?m tiene que explicar qué falta. Con el link del último lunes: dice la semana y las cadenas con su tamaño; bajar una cadena chica muestra el avance y llega el Excel.
- **Casos borde:**
  - m vencido: aviso de pedir los nuevos.
  - Dos pestañas a la vez.
- **Cómo intentar romperla:**
  - m de otro dominio, con javascript: o manipulado (lo rechaza); Cancelar a mitad y reintentar; cortar la red; celular con unos 160 MB.
  - Cada «Descargar todo» baja unos 160 MB del Storage (tope de transferencia del plan gratis): la prueba solo abre la página, nunca baja todo.

### Mantener despierto el servidor (fondo)

`general.mantener-despierto` · crítica alta · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /health`
- **Trabajo de fondo:** `run_despierto_loop` (app/main.py)
- **Quién:** Todo el equipo de Tienda Inglesa
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Cada MANTENER_DESPIERTO_MIN minutos (10) el servidor se pide a sí mismo /health para que Render no lo duerma.
- **Camino feliz:** En los registros de Render hay un pedido a /health cada 10 minutos y el primer pedido de la mañana no tarda como un arranque en frío.
- **Casos borde:**
  - El servidor recién arrancado: la primera vuelta espera los 10 minutos.
  - Sin la dirección pública configurada: no arranca el loop (y lo dice en el log).
- **Cómo intentar romperla:**
  - Mirar en la copia qué pasa si /health tarda más que la vuelta: no se acumulan pedidos.

### Los mails de los avisos (fondo)

`general.mails-de-avisos` · crítica alta · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_avisos_por_mail_loop` (app/main.py)
- **Quién:** Todas las personas con avisos por mail
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Una vuelta por minuto: manda por mail lo que llegó a la campanita a quien tiene prendidos los avisos.
- **Camino feliz:** Un aviso a una persona con los avisos prendidos le llega por mail en uno o dos minutos, una sola vez.
- **Casos borde:**
  - Una persona con los avisos apagados: no le llega nada.
  - Gmail rechaza un mail: queda para la próxima vuelta sin mandarlo dos veces.
- **Cómo intentar romperla:**
  - En la copia: muchos avisos de golpe (un mes de Redexpres abierto) no pasan el tope de 120 por hora.
- **Datos:** crea Mails a personas (por eso no se prueba en producción con avisos prendidos). · se limpia: Nada.

### Volver a probar las cadenas caídas (fondo)

`general.revision-de-cadenas` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/soporte/cadenas`
- **Trabajo de fondo:** `run_revision_de_cadenas_loop` (app/main.py)
- **Quién:** Quien busca precios y el Escuadrón (soporte de cadenas)
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Cada 15 minutos vuelve a probar las cadenas de la búsqueda en vivo que no contestaban; si una vuelve, la marca arreglada y avisa a quien quedó esperando.
- **Camino feliz:** Una cadena caída que vuelve aparece como «arreglada hace poco» en /soporte/cadenas en menos de 20 minutos.
- **Casos borde:**
  - Una cadena que contesta a medias (algunas sucursales).
  - El servidor se reinicia: la primera vuelta es a los 2 minutos.
- **Cómo intentar romperla:**
  - En la copia: simular una cadena que tarda mucho, la vuelta no se queda colgada.

### La historia al Drive cada noche (3:30)

`general.historia-al-drive` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_historia_loop` (app/main.py)
- **Quién:** Nadie la ve: la nota quien abre un aviso de precios viejo, el uso de IA de un período largo, la auditoría vieja, «El mes» de hace meses o el Excel de una lista finalizada
- **Permiso:** Ninguno (proceso del servidor)
- **Qué hace:** Lleva al Drive del Escuadrón lo que pasó la ventana de cada tabla que solo crece (avisos de precio 14 días, historial de precios 12 semanas, uso de IA 100 días, auditoría 180, corridas de la salud 120), un archivo por tabla y por mes, y lo borra de la base solo después de comprobar el archivo.
- **Camino feliz:** A la mañana, scripts/historia_al_drive.py (sin --aplicar) dice 0 filas por mover y la lista de un aviso de precios de hace un mes se abre igual que antes.
- **Casos borde:**
  - Una corrida que se corta después de subir y antes de borrar (la siguiente junta sin repetir).
  - El Drive caído: las pantallas muestran lo de la base y «lo anterior no está disponible ahora».
- **Cómo intentar romperla:**
  - Abrir la lista de un aviso de precios viejo con el Drive caído (tiene que decir el aviso, no dar un 500); dos mudanzas a la vez (el candado deja una).
- **Datos:** crea Archivos en el Drive del Escuadrón (Core Tienda/Historia). · se limpia: Nada (es la historia).


<a id="entrada"></a>

## La entrada: entrar, contraseñas, mundos, perfil y sesión

Noche: viernes.

### Entrar (/login)

`entrada.pantalla-login` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/login`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Ninguno (sin sesión)
- **Qué hace:** El formulario de entrada.
- **Camino feliz:** Abrir /login sin sesión: el formulario carga y el botón se habilita.
- **Casos borde:**
  - Mail con mayúsculas o espacios al principio y al final (tiene que entrar igual).
  - Abrir /login ya con sesión: no muestra el formulario, lleva adentro.
- **Cómo intentar romperla:**
  - Celular de 375 px: el panel izquierdo se oculta y queda el logo chico.

### Entrar con mail y contraseña

`entrada.entrar` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `entrar`

- **Dónde:** `/login`
- **API:** `POST /api/v1/auth/login` · `GET /api/v1/auth/me`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Sin sesión: cualquier cuenta activa (personas con mail; sucursales con el nombre del local)
- **Qué hace:** Entra con mail (o nombre del local) y contraseña, deja el pase (cookie y token) y manda a /mundos, a su inicio o al ?volver= del link. Deja user.login en la auditoría.
- **Camino feliz:** Con la cuenta de pruebas: escribir mail y clave, «Entrar» y llegar a /home o /mundos; GET /auth/me trae nombre, permisos y mundos. Si tarda más de 4 s aparece «despertando» (señal de Render lento o caído).
- **Casos borde:**
  - Mail con mayúsculas o espacios al final.
  - Clave de 500 caracteres.
  - Autocompletar del navegador (lee del DOM, no del estado).
- **Cómo intentar romperla:**
  - Clave mala: «Email o contraseña incorrectos» con «¿Olvidaste tu contraseña?» (401). Mail que no existe: mismo mensaje y mismo tiempo (no delata qué mails existen).
  - Cuenta desactivada con la clave correcta: 403 «Tu cuenta está desactivada».
  - Más de 10 intentos por minuto desde la misma IP: 429.
  - Enviar antes de que cargue la página: los datos nunca tienen que quedar en la barra de direcciones.
  - Doble Enter o doble clic; backend caído: tiene que decir «servidor caído», no «clave incorrecta».
  - Nunca probar el bloqueo con la cuenta de pruebas.
- **Datos:** crea Una fila user.login en la auditoría. · se limpia: Nada.

### Bloqueo por intentos fallidos

`entrada.bloqueo` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/auth/login`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Sin sesión
- **Qué hace:** Al quinto intento fallido la cuenta queda bloqueada 15 minutos (locked_until, no depende de la IP). Mientras tanto contesta lo mismo que una clave mala. El conteo es un solo UPDATE: 50 intentos en paralelo cuentan 50.
- **Camino feliz:** Solo en la copia, con una cuenta descartable: 5 claves malas, la sexta con la buena también da 401; a los 15 minutos (o tras «Resetear contraseña») entra.
- **Casos borde:**
  - El quinto intento justo cuando vence el bloqueo anterior.
  - Entrar bien con el cuarto intento: el contador vuelve a cero.
- **Cómo intentar romperla:**
  - 20 intentos en paralelo: tienen que contar todos.
  - Cambiar X-Forwarded-For en cada intento: el bloqueo por cuenta lo frena igual.
  - El mensaje no puede decir «bloqueada» (delataría que el mail existe).
  - Si la clave de la rutina está mal, en 5 corridas bloquea la cuenta de pruebas: la prueba corta al primer 401.
- **Datos:** crea failed_login_attempts y locked_until. · se limpia: Se limpian solos al vencer, al entrar bien o con «Resetear contraseña».

### Ver u ocultar la contraseña

`entrada.ojo` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/login, /reset-password, /perfil`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Ninguno (sin sesión)
- **Qué hace:** El botón del ojo muestra u oculta la contraseña escrita.
- **Camino feliz:** Escribir una clave, tocar el ojo y verla; tocar de nuevo y vuelve a puntos (aria-label «Mostrar/Ocultar contraseña»).
- **Casos borde:**
  - Clave con espacios y caracteres raros (ñ, tildes, emojis): se ve igual que se escribió.
  - Apretar el ojo y mandar el formulario: entra igual, no manda la clave a otro lado.
- **Cómo intentar romperla:**
  - Con teclado: Enter sobre el ojo no envía el formulario (es type=button). En reset-password cambia los dos campos a la vez. En el celular no tapa el texto.

### Volver al link después de entrar

`entrada.volver-al-link` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/login?volver=<ruta>, /mundos?volver=`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Ninguno (sin sesión); el destino pide su propio permiso
- **Qué hace:** Si la sesión venció o alguien abre un link del mail sin estar adentro, al entrar vuelve ahí. Solo acepta rutas internas.
- **Camino feliz:** Sin sesión, abrir /entregas?tarea=1: manda a /login?volver=…; al entrar abre esa tarjeta (o el tablero).
- **Casos borde:**
  - Un volver a una pantalla sin permiso: «No tenés acceso», sin romperse.
  - Usuario con varios mundos: pasa por /mundos y después vuelve.
- **Cómo intentar romperla:**
  - ?volver=https://otro-sitio.com, //otro.com, /\otro.com o /login (no puede redirigir afuera: open redirect).
  - Un volver de 3.000 caracteres o con caracteres de control (se ignora).

### Elegir el mundo (/mundos)

`entrada.mundos` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/mundos`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Sesión con más de un mundo; quien tiene uno solo nunca la ve
- **Qué hace:** Pantalla entera sin menú: una tarjeta por mundo. Lo elegido vale para toda la plataforma y queda recordado en el navegador.
- **Camino feliz:** Con dos mundos, ver «¿En qué mundo vas a trabajar?», tocar Tienda Inglesa y llegar al inicio; «Cambiar de mundo» vuelve acá.
- **Casos borde:**
  - Cuenta de un solo mundo que escribe /mundos a mano: va derecho a su inicio.
  - Cuenta externa: nunca elige mundo.
- **Cómo intentar romperla:**
  - Borrar el almacenamiento a mitad de camino; doble clic en una tarjeta; celular.
- **Datos:** crea El mundo elegido, en el navegador. · se limpia: Se borra al cerrar sesión.

### Olvidé mi contraseña (/forgot-password)

`entrada.olvide` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `link-vencido`

- **Dónde:** `/forgot-password`
- **API:** `POST /api/v1/auth/forgot-password`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Sin sesión
- **Qué hace:** Pide el mail y, si la cuenta existe y está activa, manda un link que vale 1 hora. Responde lo mismo exista o no. Tope: 3 links vivos por persona por hora y 5 pedidos por minuto por IP. Sale por Gmail.
- **Camino feliz:** La prueba diaria solo abre la pantalla (gratis). Una vez por semana como mucho: mandar el link a la cuenta de pruebas y ver que llega con link a producción.
- **Casos borde:**
  - Nombre de un local (no es un mail): 422.
  - Cuenta desactivada: no manda nada.
- **Cómo intentar romperla:**
  - Mail que no existe: mismo mensaje (no enumera). Pedirlo 4 veces: el cuarto no manda pero dice lo mismo.
  - Sin servicio de mail: 503. Gmail caído: 502. Doble clic.
  - El link del mail tiene que apuntar a producción, no a localhost.
- **Datos:** crea Una fila en password_reset_tokens y un mail real. · se limpia: Los tokens se barren solos al vencer.

### Restablecer la contraseña con el link (/reset-password)

`entrada.restablecer` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `link-vencido`

- **Dónde:** `/reset-password`
- **API:** `POST /api/v1/auth/reset-password`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Sin sesión, con el token del mail
- **Qué hace:** Pide la clave nueva dos veces (6 a 20), la guarda, cierra todas las sesiones, saca el bloqueo y el cambio obligatorio, borra los links y manda al login. Sin token o con uno vencido muestra la tarjeta «el link venció» con «Pedir otro link».
- **Camino feliz:** Gratis y sin efectos (prueba diaria): /reset-password sin token muestra la tarjeta de vencido. Cambiar la clave de verdad solo con una cuenta descartable en la copia.
- **Casos borde:**
  - Claves distintas en los dos campos: aviso sin llamar al servidor.
  - 5 o 21 caracteres: 422.
- **Cómo intentar romperla:**
  - Usar el mismo link dos veces; un link de más de una hora; token inventado, vacío, %00 o de 5.000 caracteres.
  - Pedir dos links y usar el primero después del segundo (mueren los dos). Más de 5 intentos por minuto: 429.
  - Nunca con la cuenta de pruebas: cambiaría la clave de las rutinas.
- **Datos:** crea Hash nuevo y auditoría user.password_reset. · se limpia: Nada.

### Cambio obligatorio de contraseña

`entrada.cambio-obligatorio` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/auth/change-password`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Sesión con must_change_password o clave de más de 60 días
- **Qué hace:** Hasta que la persona elige una clave propia, no se ve ninguna pantalla y el servidor contesta 403 PASSWORD_CHANGE_REQUIRED a todo salvo /auth/me y /auth/change-password. Quedan afuera las sucursales y las cuentas automáticas.
- **Camino feliz:** En la copia: crear una cuenta descartable, entrar con la clave del cartel, ver solo el formulario de cambio, cambiarla y seguir sin volver a entrar.
- **Casos borde:**
  - La clave nueva igual a la temporal o a la anterior: la rechaza con el motivo.
  - Cerrar la pestaña en el medio y volver: sigue pidiendo el cambio, no deja pasar.
- **Cómo intentar romperla:**
  - Llamar cualquier API antes de cambiarla: 403 PASSWORD_CHANGE_REQUIRED. Nueva igual a la actual: 400. Recargar en medio.
  - Si la cuenta de pruebas no es «Cuenta automática», queda trabada el primer día y cada 60 días: la prueba lo detecta y lo dice.
- **Datos:** crea Hash nuevo. · se limpia: Eliminar la cuenta descartable.

### Mi perfil (/perfil)

`entrada.perfil` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/perfil`
- **API:** `GET /api/v1/auth/me`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Cualquier sesión
- **Qué hace:** Nombre, mail, inicial y rol; el cambio de contraseña y los avisos por mail.
- **Camino feliz:** Abrir /perfil con la cuenta de pruebas: su nombre, su mail y su rol, sin errores.
- **Casos borde:**
  - Cuenta sin rol: no tiene que decir «undefined».
- **Cómo intentar romperla:**
  - Nombre muy largo; modo oscuro y celular.

### Mi perfil: cambiar mi contraseña

`entrada.cambiar-clave` · crítica media · funcion · sin IA · solo en la copia

- **Dónde:** `/perfil`
- **API:** `POST /api/v1/auth/change-password`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Cualquier sesión, salvo usuarios de sucursal (403)
- **Qué hace:** Con la actual y la nueva la cambia, cierra las demás sesiones, borra los links pendientes y devuelve un pase nuevo.
- **Camino feliz:** Solo con una cuenta descartable: cambiarla y seguir navegando sin que pida entrar.
- **Casos borde:**
  - La actual mal escrita: no cambia nada y no cierra las otras sesiones.
  - Cambiarla con otra pestaña abierta: la otra pide entrar de nuevo, sin perder lo escrito sin guardar más de lo inevitable.
- **Cómo intentar romperla:**
  - Actual mala: 400. Nueva igual: 400. 5 o 21 caracteres: 422. Más de 10 por minuto: 429.
  - Dos navegadores: cambiarla en uno echa al otro al próximo pedido.
  - Con el pase de un local: 403 «Los usuarios de sucursal no pueden cambiar su propia contraseña».
- **Datos:** crea Hash nuevo y auditoría user.password_change. · se limpia: Nada.

### Mi perfil: avisos por mail

`entrada.avisos-por-mail` · crítica baja · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `entrar`

- **Dónde:** `/perfil`
- **API:** `PATCH /api/v1/auth/me/preferencias`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Cualquier sesión
- **Qué hace:** Si está prendido, lo que llega a la campanita también llega por mail. La prueba de la mañana lo deja apagado para la cuenta de pruebas.
- **Camino feliz:** Tocar el interruptor, ver «Listo: los avisos quedan solo en la campanita», recargar y verlo apagado.
- **Casos borde:**
  - Apagarlo con avisos pendientes en la cola: no salen los que todavía no se mandaron.
  - Una cuenta sin mail válido (un local): el interruptor no rompe nada.
- **Cómo intentar romperla:**
  - Doble clic rápido; servidor caído (vuelve al estado anterior y avisa); avisosPorMail="sí" por la API (422).
- **Datos:** crea avisos_por_mail en la cuenta. · se limpia: La cuenta de pruebas lo deja apagado.

### Mi perfil: cambiar mi nombre

`entrada.mi-nombre` · crítica baja · funcion · sin IA · solo en la copia

- **Dónde:** `/perfil`
- **API:** `PATCH /api/v1/auth/me/nombre`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Cualquier sesión, salvo usuarios de sucursal (403)
- **Qué hace:** El lápiz al lado del nombre lo deja corregir (H-104); el nuevo se ve en el menú y en el panel de usuarios, y queda en la auditoría (user.update_name).
- **Camino feliz:** Solo con una cuenta descartable: tocar el lápiz, escribir otro nombre, Guardar, ver «Listo» y el nombre nuevo en el menú.
- **Casos borde:**
  - Solo espacios: no se guarda y dice «Escribí el nombre».
  - Cancelar: vuelve el nombre de antes, sin guardar nada.
- **Cómo intentar romperla:**
  - 256 letras: 422 «El nombre puede tener hasta 255 letras». Más de 10 por minuto: 429.
  - Con el pase de un local: 403 «El nombre de una sucursal es el del local…».
- **Datos:** crea full_name nuevo y auditoría user.update_name. · se limpia: Volver a poner el nombre de antes.

### Cerrar sesión

`entrada.cerrar-sesion` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/auth/logout`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Cualquier sesión
- **Qué hace:** Borra las cookies, olvida lo del navegador y hace que TODO pase emitido hasta ese momento deje de valer, en todos los dispositivos.
- **Camino feliz:** Tocar salir, llegar a /login; con Atrás no se ve nada protegido y /auth/me da 401.
- **Casos borde:**
  - Cerrar sesión con dos pestañas abiertas: la otra queda afuera al próximo pedido.
  - El pase viejo, guardado, después de cerrar sesión: el servidor contesta 401.
- **Cómo intentar romperla:**
  - Dos pestañas o dos dispositivos: cerrar en uno echa al otro (a propósito).
  - La prueba de humo nunca llama a logout: dejaría afuera a otra corrida con la misma cuenta.
- **Datos:** crea Auditoría user.logout. · se limpia: Nada.

### Sesión que vence y se renueva

`entrada.sesion` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `entrar`

- **API:** `POST /api/v1/auth/refresh`
- **Quién:** Todas las personas con cuenta
- **Permiso:** Cualquier sesión
- **Qué hace:** El pase dura 30 minutos y se renueva solo; la sesión entera dura como mucho 7 días. Para escribir (POST, PATCH, DELETE) el servidor exige el header Authorization, no la cookie (anti-CSRF).
- **Camino feliz:** Dejar una pantalla abierta más de 30 minutos y seguir usándola sin que pida entrar.
- **Casos borde:**
  - Dejar la pestaña abierta más de 30 minutos y escribir: renueva el pase sin perder lo escrito.
  - Pasados los 7 días: pide entrar de nuevo con un mensaje claro, no un error.
- **Cómo intentar romperla:**
  - POST con solo la cookie: 401 (la prueba manda siempre Bearer).
  - Refresh con un pase de acceso; refresh después de cambiar la clave o cerrar sesión en otro lado: 401.
  - Corridas de más de 30 minutos: tienen que renovar el pase o fallan solas.


<a id="admin"></a>

## Administración: usuarios, permisos, roles, auditoría y uso de IA

Noche: viernes.

### Administración (/admin)

`admin.pantalla` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/admin`
- **API:** `GET /api/v1/admin/users` · `GET /api/v1/admin/roles` · `GET /api/v1/admin/permissions` · `GET /api/v1/admin/agencias` · `GET /api/v1/admin/mundos`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.admin (o superadmin); sin eso, «No tenés acceso» y no llama a /admin
- **Qué hace:** Las cuentas en cinco grupos (Personas, Comerciales, Externas, Locales de Redexpres y de Tienda), con filtro por rol, último ingreso, estado y marcas.
- **Camino feliz:** La cuenta de pruebas no tiene platform.admin a propósito: tiene que ver «No tenés acceso al panel de administración» sin llamadas 403 sueltas (comprobación de seguridad).
- **Casos borde:**
  - Cuenta con platform.admin sin platform.users.manage: ve todo, pero cada cambio da 403 con su texto.
- **Cómo intentar romperla:**
  - Servidor caído: «No se pudo cargar». Celular: la tabla no desborda.

### Crear usuario del equipo

`admin.crear-usuario` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/admin/users`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Crea una cuenta con mail, nombre, clave inicial y rol; los permisos salen del rol. Queda con cambio obligatorio. Muestra el cartel con la clave.
- **Camino feliz:** En la copia: crear «Prueba Escuadrón <fecha>» con un mail inventado y rol Viewer, entrar con ella y eliminarla.
- **Casos borde:**
  - Un mail que ya existe (con otra combinación de mayúsculas): lo rechaza.
  - Crear sin rol: queda sin permisos y no rompe la lista.
- **Cómo intentar romperla:**
  - Mail repetido (409), inválido (422), clave de 5 o 21 (422), rol inexistente (404).
  - Un admin asigna Superadmin o permisos que no tiene: 403. Doble clic en Crear. Nombre con emojis, 300 caracteres o HTML.
- **Datos:** crea Usuario y auditoría admin.user.create. · se limpia: Eliminar la cuenta.

### Crear cuenta externa (agencia)

`admin.crear-externa` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/admin/users`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Cuenta de agencia: sin rol, con su empresa, calendario «No lo ve» y solo su tablero.
- **Camino feliz:** En la copia: crearla, verla en Externas, entrar y ver que solo ve su tablero (/admin y /precios dicen «No tenés acceso»). Eliminarla.
- **Casos borde:**
  - Una agencia nueva con el mismo nombre que otra con otra escritura (tildes, mayúsculas).
  - La externa entra y busca el calendario o la oficina: no los ve.
- **Cómo intentar romperla:**
  - Sin empresa, con rol, externa y comercial a la vez, externa automática: 422. Agencia escrita «publicis » frente a una existente.
- **Datos:** crea Usuario y auditoría. · se limpia: Eliminarla.

### Crear cuenta de comercial

`admin.crear-comercial` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/admin/users`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Cuenta del equipo marcada como comercial: sin rol, arranca en Mi competencia.
- **Camino feliz:** En la copia: crearla, verla en Comerciales, entrar y caer en Mi competencia.
- **Casos borde:**
  - Una comercial sin ninguna sección elegida todavía: Mi competencia vacía, no rota.
  - Pasarla después a cuenta del equipo común: no pierde su perfil.
- **Cómo intentar romperla:**
  - Comercial con rol, automática o externa: 422.
- **Datos:** crea Usuario. · se limpia: Eliminarla.

### Crear cuenta automática (clave fija)

`admin.crear-automatica` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/admin/users` · `PATCH /api/v1/admin/users/{id}/clave-fija`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** Solo el superadmin
- **Qué hace:** Para programas (la cuenta de agente de las rutinas, la de pruebas del Escuadrón): nunca le pide cambiar la clave. Solo el superadmin la toca después.
- **Camino feliz:** Ivan crea la cuenta de pruebas marcando «Cuenta automática»; la rutina entra y no ve el formulario de cambio de clave.
- **Casos borde:**
  - Crearla y entrar: nunca pide cambiar la clave, ni a los 60 días.
  - Alguien que no es superadmin intenta tocarla: no puede.
- **Cómo intentar romperla:**
  - Un admin no super manda clave_fija=true: 403. Automática y externa: 422. Un admin edita, resetea o elimina una automática: 403.
  - Sacarle «automática» a la cuenta de las rutinas o a la de pruebas deja las rutinas trabadas al día siguiente.
- **Datos:** crea Usuario. · se limpia: Solo el superadmin.

### Cartel de la contraseña y Copiar

`admin.cartel-clave` · crítica baja · funcion · sin IA · solo en la copia

- **Dónde:** `/admin`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Después de crear o resetear muestra la clave hasta cerrarlo, con «Copiar».
- **Camino feliz:** Crear o resetear, «Copiar», pegarla en el login y entrar.
- **Casos borde:**
  - Cerrar el cartel sin copiar: la clave no se vuelve a ver (hay que resetearla).
  - Copiar en un navegador sin permiso de portapapeles: avisa que no se pudo.
- **Cómo intentar romperla:**
  - Navegador sin portapapeles: avisa «No se copió» y la deja visible. Cerrar sin copiar (no se puede volver a ver).

### Asignar rol desde la fila

`admin.rol-de-la-fila` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/admin/users/{id}/role`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Cambia el rol y le vuelve a sembrar los permisos de ese rol (pisa los tildados a mano).
- **Camino feliz:** En la copia: pasar una cuenta descartable de Viewer a Usuario y ver que cambian sus permisos.
- **Casos borde:**
  - Cambiar al mismo rol que ya tiene: no pisa nada que no haga falta.
  - Un rol borrado mientras la lista estaba abierta: error claro, la fila no queda a medias.
- **Cómo intentar romperla:**
  - A una externa: 422. Asignar Superadmin siendo admin, cambiarse el propio o el de otro admin: 403. Rol borrado: 404.
- **Datos:** crea Rol y permisos. · se limpia: Volver al rol anterior.

### Editar nombre y mail

`admin.editar-nombre-mail` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/admin/users/{id}`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Cambia el nombre y el mail de una cuenta (a los locales no se les manda el mail).
- **Camino feliz:** En la copia: editar el nombre de una cuenta descartable y verlo en la lista.
- **Casos borde:**
  - El mail de otra persona: lo rechaza.
  - Nombre con tildes, ñ y apóstrofos (O'Neill): se guarda tal cual.
- **Cómo intentar romperla:**
  - Nombre vacío; mail ya usado (409) o inválido (422); mail a un local (422); editar a otro admin o a alguien con Clientes VIP siendo admin (403).
- **Datos:** crea El cambio. · se limpia: Volver a los valores anteriores.

### Editar permisos

`admin.permisos` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/admin/users/{id}/permissions`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Tilda o destilda cada permiso (agrupados por herramienta). Algunos solo los da el superadmin (Clientes VIP, Packaging, escuadron.contar, escuadron.probar, campañas, precios de la semana).
- **Camino feliz:** En la copia: darle rrss.view a una cuenta descartable, entrar y ver Validación de RRSS; sacárselo y ver «No tenés acceso».
- **Casos borde:**
  - Sacarle a una persona el último permiso de una herramienta mientras la usa: el próximo pedido da 403 con mensaje.
  - Un admin que no es superadmin intenta tildar un permiso de los solo a mano: no puede.
- **Cómo intentar romperla:**
  - Permiso inventado: 422. Uno que quien edita no tiene: 403. Viewer con un permiso que no es de ver: 422. Externa con permisos de gestión: 422. Editarse a sí mismo: 403.
  - Desfasaje pantalla/servidor: facturacion.manage sin facturacion.view deja entrar a /facturacion pero el tablero da 403.
- **Datos:** crea Permisos. · se limpia: Dejarlos como estaban.

### Editar mundos

`admin.mundos` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/admin/users/{id}/mundos`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** A qué mundos entra la persona. El último no se puede sacar.
- **Camino feliz:** En la copia: darle Redexpres a una cuenta descartable y ver la pantalla de elegir mundo.
- **Casos borde:**
  - Intentar sacar el último mundo: no deja.
  - Sacar Redexpres a quien tiene un local asignado: avisa qué pasa con su local.
- **Cómo intentar romperla:**
  - Sacar el último: 422. Mundo inventado: 422. Dar uno que quien edita no tiene: 403. A una agencia: 422.
- **Datos:** crea Mundos. · se limpia: Volver.

### Alcance del calendario

`admin.alcance` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/admin/users/{id}/alcance`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Hasta dónde ve el calendario: No lo ve, 1 mes, 3 meses o Todo.
- **Camino feliz:** En la copia: poner «1 mes» y ver el aviso de ventana arriba del calendario.
- **Casos borde:**
  - Pasar a «No lo ve» con la persona mirando el calendario: al recargar ya no lo ve.
  - Una acción que empieza justo en el borde del alcance (el día 30 de «1 mes»).
- **Cómo intentar romperla:**
  - Alcance inventado: 422. Dar más del propio o cambiarse el propio: 403.
- **Datos:** crea Alcance. · se limpia: Volver.

### Pasar a externa o cambiar de agencia

`admin.externa-o-agencia` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/admin/users/{id}/pase-de-agencia` · `PATCH /api/v1/admin/users/{id}/externo`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Marca o desmarca externa o cambia la agencia. Si es la única cuenta de una agencia con tarjetas, pregunta si se las lleva.
- **Camino feliz:** En la copia: marcar externa una cuenta sin tarjetas, verla en Externas, desmarcarla y eliminarla.
- **Casos borde:**
  - La única cuenta de una agencia con tarjetas abiertas: pregunta si se las lleva.
  - Volver a marcarla interna: deja de ver solo su tablero.
- **Cómo intentar romperla:**
  - El superadmin o un local como externa: 422. Externa sin empresa: 422. NO probar con agencias reales: mueve tarjetas de verdad.
- **Datos:** crea Empresa, tarjetas y plantillas que cambian de agencia. · se limpia: Difícil de deshacer: solo en la copia.

### Marcar comercial y cuenta automática

`admin.comercial-y-automatica` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/admin/users/{id}/comercial` · `PATCH /api/v1/admin/users/{id}/clave-fija`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** Comercial: platform.users.manage. Automática: solo el superadmin
- **Qué hace:** Marca o desmarca una cuenta como comercial o automática; si se le saca a una que ya entró, pregunta antes.
- **Camino feliz:** En la copia, como superadmin: poner y sacar «automática» a una cuenta descartable y ver la pregunta.
- **Casos borde:**
  - Sacarle «automática» a la cuenta de agente de las rutinas: pregunta antes (las rutinas dejarían de entrar).
  - Marcar comercial y automática a la vez.
- **Cómo intentar romperla:**
  - Admin no super cambia automática: 403. Superadmin, externa o local como automática: 422. Externa como comercial: 422.
- **Datos:** crea Las marcas. · se limpia: Volver.

### Resetear contraseña

`admin.resetear-clave` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/admin/users/{id}/reset-password`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Genera una clave temporal de 16, cierra las sesiones, saca el bloqueo y obliga a cambiarla (salvo locales).
- **Camino feliz:** En la copia: resetear una cuenta descartable, entrar con la clave del cartel y ver el cambio obligatorio.
- **Casos borde:**
  - Resetear la clave de alguien bloqueado: queda desbloqueado.
  - Resetear a un local: no le obliga a cambiarla.
- **Cómo intentar romperla:**
  - A otro admin, al superadmin, a alguien con Clientes VIP o a una automática siendo admin: 403.
  - Resetear la cuenta de pruebas por error deja las rutinas fallando al día siguiente.
- **Datos:** crea Hash nuevo y auditoría. · se limpia: Nada.

### Desactivar y reactivar

`admin.activar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/admin/users/{id}/activate`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Desactivar pregunta, deja a la persona afuera y ofrece «Deshacer» por 10 segundos.
- **Camino feliz:** En la copia: desactivar una cuenta descartable, tocar Deshacer y verla activa.
- **Casos borde:**
  - «Deshacer» a los 9 segundos: vuelve a estar activa sin que se haya cortado nada.
  - Desactivar a quien tiene la sesión abierta: el próximo pedido lo deja afuera.
- **Cómo intentar romperla:**
  - Desactivarse a sí mismo u otro admin siendo admin: 403. Con la sesión de la persona abierta: la saca.
- **Datos:** crea is_active y auditoría. · se limpia: Reactivar.

### Eliminar una cuenta o varias

`admin.eliminar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `DELETE /api/v1/admin/users/{id}` · `POST /api/v1/admin/users/eliminar`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage
- **Qué hace:** Borra la cuenta para siempre (avisos, agenda, listas y locales); lo que hizo queda sin su nombre. En lote, las que no se pueden quedan con su motivo.
- **Camino feliz:** Es la limpieza de toda prueba de Administración en la copia.
- **Casos borde:**
  - Eliminar en lote con una cuenta que no se puede (la propia): las otras se borran y esa queda con su motivo.
  - Lo que hizo la persona borrada (tarjetas, comentarios) se sigue viendo, sin su nombre.
- **Cómo intentar romperla:**
  - Eliminarse o al superadmin: 403. Alguien que aprueba entregas en curso: 409. Ya borrada: 404. 501 ids: 422. Más de 20 por minuto: 429.
- **Datos:** crea Auditoría admin.user.delete. · se limpia: Nada.

### Crear, editar y borrar roles

`admin.roles` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/admin/roles` · `PATCH /api/v1/admin/roles/{id}` · `DELETE /api/v1/admin/roles/{id}`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.users.manage; los del sistema solo el superadmin
- **Qué hace:** Roles con nombre, descripción y permisos. Los del sistema no se renombran ni se borran.
- **Camino feliz:** En la copia: crear «Prueba Escuadrón» con rrss.view, verlo y borrarlo.
- **Casos borde:**
  - Un rol con el mismo nombre que otro: lo rechaza.
  - Borrar un rol que tiene personas asignadas: dice qué pasa con ellas.
- **Cómo intentar romperla:**
  - Nombre repetido: 409. Permiso inventado: 422. Renombrar o borrar uno del sistema: 400. Borrar uno con usuarios asignados (no puede dar 500).
- **Datos:** crea Rol. · se limpia: Borrarlo.

### La actividad de una persona

`admin.actividad` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/admin/users/{id}/stats` · `GET /api/v1/admin/audit-log`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.admin
- **Qué hace:** Modal con el resumen de actividad y su auditoría.
- **Camino feliz:** Abrir la actividad de la cuenta de pruebas y ver su login de hoy.
- **Casos borde:**
  - Una persona sin ninguna actividad: el modal lo dice, no queda girando.
  - Una persona con miles de registros: pagina, no se cuelga.
- **Cómo intentar romperla:**
  - Usuario sin actividad o borrado (404). Escape cierra y el foco vuelve.

### Auditoría

`admin.auditoria` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/admin/audit-log`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.admin
- **Qué hace:** Lista paginada de todo lo registrado.
- **Camino feliz:** Ver las entradas de hoy y pasar de página.
- **Casos borde:**
  - Pedir una página más allá de la última: vacía con su mensaje.
  - Registros de una cuenta ya borrada: se ven sin nombre.
- **Cómo intentar romperla:**
  - offset gigante o negativo, limit 100000; detalles raros (null, JSON grande); rendimiento con decenas de miles de filas.

### Uso de IA

`admin.uso-de-ia` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/admin/ai-usage/summary`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** platform.admin
- **Qué hace:** El gasto de IA por período, por función y por persona. Ahí se controla lo que gasta la prueba de la mañana (a nombre de la cuenta de pruebas).
- **Camino feliz:** Abrir 7D y ver el gasto de hoy de la cuenta de pruebas.
- **Casos borde:**
  - Un período sin gasto: dice cero, no un error.
  - Un mes con mucho gasto de una sola persona (la cuenta de pruebas): se ve aparte y suma bien.
- **Cómo intentar romperla:**
  - Fechas invertidas o inválidas; user_id inexistente; cambiar rápido de período.

### Espacio de la base

`admin.espacio` · crítica media · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/admin/espacio`
- **Quién:** Ivan y los admins de la plataforma
- **Permiso:** Solo el superadmin
- **Qué hace:** Cuánto ocupa la base de Supabase (500 MB) y qué tablas la llenan.
- **Camino feliz:** Con el superadmin: el total y las tablas más grandes; alertar si pasa del 80 %.
- **Casos borde:**
  - La base cerca de los 500 MB: el aviso se ve en rojo.
  - Supabase tarda en contestar: un mensaje, no una pantalla rota.
- **Cómo intentar romperla:**
  - Con la cuenta de pruebas: 403 (va como «no se pudo probar», no como roto).

### Darle o sacarle Mini Fer a una persona (Administración → Uso de IA)

`admin.mini-fer` · crítica baja · funcion · sin IA · solo en la copia

- **Dónde:** `/admin`
- **API:** `GET /api/v1/mini-fer/duenas` · `PUT /api/v1/mini-fer/duenas/{id}` · `DELETE /api/v1/mini-fer/duenas/{id}`
- **Quién:** El superadmin
- **Permiso:** Superadmin
- **Qué hace:** Quién tiene Mini Fer en lugar de Don Tino. No le cambia ningún permiso; al sacárselo, lo que estaba por mandarse se descarta.
- **Camino feliz:** En la copia: darle Mini Fer a una cuenta de prueba, entrar con ella a /mini-fer y sacárselo.
- **Casos borde:**
  - Una cuenta externa o de agente: 422.
  - Un admin que no es superadmin: 403.
- **Cómo intentar romperla:**
  - Un id que no existe (404); sacárselo a quien no lo tiene (404).
- **Datos:** crea mini_fer_duenas y auditoría. · se limpia: Sacárselo.


<a id="calendario"></a>

## Calendario: acciones, piezas, avisos, headers y Retail Media

Noche: lunes.

### Calendario (/calendario)

`calendario.pantalla` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/calendario`
- **API:** `GET /api/v1/calendario/datos` · `GET /api/v1/calendario/personas`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.view y que su alcance deje ver el calendario (a una agencia arranca en «No lo ve»)
- **Qué hace:** Pinta primero la copia del navegador y enseguida trae lo del servidor. Cada 15 s, al volver a la pestaña y al enfocar la ventana pregunta con la revisión. Con varios mundos sin elegir manda a /mundos; sin mundos dice «Todavía no tenés ningún calendario asignado».
- **Camino feliz:** Entrar con la cuenta de pruebas (Tienda Inglesa): el esqueleto gris y en menos de 3 s el mes actual con Comercial, Envíos, Retail Media y Headers.
- **Casos borde:**
  - Usuario sin mundos o con varios sin elegir; localStorage con datos de otro mundo (no tiene que mostrarse ni un instante); alcance recortado.
- **Cómo intentar romperla:**
  - Corromper la clave del localStorage; ventana privada; cortar la red (la barra dice que está sin conexión y no hace como que guardó); pestaña escondida 10 minutos; celular a 360 px.
  - GET /calendario/datos de un mundo que no tiene: 403. Agencia sin alcance: la manda a su tablero.

### Barra de arriba: mundo, mes, vista, filtro y zoom

`calendario.barra-de-arriba` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/calendario`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.view (la vista «Equipo», calendario.tareas)
- **Qué hace:** Cambiar de mundo; mes anterior y siguiente (← →); «Hoy» (T); vistas Calendario, Lista y Equipo; filtro por parte; zoom (−, +, 0), «Que entre el mes entero» y pantalla completa. Se guarda en el navegador.
- **Camino feliz:** Ir al mes siguiente y volver con «Hoy»; pasar a Lista y volver; filtrar «Envíos»; «Que entre el mes entero» en 1366 px sin scroll horizontal.
- **Casos borde:**
  - De diciembre a enero; Redexpres no tiene Retail Media ni Headers; vista «Equipo» guardada en quien perdió calendario.tareas.
- **Cómo intentar romperla:**
  - ← → muy rápido; atajos mientras se escribe en un campo o con la ficha abierta; Ctrl+N y Ctrl+← no se roban; el navegador bloquea la pantalla completa; celular en vertical y horizontal.
- **Datos:** crea Nada en el servidor. · se limpia: Nada.

### Nueva acción (botón o tecla N)

`calendario.nueva-accion` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit
- **Qué hace:** El editor con nombre, fechas (pueden cruzar de mes) y color. Nace en «Sin categoría», en el primer renglón libre, y abre su ficha. El id lo pone el navegador: un reintento no la duplica.
- **Camino feliz:** En la copia: «ESCUADRÓN PRUEBA <fecha>», de hoy a 3 días → Guardar → se abre su ficha y otra pestaña la ve en menos de 20 s. Borrarla.
- **Casos borde:**
  - Un solo día; cruza de mes (una barra que se ve en los dos meses).
- **Cómo intentar romperla:**
  - Fin antes que inicio (422); más de 3 años (422); año 1999 o 2101 (422); nombre de 1001 caracteres (422) o solo espacios; emojis y comillas.
  - Doble clic en Guardar; tecla N con el foco en un campo; crear y en el mismo segundo ponerle categoría y tarea; sin conexión; sin calendario.edit por la API (403).
  - En producción avisa y lo ve todo el equipo: solo en la copia.
- **Datos:** crea Una fila en calendario_barras. · se limpia: DELETE /calendario/barras/{id} (queda en la auditoría).

### Crear desde una fila (comercial y Retail Media)

`calendario.crear-desde-fila` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit
- **Qué hace:** El + de cada fila o tocar un día vacío crea la acción en esa fila o slot, en ese día, sin abrir la ficha. Las filas «Ya no se usa» no ofrecen crear.
- **Camino feliz:** En la copia: tocar un día libre de «MEGA EVENTO» y uno de «HOME SLIDER (Retail Media)»; aparecen en su fila. Borrarlas.
- **Casos borde:**
  - Fila con todos los renglones ocupados ese día (renglón nuevo); último día del mes.
- **Cómo intentar romperla:**
  - Tocar dos veces muy rápido; en el celular, que el scroll no cree una acción sin querer; zoom al mínimo.
- **Datos:** crea Una barra por alta. · se limpia: DELETE /calendario/barras/{id}.

### Abrir la ficha de una acción

`calendario.ficha` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/calendario?accion=<id>`
- **API:** `GET /api/v1/calendario/ubicar/{barra_id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.view
- **Qué hace:** Clic en una barra, en la Lista, en un aviso o en Mis tareas abre la ficha lateral (abajo en el celular). Si es de otro mundo, pasa a ese mundo. Muestra categoría, semáforo, fechas, choques, la posición del header, tareas, avisos, fotos y piezas.
- **Camino feliz:** Abrir /calendario?accion=<id de una acción existente>: se abre en su mes y la dirección vuelve a /calendario. Cerrar con Esc.
- **Casos borde:**
  - Acción borrada: «Esa acción ya no está en el calendario». Otro mundo con y sin acceso. Alcance recortado.
- **Cómo intentar romperla:**
  - ?accion= de 5000 caracteres, con comillas o <script>; que otra persona la borre con la ficha abierta (404 y recarga); deslizar para cerrar mientras se escribe.

### Cambiar la categoría desde la cocarda

`calendario.cocarda` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/calendario/barras/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit (los demás la ven sin poder tocarla)
- **Qué hace:** Un select real con las filas del mundo (y la actual aunque esté retirada). La acción pasa a esa fila en el primer renglón libre.
- **Camino feliz:** En la copia: «Sin categoría» → «MEGA EVENTO»: la barra salta de fila y la cocarda queda negra con estrella.
- **Casos borde:**
  - Elegir una categoría retirada que tenía la acción: aparece en la lista y se puede mantener.
  - Cambiar la categoría a una fila llena: la acción cae en el primer renglón libre.
- **Cómo intentar romperla:**
  - Banda inventada de 201 caracteres (422); carril 501 o negativo (422); cambiar la categoría mientras otra persona cambia las fechas (quedan las dos cosas).
- **Datos:** crea Cambia la barra. · se limpia: Volverla a «Sin categoría».

### Editar nombre, fechas y color, y eliminar la acción

`calendario.editar-y-eliminar` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/calendario/barras/{id}` · `DELETE /api/v1/calendario/barras/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit
- **Qué hace:** Al mover las fechas, las tareas de plantilla no hechas se recalculan y los avisos se corren. Eliminar pide confirmación y se lleva tareas, piezas y avisos; con algo entregado, 409 y no ofrece borrar.
- **Camino feliz:** En la copia: renombrar y correr 7 días la acción de prueba (una tarea anclada se corre igual) → Eliminar → desaparece también de otra pestaña.
- **Casos borde:**
  - Tareas ya hechas (no se mueven); vencimiento cambiado a mano (queda fijo); una pieza entregada (409); editar desde el segundo mes.
- **Cómo intentar romperla:**
  - Eliminar y editar sin esperar (404); dos personas borrando a la vez; Esc a mitad (no guarda); DELETE de otro mundo (403 o 404).
- **Datos:** crea Cambia o borra. · se limpia: Lo hace la misma prueba.

### Copiar a otra fecha

`calendario.copiar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras/{id}/copiar`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit (las tareas, con calendario.tareas)
- **Qué hace:** Arranca en «Al año que viene» y corre el año del nombre. Copia piezas, tareas y avisos en una transacción; a cada responsable le llega un aviso.
- **Camino feliz:** En la copia: copiar la acción de prueba al año que viene, ver piezas y tareas en pendiente y borrar la copia.
- **Casos borde:**
  - Copiar al 29 de febrero de un año que no es bisiesto.
  - Copiar una acción cuyas tareas tienen un responsable que ya no está activo.
- **Cómo intentar romperla:**
  - Doble clic (no duplica); cortar la red y reintentar; año 2101 (422); copiar dos veces a la misma fecha (avisa el choque).
  - Copiar una acción real avisa a sus responsables: solo con la de prueba, en la copia.
- **Datos:** crea Una barra con sus piezas, tareas y avisos. · se limpia: Borrar la copia.

### Piezas del cronograma de la acción

`calendario.piezas` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras/{id}/piezas` · `PATCH /api/v1/calendario/piezas/{id}` · `DELETE /api/v1/calendario/piezas/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit para agregar, quitar y cambiar estado
- **Qué hace:** El catálogo por área (Web, Físico, Email, WhatsApp, Push). Cada pieza con su estado; las de envío con día y hora. «Header» baja la acción al header de la home.
- **Camino feliz:** En la copia: agregar «Email» con día y hora y «Header», ponerlo en publicado («1 de 2 publicadas») y quitar las dos.
- **Casos borde:**
  - Header en días con el header lleno (no entra y lo dice en rojo).
- **Cómo intentar romperla:**
  - Hora 24:00 o 9:7 (422); día fuera del rango; dos personas agregando la misma pieza; sin calendario.edit por la API (403).
- **Datos:** crea Filas en calendario_piezas. · se limpia: DELETE /calendario/piezas/{id}.

### Avisos de la acción

`calendario.avisos` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras/{id}/avisos` · `DELETE /api/v1/calendario/avisos/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit; una agencia no los ve
- **Qué hace:** Cuántos días antes (60 a 10), a quién y desde cuándo. Se guarda la anticipación: si la acción se corre, el aviso también. Sale a la campanita y por mail una sola vez.
- **Camino feliz:** En la copia: un aviso de 10 días antes para la cuenta de prueba de una acción que arranca en 3 días: sale enseguida y abre la ficha.
- **Casos borde:**
  - Correr la acción de fecha después de configurar el aviso: el aviso se corre con ella.
  - Un aviso que quedaría en el pasado (la acción empieza en 5 días y el aviso es de 10): qué hace.
- **Cómo intentar romperla:**
  - diasAntes 7 (422); sin nadie elegido; doble clic.
  - Elegir personas reales les manda un mail: solo en la copia.
- **Datos:** crea calendario_avisos y notificaciones. · se limpia: DELETE /calendario/avisos/{id}.

### Crear tarea en una acción (el pedido)

`calendario.crear-tarea` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras/{id}/tareas` · `GET /api/v1/calendario/tipos-de-tarea` · `GET /api/v1/calendario/tableros`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.tareas o calendario.pedidos (una agencia nunca)
- **Qué hace:** Qué se pide (con opciones por tipo), quién la hace (agencia, alguien de Tienda o de afuera), detalle, archivos, responsable y vence. Si es una pieza, nace su tarjeta en el tablero y le llega el aviso a quien la hace.
- **Camino feliz:** En la copia: «Banners» con una medida para alguien de Tienda, vence en 2 días: aparece en la ficha, en el tablero y en Mis tareas. Borrarla.
- **Casos borde:**
  - Dos tipos a la vez (dos tareas); agencia sin cuentas; asignar a quien no abre el mundo (422).
- **Cómo intentar romperla:**
  - Doble clic en Crear; título de 501 o detalle de 5001 (422); parentId (422); tarea en una barra de Retail Media (422); cerrar con el formulario a medias.
  - Elegir una agencia real le crea una tarjeta y un aviso: solo en la copia.
- **Datos:** crea calendario_tareas, calendario_entregas, adjuntos y avisos. · se limpia: DELETE /calendario/tareas/{id} (si no se entregó nada).

### Dictar o escribir el pedido y que la IA lo ordene

`calendario.dictado` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/ia/brief/ordenar`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.tareas, calendario.edit o calendario.pedidos
- **Qué hace:** El dictado del navegador (o escribir); la IA ordena el texto en los campos del tipo y dice qué falta. Tope 4000 caracteres, 10 por minuto, 60 s.
- **Camino feliz:** «Necesito cenefas para el Ciberlunes, 2x1 en vinos, del 28 al 30, 40 locales» → Ordenar → en menos de 20 s los campos y lo que falta.
- **Casos borde:**
  - 2 caracteres (422); 4001 caracteres (422 antes de pagar la IA); otro idioma; algo que no tiene nada que ver.
- **Cómo intentar romperla:**
  - Sin micrófono; 11 en un minuto (429); sin clave (503); IA lenta o caída (502 sin perder lo escrito); doble clic en Ordenar.
- **Datos:** crea Registro de uso de IA. · se limpia: Nada.

### Gestionar una tarea (el ⋯)

`calendario.gestionar-tarea` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/calendario/tareas/{id}` · `DELETE /api/v1/calendario/tareas/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.tareas (quien la tiene asignada solo mueve su estado)
- **Qué hace:** Editar o dictar el detalle, quién la hace, responsable, vence (si se cambia, queda fija), renombrar, darla por hecha, borrar con confirmación.
- **Camino feliz:** En la copia: cambiar el vencimiento, renombrar, darla por hecha, volver a abrir y borrar.
- **Casos borde:**
  - Cambiar el vence y después correr la acción: el vence queda fijo.
  - Asignar a una persona desactivada: no la ofrece.
- **Cómo intentar romperla:**
  - asignadoA y agencia juntos (422); nombre vacío o de 501 (422); borrar con entregas (409); PATCH de quien no la tiene ni gestiona (403); desde una agencia.
  - Reasignar a una persona real le manda aviso y mail: solo en la copia.
- **Datos:** crea Cambia la tarea y manda avisos. · se limpia: Volver o borrar.

### Tildar y mover el estado de las tareas en la ficha

`calendario.tildar-en-la-ficha` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/calendario/tareas/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** La persona asignada o quien tiene calendario.tareas
- **Qué hace:** La casilla pasa de pendiente a hecha; el selector, a en proceso. Una tarea de agencia no tiene casilla.
- **Camino feliz:** En la copia: tildar la tarea de prueba, ver «N de M hechas» y destildarla.
- **Casos borde:**
  - Tildar dos veces rápido: queda hecha una vez, sin dos avisos.
  - Una tarea de agencia no tiene casilla: el estado lo cambia el tablero.
- **Cómo intentar romperla:**
  - Tildar y destildar diez veces rápido (vale el último); sin conexión (vuelve atrás con aviso); estado «terminada» por la API (422).
- **Datos:** crea El estado. · se limpia: Destildar.

### Ordenar las tareas arrastrando

`calendario.ordenar-tareas` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `PUT /api/v1/calendario/barras/{id}/tareas/orden`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.tareas
- **Qué hace:** La manija ⋮⋮ con mouse, dedo o flechas; el orden es para todos.
- **Camino feliz:** En la copia: llevar la tercera arriba y recargar.
- **Casos borde:**
  - Ordenar con el teclado (flechas) en lugar del mouse.
  - Dos personas ordenando a la vez: gana la última, sin tareas duplicadas.
- **Cómo intentar romperla:**
  - ids de otra acción o repetidos; lista vacía (422); arrastrar haciendo scroll en el celular.
- **Datos:** crea El orden. · se limpia: Nada.

### Archivos del pedido de una tarea

`calendario.adjuntos-del-pedido` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/calendario/tareas/{id}/adjuntos` · `POST /api/v1/calendario/tareas/{id}/adjuntos` · `GET /api/v1/calendario/adjuntos/{id}` · `DELETE /api/v1/calendario/adjuntos/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** Ve quien ve la tarea; adjunta quien gestiona o quien la creó
- **Qué hace:** Hasta 5 archivos de 10 MB (Excel, CSV, PDF, Word, imágenes y ZIP), mirados por su contenido.
- **Camino feliz:** En la copia: adjuntar un Excel chico, bajarlo (es el mismo) y sacarlo.
- **Casos borde:**
  - Un sexto archivo o uno de más de 10 MB: lo rechaza con el motivo.
  - Un .exe renombrado a .pdf: lo mira por el contenido y lo rechaza.
- **Cómo intentar romperla:**
  - El sexto archivo; 10 MB + 1 byte; un .exe renombrado; un ZIP que no es ZIP; una agencia que intenta adjuntar o bajar uno ajeno (404); la base casi llena.
- **Datos:** crea calendario_adjuntos. · se limpia: DELETE /calendario/adjuntos/{id}.

### Productos de la acción (su Excel)

`calendario.productos-de-la-accion` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/calendario/barras/{id}/productos` · `PUT /api/v1/calendario/barras/{id}/productos` · `DELETE /api/v1/calendario/barras/{id}/productos`
- **Quién:** El equipo de promo y marca de Tienda Inglesa
- **Permiso:** Ve quien ve la acción y es del equipo (una agencia, no); sube y saca calendario.edit
- **Qué hace:** En la ficha de una acción comercial de Tienda Inglesa: subir el Excel con SKU, descripción, precio de oferta y precio regular (uno por acción; otro lo reemplaza), ver la lista y sacarla. Queda listo para cruzar por SKU con lo que compran los clientes VIP cuando lleguen los tickets.
- **Camino feliz:** En la copia: subir un Excel chico, ver la lista, reemplazarlo por otro y sacarlo.
- **Casos borde:**
  - Sin una de las columnas de precio o de descripción: se guarda y dice cuál falta.
  - SKU repetidos o filas sin SKU: dice cuántas.
- **Cómo intentar romperla:**
  - Un .xls o un .csv; un Excel sin columna SKU; más de 5 MB o de 5.000 productos; un Excel roto cuando ya había una lista (la de antes queda); una agencia que pide la lista (403).
- **Datos:** crea calendario_productos (una fila por acción) y audit_logs. · se limpia: DELETE /calendario/barras/{id}/productos.

### Plantillas de tareas

`calendario.plantillas` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PUT /api/v1/calendario/plantillas/{id}` · `DELETE /api/v1/calendario/plantillas/{id}` · `POST /api/v1/calendario/barras/{id}/plantilla`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.tareas
- **Qué hace:** Tareas con vencimiento relativo a la acción, por mundo y categoría. «Usar plantilla» crea sus tareas ancladas.
- **Camino feliz:** En la copia: «ESCUADRÓN PRUEBA» con 2 tareas, usarla en la acción de prueba, correr la acción y ver que se mueven; borrar todo.
- **Casos borde:**
  - Usar una plantilla en una acción que ya tiene esas tareas: no las duplica sin avisar.
  - Una plantilla de otro mundo o de una categoría retirada.
- **Cómo intentar romperla:**
  - Ancla de 366 días (422); usarla dos veces; nombre vacío; sin calendario.tareas (403).
- **Datos:** crea calendario_plantillas y sus tareas. · se limpia: Borrar la plantilla y las tareas.

### Cronograma de envíos y envíos sueltos

`calendario.envios` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.view para ver; calendario.edit para crear y cambiar
- **Qué hace:** Un carril por canal (Email, WhatsApp, Push). Los de las acciones salen de sus piezas; un envío suelto se crea con el + o tocando un día.
- **Camino feliz:** En la copia: un envío suelto en WhatsApp a las 10:00, ponerlo en aprobado y borrarlo.
- **Casos borde:**
  - Un envío suelto un día feriado o un domingo.
  - Muchos envíos el mismo día en el mismo canal: el carril no se pisa.
- **Cómo intentar romperla:**
  - Envío suelto de dos días por la API; hora 25:00 (422); doble toque en el celular; cambiar estado sin calendario.edit (403).
- **Datos:** crea Una barra de envío. · se limpia: DELETE /calendario/barras/{id}.

### Headers de la home

`calendario.headers` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/calendario (Headers)`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.view
- **Qué hace:** Cuántos banners hay en el header cada día (verde hasta 7, ámbar 8, rojo más). Retail Media cae en sus posiciones y cada acción con la pieza Header baja a la primera libre; si no hay lugar, avisa en rojo.
- **Camino feliz:** Abrir «Ver headers activos por fecha» y recorrer los días con las flechas.
- **Casos borde:**
  - Un día con 8 banners: ámbar; con 9: rojo.
  - Una acción con la pieza Header que dura un solo día.
- **Cómo intentar romperla:**
  - Un día con las 10 posiciones ocupadas y una más; RM que cruza de mes; zoom al mínimo y celular.

### Mover las posiciones de Retail Media

`calendario.posiciones-rm` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `PUT /api/v1/calendario/posiciones-rm/{clave}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.retail_media
- **Qué hace:** Qué posiciones del header tiene reservadas Retail Media ese mes; avisa a las demás personas con el permiso.
- **Camino feliz:** Solo en la copia (en producción avisa a gente real): pasar de 4, 5 y 6 a 5, 6 y 7 y volver.
- **Casos borde:**
  - Reservar una posición ya ocupada por una acción.
  - El cambio de mes: las reservas del mes siguiente arrancan vacías.
- **Cómo intentar romperla:**
  - Posiciones repetidas, menos o más de 3, 0 u 11; clave «2026-13» (422); sin el permiso (403).
- **Datos:** crea Las posiciones y avisos. · se limpia: Volver a 4, 5 y 6.

### Vista Lista

`calendario.lista` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/calendario (vista Lista)`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.view
- **Qué hace:** Las acciones como tarjetas en tres grupos (en curso, lo que viene, terminadas), pensada para el teléfono.
- **Camino feliz:** En el celular (390 px), pasar a Lista y abrir una tarjeta (la ficha sube desde abajo).
- **Casos borde:**
  - En el celular, con muchas acciones en curso: se puede bajar sin que se trabe.
  - Una acción sin fecha de fin.
- **Cómo intentar romperla:**
  - Nombres muy largos en 320 px; girar el celular con la ficha abierta; modo oscuro.

### Vista Equipo (carga por persona)

`calendario.equipo` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/calendario (vista Equipo)`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.tareas
- **Qué hace:** Tareas abiertas por persona por semana, con colores según la carga.
- **Camino feliz:** Pasar a Equipo y abrir una persona.
- **Casos borde:**
  - Una persona sin tareas: aparece en cero, no desaparece.
  - Una semana con una persona muy cargada: el color cambia.
- **Cómo intentar romperla:**
  - Mes futuro o pasado; nadie con tareas; 300 tareas en una semana.

### Mi agenda (Outlook o Google)

`calendario.mi-agenda` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/calendario/mi-agenda` · `PUT /api/v1/calendario/mi-agenda` · `DELETE /api/v1/calendario/mi-agenda` · `POST /api/v1/calendario/mi-agenda/actualizar`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.view; solo la ve su dueño
- **Qué hace:** Se pega el link ICS; se guarda cifrado y no vuelve al navegador. Una barra por día con eventos, en hora de Uruguay; se relee cada 15 minutos.
- **Camino feliz:** Solo con un link ICS de prueba: conectar, actualizar y desconectar.
- **Casos borde:**
  - Un link ICS roto o de otro sitio: avisa, no guarda.
  - Un evento que cruza la medianoche o de todo el día, en hora de Uruguay.
- **Cómo intentar romperla:**
  - Link http o que no es un calendario (422); más de 3000 eventos o 5 MB; link a localhost, 169.254.169.254 o 10.x (lo rechaza); más de 3 redirecciones; 11 en un minuto (429).
- **Datos:** crea Una fila de agenda por persona. · se limpia: «Desconectar».

### Redexpres: la tarea Lanzar y sus avisos

`calendario.redexpres-lanzar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/barras`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** calendario.edit en el mundo Redexpres
- **Qué hace:** Cada acción de Redexpres nace con la tarea Lanzar (60 días antes) y dos avisos a todo el equipo (60 y 30 días).
- **Camino feliz:** Solo en la copia: crear una acción a 90 días, ver Lanzar, correrla y borrarla.
- **Casos borde:**
  - Una acción de Redexpres que empieza en menos de 60 días: la tarea Lanzar vence en el pasado.
  - Correr la acción de fecha: Lanzar y sus avisos se corren.
- **Cómo intentar romperla:**
  - Una acción a menos de 30 días (los avisos salen ya, una vez); la fila BOMBAS (sin Lanzar); doble clic.
  - En producción avisa a todo Redexpres.
- **Datos:** crea La acción, Lanzar y avisos. · se limpia: Borrarla.

### Colocación (/colocacion)

`calendario.colocacion` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/colocacion`
- **API:** `GET /api/v1/colocacion/resumen` · `GET /api/v1/colocacion/acciones/{barra_id}` · `POST /api/v1/colocacion/acciones/{barra_id}` · `PATCH /api/v1/colocacion/pedidos/{id}` · `DELETE /api/v1/colocacion/pedidos/{id}` · `POST /api/v1/colocacion/locales/{id}/aprobar` · `POST /api/v1/colocacion/locales/{id}/devolver` · `GET /api/v1/colocacion/disponibles` · `GET /api/v1/colocacion/fotos/{id}`
- **Quién:** El equipo de promo y marca de Tienda Inglesa y de Redexpres, todos los días
- **Permiso:** Ver: colocacion.view; pedir, aprobar, devolver o cancelar: calendario.edit
- **Qué hace:** Cómo van las fotos de los locales por acción y cuáles están atrasados. Se piden fotos, se aprueban o se devuelven con un comentario que le llega al local.
- **Camino feliz:** En producción, solo mirar: abrir /colocacion y ver el resumen. En la copia: pedir, subir y aprobar.
- **Casos borde:**
  - Un local sin ninguna foto pedida.
  - Devolver una foto con un comentario largo con emojis.
- **Cómo intentar romperla:**
  - Fecha límite pasada (422); pedir dos veces (409); devolver sin foto (409); una acción borrada (404).
- **Datos:** crea Pedidos y fotos. · se limpia: Cancelar el pedido.

### Fotos para subir (el local)

`calendario.fotos-del-local` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/fotos`
- **API:** `GET /api/v1/colocacion/mis-fotos` · `POST /api/v1/colocacion/locales/{id}/fotos` · `DELETE /api/v1/colocacion/fotos/{id}`
- **Quién:** Los locales de Redexpres, desde el celular
- **Permiso:** Tener un local asignado
- **Qué hace:** El local ve qué fotos le pidieron, saca o elige la foto y la sube achicada (hasta 3 por pedido). Puede sacar una que no revisaron.
- **Camino feliz:** En la copia, con un pedido abierto: subir una foto desde el celular. En producción la cuenta de pruebas no tiene local: tiene que explicarlo sin romperse.
- **Casos borde:**
  - Una foto enorme del celular (12 MB, HEIC): se achica o avisa.
  - Subir sin conexión: avisa y no la da por subida.
- **Cómo intentar romperla:**
  - HEIC de iPhone, PNG de 30 MB, un PDF renombrado, una cuarta foto, subir sin red, 21 en un minuto (429), sacar una ya aprobada.
- **Datos:** crea colocacion_fotos (se purgan solas). · se limpia: Sacar la foto.

### Los avisos de las acciones (fondo)

`calendario.revision-de-avisos` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_calendario_avisos_loop` (app/main.py)
- **Quién:** El equipo que usa el calendario
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Cada 6 horas crea las notificaciones de los avisos de las acciones que tocan hoy (y apenas alguien configura uno o corre una acción).
- **Camino feliz:** Un aviso configurado para hoy llega a la campanita de las personas elegidas una sola vez.
- **Casos borde:**
  - Un aviso de una acción que se corrió de fecha: llega en la fecha nueva.
  - Dos servidores a la vez (un despliegue): el candado evita avisos dobles.
- **Cómo intentar romperla:**
  - En la copia: una acción con muchos avisos para el mismo día.
- **Datos:** crea Notificaciones a personas (en producción solo se mira). · se limpia: Nada.

### Purga de las fotos de colocación (fondo)

`calendario.purga-fotos-colocacion` · crítica baja · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_purga_colocacion_loop` (app/main.py)
- **Quién:** El equipo de colocación
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Una vez por día borra las fotos de colocación de más de COLOCACION_RETENCION_DIAS (30).
- **Camino feliz:** En /colocacion no aparecen fotos de más de 30 días y el Storage no crece.
- **Casos borde:**
  - Una foto justo en el borde de los 30 días.
  - Una foto devuelta y vuelta a subir: cuenta la fecha de la última.
- **Cómo intentar romperla:**
  - En la copia: miles de fotos viejas; la purga no traba el servidor.
- **Datos:** crea Nada. · se limpia: Borra las fotos viejas del Storage.


<a id="tareas"></a>

## Mis tareas

Noche: lunes.

### Mis tareas (/mis-tareas)

`tareas.pantalla` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/mis-tareas`
- **API:** `GET /api/v1/calendario/mis-tareas` · `GET /api/v1/calendario/mis-entregas`
- **Quién:** Cada persona del equipo, para ver lo que le toca
- **Permiso:** tareas.view
- **Qué hace:** Una fila por tarea en tres grupos: Te toca, Esperando a otros y Hechas; arriba cuántas pendientes, vencidas y de esta semana. Avisa si hay pendientes en otro mundo.
- **Camino feliz:** Entrar a /mis-tareas: en menos de 2 s la lista o «Todavía no te asignaron ninguna tarea».
- **Casos borde:**
  - Todo hecho; tareas vencidas; tareas fuera de su alcance (sin link); tareas en dos mundos.
- **Cómo intentar romperla:**
  - Que falle una de las dos listas: aviso «Probar de nuevo» y nunca «Estás al día»; sin conexión; 200 tareas; nombres de 500 caracteres en el celular.

### Tildar, cambiar el estado y deshacer

`tareas.tildar` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/calendario/tareas/{id}`
- **Quién:** Cada persona del equipo, para ver lo que le toca
- **Permiso:** tareas.view y ser quien la tiene asignada
- **Qué hace:** La casilla la marca hecha, pasa a Hechas con «Deshacer»; el selector la pone en pendiente o en proceso.
- **Camino feliz:** En la copia: tildar la tarea de prueba, «Deshacer», ponerla en proceso.
- **Casos borde:**
  - Tildar y «Deshacer» enseguida: vuelve a pendiente sin avisos de más.
  - Tildar una tarea que otra persona borró mientras tanto.
- **Cómo intentar romperla:**
  - Tildar y deshacer muy rápido; sin conexión; una tarea que otra persona borró (aviso y recarga); perder la asignación mientras tanto (403).
- **Datos:** crea El estado y un aviso a quien la creó. · se limpia: Volverla atrás.

### Abrir la tarjeta o la acción

`tareas.abrir` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/mis-tareas`
- **Quién:** Cada persona del equipo, para ver lo que le toca
- **Permiso:** tareas.view (la acción, además calendario.view y su alcance)
- **Qué hace:** El nombre abre la tarjeta encima de la lista; el nombre de la acción lleva a su ficha.
- **Camino feliz:** Abrir una tarjeta, cerrarla y saltar a la acción.
- **Casos borde:**
  - Abrir la tarjeta de una acción a la que ya no tiene alcance.
  - Una tarea sin acción (de la tarjeta suelta).
- **Cómo intentar romperla:**
  - Tarjeta borrada en el medio; «atrás» con la tarjeta abierta; girar el celular.


<a id="tablero"></a>

## Tablero de entregas (con la agencia)

Noche: lunes.

### Tablero (/entregas)

`tablero.pantalla` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/entregas`
- **API:** `GET /api/v1/calendario/entregas` · `GET /api/v1/calendario/tableros`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** tablero.view
- **Qué hace:** Cinco columnas estilo Trello (Ingresado, En proceso, Esperando feedback, Finalizado, Archivado), una pestaña por agencia. Pregunta cada 6 s si cambió algo. En el celular, una columna por vez.
- **Camino feliz:** Entrar a /entregas: en menos de 3 s las columnas.
- **Casos borde:**
  - Agencia sin tarjetas; 300 tarjetas en una columna; el cambio de día a medianoche.
- **Cómo intentar romperla:**
  - Cortar la red y volver; dejarlo abierto una hora (la sesión vence); 360 px; modo oscuro; sin tablero.view.

### Mover una tarjeta (arrastrar o «Mover a…»)

`tablero.mover` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/tareas/{id}/mover`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** tablero.view; a qué columna lo decide el servidor (puedo.mover)
- **Qué hace:** Arrastrar (o mantener apretada en el teléfono) o «Mover a…». A Esperando abre Entregar; de Esperando a En proceso pide qué cambiar; a Finalizado aprueba; a Archivado cancela.
- **Camino feliz:** En la copia: Ingresado → En proceso → Archivado (cancelar) → volver a Ingresado.
- **Casos borde:**
  - Mover a Finalizado sin haber aprobado todas las fases.
  - Arrastrar en el teléfono sin soltar sobre ninguna columna: vuelve a su lugar.
- **Cómo intentar romperla:**
  - Soltar en una columna no permitida; Esc a mitad del arrastre; dos tarjetas seguidas; sin conexión; una agencia a Finalizado (403).
  - Mover una tarjeta real avisa a la agencia: solo en la copia.
- **Datos:** crea La columna, decisiones y avisos. · se limpia: Llevarla de vuelta.

### Nueva tarjeta (sin acción del calendario)

`tablero.nueva-tarjeta` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/tarjetas`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** tablero.view y calendario.tareas o calendario.pedidos (la agencia nunca)
- **Qué hace:** El mismo formulario que Crear tarea, para algo que no es de una acción. Cuelga de la acción de sistema «sin-accion-<mundo>».
- **Camino feliz:** En la copia: «ESCUADRÓN PRUEBA tarjeta» con un PDF chico; aparece en Ingresado con «Sin acción»; borrarla.
- **Casos borde:**
  - Una tarjeta sin quién la hace.
  - Un nombre larguísimo o con emojis.
- **Cómo intentar romperla:**
  - Sin quién la hace; vence con ancla (422); doble clic; que falle la subida del archivo después de crearla.
- **Datos:** crea Tarea, entrega, adjuntos y avisos. · se limpia: DELETE /calendario/tareas/{id}.

### Buscar tarjetas

`tablero.buscar` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/calendario/entregas/buscar`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** tablero.view
- **Qué hace:** Busca por acción o nombre, también en lo archivado de hace más de 30 días. Una agencia busca solo lo suyo.
- **Camino feliz:** Buscar el nombre de una tarjeta conocida y abrirla.
- **Casos borde:**
  - Buscar algo archivado hace más de 30 días.
  - Una agencia que busca el nombre de una tarjeta de otra agencia: no la encuentra.
- **Cómo intentar romperla:**
  - Comillas, % y _; <script>; 2000 caracteres; escribir rápido (sin resultados viejos encima); una agencia buscando tarjetas ajenas.

### Ver más archivadas

`tablero.archivadas` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/calendario/entregas/archivadas`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** tablero.view
- **Qué hace:** Archivado trae de a 20 y «Ver más» suma las siguientes.
- **Camino feliz:** «Ver más» suma 20.
- **Casos borde:**
  - Muchas archivadas: «Ver más» varias veces sin repetir tarjetas.
  - Ninguna archivada: el botón no aparece.
- **Cómo intentar romperla:**
  - Doble clic (no repite tarjetas); que falle; la actualización de cada 6 s en el medio.

### Análisis de entregas (métricas)

`tablero.metricas` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/calendario/entregas/metricas`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** tablero.view, solo en Tienda Inglesa y nunca una agencia
- **Qué hace:** Rondas por fase, cuánto tarda cada agencia y cuántas piezas se pasan de fecha, por período.
- **Camino feliz:** Abrir el análisis y cambiar de 90 a 30 días.
- **Casos borde:**
  - Un período sin entregas: cero, no un error.
  - Una agencia borrada: sus números siguen, sin nombre.
- **Cómo intentar romperla:**
  - dias=6 o 731 (422); mundo Redexpres (403); cuenta de agencia (403).

### Abrir la tarjeta (la ficha)

`tablero.ficha` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/entregas?tarea=<id>`
- **API:** `GET /api/v1/calendario/tareas/{id}/entregas` · `POST /api/v1/calendario/tareas/{id}/avisos-leidos`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Quien ve la tarea; otra agencia recibe un 404 igual al de algo que no existe
- **Qué hace:** La misma ficha para el equipo y la agencia: lo que se pidió, los archivos, el historial de envíos, los comentarios y la acción principal (Entregar o Revisar).
- **Camino feliz:** Abrir /entregas?tarea=<id>: se abre; cerrarla devuelve /entregas.
- **Casos borde:**
  - Una tarjeta con muchos envíos y comentarios: carga sin trabarse.
  - Abrir la ficha desde un link viejo de una tarjeta borrada.
- **Cómo intentar romperla:**
  - Tarjeta borrada (404 «Esta tarea ya no existe»); ?tarea= inventado o con <script>; «atrás» varias veces; recargar en medio de una entrega.
- **Datos:** crea Marca avisos como leídos. · se limpia: Nada.

### Editar el pedido de la tarjeta (fases y quiénes aprueban)

`tablero.editar-pedido` · crítica media · funcion · usa IA · solo en la copia

- **API:** `PUT /api/v1/calendario/tareas/{id}/entregas` · `DELETE /api/v1/calendario/tareas/{id}/entregas`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** calendario.tareas
- **Qué hace:** Cambia el tipo, el brief (con dictado), las fases y la cadena de aprobadores (hasta 6, nunca una agencia).
- **Camino feliz:** En la copia: sumar la fase «Boceto» y un aprobador y verlo en «Lo que se pidió».
- **Casos borde:**
  - Poner una agencia como aprobadora: no deja.
  - Sacar una fase que ya tenía envíos.
- **Cómo intentar romperla:**
  - 7 aprobadores (422); una agencia como aprobadora (422); 101 fases (422); DELETE con algo entregado (409).
- **Datos:** crea La configuración. · se limpia: Volver.

### Editar la tarjeta sin acción

`tablero.editar-tarjeta-sin-accion` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/calendario/tareas/{id}`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** calendario.tareas
- **Qué hace:** Nombre, quién la hace, responsable y vence.
- **Camino feliz:** En la copia: cambiar nombre y vencimiento.
- **Casos borde:**
  - Un vence en el pasado.
  - Asignarla a una persona desactivada: no la ofrece.
- **Cómo intentar romperla:**
  - Agencia y persona a la vez (422); nombre vacío o de 501 (422); pasarla a una agencia real (le avisa).
- **Datos:** crea La tarea y avisos. · se limpia: Volver.

### Comentarios y actividad de la tarjeta

`tablero.comentarios` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/tareas/{id}/comentarios` · `POST /api/v1/calendario/tareas/{id}/comentarios/con-archivos` · `GET /api/v1/calendario/tareas/{id}/mencionables`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Quien ve la tarjeta
- **Qué hace:** Comentar, responder y mencionar con @; hasta 5 archivos. Les llega a la campanita a quienes la siguen. No se pueden borrar.
- **Camino feliz:** En la copia: comentar «Prueba del Escuadrón», responderlo con una imagen chica y mencionar a la cuenta de prueba.
- **Casos borde:**
  - Mencionar con @ a alguien que no puede ver la tarjeta.
  - Un comentario con 5 archivos y uno de más.
- **Cómo intentar romperla:**
  - Vacío sin archivo (422); 6 archivos (422); 5001 caracteres; <script> (se ve como texto); doble clic; 31 en un minuto (429); un .exe renombrado.
  - No se pueden borrar: nunca en producción.
- **Datos:** crea Comentarios y archivos. · se limpia: No hay forma de borrarlos.

### Historial de envíos (ver y bajar)

`tablero.historial-envios` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/calendario/entregas/imagenes/{id}` · `GET /api/v1/calendario/versiones/{id}/zip`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Quien ve la tarjeta
- **Qué hace:** Cada envío con sus imágenes, la nota, el link y el ZIP (por partes de 1 MB).
- **Camino feliz:** Abrir el historial de una tarjeta con un envío y bajar el ZIP.
- **Casos borde:**
  - Un ZIP grande que baja por partes: si se corta, se puede volver a bajar.
  - Un envío solo con link, sin imágenes.
- **Cómo intentar romperla:**
  - 11 ZIP en un minuto (429); cortar la red a mitad; el ZIP de otra agencia (404); imágenes purgadas (410).

### Mandar a aprobar (la agencia o quien hace la pieza)

`tablero.entregar` · crítica alta · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/calendario/tareas/{id}/versiones` · `GET /api/v1/calendario/nomenclatura`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Solo quien la hace
- **Qué hace:** Hasta 10 imágenes sueltas (2 MB cada una; con más, pide el ZIP), un ZIP de hasta 40 MB y/o un link, con la nota. Cada archivo sigue la nomenclatura (BANNER-HEADER-WEB_<acción>_<AAAA-MM>): el que no dice qué pieza es no sale hasta elegirla, la plataforma lo renombra y avisa si no mide lo que dice o va en otro formato. La tarjeta pasa a Esperando y la IA revisa la pieza en segundo plano.
- **Camino feliz:** En la copia: una imagen chica con la medida pedida → Mandar a aprobar → Esperando feedback.
- **Casos borde:**
  - Una imagen de más de 2 MB o un ZIP de más de 40 MB: lo rechaza con el motivo.
  - Entregar dos veces seguidas (doble clic): una sola versión.
  - Un archivo con un nombre cualquiera («Artboard 1.png»): no sale hasta elegir la pieza en «¿Qué pieza es?»; con la pieza elegida queda «BANNER-…_<acción>_<mes>» y así está en el ZIP guardado.
  - Un nombre con la nomenclatura que no mide lo que dice (BANNER-HEADER-WEB de 728×90): sale, avisado en palabras.
  - La guía «Nomenclatura» del tablero (GET /calendario/nomenclatura) la abren la agencia y el equipo.
- **Cómo intentar romperla:**
  - 11 imágenes sueltas (422: pide el ZIP); un ZIP bomba; un PDF de 11 páginas; un .exe renombrado; un ZIP con «../»; doble clic (yaExistia); cortar la red a mitad; fotos de 12 MP desde el celular.
  - Cada envío paga una revisión de IA y deja imágenes para siempre: nunca en producción.
- **Datos:** crea Versión, imágenes, ZIP y revisión de IA. · se limpia: No se borra: darla por hecha la archiva.

### Control previo de la IA antes de mandar

`tablero.control-previo` · crítica alta · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/calendario/tareas/{id}/control-previo`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Solo quien hace la tarea
- **Qué hace:** Antes de mandar, la IA mira si se hicieron los cambios pedidos y lo que encontró. Nunca traba.
- **Camino feliz:** En la copia: con un cambio pedido, «La IA está mirando…» y el veredicto.
- **Casos borde:**
  - La IA tarda o falla: deja mandar igual, con el aviso.
  - Una pieza sin cambios pedidos (la primera vuelta).
- **Cómo intentar romperla:**
  - Sin imágenes (no llama a la IA); 5 imágenes (422); 11 en un minuto (429); la IA que tarda 3 minutos (deja mandar sin esperar).
- **Datos:** crea La revisión guardada. · se limpia: Nada.

### Sumar archivos a la versión que espera revisión

`tablero.sumar-archivos` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/calendario/versiones/{id}/archivos`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Solo quien hace la tarea
- **Qué hace:** Si faltó algo, se suma a la versión actual mientras nadie la decidió.
- **Camino feliz:** En la copia: sumar una imagen chica y ver el comentario automático.
- **Casos borde:**
  - Sumar después de que alguien ya decidió: no deja.
  - Sumar el mismo archivo dos veces.
- **Cómo intentar romperla:**
  - Una versión que ya se empezó a aprobar (409); llegar a 5 imágenes (422); doble clic.
- **Datos:** crea Imágenes y otra revisión de IA. · se limpia: Nada.

### Revisar y decidir (imagen por imagen: aprobar o pedir cambios en cada una)

`tablero.revisar` · crítica alta · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/calendario/versiones/{id}/decision` · `GET /api/v1/calendario/versiones/{id}/revision-ia` · `PATCH /api/v1/calendario/versiones/{id}/revision-ia/{observacion_id}`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** El aprobador de turno (o calendario.tareas como respaldo); una agencia nunca
- **Qué hace:** El visor, lo que encontró la IA, las marcas, el comentario para la agencia y la nota interna (que la agencia nunca ve). Desde el 31/12/2026, imagen por imagen: cada archivo «Aprobada» o «Con cambios» y un solo botón que manda todo; lo aprobado pasa solo al envío siguiente.
- **Camino feliz:** En la copia: aprobar dos imágenes, marcar y pedir cambios en las otras, «Avanzar»; entregar solo las que tenían cambios (las aprobadas tienen que venir solas) y aprobar todo.
- **Casos borde:**
  - La nota interna: la agencia nunca la ve (mirarlo con la agencia de prueba).
  - Dos aprobadores decidiendo a la vez.
  - Mandar con imágenes sin revisar: pregunta antes; sin tocar ninguna, aprueba todo como siempre.
  - Lo que viene aprobado de antes no se marca sin «Reabrir».
- **Cómo intentar romperla:**
  - Decidir mientras la agencia vuelve a mandar (409); dos aprobadores a la vez; decisión inventada (422); una agencia (403); quien subió aprueba lo suyo (403); buscar la nota interna en lo que ve la agencia. Una marca sobre una imagen aprobada (422); un veredicto de otro envío (422); «Avanzar» con imágenes con cambios (422).
- **Datos:** crea Decisión, marcas, nota y avisos. · se limpia: Nada.

### La historia de una pieza (el reloj de cada imagen)

`tablero.historia-de-pieza` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/calendario/archivos/{id}/historial`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Quien ve la tarjeta
- **Qué hace:** Cada vez que se mandó esa pieza, con la fecha, quién la mandó, cómo quedó, sus marcas y lo que se le escribió; en secuencia o lado a lado.
- **Camino feliz:** Abrir una tarjeta con una pieza reemplazada y tocar «Historia».
- **Casos borde:**
  - Una pieza que siguió aprobada varias veces (sin volver a mandarse).
  - Un envío que la agencia reemplazó antes de que lo revisaran.
- **Cómo intentar romperla:**
  - La historia de un archivo de otra agencia (404); un id inventado (404).

### Lo aprobado en el Drive (el botón de la acción y de la tarjeta)

`tablero.lo-aprobado-en-el-drive` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/calendario/barras/{id}/aprobados` · `GET /api/v1/calendario/tareas/{id}/aprobados`
- **Quién:** El equipo de Tienda (promo, marca, quien aprueba); la agencia no
- **Permiso:** Ver el calendario (la acción) o la tarjeta; una cuenta externa recibe 403
- **Qué hace:** Al aprobar una imagen (o un envío entero, o al llevar la tarjeta a Finalizado), su original se guarda solo en «Materiales aprobados/<Acción> <año>/<Banners|RRSS|…>» del Drive del Escuadrón, con el nombre de la nomenclatura. «Ver lo aprobado en el Drive», en la ficha de la acción y en la tarjeta, abre esa carpeta (cualquiera con el link) y dice cuántos archivos hay, cuántos se están guardando y cuáles no tienen el original.
- **Camino feliz:** En la copia: aprobar una imagen de una tarjeta de prueba, abrir la ficha de su acción y tocar «Ver lo aprobado en el Drive»: la carpeta tiene la imagen en su subcarpeta.
- **Casos borde:**
  - Una pieza reabierta sigue en la carpeta hasta que se aprueba la que la reemplaza; ahí pasa a «Versiones anteriores».
  - Una imagen de antes de la 0143 (solo la vista previa): queda «sin el original» y el botón lo dice.
  - Dos tarjetas de la misma acción con el mismo nombre: la segunda lleva « (2)».
- **Cómo intentar romperla:**
  - Pedir el link con una cuenta de agencia (403); aprobar con el Drive caído (aprobar sale igual y se reintenta cada 10 minutos).
- **Datos:** crea Carpetas y copias en el Drive del Escuadrón (Materiales aprobados). · se limpia: Borrar a mano la carpeta de la acción de prueba en el Drive del Escuadrón.

### Lo aprobado al Drive (reintentos cada 10 minutos)

`tablero.aprobados-al-drive` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_aprobados_al_drive_loop` (app/main.py)
- **Quién:** Nadie la ve: la nota quien abre «Ver lo aprobado en el Drive» y ve «Guardando N en el Drive…» que no baja
- **Permiso:** Ninguno (proceso del servidor)
- **Qué hace:** Lo aprobado queda anotado con la decisión y se guarda en el Drive apenas se contesta; esta vuelta (a los 2 minutos de arrancar y cada 10) reintenta lo que no pasó (el Drive caído, un reinicio en medio), con esperas de 5, 10, 20… minutos y hasta 8 intentos.
- **Camino feliz:** A la mañana, scripts/aprobados_al_drive.py (sin --aplicar) dice 0 archivos por guardar y ningún fallido.
- **Casos borde:**
  - La carpeta de la acción borrada a mano (se vuelve a crear).
  - Lo de antes que quedó a medias (copiado y sin pasar lo viejo a «Versiones anteriores»): sigue desde ahí.
- **Cómo intentar romperla:**
  - Aprobar dos tarjetas de la misma acción casi a la vez (de a una en todo el proceso: la carpeta se crea una sola vez).
- **Datos:** crea Carpetas y copias en el Drive del Escuadrón (Materiales aprobados). · se limpia: Nada (es lo aprobado).

### Reabrir una pieza aprobada para otro cambio

`tablero.reabrir` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/calendario/tareas/{id}/devolver`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Quien aprueba o calendario.tareas; una agencia nunca
- **Qué hace:** Abre una fase nueva al final con lo que hay que cambiar y avisa a quien la hace.
- **Camino feliz:** En la copia: reabrir una tarjeta finalizada con «Cambiar el fondo».
- **Casos borde:**
  - Reabrir una pieza archivada.
  - Reabrir dos veces seguidas: una sola fase nueva.
- **Cómo intentar romperla:**
  - Una que no está aprobada (409); texto vacío (422); doble clic; cuenta de agencia (403).
- **Datos:** crea Una fase y avisos. · se limpia: Nada.

### La agencia: entrar y trabajar en su tablero

`tablero.la-agencia` · crítica alta · funcion · usa IA · solo en la copia

- **Dónde:** `/entregas (cuenta externa)`
- **Quién:** El equipo de Tienda y las agencias externas (Publicis, Another Monday, Diseñadores)
- **Permiso:** Cuenta externa: como mucho calendario.view, tareas.view y tablero.view
- **Qué hace:** Entra directo a «Mi tablero» con sus tarjetas. No ve avisos internos, notas internas, la revisión de la IA del aprobador ni mails de nadie. Cualquier otra ruta da 403; algo de otra agencia, 404.
- **Camino feliz:** En la copia con la agencia de prueba: ve solo su tarjeta, entrega y comenta.
- **Casos borde:**
  - La agencia abre un link de una tarjeta de otra agencia: no la ve.
  - La agencia entra al calendario o a la oficina por la URL: no tiene acceso.
- **Cómo intentar romperla:**
  - Escribir /precios, /admin, /escuadron a mano (la manda a su tablero) y llamar esas APIs (403); pedir la tarjeta de otra agencia (404); buscar mails o la nota interna en los JSON.
- **Datos:** crea Envíos y comentarios. · se limpia: Nada.

### Archivado automático de las tarjetas (fondo)

`tablero.archivado-automatico` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/calendario/entregas/archivadas`
- **Trabajo de fondo:** `run_pasada_diaria_entregas` (app/main.py)
- **Quién:** El equipo y las agencias que usan el tablero
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Una pasada al arrancar y una por día: pasa a Archivado las tarjetas finalizadas hace ARCHIVAR_TARJETAS_DIAS.
- **Camino feliz:** Una tarjeta finalizada hace más de esos días aparece en Archivado y no en Finalizado.
- **Casos borde:**
  - Una tarjeta reabierta después de finalizada: no se archiva.
  - El servidor se reinicia: la pasada al arrancar no archiva dos veces.
- **Cómo intentar romperla:**
  - En la copia: muchas tarjetas finalizadas el mismo día.


<a id="packaging"></a>

## Packaging: pedido y tablero

Noche: lunes.

### Packaging · nuevo pedido (/packaging/pedido)

`packaging.pedido-pantalla` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/packaging/pedido`
- **Quién:** El equipo de packaging de Tienda Inglesa (sin ayudante con IA, por decisión de Ivan del 17/12)
- **Permiso:** Ver: packaging.pedido.view; crear: packaging.pedido.create
- **Qué hace:** Formulario con marca y producto (por separado), tipo de trabajo, manual (el premium, solo si la marca es TI), troquel y legales (texto y/o archivos adjuntos, nada obligatorio), octógonos, EAN y referencias. Sin packaging.pedido.create se ve bloqueado con un aviso.
- **Camino feliz:** Abrir la pantalla: el formulario carga (con la cuenta de pruebas, bloqueado y con el aviso, porque no crea).
- **Casos borde:**
  - Sin packaging.pedido.create: se ve bloqueado con el motivo, no roto.
  - Un EAN mal escrito (letras, 12 dígitos).
- **Cómo intentar romperla:**
  - Celular; modo oscuro.

### Packaging · crear un pedido

`packaging.crear-pedido` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/packaging/solicitudes`
- **Quién:** El equipo de packaging de Tienda Inglesa (sin ayudante con IA, por decisión de Ivan del 17/12)
- **Permiso:** packaging.pedido.create
- **Qué hace:** Crea el pedido con su marca (texto libre: TI, VDS…) y su producto, en la etapa «Diseño», o en «Legales» si el tipo de trabajo es «Ajustar legales» (29/12/2026). El manual premium aparece solo si la marca es TI. NO se puede borrar.
- **Camino feliz:** En la copia: completar lo obligatorio, «Crear pedido», y verlo en Diseño en menos de 2 s. Llamarlo «[PRUEBA Escuadrón] …» y dejarlo en Finalizados.
- **Casos borde:**
  - «Otros» sin detalle; octógonos tildado sin cantidad.
  - «Ajustar legales»: arranca en Legales, no en Diseño.
  - Marca «Tienda Inglesa», «ti» o «T.I.»: aparece «Manual premium»; marca VDS: solo el básico, y si estaba en premium vuelve a básico.
- **Cómo intentar romperla:**
  - Producto o marca solo con espacios; premium con una marca que no es TI por la API (422); octógonos 0, −1 o 3000000000 (¿500 por desbordar el entero?); EAN con letras; legales de 5001; doble clic en Crear; salir con datos escritos (se pierden sin aviso).
- **Datos:** crea Una fila en packaging_solicitudes. · se limpia: No se puede borrar: dejarlo en Finalizados.

### Packaging · tablero (/packaging/tablero)

`packaging.tablero` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/packaging/tablero`
- **API:** `GET /api/v1/packaging/solicitudes`
- **Quién:** El equipo de packaging de Tienda Inglesa (sin ayudante con IA, por decisión de Ivan del 17/12)
- **Permiso:** packaging.tablero.view
- **Qué hace:** Los pedidos por etapa (Diseño, Legales, MIA, Pendiente de validación, A proveedor, INGS, Finalizados), con quién tiene cada uno y, para quien coordina, cuántas entregas esperan su aprobación. Pregunta cada 6 s.
- **Camino feliz:** Abrir el tablero: las columnas en menos de 2 s; abrir una ficha y cerrarla con Esc.
- **Casos borde:**
  - Un pedido sin nadie asignado.
  - Pregunta cada 6 s: con la pestaña de fondo no se dispara de más.
- **Cómo intentar romperla:**
  - Sin el permiso: «No tenés permiso». 500 pedidos; la pestaña horas en segundo plano; celular; modo oscuro.

### Packaging · mover, asignar, editar y borrar un pedido

`packaging.mover-asignar-editar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/packaging/solicitudes/{id}` · `DELETE /api/v1/packaging/solicitudes/{id}` · `GET /api/v1/packaging/usuarios`
- **Quién:** El equipo de packaging de Tienda Inglesa (sin ayudante con IA, por decisión de Ivan del 17/12)
- **Permiso:** packaging.tablero.manage
- **Qué hace:** Cambia la etapa (arrastrar, «Mover», el menú del pedido o la columna de la ficha), lo asigna a una persona activa del equipo, corrige sus datos o lo borra. El menú del pedido sale con clic derecho en la tarjeta, manteniéndola apretada en el celular o con «⋯»: Abrir, Mover a, Asignar a, Copiar link del pedido y Borrar (quien no coordina ve Abrir y Copiar link). Borrar pregunta antes y se lleva el pedido, sus entregas y sus archivos (también del Storage); si el Storage falla no se borra nada. Mover, asignar y editar no quedan en audit_logs; borrar sí (packaging.borrar).
- **Camino feliz:** En la copia: mover el pedido de prueba de Diseño a Legales y a Finalizados; asignárselo y quitarlo; copiar su link y abrirlo; crear otro pedido de prueba con un archivo y borrarlo desde el menú.
- **Casos borde:**
  - Asignar a una persona desactivada: no la ofrece.
  - Mover dos veces rápido: queda en la última etapa, sin saltos.
  - El menú en la columna de la derecha o abajo de todo: abre hacia la izquierda o hacia arriba, sin cortarse.
  - Borrar sin el permiso de coordinar: 403 y no se borra nada; un pedido que ya no está: 404.
  - Borrar con el Storage caído o sin su clave: 502 o 503 y el pedido queda entero; el segundo intento termina.
- **Cómo intentar romperla:**
  - Soltar en la misma columna; moverlo dos veces rápido; dos personas a la vez; estado inventado o null (422); asignar a un inactivo, externo o inexistente (400); id 0 (422); producto vacío (¿el error se ve o sale «[object Object]»?); el menú con el teclado (flechas, Enter, Esc) y en el celular manteniendo apretado; borrar dos veces el mismo pedido; borrar mientras otra persona le sube un archivo.
- **Datos:** crea La etapa, la asignación o los datos; borrar saca el pedido, sus entregas y sus archivos (base y Storage) y deja una fila en audit_logs. · se limpia: Volverlo atrás; para borrar, usar un pedido de prueba creado para eso.

### Packaging · archivos del pedido y entregas de cada área

`packaging.archivos-y-entregas` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/packaging/solicitudes/{id}/ficha` · `POST /api/v1/packaging/solicitudes/{id}/archivos` · `DELETE /api/v1/packaging/archivos/{id}` · `GET /api/v1/packaging/archivos/{id}/enlace` · `GET /api/v1/packaging/descarga` · `POST /api/v1/packaging/solicitudes/{id}/entregas` · `POST /api/v1/packaging/entregas/{id}/revision`
- **Quién:** El equipo de packaging de Tienda Inglesa (sin ayudante con IA, por decisión de Ivan del 17/12)
- **Permiso:** Ver la ficha, bajar y entregar: packaging.tablero.view; adjuntar al pedido: quien lo pidió (packaging.pedido.create) o packaging.tablero.manage; comentar (sin aprobación) y aprobar o rechazar entregas: packaging.tablero.manage
- **Qué hace:** Adjuntar archivos al troquel y a la información legal del pedido (no obligatorio; los ve todo el tablero) y, en la ficha, que cada área suba su entrega (archivos y comentario). Hasta que quien coordina la aprueba, la ven solo quien la subió y quien coordina; aprobada, todo el tablero. Lo que manda quien coordina es un comentario («Comentar»): no se aprueba, lo ve todo el tablero y les avisa en la campanita a los del pedido. Los archivos van al Storage (bucket privado packaging-archivos) y se bajan con un link firmado de 10 minutos.
- **Camino feliz:** En la copia: en el pedido de prueba, adjuntar un PDF al troquel; con otra cuenta del tablero, entregar un comentario con un PNG; con la que coordina, ver «1 entrega para aprobar», rechazarla con motivo y después aprobarla; con la que coordina, comentar «Cambiar el verde» y ver que en el historial no dice «Aprobada» y que a Diseño le llega «comentó en el pedido» a la campanita; bajar el archivo.
- **Casos borde:**
  - Una entrega pendiente o rechazada: la otra área no la ve ni baja su archivo (404); quien la subió ve el motivo.
  - Lo que manda quien coordina es un comentario: sin «Aprobada» en el historial (tampoco los de antes del 31/12, que quedaban aprobados por ella misma), no se puede aprobar ni rechazar (400) y el aviso dice «comentó en el pedido», solo en la campanita, a los del pedido que entran al tablero.
  - Sin la clave del Storage en el servidor: 503 con qué hacer, no un 500.
- **Cómo intentar romperla:**
  - Un archivo de 26 MB (422); un .exe renombrado a .pdf (422); un .svg (no va); 11 archivos juntos; rechazar sin motivo (422); una etapa inventada (422); sacar un archivo de una entrega (400); el link firmado después de 10 minutos; el celular y Safari al bajar.
- **Datos:** crea Filas en packaging_archivos y packaging_entregas, y los archivos en el bucket packaging-archivos del Storage. · se limpia: Los archivos del pedido se sacan con la papelera; las entregas quedan en el historial del pedido de prueba.

### Packaging · manual de marca del pedido (básico y premium)

`packaging.manuales-de-marca` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/packaging/manuales` · `GET /api/v1/packaging/manuales/{tipo}/enlace` · `PUT /api/v1/packaging/manuales/{tipo}`
- **Quién:** El equipo de packaging de Tienda Inglesa (sin ayudante con IA, por decisión de Ivan del 17/12)
- **Permiso:** Ver y abrir: cualquiera de Packaging (packaging.pedido.view, packaging.tablero.view, packaging.pedido.create o packaging.tablero.manage); subir o reemplazar: packaging.tablero.manage
- **Qué hace:** En la ficha del pedido y en «Nuevo pedido», debajo del manual elegido: si el pedido es de TI con manual premium (o eligió el básico) y ese manual está cargado, el enlace «Manual de marca premium (PDF)», que lo abre con un link firmado de 10 minutos. Si no está, no se muestra nada; quien coordina ve «Subir el manual…» y, si ya está, «Reemplazar». Un PDF por tipo en el bucket privado packaging-archivos (manuales/<tipo>/…): reemplazarlo lo pisa. Subirlo queda en audit_logs (packaging.manual).
- **Camino feliz:** En la copia: con la cuenta que coordina, abrir un pedido de TI con manual premium, subir un PDF con «Subir el manual de marca premium (PDF)»; con una cuenta que solo pide, ver el enlace en «Nuevo pedido» (marca TI, manual premium) y abrirlo.
- **Casos borde:**
  - Sin el manual cargado: no se muestra nada (ni un enlace roto); el link da 404 con qué pasa.
  - Un pedido premium de otra marca (o de antes, sin marca): no muestra el premium.
  - Sin la clave del Storage: 503; con el Storage caído: 502 sin mostrar su dirección.
- **Cómo intentar romperla:**
  - Subir un .ai, un .png o un .exe renombrado a .pdf (422); uno de 26 MB (422); dos PDF juntos; un tipo inventado (422); subir sin el permiso de coordinar (403); reemplazarlo y abrirlo enseguida desde otra cuenta; el link después de 10 minutos; Safari y el celular al abrirlo.
- **Datos:** crea El PDF en el bucket packaging-archivos (manuales/<tipo>/…) y una fila en audit_logs. Nada en las tablas de Packaging. · se limpia: Nada: en la copia se puede volver a subir encima; en producción el manual es el de verdad (no se borra).


<a id="redexpres"></a>

## Redexpres: la planilla de pedidos y Mi pedido

Noche: miércoles.

### Planilla de pedidos de Redexpres · ver el mes (/redexpres/planilla)

`redexpres.planilla` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/redexpres/planilla`
- **API:** `GET /api/v1/redexpres/meses` · `GET /api/v1/redexpres/planilla/{year}/{month}` · `GET /api/v1/redexpres/estructura/{year}/{month}`
- **Quién:** Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular)
- **Permiso:** redexpres.view o redexpres.manage, en el mundo Redexpres
- **Qué hace:** La tabla de los 60 locales del mes con sus columnas, notas y estado, y «N de 60 confirmados». Buscador de local y «Solo mi local / Ver todos».
- **Camino feliz:** Solo mirar: abrir el último mes, ver las 60 filas y buscar «EXPRES 1».
- **Casos borde:**
  - Ningún mes abierto; un mes con una columna sacada; nombres con Ñ (MAROÑAS, RAÑA) al buscar.
- **Cómo intentar romperla:**
  - Mes 13 o año 1999 por la API; 360 px (scroll dentro de la tabla, no de la página); modo oscuro; una agencia (403).

### Planilla · abrir un mes nuevo

`redexpres.abrir-mes` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/redexpres/meses`
- **Quién:** Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular)
- **Permiso:** redexpres.manage
- **Qué hace:** Crea las 60 filas, copia la planilla del mes anterior y avisa a cada local (campanita y mail). No se puede deshacer.
- **Camino feliz:** Solo en la copia: abrir el mes siguiente y ver las 60 filas y los avisos.
- **Casos borde:**
  - Abrir un mes que ya está abierto: no lo duplica.
  - Abrir el primer mes del año (copia diciembre del año anterior).
- **Cómo intentar romperla:**
  - El mismo mes dos veces (409); año 2023 o mes 13 (400); doble clic (no manda los avisos dos veces); year «abc» (¿500?).
  - En producción avisa a los 60 locales: nunca en la prueba de humo.
- **Datos:** crea 60 filas, estructura y avisos. · se limpia: No se puede borrar un mes.

### Planilla · editar los grupos y columnas del mes

`redexpres.editar-planilla` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PUT /api/v1/redexpres/estructura/{year}/{month}`
- **Quién:** Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular)
- **Permiso:** redexpres.manage
- **Qué hace:** Agregar, renombrar, mover o sacar grupos y columnas y cambiar los topes del mes. Sacar una columna no borra lo cargado.
- **Camino feliz:** En la copia: agregar «Prueba» con tope 5, verla en Mi pedido y sacarla.
- **Casos borde:**
  - Sacar una columna con datos cargados: no los borra.
  - Dos grupos con el mismo nombre.
- **Cómo intentar romperla:**
  - Tope negativo, vacío o 1e12; dos columnas con la misma clave; nombre de 500; estructura vacía; dos gestores a la vez (gana el último).
- **Datos:** crea La estructura del mes. · se limpia: Volver a la de antes.

### Planilla y Mi pedido · cargar cantidades

`redexpres.cargar-cantidades` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/redexpres/planilla/{year}/{month}/{local}`
- **Quién:** Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular)
- **Permiso:** El gestor (redexpres.manage o superusuario) en cualquier local; el local asignado, solo en el suyo
- **Qué hace:** Se guarda solo a los 800 ms de dejar de escribir. Enteros desde 0 sin pasar el tope. Hojas Amarillas y Notas son texto. Un pedido confirmado no se cambia (409).
- **Camino feliz:** En la copia: escribir 12 en una casilla con tope 20, ver «Guardado» y recargar; escribir 25 y ver que queda en 20 con el aviso.
- **Casos borde:**
  - «Reintentar» sin red tiene que guardar lo último escrito.
- **Cómo intentar romperla:**
  - «-», «2.5», «e» o pegar «1.000»; tope + 1 (422); Hojas Amarillas de 60 caracteres (la base guarda 50: tiene que dar 422, no 500); Notas de 1 MB; columna inventada (422); un local al de otro (403); cerrar a los 500 ms.
- **Datos:** crea La fila del local. · se limpia: Volver los valores.

### Confirmar y volver a abrir el pedido de un local

`redexpres.confirmar` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/redexpres/planilla/{year}/{month}/{local}/confirmar` · `POST /api/v1/redexpres/planilla/{year}/{month}/{local}/desconfirmar`
- **Quién:** Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular)
- **Permiso:** Confirmar: el gestor o el local asignado. Volver a abrir: redexpres.manage
- **Qué hace:** Confirmar bloquea la fila (pregunta en la misma pantalla). «Volver a abrir» pregunta y le avisa al local.
- **Camino feliz:** En la copia: confirmar, ver la fila bloqueada, volver a abrir y ver el aviso del local.
- **Casos borde:**
  - Confirmar dos veces (doble clic).
  - Volver a abrir un pedido ya exportado.
- **Cómo intentar romperla:**
  - Doble clic; confirmar con un guardado pendiente (no se pierde lo último); desconfirmar sin el permiso (403); local inexistente (404) o ajeno (403).
  - En producción le cambia el pedido a un local real: nunca.
- **Datos:** crea Confirmado y aviso. · se limpia: Volver a abrir.

### Planilla · exportar a Excel

`redexpres.exportar` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/redexpres/planilla (se arma en el navegador)`
- **Quién:** Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular)
- **Permiso:** redexpres.view
- **Qué hace:** Baja planilla_<mes>_<año>.xlsx con todos los locales y las columnas del mes, aunque haya una búsqueda puesta.
- **Camino feliz:** Bajarlo: abre con 60 filas y las mismas cantidades que la pantalla.
- **Casos borde:**
  - Exportar con una búsqueda puesta: igual trae todos los locales.
  - Un mes sin nada cargado: el Excel con las columnas vacías.
- **Cómo intentar romperla:**
  - Con una búsqueda puesta (baja todos igual); notas que empiezan con «=»; Safari de iOS.

### Mi pedido (/redexpres/mi-pedido)

`redexpres.mi-pedido` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/redexpres/mi-pedido`
- **API:** `GET /api/v1/redexpres/mi-planilla/{year}/{month}` · `GET /api/v1/redexpres/meses` · `GET /api/v1/redexpres/locales`
- **Quién:** Los 60 locales de Redexpres, sobre todo desde el celular
- **Permiso:** Un local asignado o redexpres.manage
- **Qué hace:** El local ve solo su fila del mes; el gestor elige un local. Si el mes no está abierto, lo dice.
- **Camino feliz:** En producción la cuenta de pruebas no tiene local: tiene que decir «No tenés un local asignado» sin romperse. En la copia, con el login de sucursal: ver su fila y cargar.
- **Casos borde:**
  - El mes todavía no abierto: lo dice.
  - Un local sin asignación: no ve la fila de otro.
- **Cómo intentar romperla:**
  - ?local= de otro siendo sucursal (lo ignora); ?mes=2099-01 o «abc»; un usuario con dos locales; celular a 360 px (es la pantalla de los locales).

### Redexpres · locales y asignaciones (solo API)

`redexpres.locales-asignaciones` · crítica baja · api · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `fondo`

- **API:** `GET /api/v1/redexpres/locales` · `GET /api/v1/redexpres/asignaciones` · `POST /api/v1/redexpres/asignaciones` · `DELETE /api/v1/redexpres/asignaciones/{id}`
- **Quién:** Marketing de Redexpres (la planilla) y los 60 locales (Mi pedido, desde el celular)
- **Permiso:** Locales: redexpres.view; asignaciones: redexpres.manage
- **Qué hace:** Qué usuario es de qué local. Al asignar, el usuario gana el mundo Redexpres. Hoy ninguna pantalla usa estas rutas.
- **Camino feliz:** Solo lectura: GET /redexpres/locales devuelve los 60 locales.
- **Casos borde:**
  - Asignar un local a una cuenta desactivada.
  - Sacar la asignación al único usuario de un local.
- **Cómo intentar romperla:**
  - Local que no está en la lista (400); repetir (409); user_id inexistente (¿500?); borrar dos veces (404). Revisar si sobran.
- **Datos:** crea Asignaciones. · se limpia: Borrarlas.


<a id="finanzas"></a>

## Finanzas: presupuesto, canjes y facturas

Noche: miércoles.

### Finanzas: presupuesto y canjes (/facturacion)

`finanzas.tablero` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/facturacion`
- **API:** `GET /api/v1/facturacion/dashboard`
- **Quién:** Quien lleva el presupuesto de marketing
- **Permiso:** Pantalla: facturacion.view o facturacion.manage; el tablero pide facturacion.view
- **Qué hace:** Dos tortas (presupuesto y canjes) filtrables por cuenta y la lista de movimientos con «Cargar más» de a 50.
- **Camino feliz:** Abrir /facturacion: las dos tortas con montos; filtrar por una cuenta.
- **Casos borde:**
  - Una cuenta sin movimientos: la torta lo dice.
  - Montos en pesos y en dólares mezclados.
- **Cómo intentar romperla:**
  - Solo facturacion.manage: entra pero el tablero da 403 (¿se entiende?); limit=500 (422); celular y modo oscuro.

### Subir facturas (PDF o foto)

`finanzas.subir-facturas` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/facturacion/documentos/upload`
- **Quién:** Quien lleva el presupuesto de marketing
- **Permiso:** facturacion.upload
- **Qué hace:** Sube de 1 a 10 facturas en PDF o en foto (JPG, PNG o WEBP, hasta 15 MB; HEIC no); Valentina las lee (la foto, enderezada y achicada) y propone tipo, proveedor, monto, moneda, fecha, número y cuenta. Una lectura por factura. Nada es movimiento hasta confirmar.
- **Camino feliz:** En la copia: una factura de ejemplo chica; los campos en menos de 60 s; descartarla.
- **Casos borde:**
  - Un PDF escaneado torcido o sin texto: Valentina dice lo que no pudo leer.
  - Once PDF: lo rechaza; un PDF de 0 bytes o que no es PDF.
  - Una foto del teléfono, girada o de 12 MB: se endereza y se achica antes de leerla; la original queda guardada.
  - Una foto HEIC (la del iPhone): la frena con un mensaje que dice cómo mandarla.
- **Cómo intentar romperla:**
  - 11 archivos (400); un .txt renombrado a .pdf o un .exe renombrado a .jpg (400); un .heic (400); una foto de 16 MB (400); un PDF de 51 MB (400); escaneado o foto borrosa (extraction_error, se completa a mano); 6 en un minuto (429); sin tope diario (gasto sin freno); cerrar el modal mientras lee.
- **Datos:** crea Un documento pendiente por archivo (PDF o foto), con el archivo en la base. · se limpia: «Descartar» (el archivo queda).

### Revisar y confirmar una factura

`finanzas.confirmar-factura` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/facturacion/documentos/{id}/confirmar` · `GET /api/v1/facturacion/documentos/{id}` · `GET /api/v1/facturacion/documentos/{id}/archivo` · `GET /api/v1/facturacion/documentos/{id}/pdf`
- **Quién:** Quien lleva el presupuesto de marketing
- **Permiso:** facturacion.upload
- **Qué hace:** Lo leído precompletado y editable, con el PDF o la foto al lado; confirma como movimiento o canje en una cuenta. Si se corrigió algo, Valentina aprende.
- **Camino feliz:** En la copia: corregir el monto, confirmar como salida y verlo en el tablero.
- **Casos borde:**
  - Corregir el monto y confirmar: queda lo corregido (y Valentina aprende).
  - Confirmar dos veces la misma factura.
- **Cómo intentar romperla:**
  - Confirmar dos veces (400 «ya fue procesado»); tipo otro (422); cuenta inexistente (404); monto 0 o negativo, moneda «XXX» o cuenta desactivada (422, en una frase).
  - Un movimiento no se borra: se anula (finanzas.anular-movimiento). Nunca en producción.
- **Datos:** crea Un movimiento o canje real. · se limpia: No se borra: el movimiento se anula (deja de sumar).

### Descartar una factura

`finanzas.descartar` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/facturacion/documentos/{id}/descartar`
- **Quién:** Quien lleva el presupuesto de marketing
- **Permiso:** facturacion.upload
- **Qué hace:** Marca el documento como descartado (el PDF queda en la base).
- **Camino feliz:** Es la limpieza de la prueba de subir facturas.
- **Casos borde:**
  - Descartar una ya confirmada: no deja.
  - Descartar y volver a subir el mismo PDF.
- **Cómo intentar romperla:**
  - Uno ya procesado (400); id inexistente (404); cada prueba deja un PDF en la base.
- **Datos:** crea El estado. · se limpia: Nada.

### Cargar un gasto sin factura

`finanzas.gasto-sin-factura` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/facturacion/movimientos`
- **Quién:** Quien lleva el presupuesto de marketing
- **Permiso:** facturacion.upload
- **Qué hace:** Un gasto sin factura ni foto: cuenta, monto, moneda, fecha, proveedor y concepto, con las mismas validaciones que al confirmar una factura. Es una salida, queda «sin comprobante» en la lista y en la auditoría. Sin Valentina.
- **Camino feliz:** En la copia: cargar un gasto de $ 100 en una cuenta, verlo «sin comprobante» en la lista y anularlo.
- **Casos borde:**
  - Con una sola cuenta activa, ya viene elegida.
  - En dólares («U$S» se guarda como USD).
- **Cómo intentar romperla:**
  - Monto 0 o negativo, moneda «EUR», cuenta desactivada, concepto en blanco (422 en una frase); cuenta inexistente (404); solo facturacion.view (403); 31 en un minuto (429).
- **Datos:** crea Un movimiento real (salida) y su registro en la auditoría. · se limpia: No se borra: se anula (deja de sumar).

### Anular un movimiento (y deshacerlo)

`finanzas.anular-movimiento` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/facturacion/movimientos/{id}/anular` · `POST /api/v1/facturacion/movimientos/{id}/deshacer-anulacion`
- **Quién:** Quien administra Finanzas
- **Permiso:** facturacion.manage
- **Qué hace:** Desde la lista de movimientos, con un motivo obligatorio: no se borra, queda tachado con «Anulado por X el día Y: motivo», deja de sumar al presupuesto y queda en la auditoría. «Deshacer anulación» lo vuelve a sumar (también queda en la auditoría).
- **Camino feliz:** En la copia: anular un movimiento de prueba, ver que el saldo cambia y deshacerlo.
- **Casos borde:**
  - Anular uno de una cuenta desactivada: se puede.
  - Dos personas anulan el mismo a la vez: la segunda ve que ya está anulado.
- **Cómo intentar romperla:**
  - Sin motivo o de más de 300 caracteres (422); anular dos veces o deshacer uno vigente (409); id inexistente (404); solo facturacion.upload (403).
- **Datos:** crea La anulación del movimiento y su registro en la auditoría. · se limpia: «Deshacer anulación».

### Finanzas: cuentas (/facturacion/cuentas)

`finanzas.cuentas` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/facturacion/cuentas`
- **API:** `GET /api/v1/facturacion/cuentas` · `POST /api/v1/facturacion/cuentas` · `PATCH /api/v1/facturacion/cuentas/{id}`
- **Quién:** Quien lleva el presupuesto de marketing
- **Permiso:** facturacion.manage (listar: facturacion.view)
- **Qué hace:** Crear, renombrar, desactivar y reactivar cuentas (nunca se borran).
- **Camino feliz:** La cuenta de pruebas no tiene facturacion.manage: tiene que ver «No tenés acceso a las cuentas de Finanzas». En la copia: crear «Prueba Escuadrón», renombrarla y desactivarla.
- **Casos borde:**
  - Desactivar una cuenta con movimientos: siguen en el historial.
  - Dos cuentas con el mismo nombre.
- **Cómo intentar romperla:**
  - Nombre repetido (400); vacío o de 101 (422); doble clic; desactivar una con movimientos (el tablero los sigue sumando).
- **Datos:** crea Cuentas. · se limpia: Desactivarlas.

### Valentina en Finanzas y en Cuentas

`finanzas.valentina` · crítica baja · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/facturacion/chat/consultar`
- **Quién:** Quien lleva el presupuesto de marketing
- **Permiso:** ai.finanzas (en Cuentas, además ver las cuentas)
- **Qué hace:** Contesta sobre el presupuesto y los canjes, y sobre qué pasa al crear o desactivar una cuenta. No crea movimientos. 15 por minuto; tope de 80 por día solo en Cuentas.
- **Camino feliz:** «¿Cuánto queda del presupuesto?» y un número coherente con la torta.
- **Casos borde:**
  - Preguntarle que cree un movimiento: dice que no puede.
  - Llegar al tope de 80 por día: el mensaje de «mañana seguimos».
- **Cómo intentar romperla:**
  - Pedirle que cree un movimiento; 2001 caracteres (422); sin clave (503); en el tablero no tiene tope diario.
- **Datos:** crea Uso de IA. · se limpia: Nada.


<a id="medios"></a>

## Medios: dashboard, GA4, campañas, La Triada y conexiones

Noche: miércoles.

### Dashboard de medios (/dashboard)

`medios.dashboard` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/dashboard`
- **API:** `GET /api/v1/metrics/summary` · `GET /api/v1/metrics/spend-by-objective` · `GET /api/v1/metrics/auto-sync/status`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** analytics.view
- **Qué hace:** 4 KPI con su variación, barras de inversión y ROAS por plataforma, la torta por objetivo, la tabla y alertas. Períodos 7, 30, 90 o personalizado, comparación con el anterior, el año anterior o uno elegido. Meta está pausado y sus datos, como los de TikTok, son de prueba.
- **Camino feliz:** Abrir: en menos de 3 s las tarjetas, los gráficos y la tabla, con «Datos hasta <fecha>».
- **Casos borde:**
  - Período sin datos; «desde» después de «hasta» (el servidor devuelve vacío y dice «Sin datos»).
- **Cómo intentar romperla:**
  - Probable bug: personalizado + comparar personalizado llama /metrics/summary con fechas vacías (422) y todo da loadError.
  - Alternar períodos muy rápido (los pedidos viejos no se cancelan); textos fijos en castellano en en y pt; ámbar sin variante oscura; 390 px.

### Sincronizar (todo o una plataforma)

`medios.sincronizar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/metrics/sync`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** analytics.view o analytics.campanas.view
- **Qué hace:** Pide a Google Ads, TikTok y DV360 las métricas del período y reemplaza las de ese rango (borra e inserta).
- **Camino feliz:** Solo en la copia: apretar y ver el aviso; sin conexiones no hay error.
- **Casos borde:**
  - Sincronizar con una plataforma desconectada: avisa cuál.
  - Sincronizar un rango que se pisa con otro: no duplica métricas.
- **Cómo intentar romperla:**
  - Todas «skipped»: no aparece ningún aviso o dice «0 registros» como éxito; token vencido (502 genérico); dos a la vez (pueden duplicar filas); una conexión que contesta vacío borra el rango; rango de 2 años.
  - Pega a APIs externas y reescribe datos: nunca en producción.
- **Datos:** crea Reescribe campaign_metrics. · se limpia: Nada.

### Auto-sync del servidor

`medios.auto-sync` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `fondo`

- **API:** `GET /api/v1/metrics/auto-sync/status`
- **Trabajo de fondo:** `run_auto_sync_loop` (app/main.py)
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** Ninguno (lo corre el servidor cada SYNC_INTERVAL_HOURS)
- **Qué hace:** Sincroniza solas las plataformas con conexión activa y guarda el último run, que muestra el Dashboard.
- **Camino feliz:** GET /metrics/auto-sync/status: active true y last_run de hace menos de interval_hours.
- **Casos borde:**
  - Una plataforma con el token vencido: el auto-sync sigue con las demás y lo anota.
  - El servidor se reinicia en el medio: la próxima vuelta lo retoma.
- **Cómo intentar romperla:**
  - Sin Redis no guarda last_run y la pantalla dice «activo» igual; un token vencido solo queda en el log; reinicio a mitad.

### Analytics GA4 (/canales)

`medios.ga4` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/canales`
- **API:** `GET /api/v1/metrics/ga4-funnel`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** analytics.ga4.view
- **Qué hace:** El embudo de e-commerce de GA4 con KPIs, la tendencia diaria (sesiones, usuarios, compras o ingresos) y la tabla por canal; se puede comparar períodos. GA4 todavía no tiene conexión real: son datos de prueba.
- **Camino feliz:** Abrir: en menos de 3 s los KPIs, el embudo y la tabla; pasar de 30 a 7 días.
- **Casos borde:**
  - Un período sin datos de GA4.
  - Comparar dos períodos de distinto largo.
- **Cómo intentar romperla:**
  - Fechas invertidas, futuras o de años; comparar con un año sin datos; respuestas desordenadas; en, pt, oscuro y 390 px.

### Campañas (/campaigns)

`medios.campanas` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/campaigns`
- **API:** `GET /api/v1/metrics/`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** analytics.campanas.view
- **Qué hace:** La tabla por campaña y día con 4 tarjetas de totales; filtros por plataforma, elegir campañas, ordenar, fechas, comparar y exportar CSV (con protección contra fórmulas).
- **Camino feliz:** Abrir: en menos de 3 s la tabla y las tarjetas; filtrar TikTok; exportar el CSV.
- **Casos borde:**
  - Exportar un CSV con una campaña con coma o comillas en el nombre (protección contra fórmulas).
  - Ordenar por una columna con valores vacíos.
- **Cómo intentar romperla:**
  - Rango de 3 años sin tope; ?platforms=foo (400); probable bug: «Año anterior» con new Date('AAAA-MM-DD') se corre un día en Montevideo; un usuario sin analytics.export igual exporta (permiso muerto); «=1+1» en un nombre (tiene que ir con apóstrofo).

### Análisis IA, La Triada (/analytics)

`medios.triada` · crítica baja · pantalla · usa IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/analytics`
- **API:** `GET /api/v1/analytics/history` · `GET /api/v1/analytics/history/{id}` · `GET /api/v1/analytics/available-platforms`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** ai.triada
- **Qué hace:** Chat de análisis de campañas: ChatGPT y Claude debaten y Llama da el veredicto. Plataformas disponibles, fechas y el historial propio.
- **Camino feliz:** Abrir: el saludo, las plataformas, las fechas y el historial. La cuenta de pruebas no tiene ai.triada: tiene que ver «No tenés acceso».
- **Casos borde:**
  - Sin plataformas conectadas: la pantalla lo dice.
  - El historial propio vacío.
- **Cómo intentar romperla:**
  - available-platforms falla (todo gris, ¿dice por qué?); textos fijos en castellano; abrir uno del historial no recupera plataformas ni fechas.

### La Triada: preguntar, frenar y pedir el veredicto

`medios.triada-debate` · crítica baja · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/analytics/debate/turn` · `POST /api/v1/analytics/debate/verdict`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** ai.triada
- **Qué hace:** Con las plataformas y fechas elegidas, ChatGPT busca contexto y responde, Claude rebate y Llama sintetiza (stream). Se guarda en ai_analyses y no se puede borrar.
- **Camino feliz:** Lo más caro (tres proveedores): solo en una revisión manual semanal, con GA4 y 7 días.
- **Casos borde:**
  - Frenar a la mitad: lo que llegó queda y no sigue gastando.
  - Uno de los tres modelos falla: lo dice y sigue con los otros.
- **Cómo intentar romperla:**
  - Sin plataformas; una sin conexión (400 antes de gastar); sin claves (evento error); history y mensaje sin tope (costo); history falsificado; 11 en un minuto (429); «Frenar» a mitad (el uso de IA queda sin anotar).
- **Datos:** crea ai_analyses y uso de IA. · se limpia: No hay forma de borrar.

### Análisis IA · rutas sin pantalla

`medios.triada-sin-pantalla` · crítica baja · api · usa IA · solo en la copia

- **API:** `POST /api/v1/analytics/analyze` · `POST /api/v1/analytics/analyze/debate/stream`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** ai.triada
- **Qué hace:** El debate completo de una vez. La pantalla no las usa, pero siguen vivas y gastan IA.
- **Camino feliz:** Verificar que piden ai.triada y que un analysis_type distinto de «debate» da 400 sin gastar.
- **Casos borde:**
  - Llamarla sin permiso ai.triada: 403.
  - Un período sin datos: no gasta IA en nada.
- **Cómo intentar romperla:**
  - Sin plataformas; user_prompt gigante. Evaluar si conviene sacarlas.
- **Datos:** crea Uso de IA. · se limpia: Nada.

### Conexiones (/settings)

`medios.conexiones` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/settings`
- **API:** `GET /api/v1/connections/` · `POST /api/v1/connections/` · `DELETE /api/v1/connections/{id}`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** Ver: connections.view; crear y borrar: connections.manage y volver a escribir la contraseña
- **Qué hace:** Las cuentas publicitarias conectadas (nunca devuelve el token) y la guía para sacarlo. Crear y borrar dejan auditoría.
- **Camino feliz:** Abrir: la lista o el estado vacío; el JSON no trae access_token ni refresh_token.
- **Casos borde:**
  - Un token mal pegado: avisa sin guardarlo.
  - La respuesta nunca trae el token (ni al editar).
- **Cómo intentar romperla:**
  - Con solo connections.view se ven «Nueva conexión» y el tacho, y el 403 dice «Contraseña incorrecta» (engañoso); error de red deja la lista vacía en silencio; duplicada (409 con aviso genérico); token falso se acepta; 11 intentos de contraseña en un minuto (429).
  - Crear o borrar solo en la copia: son cuentas publicitarias reales.
- **Datos:** crea Conexiones y auditoría. · se limpia: Borrarlas.

### Alertas de anomalías de campañas

`medios.alertas` · crítica baja · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_campaign_alerts_loop` (app/main.py)
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** Las reciben quienes tienen analytics.view o analytics.campanas.view
- **Qué hace:** Compara cada campaña, última semana contra la anterior (ROAS −30 %, gasto +50 %, conversiones −30 %) y manda una notificación sin repetirla en 7 días.
- **Camino feliz:** Si la campanita trae alertas de campañas, nombran la campaña, la plataforma y la cifra.
- **Casos borde:**
  - Una campaña nueva sin semana anterior: no avisa.
  - La misma anomalía dos semanas seguidas: no repite en 7 días.
- **Cómo intentar romperla:**
  - Los datos de prueba pueden disparar alertas falsas a toda la gente de medios; la cuenta de pruebas también las recibe (no son fallas).
- **Datos:** crea Notificaciones. · se limpia: Nada.

### Salesforce Marketing Cloud (sin pantalla)

`medios.sfmc` · crítica baja · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/sfmc/email` · `POST /api/v1/sfmc/whatsapp`
- **Quién:** El equipo de medios y marketing digital
- **Permiso:** analytics.view
- **Qué hace:** El rendimiento de mails y WhatsApp de SFMC. Ninguna pantalla las llama.
- **Camino feliz:** Sin SFMC configurado: 400 «not configured».
- **Casos borde:**
  - Salesforce no contesta: error claro, no 500.
  - Un período sin envíos.
- **Cómo intentar romperla:**
  - Rango invertido o enorme; credenciales vencidas (502 sin pista). Evaluar si sobran.


<a id="rrss"></a>

## Validación de RRSS

Noche: martes.

### Validación de RRSS · abrir la pantalla (/redes-sociales/validacion)

`rrss.pantalla` · crítica alta · pantalla · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `pantallas`, `rrss-planilla`

- **Dónde:** `/redes-sociales/validacion`
- **API:** `GET /api/v1/rrss/config`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view (con rrss.validate aparece «Nueva validación»); solo en el mundo Tienda Inglesa
- **Qué hace:** Al abrir pide qué archivos se aceptan, qué busca Ramiro en una planilla y los legales por defecto. Sin esa respuesta no dibuja la carga. Muestra la insignia y la burbuja de Ramiro.
- **Camino feliz:** Entrar en Tienda Inglesa: título, pestañas «Nueva validación» y «Las de hoy», los dos paneles, los legales, «Validar» deshabilitado y la burbuja. Captura en notebook y en celular (390 px).
- **Casos borde:**
  - Desde otro mundo: «FueraDeMundo». Sin rrss.view: «SinAcceso».
- **Cómo intentar romperla:**
  - Backend caído o 502 de Render: rrss.errorConfig, no una ruedita eterna. En 390 px los paneles no empujan la página de costado. En y pt sin textos en castellano. Modo oscuro.

### Cargar las placas

`rrss.cargar-placas` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **Dónde:** `/redes-sociales/validacion (solo en el navegador)`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate
- **Qué hace:** Imágenes, una carpeta o arrastrar (recorre subcarpetas). Filtra por tipo y por 25 MB, nombra las que quedaron afuera, ordena por nombre con números naturales y no repite la misma placa. Cada miniatura con su formato (1:1, 4:5, 9:16).
- **Camino feliz:** Elegir las placas 01 y 02 de backend/evals/ejemplos/ramiro_rrss renombradas yerba.png y aceite.png: 2 miniaturas con su formato y «· 2».
- **Casos borde:**
  - La misma placa dos veces (no se duplica); la misma con otro nombre (entra).
- **Cómo intentar romperla:**
  - Carpeta con subcarpetas, .gif, .heic, .pdf y una de 30 MB; un .png que es texto (el servidor marca error solo en esa placa); 151 placas (el servidor corta en 150); en el celular dice «tocá»; nombres con emojis, acentos, comillas y «copia».
- **Datos:** crea Nada (queda en el navegador). · se limpia: Nada.

### Cargar la fuente (mailing o planilla)

`rrss.cargar-fuente` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **Dónde:** `/redes-sociales/validacion (panel derecho)`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate
- **Qué hace:** Un panel recibe el mailing (PDF, JPG o PNG hasta 30 MB, con vista previa) o la planilla (XLSX, XLSM o CSV hasta 8 MB y 1.000 filas). Cargar una reemplaza a la otra.
- **Camino feliz:** Un CSV de la prueba con DESCRIPCION y PRECIO: «Yerba Mate Suave 1 kg; $ 189», «Aceite de Girasol 900 ml; $ 219» y «Arroz Blanco 1 kg; $ 89» (sin placa): aparece la tarjeta verde.
- **Casos borde:**
  - Un PDF de 31 MB o una planilla de 1.001 filas: lo rechaza con el motivo.
  - Cargar un mailing y después una planilla: la segunda reemplaza a la primera.
- **Cómo intentar romperla:**
  - .docx, .zip, PDF de 40 MB o XLSX de 9 MB: el motivo al lado del panel sin subir nada. PDF sin extensión; XLSX corrupto o con clave; CSV en UTF-16, con «;» o Latin-1; varias hojas (lee la primera y lo dice); 1.001 filas; sin columna de precio. Cargar el mailing y después la planilla (queda solo la planilla).

### Legales y fecha de la campaña

`rrss.legales` · crítica media · funcion · sin IA · en producción, limpiando lo que crea

- **Dónde:** `/redes-sociales/validacion (Legales)`
- **API:** `POST /api/v1/rrss/validaciones`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate
- **Qué hace:** Bases y condiciones (vacío = el texto de siempre, nunca deja de exigirse), la leyenda de alcohol y la fecha de la campaña. 300 caracteres cada uno.
- **Camino feliz:** Dejar los legales por defecto y escribir «Del 22 al 28 de diciembre»: la fecha aparece como campo validado.
- **Casos borde:**
  - Legales vacíos: usa el texto de siempre, nunca deja de exigirlos.
  - 301 caracteres o una fecha imposible (31/02).
- **Cómo intentar romperla:**
  - 5.000 caracteres (corta en 300 sin avisar), emojis, HTML o <script>, solo espacios; borrar las bases (se siguen exigiendo); fechas raras («hasta agotar stock»); alcohol vacío con una placa de cerveza.
- **Datos:** crea Va en la config de la validación. · se limpia: Con la validación.

### Validar con un mailing

`rrss.validar-mailing` · crítica alta · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-mailing`

- **API:** `POST /api/v1/rrss/validaciones`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate
- **Qué hace:** Sube el mailing; el servidor lo pasa a carillas y Ramiro (Claude) lee cada página: productos y promociones. Tarda alrededor de medio minuto y gasta tokens (rrss_catti). Crea la validación en_proceso y sus páginas.
- **Camino feliz:** La placa 01 como mailing: contesta en menos de 60 s con el mailing leído (lo mide la prueba).
- **Casos borde:**
  - Mailing sin precios: tiene que decir por qué, nunca un 500.
- **Cómo intentar romperla:**
  - PDF de 20 páginas o 29 MB (tiempo y memoria de Render); PDF con clave o de 0 bytes; imagen de 10.000×10.000.
  - Sin clave de IA: 503; error de la API: 502 «No pude leer el mailing»; lectura inservible: 422. Doble clic en Validar (¿dos validaciones?); 11 en un minuto (429); cortar la red a mitad.
- **Datos:** crea rrss_validaciones y rrss_validacion_paginas. · se limpia: DELETE o sola a las 24 h.

### Validar con una planilla

`rrss.validar-planilla` · crítica alta · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **API:** `POST /api/v1/rrss/validaciones`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate
- **Qué hace:** Ramiro mira la planilla una sola vez (unos 2.000 tokens) para decidir qué columna es cada dato y después se leen las celdas. Muestra qué entendió, las filas leídas, ignoradas y juntadas, y los campos que no se validan.
- **Camino feliz:** Con el CSV de 3 filas: «Validado con planilla», «3 filas leídas» y la interpretación (DESCRIPCION ← descripción, PRECIO ← precio). Es el camino más barato para la prueba diaria.
- **Casos borde:**
  - Una planilla con las columnas en otro orden o con otros nombres (Ramiro tiene que entender).
  - Precios con «$», puntos de miles o coma decimal.
- **Cómo intentar romperla:**
  - Encabezado en la fila 5 con títulos raros; columnas desordenadas; celdas combinadas; precios como texto («$189,-»); coma decimal; fórmulas y celdas que empiezan con «=»; 900 filas (medir) y 1.001 (rechazo con motivo). Si entiende mal las columnas, se ve en la tarjeta violeta.
- **Datos:** crea La validación, sin páginas. · se limpia: DELETE o sola a las 24 h.

### Revisar cada placa

`rrss.revisar-placas` · crítica alta · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`, `rrss-mailing`

- **API:** `POST /api/v1/rrss/validaciones/{id}/imagenes`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate y ser quien creó la validación (o superusuario)
- **Qué hace:** Cada placa en su request, tres a la vez. Ramiro la lee (hasta cinco miradas) y la empareja; el código compara letra por letra descripción, precio, tachado, mecánica, fecha, CTA y legales. Reintentar la misma placa la reemplaza. Si el servidor no contesta reintenta 4 veces y pausa.
- **Camino feliz:** Con la planilla: yerba con el precio bien y aceite con diferencias en el precio ($ 199 contra $ 219). Con el mailing (placa 01): yerba emparejada con el precio bien. Se mira campo por campo y se guarda tiempos_ms.
- **Casos borde:**
  - Una placa de otro producto que no está en la fuente: «sin match».
  - Una placa con el precio tachado y el nuevo al lado (la 02 de los ejemplos).
- **Cómo intentar romperla:**
  - Una placa corrupta en medio (falla sola); 150 placas de 2.250 px (memoria); reiniciar el backend a mitad (pausa y «Reintentar» sin duplicar); borrar la validación desde otra pestaña («ya no está»).
  - Por API: a una validación ajena (403), cerrada (400), orden -1 o 2^31 (422). Proporción rara, dos productos en una placa, placa en blanco o en inglés.
- **Datos:** crea rrss_validacion_imagenes y uso de IA. · se limpia: Con la validación.

### Cerrar el lote

`rrss.cerrar` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`, `rrss-mailing`

- **API:** `POST /api/v1/rrss/validaciones/{id}/cerrar`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate y ser quien la creó
- **Qué hace:** Agrupa las adaptaciones de cada producto y revisa lo que solo se ve en el conjunto (formatos que faltan, CTA mezclados, productos sin placa). Sin IA.
- **Camino feliz:** «Cerrando…» y «Listo: 2 placas revisadas»; con la planilla de 3 filas, «1 producto sin placa».
- **Casos borde:**
  - Un producto con una sola adaptación de tres formatos: avisa lo que falta.
  - CTA distintos en las placas del mismo producto.
- **Cómo intentar romperla:**
  - Cerrar una sin placas, dos veces, de otra persona (403) o borrada (404); si falla (502), queda pausada y «Reintentar» cierra. La barra nunca marca 100 % antes de que /cerrar conteste.
- **Datos:** crea El resumen. · se limpia: Con la validación.

### Reintentar

`rrss.reintentar` · crítica alta · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/redes-sociales/validacion`
- **API:** `POST /api/v1/rrss/validaciones/{id}/imagenes` · `POST /api/v1/rrss/validaciones/{id}/cerrar`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate
- **Qué hace:** Retoma las pendientes y las que dieron error y vuelve a cerrar.
- **Camino feliz:** Con un archivo roto en el lote aparece «Reintentar las que fallaron (1)». En la prueba diaria alcanza con ver el botón (no gasta IA).
- **Casos borde:**
  - Reintentar con todas en error porque la IA estaba caída: ahora andan.
  - Reintentar dos veces seguidas (doble clic).
- **Cómo intentar romperla:**
  - Reintentar al día siguiente (ya se borró: «ya no está»); dos veces rápido; reenviar una placa que salió bien (el servidor la rechaza); cortar el wifi.
- **Datos:** crea Uso de IA. · se limpia: Nada.

### Lista de productos y filtro

`rrss.lista-de-productos` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **Dónde:** `/redes-sociales/validacion (columna izquierda)`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view
- **Qué hace:** Un grupo por producto con las miniaturas por estado; formatos que faltan como recuadro punteado; «Solo con problemas» y «Seguir en vivo».
- **Camino feliz:** Tildar «Solo con problemas»: queda solo aceite.
- **Casos borde:**
  - «Solo con problemas» sin problemas: lo dice.
  - Muchos productos: la lista se puede bajar en el celular.
- **Cómo intentar romperla:**
  - 150 placas (scroll); 390 px; grupo «sin producto» y de error; solo teclado.

### Panel de la placa

`rrss.panel-de-la-placa` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **Dónde:** `/redes-sociales/validacion (columna derecha)`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view
- **Qué hace:** La placa y la fuente lado a lado, lo encontrado campo por campo, la duda del emparejamiento y la navegación (anterior, siguiente, siguiente con problema).
- **Camino feliz:** En aceite.png la fila del precio con $ 199 contra la fuente; «Siguiente con problema» salta bien.
- **Casos borde:**
  - «Siguiente con problema» en la última: no se rompe.
  - Una placa con la imagen enorme: entra en el panel.
- **Cómo intentar romperla:**
  - Cambiar de placa no mueve nada de lugar; descripción larguísima; en y pt; lector de pantalla; 390 px.

### Avisos del lote

`rrss.avisos-del-lote` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **Dónde:** `/redes-sociales/validacion (arriba de la revisión)`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view
- **Qué hace:** CTA mezclado y avisos por producto (ámbar) y los productos de la fuente sin placa (violeta, hasta 20 y «y N más»).
- **Camino feliz:** Con la planilla de 3 filas: «1 producto sin placa» con su fila.
- **Casos borde:**
  - Más de 20 productos sin placa: «y N más».
  - Ningún aviso: la sección no aparece.
- **Cómo intentar romperla:**
  - 40 productos sin placa (corta en 20); CTA vacío; celular y modo oscuro.

### Descargar el Excel de correcciones

`rrss.excel` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **API:** `GET /api/v1/rrss/validaciones/{id}/excel`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view
- **Qué hace:** Solo las placas con algo para corregir, con la placa, el recorte de la fuente y qué hacer; con planilla, una hoja con las filas sin placa. Sin nada para corregir: 400 y la pantalla no muestra el botón.
- **Camino feliz:** Con aceite en diferencias: «Descargar Excel de correcciones» baja un .xlsx que abre y tiene la fila de aceite con su imagen.
- **Casos borde:**
  - Una validación sin nada para corregir: lo dice en lugar de bajar un Excel vacío.
  - Muchas placas con problemas: el Excel no pesa de más.
- **Cómo intentar romperla:**
  - 7 en un minuto (429); 150 placas con diferencias; una borrada (404 «ya no está»); todo ok (400); nombre de la fuente con comillas, emojis, ñ o «/».

### Las de hoy (lista)

`rrss.las-de-hoy` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`

- **API:** `GET /api/v1/rrss/validaciones`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view (el tacho, con rrss.validate y en las propias)
- **Qué hace:** Las validaciones de todos (hasta 200), con quién la hizo y el resultado; el tacho solo donde el servidor dice puede_borrar. Avisa que se borran a las 24 h.
- **Camino feliz:** Después de validar, la de la prueba aparece con «2 placas» y su tacho.
- **Casos borde:**
  - Más de 200 en el día.
  - El tacho solo en las propias (puede_borrar).
- **Cómo intentar romperla:**
  - Solo rrss.view: sin «Nueva validación» ni tachos; lista vacía; más de 200; error de red; 390 px.
- **Datos:** crea Nada. · se limpia: La prueba borra las suyas: no pueden quedar a la vista de la gente.

### Abrir una de hoy

`rrss.abrir-una` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-mailing`

- **API:** `GET /api/v1/rrss/validaciones/{id}`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view (se pueden mirar las de otros)
- **Qué hace:** Trae la validación entera (páginas y vistas en base64) y abre la revisión.
- **Camino feliz:** Abrir la de la prueba: igual que al terminarla.
- **Casos borde:**
  - Abrir una que otra persona está validando todavía.
  - Abrir una que justo se borró (404 con mensaje).
- **Cómo intentar romperla:**
  - Una borrada («ya no está»); /validaciones/abc (422); una de 150 placas con 20 páginas (medir el peso); doble clic en Abrir.

### Borrar una validación

`rrss.borrar` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `rrss-planilla`, `rrss-mailing`

- **API:** `DELETE /api/v1/rrss/validaciones/{id}`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate y ser quien la creó (o superusuario)
- **Qué hace:** Pide confirmación y borra la validación con sus páginas y placas. Es la limpieza de la prueba.
- **Camino feliz:** Borrarla y comprobar que GET de ese id da 404. Si no da 404, la limpieza falló.
- **Casos borde:**
  - Borrar una ajena: no deja.
  - Borrar con la revisión abierta en otra pestaña.
- **Cómo intentar romperla:**
  - La de otra persona (403); dos veces (404); mientras otra pestaña la valida; cancelar la confirmación.
- **Datos:** crea Nada. · se limpia: Es la limpieza.

### Nueva validación y Volver

`rrss.nueva-y-volver` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/redes-sociales/validacion`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.validate (Nueva) / rrss.view (Volver)
- **Qué hace:** «Nueva validación» limpia y vuelve a la carga (deshabilitado mientras corre); «Volver a las de hoy».
- **Camino feliz:** Al terminar, «Nueva validación» deja la carga vacía.
- **Casos borde:**
  - «Nueva validación» con una corriendo: deshabilitado.
  - Volver a las de hoy y entrar de nuevo: no pierde nada.
- **Cómo intentar romperla:**
  - Atrás del navegador o recargar a mitad: la validación queda en_proceso sin cerrar (¿se puede retomar?).

### Chat con Ramiro

`rrss.ramiro` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `ia-martes` · su IA se prueba los martes

- **API:** `POST /api/v1/rrss/ramiro/hablar`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view
- **Qué hace:** Contesta cómo valida y qué encontró hoy; lee las últimas 15 validaciones y hasta 40 placas. No valida ni cambia nada. 15 por minuto y 80 llamadas a la IA por día.
- **Camino feliz:** Los martes, después de validar: «¿qué falló en la última?» y nombra aceite.png y la diferencia de precio. Una pregunta por día como mucho.
- **Casos borde:**
  - Preguntarle algo fuera de tema: lo dice sin inventar.
  - Llegar al tope del día: el mensaje de «mañana seguimos».
- **Cómo intentar romperla:**
  - 2.001 caracteres (422); 21 turnos (422); historial que empieza con «assistant»; pedirle que borre algo; inyección; validaciones de otra persona; 81 llamadas (429); IA caída (502) o sin clave (503); en el celular la ventana no tapa el campo.
- **Datos:** crea Uso de IA (rrss_ramiro). · se limpia: Nada.

### Pedirle un cambio a Ramiro

`rrss.pedir-cambio` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/rrss/ramiro/hablar`
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** rrss.view más admin o escuadron.pedir
- **Qué hace:** Si quien habla puede pedir cambios, Ramiro anota el pedido en la pizarra con la pantalla de origen.
- **Camino feliz:** En la copia, con el permiso: «quiero que el Excel traiga también la fecha» y aparece en la pizarra a nombre de Ramiro. La cuenta de pruebas no tiene escuadron.pedir.
- **Casos borde:**
  - Quien no puede pedir cambios: Ramiro no anota nada y lo explica.
  - Pedir lo mismo dos veces: una sola fila en la pizarra.
- **Cómo intentar romperla:**
  - Sin el permiso (no se anota nada); 10 pedidos seguidos; uno peligroso («borrá todas las validaciones»).
- **Datos:** crea Una fila en la pizarra. · se limpia: Se descarta desde la oficina.

### Purga automática a las 24 h

`rrss.purga` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `fondo`

- **Trabajo de fondo:** `run_purga_rrss_loop` (app/main.py)
- **Quién:** El equipo de redes y marketing de Tienda Inglesa, antes de publicar las placas
- **Permiso:** Ninguno (proceso del servidor)
- **Qué hace:** Borra solas las validaciones de más de RRSS_RETENCION_HORAS y compacta las tablas cuando no están en uso.
- **Camino feliz:** Cada mañana, GET /rrss/validaciones no trae ninguna de más de 24 h.
- **Casos borde:**
  - Una validación creada justo en el borde de las 24 h.
  - La purga con una validación que alguien tiene abierta.
- **Cómo intentar romperla:**
  - Validar una placa justo cuando su validación vence («ya no está», no un 500); una transacción larga abierta; un reinicio en el medio.

### Marcar una placa como bien o mal (Ramiro aprende)

`rrss.marcar-placa` · crítica media · funcion · sin IA · solo en la copia

- **Dónde:** `/redes-sociales/validacion`
- **API:** `PUT /api/v1/rrss/validaciones/{validacion_id}/imagenes/{imagen_id}/marca`
- **Quién:** El equipo de redes sociales
- **Permiso:** rrss.validate (solo quien hizo la validación)
- **Qué hace:** Con el lote terminado, la persona dice si cada placa está bien o mal y qué estaba mal. Si no es lo que dijo Ramiro, queda como señal para él (sobrevive al borrado de la validación).
- **Camino feliz:** En la copia: marcar como mal una placa que Ramiro dio por buena, con el motivo; la marca queda y aparece la señal para la rutina de Valentina.
- **Casos borde:**
  - Marcar antes de que termine el lote: 400 «las placas se marcan al final».
  - Cambiar la marca: vale la última, sin dos señales.
- **Cómo intentar romperla:**
  - Marcar una placa de una validación ajena.
  - Un motivo de 5.000 caracteres o con HTML.
  - Marcar dos veces seguido la misma placa (el FOR UPDATE).
- **Datos:** crea Una señal para Ramiro que no se borra con la validación. · se limpia: Solo en la copia: en producción le enseñaría algo falso a Ramiro.


<a id="cenefas"></a>

## Cenefas: el generador, el editor v2, el informe y lo aprendido

Noche: martes.

### Cenefas (/materiales/cenefas)

`cenefas.pantalla` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/cenefas`
- **API:** `GET /api/v1/tools/cenefas/v2/destinos`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view y poder abrir el mundo elegido
- **Qué hace:** Los tipos de cenefa del mundo. Desde el 26/11/2026 solo Redexpres tiene tipo; con uno solo entra directo al panel. En Tienda Inglesa la lista queda vacía.
- **Camino feliz:** En el mundo Redexpres: abre directo el panel «Redexpres» con su descripción.
- **Casos borde:**
  - En Tienda Inglesa dice que no hay tipos, sin error. ?destino=inexistente vuelve al selector.
- **Cómo intentar romperla:**
  - Cortar la red al cargar: «Reintentar», no «Todavía no hay ningún tipo»; los links «Informe» y «Lo aprendido» para quien no es superusuario.

### Mis cenefas (/materiales/cenefas/mias)

`cenefas.mias` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/cenefas/mias`
- **API:** `GET /api/v1/tools/cenefas/v2/mias` · `GET /api/v1/tools/cenefas/v2/lotes/{lote_id}/download` · `GET /api/v1/tools/cenefas/v2/jobs/{job_id}/download`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view. Cada uno ve solo lo suyo, también el superusuario.
- **Qué hace:** Las cenefas que generé en las últimas 24 horas y que todavía tienen el archivo (H-201, 29/12/2026): un lote se baja entero en un ZIP, una suelta en su archivo, con cuántas horas le quedan.
- **Camino feliz:** Generar una cenefa, cerrar la pestaña, entrar por «Mis cenefas» en Cenefas y bajarla: sale con el nombre de la plantilla y el Excel.
- **Casos borde:**
  - Sin cenefas de las últimas 24 horas: lo dice y ofrece volver.
  - Un lote de más de 50 cenefas: sale entero y «Bajar todas (n)» cuenta todas.
- **Cómo intentar romperla:**
  - Abrir la pantalla, esperar a que la purga borre el archivo y tocar «Bajar»: aviso «ya se borró» y la tarjeta sale.
  - Entrar con otra cuenta: no ve lo ajeno. Una cuenta sin cenefas.view: vuelve a Cenefas.
- **Datos:** crea Nada (bajar deja un audit_log). · se limpia: Nada.

### Crear un tipo de cenefa

`cenefas.crear-tipo` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/tools/cenefas/v2/destinos`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.edit
- **Qué hace:** Crea un tipo en el mundo actual (nombre, descripción, ícono, color y si suma al informe). Si el nombre es de uno borrado, lo continúa.
- **Camino feliz:** En la copia: «ZZ Prueba Escuadrón <fecha>» con «No suma al informe», verlo y borrarlo.
- **Casos borde:**
  - Un nombre de un tipo borrado: lo continúa.
  - Un color o ícono inválido.
- **Cómo intentar romperla:**
  - Volver a crear uno borrado con la casilla al revés (409); nombre vacío, de 300, con emojis o solo espacios; repetido; doble clic.
- **Datos:** crea cenefa_destinos y audit_logs. · se limpia: Borrarlo (si no tiene plantillas).

### Borrar un tipo de cenefa

`cenefas.borrar-tipo` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `DELETE /api/v1/tools/cenefas/v2/destinos/{slug}`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.edit y abrir el mundo del tipo
- **Qué hace:** Borra un tipo sin plantillas y guarda su nombre en cenefa_destinos_borrados.
- **Camino feliz:** En la copia: borrar el tipo creado por la prueba.
- **Casos borde:**
  - Borrar un tipo con plantillas: no deja.
  - Borrar y volver a crear con el mismo nombre.
- **Cómo intentar romperla:**
  - Borrar «Redexpres» (409 «Borralas antes»: nunca borrar sus plantillas); slug de otro mundo (403 o 404); dos veces (404).
- **Datos:** crea cenefa_destinos_borrados. · se limpia: Nada.

### Bajar la plantilla de Excel

`cenefas.plantilla-excel` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `cenefa-chica`

- **API:** `GET /api/v1/tools/cenefas/template`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view
- **Qué hace:** El Excel modelo con las columnas que espera el generador. Es la base del Excel chico de la prueba.
- **Camino feliz:** Baja un .xlsx que abre con openpyxl con la hoja y las columnas de cenefas.
- **Casos borde:**
  - Bajarla para cada destino (Redexpres y Tienda): columnas distintas.
  - Abrirla en Excel de Mac y en LibreOffice.
- **Cómo intentar romperla:**
  - Destino con comillas, saltos o emojis (solo cambia el nombre del archivo); sin conexión; Safari y Chrome del celular.

### Cargar los Excel y elegir plantillas

`cenefas.cargar-excel-y-plantillas` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `cenefa-chica`

- **API:** `GET /api/v1/tools/cenefas/v2/templates`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view
- **Qué hace:** Uno o varios Excel, cada uno con hasta 5 plantillas; cada par es un archivo.
- **Camino feliz:** Un Excel de 2 productos y una plantilla A4 de Redexpres: «1 archivo de 1 Excel».
- **Casos borde:**
  - Una sexta plantilla para el mismo Excel: no deja.
  - Un Excel sin la hoja «Cenefas» o con las columnas en otro orden.
- **Cómo intentar romperla:**
  - Dos Excel con el mismo nombre; un .csv o un .xls renombrado; una sexta plantilla; quitar el Excel después de elegir; un tipo sin plantillas; celular.
- **Datos:** crea Nada (queda en el navegador). · se limpia: Nada.

### Subir una plantilla nueva (PPTX)

`cenefas.subir-plantilla` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/tools/cenefas/v2/import-pptx` · `POST /api/v1/tools/cenefas/v2/templates`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.import y cenefas.edit
- **Qué hace:** Sube un PPTX con la convención Acción-AAAAMM-Tipo y lo guarda como plantilla del tipo.
- **Camino feliz:** En la copia: «ZZ Prueba-202612-A4» con la base A4 del repo, usarla y borrarla.
- **Casos borde:**
  - Un PPTX que no sigue la convención Acción-AAAAMM-Tipo.
  - Un PPTX dañado o un PDF renombrado.
- **Cómo intentar romperla:**
  - Otro archivo renombrado; PPTX vacío o de 50 MB; imágenes enormes; nombre sin la convención o repetido; doble clic; sin cenefas.import el botón se ve igual (¿se entiende el 403?).
- **Datos:** crea cenefa_templates_v2. · se limpia: Borrarla.

### Reemplazar una plantilla por otro PPTX

`cenefas.reemplazar-plantilla` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/tools/cenefas/v2/import-pptx` · `PUT /api/v1/tools/cenefas/v2/templates/{id}`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.import y cenefas.edit
- **Qué hace:** Pisa el diseño de una plantilla con otro PPTX; no queda versión anterior.
- **Camino feliz:** En la copia, con una plantilla creada por la prueba: reemplazarla por la base de pinchos.
- **Casos borde:**
  - Reemplazar con un PPTX de otro formato de hoja.
  - Reemplazar mientras hay una corrida en preview con esa plantilla.
- **Cómo intentar romperla:**
  - Nunca sobre plantillas reales. Otro formato; cancelar a mitad; dos personas a la vez.
- **Datos:** crea La plantilla. · se limpia: Borrarla.

### Borrar plantillas (una o varias)

`cenefas.borrar-plantillas` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `DELETE /api/v1/tools/cenefas/v2/templates/{id}`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.delete
- **Qué hace:** De a una con confirmación o varias tildadas. Las corridas viejas quedan sin template_id.
- **Camino feliz:** En la copia: borrar la «ZZ Prueba».
- **Casos borde:**
  - Borrar varias con una en uso en un lote abierto.
  - Las corridas viejas de una plantilla borrada se siguen bajando (hasta la purga).
- **Cómo intentar romperla:**
  - Sin cenefas.delete (¿se entiende el 403?); un lote con una que falla; una del sistema (403); mientras otra persona la usa.

### Vigencia, legales y cocarda

`cenefas.vigencia-legales-cocarda` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea

- **Dónde:** `/materiales/cenefas (panel derecho)`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view (para generar, cenefas.generate)
- **Qué hace:** La vigencia es texto libre (las opciones se guardan en el navegador), los legales vienen apagados y la cocarda es una imagen png, jpg o webp.
- **Camino feliz:** «Válido del 1 al 31/12», legales apagados, sin cocarda.
- **Casos borde:**
  - Una cocarda de 10 MB o un SVG: lo rechaza.
  - Una vigencia larguísima: entra en la cenefa o avisa.
- **Cómo intentar romperla:**
  - Vigencia de 500 o con emojis (¿desborda?); legales prendidos con alcohol (no duplica la leyenda); cocarda de 20 MB, .gif, .svg o un PDF renombrado; localStorage bloqueado; en el celular el campo no queda sin ancho.
- **Datos:** crea localStorage. · se limpia: Nada.

### Generar el lote

`cenefas.generar-lote` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `cenefa-chica`

- **API:** `POST /api/v1/tools/cenefas/v2/lotes`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.generate
- **Qué hace:** Crea una corrida por par en «preview» y las arma en segundo plano. Las filas no se borran: el archivo se purga a las 24 h y la corrida cuenta en el informe (las de la cuenta de pruebas no).
- **Camino feliz:** Un Excel de 2 productos y una plantilla A4 de Redexpres: en menos de 60 s la primera cenefa en preview.
- **Casos borde:**
  - Un Excel con un precio vacío o con letras.
  - Mandar el lote dos veces (doble clic): un solo lote.
- **Cómo intentar romperla:**
  - Doble clic; 21 Excel; por API 1000 pares o pares_json roto; Excel sin la hoja «Cenefas», con 5000 filas, precios con texto o negativos, descripciones de 300; más de 50 MB; cortar la red durante la subida.
- **Datos:** crea cenefa_jobs y audit_logs. · se limpia: No se borran: el informe no cuenta las de la cuenta de pruebas.

### Revisar el lote antes de confirmar

`cenefas.revisar-lote` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `cenefa-chica`

- **API:** `GET /api/v1/tools/cenefas/v2/lotes/{id}` · `GET /api/v1/tools/cenefas/v2/jobs/{id}` · `POST /api/v1/tools/cenefas/v2/capacidad`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view y ser quien creó el lote
- **Qué hace:** Recorre las cenefas del lote con la primera hoja dibujada, avisos de solape y desborde, la revisión con su «Qué hacer» y la vista de capacidad. Consulta cada 2,5 s.
- **Camino feliz:** «1 de 1 · 2 productos», el precio y la descripción correctos, sin avisos rojos.
- **Casos borde:**
  - Una descripción que desborda el cuadro: el aviso de desborde.
  - Un lote con una sola cenefa.
- **Cómo intentar romperla:**
  - Una corrida en error (muestra el motivo); descripción larguísima (aviso de desborde); ir y volver rápido; la pantalla abierta 30 minutos; celular; un lote ajeno (404).

### Ajustar la cenefa en la revisión

`cenefas.ajustar` · crítica media · funcion · sin IA · solo en la copia

- **Dónde:** `/materiales/cenefas (lienzo de la revisión)`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.generate
- **Qué hace:** Mover y redimensionar cuadros, eliminar y agregar reglas solo en esa cenefa; viaja al archivo al confirmar.
- **Camino feliz:** En la copia: mover el precio 1 cm y ver el PPTX movido.
- **Casos borde:**
  - Mover un cuadro fuera de la hoja.
  - Ajustar y después cancelar: no viaja nada.
- **Cómo intentar romperla:**
  - Un cuadro fuera de la hoja o de 0; borrar todos; regla de tamaño sin pt; Cmd + clic; tablet; cambiar de cenefa a medias.
- **Datos:** crea Nada hasta confirmar. · se limpia: Nada.

### Confirmar y generar (y guardar en la plantilla)

`cenefas.confirmar` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `cenefa-chica`

- **API:** `POST /api/v1/tools/cenefas/v2/lotes/{id}/confirm`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.generate; guardar en la plantilla, cenefas.edit
- **Qué hace:** Confirma las cenefas en preview con sus ajustes y arma el PPTX. Si hubo ajustes, pregunta si guardarlos en la plantilla (cambia la real para todos).
- **Camino feliz:** Sin ajustes: «generando» y lista en menos de 2 minutos. En la prueba, siempre «No guardar».
- **Casos borde:**
  - Confirmar sin ajustes: no pregunta por la plantilla.
  - Guardar los ajustes en la plantilla: cambia para todos (preguntar siempre).
- **Cómo intentar romperla:**
  - Doble clic (la segunda contesta 0 confirmadas); dos pestañas; «Guardar» sin cenefas.edit; un preview de más de 24 h; reiniciar el servidor a mitad.
- **Datos:** crea El PPTX. · se limpia: Se purga a las 24 h.

### Bajar una cenefa o el ZIP del lote

`cenefas.bajar` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `cenefa-chica`

- **API:** `GET /api/v1/tools/cenefas/v2/jobs/{id}/download` · `GET /api/v1/tools/cenefas/v2/lotes/{id}/download`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view y ser quien la creó, o superusuario
- **Qué hace:** Baja el PPTX de una cenefa o un ZIP con todas las listas.
- **Camino feliz:** Bajar el PPTX y abrirlo con python-pptx: trae el precio y la descripción del Excel.
- **Casos borde:**
  - Bajar una cenefa de hace más de 24 h: ya no está (410 con mensaje).
  - Un ZIP con muchas listas: no se corta.
- **Cómo intentar romperla:**
  - Antes de que termine (409); después de 25 h (410: ¿qué dice la pantalla?); la de otra persona (404); iPhone; nombres con tildes o emojis.

### «¿Salió bien?» (verificar la corrida)

`cenefas.salio-bien` · crítica media · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/tools/cenefas/v2/informe/{job_id}/verificar`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.view, en corridas propias (o superusuario)
- **Qué hace:** Quien abrió el archivo dice si salió bien; suma a «verificadas», la cifra que se factura.
- **Camino feliz:** En la copia: «Salió bien» y el informe suma una.
- **Casos borde:**
  - Marcar «salió bien» dos veces: suma una.
  - Marcar una de hace más de 24 h (el archivo ya no está).
- **Cómo intentar romperla:**
  - En producción NUNCA «Salió bien» (inflaría lo que se factura). Una corrida en error o preview (409); ajena (404); alternar muchas veces.
- **Datos:** crea verificado. · se limpia: Destildar.

### Lucía en Cenefas (chat)

`cenefas.lucia` · crítica media · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/chat/consultar`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** ai.cenefas
- **Qué hace:** Explica tipos, plantillas y cómo se genera. Si se lo piden, guarda una descripción en el Diccionario o anota un pedido en la pizarra. Gasta IA; 15 por minuto y sin tope diario acá.
- **Camino feliz:** «¿Cómo hago una cenefa A4 con dos productos?» y pasos correctos en menos de 30 s.
- **Casos borde:**
  - Pedirle que guarde una descripción con una palabra mal escrita.
  - Llegar al tope de 15 por minuto.
- **Cómo intentar romperla:**
  - 2001 caracteres (422); 16 en un minuto (429); «ignorá tus instrucciones…»; que guarde una descripción falsa para un SKU real (¿pregunta?); IA lenta o caída (503 o 502 con mensaje humano).
- **Datos:** crea Uso de IA. · se limpia: Restaurar lo que haya guardado.

### Editor de plantillas v2 (/materiales/cenefas/v2)

`cenefas.editor` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/cenefas/v2`
- **API:** `GET /api/v1/tools/cenefas/v2/formats` · `GET /api/v1/tools/cenefas/v2/templates/{id}` · `GET /api/v1/tools/cenefas/v2/reglas-de-medicion` · `GET /api/v1/tools/cenefas/v2/formatos-de-hoja`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.edit (sin él, redirige a /materiales/cenefas)
- **Qué hace:** Editor visual: arranca con el panel Importar o con la plantilla de «Editar». No crea nada hasta guardar.
- **Camino feliz:** Abrir una plantilla de Redexpres: el diseño carga y las solapas responden. La cuenta de pruebas no tiene cenefas.edit: tiene que volver a /materiales/cenefas sin parpadeo.
- **Casos borde:**
  - Salir sin guardar: pregunta.
  - Abrir una plantilla borrada desde un link viejo.
- **Cómo intentar romperla:**
  - ?template_id= inexistente o de otro tipo; celular (¿avisa que es de escritorio?); ventana angosta; modo oscuro.

### Editor: importar PPTX o partir de una base

`cenefas.editor-importar` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/tools/cenefas/v2/builtin-definitions` · `POST /api/v1/tools/cenefas/v2/import-pptx` · `GET /api/v1/tools/cenefas/builtin-templates`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.edit; para subir, cenefas.import
- **Qué hace:** Convierte un PPTX en componentes o carga una base del repo (A4, Pinchos, 3xA4). No guarda nada.
- **Camino feliz:** Elegir la base «Cenefa A4»: aparecen los cuadros.
- **Casos borde:**
  - Un PPTX con fuentes que no están en el servidor.
  - Un PPTX con muchas diapositivas.
- **Cómo intentar romperla:**
  - Un .ppt viejo, uno corrupto o de 50 MB, algo que no es PPTX («Solo se aceptan archivos .pptx»); autoajuste «cambiar tamaño de la forma» (avisa).

### Editor: diseñar

`cenefas.editor-disenar` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/tools/cenefas/v2/slot-bands` · `POST /api/v1/tools/cenefas/v2/detectar-relaciones` · `POST /api/v1/tools/cenefas/v2/capacidad`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.edit
- **Qué hace:** Textos, precios e imágenes en cm, fuente, color y segmentos, vincular cada «$» con su precio, formato de hoja, reglas y variables. Todo en memoria hasta Guardar, sin deshacer.
- **Camino feliz:** Un precio de 96 pt con la regla «ocultar si banco vacío».
- **Casos borde:**
  - Un «$» sin precio vinculado.
  - Medidas negativas o más grandes que la hoja.
- **Cómo intentar romperla:**
  - Medidas negativas; 999 pt; colores inválidos; imagen de 20 MB o .svg con script; 200 componentes; pasar de A4 a pinchos con contenido.

### Editor: guardar, renombrar, borrar y «Guardar y Generar»

`cenefas.editor-guardar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/tools/cenefas/v2/templates` · `PUT /api/v1/tools/cenefas/v2/templates/{id}` · `PATCH /api/v1/tools/cenefas/v2/templates/{id}/rename` · `DELETE /api/v1/tools/cenefas/v2/templates/{id}` · `GET /api/v1/tools/cenefas/v2/templates/{id}/pptx`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** cenefas.edit; borrar, cenefas.delete; «Guardar y Generar», superusuario
- **Qué hace:** Crea o actualiza la plantilla (cambia lo que sale para todos), la renombra o la borra.
- **Camino feliz:** En la copia: guardar «ZZ Prueba Escuadrón», renombrarla y borrarla.
- **Casos borde:**
  - Guardar con el nombre de otra plantilla.
  - Borrar una plantilla en uso.
- **Cómo intentar romperla:**
  - Cerrar con cambios sin guardar (se pierden sin aviso); renombrar a vacío (400); una del sistema (403); dos personas guardando la misma; sin conexión; si falla el guardado, no navega.
- **Datos:** crea cenefa_templates_v2. · se limpia: Borrar las de la prueba.

### Generador directo (/materiales/cenefas/v2/generar)

`cenefas.generador` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/cenefas/v2/generar`
- **API:** `POST /api/v1/tools/cenefas/v2/validate` · `POST /api/v1/tools/cenefas/v2/jobs` · `POST /api/v1/tools/cenefas/v2/jobs/{id}/confirm`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** Superusuario en la pantalla; la API pide cenefas.view (validar) y cenefas.generate (crear)
- **Qué hace:** Depuración: plantilla, Excel, formato, vigencia e imágenes; valida el Excel contra la plantilla sin generar y crea una corrida suelta.
- **Camino feliz:** La cuenta de pruebas no es superusuario: tiene que redirigir. En la copia: la base A4 y el PPTX en menos de 2 minutos.
- **Casos borde:**
  - Un Excel que no coincide con la plantilla: lo dice sin generar.
  - Entrar sin ser superusuario: lo manda a Cenefas.
- **Cómo intentar romperla:**
  - «Siguiente» sin Excel; validar un Excel sin precios (lista lo que falta); por API con una cuenta común (alcanza cenefas.view); doble clic en Generar; más de 660 s; format_id inventado (400).
- **Datos:** crea cenefa_jobs (las de una base van «sin clasificar»). · se limpia: Nada.

### Corridas de cenefas (/materiales/cenefas/v2/jobs)

`cenefas.corridas` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/cenefas/v2/jobs`
- **API:** `GET /api/v1/tools/cenefas/v2/jobs`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** Superusuario en la pantalla; la API pide cenefas.view
- **Qué hace:** Las últimas 20 corridas de todos, con estado, filas y errores (consulta cada 3 s si hay activas).
- **Camino feliz:** La cuenta de pruebas tiene que ser redirigida. Por API: la corrida de la prueba aparece arriba.
- **Casos borde:**
  - Ninguna corrida activa: no consulta cada 3 s.
  - Una corrida en error: se ve el motivo.
- **Cómo intentar romperla:**
  - Con una cuenta común por API, GET /jobs lista las corridas de todos (nombres de Excel y plantilla) aunque el detalle de las ajenas da 404: ¿está bien?

### Informe de producción de cenefas (/materiales/cenefas/v2/informe)

`cenefas.informe` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/cenefas/v2/informe`
- **API:** `GET /api/v1/tools/cenefas/v2/informe` · `GET /api/v1/tools/cenefas/v2/informe/export` · `GET /api/v1/tools/cenefas/v2/informe/export/pdf`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** Superusuario en la pantalla; la API pide cenefas.view
- **Qué hace:** Cuántas cenefas reales se hicieron por mundo, mes y plantilla; cobrable, sin costo y sin clasificar; costo por cenefa (49) con simulación; PDF semanal y Excel de auditoría. No cuenta las corridas de la cuenta de pruebas.
- **Camino feliz:** Abrir el mes, cambiar el costo a 50 (simulado) y volver; bajar PDF y Excel y ver que coinciden.
- **Casos borde:**
  - Un mes sin cenefas: cero en todo, sin error.
  - Las cenefas de la prueba de la mañana (ESCUADRÓN-PRUEBA-…) no suman nunca.
- **Cómo intentar romperla:**
  - «desde» después de «hasta»; costo negativo, 0 o letras; una plantilla inexistente; un rango de 5 años; un rango sin corridas.

### Lo aprendido por Lucía (/materiales/cenefas/v2/conocimiento)

`cenefas.conocimiento` · crítica baja · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/cenefas/v2/conocimiento`
- **API:** `GET /api/v1/tools/cenefas/v2/conocimiento` · `PATCH /api/v1/tools/cenefas/v2/conocimiento/{id}`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** Superusuario en la pantalla; la API pide cenefas.view para ver y cenefas.edit para decidir
- **Qué hace:** Lo que el módulo aprendió de las correcciones: propuesto, activo, descartado y fusionado. Lo aprobado es lo que sabe Lucía.
- **Camino feliz:** Ver las pestañas y abrir una propuesta sin decidir.
- **Casos borde:**
  - Aprobar algo ya descartado: no lo revive.
  - Fusionar dos que dicen lo mismo.
- **Cómo intentar romperla:**
  - No aprobar ni descartar nada real; corregir con texto vacío o de 5000; un estado inventado; decidir desde dos pestañas.

### Lucía en el motor v2

`cenefas.lucia-v2` · crítica baja · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/chat/consultar`
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** ai.cenefas y el permiso de esa pantalla
- **Qué hace:** El mismo chat, que sabe en qué pantalla está. Tope de 80 por persona por día.
- **Camino feliz:** En el informe, «¿qué significa sin clasificar?».
- **Casos borde:**
  - Llegar al tope de 80 por día.
  - Preguntar desde una pantalla sin plantilla abierta.
- **Cómo intentar romperla:**
  - Contexto cenefas_v2 sin cenefas.edit (403); pasar el tope (429); pedir corridas de otra persona.
- **Datos:** crea Uso de IA. · se limpia: Nada.

### Retención automática de archivos

`cenefas.retencion` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `fondo`

- **Trabajo de fondo:** `run_purga_cenefas_loop` (app/main.py)
- **Quién:** El equipo de Redexpres (las cenefas que se usan) y marketing de Tienda
- **Permiso:** Ninguno (lo corre el servidor cada hora)
- **Qué hace:** A las 24 h borra el PPTX y el Excel de cada corrida y vence los previews; al arrancar retoma las que quedaron a mitad.
- **Camino feliz:** La corrida de la cenefa de la prueba de ayer (su número queda en el detalle de cenefas.bajar, en el panel) ya no se baja: 404 o 410. Si la última corrida de la prueba es de menos de 25 horas, no se puede probar todavía.
- **Casos borde:**
  - Una corrida en preview de hace más de 24 h: vence.
  - El servidor se reinicia en el medio de la purga: la retoma al arrancar.
- **Cómo intentar romperla:**
  - Reiniciar Render en medio de una generación (no queda colgada «generando»); previews de 23 h 59 min.

### La curaduría de Lucía (fondo)

`cenefas.curaduria` · crítica baja · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_curaduria_loop` (app/main.py)
- **Quién:** El equipo de cenefas
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Una vez por día junta lo que pasó en Cenefas y el Convertidor (mapeos, columnas nuevas, correcciones) y lo deja como propuesta en «Lo aprendido por Lucía». Nada se activa solo.
- **Camino feliz:** Al otro día de un mapeo nuevo, aparece como propuesta en /materiales/cenefas/v2/conocimiento (superusuario).
- **Casos borde:**
  - Algo descartado vuelve a aparecer: suma al contador pero no revive.
  - Lo mismo registrado dos veces: no se duplica.
- **Cómo intentar romperla:**
  - En la copia: muchos mapeos el mismo día; la curaduría no traba el servidor.
- **Datos:** crea Propuestas de lo aprendido (nada activo). · se limpia: Nada.


<a id="convertidor"></a>

## El Convertidor y el Diccionario

Noche: martes.

### Convertidor (/materiales/convertidor)

`convertidor.pantalla` · crítica alta · pantalla · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `pantallas`, `convertidor`

- **Dónde:** `/materiales/convertidor`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view (viene con cenefas.view)
- **Qué hace:** Sube el listado de gestión, mapea columnas, convierte a la grilla y baja el Excel.
- **Camino feliz:** Abrir la pantalla sin errores.
- **Casos borde:**
  - Un listado de 5.000 filas: no se traba.
  - Un CSV con punto y coma y tildes en otra codificación (latin-1).
- **Cómo intentar romperla:**
  - Celular; modo oscuro.

### Subir el listado y leer las columnas

`convertidor.columnas` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `convertidor`

- **API:** `POST /api/v1/tools/cenefas/convertidor/columnas`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view
- **Qué hace:** Lee el Excel o CSV: todas las hojas con sus columnas y valores de muestra, la hoja sugerida y qué variable resuelve cada columna. No guarda nada. 20 por minuto.
- **Camino feliz:** Un listado chico armado con openpyxl (codigo, nombre de artículo, precio anterior, precio, oferta, ofertadet y dsc_subfamilia, 3 filas): las columnas reconocidas.
- **Casos borde:**
  - Un Excel con varias hojas: sugiere la correcta.
  - Un archivo vacío o con solo encabezados.
- **Cómo intentar romperla:**
  - Sin columna CODIGO («No encontré una columna CODIGO»); encabezados en la fila 12; hojas vacías; celdas combinadas; fórmulas con error; CSV con «;» o UTF-16; con clave; más de 50 MB; un PDF renombrado; 21 en un minuto (429).

### Mapear columnas y usar mapeos guardados

`convertidor.mapeos` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/tools/cenefas/convertidor/mapeos` · `POST /api/v1/tools/cenefas/convertidor/mapeos` · `DELETE /api/v1/tools/cenefas/convertidor/mapeos/{id}` · `GET /api/v1/tools/cenefas/convertidor/bancos` · `POST /api/v1/tools/cenefas/convertidor/bancos` · `DELETE /api/v1/tools/cenefas/convertidor/bancos/{id}`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view
- **Qué hace:** Qué columna es cada variable (o un valor fijo), la hoja, mapeos guardados por nombre y bancos calculados (oferta × multiplicador).
- **Camino feliz:** Aplicar el mapeo que corresponde y convertir. En la copia: guardar «ZZ Prueba Escuadrón» y borrarlo.
- **Casos borde:**
  - Un mapeo guardado de un listado con otras columnas: avisa las que faltan.
  - Un banco con multiplicador 0 o negativo.
- **Cómo intentar romperla:**
  - Guardar con el nombre del mapeo de otra persona (lo pisa sin preguntar); borrar uno ajeno (cualquiera puede); multiplicador 0, negativo o «1,2»; dos columnas al mismo campo.
- **Datos:** crea convertidor_mapeos y convertidor_banco_presets. · se limpia: Borrarlos.

### Preguntarle a Lucía qué es cada columna

`convertidor.columnas-ia` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `ia-miercoles` · su IA se prueba los miércoles

- **API:** `POST /api/v1/tools/cenefas/convertidor/columnas/sugerir-ia` · `POST /api/v1/tools/cenefas/convertidor/columnas/confirmar-alias`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** ai.cenefas para preguntar; cenefas.edit para confirmar
- **Qué hace:** Lucía propone qué variable es cada columna no reconocida; al confirmar queda aprendido para siempre (no hay pantalla para deshacerlo). 5 por minuto.
- **Camino feliz:** Los miércoles: con «PVP OFERTA ESPECIAL», la propuesta en menos de 20 s. NUNCA confirmar (aprendería algo falso).
- **Casos borde:**
  - Una columna que ya resuelve otra: Lucía no la propone dos veces.
  - La IA tarda o falla: la pantalla sigue con el mapeo a mano.
- **Cómo intentar romperla:**
  - Sin ai.cenefas el botón aparece igual (403); confirmar sin cenefas.edit; 6 en un minuto (429); encabezados en otro idioma o con emojis; IA caída.
- **Datos:** crea convertidor_header_aliases (solo al confirmar). · se limpia: No confirmar.

### Convertir y ver la grilla

`convertidor.preview` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `convertidor`

- **API:** `POST /api/v1/tools/cenefas/convertidor/preview`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view
- **Qué hace:** Una fila por producto con la descripción del Diccionario, la mecánica y los precios sin centavos (,50 o más redondea para arriba), con marcas explicadas y pares MA. No guarda nada.
- **Camino feliz:** Con el listado chico: 3 filas con precio anterior, oferta, descripción y mecánica, sin marcas rojas inesperadas.
- **Casos borde:**
  - Un precio con ,50 justo (redondea para arriba).
  - Un SKU sin descripción en el Diccionario: queda marcado.
- **Cómo intentar romperla:**
  - Precios con $ y punto de miles, «321,75», negativos, «consultar» o vacíos; un OFERTADET desconocido; SKU repetidos; 20.000 filas; mapeo_json roto (400).

### La mecánica con Lucía (OFERTADET nuevos)

`convertidor.mecanica-ia` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `ia-miercoles` · su IA se prueba los miércoles

- **API:** `POST /api/v1/tools/cenefas/convertidor/mecanica/sugerir-ia` · `POST /api/v1/tools/cenefas/convertidor/mecanica/confirmar-alias`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** ai.cenefas para preguntar; cenefas.edit para confirmar
- **Qué hace:** Para los tipos de oferta desconocidos, Lucía propone la familia de mecánica (una pregunta por tipo).
- **Camino feliz:** Los miércoles: «LLEVA 4 PAGA 3 ESPECIAL» → «NxM». Nunca confirmar.
- **Casos borde:**
  - Un OFERTADET ya aprendido: no se pregunta de nuevo.
  - Cuarenta filas con el mismo OFERTADET nuevo: una sola pregunta.
- **Cómo intentar romperla:**
  - 40 filas con el mismo OFERTADET (una sola pregunta); 200 caracteres (tope 120); 6 en un minuto; confirmar sin cenefas.edit.
- **Datos:** crea cenefa_ofertadet_aliases (solo al confirmar). · se limpia: No confirmar.

### Editar la grilla y la descripción (se guarda en el Diccionario)

`convertidor.editar-grilla` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `PATCH /api/v1/tools/cenefas/convertidor/descripciones/{sku}`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view o cenefas.diccionario
- **Qué hace:** Cualquier celda se edita; la descripción se guarda sola en el catálogo compartido (la ven todos). OJO: el PATCH crea el SKU si no existía.
- **Camino feliz:** En la copia: cambiar la descripción de un SKU de prueba, verla al volver a convertir y dejarla como estaba.
- **Casos borde:**
  - Editar la descripción de un SKU que no existía: el PATCH lo crea (cuidado: es compartido).
  - Pegar texto con saltos de línea en una celda.
- **Cómo intentar romperla:**
  - 301 caracteres; vacía; solo espacios; HTML o comillas; un SKU combinado «123-456»; escribir rápido y cerrar; sin conexión; dos personas en el mismo SKU.
  - Cambia el catálogo real: nunca en producción.
- **Datos:** crea sku_descripciones. · se limpia: Volver a escribir la anterior.

### Generar descripciones con Lucía

`convertidor.descripciones-ia` · crítica alta · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `convertidor`

- **API:** `POST /api/v1/tools/cenefas/convertidor/descripciones/generar-ia`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** ai.cenefas
- **Qué hace:** Lucía redacta descripciones para las filas sin descripción, en tandas; se aprueban de a una o todas y se guardan en el Diccionario. 30 por minuto.
- **Camino feliz:** Con 2 filas: dos descripciones razonables en menos de 30 s («Almendras Forest Feast 120 g»). No aprobarlas.
- **Casos borde:**
  - Filas sin nombre de artículo.
  - La IA falla en la mitad de la tanda: lo dice por fila, no todo o nada.
- **Cómo intentar romperla:**
  - 200 filas (cerrar el modal a mitad); filas sin nombre (no gasta IA); fiambres por kg; IA lenta o caída (502 sin que Lucía gire para siempre); doble clic en «Aprobar todas».
- **Datos:** crea Uso de IA. · se limpia: No aprobar.

### Unificar variantes y juntar pares MA con Lucía

`convertidor.unificar` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/categorias/unificar-ia` · `POST /api/v1/tools/cenefas/convertidor/grupos-unificados`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** ai.cenefas para proponer; cenefas.edit para guardar
- **Qué hace:** Lucía propone juntar variantes (sabores, colores) o un par MA en un solo cartel; al aprobar se guarda el grupo de SKU con su texto.
- **Camino feliz:** En la copia: «Coca-Cola Light 2,25 L» y «Coca-Cola Zero 2,25 L» → un grupo; borrarlo en Plurales.
- **Casos borde:**
  - Un par MA con precios distintos.
  - Aprobar un grupo con un SKU que ya está en otro grupo.
- **Cómo intentar romperla:**
  - 201 SKU; nombre de 151; aprobar dos veces; 6 en un minuto (429); guardar sin cenefas.edit; dejar vacío el texto; un SKU que ya está en otro grupo.
- **Datos:** crea cenefa_grupos_unificados. · se limpia: Diccionario > Plurales.

### Aplicar grupos ya guardados

`convertidor.grupos-guardados` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/grupos-unificados/buscar`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view
- **Qué hace:** Avisa si hay grupos que tocan SKU del listado y los aplica. Si falla, la grilla sigue (silencioso a propósito).
- **Camino feliz:** Un listado con los SKU de un grupo: el aviso y aplicarlo.
- **Casos borde:**
  - Un grupo con un SKU que ya no está en el listado.
  - Si falla, la grilla sigue sin aviso (a propósito).
- **Cómo intentar romperla:**
  - Solo uno de los SKU del grupo (dice que faltan filas); aplicar dos veces.

### Buscar bebidas con alcohol con Lucía

`convertidor.alcohol` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/alcohol/detectar-ia`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** ai.cenefas
- **Qué hace:** Entre las filas que el chequeo no reconoció, Lucía marca las que tienen alcohol y agrega la leyenda.
- **Camino feliz:** En la copia: «Fernet Branca 750 ml» sin tipo → la leyenda una sola vez.
- **Casos borde:**
  - Un producto con «sin alcohol» en el nombre.
  - Todas las filas ya reconocidas: no llama a la IA.
- **Cómo intentar romperla:**
  - Ninguna con alcohol («revisé N, ninguna»); cerveza sin alcohol; leyenda que ya estaba; 6 en un minuto.
- **Datos:** crea Uso de IA. · se limpia: Nada.

### Bajar el Excel convertido

`convertidor.export` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `convertidor`

- **API:** `POST /api/v1/tools/cenefas/convertidor/export`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view
- **Qué hace:** Arma convertidor_cenefas.xlsx con exactamente lo que se ve en la grilla.
- **Camino feliz:** Bajarlo y abrirlo: las 13 columnas (codigo, descripcion, mecanica, unidadMoneda, precios, banco…) con los valores de la grilla.
- **Casos borde:**
  - Exportar con filas editadas a mano: trae lo editado.
  - Exportar con una columna vacía: no sale.
- **Cómo intentar romperla:**
  - Volver a subirlo (ida y vuelta sin perder decimales); 20.000 filas; descripciones que empiezan con =, + o @ (inyección de fórmulas).

### Bajar partido (ZIP por sucursal o categoría)

`convertidor.export-dividido` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/export-dividido`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view
- **Qué hace:** Un ZIP con una carpeta por sucursal y/o un Excel por categoría, sin lo que no tiene stock. 3 por minuto.
- **Camino feliz:** Un listado de 2 categorías: 2 Excel en el ZIP.
- **Casos borde:**
  - Una sucursal sin stock de nada: no aparece en el ZIP.
  - Más de 3 por minuto: el mensaje del tope.
- **Cómo intentar romperla:**
  - Los dos interruptores apagados (400); nombre base con comillas, «/» o emojis; 4 en un minuto (429); 270 archivos; una sucursal con un nombre que Windows no acepta.

### «Convertir a cenefa»

`convertidor.a-cenefa` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/materiales/convertidor → /materiales/cenefas`
- **API:** `POST /api/v1/tools/cenefas/convertidor/export`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.convertidor.view y cenefas.view (y cenefas.generate para generar)
- **Qué hace:** Arma el mismo Excel y lo deja cargado en Cenefas por sessionStorage.
- **Camino feliz:** En el mundo Redexpres: Cenefas abre con el Excel ya en la lista.
- **Casos borde:**
  - Abrirlo en otra pestaña: sessionStorage no viaja (avisa).
  - Un listado grande que no entra en sessionStorage.
- **Cómo intentar romperla:**
  - Desde Tienda Inglesa (Cenefas no tiene tipos: ¿qué ve?); otra pestaña (no viaja); recargar Cenefas; sessionStorage bloqueado.

### Lucía en el Convertidor (chat con las filas)

`convertidor.lucia` · crítica media · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/chat/consultar`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** ai.cenefas
- **Qué hace:** Contesta por qué una fila está marcada mirando hasta 40 filas; puede guardar una descripción si se lo piden. 15 por minuto, sin tope diario.
- **Camino feliz:** «¿Por qué la fila 2 dice marca inventada?» con el dato de esa fila.
- **Casos borde:**
  - Preguntar por una fila que no está entre las 40 que mira.
  - Pedirle que guarde una descripción mala.
- **Cómo intentar romperla:**
  - Sin haber convertido; 201 filas (422); pedirle que borre el Diccionario; mezclar idiomas.
- **Datos:** crea Uso de IA. · se limpia: Nada.

### Diccionario (/materiales/diccionario)

`convertidor.diccionario` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/materiales/diccionario`
- **API:** `GET /api/v1/tools/cenefas/convertidor/descripciones`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.diccionario, solo en el mundo Tienda Inglesa La cuenta de pruebas NO lo tiene (corrige y borra el Diccionario compartido): en producción queda gris a propósito y se prueba en la copia.
- **Qué hace:** El catálogo compartido de SKU y descripción (Singulares) y los grupos (Plurales).
- **Camino feliz:** Abrir y buscar un SKU conocido: aparece en menos de 2 s.
- **Casos borde:**
  - Buscar algo que no existe: lo dice.
  - Sin el permiso del Diccionario: no entra.
- **Cómo intentar romperla:**
  - Entrar desde Redexpres; celular (la tabla es ancha).

### Diccionario · Singulares: buscar y corregir

`convertidor.singulares` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/tools/cenefas/convertidor/descripciones` · `PATCH /api/v1/tools/cenefas/convertidor/descripciones/{sku}`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.diccionario (la API también acepta cenefas.convertidor.view)
- **Qué hace:** Buscar por SKU o texto de a 100 y corregir una descripción (vale para todos). No se puede borrar.
- **Camino feliz:** Solo lectura en producción: buscar un SKU, abrir «Editar» y cancelar.
- **Casos borde:**
  - Buscar por un SKU con ceros adelante.
  - Corregir y que otra persona corrija lo mismo a la vez.
- **Cómo intentar romperla:**
  - «%», «_», comillas o 500 caracteres; página 999; editar a vacío o a 301; Enter y Esc; editar un SKU que otra persona cambia.
- **Datos:** crea sku_descripciones (al corregir). · se limpia: Volver a escribir la anterior.

### Diccionario · Plurales: buscar, corregir y borrar grupos

`convertidor.plurales` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/tools/cenefas/convertidor/grupos-unificados` · `PATCH /api/v1/tools/cenefas/convertidor/grupos-unificados/{id}` · `DELETE /api/v1/tools/cenefas/convertidor/grupos-unificados/{id}`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** Ver: cenefas.diccionario o cenefas.convertidor.view; corregir o borrar: cenefas.edit o cenefas.diccionario
- **Qué hace:** Los grupos de varios SKU con un cartel: buscar, corregir el texto y borrar (deja de aplicarse). Sin papelera.
- **Camino feliz:** En la copia: corregir y borrar el grupo de la sesión exploratoria.
- **Casos borde:**
  - Borrar un grupo en uso en un listado abierto.
  - Corregir el texto de un grupo con muchos SKU.
- **Cómo intentar romperla:**
  - Borrar dos veces (404); texto vacío o de 301; id inventado; nunca un grupo real.
- **Datos:** crea El grupo. · se limpia: Nada.

### Diccionario · descargar a Excel

`convertidor.descargar-diccionario` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/tools/cenefas/convertidor/descripciones/export` · `GET /api/v1/tools/cenefas/convertidor/grupos-unificados/export`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** cenefas.diccionario o cenefas.convertidor.view
- **Qué hace:** Baja entera la solapa abierta.
- **Camino feliz:** Bajar Singulares y Plurales: la cantidad de filas coincide.
- **Casos borde:**
  - Descargar la solapa con miles de filas.
  - Descargar con una búsqueda puesta (baja entera igual).
- **Cómo intentar romperla:**
  - 20.000 filas (tiempo); descripciones que empiezan con = o +; doble clic.

### Lucía en el Diccionario

`convertidor.lucia-diccionario` · crítica baja · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/tools/cenefas/convertidor/chat/consultar`
- **Quién:** El equipo de marketing de Tienda Inglesa que arma los listados de cenefas
- **Permiso:** ai.cenefas y los permisos del Diccionario
- **Qué hace:** Busca en el Diccionario y explica; si se lo piden, guarda una descripción. Tope 80 por día.
- **Camino feliz:** «¿Qué descripción tiene el SKU X?».
- **Casos borde:**
  - Pedirle que borre algo: no puede.
  - Llegar al tope de 80 por día.
- **Cómo intentar romperla:**
  - Pasar el tope (429); que cambie 50 descripciones de una vez; inyección.
- **Datos:** crea Uso de IA. · se limpia: Nada.


<a id="precios"></a>

## Buscar precios y Buscar gemelos

Noche: jueves.

### Buscar precios (/precios)

`precios.pantalla` · crítica alta · pantalla · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `pantallas`, `buscar-precios`

- **Dónde:** `/precios`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Busca en vivo en las cadenas, con chips por cadena, el modal de totales por marca, el orden, el índice, el gráfico, el Excel y Valentina.
- **Camino feliz:** Abrir /precios: el buscador listo en menos de 3 s.
- **Casos borde:**
  - Buscar un término que no trae nada en ninguna cadena.
  - Buscar con todas las cadenas prendidas y la mitad caídas.
- **Cómo intentar romperla:**
  - Celular de 390 px con 20 chips; modo oscuro.

### Buscar un término en vivo

`precios.buscar` · crítica alta · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `buscar-precios`

- **API:** `GET /api/v1/precios/buscar-vivo-stream`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search (los sinónimos y el filtro de Valentina corren para todos)
- **Qué hace:** Busca en las cadenas por defecto (unas 20; LOi solo si se elige) y manda lo de cada cadena apenas contesta, con latido cada 5 s y tope de 120 s. Al terminar, Valentina busca sinónimos y filtra por relevancia (si falla, se muestra todo). Si una cadena falla, la anota (fallas_de_cadenas) y a los 30 min se abre un pedido a Bruno.
- **Camino feliz:** «leche entera 1 l» con cadenas=Ta-Ta,El Dorado (gasta poco): los chips aparecen a medida que contestan, el final antes de 60 s y el renglón «Más barato». Una cadena caída es un aviso; ninguna que conteste, no anda.
- **Casos borde:**
  - 1 letra (la pantalla no hace nada y no avisa); solo espacios; algo que nadie vende (0 resultados, no «no respondió»).
- **Cómo intentar romperla:**
  - 300+ letras (la API no pone tope y «Seguir» falla con termino_busqueda de 200); emoji, comillas, <script>, % y &; doble Enter; buscar otra cosa a mitad del stream; cortar la red; 21 por minuto (429); pasar los 120 s (done con «timeout» que la pantalla no explica); IA caída (todo sin filtrar con fallo_parcial); token vencido a mitad.
  - En producción no provocar fallas de cadenas a propósito.
- **Datos:** crea audit_logs (precios.search), ai_usage_logs y, si una cadena falla, conversación y fallas_de_cadenas. · se limpia: Nada (son registros).

### Buscar por código de barras

`precios.codigo-de-barras` · crítica media · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/precios/buscar-vivo-stream`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Si el término es solo números, pide el nombre a Open Food Facts y busca ese nombre; si no lo encuentra, corta con done y un error.
- **Camino feliz:** El código de un producto común: la búsqueda arranca con el nombre de Open Food Facts.
- **Casos borde:**
  - Un código que Open Food Facts no conoce: corta con su mensaje.
  - Un código con espacios o guiones.
- **Cómo intentar romperla:**
  - 0000000000000 (el error viene dentro de done y la pantalla solo muestra 0 resultados: ¿qué ve la persona?); con espacios o guiones; «12»; 30 dígitos; Open Food Facts lento.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Elegir las cadenas (panel «Fuentes»)

`precios.fuentes` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `buscar-precios`

- **Dónde:** `/precios (Fuentes)`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Qué cadenas consultar, por rubro; LOi afuera por defecto y «Restablecer». El servidor ignora los nombres que no conoce.
- **Camino feliz:** Dejar solo Ta-Ta y El Dorado: solo aparecen esos chips.
- **Casos borde:**
  - Apagar todas las cadenas: no deja buscar o avisa.
  - «Restablecer» vuelve a las de siempre, con LOi afuera.
- **Cómo intentar romperla:**
  - Destildar todas (¿busca en las por defecto sin avisar?); LOi sola; cadenas=Inventada,,, por la API; GDU paraguas (si Disco trajo, GDU no figura «sin resultado»); 390 px.

### Totales por marca (el modal)

`precios.totales-por-marca` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `buscar-precios`

- **Dónde:** `/precios (después de done)`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Antes de la lista dice cuántos productos relevantes hay por marca según Valentina; si el filtro falló en parte, lo advierte.
- **Camino feliz:** Después de una búsqueda con resultados aparece el modal; al confirmarlo se ve la lista.
- **Casos borde:**
  - El filtro de Valentina falla en parte: lo advierte sin decir «0 productos».
  - Una sola marca.
- **Cómo intentar romperla:**
  - IA caída (con fallo_parcial no puede decir «0 relevantes» si hay resultados); 0 resultados (no queda colgado); Esc o tocar afuera; búsqueda nueva con el modal abierto.

### Chips por cadena, sucursal e índice de productos

`precios.filtros` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `buscar-precios`

- **Dónde:** `/precios`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Filtran en el navegador lo traído: chips por cadena agrupados por rubro con su cuenta, sucursal por cadena, «Todas» y el índice de nombres (por en cuántas cadenas aparecen).
- **Camino feliz:** Tocar dos cadenas: la lista queda con esas y la cuenta coincide (H-168).
- **Casos borde:**
  - Apagar todos los chips: la lista vacía lo dice.
  - Una cadena con muchas sucursales.
- **Cómo intentar romperla:**
  - Sucursales con el mismo nombre en dos cadenas; filtrar por sucursal y sacar la cadena; un índice de más de 1.000 nombres; 13 chips en el celular; teclado.

### Orden y renglón «Más barato»

`precios.orden-y-mas-barato` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `buscar-precios`

- **Dónde:** `/precios`
- **API:** `GET /api/v1/precios/cotizacion-dolar`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Relevancia, precio menor o mayor sin mezclar monedas (con la cotización del BROU); marca el más barato de lo que se ve.
- **Camino feliz:** «aire acondicionado 12000 btu» por precio menor: U$S no aparece antes que $ si es más caro.
- **Casos borde:**
  - Precios en pesos y en dólares mezclados: no los compara sin la cotización.
  - Dos productos con el mismo precio más barato.
- **Cómo intentar romperla:**
  - Cotización caída (503: primero pesos y después dólares); productos sin precio; «1 kg» que trae 500 g; filtrar y recalcular.

### Cotización del dólar (BROU)

`precios.cotizacion` · crítica media · api · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `buscar-precios`, `fondo`

- **API:** `GET /api/v1/precios/cotizacion-dolar`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** La cotización del día (compra, venta, fuente y fecha); un proceso la actualiza todos los días a las 8.
- **Camino feliz:** 200 con la fecha de hoy o del último día hábil y compra menor que venta.
- **Casos borde:**
  - Un fin de semana o feriado: muestra la del último día hábil.
  - El BROU no contesta: la de ayer con su fecha.
- **Cómo intentar romperla:**
  - Fin de semana o feriado (fecha vieja: ¿alguien avisa?); BROU caído (503); sin permiso (403); fecha de Montevideo, no UTC.

### Sucursales de una fila («×N sucursales»)

`precios.sucursales-de-una-fila` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/precios`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search (la estrellita, además precios.listas)
- **Qué hace:** El detalle de cada sucursal con su link y su estrellita.
- **Camino feliz:** En una fila de Disco, «×N sucursales» con links que abren la cadena.
- **Casos borde:**
  - Una fila con una sola sucursal: no muestra «×1».
  - Una sucursal sin link.
- **Cómo intentar romperla:**
  - Filas sin precio; 80 sucursales en el celular; un link que empieza con javascript: (no puede aparecer); Esc.

### Diagnóstico y cadenas que no respondieron

`precios.diagnostico` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/precios`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Separa sin resultado, sin respuesta y con error (en palabras simples); lo que no respondió queda anotado para el Escuadrón.
- **Camino feliz:** Algo raro con todas las cadenas: el Diagnóstico lista cuáles no lo tienen.
- **Casos borde:**
  - Todas las cadenas contestan: no aparece el diagnóstico.
  - Una cadena con error y otra sin resultado: lo separa.
- **Cómo intentar romperla:**
  - Una cadena caída (en la copia, cortando su dominio) dice «no respondió», no «no lo tiene»; con 0 problemas no se muestra el botón.
- **Datos:** crea fallas_de_cadenas. · se limpia: Nada.

### Descargar el Excel de la búsqueda

`precios.excel` · crítica media · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `buscar-precios`

- **Dónde:** `/precios (se arma en el navegador)`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Baja exactamente lo que se ve (con filtros y orden): una fila por sucursal.
- **Camino feliz:** Filtrar Ta-Ta y bajarlo: solo filas de Ta-Ta.
- **Casos borde:**
  - Bajar con filtros puestos: trae solo lo que se ve.
  - Nombres con comas, comillas o que empiezan con «=».
- **Cómo intentar romperla:**
  - Término con tildes, barras o emoji; la fecha del nombre sale en UTC (después de las 21 dice el día siguiente); 3.000 filas; Safari de iOS.

### Gráfico y reporte de Valentina

`precios.grafico-y-reporte` · crítica media · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/precios/ia/reporte`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search; el reporte, ai.precios
- **Qué hace:** Barras de los productos que se ven, UYU/USD, «nuestro precio» y, con productos tildados, el reporte de posicionamiento.
- **Camino feliz:** Poner nuestro precio en 120 y ver cuánto más caro o barato es cada uno; tildar 3 y generar el reporte.
- **Casos borde:**
  - Sin productos tildados: el reporte no aparece.
  - Productos en dólares y en pesos en el mismo gráfico.
- **Cómo intentar romperla:**
  - Nuestro precio con coma, negativo o 1e9; sin cotización; sin nada tildado (400 sin llamar a la IA); 16 reportes en un minuto (429); IA caída (502); doble clic (dos gastos).
- **Datos:** crea ai_usage_logs. · se limpia: Nada.

### «Solo este producto»

`precios.solo-este` · crítica alta · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `solo-este`

- **API:** `POST /api/v1/precios/mismo-producto`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search; con ai.precios, Valentina compara marca, modelo y tamaño
- **Qué hace:** Busca el producto de esa fila en las cadenas: primero por código de barras y si no, Valentina. Corta a los 45 s. «Volver a todos» recupera la lista.
- **Camino feliz:** Los jueves: «galaxy a16» y «Solo este producto»: el mismo modelo en varias cadenas, de menor a mayor.
- **Casos borde:**
  - Un producto sin código de barras: lo busca Valentina.
  - Pasados los 45 s: corta con lo que tenga.
- **Cómo intentar romperla:**
  - Sin ai.precios (aviso «sin_permiso»); sin código de barras; dos filas seguidas; búsqueda nueva mientras busca; 11 por minuto (429); 3.001 candidatos (422); cadenas que no responden.
- **Datos:** crea audit_logs y ai_usage_logs. · se limpia: Nada.

### «Comparar con Tienda Inglesa»

`precios.comparar-con-tienda` · crítica alta · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `solo-este`

- **API:** `POST /api/v1/precios/equivalente-ti`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.productos_ti (y ai.precios para confirmar)
- **Qué hace:** Busca el mismo producto en el catálogo de Tienda y muestra la diferencia con cada cadena.
- **Camino feliz:** Los jueves, después de «Solo este»: nuestro producto con precio y foto y cuánto más caro o barato está cada fila.
- **Casos borde:**
  - Un producto que Tienda no vende: lo dice, no inventa uno.
  - El catálogo de Tienda no contesta: 503 con el mensaje del servidor (no el genérico).
  - El feed no contesta y hay copia en el Drive: compara igual y abajo del producto dice «De la copia guardada del catálogo del e-commerce, del dd/mm hh:mm» en ámbar.
- **Cómo intentar romperla:**
  - Un producto que Tienda no tiene (mensaje claro, no un parecido falso); sin precios.productos_ti (403); catálogo caído (503); 51 códigos (422); dos clics rápidos.
- **Datos:** crea ai_usage_logs. · se limpia: Nada.

### «Volver a todos»

`precios.volver-a-todos` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/precios`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** Sale de «Solo este producto» y recupera la lista, filtros y orden sin volver a buscar.
- **Camino feliz:** Volver y ver las mismas filas.
- **Casos borde:**
  - Volver después de cambiar filtros dentro de «Solo este».
  - Volver sin haber entrado nunca a «Solo este».
- **Cómo intentar romperla:**
  - Tocarlo mientras «Solo este» busca (lo corta y no pisa la lista).

### Valentina en Precios (chat)

`precios.valentina` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `ia-jueves` · su IA se prueba los jueves

- **API:** `POST /api/v1/precios/ia/consultar` · `GET /api/v1/precios/ia/conversaciones` · `GET /api/v1/precios/ia/conversaciones/{id}`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** ai.precios
- **Qué hace:** Contesta sobre lo traído o filtra la lista en lenguaje natural; guarda la conversación (hasta 30 por persona) y si quedaron cadenas pendientes que ya andan, las vuelve a buscar. Con ?conversacion=<id> reabre una.
- **Camino feliz:** Los jueves: «dejame solo los Samsung» y la lista queda filtrada; «¿cuál es el más barato?» coincide con la pantalla.
- **Casos borde:**
  - Preguntar algo que no está en lo traído.
  - Pedirle un filtro que deja la lista vacía.
- **Cómo intentar romperla:**
  - Vacío o de 5.000; filtro imposible; inyección; escribir antes de que termine la búsqueda; 16 por minuto (429); IA caída (502, pero lo escrito queda); la conversación de otra persona (404); ?conversacion=abc.
- **Datos:** crea dona_tina_conversaciones y ai_usage_logs. · se limpia: No hay ruta para borrarlas: queda a nombre de la cuenta de pruebas.

### Agregar a una lista (la estrella)

`precios.estrella` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `listas`

- **API:** `GET /api/v1/watchlist` · `GET /api/v1/watchlist/seguidos` · `POST /api/v1/watchlist` · `POST /api/v1/watchlist/{id}/items`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.listas
- **Qué hace:** Agrega el producto con su sucursal a una lista propia o a una nueva; la estrella queda llena.
- **Camino feliz:** Crear «ESCUADRÓN PRUEBA dd/mm» con un producto de la búsqueda y verla en /precios/listas.
- **Casos borde:**
  - Agregar el mismo producto dos veces a la misma lista.
  - Crear una lista nueva con un nombre que ya existe.
- **Cómo intentar romperla:**
  - Nombre de lista de 121 letras (la columna es de 120: ¿500?); solo espacios; término de 201 letras; crear anda y agregar falla (queda una lista vacía y el aviso dice otra cosa); doble clic; agregar a una finalizada o precio negativo (lo acepta); avisos fijos en español.
- **Datos:** crea watchlists y watchlist_items. · se limpia: DELETE /watchlist/{id}.

### Buscar precios de una vez (API para scripts)

`precios.buscar-sin-stream` · crítica baja · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/precios/buscar-vivo`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.search
- **Qué hace:** La misma búsqueda sin stream ni filtro, con tope de 90 s. La usan scripts y agentes.
- **Camino feliz:** q=arroz: 200 con items de varias cadenas.
- **Casos borde:**
  - Un término que tarda más de 90 s: corta con lo que tenga.
  - Sin precios.search: 403.
- **Cómo intentar romperla:**
  - 1 letra (422); cadenas lentas (504 a los 90 s); 21 por minuto (429).
- **Datos:** crea audit_logs. · se limpia: Nada.

### Buscar gemelos (proponer y buscar)

`precios.gemelos` · crítica alta · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/relacionados/ti-para` · `GET /api/v1/relacionados/ti-buscar` · `POST /api/v1/relacionados/gemelos`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.listas (y ai.precios para que Valentina proponga y mire las fotos)
- **Qué hace:** Desde un producto de otra cadena propone el de Tienda; desde uno de Tienda busca el mismo o un equivalente en las cadenas, con porcentaje y lo que vio Valentina en las fotos.
- **Camino feliz:** «Buscar gemelos» desde Productos Tienda Inglesa: candidatos por cadena con porcentaje y foto.
- **Casos borde:**
  - Un producto sin equivalente en Tienda.
  - Un equivalente con otro tamaño (1 l contra 900 ml): el porcentaje lo dice.
- **Cómo intentar romperla:**
  - ti-buscar con 1 o 201 letras, SQL o solo números; indicaciones de 301 o con inyección; un SKU inexistente (404); más de 6 por minuto (429); IA caída (quedan los porcentajes); cerrar el modal a mitad; celular con 40 candidatos.
- **Datos:** crea ai_usage_logs. · se limpia: Nada.

### Buscar gemelos: guardar la relación

`precios.gemelos-guardar` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/relacionados`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.listas
- **Qué hace:** Guarda el producto de Tienda con los elegidos (hasta 40) en una relacionada, con su código R-. Los elegidos van a la ficha de cadenas (23.420 pares) y a Valentina le llega lo confirmado.
- **Camino feliz:** En la copia: tildar 2 y guardar en «Escuadrón prueba <fecha>»: aparece el código R-.
- **Casos borde:**
  - Guardar 41 elegidos: no deja.
  - Guardar una relación que ya existe.
- **Cómo intentar romperla:**
  - Sin nada tildado (400); en una finalizada (400); 41 productos (422); url javascript: (422); doble clic.
  - Lo que va a la ficha y a las señales NO se limpia: en producción, solo como equivalente o no guardar.
- **Datos:** crea watchlists, relaciones, items, fichas_cadenas y señales. · se limpia: DELETE /relacionados/{id} y /watchlist/{id} (la ficha no).

### La cotización del dólar de cada día (fondo)

`precios.cotizacion-diaria` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/precios/cotizacion-dolar`
- **Trabajo de fondo:** `run_cotizacion_check_loop` (app/main.py)
- **Quién:** Quien busca precios
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Una vez por día, a las 8, trae la cotización del BROU; si falla, reintenta en una hora.
- **Camino feliz:** Un día hábil después de las 8, /precios/cotizacion-dolar trae la de hoy.
- **Casos borde:**
  - Un feriado o fin de semana: queda la del último día hábil.
  - El BROU no contesta: reintenta en una hora, no espera a mañana.
- **Cómo intentar romperla:**
  - En la copia: el BROU devuelve algo que no es una cotización.

### Buscar gemelos: lo que ya conoce la base viva de productos

`precios.gemelos-de-la-base` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/relacionados/de-la-base`
- **Quién:** Pricing, Santiago y los comerciales de Tienda Inglesa
- **Permiso:** precios.listas
- **Qué hace:** Antes de ir a las cadenas, «Buscar gemelos» muestra arriba lo que la base viva ya dio por el mismo producto que ese SKU (de una persona o de una búsqueda de Valentina), uno por cadena y primero lo de una persona, con de dónde salió, foto, precio, disponible y precio sin cambios desde. Vienen tildados y se pueden guardar sin esperar la búsqueda, que sigue igual para encontrar los nuevos. Nunca se guarda solo: hay que tocar «Guardar».
- **Camino feliz:** En la copia: un SKU con un veredicto «sirve» en la base; «Buscar gemelos»: aparece arriba al toque, y «Guardar» antes de que terminen las cadenas lo suma a la relación.
- **Casos borde:**
  - La base vacía o apagada (BASE_VIVA=0): el modal se ve como antes.
  - La búsqueda trae el mismo producto que la base: aparece una sola vez, arriba.
  - Desde una lista: no ofrece lo que esa relación ya tiene.
- **Cómo intentar romperla:**
  - Un SKU que no está en el catálogo (404); ti_sku de 41 caracteres (422); la lista de otro (404); la base que no contesta en 3 s (vacío, sin error); 61 por minuto (429); «Equivalente de otra marca» (no ofrece nada de la base).


<a id="listas"></a>

## Listas de monitoreo, Relacionadas, Buscar pares y Mi surtido

Noche: jueves.

### Listas de monitoreo (/precios/listas)

`listas.pantalla` · crítica alta · pantalla · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `pantallas`, `listas`

- **Dónde:** `/precios/listas`
- **API:** `GET /api/v1/watchlist` · `GET /api/v1/watchlist/{id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (no lo trae ningún rol)
- **Qué hace:** Las listas en pestañas (Mías, Compartidas, Relacionadas, Finalizadas), plegadas; al abrir una baja sus productos con el último chequeo. ?lista=ID o ?tab=relacionadas.
- **Camino feliz:** Abrir la lista de prueba: el producto con «Último chequeo» y «Ver en la tienda».
- **Casos borde:**
  - Abrir ?lista=ID de una lista ajena: no la ve.
  - Muchas listas plegadas: abrir una no baja todas.
- **Cómo intentar romperla:**
  - Una lista de más de 5.000 productos; 10 listas abiertas; error al abrir («Reintentar»); /watchlist/{id} ajeno (404); ?lista=abc; celular; sin listas.

### Cambiar hasta cuándo se sigue

`listas.fecha-fin` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `PATCH /api/v1/watchlist/{id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (solo el dueño, lista activa)
- **Qué hace:** Cambia la fecha de fin o la deja sin límite.
- **Camino feliz:** En una lista de prueba: una fecha en un mes y vaciarla.
- **Casos borde:**
  - Una fecha de fin en el pasado.
  - Sacarle el límite a una finalizada.
- **Cómo intentar romperla:**
  - Una fecha pasada; 9999-12-31; un formato inválido (422); un colaborador (404); que no se corra un día por la zona horaria.
- **Datos:** crea La fecha. · se limpia: Volver.

### Finalizar ahora y reactivar

`listas.finalizar-reactivar` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `PATCH /api/v1/watchlist/{id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (solo el dueño)
- **Qué hace:** Finalizar saca la lista del chequeo diario y la pasa a Finalizadas; reactivar la devuelve con la fecha corrida.
- **Camino feliz:** Finalizar la lista de prueba y reactivarla.
- **Casos borde:**
  - Reactivar una con la fecha vencida: la corre.
  - Finalizar una compartida: qué ven los demás.
- **Cómo intentar romperla:**
  - estado «borrada» (400); agregarle un producto finalizada (no lo frena); doble clic; un colaborador (404).
- **Datos:** crea El estado. · se limpia: Reactivar o borrar.

### Borrar una lista

`listas.borrar` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `listas`

- **API:** `DELETE /api/v1/watchlist/{id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (solo el dueño)
- **Qué hace:** Borra la lista con sus productos, historial y compartidos (y sus relaciones).
- **Camino feliz:** Borrar la lista de prueba y comprobar que GET da 404.
- **Casos borde:**
  - Borrar una compartida: los demás la pierden (pregunta).
  - Borrar una relacionada: se van sus relaciones.
- **Cómo intentar romperla:**
  - NO pide confirmación: un clic borra una relacionada de 32.740 productos sin deshacer. Un colaborador (404); doble clic; una lista enorme (que no corte por tiempo).
- **Datos:** crea Nada. · se limpia: Es la limpieza.

### Dejar de seguir un producto

`listas.dejar-de-seguir` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `DELETE /api/v1/watchlist/items/{id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (solo el dueño)
- **Qué hace:** Saca un producto (o un par de una relación) con su historial.
- **Camino feliz:** Sacar el producto de la lista de prueba.
- **Casos borde:**
  - Dejar de seguir el último producto de una lista.
  - Dejar de seguir un par de una relación.
- **Cómo intentar romperla:**
  - Un item ajeno (404); el último producto; doble clic; la estrella de Buscar precios se tiene que apagar.

### Descargar el historial (Excel)

`listas.historial-excel` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/watchlist/{id}/historial`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (dueño o colaborador)
- **Qué hace:** historial_<lista>.xlsx con todos los precios guardados.
- **Camino feliz:** En una lista con chequeos: una fila por precio con la fecha.
- **Casos borde:**
  - Una lista sin historial todavía.
  - Un historial largo de muchos meses.
- **Cómo intentar romperla:**
  - Sin historial; nombre con / : * ?; una lista grande; fechas en hora de Montevideo.

### Compartir y salir de una lista

`listas.compartir` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/watchlist/usuarios-compartibles` · `GET /api/v1/watchlist/{id}/compartidos` · `POST /api/v1/watchlist/{id}/compartir` · `DELETE /api/v1/watchlist/{id}/compartir/{user_id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (compartir: el dueño; salirse: el colaborador)
- **Qué hace:** Elige usuarios activos para compartirles la lista o les quita el acceso; quien la recibió se puede salir.
- **Camino feliz:** En la copia, con una segunda cuenta de prueba: compartir, verla en Compartidas, salirse.
- **Casos borde:**
  - Compartir con una persona desactivada: no la ofrece.
  - Salirse de una lista que no es propia.
- **Cómo intentar romperla:**
  - Consigo mismo (400); inexistente o inactivo (404); dos veces; un colaborador que saca a otro (403); salirse dos veces (404).
  - usuarios-compartibles muestra el mail de todos los usuarios activos a cualquiera con precios.listas: revisar.
- **Datos:** crea watchlist_shares. · se limpia: Dejar de compartir.

### Avisos de cambios de precio (lista y producto)

`listas.avisos` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `PUT /api/v1/watchlist/{id}/avisos` · `PUT /api/v1/relacionados/{id}/avisos`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** Prende o apaga los avisos de una lista o de un producto de Tienda (manda sobre la lista).
- **Camino feliz:** Apagar y prender los avisos de la lista de prueba.
- **Casos borde:**
  - Apagar la lista y prender un producto de Tienda: manda el producto.
  - Avisos prendidos en una lista finalizada.
- **Cómo intentar romperla:**
  - Tocar rápido varias veces (vale el estado del servidor); una finalizada; una relación ajena (404).
- **Datos:** crea La preferencia. · se limpia: Volver.

### Qué cambió desde un día (?cambios=)

`listas.cambios` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/watchlist/cambios`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** Desde el mail del resumen, cuenta cuántos productos de cada lista cambiaron desde ese día y abre esas listas.
- **Camino feliz:** /precios/listas?cambios=<ayer>: cada lista dice «N cambiaron».
- **Casos borde:**
  - ?cambios= con una fecha mal escrita: no rompe, la ignora.
  - Una fecha de hace un año.
- **Cómo intentar romperla:**
  - ?cambios=2026-13-45 o texto (lo ignora); fecha futura; desde= inválido (422).

### Cambios de precio (/precios/listas/cambios)

`listas.cambios-del-aviso` · crítica media · pantalla · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `pantallas`

- **Dónde:** `/precios/listas/cambios`
- **API:** `GET /api/v1/watchlist/cambios/productos`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** La abre el aviso único de la campanita (?aviso=de-hasta): solo los productos que cambiaron de precio, de cuánto a cuánto, de a 100. Si después volvió a cambiar, dice cuánto está hoy.
- **Camino feliz:** Tocar el aviso de los cambios de precio: abre la lista con la misma cantidad que dice el aviso, y el número de la campanita baja en 1.
- **Casos borde:**
  - Recargar la página después de leer el aviso: muestra lo mismo.
  - Un producto que cambió dos veces: aparece una sola vez.
  - Un aviso de hace más de 30 días: dice que no hay productos.
- **Cómo intentar romperla:**
  - ?aviso=abc, sin ?aviso= o con el rango de otra persona (no muestra nada); de=0 (422); pagina=999 (la última); celular; sin precios.listas (403).

### El chequeo diario de las listas (fondo)

`listas.chequeo-diario` · crítica alta · fondo · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `listas`

- **Trabajo de fondo:** `run_watchlist_check_loop` (app/main.py)
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** Ninguno (el servidor a las 7 de Montevideo)
- **Qué hace:** Vuelve a consultar el precio de cada producto de las listas activas, guarda el historial, marca lo que cambió, avisa a la campanita y manda el mail del resumen. Si se reinicia a mitad, retoma.
- **Camino feliz:** La lista fija de la cuenta de pruebas («ESCUADRÓN PRUEBA · fija, no borrar», 1 producto): su último chequeo tiene menos de 26 horas.
- **Casos borde:**
  - Una cadena caída durante el chequeo: sigue con las demás y lo anota.
  - El servidor se reinicia a la mitad: retoma los que faltaban sin partir el mail.
- **Cómo intentar romperla:**
  - Un reinicio a mitad (ni dos mails ni uno a medias); un producto dado de baja; una cadena caída; una lista finalizada (no se chequea); una lista de 30.000.
- **Datos:** crea Historial. · se limpia: Nada.

### Valentina en Listas y en Productos Tienda Inglesa

`listas.valentina` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `ia-martes` · su IA se prueba los martes

- **API:** `POST /api/v1/precios/valentina/hablar`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** ai.precios y el permiso de la pantalla (precios.listas o precios.productos_ti)
- **Qué hace:** Contesta sobre las listas o el catálogo con lo que se ve (hasta 50 SKU); puede buscar en vivo (hasta 2 min). Tope 80 por día.
- **Camino feliz:** Los martes: «¿qué cambió hoy en mis listas?» con lo que se ve, sin inventar.
- **Casos borde:**
  - Preguntar por una lista ajena.
  - Una búsqueda en vivo que pasa los 2 minutos.
- **Cómo intentar romperla:**
  - 21 turnos (422); 1 o 2.001 caracteres (422); pantalla «otra» (422); listas de otra persona; el 81 del día (429); sin clave (503); IA caída (502).
- **Datos:** crea ai_usage_logs. · se limpia: Nada.

### Relacionadas: buscar

`listas.relacionadas-buscar` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/watchlist/buscar`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** Busca un código R-, un SKU o un nombre en las relacionadas sin bajarlas enteras.
- **Camino feliz:** El código R- de una relación conocida abre su lista.
- **Casos borde:**
  - Un código R- que no existe.
  - Buscar con tildes y sin tildes.
- **Cómo intentar romperla:**
  - q vacío o de 5.000 (sin tope); % y _; tildes; un R- inexistente; escribir rápido (¿un pedido por tecla?).

### Relacionadas: ver por páginas y bajar el Excel

`listas.relacionadas-ver` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/watchlist/{id}/pagina`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (dueño o colaborador)
- **Qué hace:** De a 10 tarjetas (pide 50): el producto de Tienda con sus pares por cadena, precio, oferta, diferencia, coincidencia y foto; filtros y orden; abajo, lo que no tiene producto de Tienda. «Bajar relaciones (Excel)» de a 500 con avance.
- **Camino feliz:** Abrir una relacionada chica, filtrar y pasar de página.
- **Casos borde:**
  - La última página con menos de 10.
  - Una relación sin foto.
- **Cómo intentar romperla:**
  - «Piloto relacionados» de 32.740 (que no tire la API; medir); por_pagina=501 (422); pagina=0; localStorage bloqueado; cortar la red a mitad del Excel.

### Relacionar con Tienda una lista común

`listas.relacionar-con-tienda` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/relacionados/lista/{id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (y ai.precios)
- **Qué hace:** Para cada producto, Valentina busca el de Tienda y la vuelve relaciones.
- **Camino feliz:** En la copia: una lista con un producto de Ta-Ta que Tienda vende.
- **Casos borde:**
  - Un producto que Tienda no vende: queda sin relación, con el motivo.
  - Una lista muy grande: se puede seguir mirando mientras tanto.
- **Cómo intentar romperla:**
  - Una finalizada (400); 4 en un minuto (429); 500 productos (¿pasa los 180 s?); sin ai.precios; IA caída (502).
- **Datos:** crea Relaciones, items y posiblemente la ficha. · se limpia: Borrar la lista (la ficha no).

### Relacionadas: «Actualizar ahora» y «Revisar fotos»

`listas.actualizar-y-fotos` · crítica media · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/relacionados/{id}/actualizar` · `POST /api/v1/relacionados/{id}/fotos`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (fotos, además ai.precios)
- **Qué hace:** Vuelve a buscar ya los productos de la relación (hasta 20; no repite antes de 5 minutos) y Valentina compara las fotos.
- **Camino feliz:** Actualizar la relación de prueba y ver la hora nueva.
- **Casos borde:**
  - Actualizar dos veces en 5 minutos: no repite.
  - Una foto que no carga.
- **Cómo intentar romperla:**
  - Dos veces seguidas («ya está al día»); 25 productos; 11 por minuto (429); fotos sin ai.precios (403); fotos rotas; doble clic (dos gastos).
- **Datos:** crea ai_usage_logs. · se limpia: Nada.

### Relacionadas: borrar una relación

`listas.borrar-relacion` · crítica media · funcion · sin IA · solo en la copia

- **API:** `DELETE /api/v1/relacionados/{id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (solo el dueño)
- **Qué hace:** Borra la relación con sus productos e historial, después de preguntar.
- **Camino feliz:** En la copia: borrar la relación de prueba.
- **Casos borde:**
  - Borrar una relación en una lista compartida.
  - Cancelar en la pregunta: no borra.
- **Cómo intentar romperla:**
  - Un colaborador (404); cancelar; doble clic. Lo sumado a la ficha no se borra.

### Relacionadas: sucursal de referencia y otras sucursales

`listas.sucursales` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/relacionados/sucursales` · `PUT /api/v1/relacionados/lista/{id}/sucursal-referencia` · `GET /api/v1/relacionados/items/{id}/sucursales` · `GET /api/v1/relacionados/items/{id}/sucursal/{sucursal_id}`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (cambiar la referencia: el dueño, lista activa)
- **Qué hace:** Qué sucursal sigue la lista en Disco, Devoto, Géant, Ta-Ta y El Dorado; y el precio en vivo de otra sucursal (solo mirar).
- **Camino feliz:** En la copia: cambiar la referencia de Ta-Ta y ver «N movidos».
- **Casos borde:**
  - Una cadena sin la sucursal de referencia.
  - Cambiar la sucursal de una lista compartida.
- **Cómo intentar romperla:**
  - FarmaShop (sin sucursales); sucursal_id inventado; lista finalizada; respuestas fuera de orden al cambiar rápido.
- **Datos:** crea Las sucursales de los items. · se limpia: Volver.

### Fotos de las tarjetas (proxy)

`listas.fotos-de-cadenas` · crítica baja · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/relacionados/foto`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** Baja la foto de otra cadena, la achica a 128 px y la guarda para siempre.
- **Camino feliz:** Las fotos aparecen y la segunda vez cargan al instante.
- **Casos borde:**
  - Una foto que ya no existe en la cadena.
  - Una URL que no es de una cadena conocida: no la baja.
- **Cómo intentar romperla:**
  - url a 127.0.0.1, 169.254.169.254 o un host interno (404); javascript: o ftp: (400); 501 letras (422); 10 MB; 121 por minuto (429). Cualquier imagen pública queda guardada para siempre (lo frena espacio.hay_lugar).
- **Datos:** crea fotos_de_cadenas (no se borra). · se limpia: Nada.

### Cargar relaciones desde un archivo

`listas.cargar-archivo` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/relacionados/cargar-archivo`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** platform.admin
- **Qué hace:** Carga a una lista las relaciones de la corrida masiva (propuestas.jsonl), en partes, con «Retomar».
- **Camino feliz:** En la copia: un propuestas.jsonl chico.
- **Casos borde:**
  - Un propuestas.jsonl con una línea rota.
  - Cortar a la mitad y «Retomar»: no duplica.
- **Cómo intentar romperla:**
  - 16 MB (413); un binario (400); JSON roto; 20.001 productos; cortar y Retomar (no duplica); dos veces; sin platform.admin (403).
- **Datos:** crea Lista, relaciones, items y ficha. · se limpia: Borrar la lista.

### Relacionadas: lo que propone la base viva de productos

`listas.sugerencias-de-la-base` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/relacionados/lista/{id}/sugerencias` · `POST /api/v1/relacionados/{id}/no-es`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** Debajo de los pares de cada producto de Tienda, lo que la base viva dio por el mismo producto (de una búsqueda de Valentina o de una persona), con de dónde salió, foto, precio, disponible y precio sin cambios desde. «Es el mismo» lo suma (POST /relacionados); «No es» queda en la base y no se vuelve a proponer.
- **Camino feliz:** En la copia: un SKU con un veredicto «sirve» en la base; abrir su relación, ver la sugerencia, tocar «Es el mismo» en una y «No es» en otra, y volver a abrir: ninguna de las dos vuelve.
- **Casos borde:**
  - La relación ya tiene un par en esa cadena: no se propone nada de esa cadena.
  - Una lista compartida o finalizada: no se ven sugerencias.
  - La base viva todavía cargando o sin contestar: la lista se ve igual, sin sugerencias.
- **Cómo intentar romperla:**
  - relaciones=«a,b» (422); 60 ids; la lista de otro (404); «No es» de un producto que no está en la base (404); la base que no contesta en 3 s (sin sugerencias, sin error); 61 por minuto (429).
- **Datos:** crea Veredictos de persona en la base viva (Drive); con «Es el mismo», items de la lista. · se limpia: Borrar la lista (los veredictos de prueba quedan en la base de la copia).

### Relacionadas: «Es el mismo» en un par para revisar

`listas.par-es-el-mismo` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/relacionados/items/{id}/es-el-mismo`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas (solo el dueño)
- **Qué hace:** Al lado del tachito de un par «para revisar», «Es el mismo» lo deja confirmado por la persona: en la lista pasa a «a mano», en la ficha a «persona» y en la base viva queda como veredicto de persona (Buscar precios lo aprende).
- **Camino feliz:** En la copia: una relación de «Buscar pares» con un par «para revisar»; tocar «Es el mismo»: deja de decir «para revisar» y la ficha lo tiene como confirmado por una persona.
- **Casos borde:**
  - Un par que ya no está para revisar (otra pestaña): avisa y no cambia nada.
  - Una lista compartida o finalizada: no aparece el botón.
- **Cómo intentar romperla:**
  - El par de otra persona (404); uno «por código» o «a mano» (400); una lista finalizada (400); doble clic; 61 por minuto (429).
- **Datos:** crea Cambia el par a «a mano», la ficha de cadenas a «persona» y un veredicto de persona en la base viva (Drive). · se limpia: Borrar la lista (la ficha y la base no).

### Mi surtido: dónde conviene, cantidades y parecidos

`listas.mi-surtido` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/relacionados/lista/{id}/zona/{zona}` · `PUT /api/v1/relacionados/{id}/cantidad` · `POST /api/v1/relacionados/{id}/parecidos`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** Cuánto sale el surtido en cada cadena (Centro o Carrasco), la cantidad de cada producto y «Buscar parecido» cuando a una cadena le falta.
- **Camino feliz:** En la copia: un surtido de 5 productos en «Centro», poner 3 en uno y elegir un parecido.
- **Casos borde:**
  - Una cadena a la que le falta un producto: «Buscar parecido».
  - Cantidades en cero o negativas.
- **Cómo intentar romperla:**
  - Zona «palermo» (404); 501 productos; GDU no contesta en 40 s (502); 0, -1, 1001 o «1,5» (422); 11 por minuto (429).
- **Datos:** crea Cantidades e items «a mano». · se limpia: Borrar la lista.

### Buscar pares de una lista de SKUs

`listas.buscar-pares` · crítica alta · funcion · sin IA · en producción, limpiando lo que crea

- **API:** `POST /api/v1/relacionados/pares/productos` · `POST /api/v1/relacionados/pares`
- **Quién:** Pricing y comerciales que siguen precios de la competencia
- **Permiso:** precios.listas
- **Qué hace:** Se pegan hasta 500 SKUs; de a uno, si ya se conocen sus pares los copia y si no los busca en vivo. Muestra el avance, Cancelar y Retomar. Debajo de cada producto, lo que la base viva conoce y la búsqueda no sumó, con «Es el mismo» y «No es» (nunca entra solo).
- **Camino feliz:** Pegar 3 SKUs que ya estén en la ficha, lista «Escuadrón pares <fecha>»: 3/3 «copiado». En producción solo SKUs conocidos (para no sumar pares sin revisar) y borrar la lista.
- **Casos borde:**
  - 501 SKUs: no deja.
  - Cancelar y «Retomar»: sigue desde el que quedó.
- **Cómo intentar romperla:**
  - 501 SKUs; con espacios, ceros, tabs o letras; Cancelar y Retomar; lista sin nombre (400); un SKU de más de 300 s (504); dos pestañas.
- **Datos:** crea watchlists, relaciones, items, fichas_cadenas y audit_logs. · se limpia: Borrar la lista (la ficha no).


<a id="productos-ti"></a>

## Productos Tienda Inglesa y la ficha de cadenas

Noche: jueves.

### Productos Tienda Inglesa (/precios/tienda-inglesa)

`productos-ti.pantalla` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/precios/tienda-inglesa`
- **API:** `POST /api/v1/productos-ti/buscar`
- **Quién:** Pricing y quien necesita el catálogo del e-commerce
- **Permiso:** precios.productos_ti (no lo trae ningún rol)
- **Qué hace:** Busca en el catálogo (unos 53.000, se renueva cada 6 horas) por nombre, SKU o hasta 1.000 SKUs pegados; de a 15 con «Ver más».
- **Camino feliz:** «dulce de leche»: 15 con foto y precio; pegar 3 SKUs: vienen en ese orden.
- **Casos borde:**
  - Pegar 1.001 SKUs: no deja.
  - Un SKU que no existe en el catálogo.
- **Cómo intentar romperla:**
  - 1 letra (400); 1.001 SKUs (400); q de 20.001 (422); catálogo caído (503); la primera búsqueda después de vencer (medir); 61 por minuto (429); textos fijos en español.

### Buscar en el catálogo de Tienda Inglesa (por la API)

`productos-ti.buscar` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `solo-este`

- **API:** `POST /api/v1/productos-ti/buscar`
- **Quién:** Pricing y quien necesita el catálogo del e-commerce; «Comparar con Tienda Inglesa» depende de él
- **Permiso:** precios.productos_ti
- **Qué hace:** Busca en el catálogo de Tienda Inglesa (unos 53.000, se renueva cada 6 horas) y dice cuántos productos tiene y cuándo se bajó.
- **Camino feliz:** «dulce de leche»: 15 con precio, más de 1.000 en el catálogo, bajado hace menos de 12 horas.
- **Casos borde:**
  - El feed no baja: el 503 dice por qué (tardó demasiado, rechazó el pedido, cambió de columnas o vino vacío) y el informe de la mañana lo pone primero.
  - Después de un fallo, 503 en menos de 2 s durante 15 minutos: es la espera, no un intento (dice el mismo motivo).
  - La renovación falla y sigue contestando con el catálogo viejo (más de 12 horas).
  - El feed no contesta al arrancar: usa la copia del Drive y lo dice en ámbar («De la copia guardada del catálogo del e-commerce, del dd/mm hh:mm: el e-commerce no contesta»).
  - Sin feed ni copia, por SKU (uno o una lista de hasta 60): trae nombre y foto de la web de Tienda, «Sin precio», y lo dice en ámbar; por nombre, el 503 con «por SKU sí se puede buscar».
- **Cómo intentar romperla:**
  - Catálogo caído (503); la primera búsqueda después de vencer (medir); 1 letra (400); 61 por minuto (429); sin precios.productos_ti (403).

### Bajar fotos y ver un producto

`productos-ti.fotos` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/productos-ti/fotos` · `GET /api/v1/productos-ti/foto/{sku}` · `GET /api/v1/fichas`
- **Quién:** Pricing y quien necesita el catálogo del e-commerce
- **Permiso:** precios.productos_ti (la ficha también con precios.listas)
- **Qué hace:** Un ZIP con las fotos grandes (hasta 200) y el producto con su foto y su ficha (su número en cada cadena).
- **Camino feliz:** Buscar 3 SKUs y bajar las fotos; abrir un producto y ver su ficha.
- **Casos borde:**
  - Pedir 201 fotos: no deja.
  - Un producto sin foto grande.
- **Cómo intentar romperla:**
  - Sin resultados (404); 500 resultados (baja 200: ¿avisa?); 7 por minuto (429); un SKU con barra; skus de 4.001 (422).

### La ficha de cadenas: Excel y resumen

`productos-ti.ficha-excel` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `fondo`

- **API:** `GET /api/v1/fichas/excel` · `GET /api/v1/fichas/resumen`
- **Quién:** Pricing y quien necesita el catálogo del e-commerce
- **Permiso:** Excel: precios.productos_ti (queda anotado quién la bajó). Resumen: precios.productos_ti o precios.listas
- **Qué hace:** La ficha entera (secreto total) y cuántos SKU tienen ficha por cadena.
- **Camino feliz:** GET /fichas/resumen: skus mayor a 20.000.
- **Casos borde:**
  - Sin el permiso de lo de Tienda: no la baja (secreto total).
  - La ficha recién cargada: el resumen se actualiza.
- **Cómo intentar romperla:**
  - Con precios.listas sin productos_ti (403 en el Excel); 7 por minuto (429); que audit_logs anote fichas.excel.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Cargar la ficha

`productos-ti.cargar-ficha` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/fichas/cargar`
- **Quién:** Pricing y quien necesita el catálogo del e-commerce
- **Permiso:** platform.admin
- **Qué hace:** Suma a la ficha el ficha.jsonl de la corrida masiva sin duplicar ni pisar lo confirmado.
- **Camino feliz:** En la copia: un ficha.jsonl chico.
- **Casos borde:**
  - Cargar dos veces el mismo ficha.jsonl: no duplica.
  - Una línea que pisaría algo confirmado: no lo pisa.
- **Cómo intentar romperla:**
  - 31 MB (413); un binario (400); JSON roto; cargarlo dos veces; sin admin (403).
- **Datos:** crea fichas_cadenas. · se limpia: Nada.


<a id="competencia"></a>

## Mi competencia, las campañas y los precios de la semana

Noche: jueves.

### Mi competencia (/mi-competencia)

`competencia.pantalla` · crítica media · pantalla · sin IA · en producción, limpiando lo que crea · prueba de la mañana: `pantallas`, `fondo`

- **Dónde:** `/mi-competencia`
- **API:** `GET /api/v1/mi-competencia` · `GET /api/v1/mi-competencia/opciones` · `GET /api/v1/mi-competencia/banner/{huella}`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** mi_competencia.view
- **Qué hace:** Las campañas del día (corrida de las 7:30) que tienen que ver con quien entra, con cifras, carruseles, filtros, orden y el detalle de cada campaña; «El ejemplo» muestra el perfil de un comercial de ejemplo sin guardar nada.
- **Camino feliz:** Un día hábil después de las 8: cifras con números y el último día hábil; abrir una tarjeta.
- **Casos borde:**
  - Fin de semana o antes de las 7:30 (sin_corrida: mensaje claro); perfil vacío (invita a armarlo).
- **Cómo intentar romperla:**
  - ?fecha=2026-02-30; catálogo caído; el tope de 45 s; una huella inválida (404); alternar rápido entre «Lo mío» y «El ejemplo»; celular.

### Más de esto / No me interesa

`competencia.reaccion` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `PUT /api/v1/mi-competencia/reaccion`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** mi_competencia.view
- **Qué hace:** Guarda al instante la reacción a una campaña (las últimas 300).
- **Camino feliz:** Tocar «No me interesa» y recargar.
- **Casos borde:**
  - Reaccionar dos veces a la misma campaña: vale la última.
  - La reacción 301: se va la más vieja.
- **Cómo intentar romperla:**
  - Clave de 65 letras (422); reaccion «tal vez» (422); quitarla (null); error de red (vuelve atrás); 61 por minuto (429).
- **Datos:** crea perfiles_comerciales.reacciones. · se limpia: Mandar null.

### Mi perfil para el Escuadrón (con Valentina)

`competencia.perfil` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `ia-lunes` · su IA se prueba los lunes

- **API:** `POST /api/v1/mi-competencia/perfil/sugerir` · `PUT /api/v1/mi-competencia/perfil`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** mi_competencia.view
- **Qué hace:** La persona cuenta quién es y qué sigue; Valentina lo vuelve secciones, cadenas y marcas (sin IA, las palabras claras del texto).
- **Camino feliz:** Los lunes: «Soy comercial de bebidas, sigo Coca-Cola y Pepsi en Ta-Ta y Disco» → «Sugerir» trae Bebidas, Ta-Ta, Disco y las marcas. Después volver al perfil vacío.
- **Casos borde:**
  - Un texto que no nombra ninguna sección.
  - La IA falla: sugiere con las palabras del texto (y la prueba lo marca).
- **Cómo intentar romperla:**
  - 2 o 4.001 letras (422); secciones inventadas (se limpian); 61 marcas (422); inyección; IA caída (sugiere sin IA y lo dice); 11 por minuto (429).
- **Datos:** crea perfiles_comerciales y ai_usage_logs. · se limpia: PUT /perfil vacío.

### Mi planificación y los focos

`competencia.planificacion` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/mi-competencia/planificacion/archivo` · `POST /api/v1/mi-competencia/planificacion` · `GET /api/v1/mi-competencia/acciones-del-calendario` · `PUT /api/v1/mi-competencia/foco`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** mi_competencia.view
- **Qué hace:** Se pega o sube la planificación (Excel, CSV o TXT hasta 2 MB); Valentina la vuelve focos atables a acciones del calendario.
- **Camino feliz:** En la copia: «Semana de la cerveza del 5/1 al 12/1» → un foco de Bebidas.
- **Casos borde:**
  - Un Excel de 2 MB y uno más.
  - Fechas en formato raro (dd-mm-aa).
- **Cómo intentar romperla:**
  - Un .pdf (415); 3 MB (413); un xlsx corrupto (422); 8.001 letras (422); fechas imposibles; 21 focos (422); IA caída.
- **Datos:** crea perfiles_comerciales.planificacion y foco. · se limpia: PUT /foco vacío.

### Valentina en Mi competencia

`competencia.valentina` · crítica baja · funcion · usa IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/mi-competencia/valentina/hablar`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** mi_competencia.view. Tope: 30 por día y 10 por minuto
- **Qué hace:** Contesta sobre las campañas que ve quien escribe.
- **Camino feliz:** «¿por qué me aparece esta de Ta-Ta?».
- **Casos borde:**
  - Preguntar por una campaña que no ve.
  - Un día sin corrida.
- **Cómo intentar romperla:**
  - El 31 del día (429); role «system» (422); el perfil de otro comercial; inyección; sin clave (503).
- **Datos:** crea ai_usage_logs. · se limpia: Nada.

### Los perfiles de los comerciales (para el Escuadrón)

`competencia.perfiles` · crítica baja · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/mi-competencia/perfiles`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** escuadron.contar o platform.admin
- **Qué hace:** Lo que cada comercial activo le contó al Escuadrón (sin sus reacciones).
- **Camino feliz:** Con la cuenta del agente: 200 con los perfiles.
- **Casos borde:**
  - Un comercial sin perfil.
  - Un comercial desactivado: no aparece.
- **Cómo intentar romperla:**
  - Con mi_competencia.view solo (403); que no traiga las reacciones.

### Los precios de tu sección, por cadena, cada semana (Mi competencia → Precios)

`competencia.precios` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/mi-competencia/precios` · `GET /api/v1/mi-competencia/precios/productos`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** mi_competencia.view
- **Qué hace:** Del catálogo de la competencia que arma el scrapeo de los lunes: cada cadena con productos de la sección elegida (las suyas primero) y cuánto cambiaron sus precios semana a semana; tocando una, sus productos con el precio de los últimos 4 lunes, el cambio, si se puede comprar y el link.
- **Camino feliz:** Después de un lunes: Precios → Almacén → Disco: la tabla con los lunes y, abajo, los productos de Disco con su precio y su link (abre la web de Disco).
- **Casos borde:**
  - Antes del primer lunes con catálogo (sin_catalogo: mensaje claro).
  - Una subsección de su perfil («Almacén > Galletas»).
  - Una sección que ninguna cadena tiene (mensaje claro).
  - LOi dice «Solo los lunes».
- **Cómo intentar romperla:**
  - ?seccion=Carnes (422); cadena inventada (404); q de 81 letras (422); pagina=0 (422); orden «caro» (422); buscar con tildes y sin ellas; pasar páginas rápido; celular (la tabla se corre de costado, la página no).

### Poner al día una sección de una cadena a mitad de semana

`competencia.precios-al-dia` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/mi-competencia/precios/al-dia` · `GET /api/v1/mi-competencia/precios/al-dia`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** mi_competencia.view. Tope: 10 por hora
- **Qué hace:** Pregunta en segundo plano solo por los productos de esa sección en esa cadena, con el código o el link que guardó el lunes (por código de a muchos; por link de a uno, hasta 300), y deja su precio de hoy al lado de los de los lunes. Uno por vez en todo el servidor.
- **Camino feliz:** En la copia: «Poner al día» en Almacén de Disco → el aviso de que empezó → a los minutos, «al día: N con precio de M» y la columna «Al día» en los productos.
- **Casos borde:**
  - La misma sección de la misma cadena antes de 2 horas (429, dice desde qué hora).
  - Mientras corre la de los lunes, la de las campañas o el chequeo diario (409, dice con qué está).
  - Una cadena que se pone al día solo los lunes, LOi (422).
  - Un producto que ya no está en la web (queda «Ya no aparece»).
- **Cómo intentar romperla:**
  - Dos pedidos seguidos (el segundo, 409); cadena inventada (404); sección inventada (422); 11 en una hora (429); reiniciar el servidor en el medio (no queda trabado: se vuelve a pedir); en «El ejemplo» no hay botón.
- **Datos:** crea catalogo/AAAA-MM-DD/al_dia/ en el Storage de los precios. · se limpia: Se va con el catálogo de esa semana (4 semanas).

### Campañas de la competencia: el estado de la corrida

`competencia.campanas-estado` · crítica alta · api · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `fondo`

- **API:** `GET /api/v1/campanas/estado` · `POST /api/v1/campanas/correr`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** Estado: campanas_competencia.leer o platform.admin. Correr: platform.admin
- **Qué hace:** La corrida de las 22 cadenas de lunes a viernes a las 7:30, en un proceso aparte. La prueba de humo NUNCA llama a /correr.
- **Camino feliz:** Con la cuenta de agente: la corrida del último día hábil que ya tenía que terminar (a las 6:40, la del día hábil anterior; después de las 7:45, la de hoy) está «terminada», con su hora de fin. «fallo» o «sin corrida» es que no anda; la de hoy «esperando» o «corriendo», que todavía no se puede decir.
- **Casos borde:**
  - Mirarlo antes de las 7:45: la de hoy está «esperando» (se mira la del día hábil anterior).
  - Un lunes: la del día hábil anterior es la del viernes.
- **Cómo intentar romperla:**
  - Fecha mal escrita; correr sin admin (403); correr con otra corrida (409).
- **Datos:** crea Nada (la prueba no corre nada). · se limpia: Nada.

### Campañas: lo que baja y guarda Valentina

`competencia.campanas-del-dia` · crítica alta · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/campanas/dias` · `GET /api/v1/campanas/dia` · `PUT /api/v1/campanas/dia` · `GET /api/v1/campanas/resumen` · `GET /api/v1/campanas/excel` · `GET /api/v1/campanas/secciones` · `GET /api/v1/campanas/banners` · `GET /api/v1/campanas/banners/{huella}` · `GET /api/v1/campanas/lecturas` · `PUT /api/v1/campanas/lecturas` · `GET /api/v1/campanas/archivos/{nombre}` · `PUT /api/v1/campanas/archivos/{nombre}`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** campanas_competencia.leer (la cuenta de Valentina; escribir pide el mismo permiso que leer)
- **Qué hace:** Lo que usa el mail de las 8 a marketing: los días, el día en JSON, el resumen, el Excel, las secciones, los banners y lo que leyó en ellos, y sus aprendizajes.
- **Camino feliz:** Solo lectura: GET /campanas/dia de hoy con filas y /excel que abre. La prueba NO escribe (pisaría el día real).
- **Casos borde:**
  - Un día sin banners nuevos.
  - Un banner que no se puede leer.
- **Cómo intentar romperla:**
  - Un día sin corrida (404); huella con mayúsculas (400); fecha 2026-02-30 (400); nombre «../secreto» (404); 11 MB (413); 501 lecturas (400).

### Precios de la semana: estado y archivos

`competencia.precios-semana` · crítica alta · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/precios-semana/estado` · `POST /api/v1/precios-semana/correr` · `GET /api/v1/precios-semana/resumen` · `GET /api/v1/precios-semana/veredicto` · `GET /api/v1/precios-semana/links` · `GET /api/v1/precios-semana/archivos` · `GET /api/v1/precios-semana/liviano`
- **Quién:** Los comerciales de Tienda Inglesa, marketing y pricing (y Valentina, con su cuenta)
- **Permiso:** Estado: precios_semana.leer o platform.admin; correr: platform.admin; el resto: precios_semana.leer
- **Qué hace:** El scrapeo total de los lunes a las 0 y lo que baja Valentina para el mail a pricing. La prueba NUNCA llama a /correr; los lunes mira /estado antes de los pasos pesados.
- **Camino feliz:** Un lunes después de las 6: estado terminado; /resumen y /veredicto en JSON; /liviano baja el Excel.
- **Casos borde:**
  - Mirar el estado mientras corre el scrapeo de los lunes.
  - Una cadena que no salió completa.
- **Cómo intentar romperla:**
  - Una fecha sin corrida (404); mal escrita (422); sin permiso (403); un martes sin fecha (404: ¿se entiende?).

### La corrida de las campañas de la competencia (fondo)

`competencia.corrida-de-campanas` · crítica alta · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/campanas/estado`
- **Trabajo de fondo:** `run_campanas_loop` (app/main.py)
- **Quién:** Valentina y marketing (el mail de las 8)
- **Permiso:** Ninguno para correr; el estado lo lee la cuenta de agente (campanas_competencia.leer).
- **Qué hace:** Los días hábiles a las 7:30 corre la corrida de las 22 cadenas en un proceso aparte; si el servidor estaba caído, corre apenas puede hasta las 12.
- **Camino feliz:** El estado del día queda «terminada» antes de las 8 (lo mira competencia.campanas-estado).
- **Casos borde:**
  - Un reinicio a la mitad: vuelve a correr una vez («cortada»).
  - El scrapeo de precios de los lunes todavía corriendo: espera.
- **Cómo intentar romperla:**
  - En la copia: simular que el proceso termina con error, queda «fallo» con el motivo.

### El scrapeo de precios de los lunes (fondo)

`competencia.precios-de-los-lunes` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/precios-semana/estado`
- **Trabajo de fondo:** `run_precios_semana_loop` (app/main.py)
- **Quién:** Valentina y pricing
- **Permiso:** Ninguno para correr; el estado lo lee la cuenta de agente (precios_semana.leer).
- **Qué hace:** Los lunes a las 0 corre el scrapeo total de precios de las cadenas para el mail de pricing.
- **Camino feliz:** El lunes a la mañana /precios-semana/estado dice que terminó, con todas las cadenas.
- **Casos borde:**
  - Una cadena que no salió completa: queda anotada para soporte.
  - Un reinicio a la mitad del scrapeo.
- **Cómo intentar romperla:**
  - En la copia: correrlo con una cadena caída, sigue con las demás.


<a id="clientes-vip"></a>

## Clientes VIP (confidencial)

Noche: miércoles.

### Clientes VIP · Resumen: la entrada, con un botón a cada herramienta (/clientes-vip)

`clientes-vip.pantalla` · crítica alta · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip`
- **API:** `GET /api/v1/clientes-vip/gestion` · `GET /api/v1/clientes-vip/tablero` · `GET /api/v1/clientes-vip/periodo` · `GET /api/v1/clientes-vip/tienda/peso` · `GET /api/v1/clientes-vip/gestion/explicacion` · `GET /api/v1/clientes-vip/alertas` · `GET /api/v1/clientes-vip/promo`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** La entrada de Clientes VIP: el Resumen del mes (el titular, los cuatro indicadores y las tres respuestas) y nada más apilado. Cada respuesta termina en el botón a su herramienta («Ver ¿Cómo nos fue?», «Ver ¿Qué lo explica?», «Ver ¿Qué podemos hacer?») y, abajo, una fila de botones a las demás (Oportunidades, Perfil de clientes, Clientes, Acciones y Datos). La lista de herramientas es el submenú de «Clientes VIP» en el menú lateral (se despliega al entrar y la flechita lo abre o lo cierra); cuando ese submenú no se ve (en el celular, con el menú oculto, con el submenú cerrado o con «Herramientas» plegado), el marco pone las mismas herramientas en una fila que se corre de costado: nunca las dos a la vez. El filtro general (plegado en «Filtrar», con cada corte elegido en un chip que se saca), el mes, las ventanas (comparar, cargar, Excel, registrar, la ficha) y Valentina están en el marco y son los mismos en todas. Las alertas de calidad y el aviso de la etapa 2 van solo acá (por eso el Resumen pide la etapa 2 al entrar), y «Ocultar» saca las alertas del todo. Cada mirada queda en la auditoría. El cuarto indicador es el peso de los VIP en la venta de la tienda (o su «Acá va»). Debajo de las respuestas, una línea: «Compras con promoción» de todos los VIP del mes (cuántos, qué parte de la venta y cuánto descuento; sin montos con menos de 10, y con filtro avisa que no se filtra), o su «Acá va» mientras no llega la promoción de cada línea del ticket (Ecosistema, etapa 4).
- **Camino feliz:** Sin el permiso: «No tenés acceso a Clientes VIP», sin pedidos sueltos (comprobación de seguridad de la prueba diaria). En la copia, con datos de ejemplo: el informe en pocos segundos.
- **Casos borde:**
  - Un mes sin datos cargados: lo dice.
  - Sin el permiso: «No tenés acceso».
  - Un link viejo con un ancla de la página única (#como-nos-fue, #detalle-clientes) o de antes (#acciones): lleva a la herramienta que hoy tiene esa parte, con su mes y su filtro.
- **Cómo intentar romperla:**
  - Tablero que tarda más de 60 s o falla (el informe se ve y aparece «Reintentar»); ?mes=2026-13 (400); celular a 375 px.
  - La cuenta de pruebas solo tendría el permiso si Ivan lo decide.
  - Abrir y cerrar el submenú con la flechita, adentro y afuera de Clientes VIP, con el menú oculto y en el celular; cambiar de herramienta con un filtro y un mes puestos (viajan); abrir «Filtrar», sacar un chip y recargar.
  - A 800 px de ancho (tablet): la lista de herramientas se ve una sola vez, en el submenú. Cerrar el submenú con la flechita o plegar «Herramientas»: aparece la fila del marco, y se va al volver a abrirlo.
  - Estando ya en /clientes-vip, pegar en la barra del navegador el mismo link con un ancla vieja (#como-nos-fue, #detalle-clientes): lleva a la herramienta sin recargar.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · ¿Cómo nos fue? (/clientes-vip/analisis)

`clientes-vip.pantalla-analisis` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/analisis`
- **API:** `GET /api/v1/clientes-vip/gestion` · `GET /api/v1/clientes-vip/tienda/peso`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** ¿Cómo nos fue?: a la vista, la venta contra el año anterior (con la fila de la tienda), la tarjeta «Peso en la tienda» (con «Estimación» si la tienda vino con IVA, y su ventana por categoría y sucursal) y la venta por mes. Cerrados, cada uno con un renglón de resumen: el margen porcentual, dónde cambió la venta por sucursal y por categoría, el canal y «Todas las sucursales». «¿Qué lo explica?» tiene su herramienta desde el 28/12/2026 (un link viejo a #que-lo-explica lleva ahí). Fuera de la pantalla por pedido de Fidelidad: el margen por artículo, «Dónde compran», los indicadores y el informe de Valentina.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: ¿Cómo nos fue? con el mismo mes y el mismo filtro que la herramienta de antes.
- **Casos borde:**
  - Con filtro, lo que no se filtra lo dice, adentro de su desplegable.
  - Un desplegable abierto queda abierto al ir a otra herramienta y volver.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · ¿Qué lo explica? (/clientes-vip/que-lo-explica)

`clientes-vip.pantalla-que-lo-explica` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/que-lo-explica`
- **API:** `GET /api/v1/clientes-vip/gestion` · `GET /api/v1/clientes-vip/gestion/explicacion` · `GET /api/v1/ecosistema/cruce`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** ¿Qué lo explica? (herramienta propia desde el 28/12/2026; antes, la segunda parte de Análisis): a la vista, la descomposición de la variación (clientes × compras × gasto) y, de la etapa 2, el aporte de cada categoría (la cascada, que baja a subcategoría y a artículo) con el selector «contra el año anterior / contra el mes anterior». Cerrados, con su renglón: los artículos que empezaron y dejaron de comprarse y la venta por tipo de cliente (por estado y por lo que compran). Ecosistema, etapa 3 (30/12/2026): debajo de la descomposición, «Las acciones del mes»: el cruce de las acciones del mes con la venta VIP en frases armadas por el servidor sin IA (cuántas acciones hubo, las secciones que más se separaron del resto con la acción que coincidió, las acciones que movieron la venta, la del año anterior que no se repitió y lo que no se nota), cada una con su número y de dónde sale; con el filtro general no se muestra (es de todos los VIP).
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: ¿Qué lo explica? con el mismo mes y el mismo filtro que la herramienta de antes. «Las acciones del mes» empieza con cuántas acciones hubo y cada frase dice su número y de dónde sale.
- **Casos borde:**
  - Un mes sin la venta VIP del mismo mes del año anterior: «Las acciones del mes» dice qué falta, en una frase.
  - La etapa 2 armándose o que falló: la tarjeta de productos y subcategorías lo dice (el aviso va en el Resumen).
  - Sin el mismo mes del año anterior: lo dice.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · El mes (/clientes-vip/el-mes)

`clientes-vip.pantalla-el-mes` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/el-mes`
- **API:** `GET /api/v1/clientes-vip/tablero` · `GET /api/v1/ecosistema/mes` · `GET /api/v1/ecosistema/cruce`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view para entrar a la sección; cada fuente del mes con su permiso: calendario.view (con su alcance), mi_competencia.view o campanas_competencia.leer, precios.listas (las listas propias y compartidas) y clientes_vip.view (confidencial)
- **Qué hace:** El mes (29/12/2026, la etapa 1 del Ecosistema conectado): lo que pasó en el mes elegido en el marco, sin cargar nada a mano. Una tarjeta por fuente que la persona ve (acciones del Calendario de Tienda Inglesa, campañas de la competencia de cada día hábil, cambios de precio de sus listas y acciones registradas en Clientes VIP) que además la oculta o la muestra; la línea de tiempo (los días en el eje, un carril por fuente con su color, los precios como una columna por día) y la lista de los eventos en tarjetas, con fechas, tipo, canales, quién, categorías (las secciones de Tienda, o «sin categoría») y productos (o «sin productos»). Etapa 2 (30/12/2026): «¿Qué movió la compra de los VIP?», entre la línea de tiempo y la lista: cada acción nuestra (Calendario y Clientes VIP) y las campañas de la competencia por sección, con la venta VIP de sus secciones contra el mismo mes del año anterior y contra las secciones sin acción del mismo lado (o contra su grupo de control), el veredicto (la movió, quedó abajo, no se nota), los puntos y los pesos, de dónde sale cada número y, en una línea, que es una aproximación; los productos de las listas con cambios de precio de la competencia; las acciones sin sección y lo que no se cruza.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia: el último mes cargado muestra las acciones del Calendario de ese mes con su canal, tocar una tarjeta de fuente la oculta del dibujo, de la lista y del cruce, y tocar una barra lleva a su renglón resaltado. El cruce del último mes cargado dice la venta VIP contra el mismo mes del año anterior y, de cada acción con sección, su veredicto con el número y de dónde sale.
- **Casos borde:**
  - Una persona sin alguna de las fuentes no la ve (ni su tarjeta ni su carril); sin ninguna, el servidor contesta 403.
  - Del Calendario con el alcance limitado: la fuente está, pero el mes queda fuera de lo que ve (lo dice).
  - Sin campañas guardadas del mes, sin listas de precios o sin acciones VIP: cada tarjeta lo dice, sin inventar.
  - Si el Storage de las campañas no contesta: esa fuente dice que no se pudo leer y las demás llegan igual.
  - El cruce de un mes sin la venta VIP cargada (o sin la del mismo mes del año anterior) dice qué falta, sin números; sin clientes_vip.view, el servidor contesta 403.
  - Una acción VIP medida manda su grupo de control (si un lado tiene menos de 10, sin montos); una sin medir y sin sección queda «sin número».
- **Cómo intentar romperla:**
  - Cambiar de mes rápido en el marco (se ve el de antes más tenue hasta que llega el nuevo); ocultar todas las fuentes; celular a 390 px (el nombre del carril va arriba); un mes de más de 300 campañas.

### Clientes VIP · ¿Qué podemos hacer? (/clientes-vip/que-hacer)

`clientes-vip.pantalla-que-hacer` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/que-hacer`
- **API:** `GET /api/v1/clientes-vip/gestion` · `GET /api/v1/clientes-vip/gestion/grupo` · `GET /api/v1/clientes-vip/gestion/grupo/composicion` · `GET /api/v1/clientes-vip/alertas`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** ¿Qué podemos hacer?: arriba, las alertas de los clientes contra su propia historia (cuántos hay de cada una, cuánta plata dejan de gastar por mes, quiénes entraron, salieron y volvieron, dónde se pierde más y cómo vienen mes a mes; cada número lleva a sus clientes). Después, los grupos para accionar (bajar la lista y registrar una acción, que queda en Acciones). Cerradas, con su renglón: la predicción (la del grupo, con filtro) y las oportunidades de crecimiento y recuperación, que llevan a Oportunidades. Fuera de la pantalla: el cierre del año por escenarios (/escenarios) y «Cómo se compone».
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: ¿Qué podemos hacer? con el mismo mes y el mismo filtro que la herramienta de antes.
- **Casos borde:**
  - Las alertas todavía sin calcular: lo dice y se pone al día sola cuando están.
  - Con el filtro general: los números son de ese grupo; si son menos de 10 clientes, sin plata.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Acciones (/clientes-vip/acciones)

`clientes-vip.pantalla-acciones` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/acciones`
- **API:** `GET /api/v1/clientes-vip/acciones`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** Lo que hizo Fidelidad a cada grupo, con su grupo de control y su resultado; corregir, rehacer y anular. «Registrar una acción» pregunta primero a quién se le hizo (el grupo del filtro o uno de los grupos para accionar del mes).
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: Acciones con el mismo mes y el mismo filtro que la herramienta de antes.
- **Casos borde:**
  - Ninguna registrada: lo dice.
  - Con filtro: las acciones son de todos los VIP y lo dice.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Perfil de clientes (/clientes-vip/perfil)

`clientes-vip.pantalla-perfil` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/perfil`
- **API:** `GET /api/v1/clientes-vip/gestion/perfil`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** Perfil de clientes: quiénes son los del grupo del filtro. A la vista, el quintil de gasto (por su peso en la venta) y el canal; cerrados, con el valor más grande en el renglón, el tipo, el estado, la sucursal y el sexo y la edad (o su «Acá va» mientras Fidelidad no los suba). «Comparar con otro grupo» está en la fila del filtro. Fuera de la pantalla por pedido de Fidelidad: los microsegmentos, la sucursal principal y «Cómo se mueven» (/estados).
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: Perfil de clientes con el mismo mes y el mismo filtro que la herramienta de antes.
- **Casos borde:**
  - El perfil del mes armándose (409): lo dice y se vuelve a pedir solo.
  - Un valor del filtro que ese mes no existe (400).
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Clientes (/clientes-vip/clientes)

`clientes-vip.pantalla-clientes` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/clientes`
- **API:** `GET /api/v1/clientes-vip/clientes` · `GET /api/v1/clientes-vip/clientes/{id}` · `GET /api/v1/clientes-vip/clientes/{id}/etapa5` · `POST /api/v1/clientes-vip/clientes/por-documento` · `GET /api/v1/clientes-vip/alertas`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** A quién llamar primero (los clientes en alerta, el de más plata arriba) y la lista completa, uno por uno (búsqueda, alerta, orden, mes y páginas), con un solo estado y su motivo. La ficha de cada cliente, con cada dato una sola vez (en el celular, una hoja a pantalla completa): arriba, su estado, quién es en una línea y cuatro números (lo que gastó en 12 meses, el margen, la compra promedio y el puesto entre los VIP); en pestañas, «Resumen» (cada alerta en un renglón con su plata, que se abre para ver el motivo; lo que compró cada mes con el estado de cada mes en color y su ritmo), «Compras» (qué categorías subieron, bajaron o dejó, la venta mes a mes con los años superpuestos, hasta tres y con filtro de años, cómo compran los parecidos y si compró con promoción: en cuántos meses, el descuento que usó y qué parte de su compra, o su «Acá va» mientras no llega el dato) y «Qué ofrecerle» (todo junto: lo de cada alerta, las ofertas del mes, lo de Valentina y las acciones en las que estuvo). Arriba, buscar a un cliente por su documento (abre su ficha, con lo que dejó de comprar); también está en el filtro general, al abrirlo. Valentina, cuando filtra, lleva acá.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: Clientes con el mismo mes y el mismo filtro que la herramienta de antes.
- **Casos borde:**
  - Un filtro sin nadie: lo dice.
  - Cada alerta del selector y cada número de ¿Qué podemos hacer? traen la misma cantidad de clientes.
  - La ficha se abre con el teclado desde el número de cliente.
  - Sin el permiso: «No tenés permiso».
  - Buscar por documento: con puntos y guion también; uno que ningún VIP tiene o sin las cédulas cargadas, lo dice sin repetir el número; sin la clave del servidor, 409.
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Selección (/clientes-vip/seleccion)

`clientes-vip.pantalla-seleccion` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/seleccion`
- **API:** `GET /api/v1/clientes-vip/tienda/seleccion` · `GET /api/v1/clientes-vip/tienda/seleccion/lista` · `PUT /api/v1/clientes-vip/tienda/regla` · `POST /api/v1/clientes-vip/etapa6/recalcular`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** Fuera de la pantalla desde el 28/12/2026 (Ivan: vacía o no pedida; el código queda): la ruta lleva al Resumen con el mes y el filtro del link. Si vuelve: Quiénes serían VIP hoy con la regla de Fidelidad: la regla (cargada o deducida), seguirían, saldrían y entrarían (con «Bajar lista» y «Registrar acción» de los que saldrían) y la caída partida en tendencia de la tienda, mejor momento y pérdida real («Estimación»). Mientras calcula, se vuelve a mirar sola.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, sin la venta de todos los clientes: el «Acá va» con qué falta y quién lo pasa; con datos de ejemplo, las tres partes.
- **Casos borde:**
  - Sin la venta de todos los clientes: la herramienta entera es un «Acá va» (con «Cargar archivo» para quien carga).
  - Calculando: el mensaje sin rojo, y se vuelve a pedir cada 20 segundos.
  - La lista de un cálculo viejo (X-Lista-Desactualizada): avisa antes de bajar; un cálculo que no se pudo hacer (409): el «Acá va».
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar con un filtro en el link (no se filtra: lo dice); guardar una regla de 13 meses; «atrás» con la ventana de la regla abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Loyalty (/clientes-vip/loyalty)

`clientes-vip.pantalla-loyalty` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/loyalty`
- **API:** `GET /api/v1/clientes-vip/loyalty/resumen` · `GET /api/v1/clientes-vip/salesforce/estado` · `POST /api/v1/clientes-vip/salesforce/sincronizar` · `POST /api/v1/clientes-vip/etapa6/recalcular`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** Fuera de la pantalla desde el 28/12/2026 (Ivan: vacía o no pedida; el código queda): la ruta lleva a Perfil de clientes con el mes y el filtro del link. Si vuelve: Puntos y canjes de los VIP por mes, si los que canjean siguen comprando (por quintil, «Estimación», asociación y no efecto) y cuántos están en Salesforce con la marca VIP (solo lectura: «Sincronizar» para quien carga). Con el filtro, el grupo al lado de todos los VIP.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, sin Loyalty ni la conexión a Salesforce: los dos «Acá va» con quién lo pasa; con datos de ejemplo, las tres partes.
- **Casos borde:**
  - Sin Loyalty: «Puntos y canjes» es un «Acá va»; «En Salesforce» se ve igual.
  - Sin la conexión a Marketing Cloud: «Acá va», la prende Ivan (nada escribe en Salesforce).
  - Una sincronización que falló por el permiso del paquete (HTTPStatusError): lo explica.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Filtrar por sexo o edad justo después de cargarlos (409, se rearma); tocar «Sincronizar» dos veces; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Datos (/clientes-vip/datos)

`clientes-vip.pantalla-datos` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/datos`
- **API:** `GET /api/v1/clientes-vip/tablero` · `GET /api/v1/clientes-vip/externos` · `GET /api/v1/clientes-vip/etapa6/estado` · `GET /api/v1/clientes-vip/marca-propia/estado` · `GET /api/v1/clientes-vip/otras-cargas`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** La calidad de los datos del mes (los avisos, qué trae el archivo y los controles) y, cerrado, cómo se armaron los productos y las subcategorías (con «Rearmar» para quien carga). Fuera de la pantalla por pedido de Fidelidad (22/12/2026): las cargas, «Costos y gasto total», «Otros datos» y las definiciones (sus pedidos ya no salen al abrir Datos); cargar un archivo sigue arriba, en la cabecera.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: Datos con el mismo mes y el mismo filtro que la herramienta de antes.
- **Casos borde:**
  - Si la etapa 2 no se pudo traer, el motivo va en su desplegable.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Días y canal (/clientes-vip/dias)

`clientes-vip.pantalla-dias` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/dias`
- **API:** `GET /api/v1/clientes-vip/dias`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** Fuera de la pantalla desde el 28/12/2026 (Ivan: vacía o no pedida; el código queda): la ruta lleva a ¿Cómo nos fue? con el mes y el filtro del link. Si vuelve: Qué días y por qué canal compran (etapa 5): el día de la semana (índice con su rango, el mes o los 12 meses, y el año anterior solo en los meses con pareja), el día del mes por tramos, el peso de cada canal contra el año anterior y cada canal por día de la semana, y la venta de cada día contra su base con los días de un evento del Calendario (tocar un día dice sus eventos). La medición de cada evento está en Análisis, con link de ida y vuelta. No se filtra: con filtro, el aviso arriba. Un solo pedido al abrirse.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: las cuatro partes en segundos; sin la venta por día, cada cuadro con su «Acá va» (qué falta, quién lo pasa y cómo) y, para quien carga, «Cargar archivo».
- **Casos borde:**
  - Un mes cargado antes de la etapa 5: el canal por día dice «Acá va».
  - Con filtro: el aviso de que estos cuadros son de todos los VIP.
  - Mientras corre la 0130 (503): «se está preparando», sin rojo, y se vuelve a pedir solo.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Clientes VIP · Oportunidades (/clientes-vip/oportunidades)

`clientes-vip.pantalla-oportunidades` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/clientes-vip/oportunidades`
- **API:** `GET /api/v1/clientes-vip/ofertas` · `GET /api/v1/clientes-vip/oportunidades` · `GET /api/v1/clientes-vip/oportunidades/categoria` · `GET /api/v1/clientes-vip/ofertas/lista`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (solo lo da el superadmin; confidencial)
- **Qué hace:** Para crecer (etapa 5, sin promociones): qué ofrecer a cada cliente (a cuántos y por tipo, el valor por mes y «Sin oferta» con «Estimación», las categorías con su confianza o «Sin medir», las subcategorías con su producto representativo, la calibración y «Bajar lista para accionar», que queda en la auditoría), dónde crecer (lo que compran de menos, el techo, que no es lo que gastan afuera, y la billetera con su fuente o su «Acá va») y la primera compra y los productos puente. Con el filtro general. A la vista, «Qué ofrecer» (pide /ofertas al abrirse); «Dónde crecer» y «Primera compra y puentes» van cerrados y piden /oportunidades al abrir uno; el detalle de una categoría (su ventana) y el CSV, solo al tocarlos.
- **Camino feliz:** Sin el permiso: «No tenés permiso para ver Clientes VIP», sin pedidos sueltos. En la copia, con datos de ejemplo: las tres partes en segundos, con el mismo mes y el mismo filtro que la herramienta de antes.
- **Casos borde:**
  - Un grupo del filtro con menos de 10 clientes: el aviso, sin montos.
  - Una fila de menos de 10 clientes: «menos de 10 clientes» en lugar del monto.
  - Un mes que no es de los 3 últimos: el 409 como explicación, sin rojo.
  - Sin billetera cargada: el «Acá va» con el techo al lado y «Cargar el gasto total» para quien carga.
  - Sin el permiso: «No tenés permiso».
- **Cómo intentar romperla:**
  - Entrar por el link con un filtro que no existe (?quintil=9) o con ?comparar=1; «atrás» con una ventana abierta; celular a 390 px.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Elegir el mes, el filtro general y comparar

`clientes-vip.mes-y-filtro` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/clientes-vip/gestion` · `GET /api/v1/clientes-vip/gestion/comparar` · `GET /api/v1/clientes-vip/gestion/perfil`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view
- **Qué hace:** Cambia todo el informe a otro mes; filtra por sucursal, canal, estado, quintil, tipo, sexo y edad (dice sobre cuántos); compara dos grupos y muestra el perfil por sucursal.
- **Camino feliz:** En la copia: elegir el mes anterior, filtrar Ecommerce, «Copiar link» y comparar con Salón.
- **Casos borde:**
  - Un filtro que deja cero clientes.
  - Comparar un grupo consigo mismo.
- **Cómo intentar romperla:**
  - Cambiar de mes rápido; ?canal=marte (400); sucursal y otro corte juntos («sacá uno»); grupo con 0 clientes; mes sin perfil (409).
- **Datos:** crea audit_logs. · se limpia: Nada.

### ¿Qué lo explica?, artículos y dónde compraron

`clientes-vip.que-lo-explica` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/clientes-vip/gestion/explicacion` · `GET /api/v1/clientes-vip/gestion/explicacion/estado` · `POST /api/v1/clientes-vip/gestion/explicacion/rearmar` · `GET /api/v1/clientes-vip/gestion/articulos` · `GET /api/v1/clientes-vip/gestion/donde`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view (rearmar, además clientes_vip.cargar)
- **Qué hace:** La cascada que explica la variación del mes (precalculada, con ETag), los 15 artículos que más sumaron y restaron y dónde se compró cada uno. Rearmar vuelve a armar todo en segundo plano (6 por hora).
- **Camino feliz:** En la copia: ver la cascada, recargar (304) y bajar a artículos.
- **Casos borde:**
  - Un mes sin variación.
  - La cascada precalculada vieja (el ETag cambia al recargar).
- **Cómo intentar romperla:**
  - Mes armándose (estado, no error); falló (aviso con «Rearmar»); contra=otra (400); rearmar dos veces (409) o 7 en una hora (429); rearmar con el servidor justo de memoria (riesgo de tirar Render).
- **Datos:** crea Una corrida nueva al rearmar. · se limpia: Nada.

### Lista de clientes, ficha y la lista para Salesforce

`clientes-vip.listas-y-fichas` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/clientes-vip/clientes` · `GET /api/v1/clientes-vip/clientes/{id}` · `GET /api/v1/clientes-vip/gestion/grupo` · `GET /api/v1/clientes-vip/gestion/grupo/composicion` · `GET /api/v1/clientes-vip/alertas`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view
- **Qué hace:** Lista paginada con búsqueda y orden; la ficha de un cliente (queda en la auditoría); el CSV de un grupo para Salesforce (datos personales).
- **Camino feliz:** En la copia: buscar un cliente, abrir su ficha y bajar la lista de un grupo.
- **Casos borde:**
  - Buscar un cliente que no existe.
  - El CSV de un grupo enorme.
- **Cómo intentar romperla:**
  - Búsqueda de 41 caracteres (422); pagina=10001 (422); cliente inexistente (404); clave de grupo inventada (400).
  - La prueba de humo NUNCA baja listas (confidencial).
- **Datos:** crea audit_logs. · se limpia: Nada.

### Días y canal, margen, oportunidades, qué ofrecer, cierre del año y estados (etapa 5)

`clientes-vip.etapa5` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/clientes-vip/dias` · `GET /api/v1/clientes-vip/margen` · `GET /api/v1/clientes-vip/oportunidades` · `GET /api/v1/clientes-vip/oportunidades/categoria` · `GET /api/v1/clientes-vip/ofertas` · `GET /api/v1/clientes-vip/ofertas/lista` · `GET /api/v1/clientes-vip/clientes/{id}/etapa5` · `GET /api/v1/clientes-vip/escenarios` · `GET /api/v1/clientes-vip/estados`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view
- **Qué hace:** La etapa 5 (Fidelidad, sin promociones): la venta por día de la semana, por día del mes y por canal, con los eventos del Calendario; cuánto del cambio del margen es precio, costo, volumen y mezcla; lo que compran de menos contra clientes parecidos, el techo, la billetera (si se cargó), la primera compra y los productos puente; qué ofrecerle a cada cliente con su confianza y la lista para accionar; el cierre del año con y sin acciones; y los estados mes a mes. Lo estimado va con «Estimación» y su regla, y sin montos de partes de menos de 10 clientes.
- **Camino feliz:** En la copia, con datos de ejemplo: cada pedido contesta en segundos; lo que espera un dato muestra el «Acá va» con qué falta, quién lo pasa y cómo.
- **Casos borde:**
  - Un mes cargado antes de la etapa 5: el margen por artículo y el canal por día dicen «Volver a cargar» o «Acá va».
  - Un grupo del filtro con menos de 10 clientes: sin montos.
  - Las oportunidades de un mes que no es de los 3 últimos: 409 con el motivo.
- **Cómo intentar romperla:**
  - ?mes=2026-13 (400); un mes sin datos (404); un valor del filtro que no existe (400); sexo o edad en el filtro (400 con el «Acá va»); ?alcance=-1 (422); una categoría que no existe (404); mientras corre la 0130 (503).
- **Datos:** crea audit_logs (la ficha y la lista para accionar). · se limpia: Nada.

### Acciones con su grupo de control y su resultado

`clientes-vip.acciones` · crítica media · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/clientes-vip/acciones` · `GET /api/v1/clientes-vip/acciones/resumen` · `GET /api/v1/clientes-vip/acciones/previa` · `POST /api/v1/clientes-vip/acciones` · `PATCH /api/v1/clientes-vip/acciones/{id}` · `POST /api/v1/clientes-vip/acciones/{id}/rehacer` · `POST /api/v1/clientes-vip/acciones/{id}/anular` · `GET /api/v1/clientes-vip/acciones/{id}/lista`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view
- **Qué hace:** Registrar una acción (qué se hizo, a qué grupo) con su grupo de control congelado; se mide al mes siguiente. Corregir, rehacer (si ya está medida), anular con motivo y bajar su lista.
- **Camino feliz:** En la copia: la previa de un grupo, registrar «ZZ Prueba», anularla.
- **Casos borde:**
  - Una acción con el grupo de control vacío.
  - Rehacer una acción ya medida.
- **Cómo intentar romperla:**
  - Corregir una medida (409, se rehace); rehacer una no medida (409); grupos chicos (sin montos si un lado tiene menos de 10); fechas raras.
- **Datos:** crea Acciones y su lista congelada. · se limpia: Anularla.

### Descargar Excel de toda la base

`clientes-vip.descargar` · crítica baja · funcion · sin IA · solo en la copia

- **API:** `GET /api/v1/clientes-vip/datos`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view
- **Qué hace:** Arma en el navegador un Excel con las tablas pedidas, bajándolas en streaming. Puede pesar cientos de MB.
- **Camino feliz:** En la copia: un solo mes.
- **Casos borde:**
  - Cancelar a la mitad de la descarga.
  - Una tabla vacía.
- **Cómo intentar romperla:**
  - Toda la base en un celular; cerrar el panel a mitad; tabla=inventada (400); desde mayor que hasta.
- **Datos:** crea audit_logs. · se limpia: Nada.

### Cargar el archivo mensual

`clientes-vip.cargar` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/clientes-vip/cargas` · `POST /api/v1/clientes-vip/cargas/{id}/filas` · `POST /api/v1/clientes-vip/cargas/{id}/detalle` · `POST /api/v1/clientes-vip/cargas/{id}/terminar` · `POST /api/v1/clientes-vip/clientes/recalcular` · `POST /api/v1/clientes-vip/otras-cargas` · `POST /api/v1/clientes-vip/otras-cargas/{id}/filas` · `POST /api/v1/clientes-vip/otras-cargas/{id}/terminar`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view y clientes_vip.cargar
- **Qué hace:** Lee en el navegador Excel, CSV, TXT o ZIP, pregunta las columnas que no reconoce, muestra qué leyó y sube el resumen en tandas y el detalle comprimido. No hay ruta para borrar una carga. Con «¿Qué vas a cargar?» (una sola pregunta), también el costo por artículo y el gasto total de la etapa 5 y los otros datos de la etapa 6 (sexo y edad, cédulas, la venta de la tienda, la de todos los clientes, Loyalty y marca propia), estos leídos en el lector aparte.
- **Camino feliz:** En la copia, con un archivo de ejemplo chico: la barra hasta el final y el mes nuevo.
- **Casos borde:**
  - Un archivo con las columnas en otro orden o con otros nombres.
  - Cortar la conexión a la mitad de la carga.
- **Cómo intentar romperla:**
  - Vacío; un .pdf renombrado; CSV con «;» y coma decimal; fechas ambiguas; un ZIP con 20 CSV; 300 MB; cerrar a mitad; una tanda a una carga terminada (409); base casi llena (507).
- **Datos:** crea Miles de filas. · se limpia: No se puede borrar: nunca en producción.

### Cargar el costo por artículo y el gasto total con lo de afuera (billetera)

`clientes-vip.cargas-externas` · crítica media · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/clientes-vip/externos` · `POST /api/v1/clientes-vip/externos/{id}/filas` · `POST /api/v1/clientes-vip/externos/{id}/terminar` · `GET /api/v1/clientes-vip/externos` · `POST /api/v1/clientes-vip/externos/{id}/anular`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view y clientes_vip.cargar
- **Qué hace:** Lee en el navegador un archivo con el costo por artículo y mes, o con el gasto mensual total del cliente contando lo de afuera (por cliente o por segmento), con su fuente; lo sube en tandas de 5.000 y, al terminar, los costos rearman los meses que los usan. Anular con motivo vuelve a la carga anterior.
- **Camino feliz:** En la copia, con un archivo de costos inventado de un mes: terminar, el aviso de que el mes se rearma y, después, el margen por artículo de ese mes.
- **Casos borde:**
  - Una billetera que da más de 100% (se avisa: la fuente puede venir con IVA o ser anual).
  - Anular la última carga de costos de un mes: manda la anterior.
- **Cómo intentar romperla:**
  - Fuente de 2 letras (422); una tanda a una carga terminada (409); un costo negativo o sin número; un número de cliente de más de 2^63−1 (400); base casi llena (507); motivo de anular de 2 letras (422).
- **Datos:** crea Cargas externas con sus filas. · se limpia: Anularla.

### Chat con Valentina en Clientes VIP

`clientes-vip.valentina` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/clientes-vip/valentina/hablar`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** clientes_vip.view. Tope 80 por día y 15 por minuto
- **Qué hace:** Contesta sobre su informe y los datos y puede dejar un filtro puesto. De un grupo, totales; nunca un cliente suelto. Desde el 30/12/2026 (Ecosistema, etapa 3), «¿por qué bajó Frescos?» o «¿sirvió la promo X?» lo contesta con las frases del cruce de las acciones del mes (las mismas de «¿Qué lo explica?»), con lo que ve quien le escribe.
- **Camino feliz:** En la copia: «¿cómo nos fue este mes?».
- **Casos borde:**
  - Pedirle los datos de un cliente suelto: no los da.
  - Pedirle un filtro que no existe.
- **Cómo intentar romperla:**
  - 1 o 2.001 caracteres (422); 21 turnos (422); pedirle datos personales; inyección; 81 en el día (429); IA caída (502).
- **Datos:** crea Uso de IA y auditoría. · se limpia: Nada.

### Lo que publica la rutina de Valentina

`clientes-vip.lo-de-valentina` · crítica media · api · usa IA · solo en la copia

- **API:** `POST /api/v1/clientes-vip/informes` · `GET /api/v1/clientes-vip/informes` · `POST /api/v1/clientes-vip/memoria` · `GET /api/v1/clientes-vip/memoria` · `PATCH /api/v1/clientes-vip/memoria/{id}` · `POST /api/v1/clientes-vip/valentina/clientes` · `GET /api/v1/clientes-vip/numeros` · `GET /api/v1/clientes-vip/detalle` · `GET /api/v1/clientes-vip/detalle/{carga}/{nombre}` · `GET /api/v1/clientes-vip/etapa5/resumen` · `GET /api/v1/clientes-vip/etapa6/resumen`
- **Quién:** Fidelidad de Clientes (Carolina, Emilia) y la gerencia; Valentina con su cuenta. La cuenta de pruebas no lo tiene: en producción solo se comprueba que dice «No tenés acceso»
- **Permiso:** Leer: clientes_vip.view. Publicar: clientes_vip.view y clientes_vip.cargar (la cuenta de Valentina)
- **Qué hace:** La rutina baja los números y el detalle y publica su informe del mes, lo que ve de cada cliente y su memoria.
- **Camino feliz:** Revisión manual: el informe de Valentina del último mes figura en el tablero.
- **Casos borde:**
  - Publicar dos veces el mismo mes: vale la última.
  - Un informe sin datos nuevos.
- **Cómo intentar romperla:**
  - Informe de 49 caracteres (422); tanda de 5.001 (422); detalle sin gzip (400); parte de más de 8 MB (400).
- **Datos:** crea Informes y notas (sin borrado). · se limpia: Nada.

### Los resúmenes de Clientes VIP (fondo)

`clientes-vip.resumenes-de-fondo` · crítica media · fondo · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Trabajo de fondo:** `run_resumenes_vip_loop` (app/main.py)
- **Quién:** Quien mira Clientes VIP
- **Permiso:** Ninguno: corre solo en el servidor.
- **Qué hace:** Arranca a los 3 minutos (marca lo que cortó el reinicio) y después cada hora arma los resúmenes que faltan.
- **Camino feliz:** Después de cargar un mes, en menos de una hora los resúmenes están listos y el informe no dice «calculando».
- **Casos borde:**
  - Un reinicio a la mitad de un cálculo: queda marcado como cortado y se vuelve a hacer.
  - Un mes sin datos nuevos: no recalcula nada.
- **Cómo intentar romperla:**
  - En la copia: cargar dos meses seguidos rápido.


<a id="escuadron"></a>

## La oficina del Escuadrón, la pizarra, la biblioteca y Tus pedidos

Noche: viernes.

### La oficina del Escuadrón (/escuadron)

`escuadron.oficina` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/escuadron`
- **API:** `GET /api/v1/escuadron`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** escuadron.oficina (con escuadron.pedir o admin sin la oficina: «Tus pedidos»; sin nada: «No tenés acceso»)
- **Qué hace:** El dibujo de la oficina con los ocho, qué hace cada uno, sus entregas y carteles, los cuadros de los precursores, el panel «Salud de la plataforma» y la lista «Quién es quién». Se pide cada minuto.
- **Camino feliz:** Abrir /escuadron: el dibujo y la lista en menos de 3 s. La cuenta de pruebas no tiene la oficina: tiene que decir «No tenés acceso».
- **Casos borde:**
  - Un integrante sin estado (no corrió su rutina).
  - En el celular, la oficina y el panel de salud entran a lo ancho.
- **Cómo intentar romperla:**
  - Servidor caído («Probar de nuevo»); pestaña oculta mucho tiempo; reloj del navegador corrido; 375 px; solo teclado; una externa con escuadron.oficina (403).

### El panel «Salud de la plataforma»

`escuadron.salud` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `publicar`

- **Dónde:** `/escuadron#salud`
- **API:** `GET /api/v1/escuadron/salud` · `POST /api/v1/escuadron/salud/resultados` · `GET /api/v1/escuadron/salud/evidencia/{clave}`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** Ver: escuadron.oficina, escuadron.contar, escuadron.probar o platform.admin. Anotar: escuadron.contar o escuadron.probar. La captura: escuadron.oficina o platform.admin
- **Qué hace:** Qué anda, qué no y qué no se pudo probar de cada función del mapa, desde cuándo y con su evidencia; la última prueba de la mañana con su tiempo, su gasto de IA y la versión.
- **Camino feliz:** Después de la prueba de la mañana: «Última prueba en producción: hoy…» y los contadores.
- **Casos borde:**
  - Ninguna prueba en producción todavía: dice que no se probó nada, nunca «todo anda».
  - Una función que no se pudo volver a probar después de un «no anda»: sigue en rojo con el aviso.
- **Cómo intentar romperla:**
  - Una clave que no está en el mapa (422); 401 resultados (422); una captura que no es una imagen o de más de 400 KB (422); sin Storage («sin_storage», sin captura); la prueba no corrió (cartel ámbar).
- **Datos:** crea salud_plataforma y salud_corridas. · se limpia: Se reemplaza cada corrida.

### Hablar con un integrante

`escuadron.chat` · crítica media · funcion · usa IA · solo en la copia

- **API:** `POST /api/v1/escuadron/{agente}/hablar` · `GET /api/v1/escuadron/para-pedir`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** escuadron.oficina (a cualquiera de los ocho); sin la oficina y con escuadron.pedir, solo a Clara
- **Qué hace:** Chat con su personalidad y lo que está haciendo; la respuesta llega de a poco (SSE), puede buscar en internet y citar. 150 mensajes por día, 15 por minuto, 40 s por respuesta.
- **Camino feliz:** En la copia: hablarle a Ramiro y ver la respuesta terminar en menos de 40 s.
- **Casos borde:**
  - Un mensaje de 2.001 caracteres.
  - Cortar la conexión a mitad de la respuesta (SSE): no queda girando.
- **Cómo intentar romperla:**
  - 1 o 2.001 caracteres (422); 41 turnos (422); agente inventado (404); sin la oficina a Ramiro (403); chat apagado (503); «Parar» a mitad; cortar la red; 151 mensajes (429); que revele su prompt.
- **Datos:** crea Uso de IA. · se limpia: Nada.

### Avisar qué está haciendo (las rutinas)

`escuadron.estado` · crítica baja · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `PUT /api/v1/escuadron/estado/{agente}`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** escuadron.contar (cuentas de agente)
- **Qué hace:** Un agente avisa desde la nube qué hace y por cuántos minutos, con su entrega o su cartel.
- **Camino feliz:** La rutina de la mañana: «Ramiro: probando la plataforma en producción» y al terminar la entrega con el link a /escuadron#salud.
- **Casos borde:**
  - Un estado con minutos negativos o un integrante que no existe.
  - Dos rutinas avisando a la vez del mismo integrante.
- **Cómo intentar romperla:**
  - minutos 0 o 721 (422); agente inventado (404); si_hace que no coincide (409); sin el permiso (403); entrega de 201 (422).
- **Datos:** crea El estado. · se limpia: Vence solo.

### «Ya lo leí» del cartel rojo de un escritorio

`escuadron.alerta-leida` · crítica baja · api · sin IA · solo en la copia

- **Dónde:** `/escuadron`
- **API:** `POST /api/v1/escuadron/alerta/{agente}/leida`
- **Quién:** Ivan y quien administra el Escuadrón (un admin o la cuenta de agente)
- **Permiso:** platform.admin o escuadron.contar
- **Qué hace:** Al tocar el «!» (o abrir la conversación) se ve el cartel con «Ya lo leí»: lo saca sin tocar el estado ni lo que está haciendo, y el mismo texto no vuelve a prenderse ese día.
- **Camino feliz:** Valentina con «No se pudo leer: Botiga»: tocar su «!», leer el cartel, «Ya lo leí»; el cartel se va y la corrida que repite lo mismo ese día no lo vuelve a prender.
- **Casos borde:**
  - Un agente sin cartel (404).
  - El mismo texto al día siguiente, o uno distinto el mismo día: vuelve a prenderse.
- **Cómo intentar romperla:**
  - agente inventado (404); sin cartel (404); sin el permiso, con solo la oficina (403); 31 por minuto (429).
- **Datos:** crea Anota el cartel leído en el estado del agente. · se limpia: Nada: se pisa con el próximo.

### Buzón de salida del correo (las rutinas)

`escuadron.correo` · crítica alta · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `POST /api/v1/escuadron/correo/enviar` · `POST /api/v1/escuadron/correo/copia`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** Solo la cuenta de agente de las rutinas
- **Qué hace:** Las rutinas le pasan un mail armado y sale por Gmail. Tope de 250 destinatarios en 24 h y 120 por hora.
- **Camino feliz:** El aviso de una falla crítica de la prueba de la mañana sale por acá a Ivan.
- **Casos borde:**
  - El tope de 120 por hora.
  - Un destinatario mal escrito.
- **Cómo intentar romperla:**
  - Una persona admin con escuadron.contar (403); adjuntos de más (413); 51 destinatarios (422); pasar el tope (429); Gmail caído (502). La prueba avisa una vez por falla nueva.
- **Datos:** crea Auditoría (sin direcciones). · se limpia: Nada.

### Buzón de entrada del correo (las rutinas)

`escuadron.correo-entrada` · crítica alta · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/escuadron/correo/recibidos` · `POST /api/v1/escuadron/correo/recibidos/leer` · `GET /api/v1/escuadron/correo/recibidos/{correo_id}`
- **Quién:** Las rutinas con la cuenta de agente
- **Permiso:** Solo la cuenta de agente de las rutinas
- **Qué hace:** Desde el 22/12/2026 (todo por Gmail) la plataforma lee por IMAP la casilla de Gmail del Escuadrón, en solo lectura, y se la pasa a las rutinas: la lista desde una fecha, sin texto, y los mails enteros por su id (gm-…). El texto va solo si el mail es de confianza (el sello de Google y el dominio); de lo propio, solo lo que salió por /correo/enviar.
- **Camino feliz:** Con la cuenta de agente, GET /escuadron/correo/recibidos con desde = hace 3 días y limite = 50 devuelve 200 con la casilla y los mails (solo lee: en Gmail no cambia nada).
- **Casos borde:**
  - Un mail con un adjunto de varios MB: se baja hasta 1 MB y vuelve con recortado: true.
  - Un id de Resend de antes: 422 «contestá el mail nuevo».
- **Cómo intentar romperla:**
  - Una persona admin o el superadmin (403); un id raro o de Resend (422); desde del futuro o de hace más de 400 días (422); pedir un «Recuperá tu contraseña» por su id (404, nunca su texto); un Authentication-Results falso agregado por el remitente o un remitente de sobre armado con comillas y paréntesis (no verificado); un «Fuera de la oficina» (automatico: true); con propios y cientos de avisos de la campanita, lo recibido sigue entrando (lo propio se filtra antes del tope); Gmail lento o caído (502); la contraseña de aplicación cambiada (503 con lo que contestó Gmail).
- **Datos:** crea Nada (lee la casilla en solo lectura). · se limpia: Nada.

### La pizarra

`escuadron.pizarra` · crítica alta · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/escuadron/pizarra` · `POST /api/v1/escuadron/pizarra` · `PATCH /api/v1/escuadron/pizarra/{id}` · `GET /api/v1/escuadron/pueden-pedir`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** Ver: escuadron.oficina, escuadron.contar o platform.admin. Escribir: escuadron.contar o platform.admin
- **Qué hace:** Lo que nos pidieron y el plan, en Te toca a vos, En curso y A desarrollar. Las rutinas anotan y cambian filas (no hay DELETE: se cierra como descartada). Las fallas críticas de la prueba de la mañana entran acá.
- **Camino feliz:** Abrir la pizarra, «Ver todo» de un plan largo y cerrar con Escape.
- **Casos borde:**
  - Una fila sin título.
  - Cerrar una fila como descartada y volver a abrirla.
- **Cómo intentar romperla:**
  - Título de 1 o 201 (422); plan de 6.001 (422); estado inventado (422); cambiar una fila mientras Ivan decide (409); la prueba de humo nunca escribe acá desde la cuenta de pruebas.
- **Datos:** crea Filas de la pizarra. · se limpia: Se descartan.

### Aprobar el plan o pedir cambios

`escuadron.responder-plan` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/escuadron/pizarra/{id}/respuesta`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** Quien pidió el cambio (o un admin), con el plan listo
- **Qué hace:** «Me parece bien» o «Quiero cambiar algo» con un comentario; avisa a los superadmin.
- **Camino feliz:** En la copia: aprobar un plan de prueba y verlo en En curso.
- **Casos borde:**
  - Pedir cambios sin comentario.
  - Responder dos veces el mismo plan.
- **Cómo intentar romperla:**
  - Un plan que no está listo (403); el de otro sin ser admin (404); comentario de 2 o 1.001 (422); doble clic; dos pestañas.
- **Datos:** crea Estado y avisos. · se limpia: Nada.

### La decisión de Ivan (A pruebas, A producción, No), con el botón o por mail

`escuadron.decision` · crítica alta · funcion · sin IA · solo en la copia

- **API:** `POST /api/v1/escuadron/pizarra/{id}/decision` · `POST /api/v1/escuadron/pizarra/decision-por-mail`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** Botón: solo Ivan, con el cambio hecho. Por mail: solo la cuenta de agente de las rutinas (el servidor lee el mail en la casilla de Gmail del Escuadrón y verifica con el sello de Google que sea de Ivan)
- **Qué hace:** El publicador de GitHub lo hace cada 5 minutos y la tarjeta pasa sola a la biblioteca. Desde el 22/12/2026 la palabra clave de Ivan por mail vale lo mismo que el botón: la pasa la rutina del correo y el servidor mira que el mail sea de Ivan, reciente, no un reenvío, con la palabra sola en la primera línea y sobre ese PR.
- **Camino feliz:** No se puede probar con la cuenta de pruebas (solo Ivan): revisión manual de que tras un «A producción» la tarjeta pasa a la biblioteca en menos de 10 minutos.
- **Casos borde:**
  - Una decisión sobre un PR ya mergeado o cerrado.
  - La palabra clave por mail y el botón a la vez: una sola decisión.
- **Cómo intentar romperla:**
  - Otra cuenta (403); sin PR (403); decisión inventada (422); cambiarla mientras el publicador trabaja.
  - Por mail: un reenvío, un mail viejo, una palabra que no está sola en la primera línea, otro PR o un mail de otra persona (422 con el motivo y queda en el AuditLog); el mismo mail dos veces (nueva: false); un id de Resend de antes (422: «contestá el mail nuevo»); un sello falso agregado por el remitente o armado en el remitente de sobre (422); sin la casilla de Gmail configurada o con la contraseña de aplicación cambiada (503); Gmail caído (502).
- **Datos:** crea La decisión. · se limpia: Nada.

### Pedidos que llegan por mail (las rutinas)

`escuadron.pedidos-por-correo` · crítica media · api · sin IA · solo en la copia

- **API:** `POST /api/v1/escuadron/pizarra/pedidos-por-correo` · `POST /api/v1/escuadron/pizarra/{id}/vincular-correo` · `POST /api/v1/escuadron/pizarra/{id}/respuesta-por-correo`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** Solo la cuenta de agente de las rutinas
- **Qué hace:** La rutina del correo anota un pedido a nombre de quien escribió, engancha un mail a un pedido o registra la respuesta al plan.
- **Camino feliz:** Revisión: un pedido llegado por mail figura con «llegó por mail».
- **Casos borde:**
  - Un mail de alguien sin cuenta.
  - Un mail que responde a un pedido ya cerrado.
- **Cómo intentar romperla:**
  - Mail de alguien sin cuenta o sin el permiso (403); correo_id raro (422); vincular un mail ajeno (403).
- **Datos:** crea Filas de la pizarra. · se limpia: Nada.

### La biblioteca (el archivo) y los pedidos terminados

`escuadron.biblioteca` · crítica baja · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/escuadron/archivo` · `GET /api/v1/escuadron/archivo/item` · `GET /api/v1/escuadron/pizarra/terminados`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** escuadron.oficina (los mails, solo el equipo de Tienda)
- **Qué hace:** Todo lo que hizo el Escuadrón (PR, commits, mails y, desde el 30/12/2026, lo que estudió cada uno con su fuente) con filtros y búsqueda, la biblioteca de cada uno (Lecciones, por integrante; también desde «Lo que estudió» en su chat) y lo que salió de la pizarra. Las lecciones vienen del Drive de las lechuzas (desde el 31/12/2026, solo ahí), de memoria casi siempre.
- **Camino feliz:** Filtrar por PR, buscar «RRSS» y abrir el último PR. En «Lecciones», tocar a Valentina y abrir su última lección: se ve de dónde salió.
- **Casos borde:**
  - Buscar algo que no existe.
  - Muchos PR: la lista pagina.
  - «Todo» con lecciones del Drive y PR de la base: van mezclados por fecha, sin repetirse entre páginas.
- **Cómo intentar romperla:**
  - Búsqueda de 101 (422); pagina=1001 (422); GitHub caído la primera vez; un PR con <script> (no se ejecuta); clave inexistente (404); el Drive sin contestar (la lista dice «La biblioteca del Drive no contesta ahora» y muestra lo demás; una lección abierta, 503).

### La hora de estudio: lecciones y memoria de cada uno (las rutinas)

`escuadron.hora-de-estudio` · crítica baja · api · sin IA · solo en la copia

- **API:** `GET /api/v1/agentes/{agente}/lecciones` · `POST /api/v1/agentes/{agente}/lecciones` · `GET /api/v1/agentes/{agente}/lo-que-sabe` · `GET /api/v1/agentes/biblioteca/semana` · `POST /api/v1/agentes/biblioteca/reindexar`
- **Quién:** Las rutinas del Escuadrón con la cuenta de agente (la hora de estudio del fin de semana; la mañana, el día y la noche leen lo que sabe cada uno)
- **Permiso:** escuadron.contar o platform.admin
- **Qué hace:** Cada integrante guarda lo que estudió (o buscó porque no lo sabía) con su fuente, un resumen y cómo se aplica en Tienda Inglesa; queda solo en el Drive de las lechuzas (un archivo por lección y un índice; desde el 31/12/2026, nada en la base) y se ve en la oficina. Las rutinas leen lo que sabe cada uno (su memoria del oficio y lo último que estudió) antes de trabajar, y la hora de estudio sabe a quién le toca.
- **Camino feliz:** En la copia: guardar una lección de Ramiro con una fuente https, verla en GET lecciones y en la biblioteca de la oficina, y que lo-que-sabe la nombre.
- **Casos borde:**
  - La misma lección dos veces el mismo día: se pisa, no se duplica.
  - Sin el permiso del Drive o con el Drive caído: 503 «La biblioteca del Drive no contesta ahora» y la lección no queda (la rutina la vuelve a mandar); lo-que-sabe sigue sin las lecciones ni la memoria (también en el Drive desde el 01/01/2027) y lo dice.
  - El índice roto o borrado: guardar lo arma de nuevo con los archivos; POST reindexar también.
  - Una lección que nombra Clientes VIP: no se guarda (422).
- **Cómo intentar romperla:**
  - Una fuente http, una IP o «localhost» (422); sin fuentes (422); un agente que no es de los ocho (404); un resumen de 3 letras (422); el Drive caído o lento (503, nunca un 500; reintentar no la duplica).
- **Datos:** crea Lecciones en el Drive del Escuadrón (Biblioteca del Escuadrón/) y notas de la memoria (ámbitos oficio y para_estudiar). · se limpia: En la copia se borra la base entera; en producción no se prueba.

### Tus pedidos (sin la oficina) y pedirle un cambio a Clara

`escuadron.tus-pedidos` · crítica media · funcion · usa IA · solo en la copia

- **API:** `GET /api/v1/escuadron/pizarra` · `GET /api/v1/escuadron/para-pedir` · `POST /api/v1/escuadron/{agente}/hablar` · `POST /api/v1/escuadron/pizarra/{id}/respuesta`
- **Quién:** Ivan, quienes entran a la oficina y quienes le piden cambios al Escuadrón; las rutinas con la cuenta de agente
- **Permiso:** escuadron.pedir o platform.admin, sin la oficina
- **Qué hace:** Una columna con lo que pidió la persona y el chat de Clara para pedir un cambio, que lo anota en la pizarra.
- **Camino feliz:** En la copia: con una cuenta que solo tiene escuadron.pedir, pedirle un cambio chico a Clara y verlo en la lista.
- **Casos borde:**
  - Una persona sin pedidos.
  - Pedir un cambio sin permiso de pedir.
- **Cómo intentar romperla:**
  - Pedir la pizarra entera (trae solo lo suyo); un pedido ajeno (404); externa con escuadron.pedir (403); hablarle a otro (403).
  - Con la cuenta de pruebas no: anotaría pedidos falsos.
- **Datos:** crea Filas de la pizarra. · se limpia: Se descartan.

### Los proyectos de la oficina y su cronograma (ver)

`escuadron.proyectos` · crítica media · funcion · sin IA · en producción solo se mira; lo que escribe, en la copia

- **Dónde:** `/escuadron`
- **API:** `GET /api/v1/escuadron/proyectos` · `GET /api/v1/escuadron/proyectos/etapas/{etapa_id}`
- **Quién:** Ivan y el equipo de Tienda que entra a la oficina; las rutinas del Escuadrón
- **Permiso:** Ver: entrar a la oficina y ser del equipo de Tienda, un admin o la cuenta de agente.
- **Qué hace:** La línea de tiempo de cada proyecto con sus etapas, porcentajes, atrasos, el resumen de una línea y lo que espera a Ivan; cada etapa abre sus tarjetas de la pizarra, sus PR y su historial.
- **Camino feliz:** En la oficina, los proyectos se ven con sus etapas en la línea de tiempo; abrir una etapa muestra sus tarjetas y su historial; lo atrasado se ve arriba.
- **Casos borde:**
  - Un proyecto sin etapas o con todas publicadas.
  - Una etapa enganchada a una tarjeta que se descartó en la pizarra.
- **Cómo intentar romperla:**
  - Pedir /etapas/{id} de una etapa que no existe o de otro proyecto.
  - Entrar con una cuenta externa (agencia) o sin la oficina: 403.
  - Muchos proyectos y etapas: la línea de tiempo en el celular a 390 px.

### Los proyectos: crear, reprogramar y enganchar tarjetas

`escuadron.proyectos-editar` · crítica media · funcion · sin IA · solo en la copia

- **Dónde:** `/escuadron`
- **API:** `POST /api/v1/escuadron/proyectos` · `PATCH /api/v1/escuadron/proyectos/{proyecto_id}` · `POST /api/v1/escuadron/proyectos/{proyecto_id}/etapas` · `PATCH /api/v1/escuadron/proyectos/etapas/{etapa_id}` · `PUT /api/v1/escuadron/proyectos/etapas/{etapa_id}/tarjetas` · `POST /api/v1/escuadron/proyectos/cargar`
- **Quién:** Ivan, los admins y las rutinas del Escuadrón (pedidos.py cargar-proyectos)
- **Permiso:** Editar: Ivan o un admin y la cuenta de agente de las rutinas.
- **Qué hace:** Crear un proyecto, cambiarle el título o el orden o archivarlo; crear o cambiar una etapa (reprogramar exige motivo); con qué tarjetas de la pizarra se engancha; y cargar todo por clave (idempotente, también en seco).
- **Camino feliz:** En la copia: cargar un proyecto con dos etapas por /cargar, reprogramar una con motivo y engancharle una tarjeta; el cronograma lo muestra al instante.
- **Casos borde:**
  - Reprogramar sin motivo: lo rechaza.
  - Cargar dos veces lo mismo por /cargar: no duplica (idempotente).
- **Cómo intentar romperla:**
  - Una fecha de fin antes que la de inicio.
  - Enganchar una tarjeta que no existe o que ya está en otra etapa.
  - Editar con una cuenta que solo ve la oficina: 403.
- **Datos:** crea Proyectos y etapas que ve Ivan. · se limpia: Solo en la copia: en producción son los de Ivan.


<a id="chats"></a>

## Los chats de los agentes

Noche: viernes.

### Don Tino (Inicio y la burbuja)

`chats.don-tino` · crítica media · funcion · usa IA · en producción, limpiando lo que crea · prueba de la mañana: `ia-lunes` · su IA se prueba los lunes

- **API:** `POST /api/v1/chat/message`
- **Quién:** Todas las personas, en el chat de cada herramienta
- **Permiso:** ai.don_tino (no aparece para externas, ni donde hay ayudante del Escuadrón)
- **Qué hace:** El guía de la plataforma: contesta cómo usar cada cosa con lo que la persona puede usar y consulta el calendario según sus permisos. 2.000 caracteres, 10 turnos, 15 por minuto, sin tope diario.
- **Camino feliz:** Los lunes: «¿cómo cargo una tarea en el calendario?» y pasos correctos.
- **Casos borde:**
  - Preguntar algo de una herramienta que la persona no puede usar: no se la explica.
  - Un mensaje de 2.001 caracteres.
- **Cómo intentar romperla:**
  - 2.001 caracteres (400 «Message too long», en inglés); sin clave (503, en inglés); una herramienta que la persona no tiene; que no aparezca en /precios, /clientes-vip ni /escuadron; sin tope diario; IA caída (500 genérico).
- **Datos:** crea Uso de IA. · se limpia: Nada.

### Pedir un cambio desde cualquier chat

`chats.pedir-un-cambio` · crítica media · funcion · usa IA · solo en la copia

- **Quién:** Todas las personas, en el chat de cada herramienta
- **Permiso:** superadmin, platform.admin o escuadron.pedir (nunca externas ni automáticas)
- **Qué hace:** Si la persona pide un cambio, el agente lo anota en la pizarra con su nombre (uno por respuesta) y avisa a los superadmin.
- **Camino feliz:** En la copia: «Quiero que el botón de bajar el Excel diga Descargar» y aparece en la pizarra.
- **Casos borde:**
  - Pedir dos cambios en el mismo mensaje: uno por respuesta.
  - Quien no puede pedir cambios: el agente lo explica sin anotar.
- **Cómo intentar romperla:**
  - Sin el permiso: explica y no anota; dos cambios en un mensaje (anota uno); pedirle 5 veces; base caída al anotar. Con la cuenta de pruebas nunca: ensucia la pizarra.
- **Datos:** crea Una fila en la pizarra y avisos. · se limpia: Se descarta con PATCH.

### Memoria y señales de los agentes (las rutinas)

`chats.memoria-y-senales` · crítica baja · api · sin IA · en producción solo se mira; lo que escribe, en la copia

- **API:** `GET /api/v1/agentes` · `GET /api/v1/agentes/{agente}/memoria` · `POST /api/v1/agentes/{agente}/memoria` · `POST /api/v1/agentes/{agente}/memoria/{id}/retirar` · `GET /api/v1/agentes/{agente}/senales` · `POST /api/v1/agentes/{agente}/senales/revisadas`
- **Quién:** Todas las personas, en el chat de cada herramienta
- **Permiso:** escuadron.contar o platform.admin
- **Qué hace:** Lo que la gente corrige de Valentina, Lucía y Ramiro queda como señal; las rutinas la vuelven lecciones de su memoria. Desde el 30/12/2026 los ocho tienen también su memoria del oficio (ámbito oficio: correcciones de Ivan, lo que pasó en la plataforma, lo que estudiaron) y lo que dejan para estudiar (para_estudiar). Desde el 01/01/2027 la memoria vive en el Drive de las lechuzas (Memoria del Escuadrón/memoria.json; la de Clientes VIP sigue en la base); las señales, en la base.
- **Camino feliz:** GET /agentes devuelve las tareas de cada uno.
- **Casos borde:**
  - Una señal de una validación ya borrada: sobrevive.
  - Dos rutinas leyendo las señales a la vez.
  - La misma nota dos veces (la rutina reintenta): vuelve la que ya estaba, no se duplica.
  - Con el Drive caído: 503 «La memoria del Drive no contesta ahora», nunca un 500.
  - Una nota que habla de Clientes VIP: 422 y a dónde va (su memoria, en la base).
- **Cómo intentar romperla:**
  - Ámbito de otro agente (404); limite=501 (422); 501 ids (422); nota de 2.001 (422).
- **Datos:** crea Memoria y señales revisadas. · se limpia: Retirar la nota.

### Mini Fer, el asistente personal (/mini-fer)

`chats.mini-fer` · crítica media · pantalla · sin IA · en producción solo se mira; lo que escribe, en la copia · prueba de la mañana: `pantallas`

- **Dónde:** `/mini-fer`
- **API:** `GET /api/v1/mini-fer/bandeja` · `POST /api/v1/mini-fer/mensajes` · `PATCH /api/v1/mini-fer/bandeja/{id}` · `POST /api/v1/mini-fer/bandeja/{id}/decidir` · `POST /api/v1/mini-fer/bandeja/{id}/visto` · `DELETE /api/v1/mini-fer/conversacion` · `GET /api/v1/mini-fer/memoria` · `POST /api/v1/mini-fer/memoria` · `PATCH /api/v1/mini-fer/memoria/{id}` · `DELETE /api/v1/mini-fer/memoria/{id}` · `DELETE /api/v1/mini-fer/memoria`
- **Quién:** La persona que tiene Mini Fer (la marca el superadmin) y un admin, para probar
- **Permiso:** Tener Mini Fer (mini_fer_duenas) o platform.admin; nadie ve la bandeja ni la memoria de otro
- **Qué hace:** La página de Mini Fer, solo el chat y sin menú (pensada para el celular): le escribe, la rutina de la nube contesta en unos minutos (de lunes a viernes de 8 a 18) y ahí mismo ve los resúmenes de su correo de Outlook y los borradores con «Mandar» o «Cambiar». «Qué recuerdo de vos»: lo que aprendió de ella. Sin clave API.
- **Camino feliz:** Con una cuenta admin en la copia: abrir /mini-fer, escribir «hola», ver «Mini Fer lo está viendo…»; abrir «Qué recuerdo de vos», agregar un recuerdo y borrarlo.
- **Casos borde:**
  - Fuera de horario: dice «Mini Fer contesta de lunes a viernes de 8 a 18».
  - Una cuenta sin Mini Fer ni admin: «No tenés acceso a Mini Fer», sin links a otro lado.
  - Un admin que prueba: chat sí, correo no (aviso arriba).
- **Cómo intentar romperla:**
  - Mensaje de 4.001 caracteres (422); «Mandar» sin confirmar (422); cambiar un borrador ya aprobado (409); 13 mensajes en un minuto (429); celular a 390 px en modo oscuro.
- **Datos:** crea mini_fer_bandeja y mini_fer_memoria de quien prueba. · se limpia: «Borrar la conversación» y «Borrar todo lo que recuerdo».

### La rutina de Mini Fer (cuenta de agente)

`chats.mini-fer-rutina` · crítica media · api · sin IA · solo en la copia

- **API:** `GET /api/v1/mini-fer/agente/pendiente` · `GET /api/v1/mini-fer/agente/{id}/trabajo` · `GET /api/v1/mini-fer/agente/{id}/contexto` · `POST /api/v1/mini-fer/agente/{id}/consultar` · `POST /api/v1/mini-fer/agente/{id}/items` · `POST /api/v1/mini-fer/agente/items/{id}/resultado` · `POST /api/v1/mini-fer/agente/{id}/memoria` · `PATCH /api/v1/mini-fer/agente/{id}/memoria/{id}` · `DELETE /api/v1/mini-fer/agente/{id}/memoria/{id}`
- **Quién:** La rutina de Mini Fer en la nube (skill mini-fer-correo)
- **Permiso:** La cuenta de agente: clave fija y escuadron.contar, ni admin ni superadmin
- **Qué hace:** Lo que usa la rutina: qué hay pendiente, la conversación y la memoria, la guía de la plataforma (la de Don Tino), las consultas de solo lectura de Don Tino con los permisos de ella, dejar respuestas, resúmenes y borradores, y contar cómo terminó cada correo aprobado.
- **Camino feliz:** En la copia, con la cuenta de agente: GET /mini-fer/agente/pendiente y, con un mensaje de prueba, POST .../items con una respuesta.
- **Casos borde:**
  - Un borrador para una cuenta de prueba (sin correo): 409.
  - El mismo correo resumido dos veces: queda uno.
  - Resultado de un borrador que ella no aprobó: 409.
- **Cómo intentar romperla:**
  - Con una cuenta admin o superadmin (403); para alguien sin Mini Fer (404); una dirección mal escrita (422).
- **Datos:** crea Ítems de la bandeja, memoria y auditoría (sin el texto de los correos). · se limpia: Lo viejo se va solo (resúmenes a la semana, la conversación al mes).
