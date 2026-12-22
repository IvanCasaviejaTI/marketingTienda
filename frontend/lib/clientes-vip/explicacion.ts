// La etapa 2 del informe de Clientes VIP (Emilia y Carolina, 21/12/2026): los productos y las subcategorías.
// Lo arma un trabajo aparte en el servidor (backend/app/services/vip_resumenes/) y la API lo sirve ya armado:
// acá están los tipos de lo que llega y lo puro que usa la pantalla (las barras de la cascada, las frases, los
// textos de «no disponible»). Sin nada de promociones (Emilia, 21/12/2026: «olvidemos toda la parte asociada
// a promociones por ahora»).
import { mesLargo, numero } from './tipos'
import { enumerar, plataConSigno, puntos } from './gestion'
import type { InfoDelFiltro } from './filtro'

// ---------------------------------------------------------------------------
// Lo que llega del servidor
// ---------------------------------------------------------------------------

/** Una tabla en columnas: las filas van como listas, en el orden de `columnas`. */
export type Tabla = { columnas: string[]; filas: unknown[][] }
export type NoDisponible = { disponible: false; motivo: string; mes?: string }

export type Comparacion = {
  disponible: true; mes: string; dias: number; factor_dias: number
  total: { venta: number; venta_comp: number; base: number; variacion: number; variacion_pct: number | null
    diferencia_con_el_total: number; parte_disponible?: boolean
    /** Lo que suman las categorías que vinieron en un solo archivo (van aparte, como en la etapa 1). */
    no_vino?: number }
  categorias: Tabla
  /** Las categorías que vinieron en uno solo de los dos archivos (falta_en: el mes de cuyo archivo faltaron): no
   *  son venta perdida ni ganada. */
  no_vino?: Tabla
  subcategorias: (Tabla & { disponible: true; fuente: 'exacta' | 'estimada'; clientes?: string | null
    sin_asignar: Tabla }) | NoDisponible
  articulos: (Tabla & { disponible: true; cobertura_pct: number | null; suman: unknown[][]; restan: unknown[][] }) | NoDisponible
  nuevos: { cantidad: number; venta: number; columnas: string[]; lista: unknown[][] } | NoDisponible
  dejados: { cantidad: number; venta_comp: number; venta_comp_por_dia: number; columnas: string[]; lista: unknown[][] } | NoDisponible
  posibles_cambios_de_codigo: [string, string][]
  tipos: Tabla & { migracion: number[][] }
}

export type Tipos = {
  disponible: boolean; meses_de_la_ventana: number; tipos: string[]; columnas: string[]; filas: unknown[][]
  estados: string[]; por_estado: { clientes: number[][]; venta: number[][] }
}

export type DejadasODescubiertas = (Tabla & { disponible: true; regla: string
  subcategorias: (Tabla & { disponible: true }) | NoDisponible }) | NoDisponible

export type Alerta = ({
  disponible: true; desde: string; serie_desde?: string; base_clientes: number | null
  subcategorias: Tabla
  articulos: (Tabla & { disponible: true; medida: string }) | NoDisponible
}) | NoDisponible

export type Donde = (Tabla & {
  disponible: true; ventanas: { '3m': boolean; '3m_antes': boolean }; motivo_ventanas: string | null
  categorias: Tabla
}) | NoDisponible

export type Reglas = {
  umbral_tipo: number; meses_regular: number; umbral_alerta: number; caida_alerta: number
  parte_minima_de_la_variacion: number; peso_no_vino?: number; grupos: Record<string, string>; palabras_grupo?: Record<string, string[]>
  sin_grupo: string[]; acciones: Record<string, string>; top_articulos?: number; top_nuevos?: number
  top_alerta?: number; parecido_codigo?: number
}

export type CalidadDelMes = {
  cobertura_articulos_pct: number | null; sin_catalogo: { articulos: number; venta: number }
  reclasificados: Record<string, number | null>; categorias_juntadas: string[][]; otras_en: string[]
  cargas_cortadas: number[]; tablas_de_distinta_carga: string[]; diferencia_con_dimension_pct: number | null
  clientes_que_entraron: number | null; clientes_que_salieron: number | null
  /** «Categoría › Subcategoría» de lo que casi todos compran y no vino en el archivo del mes. */
  alerta_no_vinieron?: string[]
}

export type Explicacion = {
  v: number; version: number; mes: string; dias: number; huella: string; calculado: string; corrida: number
  panel: { regla: string; clientes: number; excluidos: number }
  fuentes: Record<string, Record<string, number>>
  reglas: Reglas
  /** [clave, nombre, grupo] */
  categorias: [string, string, string][]
  /** [índice de la categoría, clave, nombre] */
  subcategorias: [number, string, string][]
  comparaciones: { mes_anterior: Comparacion | NoDisponible; anio_anterior: Comparacion | NoDisponible }
  tipos: Tipos; dejadas: DejadasODescubiertas; descubiertas: DejadasODescubiertas
  alerta: Alerta; donde: Donde; avisos: string[]; calidad: CalidadDelMes
  /** Con el filtro general (etapa 3): sobre cuántos clientes se calcula, y lo que no se puede filtrar (va con
   *  disponible: false y su motivo en cada bloque). */
  filtro?: InfoDelFiltro
  no_se_puede?: Record<string, string>
}

/** Lo que contesta /gestion/explicacion cuando el mes todavía no está armado. Con el filtro general, también
 *  «no_se_puede»: la sucursal junto con otro corte (el mensaje dice qué hacer). */
export type ExplicacionEnCamino = {
  estado: 'armandose' | 'esperando_turno' | 'pendiente' | 'esperando_memoria' | 'fallo' | 'sin_detalle' | 'fuera' | 'no_se_puede'
  mensaje: string
  corrida?: Corrida | null
}

export type Corrida = {
  id: number; estado: string; motivo: string; intento: number; pedida: string | null; empezo: string | null
  termino: string | null; segundos: number | null; pico_mb: number | null; error: string | null
}

export type EstadoDeLaExplicacion = {
  estado: 'al_dia' | 'armandose' | 'esperando_turno' | 'pendiente' | 'esperando_memoria' | 'fallo'; version: number
  listos: string[]; desactualizados: string[]; pendientes: string[]; sin_detalle: string[]
  corrida: Corrida | null; aviso: string | null; meses_con_informe?: number
}

export type Articulos = ({
  disponible: true; mes: string; comparacion: string; factor_dias: number; fuente: string
  categoria: { clave: string; nombre: string }; subcategoria: { clave: string; nombre: string } | null
  base_puntos: number | null; columnas: string[]; suman: unknown[][]; restan: unknown[][]
  resto: { articulos: number; venta: number; venta_comp_por_dia: number; aporte: number }
  total: { articulos: number; venta: number; venta_comp_por_dia: number; aporte: number }
}) | NoDisponible

export type DondeProductos = ({
  disponible: true; mes: string; ventanas: { '3m': boolean; '3m_antes': boolean }; motivo_ventanas: string | null
  columnas: string[]; filas: unknown[][]; resto: { articulos: number; venta_mes: number }
}) | NoDisponible

export type Contra = 'anio_anterior' | 'mes_anterior'

export function esInforme(x: Explicacion | ExplicacionEnCamino | null | undefined): x is Explicacion {
  return !!x && (x as Explicacion).comparaciones !== undefined
}

export function disponible<T extends object>(x: T | NoDisponible | null | undefined): x is T {
  return !!x && (x as { disponible?: boolean }).disponible !== false
}

/** Las filas de una tabla como objetos (fila.columna). */
export function filas<T = Record<string, unknown>>(t: { columnas: string[]; filas?: unknown[][]; lista?: unknown[][] },
  cuales?: unknown[][]): T[] {
  const lista = cuales ?? t.filas ?? t.lista ?? []
  return lista.map((f) => Object.fromEntries(t.columnas.map((c, i) => [c, f[i]])) as T)
}

// ---------------------------------------------------------------------------
// Nombres
// ---------------------------------------------------------------------------

/** La clave de un nombre de categoría o subcategoría: «=» por «-», sin acentos, en mayúsculas y con un solo espacio
 *  entre palabras. La misma regla que `clave` en backend/app/services/clientes_vip_reglas.py (las dos se prueban con
 *  lib/clientes-vip/claves.casos.json). Pura. */
export function claveDeNombre(texto: string | null | undefined): string {
  return String(texto ?? '').replace(/=/g, '-').normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .toUpperCase().split(/\s+/).filter(Boolean).join(' ')
}

export function nombreDeCategoria(inf: Explicacion, i: number | null | undefined): string {
  return i === null || i === undefined ? 'Sin catálogo' : inf.categorias[i]?.[1] ?? '—'
}

export function nombreDeSubcategoria(inf: Explicacion, i: number | null | undefined): string {
  return i === null || i === undefined ? 'Sin catálogo' : inf.subcategorias[i]?.[2] ?? '—'
}

/** El índice de una categoría del informe por su nombre (como viene en «Dónde compran»), o null. */
export function categoriaPorNombre(inf: Explicacion, nombre: string): number | null {
  const k = claveDeNombre(nombre)
  const i = inf.categorias.findIndex((c) => c[0] === k)
  return i < 0 ? null : i
}

// ---------------------------------------------------------------------------
// Qué comparación se muestra
// ---------------------------------------------------------------------------

/** Por defecto, contra el año anterior (como la etapa 1); si no está, contra el mes anterior. Pura. */
export function contraPorDefecto(inf: Explicacion): Contra {
  return disponible(inf.comparaciones.anio_anterior) ? 'anio_anterior' : 'mes_anterior'
}

/** La comparación de TODOS los bloques de la etapa 2 (la cascada, los tipos de cliente, cómo cambió el tipo): la
 *  que se eligió con «Contra el año anterior | Contra el mes anterior» para este mes, si está; si no, la de por
 *  defecto. Pura. */
export function contraElegida(inf: Explicacion, elegida: { mes: string; contra: Contra } | null | undefined): Contra {
  return elegida && elegida.mes === inf.mes && disponible(inf.comparaciones[elegida.contra])
    ? elegida.contra : contraPorDefecto(inf)
}

/** «contra noviembre 2025 (el mismo mes del año anterior)». Null si esa comparación no está. Pura. */
export function contraEnPalabras(inf: Explicacion, contra: Contra): string | null {
  const comp = inf.comparaciones[contra]
  if (!disponible(comp)) return null
  return `contra ${mesLargo(comp.mes)} (${contra === 'anio_anterior' ? 'el mismo mes del año anterior' : 'el mes anterior'})`
}

/** «Comparado por día: octubre tiene 31 días y noviembre 30; lo de octubre se lleva a 30 días (× 0,968)». Null si
 *  los dos meses tienen los mismos días. Pura. */
export function textoPorDia(inf: Explicacion, comp: Comparacion): string | null {
  if (Math.abs(comp.factor_dias - 1) < 1e-9) return null
  const de = mesLargo(comp.mes).split(' ')[0]
  const a = mesLargo(inf.mes).split(' ')[0]
  const mismo = de === a ? ` de ${comp.mes.slice(0, 4)}` : ''
  return `Comparado por día: ${de}${mismo} tiene ${comp.dias} días y ${a} ${inf.dias}; lo de ${de}${mismo} se lleva a ` +
    `${inf.dias} días (× ${numero(comp.factor_dias, 3)}).`
}

// ---------------------------------------------------------------------------
// La cascada
// ---------------------------------------------------------------------------

export type BarraDeCascada = {
  clave: string; nombre: string
  tipo: 'inicio' | 'aporte' | 'resto' | 'aparte' | 'diferencia' | 'fin'
  /** Lo que suma o resta (en las de punta, el total). */
  valor: number
  /** Dónde empieza y dónde termina (en pesos). */
  desde: number; hasta: number
  /** El índice de la categoría o subcategoría (para bajar), si es una. */
  indice?: number
  puntos?: number | null
  /** La parte de la variación total (aporte / variación × 100); null si la variación es casi cero. */
  parte?: number | null
}

/** Las barras de una cascada: arranca en `inicio`, siguen las `n` de mayor |aporte| (de la que más restó a la que más
 *  sumó), «Resto de …» con las demás, lo que va `aparte` («Vino en un solo archivo»), «Diferencia con el total del
 *  mes» si hay y termina en `fin`. Cierra siempre: inicio + barras = fin. Pura. */
export function barrasDeCascada(p: {
  inicio: { nombre: string; valor: number }; fin: { nombre: string; valor: number }
  aportes: { clave: string; nombre: string; aporte: number; indice?: number; puntos?: number | null; parte?: number | null }[]
  diferencia?: { nombre: string; valor: number } | null; n?: number; resto?: string
  aparte?: { nombre: string; valor: number } | null
}): BarraDeCascada[] {
  const n = p.n ?? 12
  const orden = [...p.aportes].sort((a, b) => Math.abs(b.aporte) - Math.abs(a.aporte) || a.nombre.localeCompare(b.nombre))
  const grandes = orden.slice(0, n).sort((a, b) => a.aporte - b.aporte || a.nombre.localeCompare(b.nombre))
  const chicas = orden.slice(n)
  const salida: BarraDeCascada[] = [{ clave: '__inicio', nombre: p.inicio.nombre, tipo: 'inicio', valor: p.inicio.valor,
    desde: 0, hasta: p.inicio.valor }]
  let acumulado = p.inicio.valor
  const sumar = (b: Omit<BarraDeCascada, 'desde' | 'hasta'>) => {
    salida.push({ ...b, desde: acumulado, hasta: acumulado + b.valor })
    acumulado += b.valor
  }
  for (const a of grandes) {
    sumar({ clave: a.clave, nombre: a.nombre, tipo: 'aporte', valor: a.aporte, indice: a.indice, puntos: a.puntos, parte: a.parte })
  }
  if (chicas.length) {
    sumar({ clave: '__resto', nombre: `${p.resto ?? 'Resto de las categorías'} (${chicas.length})`, tipo: 'resto',
      valor: chicas.reduce((s, a) => s + a.aporte, 0) })
  }
  if (p.aparte) sumar({ clave: '__aparte', nombre: p.aparte.nombre, tipo: 'aparte', valor: p.aparte.valor })
  if (p.diferencia && Math.abs(p.diferencia.valor) >= 1) {
    sumar({ clave: '__diferencia', nombre: p.diferencia.nombre, tipo: 'diferencia', valor: p.diferencia.valor })
  }
  salida.push({ clave: '__fin', nombre: p.fin.nombre, tipo: 'fin', valor: p.fin.valor, desde: 0, hasta: p.fin.valor })
  return salida
}

/** La cascada por categoría de una comparación, con las barras de punta en la venta de las tarjetas. Las categorías
 *  que vinieron en un solo archivo van juntas en «Vino en un solo archivo» (no son venta perdida ni ganada, como en
 *  «Por categoría» de la etapa 1). Pura. */
export function cascadaPorCategoria(inf: Explicacion, comp: Comparacion, n = 12): BarraDeCascada[] {
  const cats = filas<{ cat: number; aporte: number; puntos: number | null; parte: number | null }>(comp.categorias)
  const solas = comp.no_vino?.filas.length ?? 0
  return barrasDeCascada({
    inicio: { nombre: `Venta de ${mesLargo(comp.mes)}${Math.abs(comp.factor_dias - 1) > 1e-9 ? ' (por día)' : ''}`, valor: comp.total.base },
    fin: { nombre: `Venta de ${mesLargo(inf.mes)}`, valor: comp.total.venta },
    aportes: cats.map((c) => ({ clave: `c${c.cat}`, nombre: nombreDeCategoria(inf, c.cat), aporte: c.aporte, indice: c.cat,
      puntos: c.puntos, parte: c.parte })),
    aparte: solas ? { nombre: `Vino en un solo archivo (${solas})`, valor: comp.total.no_vino ?? 0 } : null,
    diferencia: { nombre: 'Diferencia con el total del mes', valor: comp.total.diferencia_con_el_total }, n,
  })
}

/** «Vino en un solo archivo»: cuáles y de qué archivo faltaron. Null si no hay. Pura. */
export function noVinoEnPalabras(inf: Explicacion, comp: Comparacion): string | null {
  const solas = comp.no_vino ? filas<{ cat: number; falta_en: string; aporte: number }>(comp.no_vino) : []
  if (!solas.length) return null
  const cuales = solas.map((x) => `${nombreDeCategoria(inf, x.cat)} (no vino en el de ${mesLargo(x.falta_en)}: ${plataConSigno(x.aporte)})`)
  return `«Vino en un solo archivo»: ${enumerar(cuales)}. Puede ser un cambio de nombre o que faltó en el archivo: no se ` +
    'cuentan como venta perdida ni ganada, como en «Por categoría».'
}

/** «35,0% de la caída» (aporte sobre la variación total). Null si no se muestra. Pura. */
export function textoDeLaParte(parte: number | null | undefined, variacion: number): string | null {
  if (parte === null || parte === undefined || !Number.isFinite(parte)) return null
  return `${parte < 0 ? '−' : ''}${numero(Math.abs(parte), 1)}% de la ${variacion < 0 ? 'caída' : 'suba'}`
}

/** La cascada de una categoría por subcategoría, con «Sin asignar». Null si no hay subcategorías. Pura. */
export function cascadaPorSubcategoria(inf: Explicacion, comp: Comparacion, cat: number, n = 12): BarraDeCascada[] | null {
  if (!disponible(comp.subcategorias)) return null
  const fila = filas<{ cat: number; venta: number; venta_comp_por_dia: number; aporte: number }>(comp.categorias).find((c) => c.cat === cat)
  if (!fila) return null
  const subs = filas<{ sub: number; aporte: number; puntos: number | null; parte: number | null }>(comp.subcategorias)
    .filter((s) => inf.subcategorias[s.sub]?.[0] === cat)
  const sin = comp.subcategorias.sin_asignar.filas.find((f) => f[0] === cat)
  const aportes = subs.map((s) => ({ clave: `s${s.sub}`, nombre: nombreDeSubcategoria(inf, s.sub), aporte: s.aporte, indice: s.sub,
    puntos: s.puntos, parte: s.parte }))
  const barras = barrasDeCascada({
    inicio: { nombre: `${nombreDeCategoria(inf, cat)} en ${mesLargo(comp.mes)}`, valor: fila.venta_comp_por_dia },
    fin: { nombre: `${nombreDeCategoria(inf, cat)} en ${mesLargo(inf.mes)}`, valor: fila.venta },
    aportes, n, resto: 'Resto de las subcategorías',
    diferencia: sin ? { nombre: 'Sin asignar', valor: Number(sin[3]) } : null,
  })
  return barras
}

/** Si la cascada cierra: el inicio más todas las barras da el final. Pura. */
export function cierra(barras: BarraDeCascada[]): boolean {
  if (barras.length < 2) return false
  const inicio = barras[0].valor
  const fin = barras[barras.length - 1].valor
  return inicio + barras.slice(1, -1).reduce((s, b) => s + b.valor, 0) === fin
}

// ---------------------------------------------------------------------------
// Las frases
// ---------------------------------------------------------------------------

/** «Contra noviembre 2025, lo que más restó fue Almacén (−2,1 puntos), sobre todo Arroz; lo que más sumó, Frescos
 *  (+0,8 puntos).» Pura. */
export function fraseDeLaExplicacion(inf: Explicacion, contra: Contra): string | null {
  const comp = inf.comparaciones[contra]
  if (!disponible(comp)) return null
  const cats = filas<{ cat: number; aporte: number; puntos: number | null }>(comp.categorias).filter((c) => c.aporte !== 0)
  if (!cats.length) return null
  const resto = cats.reduce((a, b) => (b.aporte < a.aporte ? b : a))
  const suma = cats.reduce((a, b) => (b.aporte > a.aporte ? b : a))
  const peorSub = (cat: number) => {
    if (!disponible(comp.subcategorias)) return null
    const subs = filas<{ sub: number; aporte: number }>(comp.subcategorias).filter((s) => inf.subcategorias[s.sub]?.[0] === cat)
    const sentido = cat === resto.cat ? -1 : 1
    const mejor = subs.filter((s) => sentido * s.aporte > 0).sort((a, b) => sentido * (b.aporte - a.aporte))[0]
    return mejor ? nombreDeSubcategoria(inf, mejor.sub) : null
  }
  const partes: string[] = []
  if (resto.aporte < 0) {
    const sub = peorSub(resto.cat)
    partes.push(`lo que más restó fue ${nombreDeCategoria(inf, resto.cat)} (${puntos(resto.puntos)})${sub ? `, sobre todo ${sub}` : ''}`)
  }
  if (suma.aporte > 0) {
    const sub = peorSub(suma.cat)
    partes.push(`${partes.length ? 'lo que más sumó, ' : 'lo que más sumó fue '}${nombreDeCategoria(inf, suma.cat)} (${puntos(suma.puntos)})${sub ? `, sobre todo ${sub}` : ''}`)
  }
  return `Contra ${mesLargo(comp.mes)}, ${partes.join('; ')}.`
}

const QUE_EFECTO: Record<string, string> = {
  ef_clientes: 'la compraron menos clientes',
  ef_compras_por_cliente: 'cada cliente la compró menos veces',
  ef_gasto_por_compra: 'gastaron menos cada vez',
}
const QUE_EFECTO_SUBE: Record<string, string> = {
  ef_clientes: 'la compraron más clientes',
  ef_compras_por_cliente: 'cada cliente la compró más veces',
  ef_gasto_por_compra: 'gastaron más cada vez',
}

/** «Almacén cae sobre todo porque la compraron menos clientes.»: el efecto más grande de los que van para el mismo
 *  lado que el aporte (siempre hay uno: los tres suman el aporte). Uno más grande que fue para el otro lado no es
 *  por qué cae o sube. Null sin los tres efectos. Pura. */
export function fraseDeLosEfectos(nombre: string, f: Record<string, unknown>): string | null {
  const claves = ['ef_clientes', 'ef_compras_por_cliente', 'ef_gasto_por_compra']
  if (claves.some((k) => f[k] === null || f[k] === undefined)) return null
  const aporte = Number(f.aporte)
  if (!aporte) return `${nombre} quedó igual.`
  const conElAporte = claves.filter((k) => Math.sign(Number(f[k])) === Math.sign(aporte))
  if (!conElAporte.length) return null
  const mayor = conElAporte.reduce((a, b) => (Math.abs(Number(f[b])) > Math.abs(Number(f[a])) ? b : a))
  return aporte < 0
    ? `${nombre} cae sobre todo porque ${QUE_EFECTO[mayor]}.`
    : `${nombre} sube sobre todo porque ${QUE_EFECTO_SUBE[mayor]}.`
}

/** El aporte y los puntos de una barra, para escribirlos al lado. Pura. */
export function textoDelAporte(valor: number, pts?: number | null): { texto: string; detalle?: string } {
  return { texto: plataConSigno(valor), detalle: pts === null || pts === undefined ? undefined : puntos(pts, 2) }
}

/** «Calculado el 21/12/2026, 10:04» Pura. */
export function calculadoEl(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return `Calculado el ${d.toLocaleDateString('es-UY', { day: 'numeric', month: 'numeric', year: 'numeric', timeZone: 'America/Montevideo' })}, ` +
    `${d.toLocaleTimeString('es-UY', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Montevideo' })}`
}

/** Qué hacer si falló: «Rearmar los bloques» lo ve solo quien puede cargar archivos. Pura. */
function queHacerSiFallo(puedeRearmar: boolean): string {
  return puedeRearmar
    ? 'también se puede apretar Rearmar en Calidad de los datos'
    : 'se vuelven a armar con la próxima carga, o cuando alguien que carga los archivos apriete «Rearmar»'
}

/** Lo que dice la pantalla mientras el mes se arma, si espera a que baje la memoria del servidor, si falló o si
 *  quedó de una versión anterior (y si volver a armarlo falló). Null si está al día. Pura. */
export function avisoDelMes(mes: string, x: Explicacion | ExplicacionEnCamino | null, estado: EstadoDeLaExplicacion | null,
  puedeRearmar = false): string | null {
  const nombre = mesLargo(mes)
  if (x && !esInforme(x)) {
    if (x.estado === 'fallo') return `No se pudieron armar los productos de ${nombre}. Ya quedó anotado: ${queHacerSiFallo(puedeRearmar)}.`
    if (x.estado === 'sin_detalle' || x.estado === 'fuera' || x.estado === 'no_se_puede') return x.mensaje
    if (x.estado === 'esperando_memoria') {
      return `Los productos y las subcategorías de ${nombre} esperan a que baje la memoria del servidor: se vuelve a probar ` +
        'en la revisión de cada hora. Lo de la etapa 1 ya está.'
    }
    return `Los productos y las subcategorías de ${nombre} se están armando (unos minutos). Lo de la etapa 1 ya está.`
  }
  if (esInforme(x) && estado && estado.desactualizados.includes(mes)) {
    const deAntes = `lo de abajo es de la versión anterior (${calculadoEl(x.calculado).toLowerCase()})`
    if (estado.estado === 'fallo') {
      return `No se pudo volver a armar este mes: ${deAntes}. Ya quedó anotado: ${queHacerSiFallo(puedeRearmar)}.`
    }
    if (estado.estado === 'esperando_memoria') {
      return `Este mes se recalcula cuando baje la memoria del servidor (se vuelve a probar cada hora): ${deAntes}.`
    }
    return `Este mes se está recalculando: ${deAntes}.`
  }
  return null
}

const ESPERANDO = ['armandose', 'esperando_turno', 'pendiente', 'esperando_memoria']

/** Si hay que volver a mirar el estado (cada 20 s) mientras se arma. Pura. */
export function hayQueEsperar(x: Explicacion | ExplicacionEnCamino | null, estado: EstadoDeLaExplicacion | null): boolean {
  if (x && !esInforme(x)) return ESPERANDO.includes(x.estado)
  return !!estado && ESPERANDO.includes(estado.estado)
}

/** Qué decir si no se pudo traer el mes, y si se vuelve a probar solo. Sin respuesta (se cortó la conexión), un 5xx
 *  (por ejemplo, la tabla todavía sin migrar) o la ruta que no existe («Not Found»: Vercel publica antes que Render
 *  y la API de antes no la tiene): pasa solo y se vuelve a probar. Otro error (sin permiso, un mes que no está): se
 *  dice tal cual y no se insiste. Pura. */
export function errorDeLaExplicacion(e: unknown): { texto: string; reintentar: boolean } {
  const r = (e as { response?: { status?: number; data?: { detail?: unknown } } } | null)?.response
  const status = r?.status
  const detalle = r?.data?.detail
  if (!r || status === undefined || status >= 500 || status === 408 || status === 429 ||
      (status === 404 && detalle === 'Not Found')) {
    return {
      texto: 'Los productos y las subcategorías no están disponibles en este momento (el servidor se está actualizando o ' +
        'no contestó). Se vuelve a probar solo en unos segundos.',
      reintentar: true,
    }
  }
  // Como lib/errors.ts (extractErrorDetail): el detalle si es un texto (o el primero de una validación).
  const texto = typeof detalle === 'string' ? detalle
    : Array.isArray(detalle) && typeof (detalle[0] as { msg?: unknown })?.msg === 'string' ? String((detalle[0] as { msg: string }).msg) : ''
  return { texto: texto.trim() || 'No se pudieron traer los productos y las subcategorías.', reintentar: false }
}

/** El pie al bajar a artículo: «Entre todos: +$ X», y si es lo mismo que la subcategoría de arriba. Con la
 *  subcategoría «exacta» (los mismos clientes) no lo es: los artículos son de todos los VIP del archivo. Pura. */
export function pieDeLosArticulos(p: { articulos: number; resto: number; total: number; subcategoria?: string | null
  exacta: boolean }): string {
  const entre = `El resto (${numero(p.articulos)} artículos): ${plataConSigno(p.resto)}. Entre todos: ${plataConSigno(p.total)}`
  if (!p.subcategoria) return `${entre}.`
  return p.exacta
    ? `${entre}. Arriba, ${p.subcategoria} es de los mismos clientes; los artículos son de todos los VIP del archivo: pueden no sumar lo mismo.`
    : `${entre}, lo mismo que suma ${p.subcategoria} arriba.`
}

/** De la lista de «lo que casi todos compran»: cuántas tienen alerta y cuántas no vinieron en el archivo del mes
 *  (puede ser un cambio de nombre: no son una caída de 100%). Pura. */
export function resumenDeLaAlerta(subs: { alerta?: unknown; no_vino?: unknown }[]): string {
  const alertas = subs.filter((s) => s.alerta).length
  const noVinieron = subs.filter((s) => s.no_vino).length
  return [
    alertas ? `Hay ${alertas} con alerta.` : '',
    noVinieron === 1 ? '1 no vino en el archivo de este mes (puede ser un cambio de nombre): no se marca como alerta.' : '',
    noVinieron > 1 ? `${noVinieron} no vinieron en el archivo de este mes (puede ser un cambio de nombre): no se marcan como alerta.` : '',
  ].filter(Boolean).join(' ')
}

/** «falta enero 2025» → el texto de «no disponible» tal cual, con mayúscula. Pura. */
export function motivo(x: { motivo?: string } | null | undefined, porDefecto = 'No disponible.'): string {
  const t = (x?.motivo ?? porDefecto).trim()
  return t ? t[0].toUpperCase() + t.slice(1) : porDefecto
}
