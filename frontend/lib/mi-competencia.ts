// ---------------------------------------------------------------------------
// Mi competencia (Ivan, 15/12/2026): la página de cada comercial. Lo que se
// puede decir sin pantalla (puro, para probarlo): cómo se dice por qué se
// muestra una campaña, qué tan fuerte es, las fechas, los precios y el perfil.
// El servidor: backend/app/services/mi_competencia.py.
// ---------------------------------------------------------------------------

// ── Lo que viaja con la API (lib/api.ts: miCompetenciaApi) ─────────────────

/** Una acción planificada: qué sección, desde y hasta cuándo. */
export interface FocoComercial {
  seccion: string;
  desde: string;
  hasta: string;
  detalle: string;
  /** La acción del calendario con la que va (15/12/2026): sus fechas siguen a las de la acción. */
  accion_id?: string;
}

/** Una acción del calendario comercial, para sumarla como propia. */
export interface AccionDelCalendario {
  id: string;
  nombre: string;
  /** El tipo de acción («MEGA EVENTO»). */
  tipo: string;
  desde: string;
  hasta: string;
}

/** Lo que sigue un comercial y lo que le contó al Escuadrón. */
export interface PerfilComercial {
  quien_soy: string;
  /** Secciones de Tienda («Almacén») o subsecciones («Almacén > Copetín»). */
  secciones: string[];
  /** Vacío = todas. */
  cadenas: string[];
  marcas: string[];
  planificacion: string;
  foco: FocoComercial[];
  reacciones: Record<string, "mas" | "no">;
}

/** Por qué le importa una campaña. */
export interface RazonDeCampana {
  tipo: "seccion" | "marca" | "foco" | "general" | "mas";
  valor: string;
  seccion?: string;
  desde?: string;
  hasta?: string;
}

export type NivelDeFuerza = "fuerte" | "media" | "suave";

export interface ProductoDeCampana {
  nombre: string | null;
  marca: string | null;
  moneda: string | null;
  precio: number | null;
  precio_antes: number | null;
  link: string | null;
}

/** Una campaña de la competencia, como la ve el comercial. */
export interface CampanaDelComercial {
  clave: string;
  cadena: string;
  promo: string;
  tipo: string;
  dias: string;
  medio_condicion: string;
  desde: string;
  hasta: string;
  vigencia: string;
  posicion: string;
  /** Dónde la vimos (la portada de la cadena, la página de las bases). */
  fuente: string;
  /** A dónde lleva al tocarla en la página de la cadena (el listado de la promo), o vacío. */
  link: string;
  secciones: string[];
  subsecciones: string[];
  /** De dónde salió la sección: «productos», «la cadena», «el texto», «la marca», «Valentina»… */
  seccion_por: string;
  fuerza: { nivel: NivelDeFuerza; puntos: number; por_que: string };
  /** La huella del banner, si está guardado (se pide a la API). */
  banner: string | null;
  nueva: boolean;
  productos_total: number;
  productos: ProductoDeCampana[];
  por_que: RazonDeCampana[];
  reaccion: "mas" | "no" | null;
  puntaje: number;
}

/** Una de las que quedaron fuera de su filtro (lo mínimo). */
export type CampanaFuera = Pick<CampanaDelComercial, "clave" | "cadena" | "promo" | "secciones" | "fuerza" | "hasta" | "banner">;

export interface MiCompetencia {
  nombre: string;
  es_ejemplo: boolean;
  es_comercial: boolean;
  perfil: PerfilComercial;
  fecha: string | null;
  sin_corrida: boolean;
  generado?: string | null;
  campanas: CampanaDelComercial[];
  ocultas: number;
  fuera_de_tu_filtro: { total: number; por_seccion: { seccion: string; n: number }[]; campanas: CampanaFuera[] };
}

export interface OpcionesDeMiCompetencia {
  secciones: string[];
  subsecciones: string[];
  cadenas: string[];
}

// ── Lo puro ──────────────────────────────────────────────────────────────────

/** Cómo se escribe una subsección: «Almacén > Copetín». */
export const SEPARADOR = ' > '

/** «Almacén > Copetín» → «Copetín (Almacén)»; una sección entera queda igual. */
export function seccionDicha(s: string): string {
  const i = s.indexOf(SEPARADOR)
  if (i < 0) return s
  return `${s.slice(i + SEPARADOR.length)} (${s.slice(0, i)})`
}

/** La sección de arriba de una subsección («Almacén > Copetín» → «Almacén»). */
export function seccionDe(s: string): string {
  const i = s.indexOf(SEPARADOR)
  return i < 0 ? s : s.slice(0, i)
}

/** «2026-12-21» → «21/12». Vacío si no es una fecha. */
export function diaCorto(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? '')
  return m ? `${m[3]}/${m[2]}` : ''
}

/**
 * Las columnas de las semanas de la tabla de cadenas, de la más nueva a la más
 * vieja (como la tabla de productos), con el índice de cada una en `semanas`
 * (que llega de la más vieja a la más nueva). En el celular la más nueva es la
 * que se ve sin deslizar (QA del 31/12/2026, a 390 px).
 */
export function semanasDeLaMasNueva(semanas: string[]): { fecha: string; i: number }[] {
  return semanas.map((fecha, i) => ({ fecha, i })).reverse()
}

/** Cuántos días faltan para `hasta` desde `hoy` (0 = termina hoy; negativo = ya terminó), o null. */
export function diasQueFaltan(hasta: string | null | undefined, hoy: string): number | null {
  if (!diaCorto(hasta) || !hasta) return null
  const a = Date.parse(`${hasta.slice(0, 10)}T00:00:00Z`)
  const b = Date.parse(`${hoy.slice(0, 10)}T00:00:00Z`)
  if (Number.isNaN(a) || Number.isNaN(b)) return null
  return Math.round((a - b) / 86_400_000)
}

/** «$ 1.299» / «US$ 12,50»: como se escriben los precios en Uruguay. */
export function precioDicho(moneda: string | null | undefined, precio: number | null | undefined): string {
  if (precio == null || !Number.isFinite(precio)) return ''
  const entero = Number.isInteger(precio)
  const numero = precio.toLocaleString('es-UY', { minimumFractionDigits: entero ? 0 : 2, maximumFractionDigits: 2 })
  const signo = (moneda || '$').trim()
  return `${signo} ${numero}`
}

/** El descuento entre el precio de antes y el de ahora, redondeado («-25%»), o vacío. */
export function descuentoDicho(precio: number | null | undefined, antes: number | null | undefined): string {
  if (precio == null || antes == null || !(antes > precio) || precio <= 0) return ''
  const pct = Math.round((1 - precio / antes) * 100)
  return pct >= 1 ? `-${pct}%` : ''
}

/** Si el perfil todavía no dice nada (para invitar a armarlo). */
export function perfilVacio(p: PerfilComercial | null | undefined): boolean {
  if (!p) return true
  return !p.quien_soy.trim() && !p.secciones.length && !p.marcas.length && !p.foco.length && !p.cadenas.length
}

/**
 * Si de las secciones que sigue hoy no hubo nada (H-160: una comercial de
 * Perfumería veía dos campañas generales sin que nadie le dijera que de lo
 * suyo no había). `falta`: siguió secciones, hay campañas y ninguna es de sus
 * secciones ni de un foco suyo. `todasGenerales`: las que ve son solo
 * generales (para toda la tienda). Va con todas las campañas, no las de una
 * cadena elegida: el aviso habla del día, no del filtro. `ocultas`: las que
 * marcó «No me interesa» (el servidor no las manda y no dice de qué son): si
 * hay alguna, no se dice que no hubo nada, porque puede ser justo la suya.
 * Una «general» tiene que decir `general`: una que solo trae `mas` (marcó «Más
 * de esto» y después cambió el perfil) no es para toda la tienda.
 */
export function sinTusSecciones(
  perfil: Pick<PerfilComercial, 'secciones'> | null | undefined,
  campanas: Pick<CampanaDelComercial, 'por_que'>[],
  ocultas = 0,
): { falta: boolean; todasGenerales: boolean } {
  if (!perfil || !perfil.secciones.length || !campanas.length || ocultas > 0) return { falta: false, todasGenerales: false }
  const deLoSuyo = campanas.some((c) => c.por_que.some((r) => r.tipo === 'seccion' || r.tipo === 'foco'))
  if (deLoSuyo) return { falta: false, todasGenerales: false }
  const todasGenerales = campanas.every((c) =>
    c.por_que.some((r) => r.tipo === 'general') && c.por_que.every((r) => r.tipo === 'general' || r.tipo === 'mas'))
  return { falta: true, todasGenerales }
}

/** Agrega sin repetir (sin importar mayúsculas), con tope. Pura. */
export function sumar(lista: string[], nuevos: string[], tope = 30): string[] {
  const out = [...lista]
  const ya = new Set(out.map(x => x.toLocaleLowerCase('es')))
  for (const n of nuevos) {
    const t = n.trim().replace(/\s+/g, ' ')
    if (!t || ya.has(t.toLocaleLowerCase('es'))) continue
    ya.add(t.toLocaleLowerCase('es'))
    out.push(t)
  }
  return out.slice(0, tope)
}

/** Las subsecciones que coinciden con lo que se escribe (sin tildes), sin las ya elegidas. */
export function buscarSecciones(todas: string[], texto: string, elegidas: string[], tope = 8): string[] {
  const sin = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  const q = sin(texto.trim())
  if (!q) return []
  const ya = new Set(elegidas)
  return todas.filter(s => !ya.has(s) && sin(s).includes(q)).slice(0, tope)
}

/** Un foco que se puede guardar: sección, fechas en orden y no más de 120 días. */
/** Una acción del calendario, como acción propia: la sección la elige el comercial; las fechas y el
 *  nombre salen de la acción (hasta 120 días, lo que dura un foco). Pura. */
export function focoDeAccion(a: AccionDelCalendario): FocoComercial {
  const desde = a.desde
  const tope = new Date(`${desde}T12:00:00Z`)
  tope.setUTCDate(tope.getUTCDate() + 120)
  const hasta = a.hasta < tope.toISOString().slice(0, 10) ? a.hasta : tope.toISOString().slice(0, 10)
  return { seccion: '', desde, hasta, detalle: a.nombre.slice(0, 160), accion_id: a.id }
}

export function focoValido(f: FocoComercial): boolean {
  if (!f.seccion.trim()) return false
  const d = Date.parse(`${f.desde}T00:00:00Z`)
  const h = Date.parse(`${f.hasta}T00:00:00Z`)
  if (Number.isNaN(d) || Number.isNaN(h) || h < d) return false
  return (h - d) / 86_400_000 <= 120
}

// ── La página: el tablero de arriba y los carruseles (Ivan, 15/12/2026) ─────

/** Lo que se puede tocar arriba para ver solo eso. */
export type Filtro = 'todas' | 'nuevas' | 'fuertes' | 'pronto'

/** «Termina pronto»: hoy o en los próximos 3 días. */
export const DIAS_PRONTO = 3

export function terminaPronto(c: Pick<CampanaDelComercial, 'hasta'>, hoy: string): boolean {
  const f = diasQueFaltan(c.hasta, hoy)
  return f !== null && f >= 0 && f <= DIAS_PRONTO
}

export function filtrar(campanas: CampanaDelComercial[], filtro: Filtro, hoy: string): CampanaDelComercial[] {
  switch (filtro) {
    case 'nuevas': return campanas.filter(c => c.nueva)
    case 'fuertes': return campanas.filter(c => c.fuerza.nivel === 'fuerte')
    case 'pronto': return campanas.filter(c => terminaPronto(c, hoy))
    default: return campanas
  }
}

/** Cómo se ordenan las tarjetas (Ivan, 15/12/2026: «otro filtro para ordenar desde lo más fuerte»). */
export type Orden = 'importancia' | 'fuerza' | 'vencen'

/**
 * Las campañas en el orden pedido. «importancia» es el del servidor (lo suyo
 * primero y, dentro de eso, lo más fuerte); «fuerza», de la más fuerte a la
 * más suave; «vencen», las que terminan antes primero (sin fecha, al final).
 * Ante un empate queda el orden del servidor. Pura.
 */
export function ordenar(campanas: CampanaDelComercial[], orden: Orden): CampanaDelComercial[] {
  if (orden === 'importancia') return campanas
  const clave = (c: CampanaDelComercial): number | string =>
    orden === 'fuerza' ? -c.fuerza.puntos : (diaCorto(c.hasta) ? c.hasta.slice(0, 10) : '9999-99-99')
  return campanas
    .map((c, i) => ({ c, i, k: clave(c) }))
    .sort((a, b) => (a.k < b.k ? -1 : a.k > b.k ? 1 : a.i - b.i))
    .map(x => x.c)
}

/** La rebaja más grande de un producto, con su campaña. */
export interface MayorRebaja { pct: number; producto: string; cadena: string; clave: string }

export interface ResumenDelDia {
  total: number
  nuevas: number
  fuertes: number
  pronto: number
  porCadena: { nombre: string; n: number }[]
  porSeccion: { nombre: string; n: number }[]
  mayorRebaja: MayorRebaja | null
}

function contar(nombres: string[]): { nombre: string; n: number }[] {
  const n = new Map<string, number>()
  for (const x of nombres) n.set(x, (n.get(x) ?? 0) + 1)
  return [...n.entries()].map(([nombre, k]) => ({ nombre, n: k }))
    .sort((a, b) => b.n - a.n || a.nombre.localeCompare(b.nombre, 'es'))
}

/** Las cifras del tablero de arriba. Pura. */
export function resumenDelDia(campanas: CampanaDelComercial[], hoy: string): ResumenDelDia {
  let mayorRebaja: MayorRebaja | null = null
  for (const c of campanas) {
    for (const p of c.productos) {
      if (p.precio == null || p.precio_antes == null || !(p.precio_antes > p.precio) || p.precio <= 0) continue
      const pct = Math.round((1 - p.precio / p.precio_antes) * 100)
      if (pct >= 1 && pct < 100 && (!mayorRebaja || pct > mayorRebaja.pct)) {
        mayorRebaja = { pct, producto: p.nombre || '', cadena: c.cadena, clave: c.clave }
      }
    }
  }
  return {
    total: campanas.length,
    nuevas: campanas.filter(c => c.nueva).length,
    fuertes: campanas.filter(c => c.fuerza.nivel === 'fuerte').length,
    pronto: campanas.filter(c => terminaPronto(c, hoy)).length,
    porCadena: contar(campanas.map(c => c.cadena || 'Sin cadena')),
    // Una campaña cuenta una vez por sección, aunque toque dos subsecciones de la misma.
    porSeccion: contar(campanas.flatMap(c => [...new Set((c.secciones.length ? c.secciones : ['Sin sección']).map(seccionDe))])),
    mayorRebaja,
  }
}

/** Una fila del carrusel por cadena, en el orden en que aparece su campaña más importante. Pura. */
export function porCadena(campanas: CampanaDelComercial[]): { cadena: string; campanas: CampanaDelComercial[] }[] {
  const filas = new Map<string, CampanaDelComercial[]>()
  for (const c of campanas) {
    const fila = filas.get(c.cadena)
    if (fila) fila.push(c)
    else filas.set(c.cadena, [c])
  }
  return [...filas.entries()].map(([cadena, lista]) => ({ cadena, campanas: lista }))
}

/** Si casi todas las letras de un texto son mayúsculas («BASES Y CONDICIONES»). */
function gritado(texto: string): boolean {
  const letras = texto.replace(/[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/g, '')
  if (letras.length < 6) return false
  const mayus = letras.replace(/[^A-ZÁÉÍÓÚÜÑ]/g, '').length
  return mayus / letras.length > 0.8
}

/** «BASES Y CONDICIONES» → «Bases y condiciones». */
function enMinuscula(texto: string): string {
  const bajo = texto.toLocaleLowerCase('es')
  return bajo.charAt(0).toLocaleUpperCase('es') + bajo.slice(1)
}

/** Hasta dónde se lee un título en la tarjeta. */
export const LARGO_TITULO = 140

/**
 * El título que se lee en la tarjeta. Saca la marca de dónde salió
 * («[Banner] …» → etiqueta «Banner»); si es el texto legal entero (las bases
 * de un sorteo), se queda con lo de antes de los dos puntos; y si está todo en
 * mayúsculas, lo baja. `completo` dice si se cortó algo. Pura.
 */
export function tituloDe(promo: string): { titulo: string; etiqueta: string | null; completo: boolean } {
  let texto = (promo || '').replace(/\s+/g, ' ').trim()
  let etiqueta: string | null = null
  const m = /^\[([^\]]{1,30})\]\s*/.exec(texto)
  if (m) { etiqueta = m[1].trim(); texto = texto.slice(m[0].length) }
  let completo = true
  if (texto.length > LARGO_TITULO) {
    const dos = texto.indexOf(':')
    if (dos >= 12 && dos <= 90) { texto = texto.slice(0, dos).trim(); completo = false }
  }
  if (gritado(texto)) texto = enMinuscula(texto)
  if (texto.length > LARGO_TITULO) {
    const corte = texto.lastIndexOf(' ', LARGO_TITULO)
    texto = `${texto.slice(0, corte > 60 ? corte : LARGO_TITULO).replace(/[\s,;:.–-]+$/, '')}…`
    completo = false
  }
  return { titulo: texto, etiqueta, completo }
}

/**
 * La cifra que se ve grande en la portada de una campaña sin banner: el
 * descuento («40%»), el «2x1», las cuotas, el precio o el sorteo. Null si no
 * dice ninguna. Pura.
 */
export function cifraDe(...textos: string[]): string | null {
  const t = textos.filter(Boolean).join(' ')
  const pcts = [...t.matchAll(/(\d{1,2})\s?%/g)].map(x => Number(x[1])).filter(n => n > 0)
  if (pcts.length) return `${Math.max(...pcts)}%`
  const nxm = /\b(\d)\s?[xX]\s?(\d)\b/.exec(t)
  if (nxm) return `${nxm[1]}x${nxm[2]}`
  const cuotas = /(\d{1,2})\s?cuotas/i.exec(t)
  if (cuotas) return `${cuotas[1]} cuotas`
  const precio = /(U\$S|US\$|\$)\s?(\d{1,3}(?:\.\d{3})+|\d{2,6})(?:,\d+)?/.exec(t)
  if (precio) return `${precio[1] === '$' ? '$' : 'US$'} ${precio[2]}`
  if (/sorteo/i.test(t)) return 'Sorteo'
  if (/env[ií]o gratis/i.test(t)) return 'Envío gratis'
  return null
}

/**
 * El color de la portada de cada cadena: siempre el mismo para la misma
 * cadena (sale de su nombre), para reconocerla de un vistazo. Pura.
 */
export const TONOS_DE_PORTADA = [
  'bg-sky-100 text-sky-950 dark:bg-sky-500/15 dark:text-sky-100',
  'bg-amber-100 text-amber-950 dark:bg-amber-500/15 dark:text-amber-100',
  'bg-emerald-100 text-emerald-950 dark:bg-emerald-500/15 dark:text-emerald-100',
  'bg-rose-100 text-rose-950 dark:bg-rose-500/15 dark:text-rose-100',
  'bg-violet-100 text-violet-950 dark:bg-violet-500/15 dark:text-violet-100',
  'bg-teal-100 text-teal-950 dark:bg-teal-500/15 dark:text-teal-100',
  'bg-orange-100 text-orange-950 dark:bg-orange-500/15 dark:text-orange-100',
  'bg-slate-200 text-slate-900 dark:bg-slate-700/60 dark:text-slate-100',
] as const

export function tonoDe(cadena: string): string {
  let h = 0
  for (const ch of cadena) h = (h * 31 + ch.codePointAt(0)!) >>> 0
  return TONOS_DE_PORTADA[h % TONOS_DE_PORTADA.length]
}

/** «Carrusel principal 1/8; Cinta» → «Carrusel principal, lugar 1 de 8 · Cinta». */
export function dondeDicho(posicion: string): string {
  return (posicion || '').split(';').map(p => p.trim()).filter(Boolean)
    .map(p => p.replace(/^(.*?)\s+(\d+)\/(\d+)$/, '$1, lugar $2 de $3'))
    .join(' · ')
}

// ── Los precios de tu sección, por cadena, cada semana ──────────────────────
// Pizarra del Escuadrón, tarjetas 3 y 4: del catálogo de la competencia que arma
// el scrapeo de los lunes (backend/app/services/catalogo_competencia.py).

/** Lo de una cadena en una sección, una semana. Lo que compara con la anterior va en null si no hay anterior. */
export interface SemanaDeCadena {
  productos: number;
  con_precio: number;
  sin_stock: number;
  comparados: number | null;
  subieron: number | null;
  bajaron: number | null;
  /** Cuánto cambiaron en promedio los precios de los mismos productos (0,012 = +1,2 %). */
  variacion: number | null;
  nuevos: number | null;
}

/** Lo que se puso al día a mitad de semana de una sección de una cadena. */
export interface PuestaAlDia {
  hecho: string;
  pedidos: number;
  con_precio: number;
  no_aparecen: number;
}

export interface CadenaDeLaSeccion {
  cadena: string;
  /** La sucursal de la que es el precio (en las que tienen sucursales), o vacío. */
  sucursal: string;
  es_tuya: boolean;
  /** Una por semana, en el orden de `semanas`; null si esa semana no tuvo esta sección. */
  semanas: (SemanaDeCadena | null)[];
  al_dia: PuestaAlDia | null;
  /** Cómo se pone al día a mitad de semana; null: solo los lunes. */
  se_pone_al_dia: "codigo" | "link" | null;
}

export interface PuestaEnCurso {
  seccion: string;
  cadena: string;
  inicio: string;
  metodo: "codigo" | "link" | null;
}

export interface UltimaPuestaAlDia {
  seccion: string;
  cadena: string;
  fin: string;
  ok?: boolean;
  error?: string;
  pedidos?: number | null;
  con_precio?: number | null;
  no_aparecen?: number | null;
  sin_respuesta?: number | null;
  quedaron?: number | null;
}

export interface PreciosDeLaSeccion {
  seccion: string;
  fecha: string | null;
  semanas: string[];
  cadenas: CadenaDeLaSeccion[];
  sin_catalogo: boolean;
  en_curso: PuestaEnCurso | null;
  ultimo: UltimaPuestaAlDia | null;
  /** Las secciones (o subsecciones) que sigue la persona. */
  tuyas: string[];
  puede_poner_al_dia: boolean;
}

export interface ProductoDeLaSeccion {
  codigo: string;
  nombre: string;
  marca: string;
  subseccion: string;
  moneda: string;
  /** El precio de cada semana, de la más nueva a la más vieja (como `semanas`). */
  precios: (number | null)[];
  precio_lista: number | null;
  disponible: string;
  link: string;
  /** Contra la semana anterior (0,1 = subió 10 %), o null. */
  cambio: number | null;
  al_dia: { precio: number | null; precio_lista: number | null; moneda: string | null; disponible: string; hecho: string } | null;
}

export interface ProductosDeLaSeccion {
  fecha: string;
  /** De la más nueva a la más vieja. */
  semanas: string[];
  seccion: string;
  cadena: string;
  sucursal: string;
  total: number;
  pagina: number;
  paginas: number;
  por_pagina: number;
  productos: ProductoDeLaSeccion[];
}

export type OrdenDeProductos = 'cambio' | 'nombre' | 'precio'

/** La moneda como se escribe en Uruguay: «UYU» → «$», «USD» → «US$». */
export function signoDeMoneda(moneda: string | null | undefined): string {
  const m = (moneda || '').trim().toUpperCase()
  if (!m || m === 'UYU' || m === '$') return '$'
  if (m === 'USD' || m === 'US$' || m === 'U$S') return 'US$'
  return (moneda || '').trim()
}

/** 0,012 → «+1,2 %»; -0,005 → «-0,5 %»; casi nada → «0 %»; sin dato → «—». */
export function variacionDicha(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return '—'
  const pct = v * 100
  if (Math.abs(pct) < 0.05) return '0 %'
  const numero = Math.abs(pct).toLocaleString('es-UY', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return `${pct > 0 ? '+' : '-'}${numero} %`
}

/** Para qué lado fue: «sube», «baja», «igual» o «sin» (sin dato). */
export function haciaDonde(v: number | null | undefined): 'sube' | 'baja' | 'igual' | 'sin' {
  if (v == null || !Number.isFinite(v)) return 'sin'
  if (Math.abs(v) < 0.0005) return 'igual'
  return v > 0 ? 'sube' : 'baja'
}

/** «2026-12-30T10:20:00-03:00» → «30/12 10:20» (la hora como viene, la de Montevideo). */
export function cuandoDicho(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso ?? '')
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]}` : diaCorto(iso)
}

/** Las secciones para elegir: primero las suyas y después las demás de Tienda, sin repetir. */
export function seccionesParaElegir(tuyas: string[], todas: string[]): { tuyas: string[]; otras: string[] } {
  const propias = [...new Set(tuyas)]
  return { tuyas: propias, otras: todas.filter((s) => !propias.includes(s)) }
}
