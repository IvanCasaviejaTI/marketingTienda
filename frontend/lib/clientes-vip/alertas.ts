// ---------------------------------------------------------------------------
// Clientes VIP: las alertas de cada cliente contra su propia historia y su ficha (30/12/2026). Lo puro y probado.
//
// Ivan (30/12/2026): «hay que basarse en el comportamiento de cada uno de esos clientes». Un solo estado por cliente, con
// su motivo, en lugar de tres medidas de riesgo; la venta mes a mes con los años superpuestos (hasta tres, el más nuevo
// el más oscuro y sólido) y, en la ficha, su ritmo, lo que vale, lo que dejó de llevar y cómo compran los parecidos.
// Las reglas están en el servidor (backend/app/services/clientes_vip_alertas_reglas.py): acá se muestra.
// ---------------------------------------------------------------------------
import { mesEn, type Traducir } from './filtro'
import type { Matiz } from './tablero'
import { numero, plata, type MesDeCliente } from './tipos'

export const TIPOS_DE_ALERTA = ['pausa', 'mes', 'dias', 'categoria'] as const
export type TipoDeAlerta = (typeof TIPOS_DE_ALERTA)[number]
export const ESTADOS_DEL_CLIENTE = ['alerta', 'su_pausa', 'nuevo', 'crece', 'estable', 'baja', 'sin_compras'] as const
export type EstadoDelCliente = (typeof ESTADOS_DEL_CLIENTE)[number]

/** Los números de una frase, como los manda el servidor. */
export type DatosDeAlerta = Partial<{
  pausa: number; pausa_antes: number; promedio: number
  mes: string; mes_antes: string; ahora: number; anio_antes: number
  dias_ahora: number; dias_antes: number
  categoria: string; cat_antes: number; cat_ahora: number
}>

/** Lo de las alertas en una fila de la lista. */
export type AlertaDeLaFila = {
  estado: EstadoDelCliente; tipos: TipoDeAlerta[]; mes: string
  plata?: number; desde?: string; motivo?: string; datos?: DatosDeAlerta
}
export type SumaDeAlerta = { clientes: number; plata: number | null }
export type MovimientoDeAlertas = Record<'entraron' | 'siguen' | 'salieron' | 'recuperados', SumaDeAlerta>
export type TotalesDeAlertas = {
  mes: string; clientes: number; alerta: SumaDeAlerta; tipos: Record<TipoDeAlerta, SumaDeAlerta>
  principal: Record<TipoDeAlerta, SumaDeAlerta>; estados: Record<EstadoDelCliente, number>; movimiento?: MovimientoDeAlertas
}
export type FilaQuePierde = { nombre: string; clientes: number; plata: number | null; de?: number }
/** Lo que devuelve /clientes-vip/alertas. */
export type AlertasVip = {
  calculo: { estado: string; error?: string | null; terminado?: string | null }
  aca_va?: string; aca_va_clave?: string
  mes?: string; ultimo?: string; mes_abierto?: string | null; primer_mes?: string | null; filtrado?: boolean
  totales?: TotalesDeAlertas
  grupos?: { clave: string; nombre: string; clientes: number; venta_en_juego: number | null; accion: string; regla: string; falta: null }[]
  historia?: { mes: string; alerta: SumaDeAlerta; tipos: Record<TipoDeAlerta, SumaDeAlerta>; movimiento?: MovimientoDeAlertas | null }[] | null
  categorias?: FilaQuePierde[] | null; sucursales?: FilaQuePierde[] | null
  no_vinieron?: string[]
  prueba?: { desde: string; hasta: string; meses: number; grupos: Record<string, { casos: number; siguieron_menos: number; pct: number | null }> } | null
}

export type CategoriaDelCliente = {
  nombre: string; antes: number; ahora: number; anio: number | null; meses: number
  que: 'dejo' | 'bajo' | 'igual' | 'subio' | 'nueva'; alerta: boolean
}
/** Lo de las alertas en la ficha de un cliente. */
export type AlertasDelCliente = { aca_va: string; aca_va_clave?: string } | {
  aca_va?: undefined
  mes: string; mes_abierto: string | null; estado: EstadoDelCliente
  alertas: { tipo: TipoDeAlerta; motivo: string; datos: DatosDeAlerta; plata: number | null; que_hacer: string }[]
  desde: string | null; plata: number; promedio: number; ahora: number; pausa: number; pausa_antes: number
  categoria_principal: string | null; categorias: CategoriaDelCliente[]; meses_de_antes?: number; no_vinieron: string[]
  dejo_de_comprar: { nombre: string; categoria: string; por_mes: number; meses: number; ultimo: string }[]
  historia: { mes: string; tipos: TipoDeAlerta[] }[]
  puesto: number | null; de: number; gasto_12m: number
  parecidos: { quinto: number; clientes: number; dias: number; gasto: number; categorias: number } | null
}

const K = 'clientesVip.alertas'

/** El color de cada alerta: la pausa en rojo, el mes en naranja, los días en ámbar y la categoría en violeta (no se
 *  confunden entre sí ni con el verde de lo que sube). */
export const MATIZ_DE_LA_ALERTA: Record<TipoDeAlerta, Matiz> = { pausa: 'rojo', mes: 'naranja', dias: 'ambar', categoria: 'violeta' }
export const MATIZ_DEL_CLIENTE: Record<EstadoDelCliente, Matiz> = {
  alerta: 'rojo', su_pausa: 'ambar', nuevo: 'azul', crece: 'verde', estable: 'gris', baja: 'ambar', sin_compras: 'gris',
}

const mesesEnPalabras = (t: Traducir, n: number) => (n === 1 ? t(`${K}.unMes`) : t(`${K}.nMeses`, { n: numero(n) }))
const dias = (n: number) => numero(n, Number.isInteger(n) ? 0 : 1)
/** La plata en una frase: entera (no «$ 1,2 M» para lo que gasta una persona). */
export const pesos = (n: number) => `$ ${numero(Math.round(n))}`

/** El motivo de una alerta en una frase, en el idioma de la pantalla. Si falta un dato, la frase del servidor. Pura. */
export function motivoEn(t: Traducir, idioma: string | undefined, tipo: TipoDeAlerta, d: DatosDeAlerta | undefined, delServidor = ''): string {
  if (!d) return delServidor
  if (tipo === 'pausa' && d.pausa !== undefined && d.promedio !== undefined) {
    const antes = d.pausa_antes ? t(`${K}.motivo.pausaDeAntes`, { meses: mesesEnPalabras(t, d.pausa_antes) }) : t(`${K}.motivo.sinPausas`)
    return t(`${K}.motivo.pausa`, { meses: mesesEnPalabras(t, d.pausa), antes, plata: pesos(d.promedio) })
  }
  if (tipo === 'mes' && d.mes && d.mes_antes && d.anio_antes !== undefined) {
    const x = { mes: mesEn(d.mes, idioma), anterior: mesEn(d.mes_antes, idioma), antes: pesos(d.anio_antes), ahora: pesos(d.ahora ?? 0) }
    return t((d.ahora ?? 0) > 0 ? `${K}.motivo.mes` : `${K}.motivo.mesNada`, x)
  }
  if (tipo === 'dias' && d.dias_ahora !== undefined && d.dias_antes !== undefined) {
    return t(`${K}.motivo.dias`, { ahora: dias(d.dias_ahora), antes: dias(d.dias_antes) })
  }
  if (tipo === 'categoria' && d.categoria && d.cat_antes !== undefined) {
    return t((d.cat_ahora ?? 0) > 0 ? `${K}.motivo.categoria` : `${K}.motivo.categoriaNada`,
             { categoria: enTitulo(d.categoria), antes: pesos(d.cat_antes), ahora: pesos(d.cat_ahora ?? 0) })
  }
  return delServidor
}

/** Qué hacer con un cliente por esa alerta, en el idioma de la pantalla (una sugerencia: no se manda nada). Pura. */
export function queHacerEn(t: Traducir, tipo: TipoDeAlerta, d: DatosDeAlerta | undefined, principal: string | null): string {
  if (tipo === 'categoria') return t(`${K}.queHacer.categoria`, { categoria: enTitulo(d?.categoria ?? '') })
  if (tipo === 'dias') return t(`${K}.queHacer.dias`)
  return t(principal ? `${K}.queHacer.${tipo}En` : `${K}.queHacer.${tipo}`, { categoria: enTitulo(principal ?? '') })
}

/** «FRUTAS Y VERDURAS» → «Frutas y verduras»: el archivo trae las categorías en mayúsculas. Si ya viene con minúsculas,
 *  queda igual. Pura. */
export function enTitulo(x: string): string {
  return x !== x.toUpperCase() ? x : x.charAt(0) + x.slice(1).toLowerCase()
}

// ---------------------------------------------------------------------------
// La venta de cada mes, con los años superpuestos
// ---------------------------------------------------------------------------

/** Cuántos años entran a la vez (Ivan, 30/12/2026: «máximo tres años»). */
export const MAX_ANIOS = 3

/** Los años que hay, del más nuevo al más viejo. Pura. */
export function aniosDe(meses: { mes: string }[]): number[] {
  return [...new Set(meses.map((m) => Number(m.mes.slice(0, 4))))].filter(Number.isFinite).sort((a, b) => b - a)
}

/** Los años que se ven: los elegidos que existen (hasta tres) o, sin elegir, los tres más nuevos. Del más viejo al más
 *  nuevo. Cuando entra un año nuevo, el más viejo sale solo (y queda para elegirlo). Pura. */
export function aniosALaVista(hay: number[], elegidos: number[] | null): number[] {
  const orden = [...hay].sort((a, b) => b - a)
  const e = elegidos ? orden.filter((a) => elegidos.includes(a)) : []
  return (e.length ? e : orden).slice(0, MAX_ANIOS).sort((a, b) => a - b)
}

/** Tocar un año del filtro: lo saca (siempre queda uno) o lo pone; con tres puestos, el que se agrega reemplaza al más
 *  viejo de los que estaban. Pura. */
export function alternarAnio(aLaVista: number[], anio: number): number[] {
  if (aLaVista.includes(anio)) return aLaVista.length > 1 ? aLaVista.filter((a) => a !== anio) : aLaVista
  const orden = [...aLaVista].sort((a, b) => b - a)
  return [...orden.slice(0, MAX_ANIOS - 1), anio].sort((a, b) => a - b)
}

export type FilaDelAnio = { m: number; valores: Record<number, number | null> }

/** Doce filas (enero a diciembre) con el valor de cada año. Antes del primer mes cargado y después del último no hay
 *  dato (null); un mes del medio que falta es un mes sin compras (0), si `conCeros`. Pura. */
export function porAnio(meses: { mes: string; valor: number | null }[], anios: number[], hasta: string, conCeros = true): FilaDelAnio[] {
  const valor = new Map(meses.map((x) => [x.mes, x.valor]))
  const primero = [...valor.keys()].sort()[0] ?? hasta
  return Array.from({ length: 12 }, (_, m) => ({
    m,
    valores: Object.fromEntries(anios.map((a) => {
      const mes = `${a}-${String(m + 1).padStart(2, '0')}`
      if (mes < primero || mes > hasta) return [a, null]
      return [a, valor.get(mes) ?? (conCeros ? 0 : null)]
    })),
  }))
}

/** El color y el ancho de cada año: el más nuevo, el más oscuro y el más sólido, adelante y más angosto (así se ve el de
 *  atrás). En oscuro, el más nuevo es el que más se destaca sobre el fondo. Pura. */
export function pintaDelAnio(posicion: number, cuantos: number, oscuro: boolean): { color: string; ancho: number } {
  const desdeElNuevo = cuantos - 1 - posicion
  const colores = oscuro ? ['#7cb5f5', '#3f6ea6', '#2b4463'] : ['#0f3d7a', '#6fa3dc', '#c5dbf2']
  const anchos = [0.34, 0.62, 0.9]
  // Con dos años (o uno) no hace falta el más ancho: el de atrás usa el del medio y el solo, una barra normal.
  return { color: colores[desdeElNuevo] ?? colores[2], ancho: cuantos === 1 ? 0.62 : anchos[desdeElNuevo] ?? anchos[2] }
}

/** Lo mismo del año anterior: la suma de los meses que están en los dos años y su variación. Null si no hay con qué. Pura. */
export function contraElAnioAnterior(filas: FilaDelAnio[], anio: number): { ahora: number; antes: number; pct: number | null; meses: number } | null {
  const los = filas.filter((f) => f.valores[anio] !== null && f.valores[anio] !== undefined && f.valores[anio - 1] !== null && f.valores[anio - 1] !== undefined)
  if (!los.length) return null
  const ahora = los.reduce((s, f) => s + (f.valores[anio] ?? 0), 0)
  const antes = los.reduce((s, f) => s + (f.valores[anio - 1] ?? 0), 0)
  return { ahora, antes, pct: antes > 0 ? (100 * (ahora - antes)) / antes : null, meses: los.length }
}

// ---------------------------------------------------------------------------
// El ritmo y lo que vale
// ---------------------------------------------------------------------------

export type Ritmo = {
  dias: number | null; tickets: number | null; ticketPromedio: number | null; gastoPorMes: number
  mesesConCompra: number; de: number; pausaMasLarga: number; mesesFuertes: number[]
  margen: number; margenPct: number | null
}

/** Cómo compra, con los 12 meses hasta `hasta` (los días y las compras, por mes en que compró); la pausa más larga y sus
 *  meses más fuertes (del calendario: 0 es enero), con todo lo cargado. Pura. */
export function ritmoDe(meses: MesDeCliente[], hasta: string): Ritmo {
  const [a, m] = hasta.split('-').map(Number)
  const abs = (x: string) => Number(x.slice(0, 4)) * 12 + Number(x.slice(5, 7)) - 1
  const fin = a * 12 + m - 1
  const con = meses.filter((x) => x.venta > 0 && abs(x.mes) <= fin)
  const doce = con.filter((x) => abs(x.mes) > fin - 12)
  const suma = (de: (x: MesDeCliente) => number) => doce.reduce((s, x) => s + de(x), 0)
  const venta = suma((x) => x.venta)
  const tickets = suma((x) => x.tickets)
  // Los huecos entre una compra y la siguiente, y el de ahora.
  const orden = con.map((x) => abs(x.mes)).sort((x, y) => x - y)
  let pausa = 0
  orden.forEach((x, i) => { pausa = Math.max(pausa, (i + 1 < orden.length ? orden[i + 1] : fin + 1) - x - 1) })
  // Los meses más fuertes: el promedio de cada mes del calendario contra su propio promedio. Hace falta más de un año.
  const primero = orden[0] ?? fin
  let fuertes: number[] = []
  if (fin - primero >= 12) {
    const suyo = new Map(con.map((x) => [abs(x.mes), x.venta]))
    const cal = Array.from({ length: 12 }, (_, k) => {
      const v: number[] = []
      for (let x = primero; x <= fin; x++) if (x % 12 === k) v.push(suyo.get(x) ?? 0)
      return v.length ? v.reduce((s, y) => s + y, 0) / v.length : 0
    })
    const media = cal.reduce((s, y) => s + y, 0) / 12
    fuertes = cal.map((v, k) => ({ v, k })).filter((x) => x.v > 1.15 * media).sort((x, y) => y.v - x.v).slice(0, 3).map((x) => x.k)
  }
  const margen = suma((x) => x.margen)
  return {
    dias: doce.length ? suma((x) => x.dias) / doce.length : null, tickets: doce.length ? tickets / doce.length : null,
    ticketPromedio: tickets ? venta / tickets : null, gastoPorMes: venta / 12, mesesConCompra: doce.length,
    de: Math.min(12, Math.max(1, fin - primero + 1)), pausaMasLarga: pausa, mesesFuertes: fuertes, margen,
    margenPct: venta ? (100 * margen) / venta : null,
  }
}

/** El nombre de un mes del calendario (0: enero) en el idioma de la pantalla. Pura. */
export function nombreDelMes(k: number, idioma: string | undefined, corto = false): string {
  return new Intl.DateTimeFormat(idioma || 'es', { month: corto ? 'short' : 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2026, k, 15))).replace('.', '')
}

/** Si volvió a comprar después de una acción: en cuántos de los meses cargados desde que empezó compró, y cuánto por mes
 *  contra los 3 de antes. Null si todavía no hay ningún mes cargado después. Pura. */
export function despuesDeLaAccion(meses: MesDeCliente[], desde: string, hasta: string): { con: number; de: number; porMes: number; antes: number } | null {
  const abs = (x: string) => Number(x.slice(0, 4)) * 12 + Number(x.slice(5, 7)) - 1
  const inicio = abs(desde)
  const fin = abs(hasta)
  if (fin < inicio) return null
  const v = new Map(meses.map((x) => [abs(x.mes), Math.max(0, x.venta)]))
  const tramo = (x: number, y: number) => Array.from({ length: y - x + 1 }, (_, i) => v.get(x + i) ?? 0)
  const luego = tramo(inicio, fin)
  const antes = tramo(inicio - 3, inicio - 1)
  const media = (xs: number[]) => xs.reduce((s, x) => s + x, 0) / xs.length
  return { con: luego.filter((x) => x > 0).length, de: luego.length, porMes: media(luego), antes: media(antes) }
}

/** El nombre de lo que filtra la lista («pausa», «entraron», «cat:POLLO»…) en el idioma de la pantalla. Pura. */
export function nombreDeLoElegido(t: Traducir, que: string): string {
  if (que.startsWith('cat:')) return t(`${K}.elegido.categoria`, { nombre: enTitulo(que.slice(4)) })
  if (que.startsWith('suc:')) return t(`${K}.elegido.sucursal`, { nombre: que.slice(4) })
  if (que.startsWith('est:')) return t(`${K}.estado.${que.slice(4)}`)
  if ((TIPOS_DE_ALERTA as readonly string[]).includes(que)) return t(`${K}.tipo.${que}`)
  return t(`${K}.elegido.${que}`)
}

/** «$ 1,2 M» o «—» (un grupo de menos de 10 clientes no muestra montos). Pura. */
export const plataDe = (s: SumaDeAlerta | undefined) => (s && s.plata !== null ? plata(s.plata) : '—')
