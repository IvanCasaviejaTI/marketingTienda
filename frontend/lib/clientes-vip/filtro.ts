// ---------------------------------------------------------------------------
// Clientes VIP, etapa 3: el filtro general (Carolina y Emilia, Fidelidad, 21/12/2026).
//
// Un filtro que aplica a todo el tablero a la vez: sucursal principal, canal principal (Salón o Ecommerce),
// estado, quintil de gasto (Q5: el 20% que más gasta) y tipo de cliente (el de la etapa 2). Sexo y edad van con
// «Acá va»: los sube Fidelidad (tarjeta #14). Queda en la URL para compartir el link
// (?mes=2026-11&canal=ecommerce&quintil=5, y vs_canal=salon para «Comparar»).
//
// Las listas cerradas y los textos son los mismos del servidor (backend/app/services/clientes_vip_filtro.py): la
// pantalla manda los valores cortos (ecommerce, en_riesgo, almacen_y_limpieza) y la sucursal por su nombre. Lo que
// devuelve /gestion/perfil y /gestion/comparar también está tipado acá. Puro: se prueba con npm run
// test:clientes-vip (filtro.test.ts).
// ---------------------------------------------------------------------------
import { mesLargo, numero } from './tipos'

export const DIMENSIONES = ['sucursal', 'canal', 'estado', 'quintil', 'tipo'] as const
export type Dimension = (typeof DIMENSIONES)[number]

export const CANALES = { salon: 'Salón', ecommerce: 'Ecommerce' } as const
export type Canal = keyof typeof CANALES

/** Los estados, con su valor corto (el del link) y su nombre (el de la lista de clientes). */
export const ESTADOS: Record<string, string> = {
  creciendo: 'Creciendo', estable: 'Estable', nuevo: 'Nuevo', bajando: 'Bajando', en_riesgo: 'En riesgo', perdido: 'Perdido',
}

/** Los tipos de cliente de la etapa 2 (por lo que compra), con su valor corto. */
export const TIPOS: Record<string, string> = {
  frescos: 'Frescos', rotiseria: 'Rotisería', almacen_y_limpieza: 'Almacén y limpieza',
  electro_y_no_alimentos: 'Electro y no alimentos', mixto: 'Mixto', sin_compras: 'Sin compras',
}

/** Del más alto al más bajo: Q5 es el 20% que más gasta. */
export const QUINTILES = [5, 4, 3, 2, 1] as const

/** El largo máximo de una sucursal en el link (el mismo tope del servidor). */
export const MAX_SUCURSAL = 80

export type Filtro = {
  sucursal: string | null; canal: Canal | null; estado: string | null; quintil: number | null; tipo: string | null
}

export const SIN_FILTRO: Filtro = { sucursal: null, canal: null, estado: null, quintil: null, tipo: null }

/** Lo que el servidor dice del filtro en cada respuesta: el texto y sobre cuántos clientes se calcula. */
export type InfoDelFiltro = {
  clave: string; parametros?: Record<string, string>; texto: string; mes_del_perfil: string
  clientes: number; de: number; sobre: string
  /** En un mes viejo: el grupo es de cómo estaban ese mes, pero el estado de la lista y de la ficha es el de hoy. */
  aviso?: string | null
}

// ---------------------------------------------------------------------------
// Leer y escribir el filtro (la URL y los parámetros de la API)
// ---------------------------------------------------------------------------

/** El valor corto de un texto, como `_slug` del servidor: sin tildes, en minúsculas y con «_» entre palabras
 *  («En riesgo» → en_riesgo, «Almacén y limpieza» → almacen_y_limpieza). Pura. */
export function corto(texto: string): string {
  return texto.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')
}

/** La clave de una sucursal, como `clave_de_nombre` del servidor: «Atlántico», «ATLANTICO» y «Atlantico » son la
 *  misma. Pura. */
export function claveDeSucursal(nombre: string): string {
  const simple = nombre.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().split(/\s+/).filter(Boolean).join(' ')
  return /[a-z0-9]/.test(simple) ? simple : nombre
}

type Parametros = { get(nombre: string): string | null }

/** El filtro de la URL (o de otros parámetros), con `prefijo` («vs_» para el grupo B de «Comparar»). Lo que no
 *  existe se ignora (el link viejo o mal copiado no rompe la pantalla: queda sin ese corte). Pura. */
export function leerFiltro(params: Parametros, prefijo = ''): Filtro {
  const valor = (nombre: string) => {
    const x = params.get(prefijo + nombre)
    return x === null ? null : x.trim() || null
  }
  const sucursal = valor('sucursal')
  const canal = valor('canal')
  const estado = valor('estado')
  const quintil = valor('quintil')
  const tipo = valor('tipo')
  const q = quintil ? Number(quintil.toUpperCase().replace(/^Q/, '')) : NaN
  const c = canal ? corto(canal) : null
  const e = estado ? corto(estado) : null
  const t = tipo ? corto(tipo) : null
  return {
    sucursal: sucursal && sucursal.length <= MAX_SUCURSAL ? sucursal.split(/\s+/).join(' ') : null,
    canal: c && c in CANALES ? (c as Canal) : null,
    estado: e && e in ESTADOS ? e : null,
    quintil: Number.isInteger(q) && (QUINTILES as readonly number[]).includes(q) ? q : null,
    tipo: t && t in TIPOS ? t : null,
  }
}

export function esVacio(f: Filtro): boolean {
  return DIMENSIONES.every((d) => f[d] === null)
}

/** Cuántos cortes tiene el filtro. Pura. */
export function cortes(f: Filtro): number {
  return DIMENSIONES.filter((d) => f[d] !== null).length
}

/** La sucursal junto con otro corte: la etapa 2 (productos, categorías por tipo) no se puede filtrar así. Pura. */
export function sucursalYOtro(f: Filtro): boolean {
  return f.sucursal !== null && cortes(f) > 1
}

/** La clave canónica, como `Filtro.clave` del servidor: «canal=ecommerce;quintil=5», en orden de dimensión y con la
 *  sucursal por su clave. Vacía sin filtro. La pantalla la usa para saber qué informe es de qué filtro. Pura. */
export function claveDelFiltro(f: Filtro): string {
  return [...DIMENSIONES].sort()
    .filter((d) => f[d] !== null)
    .map((d) => `${d}=${d === 'sucursal' ? claveDeSucursal(String(f.sucursal)) : String(f[d])}`)
    .join(';')
}

/** Los parámetros del filtro, para la API y para el link (con `prefijo` para el grupo B). Sin los vacíos. Pura. */
export function aParametros(f: Filtro, prefijo = ''): Record<string, string> {
  const salida: Record<string, string> = {}
  for (const d of DIMENSIONES) if (f[d] !== null) salida[prefijo + d] = String(f[d])
  return salida
}

/** Si el link trae un grupo B elegido (`vs=1` o algún corte con «vs_»). Pura. */
export function hayGrupoB(params: Parametros): boolean {
  return params.get('vs') !== null || DIMENSIONES.some((d) => params.get(`vs_${d}`) !== null)
}

/** El link nuevo (lo que va después de «?») a partir del actual: cambia el mes, el filtro (A) y el grupo B, y deja
 *  lo demás como estaba. `b: null` saca el grupo B elegido (vuelve al de siempre). Siempre en el mismo orden, así
 *  el mismo filtro da el mismo link. Pura. */
export function nuevaBusqueda(actual: string, cambios: { mes?: string | null; a?: Filtro; b?: Filtro | null }): string {
  const p = new URLSearchParams(actual)
  const salida = new URLSearchParams()
  const propios = new Set(['mes', 'vs', ...DIMENSIONES, ...DIMENSIONES.map((d) => `vs_${d}`)])
  const mes = cambios.mes !== undefined ? cambios.mes : p.get('mes')
  if (mes) salida.set('mes', mes)
  const a = cambios.a !== undefined ? cambios.a : leerFiltro(p)
  for (const [k, v] of Object.entries(aParametros(a))) salida.set(k, v)
  const b = cambios.b !== undefined ? cambios.b : (hayGrupoB(p) ? leerFiltro(p, 'vs_') : null)
  if (b) {
    salida.set('vs', '1')
    for (const [k, v] of Object.entries(aParametros(b, 'vs_'))) salida.set(k, v)
  }
  // Lo que no es del filtro (otra cosa que alguien sume al link) queda al final, como estaba.
  p.forEach((v, k) => { if (!propios.has(k)) salida.append(k, v) })
  return salida.toString()
}

/** El mes del link, si tiene la forma AAAA-MM (si no, null: el último). Pura. */
export function mesDelLink(texto: string | null): string | null {
  return texto && /^\d{4}-(0[1-9]|1[0-2])$/.test(texto) ? texto : null
}

// ---------------------------------------------------------------------------
// Los textos
// ---------------------------------------------------------------------------

/** «Q5 (el 20% que más gasta)», «Q1 (el 20% que menos gasta)», «Q3». Pura. */
export function quintilEnPalabras(q: number): string {
  return `Q${q}${q === 5 ? ' (el 20% que más gasta)' : q === 1 ? ' (el 20% que menos gasta)' : ''}`
}

/** El filtro en palabras, como `texto` del servidor: «Ecommerce · Q5 (el 20% que más gasta) · En riesgo · Carrasco ·
 *  Frescos». Con `sucursales` (las del perfil del mes), la sucursal con su nombre como viene. Pura. */
export function textoDelFiltro(f: Filtro, sucursales: string[] = []): string {
  const partes: string[] = []
  if (f.canal) partes.push(CANALES[f.canal])
  if (f.quintil) partes.push(quintilEnPalabras(f.quintil))
  if (f.estado) partes.push(ESTADOS[f.estado] ?? f.estado)
  if (f.sucursal) {
    const k = claveDeSucursal(f.sucursal)
    partes.push(sucursales.find((s) => claveDeSucursal(s) === k) ?? f.sucursal)
  }
  if (f.tipo) partes.push(TIPOS[f.tipo] ?? f.tipo)
  return partes.join(' · ') || 'Todos los clientes VIP'
}

/** «Sobre N de M clientes VIP (x%), como estaban en <mes>»; sin filtro, «Sobre los M clientes VIP». El mismo texto
 *  que `sobre_cuantos` del servidor (la pantalla usa el del servidor; este es para mientras llega). Pura. */
export function sobreCuantos(n: number, total: number, mes: string | null, filtrado = true): string {
  if (!filtrado) return `Sobre los ${numero(total)} clientes VIP`
  const pct = total ? numero((100 * n) / total, 1) : '0'
  return `Sobre ${numero(n)} de ${numero(total)} clientes VIP (${pct}%)${mes ? `, como estaban en ${mesLargo(mes)}` : ''}`
}

/** El grupo B por defecto de «Comparar»: el contrario del primer corte (Ecommerce contra Salón, con los demás cortes
 *  iguales). Si A no tiene canal, B son todos los VIP (el grupo contra el total). Pura. */
export function grupoBPorDefecto(a: Filtro): Filtro {
  if (a.canal) return { ...a, canal: a.canal === 'ecommerce' ? 'salon' : 'ecommerce' }
  if (esVacio(a)) return { ...SIN_FILTRO, canal: 'salon' }
  return SIN_FILTRO
}

/** El filtro que deja Valentina en el chat (etapa 3: con sucursal, canal, estado, quintil y tipo; un servidor de
 *  antes manda solo el segmento, que es el estado). Lo que no existe queda afuera. Pura. */
export function filtroDeValentina(v: {
  segmento?: string | null; sucursal?: string | null; canal?: string | null; estado?: string | null
  quintil?: number | string | null; tipo?: string | null
}): Filtro {
  const texto = (x: unknown) => (x === null || x === undefined ? null : String(x))
  return leerFiltro({
    get: (k: string) => {
      if (k === 'estado') return texto(v.estado) ?? texto(v.segmento)
      if (k === 'sucursal' || k === 'canal' || k === 'quintil' || k === 'tipo') return texto(v[k])
      return null
    },
  })
}

// ---------------------------------------------------------------------------
// Lo que devuelven /gestion/perfil y /gestion/comparar
// ---------------------------------------------------------------------------

export type ValorDelReparto = { valor: string; clientes: number; pct: number | null; venta_12m: number }

/** Cómo se reparte el grupo en una dimensión: sobre cuántos hay dato y cada valor. O el «Acá va» si falta. */
export type Reparto =
  | { con_dato: number; de: number; sin_dato: { etiqueta: string; clientes: number }; valores: ValorDelReparto[] }
  | { aca_va: string }

export function esAcaVa(r: Reparto | null | undefined): r is { aca_va: string } {
  return !!r && (r as { aca_va?: string }).aca_va !== undefined
}

export type PerfilVip = {
  mes: string; ultimo_mes: string; filtro: InfoDelFiltro; sucursales: string[]; hay_canal: boolean
  perfil: {
    clientes: number; sucursal: Reparto; canal: Reparto; quintil: Reparto; tipo: Reparto; estado: Reparto
    sexo: Reparto; edad: Reparto
  }
  definiciones: Record<string, string>
}

export type Medida = { ahora: number | null; antes: number | null; variacion: number | null }
export type RiesgoDelGrupo = { pct: number; clientes: number; de: number }

export type LadoComparado = {
  clientes_del_grupo: number
  venta: Medida; clientes: Medida; frecuencia: Medida; ticket: Medida
  riesgo: {
    ahora: RiesgoDelGrupo | null; antes: RiesgoDelGrupo | null; puntos: number | null
    valentina: { probabilidad_promedio: number | null; alto_riesgo: number; con_analisis: number; es_estimacion: boolean }
  }
  venta_esperada: { total: number; clientes: number; es_estimacion: boolean } | null
}

export type ComparacionDeGrupos = {
  mes: string; anterior: string; factor_dias: number
  lados: { A: LadoComparado; B: LadoComparado }
  a: InfoDelFiltro; b: InfoDelFiltro
  comparten: number; aviso_comparten: string | null; riesgo_antes_disponible: boolean
  definiciones: Record<string, string>
}

/** El ancho de cada barra del Perfil (en % del valor más grande), para que la más grande llene la fila. Pura. */
export function anchos(valores: number[]): number[] {
  const max = Math.max(0, ...valores)
  return valores.map((v) => (max > 0 ? (100 * Math.max(0, v)) / max : 0))
}

/** Los indicadores del mes de un grupo, armados con la serie del informe filtrado (venta, margen, clientes y
 *  compras de cada mes): el ticket es la venta sobre las compras y la frecuencia, las compras sobre los clientes que
 *  compraron. Lo que la serie no trae (unidades, canal, marca propia) va en cero: los indicadores no lo usan. Pura. */
export function indicadoresDeLaSerie(serie: { mes: string; venta: number; margen: number; clientes: number; tickets: number }[]) {
  return serie.map((s) => ({
    mes: s.mes, venta: s.venta, margen: s.margen, clientes: s.clientes, tickets: s.tickets, unidades: 0,
    venta_ecommerce: 0, venta_smart: 0, venta_marca_propia: 0,
    ticket_promedio: s.tickets ? s.venta / s.tickets : 0, frecuencia: s.clientes ? s.tickets / s.clientes : 0,
  }))
}
