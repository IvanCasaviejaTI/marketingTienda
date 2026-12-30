/**
 * La conversación con Don Tino, sin React: qué se le manda al servidor y
 * dónde se ve la burbuja. La usan el chat de Inicio y la burbuja de abajo a la
 * derecha (25/11/2026, Ivan: "siempre tenemos que tener a Don Tino presente
 * en las pestañas como una burbuja abajo a la derecha").
 *
 * Va sin imports de React ni de la API, así se prueba sola (test:chat).
 */

export type MensajeDonTino = { role: 'bot' | 'user'; text: string; ts: number; usage?: { total_tokens: number } }

/**
 * El historial que viaja con una pregunta: lo último de la conversación, sin
 * el saludo (el primer mensaje, que lo pone la pantalla y no el modelo) y sin
 * la pregunta nueva, que va aparte. Hasta 10 mensajes. Es lo mismo que hacía
 * Inicio antes de que el chat se compartiera con la burbuja.
 */
export function historialParaEnviar(mensajes: MensajeDonTino[]): { role: 'assistant' | 'user'; content: string }[] {
  return mensajes
    .filter((m, i) => !(i === 0 && m.role === 'bot'))
    .slice(-11, -1)
    .map(m => ({ role: m.role === 'bot' ? 'assistant' : 'user', content: m.text }))
}

/** De la persona, lo que decide si tiene burbuja. */
type QuienMira = { is_superuser?: boolean; permissions?: string[] | null; es_externo?: boolean; mini_fer?: boolean }

/**
 * Si va la burbuja: a quien tiene Don Tino (el permiso `ai.don_tino`, o
 * superadmin), en las pantallas del día a día (el calendario, Mis tareas, el
 * tablero, la guía, el perfil, la administración), nunca en una herramienta
 * (HERRAMIENTAS) ni en Inicio, donde el chat ya está grande en el medio. Las
 * cuentas de la agencia no tienen el permiso. Quien tiene Mini Fer (30/12/2026)
 * la tiene en el mismo lugar, aunque no tenga a Don Tino: la suya lleva a /mini-fer.
 */
export function muestraBurbuja(pathname: string, user: QuienMira | null | undefined): boolean {
  if (!user || user.es_externo) return false
  if (!user.is_superuser && !user.mini_fer && !(user.permissions ?? []).includes('ai.don_tino')) return false
  if (tieneAyudante(pathname)) return false
  if (esHerramienta(pathname)) return false
  return pathname !== '/home'
}

/**
 * Las herramientas (las del menú «Herramientas», salvo la guía): ahí no va Don
 * Tino (Ivan, 15/12/2026: «sigo viendo a Don Tino en las herramientas… ahí no
 * debería estar, él es guía de la plataforma nomás»). Las que tienen a alguien
 * del Escuadrón, lo tienen a él (PANTALLAS_CON_AYUDANTE); la oficina y La
 * Triada tienen su propio chat. Una prueba controla que estén todas las del
 * menú (components/layout/Sidebar.tsx).
 */
export const HERRAMIENTAS = [
  '/materiales', '/redes-sociales', '/dashboard', '/canales', '/campaigns', '/analytics', '/settings',
  '/clientes-vip', '/redexpres', '/facturacion', '/mi-competencia', '/precios', '/packaging', '/escuadron',
]

export function esHerramienta(pathname: string): boolean {
  return HERRAMIENTAS.some(p => pathname === p || pathname.startsWith(p + '/'))
}

/**
 * Las pantallas que tienen su propio ayudante del Escuadrón (Lucía en
 * Cenefas, el Convertidor y el Diccionario; Valentina en Precios, Finanzas,
 * Cuentas de Finanzas y Clientes VIP; Ramiro en la Validación de RRSS; desde
 * el 15/12/2026 también Valentina en Listas de monitoreo, en Productos Tienda
 * Inglesa y en Mi competencia, las campañas que sigue ella; desde el
 * 16/12/2026, Lucía en las del motor v2 de cenefas: el editor, generar, el
 * informe, las corridas y lo que aprendió): el botón flotante es el suyo
 * (Ivan, 25/11/2026: una sola burbuja por pantalla). Va la ruta exacta: una
 * subpantalla con ayudante se suma aparte (el Diccionario y Cuentas,
 * 15/12/2026: «el asistente de cada uno debe ser el que tiene la tarea»).
 * Quién atiende cada una lo dice también la oficina
 * (backend/app/services/ayudantes.py, con las mismas rutas).
 */
export const PANTALLAS_CON_AYUDANTE = [
  '/materiales/cenefas', '/materiales/convertidor', '/materiales/diccionario', '/precios', '/facturacion',
  '/facturacion/cuentas', '/clientes-vip', '/redes-sociales/validacion',
  '/precios/listas', '/precios/tienda-inglesa', '/mi-competencia',
  '/materiales/cenefas/v2', '/materiales/cenefas/v2/generar', '/materiales/cenefas/v2/informe',
  '/materiales/cenefas/v2/jobs', '/materiales/cenefas/v2/conocimiento',
]

/**
 * Las pantallas cuyo ayudante va también en sus sub-rutas, porque lo pone el
 * marco de su layout: Clientes VIP, desde las herramientas (22/12/2026), con
 * Valentina en /clientes-vip/analisis, /que-hacer, /acciones… La lista de
 * arriba queda con la ruta de la pantalla (es la misma que la de la oficina,
 * backend/app/services/ayudantes.py).
 */
export const CON_AYUDANTE_EN_SUS_HERRAMIENTAS = ['/clientes-vip']

/** Si la pantalla tiene su propio ayudante del Escuadrón (la ruta exacta, o una sub-ruta de las de arriba). Pura. */
export function tieneAyudante(pathname: string): boolean {
  return PANTALLAS_CON_AYUDANTE.includes(pathname) || CON_AYUDANTE_EN_SUS_HERRAMIENTAS.some(p => pathname.startsWith(p + '/'))
}

/**
 * Lo que acepta la ruta de un ayudante con cada pregunta (Ramiro, Valentina en
 * Clientes VIP, en las Listas, en Productos Tienda Inglesa y en Mi
 * competencia): hasta 20 turnos de hasta 4.000 caracteres. Con más, el
 * servidor contesta 422 y el chat decía «No pude contestar» desde la pregunta
 * 12 (11 preguntas y 11 respuestas son 22 turnos).
 */
export const MAX_TURNOS_DEL_AYUDANTE = 20
export const MAX_LARGO_DEL_TURNO = 4000

/**
 * El historial que viaja con la pregunta a un ayudante: lo último de la
 * conversación (MAX_TURNOS_DEL_AYUDANTE), arrancando por una pregunta de la
 * persona, sin turnos vacíos y cada uno recortado a MAX_LARGO_DEL_TURNO. Pura.
 */
export function historialDelAyudante(
  mensajes: { role: 'bot' | 'user'; text: string }[],
): { role: 'assistant' | 'user'; content: string }[] {
  const turnos = mensajes
    .filter(m => m.text.trim())
    .map(m => ({ role: m.role === 'bot' ? 'assistant' as const : 'user' as const, content: m.text.slice(0, MAX_LARGO_DEL_TURNO) }))
    .slice(-MAX_TURNOS_DEL_AYUDANTE)
  return turnos[0]?.role === 'assistant' ? turnos.slice(1) : turnos
}

/**
 * Dónde van los botones flotantes, abajo a la derecha. En el teléfono, arriba
 * de la barra de abajo (56 px más el borde) y del cartel amarillo del entorno
 * de pruebas (que va a 4rem del borde): así no tapan «Más» ni el cartel. Don
 * Tino va abajo; el ayudante de una pantalla (Lucía en Materiales, Valentina
 * en Precios y en Finanzas) va arriba de él.
 *
 * El Equipo nocturno (25/11/2026) encontró que en el celular esos ayudantes,
 * a 1,25rem del borde, tapaban «Más»: tocabas «Más» y se abría el chat.
 */
export const LUGAR_DE_DON_TINO = 'bottom-[calc(5.75rem+env(safe-area-inset-bottom))] right-4 md:bottom-5 md:right-5'
// El ayudante de una pantalla va en el mismo lugar que Don Tino: nunca están
// los dos a la vez (PANTALLAS_CON_AYUDANTE).
export const LUGAR_DEL_AYUDANTE = LUGAR_DE_DON_TINO

/**
 * Las capas: el botón flotante del ayudante va arriba de la página, y una
 * ventana (un diálogo con su fondo oscuro) va arriba del ayudante. La prueba
 * de Clientes VIP (22/12/2026) encontró a Valentina, a 390 px, tapando el
 * final de «Al registrar, la lista queda guardada…» en la ventana de
 * registrar una acción y el texto del final de la ficha de un cliente.
 */
export const CAPA_DEL_AYUDANTE = 'z-[60]'
export const CAPA_DE_UNA_VENTANA = 'z-[70]'

/**
 * Lo que deja libre abajo la pantalla (el <main> del layout del dashboard)
 * cuando hay un botón flotante: así lo último de la página se puede correr
 * hasta arriba de él.
 *
 * El Equipo nocturno (26/11/2026, H-025) encontró la burbuja encima de
 * «Confirmar pedido» del local, de «Validar placas» y del «Enviar» de La
 * Triada, en la notebook y en el celular: la pantalla dejaba abajo el lugar
 * de la barra del teléfono (en la notebook, casi nada) y la burbuja flota más
 * arriba. Los números salen de LUGAR_DE_DON_TINO y del botón más alto (los
 * ayudantes miden 4rem; Don Tino, 3,5rem), con un poco de aire:
 *   - teléfono: 5,75rem + 4rem → 10,5rem;
 *   - notebook: 1,25rem + 4rem → 6rem.
 */
export const LUGAR_PARA_LA_BURBUJA = 'pb-[calc(10.5rem+env(safe-area-inset-bottom))] md:pb-24'
/** Sin botón flotante, lo de siempre: en el teléfono, el lugar de la barra de abajo. */
export const LUGAR_SIN_BURBUJA = 'pb-24 md:pb-5 lg:pb-6'

/** Cuál de los dos lleva esa pantalla: hay botón flotante si va la burbuja de
 *  Don Tino o si la pantalla tiene su propio ayudante. */
export function lugarDeAbajo(pathname: string, user: QuienMira | null | undefined): string {
  if (!user || user.es_externo) return LUGAR_SIN_BURBUJA
  const hayBotonFlotante = muestraBurbuja(pathname, user) || tieneAyudante(pathname)
  return hayBotonFlotante ? LUGAR_PARA_LA_BURBUJA : LUGAR_SIN_BURBUJA
}
