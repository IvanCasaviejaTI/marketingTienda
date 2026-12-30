// Pruebas de las alertas y la ficha de un cliente VIP (30/12/2026): npm run test:clientes-vip
// El motivo en una frase (en los tres idiomas), los años superpuestos (hasta tres, el más nuevo el más oscuro), el ritmo
// del cliente y qué pasó después de una acción. Todos los números y los clientes son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  ESTADOS_DEL_CLIENTE, MATIZ_DEL_CLIENTE, MATIZ_DE_LA_ALERTA, TIPOS_DE_ALERTA, alternarAnio, aniosALaVista, aniosDe, contraElAnioAnterior,
  despuesDeLaAccion, enTitulo, motivoEn, nombreDeLoElegido, nombreDelMes, pintaDelAnio, porAnio, queHacerEn, ritmoDe,
} from './alertas'
import type { Traducir } from './filtro'
import { claveDeLaLista } from './herramientas'
import type { MesDeCliente } from './tipos'

let pasaron = 0
function prueba(nombre: string, fn: () => void) { fn(); pasaron++; console.log('  ✓', nombre) }
type Nodo = { [k: string]: Nodo | string }
const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
function traductor(idioma: string): Traducir {
  const d = JSON.parse(leer(`lib/locales/${idioma}.json`)) as Nodo
  return ((clave: string, v: Record<string, unknown> = {}) => {
    let n: Nodo | string | undefined = d
    for (const k of clave.split('.')) n = typeof n === 'object' ? n[k] : undefined
    assert.equal(typeof n, 'string', `${idioma}: falta ${clave}`)
    const texto = String(n).replace(/\{\{(\w+)\}\}/g, (_, k) => { assert.ok(k in v, `${clave}: falta {{${k}}}`); return String(v[k]) })
    return texto
  }) as Traducir
}
const es = traductor('es'); const en = traductor('en'); const pt = traductor('pt')

prueba('el motivo dice qué cambió, con los números de ese cliente', () => {
  assert.equal(motivoEn(es, 'es', 'pausa', { pausa: 3, pausa_antes: 0, promedio: 57_820 }),
    'No compra hace 3 meses y hasta ahora compraba todos los meses. Gastaba $ 57.820 por mes.')
  assert.equal(motivoEn(es, 'es', 'pausa', { pausa: 2, pausa_antes: 1, promedio: 30_746 }),
    'No compra hace 2 meses y su pausa más larga había sido de un mes. Gastaba $ 30.746 por mes.')
  assert.equal(motivoEn(es, 'es', 'mes', { mes: '2026-11', mes_antes: '2025-11', ahora: 100_000, anio_antes: 200_000 }),
    'En noviembre 2026 compró $ 100.000 y en noviembre 2025 había comprado $ 200.000.')
  assert.match(motivoEn(es, 'es', 'mes', { mes: '2026-11', mes_antes: '2025-11', ahora: 0, anio_antes: 200_000 }), /no compró nada/)
  assert.equal(motivoEn(es, 'es', 'dias', { dias_ahora: 5, dias_antes: 12.5 }), 'Viene 5 días por mes y venía 12,5.')
  // La categoría viene en mayúsculas en el archivo.
  assert.equal(motivoEn(es, 'es', 'categoria', { categoria: 'POLLO', cat_antes: 21_023, cat_ahora: 5_523 }), 'De Pollo compraba $ 21.023 por mes y ahora compra $ 5.523.')
  assert.match(motivoEn(es, 'es', 'categoria', { categoria: 'POLLO', cat_antes: 21_023, cat_ahora: 0 }), /ahora no compra nada\.$/)
  // Sin los números (un servidor de otra versión): la frase del servidor.
  assert.equal(motivoEn(es, 'es', 'pausa', undefined, 'No compra hace 3 meses.'), 'No compra hace 3 meses.')
  assert.equal(motivoEn(es, 'es', 'dias', {}, 'Viene menos.'), 'Viene menos.')
})

prueba('qué ofrecerle nombra lo que dejó o lo que más compraba', () => {
  assert.equal(queHacerEn(es, 'categoria', { categoria: 'POLLO' }, 'ALMACEN'), 'Un cupón de Pollo, que es lo que dejó de llevar.')
  assert.match(queHacerEn(es, 'mes', {}, 'FRUTAS Y VERDURAS'), /^Un cupón de Frutas y verduras para este mes/)
  assert.equal(queHacerEn(es, 'mes', {}, null), 'Un cupón para este mes.')
  assert.equal(enTitulo('Carnes rojas'), 'Carnes rojas')
})

prueba('todo está en los tres idiomas y cada estado y cada alerta tienen su nombre y su color', () => {
  const claves = (n: Nodo, base = ''): string[] => Object.entries(n).flatMap(([k, v]) => (typeof v === 'string' ? [`${base}${k}`] : claves(v, `${base}${k}.`)))
  const de = (i: string) => ((JSON.parse(leer(`lib/locales/${i}.json`)) as Nodo).clientesVip as Nodo).alertas as Nodo
  const enEs = claves(de('es')).sort()
  assert.deepEqual(claves(de('en')).sort(), enEs)
  assert.deepEqual(claves(de('pt')).sort(), enEs)
  for (const t of [es, en, pt]) {
    for (const x of TIPOS_DE_ALERTA) {
      for (const k of ['tipo', 'corto', 'regla', 'accion']) t(`clientesVip.alertas.${k}.${x}`)
      assert.ok(MATIZ_DE_LA_ALERTA[x])
      assert.ok(nombreDeLoElegido(t, x))
      queHacerEn(t, x, { categoria: 'POLLO' }, 'ALMACEN'); queHacerEn(t, x, { categoria: 'POLLO' }, null)
      motivoEn(t, 'en', x, { pausa: 2, pausa_antes: 1, promedio: 1, mes: '2026-11', mes_antes: '2025-11', ahora: 1, anio_antes: 1, dias_ahora: 1, dias_antes: 4, categoria: 'A', cat_antes: 2, cat_ahora: 1 })
    }
    for (const e of ESTADOS_DEL_CLIENTE) { t(`clientesVip.alertas.estado.${e}`); assert.ok(MATIZ_DEL_CLIENTE[e]) }
    for (const x of ['todas', 'entraron', 'siguen', 'salieron', 'recuperados', 'est:su_pausa', 'cat:POLLO', 'suc:Sucursal 1']) assert.ok(nombreDeLoElegido(t, x))
    for (const k of ['alerta', 'caida', 'venta', 'esperada', 'cliente']) t(`clientesVip.alertas.orden.${k}`)
  }
  // Estar en alerta no es dejar de ser VIP, y la pantalla lo dice en la ficha y en los totales.
  assert.match(es('clientesVip.alertas.sigueSiendoVip'), /no saca a nadie de VIP/)
  for (const a of ['FichaVip', 'Alertas']) assert.ok(leer(`components/clientes-vip/${a}.tsx`).includes('${K}.sigueSiendoVip'), a)
})

prueba('un solo estado: ni el puntaje de 0 a 100 ni la probabilidad de abandono en la lista, la ficha y los grupos', () => {
  for (const a of ['ListaClientes', 'FichaVip', 'NumerosDeClientes', 'Alertas']) {
    const codigo = leer(`components/clientes-vip/${a}.tsx`).replace(/^\s*(\/\/|\*|\/\*).*$/gm, '')
    assert.ok(!/riesgo_abandono|\.riesgo\b|Puntaje/.test(codigo), a)
  }
  const gestion = leer('components/clientes-vip/Gestion.tsx')
  assert.ok(gestion.includes('x.clave !== "riesgo" && x.clave !== "frecuencia"') && !gestion.includes('venta_expuesta'))
})

prueba('los años superpuestos: hasta tres, los más nuevos solos, y los de antes con el filtro', () => {
  const hay = aniosDe([{ mes: '2025-01' }, { mes: '2026-11' }, { mes: '2025-02' }])
  assert.deepEqual(hay, [2026, 2025])
  assert.deepEqual(aniosALaVista(hay, null), [2025, 2026])
  // Entra 2028: 2025 sale solo, pero sigue estando para elegirlo.
  assert.deepEqual(aniosALaVista([2028, 2027, 2026, 2025], null), [2026, 2027, 2028])
  assert.deepEqual(aniosALaVista([2028, 2027, 2026, 2025], [2025, 2028]), [2025, 2028])
  // Un año elegido que ya no está: los de siempre.
  assert.deepEqual(aniosALaVista([2026, 2025], [2019]), [2025, 2026])
  // Con tres, el que se agrega reemplaza al más viejo de los que estaban; siempre queda uno.
  assert.deepEqual(alternarAnio([2026, 2027, 2028], 2025), [2025, 2027, 2028])
  assert.deepEqual(alternarAnio([2025, 2026], 2025), [2026])
  assert.deepEqual(alternarAnio([2026], 2026), [2026])
})

prueba('un mes sin compras es cero; uno que todavía no se cargó, no', () => {
  const f = porAnio([{ mes: '2025-02', valor: 100 }, { mes: '2025-04', valor: 80 }, { mes: '2026-02', valor: 50 }], [2025, 2026], '2026-03')
  assert.equal(f.length, 12)
  assert.equal(f[0].valores[2025], null)        // antes del primer dato
  assert.equal(f[1].valores[2025], 100)
  assert.equal(f[2].valores[2025], 0)           // en el medio: no compró
  assert.equal(f[2].valores[2026], 0)
  assert.equal(f[3].valores[2026], null)        // después del último mes cargado
  // Contra el año anterior, solo los meses que están en los dos.
  assert.deepEqual(contraElAnioAnterior(f, 2026), { ahora: 50, antes: 100, pct: -50, meses: 2 })
  assert.equal(contraElAnioAnterior(f, 2025), null)
  // Sin completar con ceros (la venta de la tienda: un mes que falta es un dato que falta).
  assert.equal(porAnio([{ mes: '2025-01', valor: 1 }, { mes: '2025-03', valor: 1 }], [2025], '2025-03', false)[1].valores[2025], null)
})

prueba('el año más nuevo es el más oscuro y el más angosto (va adelante)', () => {
  const luz = (c: string) => [1, 3, 5].reduce((s, i) => s + parseInt(c.slice(i, i + 2), 16), 0)
  const [viejo, medio, nuevo] = [0, 1, 2].map((i) => pintaDelAnio(i, 3, false))
  assert.ok(luz(nuevo.color) < luz(medio.color) && luz(medio.color) < luz(viejo.color))
  assert.ok(nuevo.ancho < medio.ancho && medio.ancho < viejo.ancho)
  // En oscuro, el más nuevo es el que más se destaca del fondo.
  const [v, m, n] = [0, 1, 2].map((i) => pintaDelAnio(i, 3, true))
  assert.ok(luz(n.color) > luz(m.color) && luz(m.color) > luz(v.color))
  // Con dos años, el más nuevo sigue siendo el más oscuro.
  assert.equal(pintaDelAnio(1, 2, false).color, nuevo.color)
  assert.equal(pintaDelAnio(0, 1, false).color, nuevo.color)
})

const mes = (m: string, venta: number, x: Partial<MesDeCliente> = {}): MesDeCliente => ({
  mes: m, venta, margen: venta / 4, unidades: 10, tickets: 4, dias: 4, venta_ecommerce: 0, venta_smart: 0, venta_marca_propia: 0, sucursal: null, categorias: [], ...x })

prueba('el ritmo sale de los meses del cliente: días, compras, pausa más larga y meses fuertes', () => {
  const meses = [mes('2025-10', 100), mes('2025-12', 400), ...Array.from({ length: 8 }, (_, k) => mes(`2026-0${k + 1}`, 100)), mes('2026-11', 100)]
  const r = ritmoDe(meses, '2026-12')
  // Los 12 meses de enero a diciembre de 2026: compró en 9.
  assert.equal(r.mesesConCompra, 9)
  assert.equal(r.dias, 4)
  assert.equal(r.ticketPromedio, 900 / 36)
  assert.equal(r.gastoPorMes, 75)
  assert.equal(r.margenPct, 25)
  // Faltó en septiembre y octubre: dos meses seguidos (y en noviembre de 2025, uno).
  assert.equal(r.pausaMasLarga, 2)
  assert.deepEqual(r.mesesFuertes, [11])        // diciembre
  // Quien dejó de comprar: la pausa de ahora también cuenta.
  assert.equal(ritmoDe([mes('2026-01', 100)], '2026-06').pausaMasLarga, 5)
  // Sin compras, nada inventado.
  const vacio = ritmoDe([], '2026-06')
  assert.equal(vacio.dias, null); assert.equal(vacio.ticketPromedio, null); assert.deepEqual(vacio.mesesFuertes, [])
  // El mes que viene del calendario, en el idioma de la pantalla.
  assert.equal(nombreDelMes(11, 'es'), 'diciembre')
})

prueba('después de una acción: en cuántos meses compró y cuánto, contra los 3 de antes', () => {
  const meses = [mes('2026-05', 100), mes('2026-07', 200), mes('2026-09', 300)]
  assert.deepEqual(despuesDeLaAccion(meses, '2026-08', '2026-09'), { con: 1, de: 2, porMes: 150, antes: 100 })
  assert.equal(despuesDeLaAccion(meses, '2026-10', '2026-09'), null)
})

prueba('la lista se vuelve a pedir cuando cambia la alerta elegida o termina un cálculo nuevo', () => {
  const x = { filtro: '', buscar: '', orden: 'alerta', mes: null, pagina: 1, version: 1 }
  assert.equal(claveDeLaLista(x), '||alerta||1|1')
  assert.notEqual(claveDeLaLista({ ...x, alerta: 'pausa' }), claveDeLaLista({ ...x, alerta: 'mes' }))
  assert.notEqual(claveDeLaLista({ ...x, vuelta: 'a' }), claveDeLaLista({ ...x, vuelta: 'b' }))
})

console.log(`alertas: ${pasaron} pruebas OK`)
