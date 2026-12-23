// El número que importa de cada herramienta y su mini gráfico, en la grilla de la entrada de Clientes VIP
// (22/12/2026, Ivan: «la vista de clientes VIP sigue siendo tara… ¿podés animar un poco con diferentes colores o
// detalles?»). Para Fidelidad, que entra todos los días, lo que más ayuda es ver de entrada la venta del mes, los grupos
// para accionar, las acciones, cuánto pesa el quintil 5, los clientes y si hay avisos.
//
// Todo sale de lo que la pantalla YA pidió (el informe del mes, las acciones, el perfil y el tablero que trae el
// proveedor): ningún pedido nuevo a la API para adornar. Si a una tarjeta le falta su dato, va sin número ni dibujo
// (su rayita, su ícono, su nombre y para qué sirve): nunca un número inventado ni un esqueleto. Mientras llega el
// informe de un filtro o un mes nuevo, lo que sale del informe de antes lo dice («Actualizando…», `viejo`) o no se
// muestra; lo que ya es del pedido de ahora (las acciones, el tablero) se ve como siempre. Los textos, en
// clientesVip.herramientas (es, en y pt). Puro y probado (tarjetas.test.ts); se dibuja en
// components/clientes-vip/GrillaDeHerramientas.tsx y MiniGraficos.tsx.
import { esAcaVa, mesEn, type Traducir } from './filtro'
import type { HerramientaDeLaGrilla, LoQueYaLlego } from './herramientas'
import { mesCorto, mesesEntre, numero, plata } from './tipos'

export type EstadoDeAccion = 'esperando' | 'medida' | 'anulada'

/** Los mini gráficos (marcas finas, una sola serie, sin ejes de más): columnas (la elegida en el color de su familia,
 *  las demás en el gris de RESTO), un ranking de barras, una barra partida por estado y la tira de los meses cargados.
 *  Las alturas y los anchos van de 0 a 1. */
export type Mini =
  | { tipo: 'columnas'; alturas: number[]; resaltada: number; etiquetas: string[]
      /** 'extremos': el período, escrito a la izquierda (`periodo`); 'cada': un rótulo abajo de cada columna. */
      eje: 'extremos' | 'cada'
      /** El nombre y el valor escrito de cada columna: el título de cada una al pasar el mouse y, con `titulo`, lo que
       *  lee el lector de pantalla (las columnas van con aria-hidden). */
      nombres: string[]; valores: string[]; titulo?: string
      /** «dic 25 a nov 26» (con eje 'extremos'). */
      periodo?: string }
  | { tipo: 'ranking'; filas: { nombre: string; ancho: number; monto: string }[]; pie: string }
  | { tipo: 'estados'; partes: { estado: EstadoDeAccion; n: number; texto: string }[] }
  | { tipo: 'meses'; cargado: boolean[]; desde: string; hasta: string; faltan: number; textoFaltan: string | null
      /** «ene 25 a nov 26». */
      periodo?: string }

/** Lo que va abajo en una tarjeta: el número (o el estado, en Datos), su unidad, una bajada y el mini gráfico. */
export type DatoDeTarjeta = {
  numero?: string
  unidad?: string
  bajada?: string
  /** En Datos, en el lugar del número: con avisos o sin avisos (va con su ícono y su palabra). */
  estado?: 'aviso' | 'ok'
  mini?: Mini
  /** Sale del informe de antes: el del filtro o el mes nuevo todavía no llegó (la tarjeta dice «Actualizando…»). */
  viejo?: boolean
}

/** Cuántos meses dibuja la columna de Análisis, cuántos la tira de Datos y cuántos grupos el ranking de Qué hacer. */
export const MESES_DE_LA_SERIE = 12
export const MESES_DE_LA_TIRA = 24
export const FILAS_DEL_RANKING = 3

/** «nov 26» en castellano (el formato corto del gráfico mensual de Piezas); «Nov 26» en inglés. Pura. */
export function mesCortoEn(mes: string, idioma: string | undefined): string {
  if (!idioma || idioma.startsWith('es')) return mesCorto(mes)
  const [a, m] = mes.split('-').map(Number)
  const nombre = new Intl.DateTimeFormat(idioma, { month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(a, m - 1, 15)))
  return `${nombre.replace(/\.$/, '')} ${String(a).slice(2)}`
}

/** «22/12»: el día y el mes de un momento, en hora de Montevideo (no el día UTC del registro). Pura. */
export function diaYMes(iso: string, idioma: string | undefined): string | null {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return null
  const local = !idioma || idioma.startsWith('es') ? 'es-UY' : idioma
  return new Intl.DateTimeFormat(local, { day: '2-digit', month: '2-digit', timeZone: 'America/Montevideo' }).format(d)
}

/** Las columnas de la venta de cada mes hasta el que se mira (las últimas 12), con ese mes lleno. Menos de 2 meses
 *  no es una serie: sin columnas. Pura. */
export function columnasDeLaVenta(serie: readonly { mes: string; venta: number }[], mes: string, idioma: string | undefined): Mini | null {
  const hasta = serie.filter((s) => s.mes <= mes).sort((a, b) => a.mes.localeCompare(b.mes)).slice(-MESES_DE_LA_SERIE)
  if (hasta.length < 2) return null
  const max = Math.max(...hasta.map((s) => s.venta))
  if (!(max > 0)) return null
  const i = hasta.findIndex((s) => s.mes === mes)
  return {
    tipo: 'columnas', alturas: hasta.map((s) => Math.max(0, s.venta) / max), resaltada: i >= 0 ? i : hasta.length - 1,
    etiquetas: [mesCortoEn(hasta[0].mes, idioma), mesCortoEn(hasta[hasta.length - 1].mes, idioma)], eje: 'extremos',
    nombres: hasta.map((s) => mesCortoEn(s.mes, idioma)), valores: hasta.map((s) => plata(s.venta)),
  }
}

/** Los grupos con más venta en juego (sin los que les falta algo ni los que no tienen venta), los 3 primeros. Pura. */
export function rankingDeGrupos(
  grupos: readonly { nombre?: string; venta_en_juego?: number | null; falta: string | null }[], pie: string,
): Mini | null {
  const con = grupos
    .filter((g) => !g.falta && !!g.nombre && (g.venta_en_juego ?? 0) > 0)
    .map((g) => ({ nombre: g.nombre as string, venta: g.venta_en_juego as number }))
    .sort((a, b) => b.venta - a.venta)
    .slice(0, FILAS_DEL_RANKING)
  if (!con.length) return null
  const max = con[0].venta
  return { tipo: 'ranking', filas: con.map((g) => ({ nombre: g.nombre, ancho: g.venta / max, monto: plata(g.venta) })), pie }
}

/** Qué parte de la venta de 12 meses hace el quintil 5, qué parte de los clientes del grupo son (el quintil es de
 *  todos los VIP: dentro de un grupo, el Q5 no tiene por qué ser el 20%) y las columnas de Q1 a Q5. Solo con el
 *  reparto por quintil del perfil (no con «Acá va»), sin filtrar por quintil (sería un solo quintil) y con 2 o más
 *  quintiles con número: el 0 (sin compras en 12 meses) queda afuera. Pura. */
export function pesoDelQuintil5(x: Pick<LoQueYaLlego, 'perfil' | 'filtro'>): { pct: number; pctClientes: number | null; mini: Mini } | null {
  if (!x.perfil || (x.filtro?.quintil ?? null) !== null) return null
  const r = x.perfil.perfil.quintil
  if (esAcaVa(r)) return null
  const venta = [0, 0, 0, 0, 0]
  let hay = 0
  let clientesQ5 = 0
  for (const v of r.valores) {
    const q = /^Q([1-5])$/.exec(v.valor)
    if (!q) continue
    venta[Number(q[1]) - 1] += Math.max(0, v.venta_12m)
    if (q[1] === '5') clientesQ5 += Math.max(0, v.clientes)
    hay++
  }
  const total = venta.reduce((a, b) => a + b, 0)
  if (hay < 2 || !(total > 0) || !(venta[4] > 0)) return null
  const max = Math.max(...venta)
  const etiquetas = ['Q1', 'Q2', 'Q3', 'Q4', 'Q5']
  return {
    pct: (100 * venta[4]) / total,
    pctClientes: r.de > 0 ? (100 * clientesQ5) / r.de : null,
    mini: {
      tipo: 'columnas', alturas: venta.map((v) => v / max), resaltada: 4, etiquetas, eje: 'cada',
      nombres: etiquetas, valores: venta.map((v) => `${numero((100 * v) / total)}%`),
    },
  }
}

/** La tira de los meses, del primero cargado al último (los últimos 24 como mucho): cargado o falta. Menos de 2
 *  meses, sin tira. Pura. */
export function tiraDeMeses(meses: readonly { mes: string }[], ultimo: string | null, idioma: string | undefined): { cargado: boolean[]; desde: string; hasta: string; faltan: number } | null {
  if (!meses.length) return null
  const cargados = new Set(meses.map((m) => m.mes))
  const orden = [...cargados].sort()
  const hasta = ultimo && ultimo > orden[orden.length - 1] ? ultimo : orden[orden.length - 1]
  const todos = mesesEntre(orden[0], hasta).slice(-MESES_DE_LA_TIRA)
  if (todos.length < 2) return null
  const cargado = todos.map((m) => cargados.has(m))
  return {
    cargado, desde: mesCortoEn(todos[0], idioma), hasta: mesCortoEn(todos[todos.length - 1], idioma),
    faltan: cargado.filter((c) => !c).length,
  }
}

/** La fecha de la última carga (la más nueva). Pura. */
function ultimaCarga(cargas: readonly unknown[]): string | null {
  let ultima: { fecha: string; ms: number } | null = null
  for (const c of cargas) {
    const f = (c as { fecha?: unknown } | null)?.fecha
    const ms = typeof f === 'string' ? Date.parse(f) : NaN
    if (typeof f === 'string' && Number.isFinite(ms) && (ultima === null || ms > ultima.ms)) ultima = { fecha: f, ms }
  }
  return ultima?.fecha ?? null
}

/** El dato de cada tarjeta de la grilla, en el idioma de la pantalla. La que no tiene todavía lo que la arma no
 *  aparece (la tarjeta va sin número ni dibujo). Pura. */
export function datosDeLasTarjetas(t: Traducir, idioma: string | undefined, x: LoQueYaLlego): Partial<Record<HerramientaDeLaGrilla, DatoDeTarjeta>> {
  const g = x.gestion
  const k = (clave: string, valores?: Record<string, unknown>) => t(`clientesVip.herramientas.${clave}`, valores)
  const segun = (n: number, uno: string, varios: string, valores: Record<string, unknown> = {}) => k(n === 1 ? uno : varios, { n: numero(n), ...valores })
  const datos: Partial<Record<HerramientaDeLaGrilla, DatoDeTarjeta>> = {}

  // Mientras llega el informe del filtro o del mes nuevo, `g` es el de antes.
  const alDia = x.informeAlDia !== false
  const viejo = alDia ? {} : { viejo: true }

  // Análisis: la venta del mes, contra el mismo mes del año anterior, y la de cada mes (del grupo, con filtro).
  if (g) {
    const v = g.resumen.venta
    const mes = mesEn(g.mes, idioma)
    const bajada = v.variacion === null
      ? k('dato.ventaSinCambio', { mes })
      : k(v.variacion >= 0 ? 'dato.ventaSube' : 'dato.ventaBaja', { mes, pct: numero(Math.abs(v.variacion), 1), anterior: mesEn(g.anterior, idioma) })
    const columnas = g.serie ? columnasDeLaVenta(g.serie, g.mes, idioma) : null
    const mini = columnas?.tipo === 'columnas'
      ? { ...columnas, titulo: k('dato.serieVenta'), periodo: k('dato.periodo', { desde: columnas.etiquetas[0], hasta: columnas.etiquetas[1] }) }
      : null
    datos['analisis'] = { numero: plata(v.ahora), bajada, ...(mini ? { mini } : {}), ...viejo }
  }

  // Qué hacer: los grupos para accionar (la misma regla de la línea de estado) y los 3 con más venta en juego.
  if (g) {
    const grupos = g.grupos.filter((y) => !y.falta && (y.clientes ?? 0) > 0).length
    const mini = rankingDeGrupos(g.grupos, k('dato.ventaEnJuego'))
    datos['que-hacer'] = {
      numero: numero(grupos), unidad: k(grupos === 1 ? 'dato.grupoUnidad' : 'dato.gruposUnidad'),
      ...(g.expuestos.length ? { bajada: segun(g.expuestos.length, 'estado.expuesto', 'estado.expuestos') } : {}),
      ...(mini ? { mini } : {}), ...viejo,
    }
  }

  // Acciones: cuántas hay y cómo están (esperando, medidas, anuladas). Si se preparan o no hay ninguna, solo texto.
  const d = x.acciones
  if (d) {
    if (d.preparando) datos['acciones'] = { bajada: k('estado.accionesPreparando') }
    else if (!d.acciones.length) datos['acciones'] = { bajada: k('estado.accionesNinguna') }
    else {
      const por = (e: EstadoDeAccion) => d.acciones.filter((a) => a.estado === e).length
      const texto: Record<EstadoDeAccion, (n: number) => string> = {
        esperando: (n) => k('estado.accionesEsperando', { n: numero(n) }),
        medida: (n) => segun(n, 'estado.accionMedida', 'estado.accionesMedidas'),
        anulada: (n) => segun(n, 'estado.accionAnulada', 'estado.accionesAnuladas'),
      }
      const partes = (['esperando', 'medida', 'anulada'] as const)
        .map((estado) => ({ estado, n: por(estado) }))
        .filter((p) => p.n > 0)
        .map((p) => ({ ...p, texto: texto[p.estado](p.n) }))
      const n = d.acciones.length
      datos['acciones'] = {
        numero: numero(n), unidad: k(n === 1 ? 'dato.accionUnidad' : 'dato.accionesUnidad'),
        ...(partes.length ? { mini: { tipo: 'estados' as const, partes } } : {}),
      }
    }
  }

  // Perfil: cuánto de la venta de 12 meses hace el quintil 5. Con filtro, la del grupo, y cuántos del grupo son del
  // quintil 5 (que es de todos los VIP: en un grupo no tiene por qué ser el 20%).
  const q5 = pesoDelQuintil5(x)
  if (q5 && q5.mini.tipo === 'columnas') {
    const bajada = x.hayFiltro && q5.pctClientes !== null
      ? k('dato.q5DelGrupo', { pct: numero(q5.pctClientes) })
      : k('dato.q5')
    datos['perfil'] = { numero: `${numero(q5.pct)}%`, bajada, mini: { ...q5.mini, titulo: k('dato.serieQuintil') } }
  }

  // Clientes: sin filtro, todos los VIP del tablero; con filtro, los del grupo (cuando ya llegó).
  const clientes = x.hayFiltro ? x.grupo?.clientes ?? null : x.tablero?.clientes ?? null
  if (clientes !== null) {
    datos['clientes'] = {
      numero: numero(clientes),
      unidad: x.hayFiltro ? k(clientes === 1 ? 'dato.delGrupoUno' : 'dato.delGrupo') : k(clientes === 1 ? 'dato.clienteVip' : 'dato.clientesVip'),
      // Los expuestos son del informe: el de antes no es de este grupo.
      ...(alDia && g?.expuestos.length ? { bajada: k('dato.primeros', { n: numero(Math.min(10, g.expuestos.length)) }) } : {}),
    }
  }

  // Datos: si hay avisos (en el lugar del número), hasta qué mes hay datos, las cargas y la tira de los meses.
  const ultimo = x.tablero?.ultimo_mes ?? g?.ultimo_mes ?? null
  if (ultimo) {
    const partes = [k('estado.datosHasta', { mes: mesEn(ultimo, idioma) })]
    const cargas = x.tablero?.cargas ?? []
    if (cargas.length) {
      partes.push(segun(cargas.length, 'estado.carga', 'estado.cargas'))
      const fecha = ultimaCarga(cargas)
      const dia = fecha ? diaYMes(fecha, idioma) : null
      if (dia) partes.push(k('dato.ultimaCarga', { fecha: dia }))
    }
    const tira = x.tablero?.meses ? tiraDeMeses(x.tablero.meses, x.tablero.ultimo_mes, idioma) : null
    // La calidad es del archivo del mes (no cambia con el filtro): la del informe de antes vale si es del mismo mes.
    const avisos = g && (alDia || g.mes === x.mes) ? g.calidad.avisos.length : null
    datos['datos'] = {
      ...(avisos === null ? {} : avisos
        ? { numero: segun(avisos, 'estado.aviso', 'estado.avisos'), estado: 'aviso' as const }
        : { numero: k('dato.sinAvisos'), estado: 'ok' as const }),
      bajada: partes.join(' · '),
      ...(tira ? {
        mini: {
          tipo: 'meses' as const, ...tira, periodo: k('dato.periodo', { desde: tira.desde, hasta: tira.hasta }),
          textoFaltan: tira.faltan ? segun(tira.faltan, 'dato.mesSinCargar', 'dato.mesesSinCargar') : null,
        },
      } : {}),
    }
  }

  return datos
}
