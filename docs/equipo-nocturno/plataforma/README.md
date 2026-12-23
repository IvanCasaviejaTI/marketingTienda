# El mapa de Core Tienda

Qué hay en cada pantalla, quién la ve, qué se puede hacer, qué datos hacen
falta para probarla y qué parece flojo. Se armó leyendo el código de `main`
el 24/11/2026: lo marcado como **sospecha** hay que confirmarlo usando la
pantalla (el recorrido de la noche). Si una pantalla cambia, se actualiza su
parte acá en el mismo PR.

Lo que hay que **probar** de cada pantalla y función (el camino feliz, los casos borde, cómo romperla, qué crea y
dónde se puede probar) está en el mapa de pruebas, [MAPA_DE_PRUEBAS.md](../MAPA_DE_PRUEBAS.md), que se genera de
`backend/app/data/mapa_de_pruebas.json`; qué anda y qué no hoy, en la oficina (`/escuadron#salud`).

| Zona | Archivo | Qué cubre |
|---|---|---|
| El hilo de trabajo | [calendario-tareas-entregas.md](calendario-tareas-entregas.md) | Mundos, calendario (mes, lista, equipo), ficha de la acción, tareas = pedidos, plantillas, copiar, Mi agenda, Mis tareas, tablero de entregas y su ficha, campanita, cómo lo ve la agencia. 11 recorridos, con el ciclo completo con la agencia. |
| Materiales y locales | [materiales-precios-locales.md](materiales-precios-locales.md) | Cenefas (lote, plantillas, generar, historial, informe, conocimiento), Convertidor, Diccionario, Lucía en Cenefas (antes Tinín), precios y listas, Redexpres (Mi pedido y Planilla), colocación y fotos, validación de redes, cómo lo ve un local, qué cambia por mundo y qué archivos de ejemplo hay. 10 recorridos. |
| Entrada, estructura y diseño | [entrada-admin-diseno.md](entrada-admin-diseno.md) | Login y contraseñas, Don Tino, la oficina del Escuadrón, perfil, conexiones, ayuda, administración, medios y finanzas, el menú y las barras, los permisos (52 al 21/12/2026; la tabla está atrasada) y los roles, qué ve cada tipo de cuenta, y **el sistema visual** (colores, modo oscuro, letra, componentes, estados, inconsistencias). |

## Las pantallas de un vistazo

| Pantalla | Ruta | Quién | Zona |
|---|---|---|---|
| Iniciar sesión, olvidé mi contraseña, nueva contraseña | `/login`, `/forgot-password`, `/reset-password` | Todos | Entrada |
| Descargar los precios de la semana (pricing) | `/descargas/precios?m=…` | Quien tenga el link del mail de los lunes, sin sesión | Entrada |
| Elegir mundo | `/mundos` | Quien entra a más de un mundo | Hilo |
| Don Tino (inicio de muchos) | `/home` | Con `ai.don_tino` (también los locales) | Entrada |
| La oficina del Escuadrón | `/escuadron` | Con `escuadron.oficina` | Entrada |
| Calendario (mes, lista, equipo) y ficha de la acción | `/calendario` | Equipo; agencia solo si su alcance lo deja | Hilo |
| Mis tareas | `/mis-tareas` | Equipo | Hilo |
| Tablero de entregas / Mi tablero | `/entregas` | Equipo y agencias | Hilo |
| Cenefas, plantillas, generar, historial, informe, conocimiento | `/materiales/cenefas…` | Equipo (algunas solo superadmin) | Materiales |
| Convertidor, Diccionario | `/materiales/convertidor`, `/materiales/diccionario` | Equipo | Materiales |
| Precios, listas y productos de Tienda Inglesa | `/precios`, `/precios/listas`, `/precios/tienda-inglesa` | Equipo | Materiales |
| Mi competencia (la página de cada comercial) | `/mi-competencia` | Con `mi_competencia.view` (la trae la cuenta de comercial; el rol Admin también). Solo Tienda Inglesa | Materiales |
| Mi pedido (local) / Planilla (gestión) | `/redexpres/mi-pedido`, `/redexpres/planilla` | Locales / equipo de Redexpres | Materiales |
| Colocación, Fotos para subir | `/colocacion`, `/fotos` | Equipo / locales | Materiales |
| Validación de redes | `/redes-sociales/validacion` | Equipo | Materiales |
| Administración | `/admin` | Admin y superadmin | Entrada |
| Perfil, conexiones, ayuda | `/perfil`, `/settings`, `/ayuda` | Todos | Entrada |
| Medios y finanzas | `/dashboard`, `/analytics`, `/campaigns`, `/canales`, `/facturacion…` | Equipo con esos permisos | Entrada |
| Clientes VIP | `/clientes-vip` y sus herramientas: `/analisis`, `/que-hacer`, `/acciones`, `/perfil`, `/clientes`, `/seleccion`, `/loyalty`, `/datos` | Solo con `clientes_vip.view` (ningún rol lo trae; también en las sub-rutas); cargar, con `clientes_vip.cargar`. Solo Tienda Inglesa. Desde el 22/12/2026 no es una página larga: una entrada (el Resumen y las herramientas con su estado) y ocho herramientas, cada una en su sub-ruta, con el mes y el filtro general en la URL (uno solo para todas; «atrás» funciona y el link se comparte). Comparar dos grupos, cargar el archivo, bajar el Excel, registrar una acción y la ficha de un cliente van en ventanas (`components/ui/Ventana.tsx`); Comparar queda en el link (`comparar=1`) y las demás ventanas, en el historial: «atrás» (el gesto de Android) las cierra. La barra de las herramientas queda fija arriba; en el celular es una fila (la herramienta, que abre el menú con todas, «Filtrar» y «Comparar»). Los links viejos con ancla (`#acciones`, `#detalle-clientes`…) llevan a su herramienta. La etapa 6 (tarjetas #14, #15 y #16) suma Selección (quiénes serían VIP hoy con la regla de Fidelidad y la caída partida, `GET /clientes-vip/tienda/seleccion`) y Loyalty (puntos y canjes, si los que canjean se quedan y Salesforce de solo lectura, `GET /clientes-vip/loyalty/resumen` y `/salesforce/estado`); el peso en la tienda va en el Resumen y en Análisis, sexo y edad en el Perfil y en el filtro, «Cómo se compone» en Qué hacer y las cargas nuevas en la ventana «Cargar archivo» y en Datos › Otros datos. Lo que espera un dato dice «Acá va» con qué falta y quién lo pasa. El layout guarda lo pedido: ir y volver no pide de nuevo (`lib/clientes-vip/herramientas.ts`, `components/clientes-vip/ProveedorVip.tsx`). Desde el 21/12/2026 (etapa 1 del rediseño, PR #227; la etapa 2, con productos, subcategorías y eventos del Calendario, está en diseño) es el informe del mes para la gerencia: Resumen, ¿Cómo nos fue?, ¿Qué lo explica?, ¿Qué podemos hacer? y el Detalle cerrado (`GET /clientes-vip/gestion?mes=`, que ya armado queda guardado en `vip_gestion_guardada` hasta que cambian los datos; la lista de cada grupo para accionar, en CSV con grupo de control, `GET /clientes-vip/gestion/grupo?clave=`, queda anotada; `services/clientes_vip_gestion.py`). Lo que la base no tiene va en recuadros «Acá va». «Eventos comerciales» sale del Calendario (las acciones comerciales de Tienda Inglesa del mes y del mismo mes del año anterior, con el descuento del nombre) y se mide con la venta por día que la carga guarda desde la 0121 (`vip_dia`, `vip_dia_categoria`; `services/clientes_vip_eventos.py`); un cambio en el Calendario de los meses cargados vuelve a armar el informe guardado. Abajo a la derecha, Valentina (no Don Tino): contesta sobre su informe y deja a la vista en la lista lo que le piden (`POST /clientes-vip/valentina/hablar`, 80 por persona por día; `services/valentina_vip.py`). Confidencial: no se recorre | — |
| Packaging: Pedido y Tablero | `/packaging/pedido`, `/packaging/tablero` | Equipo con sus permisos de Packaging | Materiales |

Clientes VIP (25/11/2026) son datos confidenciales de clientes: en el entorno
de pruebas está vacía y así tiene que quedar. Nunca cargues datos de verdad
ni saques capturas con datos de producción. Para probar la carga, armá un CSV
chico inventado con las columnas de `frontend/lib/clientes-vip/resumen.ts`.

Los proyectos de la oficina (22/12/2026): el botón «Proyectos» de `/escuadron`
abre el cronograma (`GET /escuadron/proyectos`, `services/escuadron_proyectos.py`,
tablas de la 0126): cada proyecto con sus etapas en una línea de tiempo (lo
estimado contra lo real, la marca de hoy y lo atrasado), el porcentaje
ponderado por etapas, lo que espera a Ivan y, al tocar una etapa, sus tarjetas,
sus PR y su historial. En el celular es una lista. Lo ve quien entra a la
oficina y es del equipo de Tienda (no las agencias ni los locales); lo editan
Ivan, los admins y la cuenta de agente (`pedidos.py etapa`, `enganchar`,
`cargar-proyectos`). Una etapa enganchada con una tarjeta de la pizarra se
mueve sola cuando la tarjeta cambia de estado (y al arrancar el servidor se pone
al día con sus tarjetas). En producción, la migración 0128 cargó los proyectos
del 22/12; en el entorno de pruebas arranca vacío (la 0128 no carga nada si la
pizarra no es la de producción): para recorrerlo, cargá un proyecto inventado
con `cargar-proyectos`.

## Lo que hay que saber antes de recorrer (resumen de los tres mapas)

- **Cuentas:** «Equipo nocturno» es superadmin y entra a los 5 mundos (elige
  al entrar). «Agencia de prueba» es externa y cae en su tablero. «Local de
  prueba» es una sucursal de Redexpres y cae en Don Tino.
- **No hay una cuenta interna común:** para ver la plataforma como alguien
  del equipo sin superadmin (o para probar aprobaciones entre dos), creala
  desde `/admin` (Nuevo usuario → Del equipo → rol «Usuario»).
- **«Agencia de prueba» está en «¿Quién la hace?»** desde el 26/11/2026
  (antes solo Publicis, Another Monday y «Diseñadores»): se le pide directo,
  y en Tableros tiene su pestaña.
- **No bloquees ni desactives la cuenta Equipo nocturno** (te deja afuera
  hasta reiniciar el servidor). Para probar bloqueos, una cuenta descartable.
- **La IA está simulada.** Don Tino, el Escuadrón (en la oficina) y la revisión de piezas contestan
  con reglas. Lucía en Cenefas, Valentina en Precios y Ramiro en Redes Sociales (antes Tinín, Doña Tina y CatTi) fallan (usan la API real con una clave
  falsa): eso no es un hallazgo del entorno, salvo cómo se muestra el error.
- **Archivos de ejemplo** para cenefas y Redexpres: ver «Archivos de ejemplo
  que hay en el repo» en el mapa de materiales.
- **Pantallas que no redirigen:** muchas se quedan en la ruta y muestran «No
  tenés acceso» o «Los precios no son de Redexpres». El barrido lo detecta.
