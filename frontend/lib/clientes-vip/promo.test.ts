// Pruebas de «Compras con promoción» (Ecosistema, etapa 4, 30/12/2026): npm run test:clientes-vip
// La ficha y el Resumen dicen «Acá va» mientras no llega la promoción de cada línea; cuando llega, lo de cada cliente y
// el total del mes, sin montos con menos de 10 clientes y avisando que no se filtra. Y la carga: qué columnas se
// reconocen, qué línea es con promoción y cómo viaja a la tanda. Todos los números y los clientes son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { adivinarColumnas, nombresRepetidos, reconocer } from './columnas'
import type { Traducir } from './filtro'
import { promoDelMesEnLinea, promoEnLaFicha } from './promo'
import { esConPromocion, filasParaSubir, hayPorcentaje, Resumidor, type FilaResumen } from './resumen'
import { mesLargo, type PromoDelClienteVip, type PromoDelMesVip } from './tipos'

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
const servidor = (JSON.parse(leer('lib/locales/es.json')) as { clientesVip: { servidor: Nodo } }).clientesVip.servidor
const ACA_VA = (servidor.acaVa as Nodo).promo as string
const REGLA = servidor.reglaPromo as string

// ---------------------------------------------------------------------------
// La ficha y el Resumen
// ---------------------------------------------------------------------------

prueba('sin el dato, la ficha y el Resumen dicen «Acá va» (traducido) y ningún número', () => {
  const p: PromoDelClienteVip = { hay: false, aca_va: ACA_VA, aca_va_clave: 'clientesVip.servidor.acaVa.promo' }
  const f = promoEnLaFicha(es, 'es', p)
  assert.deepEqual(f, { tipo: 'acaVa', texto: ACA_VA })
  assert.ok(ACA_VA.startsWith('Acá va') && !/\d/.test(ACA_VA))
  assert.notEqual((promoEnLaFicha(en, 'en', p) as { texto: string }).texto, ACA_VA)
  const m: PromoDelMesVip = { mes: '2026-11', hay: false, aca_va: ACA_VA, aca_va_clave: 'clientesVip.servidor.acaVa.promo' }
  assert.deepEqual(promoDelMesEnLinea(es, 'es', m, false), { tipo: 'acaVa', texto: ACA_VA })
  // Un servidor de antes no manda la promoción: no va el bloque.
  assert.equal(promoEnLaFicha(es, 'es', undefined), null)
})

const CON: PromoDelClienteVip = {
  hay: true, desde: '2026-09', hasta: '2026-11', meses_con_dato: 3, meses_con_promo: 2, compro_con_promo: true,
  venta: 300_000, venta_con_promo: 45_000, parte_con_promo: 15, descuento: 6_000, meses_con_descuento: 3,
  regla: REGLA, regla_clave: 'clientesVip.servidor.reglaPromo',
}

prueba('con el dato, la ficha dice si compró con promoción, el descuento que usó y qué parte de su compra fue', () => {
  const f = promoEnLaFicha(es, 'es', CON)
  assert.ok(f && f.tipo === 'datos')
  assert.equal(f.periodo, `${mesLargo('2026-09')} a ${mesLargo('2026-11')}`)
  assert.deepEqual(f.filas.map((x) => [x.clave, x.valor]), [['compro', 'Sí'], ['descuento', '$ 6.000'], ['parte', '15,0%']])
  assert.equal(f.filas[0].nota, 'En 2 de 3 meses')
  assert.equal(f.filas[1].nota, null)
  assert.equal(f.filas[2].nota, '$ 45.000 de $ 300.000')
  assert.equal(f.regla, REGLA)
  // En los tres idiomas, sin claves que falten.
  for (const t of [en, pt]) assert.ok(promoEnLaFicha(t, 'en', CON))
})

prueba('sin el monto del descuento no hay un $ 0 inventado: dice que el archivo no lo trae', () => {
  const f = promoEnLaFicha(es, 'es', { ...CON, descuento: null, meses_con_descuento: 0 })
  assert.ok(f && f.tipo === 'datos')
  assert.deepEqual([f.filas[1].valor, f.filas[1].nota], ['—', 'El archivo no trae el monto del descuento.'])
  // Con el monto en algunos meses, lo dice.
  const g = promoEnLaFicha(es, 'es', { ...CON, meses_con_descuento: 1, descuento: 2_000 })
  assert.ok(g && g.tipo === 'datos' && g.filas[1].nota?.includes('1'))
  // Un solo mes con el dato: el mes, sin «en N de M meses».
  const h = promoEnLaFicha(es, 'es', { ...CON, desde: '2026-11', hasta: '2026-11', meses_con_dato: 1, meses_con_promo: 0,
    compro_con_promo: false, venta_con_promo: 0, parte_con_promo: 0, descuento: 0, meses_con_descuento: 1 })
  assert.ok(h && h.tipo === 'datos')
  assert.equal(h.periodo, 'noviembre 2026')
  assert.deepEqual([h.filas[0].valor, h.filas[0].nota], ['No', null])
})

prueba('el Resumen: cuántos VIP, qué parte de la venta y cuánto descuento; con pocos, sin montos; con filtro, lo dice', () => {
  const m: PromoDelMesVip = { mes: '2026-11', hay: true, clientes: 9_000, con_promo: 6_300, pct_clientes: 70, regla: REGLA,
    venta: 100_000_000, venta_con_promo: 22_000_000, parte_con_promo: 22, descuento: 3_500_000 }
  const l = promoDelMesEnLinea(es, 'es', m, false)
  assert.ok(l.tipo === 'datos')
  assert.equal(l.texto, '6.300 de 9.000 VIP compraron con promoción (70,0%) · 22,0% de la venta · $ 3,5 M de descuento')
  assert.deepEqual(l.notas, [])
  const filtrado = promoDelMesEnLinea(es, 'es', m, true)
  assert.ok(filtrado.tipo === 'datos' && filtrado.notas.length === 1 && filtrado.notas[0].includes('no se filtra'))
  const pocos = promoDelMesEnLinea(es, 'es', { mes: '2026-11', hay: true, clientes: 9_000, con_promo: 4, pct_clientes: 0, regla: REGLA,
    aviso: 'Menos de 10…' }, false)
  assert.ok(pocos.tipo === 'datos' && !pocos.texto.includes('$') && !pocos.texto.includes('de la venta'))
  assert.deepEqual(pocos.notas, ['Menos de 10…'])
  for (const t of [en, pt]) assert.ok(promoDelMesEnLinea(t, 'en', m, true).tipo === 'datos')
})

prueba('la ficha y el Resumen usan los textos (la ficha en «Compras», el Resumen en la entrada)', () => {
  const ficha = leer('components/clientes-vip/FichaVip.tsx')
  assert.ok(ficha.includes('promoEnLaFicha(') && ficha.includes('<ConPromocion'))
  const pagina = leer('app/(dashboard)/clientes-vip/page.tsx')
  assert.ok(pagina.includes('<PromoDelMes'))
})

// ---------------------------------------------------------------------------
// La carga
// ---------------------------------------------------------------------------

prueba('las columnas de la promoción se reconocen por sus nombres (y no se confunden con otras)', () => {
  assert.equal(reconocer('Promoción')?.campo, 'promocion')
  assert.equal(reconocer('Promo')?.campo, 'promocion')
  assert.equal(reconocer('Código de promoción')?.campo, 'promocion')
  assert.equal(reconocer('Descuento')?.campo, 'descuento')
  assert.equal(reconocer('Monto descuento')?.campo, 'descuento')
  assert.equal(reconocer('Dto.')?.campo, 'descuento')
  assert.equal(reconocer('% Descuento')?.campo, 'descuento_pct')
  assert.equal(reconocer('Descuento %')?.campo, 'descuento_pct')
  assert.equal(reconocer('Descuento (%)')?.campo, 'descuento_pct')
  assert.equal(reconocer('Precio promoción'), null)
  assert.equal(reconocer('Venta promoción'), null)
  assert.deepEqual(nombresRepetidos(), [])
  // Con dos, el sin IVA.
  const a = adivinarColumnas(['Cliente', 'Fecha', 'Venta s/IVA', 'Descuento c/IVA', 'Descuento s/IVA', 'Promoción'])
  assert.equal(a.mapa.descuento, 'descuento_sin_iva')
  assert.equal(a.mapa.promocion, 'promocion')
  // Son opcionales: no hacen preguntar.
  assert.deepEqual(Object.keys(a.dudas).filter((k) => k.startsWith('desc') || k.startsWith('promo')), [])
})

prueba('qué línea es con promoción: dice cuál, tiene descuento o un %; vacía, «No» o «0» no', () => {
  for (const s of ['2x1', 'Sí', 'SI', 'PROMO123', 'Lleve 3 pague 2']) assert.equal(esConPromocion(s), true, s)
  for (const s of ['', '  ', 'No', 'N', '0', '0,00', '-', 'Sin promoción', 'sin promo', 'Ninguna', 'N/A']) {
    assert.equal(esConPromocion(s), false, s)
  }
  assert.equal(hayPorcentaje('15%'), true)
  assert.equal(hayPorcentaje('0,5'), true)
  assert.equal(hayPorcentaje('0'), false)
  assert.equal(hayPorcentaje('0,00 %'), false)
  assert.equal(hayPorcentaje(undefined), false)
})

// Los datos de siempre (sucursal, canal, categoría, unidades y margen) más las columnas de la promoción que se prueban.
const CABECERA = 'id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA'
const linea = (cliente: number, ticket: number, fecha: string, venta: number, ...promo: string[]) =>
  [cliente, ticket, fecha, 'Sucursal Uno', 'Tienda Inglesa', 'Almacén', 1, venta, Math.round(venta / 4), ...promo].join(';')

function leerCsv(columnas: string[], lineas: string[]) {
  const r = new Resumidor(new Date(2026, 11, 15))
  r.agregarTexto([[CABECERA, ...columnas].join(';'), ...lineas].join('\n'))
  return r.terminar()
}

prueba('el lector suma por cliente y mes la venta con promoción y el descuento (sin signo; una devolución resta)', () => {
  const res = leerCsv(['Promoción', 'Descuento'], [
    linea(1, 10, '2026-11-03', 1000, '2x1', '-200'),   // con promoción: el descuento negativo cuenta igual
    linea(1, 10, '2026-11-03', 500, '', '0'),          // sin promoción
    linea(1, 11, '2026-11-20', 300, 'No', '50'),       // dice «No», pero tiene descuento: con promoción
    linea(1, 12, '2026-11-25', -300, 'No', '50'),      // la devolución de esa línea: resta
    linea(2, 20, '2026-11-04', 800, '', ''),           // nada
    linea(2, 21, '2026-10-04', 400, 'Lleve 3', ''),    // otro mes, sin monto
  ])
  const de = new Map(res.filas.map((f, i) => [`${f[0]}|${f[1]}`, res.promo[i]]))
  assert.equal(res.promo.length, res.filas.length)
  assert.deepEqual(de.get('1|2026-11'), [1000, 200])
  assert.deepEqual(de.get('2|2026-11'), [0, 0])
  assert.deepEqual(de.get('2|2026-10'), [400, 0])
  assert.deepEqual(res.promocion, { columnas: ['promocion', 'descuento'], lineas: 4, venta: 1400, descuento: 200 })
})

prueba('sin el monto (solo cuál es la promoción o el %), el descuento va en null; sin ninguna columna, nada', () => {
  const solo = leerCsv(['% Descuento'], [linea(1, 1, '2026-11-03', 1000, '15%'), linea(1, 2, '2026-11-04', 500, '0')])
  assert.deepEqual(solo.promo, [[1000, null]])
  assert.deepEqual(solo.promocion, { columnas: ['descuento_pct'], lineas: 1, venta: 1000, descuento: null })
  const sin = leerCsv([], [linea(1, 1, '2026-11-03', 1000)])
  assert.deepEqual(sin.promo, [])
  assert.equal(sin.promocion, null)
})

prueba('a la tanda: 15 datos con la promoción (la cédula o null en el 13.º); sin ella, como siempre', () => {
  const f = (id: number): FilaResumen => [id, '2026-11', 1000, 300, 1, 1, 1, 0, 0, 0, null, null]
  const filas = [f(1), f(2)]
  assert.deepEqual(filasParaSubir(filas, [], []), filas)
  assert.deepEqual(filasParaSubir(filas, [[2, '1.234.567-2']], [[100, 10], [0, null]]), [
    [...f(1), null, 100, 10],
    [...f(2), '1.234.567-2', 0, null],
  ])
  assert.deepEqual(filasParaSubir(filas, [[1, '9']], []), [[...f(1), '9'], f(2)])
  assert.throws(() => filasParaSubir(filas, [], [[1, 1]]))
})

console.log(`promo: ${pasaron} pruebas OK`)
