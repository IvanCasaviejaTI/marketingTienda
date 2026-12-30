// Pruebas de la ficha de un cliente VIP, limpia (30/12/2026): npm run test:clientes-vip
// Qué va en el encabezado (cuatro números y quién es en una línea), que ningún dato se repite, los meses del gráfico
// con el estado de cada uno, el ritmo en datos chicos, qué ofrecerle en un solo lugar y las pestañas con el teclado.
// Todos los números y los clientes son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { ritmoDe } from './alertas'
import {
  MESES_DEL_GRAFICO, PESTANAS_DE_LA_FICHA, contraLosParecidos, datosALaVista, indicadoresDeLaFicha, mesDelEjeDeLaFicha, mesesDelGrafico,
  mismaPlata, ofrecerPorLasAlertas, pestanaConLaTecla, quienEsDeLaFicha, renglonesDeAlertas, ritmoEnDatos, tramoDelPromedio, type ConAlertas,
} from './ficha'
import type { Traducir } from './filtro'
import type { ClienteVip, MesDeCliente, PerfilDelCliente, PersonaDeLaFichaVip } from './tipos'

let pasaron = 0
function prueba(nombre: string, fn: () => void) { fn(); pasaron++; console.log('  ✓', nombre) }
type Nodo = { [k: string]: Nodo | string }
const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
/** Un traductor estricto: falla si falta una clave o un {{dato}} de la frase. */
function traductor(idioma: string): Traducir {
  const d = JSON.parse(leer(`lib/locales/${idioma}.json`)) as Nodo
  return ((clave: string, v: Record<string, unknown> = {}) => {
    let n: Nodo | string | undefined = d
    for (const k of clave.split('.')) n = typeof n === 'object' ? n[k] : undefined
    assert.equal(typeof n, 'string', `${idioma}: falta ${clave}`)
    return String(n).replace(/\{\{(\w+)\}\}/g, (_, k) => { assert.ok(k in v, `${clave}: falta {{${k}}}`); return String(v[k]) })
  }) as Traducir
}
const es = traductor('es'); const en = traductor('en'); const pt = traductor('pt')

const mes = (m: string, venta: number, x: Partial<MesDeCliente> = {}): MesDeCliente => ({
  mes: m, venta, margen: venta * 0.38, unidades: 10, tickets: 20, dias: 12, venta_ecommerce: 0, venta_smart: 0, venta_marca_propia: 0,
  sucursal: null, categorias: [], ...x })
// Un cliente inventado: compró todos los meses de dic 2024 a oct 2026 y en nov 2026 casi nada.
const MESES = [
  ...Array.from({ length: 23 }, (_, i) => { const x = 2024 * 12 + 11 + i; return mes(`${Math.floor(x / 12)}-${String((x % 12) + 1).padStart(2, '0')}`, 200_000 + (i % 5) * 10_000) }),
  mes('2026-11', 1_000, { tickets: 3, dias: 3 }),
]
const CLIENTE: ClienteVip = {
  id_cliente: 1, segmento: 'Creciendo', riesgo: 0, venta_esperada: 90_000, venta_12m: 0, venta_3m: 0, venta_3m_antes: 0, margen_12m: 0,
  tickets_12m: 0, meses_con_compra: 12, ultimo_mes: '2026-11', sucursal: 'Sucursal Uno', categoria: 'FRESCOS', parte_ecommerce: 0,
}
const PERFIL: PerfilDelCliente = { mes: '2026-11', sucursal: 'Sucursal Uno', canal: 'Salón', online_pct: 0, hay_canal: true, estado: 'Creciendo', quintil: 5, tipo: 'Mixto', venta_12m: 0 }
const PERSONA: PersonaDeLaFichaVip = {
  sexo: 'Masculino', tramo: '55 a 64', edad_aproximada: { desde: 58, hasta: 59, texto: '58 o 59 años' }, fecha_rara: false,
  fuente_sexo: null, fuente_edad: null, regla: '',
}
const ALERTAS: ConAlertas = {
  mes: '2026-11', mes_abierto: null, estado: 'alerta', desde: '2026-11', plata: 199_000, promedio: 200_000, ahora: 1_000, pausa: 0, pausa_antes: 0,
  alertas: [
    { tipo: 'mes', motivo: '', datos: { mes: '2026-11', mes_antes: '2025-11', ahora: 1_000, anio_antes: 400_000 }, plata: 199_000, que_hacer: '' },
    { tipo: 'categoria', motivo: '', datos: { categoria: 'BEBIDAS', cat_antes: 20_000, cat_ahora: 9_000 }, plata: 11_000, que_hacer: '' },
  ],
  categoria_principal: 'FRESCOS', categorias: [], no_vinieron: [], dejo_de_comprar: [],
  historia: [{ mes: '2026-01', tipos: [] }, { mes: '2026-07', tipos: ['categoria'] }, { mes: '2026-11', tipos: ['mes', 'categoria'] }],
  puesto: 3, de: 5_000, gasto_12m: 0, parecidos: { quinto: 5, clientes: 1_000, dias: 10, gasto: 40_000, categorias: 10 },
}
const R = ritmoDe(MESES, '2026-11')

prueba('el encabezado: lo que gastó, el margen, la compra promedio y el puesto, en ese orden y con su renglón chico', () => {
  const i = indicadoresDeLaFicha(es, R, ALERTAS)
  assert.deepEqual(i.map((x) => x.clave), ['gasto', 'margen', 'ticket', 'puesto'])
  assert.equal(i[0].valor, `$ ${Math.round(R.gastoPorMes * 12).toLocaleString('es-UY')}`)
  assert.match(i[0].contexto ?? '', /por mes$/)
  assert.match(i[1].contexto ?? '', /% de la venta$/)
  assert.match(i[2].contexto ?? '', /compras por mes$/)
  assert.equal(i[3].valor, '3')
  assert.equal(i[3].contexto, 'de 5.000')
  assert.equal(i[3].ayuda, 'Por lo que gastó en 12 meses.')
  // Sin alertas calculadas (o sin puesto): una raya, sin renglón.
  const sin = indicadoresDeLaFicha(es, R, null)[3]
  assert.equal(sin.valor, '—'); assert.equal(sin.contexto, null)
  // Sin compras: nada inventado.
  const vacio = indicadoresDeLaFicha(es, ritmoDe([], '2026-11'), null)
  assert.equal(vacio[2].valor, '—'); assert.equal(vacio[2].contexto, null); assert.equal(vacio[1].contexto, null)
})

prueba('quién es va en una línea de datos chicos, y lo que no se sabe no ocupa lugar', () => {
  const q = quienEsDeLaFicha(es, 'es', CLIENTE, PERFIL, PERSONA)
  assert.deepEqual(q.map((x) => x.texto), ['Masculino', '58 o 59 años', 'Sucursal Uno', 'Salón (0% online)', 'Tipo Mixto', 'Última compra: noviembre 2026'])
  // El tramo, al pasar el mouse; la etiqueta, para el lector de pantalla.
  assert.equal(q[1].titulo, 'Tramo de 55 a 64')
  assert.deepEqual(q.map((x) => x.etiqueta), ['Sexo', 'Edad', 'Sucursal', 'Tienda o web', 'Tipo de cliente', 'Último mes con compra'])
  // Sin persona (Fidelidad todavía no la subió): ni sexo ni edad, y nada de «—».
  const sinPersona = quienEsDeLaFicha(es, 'es', CLIENTE, PERFIL, null)
  assert.deepEqual(sinPersona.map((x) => x.clave), ['sucursal', 'canal', 'tipo', 'ultima'])
  assert.ok(sinPersona.every((x) => x.texto !== '—'))
  // Solo el tramo: el tramo.
  assert.equal(quienEsDeLaFicha(es, 'es', CLIENTE, PERFIL, { ...PERSONA, edad_aproximada: null })[1].texto, 'Tramo de 55 a 64')
  // El «Acá va» del canal va corto en la línea y entero al pasar el mouse.
  const acaVa = quienEsDeLaFicha(es, 'es', CLIENTE, { ...PERFIL, hay_canal: false }, PERSONA).find((x) => x.clave === 'canal')
  assert.equal(acaVa?.texto, 'Canal: Acá va'); assert.match(acaVa?.titulo ?? '', /^Acá va: el archivo no trae/)
})

prueba('ningún dato se repite: el puesto, lo que deja de gastar y lo que gasta por mes van una sola vez', () => {
  const vista = datosALaVista(es, 'es', { cliente: CLIENTE, perfil: PERFIL, persona: PERSONA, meses: MESES, a: ALERTAS, ultimoMes: '2026-11', ritmo: R })
  const repetidos = vista.filter((x, i) => vista.indexOf(x) !== i)
  assert.deepEqual(repetidos, [], `repetidos: ${repetidos.join(' | ')}`)
  // Lo que deja de gastar está en su alerta y no también en «Cuánto vale» (antes iba en los dos).
  assert.equal(vista.filter((x) => x.includes('199.000')).length, 1)
  // El puesto: en el encabezado (antes, también arriba de todo y en «Quién es»).
  assert.equal(vista.filter((x) => x.includes('5.000')).length, 1)
  // Lo que gasta por mes: una vez.
  const porMes = `$ ${Math.round(R.gastoPorMes).toLocaleString('es-UY')}`
  assert.equal(vista.filter((x) => x.includes(porMes)).length, 1)
  // Y la ficha ya no arma el encabezado viejo (la bajada del puesto ni «Deja de gastar»).
  const ficha = leer('components/clientes-vip/FichaVip.tsx')
  for (const viejo of ['puestoLargo', 'dejaDeGastar', 'cuantoVale', 'function QuienEs', 'function SuRitmo', 'function Historia']) assert.ok(!ficha.includes(viejo), viejo)
  // El mismo gasto por mes con otro nombre en «Qué ofrecerle», tampoco.
  assert.ok(mismaPlata(150_000.4, 150_000) && !mismaPlata(150_000, 140_000) && !mismaPlata(null, 0))
  assert.ok(leer('components/clientes-vip/QueOfrecerle.tsx').includes('!mismaPlata(o.gasto_mensual, gastoDeLaFicha)'))
})

prueba('las alertas, una por renglón con su plata; qué ofrecerle por cada una, sin repetir y en un solo lugar', () => {
  assert.deepEqual(renglonesDeAlertas(es, ALERTAS), [
    { tipo: 'mes', titulo: 'Mucho menos que hace un año', numero: '−$ 199.000 por mes' },
    { tipo: 'categoria', titulo: 'Se le cayó una categoría', numero: '−$ 11.000 por mes' },
  ])
  // Una alerta sin plata (un servidor de otra versión): el renglón sin número.
  assert.equal(renglonesDeAlertas(es, { ...ALERTAS, alertas: [{ ...ALERTAS.alertas[0], plata: null }] })[0].numero, null)
  assert.deepEqual(ofrecerPorLasAlertas(es, ALERTAS).map((x) => x.texto), [
    'Un cupón de Frescos para este mes: es lo que más compraba.', 'Un cupón de Bebidas, que es lo que dejó de llevar.'])
  // La misma sugerencia dos veces, una sola.
  const doble = { ...ALERTAS, alertas: [ALERTAS.alertas[1], { ...ALERTAS.alertas[1], tipo: 'categoria' as const }] }
  assert.equal(ofrecerPorLasAlertas(es, doble).length, 1)
  assert.deepEqual(ofrecerPorLasAlertas(es, null), [])
  // En la ficha, el «Qué ofrecerle» de las alertas ya no va adentro de cada alerta: va en su pestaña, con las ofertas.
  const ficha = leer('components/clientes-vip/FichaVip.tsx')
  assert.ok(!ficha.includes('queHacerEn(') && ficha.includes('<PorSusAlertas a={a} />') && ficha.includes('<QueOfrecerle id={id}'))
  // Cada alerta se abre y se cierra (aria-expanded, animado) y la aclaración larga va detrás de ⓘ.
  assert.ok(ficha.includes('aria-expanded={abierto}') && ficha.includes('<Animado abierto={abierto} id={cuerpo}>'))
  assert.ok(ficha.includes('<BotonDeAyuda abierto={ayuda}') && ficha.includes('<Animado abierto={ayuda}'))
})

prueba('el gráfico: los últimos 13 meses, un mes sin fila es cero, y el estado de cada mes', () => {
  const g = mesesDelGrafico(MESES, '2026-11', ALERTAS.historia, [{ mes: '2026-11', estado: 'Creciendo' }, { mes: '2026-10', estado: null }])
  assert.equal(g.length, MESES_DEL_GRAFICO)
  assert.equal(g[0].mes, '2025-11')            // el mismo mes del año anterior queda a la vista
  assert.equal(g[12].mes, '2026-11')
  assert.equal(g[12].venta, 1_000)
  assert.equal(g[12].estado, 'alerta'); assert.deepEqual(g[12].tipos, ['mes', 'categoria'])
  assert.equal(g.find((x) => x.mes === '2026-07')?.estado, 'alerta')
  assert.equal(g.find((x) => x.mes === '2026-01')?.estado, 'sin_alertas')
  // Antes de que se guardaran las alertas (o un mes que no está en la historia): sin medir, no «sin alertas».
  assert.equal(g[0].estado, 'sin_medir')
  assert.equal(g.find((x) => x.mes === '2026-08')?.estado, 'sin_medir')
  // El estado de la lista de cada mes (lo que antes era la tira de «Qué ofrecerle»).
  assert.equal(g[12].segmento, 'Creciendo'); assert.equal(g[11].segmento, null)
  // Un mes del medio sin compras es cero.
  const conHueco = mesesDelGrafico([mes('2026-01', 100), mes('2026-03', 100)], '2026-03', null, null)
  assert.deepEqual(conHueco.map((x) => [x.mes, x.venta, x.estado]), [['2026-01', 100, 'sin_medir'], ['2026-02', 0, 'sin_medir'], ['2026-03', 100, 'sin_medir']])
  // Un cliente nuevo: desde su primera compra. Sin compras: nada.
  assert.equal(mesesDelGrafico([mes('2026-09', 100)], '2026-11', null, null).length, 3)
  assert.deepEqual(mesesDelGrafico([], '2026-11', null, null), [])
  // La línea de su promedio: los 12 meses antes del mes de las alertas (en el gráfico de 13, los primeros 12).
  assert.deepEqual(tramoDelPromedio(g, '2026-11', 200_000), { desde: 0, hasta: 11 })
  assert.equal(tramoDelPromedio(g, '2026-11', 0), null)
  assert.equal(tramoDelPromedio(mesesDelGrafico([mes('2026-11', 1)], '2026-11', null, null), '2026-11', 10), null)
  // El eje: el mes corto y, en el primero y en enero, el año.
  assert.deepEqual(mesDelEjeDeLaFicha('2025-11', 0, 'es'), { mes: 'nov', anio: '2025' })
  assert.deepEqual(mesDelEjeDeLaFicha('2025-12', 1, 'es'), { mes: 'dic', anio: null })
  assert.deepEqual(mesDelEjeDeLaFicha('2026-01', 2, 'es'), { mes: 'ene', anio: '2026' })
})

prueba('el ritmo en datos chicos: días, meses con compra, la pausa (también la de ahora), los meses fuertes y lo esperado', () => {
  const d = ritmoEnDatos(es, 'es', R, 0, 90_000)
  assert.deepEqual(d.map((x) => x.clave), ['dias', 'meses', 'pausa', 'fuertes', 'esperado'])
  assert.equal(d[1].texto, 'Compró en 12 de 12 meses')
  assert.equal(d[2].texto, 'Sin pausas')
  assert.equal(d[4].texto, 'Esperado el próximo mes: $ 90.000')
  // La pausa de ahora cuenta aunque sea más larga que las de antes.
  assert.equal(ritmoEnDatos(es, 'es', R, 3, null).find((x) => x.clave === 'pausa')?.texto, 'Pausa más larga: 3 meses')
  assert.equal(ritmoEnDatos(es, 'es', R, 1, null).find((x) => x.clave === 'pausa')?.texto, 'Pausa más larga: un mes')
  // Sin estimación, no va.
  assert.ok(!ritmoEnDatos(es, 'es', R, 0, null).some((x) => x.clave === 'esperado'))
  // Parejo todo el año, sin punto (va en una línea de datos).
  assert.equal(ritmoEnDatos(es, 'es', { ...R, mesesFuertes: [] }, 0, null).find((x) => x.clave === 'fuertes')?.texto, 'Compra parejo todo el año')
  assert.equal(ritmoEnDatos(es, 'es', { ...R, mesesFuertes: [11, 0] }, 0, null).find((x) => x.clave === 'fuertes')?.texto, 'Más fuerte en dic, ene')
})

prueba('contra los que gastan parecido: lo de ellos y cuánto más o menos es él (su número ya está arriba)', () => {
  const [gasto, dias] = contraLosParecidos({ ...R, gastoPorMes: 80_000, dias: 10, mesesConCompra: 12 }, ALERTAS.parecidos!)
  assert.equal(gasto.ellos, '$ 40.000'); assert.equal(gasto.variacion, 100)
  assert.equal(dias.ellos, '10,0'); assert.ok(Math.abs(dias.variacion ?? 1) < 1e-9)
  // Los días, por mes del año: si compró 6 de 12 meses, cuentan la mitad.
  assert.ok(Math.abs((contraLosParecidos({ ...R, dias: 10, mesesConCompra: 6 }, ALERTAS.parecidos!)[1].variacion ?? 0) + 50) < 1e-9)
  assert.equal(contraLosParecidos(R, { ...ALERTAS.parecidos!, gasto: 0 })[0].variacion, null)
})

prueba('las pestañas: Resumen, Compras y Qué ofrecerle, y se recorren con las flechas, Inicio y Fin', () => {
  assert.deepEqual([...PESTANAS_DE_LA_FICHA], ['resumen', 'compras', 'ofrecer'])
  assert.equal(pestanaConLaTecla('resumen', 'ArrowRight'), 'compras')
  assert.equal(pestanaConLaTecla('ofrecer', 'ArrowRight'), 'resumen')
  assert.equal(pestanaConLaTecla('resumen', 'ArrowLeft'), 'ofrecer')
  assert.equal(pestanaConLaTecla('compras', 'Home'), 'resumen')
  assert.equal(pestanaConLaTecla('resumen', 'End'), 'ofrecer')
  assert.equal(pestanaConLaTecla('resumen', 'Enter'), null)
  const ficha = leer('components/clientes-vip/FichaVip.tsx')
  assert.ok(ficha.includes('role="tablist"') && ficha.includes('role="tab"') && ficha.includes('role="tabpanel"') && ficha.includes('aria-selected={pestana === p}'))
  // En el celular, una hoja a pantalla completa, con botones de 44 px; en la compu, arriba (cambiar de pestaña no mueve
  // la barra de pestañas).
  assert.ok(ficha.includes('ancho="grande" hoja arriba>') && ficha.includes('min-h-[44px]'))
  assert.ok(leer('components/ui/Ventana.tsx').includes("${arriba ? 'md:items-start md:px-6 md:pb-6 md:pt-[6vh]' : 'md:items-center md:p-6'}"))
})

prueba('el gráfico de los meses reemplaza a los cuadraditos y a la tira de estados, y se lee sin el gráfico', () => {
  const g = leer('components/clientes-vip/MesesDelCliente.tsx')
  // Cada color con su nombre en la leyenda, los números en una tabla y el estado de la lista en su columna.
  assert.ok(g.includes('t(`${F}.leyenda.${e}`)') && g.includes('<table') && g.includes('t(`${F}.columnas.estado`)'))
  assert.ok(g.includes('role="img" aria-label={resumen}') && g.includes('<VerMas abierto={verTabla}'))
  // Las barras, finas y con la punta redondeada (dataviz): como máximo 24 px y 4 px de radio arriba.
  assert.ok(g.includes('w-[min(24px,64%)] rounded-t-[4px]'))
  const q = leer('components/clientes-vip/QueOfrecerle.tsx')
  assert.ok(!q.includes('TiraDeEstados') && !q.includes('clientesVip.ficha.estadosLista'))
})

prueba('los textos nuevos de la ficha están en es, en y pt', () => {
  for (const t of [es, en, pt]) {
    indicadoresDeLaFicha(t, R, ALERTAS); quienEsDeLaFicha(t, 'es', CLIENTE, { ...PERFIL, hay_canal: false }, PERSONA)
    renglonesDeAlertas(t, ALERTAS); ofrecerPorLasAlertas(t, ALERTAS); ritmoEnDatos(t, 'es', R, 2, 1)
    for (const p of PESTANAS_DE_LA_FICHA) t(`clientesVip.alertas.ficha.pestanas.${p}`)
    for (const e of ['alerta', 'sin_alertas', 'sin_medir']) t(`clientesVip.alertas.ficha.leyenda.${e}`)
    for (const c of ['mes', 'compro', 'como', 'estado']) t(`clientesVip.alertas.ficha.columnas.${c}`)
    for (const k of ['pestanasEtiqueta', 'susAlertas', 'queQuiereDecir', 'verQueOfrecerle', 'cadaMes', 'porSusAlertas', 'quienEs', 'ritmo']) t(`clientesVip.alertas.ficha.${k}`)
    t('clientesVip.alertas.ficha.promedio', { plata: 1 }); t('clientesVip.alertas.ficha.graficoEtiqueta', { desde: 1, hasta: 2, n: 3 })
    t('clientesVip.alertas.ficha.antesAhoraCorto', { antes: 1, ahora: 2 }); t('clientesVip.alertas.ficha.haceUnAnio', { plata: 1 })
    t('clientesVip.alertas.ficha.losParecidosValor', { valor: 1 }); t('clientesVip.ficha.ofertas')
  }
})

console.log(`ficha: ${pasaron} pruebas OK`)
