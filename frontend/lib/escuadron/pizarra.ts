/**
 * La pizarra de la oficina, en palabras (Ivan, 20/12/2026: «la pizarra literal no se entiende porque no me das ni
 * la opción de aprobar o desaprobar los cambios»). Para cada cosa de la pizarra: en qué columna va, qué dice su
 * estado, la línea de quién y dónde, qué se va a hacer y qué sigue, solo si hay algo concreto (el circuito está en el
 * skill pedidos-de-cambios).
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/escuadron: lo prueba `npm run test:escuadron`. Acá se
 * decide qué va; las palabras las pone la pantalla con t() (components/escuadron/PizarraDelEscuadron.tsx).
 *
 * Honesta (Ivan, 21/12/2026: «¿lo estás haciendo de verdad? ¿por qué no veo a los agentes laburando?»): lo que Ivan
 * decide lo hace solo el publicador cada 5 minutos (.github/workflows/publicar-decisiones.yml), y si tarda más de lo
 * normal la tarjeta lo dice; algo «en curso» que no se movió en días dice desde cuándo.
 *
 * Sin lo terminado (Ivan, 21/12/2026: «todas las tareas completadas deberían estar archivadas en la biblioteca»): lo
 * hecho o descartado pasa a la biblioteca, salvo lo que Ivan decidió y el publicador todavía no hizo.
 *
 * Columnas por estado y cada cosa una vez (Ivan, 22/12/2026: «el diseño de las tarjetas tiene que dejar de ser tan
 * IA… repetís dos veces qué se va a hacer en cada tarjeta… ¿por qué está esta tarea en la columna izquierda si está
 * pendiente?»): tres columnas, «Te toca a vos», «En curso» y «A desarrollar», con lo que nos pidieron y el plan
 * juntos; en cada tarjeta, un solo bloque con qué se va a hacer y, abajo, qué sigue solo si es algo concreto.
 */

import { fechaCorta } from './archivo'
import { nombreDePila } from './chat'

/** Lo que decide Ivan de un pedido hecho (DecisionDeIvan, en lib/api). */
export type Decision = 'a_pruebas' | 'a_produccion' | 'no'

/** Lo que hace falta de una cosa de la pizarra (EnLaPizarra, de lib/api, lo cumple). */
export type ParaQueSigue = {
  estado: string
  lado?: string
  titulo?: string
  detalle?: string
  /** Quién lo pidió (el nombre entero); solo lo manda el servidor al equipo de Tienda. */
  quien?: string | null
  creado?: string | null
  /** La ruta de la pantalla («/clientes-vip») o un nombre («La oficina del Escuadrón»). */
  pantalla?: string | null
  es_pedido_de_cambio?: boolean
  plan?: string
  respuesta?: string
  puede_responder?: boolean
  llego_por_correo?: boolean
  puede_decidir?: boolean
  decision?: Decision | null
  decision_at?: string | null
  decision_pendiente?: boolean
  decision_nota?: string
  /** La última vez que cambió (el servidor lo pone solo en cada cambio). */
  actualizado?: string | null
}

/** Pasados estos días sin cambios, algo «en curso» o «aprobado» dice «Sin novedades desde…». */
export const DIAS_SIN_NOVEDADES = 2
/** El publicador pasa cada 5 minutos: pasados estos minutos con la decisión sin hacer, la tarjeta dice que tarda. */
export const MINUTOS_DE_DEMORA = 15

/**
 * El renglón técnico del plan: `lo_construye: Claude con Ivan` (con comillas de código o negrita, también). Lo leen
 * las rutinas para no construir ese pedido (lo hace Ivan con Claude, por etapas).
 */
const LO_CONSTRUYE = /^[`*\s]*lo_construye[`*\s]*:[`*\s]*(.*?)[`*\s.]*$/i

/**
 * El plan sin el renglón `lo_construye: …` (si es el primero) y quién lo construye, para la línea de la tarjeta. Si el
 * plan no empieza con ese renglón, vuelve tal cual. Pura.
 */
export function separarLoConstruye(plan: string | null | undefined): { plan: string; loConstruye: string | null } {
  const texto = plan ?? ''
  const renglones = texto.split('\n')
  const primero = renglones.findIndex(r => r.trim() !== '')
  const marca = primero >= 0 ? LO_CONSTRUYE.exec(renglones[primero].trim()) : null
  if (!marca) return { plan: texto, loConstruye: null }
  return { plan: renglones.slice(primero + 1).join('\n').trim(), loConstruye: marca[1].trim() || null }
}

/**
 * El renglón con que termina el plan: quiénes del Escuadrón lo pensaron (Ivan, 21/12/2026: «los agentes tienen que
 * comunicarse entre sí… planificar, gestionar, cuestionar»; skill pedidos-de-cambios, «Armar el plan»):
 * `Lo pensaron: Sofía (producto), Tomás (técnico), Lucía (diseño)`. Con negrita, viñeta, punto final o entre
 * comillas («», "", “”, ``), también: la rutina a veces lo copia como lo vio en el skill (la revisión del
 * 21/12/2026: `**«Lo pensaron: …»**` no se reconocía). La misma regla está en
 * .claude/skills/pedidos-de-cambios/scripts/pedidos.py (quienes_lo_pensaron), que con ella saca de «Pensando el
 * pedido» a los que lo pensaron.
 */
const LO_PENSARON = /^[-•*_`«»"“”\s]*lo pensaron[*_`«»"“”\s]*:[*_`«»"“”\s]*(.*?)[*_`«»"“”\s.]*$/i

/**
 * El plan sin el renglón «Lo pensaron: …» y quiénes lo pensaron, para mostrarlo al pie del plan. Si hay más de uno,
 * vale el último (el plan termina con él). Si no hay, o está vacío, el plan vuelve tal cual y `loPensaron` es null.
 * Pura.
 */
export function separarLoPensaron(plan: string | null | undefined): { plan: string; loPensaron: string | null } {
  const texto = plan ?? ''
  const renglones = texto.split('\n')
  for (let i = renglones.length - 1; i >= 0; i--) {
    const marca = LO_PENSARON.exec(renglones[i].trim())
    if (!marca) continue
    const quienes = marca[1].trim()
    if (!quienes) break
    return { plan: [...renglones.slice(0, i), ...renglones.slice(i + 1)].join('\n').trim(), loPensaron: quienes }
  }
  return { plan: texto, loPensaron: null }
}

// ---------------------------------------------------------------------------
// Qué se va a hacer: el plan en sus partes, sin los ** (22/12/2026)
// ---------------------------------------------------------------------------

/** Para comparar textos: en minúscula, sin tildes, sin puntuación y sin espacios de más. Pura. */
export function normalizar(texto: string | null | undefined): string {
  return (texto ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

/** El texto sin los ** de la negrita (la tarjeta no muestra Markdown: se veían tal cual). Pura. */
export function sinNegritas(texto: string | null | undefined): string {
  return (texto ?? '').replace(/\*\*/g, '')
}

/** Una parte del plan: su título («Lo que entendimos»), o null si es lo que va antes del primero, y su texto. */
export type SeccionDelPlan = { titulo: string | null; texto: string }

export type PartesDelPlan = {
  /** Lo que se ve primero: «Qué se va a hacer» o, si el plan no tiene títulos, el plan entero. */
  principal: string
  /** El título de lo principal (null si el plan no tiene títulos). La tarjeta no lo muestra: se entiende solo. */
  tituloDelPrincipal: string | null
  /** Las demás partes, en el orden del plan («Ver todo»). */
  resto: SeccionDelPlan[]
  /** Si el plan dice «Lo que entendimos» (cuenta el pedido): entonces el detalle no va de nuevo. */
  entendimos: boolean
}

/**
 * Si el renglón empieza con un título del plan en negrita (skill pedidos-de-cambios, «Armar el plan»):
 * `**Lo que entendimos:** …`, `**Qué se va a hacer:**`, `**Dónde se va a ver.**`, `**Cuánto lleva**: la tarde`, con
 * viñeta o sin ella. Una negrita en medio de una frase («**importante** que…») no es título. Pura.
 */
function tituloDelRenglon(renglon: string): { titulo: string; resto: string } | null {
  const m = /^\s*(?:[-•]\s+)?\*\*([^*\n]+?)\*\*\s*(.*)$/.exec(renglon)
  if (!m) return null
  const adentro = m[1].trim()
  const despues = m[2]
  if (/[:.]$/.test(adentro)) return { titulo: adentro.replace(/\s*[:.]$/, ''), resto: despues.trim() }
  if (despues.startsWith(':')) return { titulo: adentro, resto: despues.slice(1).trim() }
  // Solo en su renglón y corto: también es un título («**Qué se va a hacer**»).
  if (!despues.trim() && adentro.length <= 60) return { titulo: adentro, resto: '' }
  return null
}

const QUE_SE_VA_A_HACER = 'que se va a hacer'
const LO_QUE_ENTENDIMOS = 'lo que entendimos'

/**
 * El plan cortado por sus títulos en negrita, sin los **: lo principal («Qué se va a hacer», sin su título) y el resto
 * en orden. Si no tiene títulos (el plan de lo que construye Claude con Ivan, que es una lista), va entero como lo
 * principal. Si tiene títulos pero no «Qué se va a hacer», lo principal es la primera parte con texto. No se pierde
 * texto: las partes juntas son el plan sin los **. Sin el renglón `lo_construye` ni «Lo pensaron» (se sacan antes).
 * Pura.
 */
export function partesDelPlan(plan: string | null | undefined): PartesDelPlan {
  const texto = (plan ?? '').replace(/\r\n?/g, '\n').trim()
  const secciones: SeccionDelPlan[] = []
  let titulo: string | null = null
  let renglones: string[] = []
  const cerrar = () => {
    const cuerpo = sinNegritas(renglones.join('\n')).trim()
    if (titulo !== null || cuerpo) secciones.push({ titulo, texto: cuerpo })
  }
  for (const renglon of texto.split('\n')) {
    const t = tituloDelRenglon(renglon)
    if (!t) { renglones.push(renglon); continue }
    cerrar()
    titulo = sinNegritas(t.titulo)
    renglones = t.resto ? [t.resto] : []
  }
  cerrar()
  if (!secciones.some(s => s.titulo !== null)) {
    return { principal: sinNegritas(texto), tituloDelPrincipal: null, resto: [], entendimos: false }
  }
  const es = (s: SeccionDelPlan, cual: string) => s.titulo !== null && normalizar(s.titulo).startsWith(cual)
  let i = secciones.findIndex(s => es(s, QUE_SE_VA_A_HACER) && s.texto)
  if (i < 0) i = secciones.findIndex(s => s.texto)
  if (i < 0) i = 0
  return {
    principal: secciones[i].texto,
    tituloDelPrincipal: secciones[i].titulo,
    resto: secciones.filter((_, j) => j !== i),
    entendimos: secciones.some(s => es(s, LO_QUE_ENTENDIMOS)),
  }
}

/**
 * Si una nota (la respuesta del Escuadrón, la nota de la decisión) suma algo: no está vacía ni ya dicha en el plan, el
 * detalle o el título (comparados sin tildes, puntuación ni mayúsculas). Pura.
 */
export function sumaAlTexto(nota: string | null | undefined, ...yaDicho: Array<string | null | undefined>): boolean {
  const n = normalizar(nota)
  if (!n) return false
  return !yaDicho.some(t => normalizar(t).includes(n))
}

/** El estado al principio de una nota, que la tarjeta ya dice («Publicado: ya está…», «En pausa: lo pidió…»). */
const PREFIJO_DE_ESTADO = /^\s*(?:en pausa|a desarrollar|anotado|aprobado|en curso|para ivan|plan listo|publicado|hecho|descartado)\s*[:.]\s*/i

/** La nota sin el estado del principio, con mayúscula («Publicado: ya está…» → «Ya está…»). Pura. */
export function sinPrefijoDeEstado(nota: string | null | undefined): string {
  const sin = (nota ?? '').trim().replace(PREFIJO_DE_ESTADO, '').trim()
  return sin.charAt(0).toUpperCase() + sin.slice(1)
}

// ---------------------------------------------------------------------------
// El estado de la tarjeta y la línea de quién y dónde (22/12/2026)
// ---------------------------------------------------------------------------

type ConDecision = Pick<ParaQueSigue, 'estado' | 'decision' | 'decision_pendiente' | 'puede_decidir' | 'puede_responder'
  | 'respuesta' | 'titulo'>

/** Ivan ya decidió y el publicador todavía no lo hizo («Publicando…»). Pura. */
function publicando(c: ConDecision): boolean {
  return !!c.decision && !!c.decision_pendiente
}

const RESPUESTA_EN_PAUSA = /^\s*en pausa\b/i
const TITULO_EN_PAUSA = /\s*\(\s*en pausa\s*\)\s*$/i

/**
 * Si está en pausa. No es un estado del servidor: lo anotado, aprobado o en curso cuya respuesta empieza con «En
 * pausa» o cuyo título termina en «(en pausa)» (así lo escriben los agentes). Pura.
 */
export function estaEnPausa(c: ConDecision): boolean {
  if (publicando(c) || !['anotado', 'aprobado', 'en_curso'].includes(c.estado)) return false
  return RESPUESTA_EN_PAUSA.test(c.respuesta ?? '') || TITULO_EN_PAUSA.test(c.titulo ?? '')
}

/** El título sin el «(en pausa)» del final: lo dice el estado. Pura. */
export function tituloSinPausa(titulo: string): string {
  return titulo.replace(TITULO_EN_PAUSA, '').trim() || titulo
}

/**
 * Lo que dice el estado de la tarjeta: el del servidor o lo que se deduce. Con la decisión de Ivan sin hacer, lo que
 * se está haciendo («Publicando», «Subiendo a pruebas», «Descartando»): así nunca dice «Para Ivan» algo que Ivan ya
 * decidió. En pausa, «En pausa». Lo terminado, como en la biblioteca (un pedido de cambio hecho está publicado).
 */
export type EstadoDeLaTarjeta =
  | 'anotado' | 'enPausa' | 'plan_listo' | 'aprobado' | 'en_curso' | 'para_ivan'
  | 'publicando' | 'subiendoAPruebas' | 'descartando'
  | 'publicado' | 'hecho' | 'descartado' | 'otro'

/** Pura. */
export function estadoDeLaTarjeta(c: ConDecision & { es_pedido_de_cambio?: boolean }): EstadoDeLaTarjeta {
  if (publicando(c)) return c.decision === 'a_pruebas' ? 'subiendoAPruebas' : c.decision === 'no' ? 'descartando' : 'publicando'
  if (estaEnPausa(c)) return 'enPausa'
  switch (c.estado) {
    case 'anotado': case 'plan_listo': case 'aprobado': case 'en_curso': case 'para_ivan': return c.estado
    case 'hecho': case 'descartado': return comoTermino(c)
    default: return 'otro'
  }
}

/** «21/12», en la hora de Montevideo; con el año («21/12/2025») si no es el de `ahora`. Pura. */
export function diaCorto(iso: string | null | undefined, ahora: Date): string {
  const larga = fechaCorta(iso)
  if (!larga) return ''
  return larga.slice(6) === fechaCorta(ahora.toISOString()).slice(6) ? larga.slice(0, 5) : larga
}

/** «Los precios» → «Precios»: en la línea de la tarjeta, el nombre de la pantalla va sin el artículo. Pura. */
export function sinArticulo(nombre: string): string {
  const limpio = nombre.trim()
  const m = /^(?:el|la|las|los)\s+(.+)$/i.exec(limpio)
  const sin = m ? m[1] : limpio
  return sin.charAt(0).toUpperCase() + sin.slice(1)
}

/**
 * Dónde se va a ver, para la línea de la tarjeta: el nombre de la pantalla sin el artículo («Clientes VIP»,
 * «Precios»). `nombreDe` da el nombre de una ruta (la pantalla le pasa el de lib/acceso.ts, requisitoDe); si la ruta
 * no se conoce, va la ruta tal cual («/rrss»). Si no es una ruta (el servidor pone «La oficina del Escuadrón» o «Tus
 * pedidos»), el nombre sin el artículo. Pura.
 */
export function dondeSeVe(pantalla: string | null | undefined, nombreDe?: (ruta: string) => string | null | undefined): string | null {
  const p = (pantalla ?? '').trim()
  if (!p) return null
  if (!p.startsWith('/')) return sinArticulo(p)
  const nombre = nombreDe?.(p.split(/[?#]/)[0])
  return nombre ? sinArticulo(nombre) : p
}

/** Lo que va en la línea de quién y dónde («Emilia · Clientes VIP · 21/12 · lo construye Claude con Ivan»). */
export type QuienYDonde = {
  /** Es del plan grande (no un pedido): la línea empieza con «Del plan». */
  delPlan: boolean
  /** El nombre de pila de quien lo pidió; null en «Tus pedidos» (lo pidió quien mira) o si el servidor no lo manda. */
  quien: string | null
  donde: string | null
  /** El día que se pidió. */
  cuando: string
  /** Quién lo construye, si el plan lo dice (`lo_construye: Claude con Ivan`), sin lo que va entre paréntesis. */
  loConstruye: string | null
}

/** La línea de quién y dónde de una tarjeta: cada dato una sola vez. Pura. */
export function quienYDonde(c: Pick<ParaQueSigue, 'lado' | 'quien' | 'pantalla' | 'creado' | 'plan'>, opciones: {
  soloTuyos?: boolean
  ahora?: Date
  nombreDe?: (ruta: string) => string | null | undefined
} = {}): QuienYDonde {
  const { soloTuyos = false, ahora = new Date(), nombreDe } = opciones
  const loConstruye = separarLoConstruye(c.plan).loConstruye?.replace(/\s*\([^)]*\)\s*$/, '').trim() || null
  return {
    delPlan: c.lado === 'plan',
    quien: soloTuyos ? null : nombreDePila(c.quien) || null,
    donde: dondeSeVe(c.pantalla, nombreDe),
    cuando: diaCorto(c.creado, ahora),
    loConstruye,
  }
}

// ---------------------------------------------------------------------------
// Qué sigue: solo cuando hay algo concreto (22/12/2026)
// ---------------------------------------------------------------------------

/**
 * Lo que va abajo de la tarjeta, separado por una línea. Nada de frases que se repiten en todas: decidir (Ivan),
 * aprobar el plan (quien lo pidió), lo que pasa mientras se publica, a quién espera el plan, lo que quien lo pidió
 * quiere cambiar, la nota concreta del Escuadrón, desde cuándo no hay novedades y, solo en «Tus pedidos», cuándo llega
 * el plan.
 */
export type QueSigueEnLaTarjeta =
  /** Ivan, con el cambio listo: los botones. Arriba, lo que contó el Escuadrón si suma («Listo y probado…»). */
  | { tipo: 'decidir'; notas: string[] }
  /** Quien lo pidió (o un admin), con el plan listo: «Me parece bien» o «Quiero cambiar algo». */
  | { tipo: 'aprobar'; porMail: boolean }
  /** Ivan ya decidió y el publicador lo hace solo, cada 5 minutos. */
  | { tipo: 'publicando'; decision: Decision; demorada: boolean; decidioVos: boolean }
  /** El plan listo que aprueba otra persona (su nombre de pila, o null si no se sabe). */
  | { tipo: 'esperaAprobacion'; quien: string | null }
  /** Lo que quien lo pidió quiere cambiar del plan (en «Tus pedidos», «Pediste cambiar»). */
  | { tipo: 'pidioCambiar'; que: string; vos: boolean }
  /** La nota concreta del Escuadrón («Paso 4 de la fila: …») y, si hace días que no cambia, desde cuándo. */
  | { tipo: 'nota'; nota: string; desde: string | null }
  | { tipo: 'sinNovedades'; desde: string }
  /** Solo en «Tus pedidos»: el pedido anotado, sin plan todavía. */
  | { tipo: 'armaElPlan' }

/**
 * Qué sigue con una tarjeta, o null si no hay nada concreto que decir (el estado y la columna ya lo dicen). Pura.
 */
export function queSigueEnLaTarjeta(c: ParaQueSigue, opciones: { soloTuyos?: boolean; ahora?: Date } = {}): QueSigueEnLaTarjeta | null {
  const { soloTuyos = false, ahora = new Date() } = opciones
  if (c.decision_pendiente && c.decision) {
    return { tipo: 'publicando', decision: c.decision, demorada: decisionDemorada(c, ahora), decidioVos: !!c.puede_decidir }
  }
  const { plan: sinMarca, loConstruye } = separarLoConstruye(c.plan)
  const plan = separarLoPensaron(sinMarca).plan
  const yaDicho = [plan, c.detalle, c.titulo]
  const queSuma = (nota: string | null | undefined): string | null => {
    const limpia = sinPrefijoDeEstado(nota)
    return limpia && sumaAlTexto(limpia, ...yaDicho) ? limpia : null
  }
  const nota = (texto: string | null | undefined, desde: string | null = null): QueSigueEnLaTarjeta | null => {
    const n = queSuma(texto)
    return n ? { tipo: 'nota', nota: n, desde } : null
  }

  // Terminado («Tus pedidos»): la nota de la decisión, sin el estado que ya dice la tarjeta.
  if (estaTerminada(c)) return nota(c.decision_nota)
  if (c.estado === 'para_ivan') {
    const notas = [c.respuesta, c.decision_nota].map(queSuma)
      .filter((n, i, todas): n is string => !!n && todas.indexOf(n) === i)
    if (c.puede_decidir) return { tipo: 'decidir', notas }
    return notas.length ? { tipo: 'nota', nota: notas.join(' '), desde: null } : null
  }
  // En pausa lo dice el estado; la respuesta («En pausa: lo pidió Emilia.»), una vez y solo si el plan no lo cuenta.
  if (estaEnPausa(c)) return /\bpausa\b/.test(normalizar(plan)) ? null : nota(c.respuesta)
  if (c.estado === 'plan_listo') {
    if (c.puede_responder) return { tipo: 'aprobar', porMail: !!c.llego_por_correo }
    return { tipo: 'esperaAprobacion', quien: soloTuyos ? null : nombreDePila(c.quien) || null }
  }
  if (c.estado === 'aprobado' || c.estado === 'en_curso') {
    const desde = sinNovedadesDesde(c.actualizado, ahora)
    return nota(c.respuesta, desde) ?? (desde ? { tipo: 'sinNovedades', desde } : null)
  }
  if (c.estado === 'anotado') {
    const que = (c.respuesta ?? '').trim()
    // Lo que quien lo pidió quiere cambiar del plan (lo de Claude con Ivan no tiene ese circuito: es una nota).
    if (c.es_pedido_de_cambio && que && !loConstruye) return { tipo: 'pidioCambiar', que, vos: soloTuyos }
    if (que) return nota(que)
    if (soloTuyos && c.es_pedido_de_cambio && !plan.trim()) return { tipo: 'armaElPlan' }
  }
  return null
}

/**
 * Si algo lleva más de DIAS_SIN_NOVEDADES sin cambios, desde qué día («15/12», en la hora de Montevideo); si no (o
 * sin fecha), null. Pura.
 */
export function sinNovedadesDesde(actualizado: string | null | undefined, ahora: Date): string | null {
  const t = Date.parse(actualizado ?? '')
  if (Number.isNaN(t) || ahora.getTime() - t <= DIAS_SIN_NOVEDADES * 86_400_000) return null
  return diaCorto(actualizado, ahora) || null
}

/** Si la decisión de Ivan lleva más de MINUTOS_DE_DEMORA sin hacerse (el publicador pasa cada 5). Pura. */
export function decisionDemorada(c: Pick<ParaQueSigue, 'decision' | 'decision_pendiente' | 'decision_at'>, ahora: Date): boolean {
  const t = Date.parse(c.decision_at ?? '')
  return !!c.decision && !!c.decision_pendiente && !Number.isNaN(t) && ahora.getTime() - t > MINUTOS_DE_DEMORA * 60_000
}

/**
 * Si la pizarra tiene que volver a leerse sola: mientras alguna decisión de Ivan esté sin hacer, cada 30 segundos, así
 * la tarjeta pasa sola a «hecho» (o vuelven los botones, con el porqué) apenas el publicador la marca. Pura.
 */
export function hayDecisionPendiente(cosas: ReadonlyArray<Pick<ParaQueSigue, 'decision' | 'decision_pendiente'>> | null | undefined): boolean {
  return (cosas ?? []).some(c => !!c.decision && !!c.decision_pendiente)
}

/**
 * El pedido del aviso (/escuadron?pedido=N) al que hay que llevar la pantalla: una sola vez, cuando la pizarra carga.
 * Mientras hay una decisión sin hacer la pizarra se vuelve a leer cada 30 segundos, y antes cada lectura volvía a
 * llevar la pantalla a esa tarjeta: Ivan decidía, seguía leyendo más abajo y lo subía de nuevo (la revisión del
 * 21/12/2026). null si no hay que mover nada. Pura.
 */
export function pedidoParaMostrar(pedido: number | null | undefined, cargada: boolean, yaMostrado: number | null): number | null {
  if (!pedido || !cargada || yaMostrado === pedido) return null
  return pedido
}

/** Qué muestra la decisión de Ivan en la tarjeta: confirmar lo que eligió, lo que ya decidió o los tres botones. */
export type CajaDeDecision = 'confirmar' | 'decidida' | 'botones'

/**
 * La decisión de Ivan en la tarjeta (Ivan, 21/12/2026: «apreté a producción y no pasa nada, vuelven los botones a
 * como estaban»). Eligiendo, la confirmación. Con una decisión que el Escuadrón todavía no hizo, lo que decidió, dicho
 * en palabras («Cambiar mi decisión» vuelve a los botones: `cambiando`). Si no, los tres botones. Pura.
 */
export function cajaDeDecision(c: Pick<ParaQueSigue, 'decision' | 'decision_pendiente'>, eligiendo: boolean,
  cambiando: boolean): CajaDeDecision {
  if (eligiendo) return 'confirmar'
  if (c.decision && c.decision_pendiente && !cambiando) return 'decidida'
  return 'botones'
}

/**
 * La vista corta de un texto largo, sin los renglones en blanco: si no, los «…» del corte pueden quedar solos en un
 * renglón vacío, y entra menos. Los saltos de línea quedan; abierto, el texto se ve tal cual. Pura.
 */
export function sinRenglonesEnBlanco(texto: string): string {
  return texto.replace(/\r\n?/g, '\n').replace(/\n\s*\n/g, '\n').trim()
}

// ---------------------------------------------------------------------------
// Las tres columnas y lo que pasa a la biblioteca
// ---------------------------------------------------------------------------

/** Las columnas, en el orden en que se ven: lo que le toca a quien mira, lo que se está haciendo y lo que falta (lo
 * anotado, lo que está en pausa y los planes que aprueba otra persona). */
export type ParteDeLaPizarra = 'teToca' | 'enCurso' | 'aDesarrollar'
export const PARTES: readonly ParteDeLaPizarra[] = ['teToca', 'enCurso', 'aDesarrollar']

/**
 * Si le toca hacer algo a quien mira: decidir (Ivan, con el cambio listo) o aprobar el plan (quien lo pidió, o un
 * admin). El servidor dice quién puede (puede_decidir, puede_responder). Pura.
 */
export function leTocaAQuienMira(c: ConDecision): boolean {
  if (publicando(c)) return false
  return (c.estado === 'para_ivan' && !!c.puede_decidir) || (c.estado === 'plan_listo' && !!c.puede_responder)
}

/**
 * Si ya terminó y va a la biblioteca: hecho o descartado, salvo que tenga una decisión de Ivan sin hacer (sigue a la
 * vista hasta que el publicador la marca). Lo mismo que esta_abierta del servidor. Pura.
 */
export function estaTerminada(c: ConDecision): boolean {
  return (c.estado === 'hecho' || c.estado === 'descartado') && !publicando(c)
}

/**
 * En qué columna va. «Te toca a vos»: listo para que Ivan decida, y el plan listo que le toca aprobar a quien mira.
 * «En curso»: aprobado, construyéndose o publicándose (Ivan ya decidió: no le toca). «A desarrollar»: anotado, en
 * pausa (Ivan, 22/12/2026: «¿por qué está esta tarea en la columna izquierda si está pendiente?») o con el plan listo
 * esperando que lo apruebe otra persona. null si terminó (va a la biblioteca). Un estado nuevo va a «A desarrollar»,
 * para que no se pierda. Pura.
 */
export function parteDe(c: ConDecision): ParteDeLaPizarra | null {
  if (estaTerminada(c)) return null
  if (publicando(c)) return 'enCurso'
  if (estaEnPausa(c)) return 'aDesarrollar'
  switch (c.estado) {
    case 'para_ivan': return 'teToca'
    case 'plan_listo': return c.puede_responder ? 'teToca' : 'aDesarrollar'
    case 'aprobado':
    case 'en_curso': return 'enCurso'
    default: return 'aDesarrollar'
  }
}

/** El orden adentro de cada columna: lo que le toca a quien mira primero; lo que se publica, lo que está en curso y lo
 * aprobado; el plan listo, lo anotado y, al final, lo que está en pausa. */
function rangoEnLaParte(c: ConDecision, parte: ParteDeLaPizarra): number {
  if (parte === 'teToca') return leTocaAQuienMira(c) ? 0 : 1
  if (parte === 'enCurso') return publicando(c) ? 0 : c.estado === 'en_curso' ? 1 : 2
  if (estaEnPausa(c)) return 2
  return c.estado === 'plan_listo' ? 0 : 1
}

type EnUnaColumna = ConDecision & { lado?: string }

/**
 * Las tres columnas, siempre (aunque estén vacías), con lo que nos pidieron y el plan juntos y repartidos por cómo
 * van (parteDe). Adentro de cada una, un orden fijo (rangoEnLaParte), los pedidos antes que lo del plan y después el
 * orden en que vino del servidor. Sin lo terminado. Pura.
 */
export function enColumnas<T extends EnUnaColumna>(pedido: readonly T[] | null | undefined, plan: readonly T[] | null | undefined = []):
  { parte: ParteDeLaPizarra; cosas: T[] }[] {
  const todas = [...(pedido ?? []), ...(plan ?? [])].map((c, i) => ({ c, i, parte: parteDe(c) }))
  return PARTES.map(parte => ({
    parte,
    cosas: todas.filter(x => x.parte === parte)
      .sort((a, b) => rangoEnLaParte(a.c, parte) - rangoEnLaParte(b.c, parte)
        || Number(a.c.lado === 'plan') - Number(b.c.lado === 'plan') || a.i - b.i)
      .map(x => x.c),
  }))
}

/** Una sola lista en sus partes, sin las vacías («Tus pedidos»): el mismo reparto y orden que las columnas. Pura. */
export function enPartes<T extends EnUnaColumna>(cosas: readonly T[] | null | undefined): { parte: ParteDeLaPizarra; cosas: T[] }[] {
  return enColumnas(cosas, []).filter(g => g.cosas.length > 0)
}

export type ComoTermino = 'publicado' | 'hecho' | 'descartado'

/** Cómo terminó algo, para la biblioteca: un pedido de cambio hecho está publicado; lo del plan (o anotado a mano),
 * hecho. Pura. */
export function comoTermino(c: { estado: string; es_pedido_de_cambio?: boolean }): ComoTermino {
  if (c.estado === 'descartado') return 'descartado'
  return c.es_pedido_de_cambio ? 'publicado' : 'hecho'
}

type EnLaColumna = ConDecision & { id: number; titulo: string; es_pedido_de_cambio?: boolean }

/** Una tarjeta que estaba «Publicando…» y ya no está en la pizarra: pasó a la biblioteca. */
export type SeFue = { id: number; titulo: string; como: ComoTermino }

/**
 * Las tarjetas que estaban «Publicando…» (Ivan decidió) y en la nueva lectura ya no están, o vienen terminadas (un
 * servidor que todavía trae todo): el publicador las marcó y pasaron a la biblioteca. Cómo terminaron lo dice el
 * servidor (`recien`, las últimas que terminaron, o la tarjeta misma); si no, lo que decidió Ivan («No»: descartado;
 * si no, hecho). Pura.
 */
export function seFueronALaBiblioteca(
  antes: readonly EnLaColumna[] | null | undefined,
  ahora: readonly (ConDecision & { id: number })[],
  recien: readonly { id: number; estado: string }[] | null | undefined,
): SeFue[] {
  const enLaLectura = new Map(ahora.map(c => [c.id, c]))
  return (antes ?? []).filter(c => {
    const nueva = enLaLectura.get(c.id)
    return publicando(c) && (!nueva || estaTerminada(nueva))
  }).map(c => {
    const estado = recien?.find(r => r.id === c.id)?.estado ?? enLaLectura.get(c.id)?.estado
      ?? (c.decision === 'no' ? 'descartado' : 'hecho')
    return { id: c.id, titulo: c.titulo, como: comoTermino({ estado, es_pedido_de_cambio: c.es_pedido_de_cambio }) }
  })
}

/**
 * El pedido del aviso (/escuadron?pedido=N) que no está en la pizarra: ya terminó (o no existe), y se abre la
 * biblioteca resaltándolo. Solo con la pizarra cargada. Pura.
 */
export function pedidoEnLaBiblioteca(pedido: number | null | undefined, cargada: boolean,
  enLaPizarra: readonly (ConDecision & { id: number })[]): boolean {
  if (!pedido || !cargada) return false
  return !enLaPizarra.some(c => c.id === pedido && parteDe(c) !== null)
}

/**
 * El aviso de la campanita (/escuadron?pedido=N) con cada lectura de la pizarra: se mira una sola vez, con la primera
 * lectura. Si N no está (ya terminó, o no existe), se abre la biblioteca resaltándolo. Si está, queda atendido: si
 * después termina con la pizarra abierta (Ivan decidió y el publicador lo marcó), la tarjeta se va con «Publicado: pasó
 * a la biblioteca» y la pizarra no se cierra sola. Antes se miraba en cada lectura de los 30 segundos, y la pizarra se
 * cerraba en medio de lo que Ivan estaba escribiendo en otra tarjeta (la revisión del 21/12/2026). `lectura` es null
 * mientras la pizarra no cargó. Pura.
 */
export function avisoEnLaLectura(pedido: number | null | undefined, yaAtendido: boolean,
  lectura: readonly (ConDecision & { id: number })[] | null | undefined): { atendido: boolean; aLaBiblioteca: boolean } {
  if (yaAtendido || !lectura) return { atendido: yaAtendido, aLaBiblioteca: false }
  return { atendido: true, aLaBiblioteca: pedidoEnLaBiblioteca(pedido, true, lectura) }
}

/** La lista de la biblioteca con el pedido del aviso primero (una sola vez, aunque también esté en la página). Pura. */
export function conElResaltado<T extends { id: number }>(items: readonly T[], resaltado: T | null | undefined): T[] {
  if (!resaltado) return [...items]
  return [resaltado, ...items.filter(i => i.id !== resaltado.id)]
}
