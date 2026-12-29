// ---------------------------------------------------------------------------
// El tablero de tarjetas estilo Trello (16/11/2026).
//
// Ivan: "La agencia tiene que tener otro tipo de entrada… una vista estilo
// Trello, que es a lo que están acostumbrados: Ingresado, En proceso,
// Esperando feedback, Finalizado, Archivado. Podemos ir arrastrando las
// tarjetas de un lado a otro."
//
// Las reglas (qué columna, quién mueve qué) las decide el servidor:
// backend/app/services/entregas.py (columna_de, movimiento). Cada tarjeta trae
// `puedo.mover`: a qué columnas la puede llevar quien mira. Acá están los
// nombres, los colores, cómo se dice la fecha y el orden de cada columna.
//
// Este archivo es puro (sin React ni '@/') a propósito: lo prueban las
// pruebas, que se compilan con tsc a secas.
// ---------------------------------------------------------------------------

import type { Columna, MomentoEntrega, QuienLaHace, Tarjeta, TipoPieza } from './entregas'
import { claveDeEmpresa, mismaEmpresa } from './tipos'
import { cuandoVence, fechaCorta, type CuandoVence } from './fechas'

export type DefColumna = {
  clave: Columna
  titulo: string
  bajada: string
  /** El punto del título y el borde de arriba de la columna. */
  punto: string
  /** El fondo suave de la columna, en claro y en oscuro. */
  fondo: string
  /** El borde de arriba de la columna, del color de su estado: con el fondo
   *  casi blanco y el borde gris, en claro no se veía dónde empezaba y
   *  terminaba cada columna (Ivan, 19/11/2026: "tener bien delimitadas todas
   *  las cosas, que generen su contraste con borde, sombras, etc."). */
  arriba: string
  /** Cuando se arrastra encima y se puede soltar. */
  destino: string
}

// El anillo de "soltá acá" va un tono más oscuro en claro (-500/-600): en
// -400 sobre el fondo casi blanco daba 1,6 a 2:1 y con luz de oficina no se
// veía dónde iba a caer la tarjeta (revisión del 16/11). En oscuro, -400.
export const COLUMNAS_DEL_TABLERO: DefColumna[] = [
  {
    clave: 'ingresado', titulo: 'Ingresado', bajada: 'Nueva: todavía no se arrancó',
    punto: 'bg-slate-500', fondo: 'bg-slate-100 dark:bg-slate-900/70', destino: 'ring-slate-500 dark:ring-slate-400',
    arriba: 'border-t-slate-500 dark:border-t-slate-400',
  },
  {
    clave: 'en-proceso', titulo: 'En proceso', bajada: 'La están trabajando',
    punto: 'bg-sky-500', fondo: 'bg-sky-50 dark:bg-sky-950/40', destino: 'ring-sky-600 dark:ring-sky-400',
    arriba: 'border-t-sky-500 dark:border-t-sky-400',
  },
  {
    clave: 'esperando', titulo: 'Esperando feedback', bajada: 'Entregada: le toca al equipo',
    punto: 'bg-amber-500', fondo: 'bg-amber-50 dark:bg-amber-950/30', destino: 'ring-amber-600 dark:ring-amber-400',
    arriba: 'border-t-amber-500 dark:border-t-amber-400',
  },
  {
    clave: 'finalizado', titulo: 'Finalizado', bajada: 'Aprobada',
    punto: 'bg-emerald-500', fondo: 'bg-emerald-50 dark:bg-emerald-950/30', destino: 'ring-emerald-600 dark:ring-emerald-400',
    arriba: 'border-t-emerald-500 dark:border-t-emerald-400',
  },
  {
    // "Pasa sola a los 10 días" no decía qué ni desde dónde.
    clave: 'archivado', titulo: 'Archivado', bajada: 'Las finalizadas llegan solas a los 10 días',
    punto: 'bg-slate-400', fondo: 'bg-slate-100/70 dark:bg-slate-900/50', destino: 'ring-slate-500 dark:ring-slate-400',
    arriba: 'border-t-slate-400 dark:border-t-slate-500',
  },
]

export function defColumna(c: Columna): DefColumna {
  return COLUMNAS_DEL_TABLERO.find(x => x.clave === c) ?? COLUMNAS_DEL_TABLERO[0]
}

/** Lo que pasa al soltar una tarjeta en otra columna, dicho para el botón de
 *  "Mover a…" (y para el aviso de por qué no se puede). */
export function queHaceMover(
  desde: Columna, a: Columna, puedo?: { entregar?: boolean; decidir?: boolean } | null,
): string {
  // El equipo la mueve a cualquier columna (18/11/2026, "libre, como Trello").
  // Entregar o decidir, solo a quien le toca; para el resto es moverla a mano.
  const entrega = !puedo || !!puedo.entregar
  const decide = !puedo || !!puedo.decidir
  // «Mandar a aprobar», como el botón de la tarjeta (26/11/2026: sin «Entregar»).
  if (a === 'esperando') return entrega ? 'Mandar a aprobar' : 'Moverla a mano, sin mandar nada'
  if (desde === 'esperando' && a === 'en-proceso') return decide ? 'Pedir cambios' : 'Volverla a mano, sin decidir'
  if (desde === 'esperando' && a === 'finalizado') return decide ? 'Aprobar' : 'Darla por terminada'
  if (desde === 'ingresado' && a === 'en-proceso') return 'Arrancar'
  if (desde === 'en-proceso' && a === 'ingresado') return 'Volver a Ingresado'
  if (a === 'archivado') return 'Archivar'
  if (desde === 'archivado') return 'Sacar del archivo'
  if (a === 'finalizado') return 'Darla por terminada'
  return defColumna(a).titulo
}

/**
 * De qué lado del botón «Mover» se abre su menú (H-092, 26/11/2026: en
 * «Ingresado», la primera columna, el menú salía hacia la izquierda y el
 * tablero lo cortaba: «rrancar», «Moverla a mano»). Va pegado al borde
 * derecho del botón, como siempre, salvo que así se salga del tablero por
 * la izquierda: entonces, pegado al borde izquierdo. Si no entra de ningún
 * lado, del lado donde se corta menos. Todo en píxeles de la pantalla
 * (getBoundingClientRect). Pura.
 */
export function ladoDelMenu(
  boton: { left: number; right: number }, anchoDelMenu: number, limite: { left: number; right: number },
): 'derecha' | 'izquierda' {
  const sobraALaIzquierda = boton.right - anchoDelMenu - limite.left
  if (sobraALaIzquierda >= 0) return 'derecha'
  const sobraALaDerecha = limite.right - (boton.left + anchoDelMenu)
  return sobraALaDerecha >= sobraALaIzquierda ? 'izquierda' : 'derecha'
}

/**
 * Lo que aclara una tarjeta que alguien del equipo movió a mano a una
 * columna que no es la de su momento (H-093, 26/11/2026: arriba «Esperando
 * feedback» y abajo «Le toca a Agencia de prueba: mandar a aprobar»; no se
 * sabía a quién le tocaba). Mover a mano no entrega ni decide nada (ver
 * _mover_a_mano en el servidor): a quién le toca lo sigue diciendo el
 * próximo paso, y esto explica por qué la columna dice otra cosa. Null si
 * la columna es la de su momento. Pura.
 */
export function avisoDeColumnaAMano(columna: Columna | null | undefined, momento: MomentoEntrega): string | null {
  if (columna === 'esperando' && momento !== 'revision') {
    return momento === 'cambios'
      ? 'La movieron a mano: todavía no volvieron a mandar los cambios'
      : 'La movieron a mano: todavía no mandaron nada para revisar'
  }
  if ((columna === 'ingresado' || columna === 'en-proceso') && momento === 'revision') {
    return 'La movieron a mano: hay un envío esperando revisión'
  }
  return null
}

/**
 * "Para el 25/11 · 3 días antes del Ciberlunes" (o "· el día que arranca el
 * Ciberlunes"). Vencida si la fecha ya pasó y la tarjeta todavía no se
 * finalizó: se pinta en rojo. Sin fecha, null.
 *
 * `cuando` (resto de H-132, 07/12/2026): si vence hoy o mañana, el texto lo
 * dice («Vence hoy», «Vence mañana») y la tarjeta lo pinta en ámbar, como Mis
 * tareas. Null en una terminada (ya no apura).
 */
export function textoDeFecha(
  t: Pick<Tarjeta, 'vence' | 'ancla' | 'anclaDias' | 'columna'> & { accion: { nombre: string } },
  hoy: string,
): { texto: string; vencida: boolean; cuando: CuandoVence | null } | null {
  if (!t.vence) return null
  const terminada = t.columna === 'finalizado' || t.columna === 'archivado'
  const vencida = !terminada && t.vence < hoy
  const cuando = terminada ? null : cuandoVence(t.vence, hoy)
  // Con el año si no es este (una copiada al año que viene, H-150).
  let texto = cuando === 'hoy' ? 'Vence hoy'
    : cuando === 'manana' ? 'Vence mañana'
      : `Para el ${fechaCorta(t.vence, hoy)}`
  if (t.ancla && t.anclaDias != null) {
    const n = Math.abs(t.anclaDias)
    const momento = t.ancla === 'inicio' ? 'arranca' : 'termina'
    const relativo = t.anclaDias === 0
      ? `el día que ${momento}`
      : `${n} ${n === 1 ? 'día' : 'días'} ${t.anclaDias < 0 ? 'antes' : 'después'} ${t.ancla === 'inicio' ? 'del inicio de' : 'del fin de'}`
    texto += ` · ${relativo} ${t.accion.nombre}`
  }
  return { texto, vencida, cuando }
}

/** "Agencia Pampa", "Estudio X (lo carga Lucía)", "Ana (Tienda)". */
export function quienLaHaceTexto(h: QuienLaHace | null | undefined): string | null {
  if (!h || !h.nombre) return null
  if (h.tipo === 'fuera') return h.carga ? `${h.nombre} · lo carga ${h.carga}` : h.nombre
  if (h.tipo === 'tienda') return `${h.nombre} (Tienda)`
  return h.nombre
}

/** La clave y el nombre de "quién la hace" para el filtro del equipo. Todo
 *  lo de Tienda va junto ("Diseño de Tienda"); cada agencia, aparte, sin
 *  mirar tildes ni mayúsculas (19/11/2026: «Disenadores» es Diseñadores). */
export function grupoDeQuien(h: QuienLaHace | null | undefined): { clave: string; nombre: string } {
  if (!h || h.tipo === 'tienda' || !h.nombre) return { clave: 'tienda', nombre: 'Diseño de Tienda' }
  const nombre = h.tipo === 'fuera' ? `${h.nombre} (de afuera)` : h.nombre
  return { clave: `${h.tipo}:${claveDeEmpresa(h.nombre)}`, nombre }
}

/** Las opciones del filtro "¿Quién la hace?", con cuántas tarjetas tiene cada una. */
export function opcionesDeQuien(tarjetas: Pick<Tarjeta, 'hace'>[]): { clave: string; nombre: string; cuantas: number }[] {
  const por = new Map<string, { clave: string; nombre: string; cuantas: number }>()
  for (const t of tarjetas) {
    const g = grupoDeQuien(t.hace)
    const actual = por.get(g.clave)
    if (actual) actual.cuantas++
    else por.set(g.clave, { ...g, cuantas: 1 })
  }
  return [...por.values()].sort((a, b) => b.cuantas - a.cuantas || a.nombre.localeCompare(b.nombre, 'es'))
}

/** La pestaña de las tarjetas que no hace una agencia de la plataforma: las
 *  de Tienda y las de una agencia de afuera (que no entra a la plataforma). */
export const OTRAS = '__otras__'

// ---------------------------------------------------------------------------
// El color de cada tablero (Ivan, 06/12/2026: «dale un fondo distinto a cada
// tablero»). Como en Trello: el tablero entero lleva su color de fondo y las
// columnas, claras, van apoyadas encima; la pestaña elegida lleva el mismo
// color. Así se ve de un vistazo en qué tablero se está, sin leer.
// ---------------------------------------------------------------------------

export type TemaDeTablero = {
  /** El fondo del tablero, detrás de las columnas. */
  fondo: string
  /** La pestaña elegida (el texto blanco llega a 4,5:1 sobre el color). */
  activa: string
  /** El puntito de la pestaña cuando no está elegida. */
  punto: string
}

// Las clases van escritas enteras (Tailwind solo arma las que lee así).
const TEMAS: TemaDeTablero[] = [
  { fondo: 'bg-indigo-100 dark:bg-indigo-950/60', activa: 'border-indigo-600 bg-indigo-600 text-white', punto: 'bg-indigo-500' },
  { fondo: 'bg-rose-100 dark:bg-rose-950/50', activa: 'border-rose-600 bg-rose-600 text-white', punto: 'bg-rose-500' },
  { fondo: 'bg-teal-100 dark:bg-teal-950/50', activa: 'border-teal-700 bg-teal-700 text-white', punto: 'bg-teal-500' },
  { fondo: 'bg-violet-100 dark:bg-violet-950/50', activa: 'border-violet-600 bg-violet-600 text-white', punto: 'bg-violet-500' },
  { fondo: 'bg-orange-100 dark:bg-orange-950/50', activa: 'border-orange-700 bg-orange-700 text-white', punto: 'bg-orange-500' },
  { fondo: 'bg-sky-100 dark:bg-sky-950/50', activa: 'border-sky-700 bg-sky-700 text-white', punto: 'bg-sky-500' },
  { fondo: 'bg-fuchsia-100 dark:bg-fuchsia-950/50', activa: 'border-fuchsia-700 bg-fuchsia-700 text-white', punto: 'bg-fuchsia-500' },
  { fondo: 'bg-lime-100 dark:bg-lime-950/50', activa: 'border-lime-800 bg-lime-800 text-white', punto: 'bg-lime-600' },
]

/** Las tres agencias de siempre tienen su color fijo; las demás, uno de la lista según su nombre. */
const FIJOS: Record<string, number> = { publicis: 0, 'another monday': 1, 'disenadores': 2 }

const TEMA_OTRAS: TemaDeTablero = {
  fondo: 'bg-slate-200/80 dark:bg-slate-800/60',
  activa: 'border-slate-700 bg-slate-700 text-white',
  punto: 'bg-slate-500',
}

/** El color del tablero de una agencia (o de «Otras»). Siempre el mismo para el mismo nombre. */
export function temaDelTablero(nombre: string | null | undefined): TemaDeTablero {
  if (!nombre || nombre === OTRAS) return TEMA_OTRAS
  const clave = claveDeEmpresa(nombre)
  if (clave in FIJOS) return TEMAS[FIJOS[clave]]
  let suma = 0
  for (const letra of clave) suma = (suma * 31 + letra.charCodeAt(0)) >>> 0
  // Las de más allá de las tres fijas no repiten el color de esas tres.
  return TEMAS[3 + (suma % (TEMAS.length - 3))]
}

/**
 * A cuál de los tableros (los nombres de las agencias) va una tarjeta, o null
 * si a ninguno. Una tarjeta "es" de un tablero cuando la hace esa agencia,
 * escrita como sea: sin mirar mayúsculas, espacios ni tildes (19/11/2026: una
 * guardada para «Disenadores» va a la pestaña de Diseñadores, no a «Otras»).
 */
export function tableroDeTarjeta(t: Pick<Tarjeta, 'hace'>, tableros: string[]): string | null {
  if (!t.hace || t.hace.tipo !== 'agencia' || !t.hace.nombre) return null
  const nombre = t.hace.nombre
  return tableros.find(x => mismaEmpresa(x, nombre)) ?? null
}

/**
 * Las pestañas del tablero para el equipo, una por agencia (26/11/2026, H-090
 * del cuaderno: las tarjetas de «Agencia de prueba» caían en «Otras»):
 * primero las de `tableros`, la lista del servidor (los tres de siempre y las
 * demás agencias con cuentas), aunque no tengan tarjetas; después cualquier
 * otra agencia que tenga tarjetas (una que se quedó sin cuentas, por
 * ejemplo), con su nombre; y "Otras" solo si hay alguna de Tienda o de una
 * agencia de afuera.
 */
export function pestanasDeTableros(
  tarjetas: Pick<Tarjeta, 'hace'>[], tableros: string[],
): { clave: string; nombre: string; cuantas: number }[] {
  const nombres = [...tableros]
  const cuenta = new Map<string, number>()
  for (const t of tarjetas) {
    let clave = tableroDeTarjeta(t, nombres)
    if (clave == null && t.hace?.tipo === 'agencia' && claveDeEmpresa(t.hace.nombre)) {
      clave = (t.hace.nombre ?? '').split(/\s+/).filter(Boolean).join(' ')
      nombres.push(clave)
    }
    cuenta.set(clave ?? OTRAS, (cuenta.get(clave ?? OTRAS) ?? 0) + 1)
  }
  const sinLista = nombres.slice(tableros.length).sort((a, b) => a.localeCompare(b, 'es'))
  const out = [...tableros, ...sinLista].map(n => ({ clave: n, nombre: n, cuantas: cuenta.get(n) ?? 0 }))
  if (cuenta.get(OTRAS)) out.push({ clave: OTRAS, nombre: 'Otras', cuantas: cuenta.get(OTRAS)! })
  return out
}

/** Si una tarjeta va en la pestaña `clave`, una de las de `pestanas`
 *  (pestanasDeTableros). */
export function enLaPestana(t: Pick<Tarjeta, 'hace'>, clave: string, pestanas: { clave: string }[]): boolean {
  const agencias = pestanas.map(p => p.clave).filter(c => c !== OTRAS)
  return (tableroDeTarjeta(t, agencias) ?? OTRAS) === clave
}

/**
 * «¿Quién la hace?» de una tarjeta ya creada, como valor del selector
 * (26/11/2026, H-018: la de una «Nueva tarjeta» no se podía pasar a otra
 * agencia): "agencia:<nombre>", escrito como en `agencias` si es una de
 * ellas; "persona:<id>" si la hace alguien de Tienda; "fuera" si es de una
 * agencia de afuera; "" si no hay nadie.
 */
export function quienDeLaTarjeta(
  hace: QuienLaHace | null | undefined, asignadoA: number | null, agencias: string[],
): string {
  const nombre = hace?.nombre ?? ''
  if (hace?.tipo === 'agencia' && claveDeEmpresa(nombre)) {
    return `agencia:${agencias.find(a => mismaEmpresa(a, nombre)) ?? nombre}`
  }
  if (hace?.tipo === 'fuera') return 'fuera'
  return asignadoA != null ? `persona:${asignadoA}` : ''
}

/**
 * Lo que se le manda al servidor (PATCH /calendario/tareas/{id}) para pasar
 * la tarjeta de `antes` a `ahora` (valores de quienDeLaTarjeta): `{ agencia }`
 * para dársela a una agencia entera, `{ asignadoA }` para dársela a alguien
 * de Tienda, o null si no cambia (la misma agencia escrita de otra forma
 * tampoco es un cambio).
 */
export function cambioDeQuien(antes: string, ahora: string): { agencia: string } | { asignadoA: number } | null {
  if (ahora.startsWith('agencia:')) {
    const agencia = ahora.slice('agencia:'.length)
    const misma = antes.startsWith('agencia:') && mismaEmpresa(antes.slice('agencia:'.length), agencia)
    return misma ? null : { agencia }
  }
  const id = ahora.startsWith('persona:') ? Number(ahora.slice('persona:'.length)) : NaN
  return ahora !== antes && Number.isInteger(id) && id > 0 ? { asignadoA: id } : null
}

export function deQuien(t: Pick<Tarjeta, 'hace'>, clave: string | null): boolean {
  return !clave || grupoDeQuien(t.hace).clave === clave
}

/**
 * El filtro "¿Quién la hace?" que vale de verdad. Si la opción elegida se
 * quedó sin tarjetas, deja de estar entre las opciones; y con una sola
 * opción los chips ni se muestran: el tablero quedaba vacío sin ningún botón
 * para sacar el filtro. En ese caso, es como si no hubiera filtro.
 */
export function filtroVigente(filtro: string | null, opciones: { clave: string }[]): string | null {
  return filtro && opciones.length > 1 && opciones.some(o => o.clave === filtro) ? filtro : null
}

/**
 * Lo que llega del servidor trae las activas y solo la primera página de
 * Archivado (20). Las que la persona trajo con "Ver más" no vienen: antes se
 * borraban con cada refresco (cada 15 s si alguien movía algo) mientras las
 * estaba mirando. Se conservan las archivadas que ya se veían y que no
 * vinieron en la respuesta (si alguna vino, aunque sea en otra columna, manda
 * la respuesta: la desarchivaron, por ejemplo).
 */
export function conservarArchivadas(antes: Tarjeta[], nuevas: Tarjeta[]): Tarjeta[] {
  const llegaron = new Set(nuevas.map(t => t.tareaId))
  const quedan = antes.filter(t => t.columna === 'archivado' && !llegaron.has(t.tareaId))
  return quedan.length ? [...nuevas, ...quedan] : nuevas
}

/**
 * Con qué se abre una tarjeta al tocarla: siempre mirando. Antes, si le
 * tocaba entregar o revisar, se abría directo el formulario o el revisor.
 * Ivan (19/11/2026): "si yo aprieto arriba de la tarjeta, me abre
 * automáticamente la parte de corrección y no me abre la tarjeta en sí. Vos
 * lo que tendrías que abrirme es la tarjeta. La parte de la corrección
 * deberías abrírmela cuando yo aprieto 'Entregar ronda 2'". Entregar y
 * revisar salen de los botones de la ficha. Queda la función (y sus
 * pruebas) para que esa regla esté en un solo lugar.
 */
export function modoAlTocar(
  _accion: 'entregar' | 'revisar' | null | undefined,
  _r: { ronda: number; momento: MomentoEntrega },
): 'ver' {
  return 'ver'
}

/** El rótulo corto del tipo de pieza en el cuadrito de las tarjetas sin
 *  miniatura: legible entero, sin recortar ("EMAIL M", "BANNER"). */
export function rotuloDePieza(tipo: TipoPieza | string | null | undefined): string {
  switch (tipo) {
    case 'cenefa': return 'Cenefa'
    case 'mailing': return 'EMM'
    case 'banner': return 'Banner'
    case 'redes': return 'Redes'
    default: return 'Otro'
  }
}

/** El aviso de una plantilla que pidió piezas a agencias sin ninguna cuenta
 *  (un nombre viejo, por ejemplo): esas tarjetas no las ve nadie de afuera. */
export function avisoDeAgenciasSinCuentas(nombres: string[] | null | undefined): string | null {
  const lista = [...new Set((nombres ?? []).map(n => n.trim()).filter(Boolean))]
  if (lista.length === 0) return null
  const dichos = lista.map(n => `«${n}»`)
  const juntos = dichos.length === 1 ? dichos[0] : `${dichos.slice(0, -1).join(', ')} y ${dichos[dichos.length - 1]}`
  return lista.length === 1
    ? `${juntos} no tiene ninguna cuenta: la agencia no va a ver esas tarjetas. Revisá el nombre en la plantilla.`
    : `${juntos} no tienen ninguna cuenta: esas agencias no van a ver sus tarjetas. Revisá los nombres en la plantilla.`
}

/**
 * El orden de una columna: lo que le toca a quien mira, primero; después lo
 * que vence antes. En Archivado, lo archivado más reciente arriba.
 */
export function ordenar(lista: Tarjeta[], columna: Columna, meToca: (t: Tarjeta) => boolean): Tarjeta[] {
  if (columna === 'archivado') {
    return [...lista].sort((a, b) => (b.archivadaEl ?? '').localeCompare(a.archivadaEl ?? '') || a.titulo.localeCompare(b.titulo, 'es'))
  }
  return [...lista].sort((a, b) =>
    Number(meToca(b)) - Number(meToca(a))
    || (a.vence ?? '9999').localeCompare(b.vence ?? '9999')
    || a.titulo.localeCompare(b.titulo, 'es'))
}

/** Si el arrastre se soltó sobre una columna a la que se puede llevar. */
export function sePuedeSoltar(t: Pick<Tarjeta, 'columna' | 'puedo'>, a: Columna | null): boolean {
  return !!a && a !== t.columna && !!t.puedo?.mover.includes(a)
}

/**
 * Qué hace la pantalla cuando sueltan una tarjeta en «Finalizado» (H-005,
 * 15/12/2026). Para el equipo el servidor la deja pasar desde cualquier
 * columna («libre, como Trello»), pero llegar a Finalizado es darla por
 * aprobada y avisarle a quien la hace: un arrastre que se suelta una columna
 * más allá aprobaba sin que nadie mirara la pieza.
 *
 * - 'revisar': está esperando feedback y le toca decidir a quien mira → se
 *   abre la revisión (ver la pieza y aprobar ahí).
 * - 'mover': sale del archivo una que ya estaba aprobada (no aprueba nada
 *   nuevo).
 * - 'preguntar': todo lo demás (desde Ingresado, En proceso, una de Esperando
 *   que no le toca, una cancelada que se saca del archivo): se pregunta antes.
 *
 * Solo dice qué hacer en la pantalla: quién puede moverla lo sigue decidiendo
 * el servidor (`puedo.mover` y POST …/mover).
 */
export function alSoltarEnFinalizado(
  t: Pick<Tarjeta, 'columna' | 'puedo' | 'cancelada'>,
): 'revisar' | 'preguntar' | 'mover' {
  if (t.columna === 'esperando' && t.puedo?.decidir) return 'revisar'
  if (t.columna === 'archivado' && !t.cancelada) return 'mover'
  return 'preguntar'
}

/** Cuánto hay que mantener apretado en el teléfono para que arranque el
 *  arrastre (antes de eso, mover el dedo es hacer scroll). Era 280 ms: un
 *  toque lento (alguien con la vista cansada toca despacio) arrancaba el
 *  arrastre y la tarjeta no se abría nunca. */
export const MS_PARA_ARRASTRAR_CON_EL_DEDO = 450
/** Cuánto se tiene que mover el mouse para que sea un arrastre y no un clic. */
export const PX_PARA_ARRASTRAR = 6
/** Con el dedo, lo que se tiene que mover después de que arrancó el arrastre
 *  para que soltar mueva la tarjeta. Menos que esto es el temblor de un toque
 *  largo: se suelta sin mover (y la tarjeta se abre). */
export const PX_DEL_DEDO_PARA_SOLTAR = 10

/** Si soltar con el dedo tiene que mover la tarjeta: solo si el dedo se
 *  movió de verdad desde que arrancó el arrastre. */
export function seMovioElDedo(desde: { x: number; y: number } | null, x: number, y: number): boolean {
  return !!desde && Math.hypot(x - desde.x, y - desde.y) > PX_DEL_DEDO_PARA_SOLTAR
}

/** Las claves del turno (`calendario.turno.*`) que se ven en la insignia de
 *  la tarjeta abierta. */
export type EtiquetaDelTurno = 'teToca' | 'enEspera' | 'leTocaAlEquipo' | 'finalizada' | 'sinAsignar'

/**
 * La insignia del turno en la tarjeta abierta (H-158, 15/12/2026). A la
 * agencia que ya mandó y espera la revisión, «En espera» no le decía de
 * quién era la pelota: ahora dice «Le toca al equipo». Pura.
 *
 * - `aQuien`: de `proximoPaso`/`pasoEnLaVista` (quien mira, otro o nadie).
 * - `entregaQuienMira`: el servidor dice que quien mira es quien la entrega
 *   (`puedo.entregar`): la agencia o la persona de Tienda que la hace.
 */
export function etiquetaDelTurno(
  aQuien: 'vos' | 'otro' | 'nadie', momento: MomentoEntrega, entregaQuienMira: boolean,
): EtiquetaDelTurno {
  if (aQuien === 'vos') return 'teToca'
  if (aQuien === 'otro') return entregaQuienMira && momento === 'revision' ? 'leTocaAlEquipo' : 'enEspera'
  return momento === 'aprobada' ? 'finalizada' : 'sinAsignar'
}

/**
 * Mientras espera la revisión, qué botón va destacado (H-154, 15/12/2026).
 * Con los dos iguales y «Mandar otro» en primario, la agencia a la que le
 * faltó una pieza tocaba «Mandar otro» y armaba una versión nueva que el
 * equipo revisaba de cero. «Sumar archivos» va destacado solo si al envío en
 * curso le faltaron piezas (`faltan` de la versión); si no, ninguno. Pura.
 */
export function botonDestacadoAlEsperar(faltan: readonly string[] | null | undefined): 'sumar' | null {
  return faltan?.length ? 'sumar' : null
}
