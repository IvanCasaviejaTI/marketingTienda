// ---------------------------------------------------------------------------
// Clientes VIP: la ficha de un cliente, limpia (30/12/2026). Lo puro y probado (ficha.test.ts).
//
// Ivan (30/12/2026): «el perfil de los clientes está feo, está como entreverado: mucho texto, mucha info, mucha cosa
// repetida». La ficha arriba dice quién es en una línea y cuatro números grandes (lo que gastó, el margen, la compra
// promedio y el puesto entre los VIP); abajo, en pestañas, el resumen (las alertas, una por renglón, y un gráfico de lo
// que compró cada mes con el estado de cada mes en color), las compras y qué ofrecerle, todo junto en un solo lugar.
// Cada dato aparece una sola vez. Las alertas y sus reglas siguen siendo las del servidor
// (backend/app/services/clientes_vip_alertas.py): acá solo se arma cómo se ven.
// ---------------------------------------------------------------------------
import { nombreDelMes, pesos, queHacerEn, type AlertasDelCliente, type Ritmo, type TipoDeAlerta } from './alertas'
import { canalDeLaFicha, etiquetaEn, mesEn, type Traducir } from './filtro'
import { numero, type ClienteVip, type MesDeCliente, type PerfilDelCliente, type PersonaDeLaFichaVip } from './tipos'

const K = 'clientesVip.alertas'
const F = `${K}.ficha`

/** Las alertas de un cliente cuando el servidor ya las calculó (sin «Acá va»). */
export type ConAlertas = Exclude<AlertasDelCliente, { aca_va: string }>

/** Las pestañas de la ficha, en orden. */
export const PESTANAS_DE_LA_FICHA = ['resumen', 'compras', 'ofrecer'] as const
export type PestanaDeLaFicha = (typeof PESTANAS_DE_LA_FICHA)[number]

/** La pestaña a la que lleva una tecla (flechas, Inicio y Fin, como pide el patrón de pestañas). Null: la tecla no
 *  cambia de pestaña. Pura. */
export function pestanaConLaTecla(actual: PestanaDeLaFicha, tecla: string): PestanaDeLaFicha | null {
  const i = PESTANAS_DE_LA_FICHA.indexOf(actual)
  const n = PESTANAS_DE_LA_FICHA.length
  if (tecla === 'ArrowRight') return PESTANAS_DE_LA_FICHA[(i + 1) % n]
  if (tecla === 'ArrowLeft') return PESTANAS_DE_LA_FICHA[(i - 1 + n) % n]
  if (tecla === 'Home') return PESTANAS_DE_LA_FICHA[0]
  if (tecla === 'End') return PESTANAS_DE_LA_FICHA[n - 1]
  return null
}

// ---------------------------------------------------------------------------
// El encabezado: cuatro números grandes y quién es, en una línea
// ---------------------------------------------------------------------------

export type IndicadorDeLaFicha = {
  clave: 'gasto' | 'margen' | 'ticket' | 'puesto'
  etiqueta: string; valor: string
  /** El renglón chico de abajo (null: no va). */
  contexto: string | null
  /** Lo que se lee al pasar el mouse. */
  ayuda?: string
}

/** Los cuatro números del encabezado, de los 12 meses hasta el último cargado: lo que gastó (y por mes), el margen (y
 *  su parte de la venta), la compra promedio (y cuántas compras por mes) y el puesto entre los VIP. Pura. */
export function indicadoresDeLaFicha(t: Traducir, r: Ritmo, a: ConAlertas | null): IndicadorDeLaFicha[] {
  return [
    { clave: 'gasto', etiqueta: t(`${F}.gasto`), valor: pesos(r.gastoPorMes * 12), contexto: t(`${F}.porMes`, { plata: pesos(r.gastoPorMes) }) },
    { clave: 'margen', etiqueta: t(`${F}.margen`), valor: pesos(r.margen),
      contexto: r.margenPct === null ? null : t(`${F}.margenPct`, { pct: numero(r.margenPct, 1) }) },
    { clave: 'ticket', etiqueta: t(`${F}.ticket`), valor: r.ticketPromedio === null ? '—' : pesos(r.ticketPromedio),
      contexto: r.tickets === null ? null : t(`${F}.comprasCorto`, { n: numero(r.tickets, 1) }) },
    { clave: 'puesto', etiqueta: t(`${F}.puesto`), valor: a?.puesto ? numero(a.puesto) : '—',
      contexto: a?.puesto ? t(`${F}.deVip`, { de: numero(a.de) }) : null, ayuda: a?.puesto ? t(`${F}.puestoNota`) : undefined },
  ]
}

export type DatoDeQuienEs = {
  clave: 'sexo' | 'edad' | 'sucursal' | 'canal' | 'tipo' | 'ultima'
  /** Lo que dice el lector de pantalla antes del dato (a la vista va solo el dato). */
  etiqueta: string
  texto: string
  /** Lo que se lee al pasar el mouse (el tramo de edad, el «Acá va» del canal). */
  titulo?: string
}

/** Quién es, en una línea de datos chicos: sexo, edad, sucursal, tienda o web, tipo de cliente y el último mes con
 *  compra. Lo que no se sabe no ocupa lugar. Pura. */
export function quienEsDeLaFicha(t: Traducir, idioma: string | undefined, c: ClienteVip | null,
                                 p: PerfilDelCliente | null | undefined, persona: PersonaDeLaFichaVip | null | undefined): DatoDeQuienEs[] {
  const datos: DatoDeQuienEs[] = []
  if (persona?.sexo) datos.push({ clave: 'sexo', etiqueta: t(`${F}.sexo`), texto: etiquetaEn(t, persona.sexo) })
  const tramo = persona?.tramo ? t(`${F}.tramo`, { tramo: etiquetaEn(t, persona.tramo) }) : undefined
  const edad = persona?.edad_aproximada
  if (edad) datos.push({ clave: 'edad', etiqueta: t(`${F}.edad`), texto: t(`${F}.edadEntre`, { desde: edad.desde, hasta: edad.hasta }), titulo: tramo })
  else if (tramo) datos.push({ clave: 'edad', etiqueta: t(`${F}.edad`), texto: tramo })
  const sucursal = p?.sucursal ?? c?.sucursal
  if (sucursal) datos.push({ clave: 'sucursal', etiqueta: t(`${F}.sucursal`), texto: sucursal })
  if (c || p) {
    const canal = canalDeLaFicha(p ?? null, c?.parte_ecommerce ?? 0)
    // El «Acá va» del canal es largo: en la línea va corto y entero al pasar el mouse.
    if (p?.hay_canal === false) datos.push({ clave: 'canal', etiqueta: t(`${F}.canal`), texto: t(`${F}.canalAcaVa`), titulo: canal })
    else datos.push({ clave: 'canal', etiqueta: t(`${F}.canal`), texto: canal })
  }
  if (p?.tipo) datos.push({ clave: 'tipo', etiqueta: t(`${F}.tipo`), texto: t(`${F}.tipoCorto`, { tipo: etiquetaEn(t, p.tipo) }) })
  if (c?.ultimo_mes) datos.push({ clave: 'ultima', etiqueta: t(`${F}.ultimaCompra`), texto: t(`${F}.ultimaCompraEn`, { mes: mesEn(c.ultimo_mes, idioma) }) })
  return datos
}

// ---------------------------------------------------------------------------
// Lo que compró cada mes, con el estado de cada mes
// ---------------------------------------------------------------------------

/** Cuántos meses entran en el gráfico: 13, así el mismo mes del año anterior queda a la vista (la alerta «mucho menos
 *  que hace un año» compara esos dos). */
export const MESES_DEL_GRAFICO = 13

export type EstadoDelMes = 'alerta' | 'sin_alertas' | 'sin_medir'

export type MesDelGrafico = {
  mes: string; venta: number
  /** En alerta (alguna alerta ese mes), sin alertas, o sin medir (antes de que se guardaran las alertas). */
  estado: EstadoDelMes
  tipos: TipoDeAlerta[]
  /** El estado de la lista en ese mes (Creciendo, Bajando…), como lo calcula «Qué ofrecerle»; null si no estaba. */
  segmento: string | null
}

const absoluto = (x: string) => Number(x.slice(0, 4)) * 12 + Number(x.slice(5, 7)) - 1
const deAbsoluto = (n: number) => `${Math.floor(n / 12)}-${String((n % 12) + 1).padStart(2, '0')}`

/** Los meses del gráfico: hasta `hasta`, los últimos 13 (desde la primera compra si es más nuevo), con lo que compró
 *  (un mes sin fila es un mes sin compras), el estado de las alertas de ese mes y el estado de la lista. Pura. */
export function mesesDelGrafico(meses: MesDeCliente[], hasta: string, historia: { mes: string; tipos: TipoDeAlerta[] }[] | null | undefined,
                                estados: { mes: string; estado: string | null }[] | null | undefined, n = MESES_DEL_GRAFICO): MesDelGrafico[] {
  const fin = absoluto(hasta)
  const venta = new Map(meses.map((m) => [m.mes, Math.max(0, m.venta)]))
  const conCompra = meses.filter((m) => m.venta > 0).map((m) => absoluto(m.mes))
  if (!conCompra.length) return []
  const inicio = Math.max(fin - n + 1, Math.min(...conCompra))
  const alertas = new Map((historia ?? []).map((h) => [h.mes, h.tipos]))
  const segmento = new Map((estados ?? []).map((e) => [e.mes, e.estado]))
  const salida: MesDelGrafico[] = []
  for (let x = inicio; x <= fin; x++) {
    const mes = deAbsoluto(x)
    const tipos = alertas.get(mes)
    salida.push({
      mes, venta: venta.get(mes) ?? 0, tipos: tipos ?? [],
      estado: tipos === undefined ? 'sin_medir' : tipos.length ? 'alerta' : 'sin_alertas',
      segmento: segmento.get(mes) ?? null,
    })
  }
  return salida
}

/** Dónde va la línea de su promedio: los 12 meses antes del mes de las alertas (con los que el servidor lo calcula), los
 *  que estén en el gráfico. Null si no hay promedio o no cae ningún mes. Pura. */
export function tramoDelPromedio(grafico: MesDelGrafico[], mesDeLasAlertas: string, promedio: number): { desde: number; hasta: number } | null {
  if (!(promedio > 0)) return null
  const m = absoluto(mesDeLasAlertas)
  const dentro = grafico.map((g, i) => ({ i, x: absoluto(g.mes) })).filter((g) => g.x >= m - 12 && g.x <= m - 1)
  return dentro.length ? { desde: dentro[0].i, hasta: dentro[dentro.length - 1].i } : null
}

/** El nombre de un mes en el eje: el corto («nov») y, en el primero y en enero, el año abajo. Pura. */
export function mesDelEjeDeLaFicha(mes: string, indice: number, idioma: string | undefined): { mes: string; anio: string | null } {
  const m = Number(mes.slice(5, 7))
  return { mes: nombreDelMes(m - 1, idioma, true), anio: indice === 0 || m === 1 ? mes.slice(0, 4) : null }
}

// ---------------------------------------------------------------------------
// El ritmo, en datos chicos debajo del gráfico
// ---------------------------------------------------------------------------

export type DatoDelRitmo = { clave: 'dias' | 'meses' | 'pausa' | 'fuertes' | 'esperado'; texto: string }

/** Cómo compra, en datos chicos: los días que viene los meses que compra, en cuántos meses compró, la pausa más larga
 *  (también la de ahora), sus meses más fuertes y lo esperado para el mes que viene (una estimación). Pura. */
export function ritmoEnDatos(t: Traducir, idioma: string | undefined, r: Ritmo, pausaDeAhora: number, esperado: number | null): DatoDelRitmo[] {
  const datos: DatoDelRitmo[] = []
  if (r.dias !== null) datos.push({ clave: 'dias', texto: t(`${F}.ritmoDias`, { n: numero(r.dias, 1) }) })
  datos.push({ clave: 'meses', texto: t(`${F}.ritmoMeses`, { n: r.mesesConCompra, de: r.de }) })
  const pausa = Math.max(r.pausaMasLarga, pausaDeAhora)
  datos.push({ clave: 'pausa', texto: pausa === 0 ? t(`${F}.ritmoSinPausas`)
    : t(`${F}.ritmoPausa`, { pausa: pausa === 1 ? t(`${K}.unMes`) : t(`${K}.nMeses`, { n: pausa }) }) })
  datos.push({ clave: 'fuertes', texto: r.mesesFuertes.length
    ? t(`${F}.ritmoFuertes`, { meses: r.mesesFuertes.map((k) => nombreDelMes(k, idioma, true)).join(', ') }) : t(`${F}.parejo`) })
  if (esperado !== null && esperado !== undefined) datos.push({ clave: 'esperado', texto: t(`${F}.esperadoCorto`, { plata: pesos(esperado) }) })
  return datos
}

// ---------------------------------------------------------------------------
// Las alertas, una por renglón, y qué ofrecerle, en un solo lugar
// ---------------------------------------------------------------------------

export type RenglonDeAlerta = { tipo: TipoDeAlerta; titulo: string; numero: string | null }

/** Cada alerta en un renglón: su nombre y lo que deja de gastar por mes (si el servidor lo manda). Pura. */
export function renglonesDeAlertas(t: Traducir, a: ConAlertas): RenglonDeAlerta[] {
  return a.alertas.map((x) => ({
    tipo: x.tipo, titulo: t(`${K}.tipo.${x.tipo}`),
    numero: x.plata ? t(`${F}.menosPorMes`, { plata: pesos(x.plata) }) : null,
  }))
}

/** Qué ofrecerle por cada alerta, sin repetir la misma sugerencia (va en la pestaña «Qué ofrecerle», junto con las
 *  ofertas del mes y lo de Valentina). Pura. */
export function ofrecerPorLasAlertas(t: Traducir, a: ConAlertas | null): { tipo: TipoDeAlerta; texto: string }[] {
  if (!a) return []
  const vistas = new Set<string>()
  return a.alertas.map((x) => ({ tipo: x.tipo, texto: queHacerEn(t, x.tipo, x.datos, a.categoria_principal) }))
    .filter((x) => (vistas.has(x.texto) ? false : (vistas.add(x.texto), true)))
}

/** Si dos montos se ven iguales en pesos enteros (para no mostrar dos veces el mismo número con otro nombre). Pura. */
export const mismaPlata = (x: number | null | undefined, y: number | null | undefined) =>
  x !== null && x !== undefined && y !== null && y !== undefined && Math.round(x) === Math.round(y)

/** Lo que el cliente gasta y viene contra los que gastan parecido, como variación (su número ya está arriba: acá va el
 *  de ellos y cuánto más o menos es él). Los días, por mes del año (los meses sin compras cuentan cero), como la
 *  mediana de los parecidos. Pura. */
export function contraLosParecidos(r: Ritmo, p: NonNullable<ConAlertas['parecidos']>): { clave: 'gasto' | 'dias'; ellos: string; variacion: number | null }[] {
  const pct = (el: number, ellos: number) => (ellos > 0 ? (100 * (el - ellos)) / ellos : null)
  const dias = ((r.dias ?? 0) * r.mesesConCompra) / 12
  return [
    { clave: 'gasto', ellos: pesos(p.gasto), variacion: pct(r.gastoPorMes, p.gasto) },
    { clave: 'dias', ellos: numero(p.dias, 1), variacion: pct(dias, p.dias) },
  ]
}

/** Todo lo que la ficha muestra a la vista en el encabezado y el resumen, como se lee (para probar que ningún dato se
 *  repite). Pura. */
export function datosALaVista(t: Traducir, idioma: string | undefined, x: {
  cliente: ClienteVip | null; perfil?: PerfilDelCliente | null; persona?: PersonaDeLaFichaVip | null
  meses: MesDeCliente[]; a: ConAlertas | null; ultimoMes: string; ritmo: Ritmo
}): string[] {
  return [
    ...indicadoresDeLaFicha(t, x.ritmo, x.a).flatMap((i) => [i.valor, i.contexto ?? '']),
    ...quienEsDeLaFicha(t, idioma, x.cliente, x.perfil, x.persona).map((d) => d.texto),
    ...(x.a ? renglonesDeAlertas(t, x.a).map((r) => r.numero ?? '') : []),
    ...ritmoEnDatos(t, idioma, x.ritmo, x.a?.pausa ?? 0, x.cliente?.venta_esperada ?? null).map((d) => d.texto),
  ].filter(Boolean)
}
