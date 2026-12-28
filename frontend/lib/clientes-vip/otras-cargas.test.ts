// Pruebas de las cargas de la etapa 6 de Clientes VIP (otras-cargas.ts): npm run test:clientes-vip. Con datos
// INVENTADOS (números de cliente y cédulas que no son de nadie).
import assert from 'node:assert/strict'
import { AcumuladorTodos, anioDeNacimiento, esFilaDeTotal, idDeCliente, leerFilasDeOtraCarga, leerTextoDeOtraCarga, mesDeCelda, OtraCargaInvalida, reconocerColumnas, TablaOtraCarga, tandas } from './otras-cargas'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

prueba('las columnas se reconocen con sus alias, sin tildes ni mayúsculas', () => {
  const r = reconocerColumnas('persona', ['Nro Cliente', 'Género', 'Fecha de Nacimiento'])
  assert.deepEqual(r.columnas, { id_cliente: 0, sexo: 1, nacimiento: 2 })
  assert.deepEqual(r.faltan, [])
  assert.deepEqual(reconocerColumnas('persona', ['id_cliente', 'otra']).faltan, ['sexo o fecha_nacimiento'])
  assert.deepEqual(reconocerColumnas('documentos', ['id_cliente']).faltan, ['cedula'])
})

prueba('de la fecha de nacimiento sale solo el año (de cualquier forma en que venga)', () => {
  for (const [t, a] of [['1980-05-03', 1980], ['03/05/1980', 1980], ['3-5-80', 1980], ['1980', 1980], ['29345', 1980],
                        ['1980-05-03 00:00:00', 1980], ['8 de noviembre de 1975', 1975]] as const) {
    assert.equal(anioDeNacimiento(t), a, t)
  }
  assert.equal(anioDeNacimiento(''), null)
  assert.equal(anioDeNacimiento('no sé'), null)
  assert.equal(idDeCliente('00123'), '123')
  assert.equal(idDeCliente('123.0'), '123')
  assert.equal(idDeCliente('12a'), null)
  assert.equal(idDeCliente('0'), null)
})

prueba('sexo y edad: el navegador manda [id, sexo, año] y la cédula va aparte', () => {
  const csv = 'id_cliente;sexo;fecha_nacimiento;cedula\r\n'
    + '9100001;F;1980-05-03;1.234.567-2\r\n'
    + '9100002;Masculino;03/11/1990;\r\n'
    + '9100003;;;\r\n'
    + '9100004;X;no sé;\r\n'
    + 'abc;F;1980-01-01;\r\n'
    + '9100001;F;1981-01-01;\r\n'
  const r = leerTextoDeOtraCarga('persona', csv)
  assert.deepEqual(r.filas, [[9100001, 'F', 1981], [9100002, 'Masculino', 1990], [9100003, '', ''], [9100004, 'X', '']])
  assert.equal(r.contadores.fecha_no_leida, 1)
  assert.equal(r.contadores.sin_numero_de_cliente, 1)
  assert.equal(r.contadores.repetidos, 1)
  assert.deepEqual(r.documentos, [[9100001, '1.234.567-2']])
  // La fecha entera no va en nada de lo que se manda.
  assert.ok(!JSON.stringify([r.filas, r.opciones, r.cierre]).includes('05-03'))
  assert.equal(r.filasDelArchivo, 6)
  assert.deepEqual(r.opciones.columnas, ['id_cliente', 'sexo', 'nacimiento', 'cedula'])
})

prueba('sexo y edad con la edad en años y «NO DEFINIDO» (como el archivo de Fidelidad del 28/12/2026), con la cédula', () => {
  // La forma del archivo pedido a Fidelidad (número de cliente, documento, edad y sexo), con datos inventados.
  const csv = 'Nro cliente,Nro documento,Edad,Sexo\r\n9100001,41000032,51,F\r\n9100002,41000048,126,M\r\n'
    + '9100003,,40,NO DEFINIDO\r\n9100004,,158,F\r\n9100005,,,n/d\r\n'
  const r = leerTextoDeOtraCarga('persona', csv)
  const anio = new Date().getFullYear()
  // La edad pasa a año (este año menos la edad); una edad imposible (158) queda sin edad y se cuenta; «NO DEFINIDO» y
  // «n/d», sin sexo (no un sexo que no se reconoce).
  assert.deepEqual(r.filas, [[9100001, 'F', anio - 51], [9100002, 'M', ''], [9100003, '', anio - 40], [9100004, 'F', ''], [9100005, '', '']])
  assert.equal(r.contadores.fecha_no_leida, 2)
  assert.ok(r.avisos.some((a) => a.includes('edades no se pudieron leer')))
  // El documento va aparte (como «Cédulas»), y así se puede buscar al cliente por documento.
  assert.deepEqual(r.documentos, [[9100001, '41000032'], [9100002, '41000048']])
  assert.deepEqual(r.opciones.columnas, ['id_cliente', 'sexo', 'edad', 'cedula'])
  // Con solo la edad (sin sexo ni fecha), también se lee.
  assert.deepEqual(leerTextoDeOtraCarga('persona', 'cliente;edad\n9100001;30\n').filas, [[9100001, '', anio - 30]])
})

prueba('los nombres de las columnas pueden no estar en la primera fila (un título arriba), y el CSV con comas', () => {
  const csv = 'Exportado el 22/12/2026\n\nCliente,Sexo,Año\n"9100001",F,1980\n9100002,M,1975'
  const r = leerTextoDeOtraCarga('persona', csv)
  assert.deepEqual(r.filas, [[9100001, 'F', 1980], [9100002, 'M', 1975]])
})

prueba('un Excel (filas ya partidas) se lee igual', () => {
  const r = leerFilasDeOtraCarga('persona', [['ID Cliente', 'Sexo', 'Fecha Nacimiento'], ['9100001', 'Mujer', '29345']])
  assert.deepEqual(r.filas, [[9100001, 'Mujer', 1980]])
})

prueba('un archivo sin las columnas dice cuáles faltan', () => {
  assert.throws(() => leerTextoDeOtraCarga('persona', 'cliente;color\n1;rojo\n'), (e: Error) =>
    e instanceof OtraCargaInvalida && /sexo o fecha_nacimiento/.test(e.message))
  assert.throws(() => leerTextoDeOtraCarga('documentos', 'x;y\n'), OtraCargaInvalida)
})

prueba('las tandas van de a 5.000 con el número de la primera fila', () => {
  const filas = Array.from({ length: 12_001 }, (_, k) => [k + 1])
  const t = tandas(filas)
  assert.deepEqual(t.map(x => [x.desde, x.filas.length]), [[0, 5000], [5000, 5000], [10000, 2001]])
})

prueba('el mes, como venga', () => {
  for (const [t, m] of [['2025-11', '2025-11'], ['2025-11-03', '2025-11'], ['11/2025', '2025-11'], ['nov-25', '2025-11'],
                        ['Noviembre 2025', '2025-11'], ['45962', '2025-11'], ['2025/3', '2025-03']] as const) {
    assert.equal(mesDeCelda(t), m, t)
  }
  assert.equal(mesDeCelda('13/2025'), null)
  assert.equal(mesDeCelda('no'), null)
})

prueba('la venta de la tienda: por mes y categoría, por mes y sucursal y el total del mes', () => {
  const csv = 'Mes;Categoría;Sucursal;Venta con IVA;Tickets\n'
    + '2026-11;ALMACEN;Carrasco;1.000;10\n2026-11;ALMACEN;Centro;500;5\n2026-11;BEBIDAS;Carrasco;250;4\n'
    + '2026-10;ALMACEN;Carrasco;900;9\nmal;ALMACEN;Carrasco;1;1\n'
  const r = leerTextoDeOtraCarga('tienda', csv, { con_iva: true })
  const por = Object.fromEntries(r.filas.map(f => [`${f[0]}|${f[1]}|${f[2]}`, f.slice(3)]))
  assert.deepEqual(por['2026-11|ALMACEN|'], [1500, null, null, null, null])   // con sucursal, los tickets no se suman
  assert.deepEqual(por['2026-11||Carrasco'], [1250, null, null, null, null])
  assert.deepEqual(por['2026-11||'], [1750, null, null, null, null])
  assert.deepEqual(por['2026-10||'], [900, null, null, null, null])
  assert.equal(r.opciones.con_iva, true)
  assert.deepEqual(r.opciones.meses, ['2026-10', '2026-11'])
  assert.equal(r.contadores.mes_no_leido, 1)
  // Sin sucursal, los tickets de cada categoría quedan (es el nivel del archivo).
  const r2 = leerTextoDeOtraCarga('tienda', 'mes;categoria;venta;tickets\n2026-11;ALMACEN;100;7\n')
  assert.deepEqual(r2.filas.find(f => f[1] === 'ALMACEN'), ['2026-11', 'ALMACEN', '', 100, null, null, 7, null])
})

prueba('la venta de todos los clientes: trimestres, los que más compran y los totales de todos', () => {
  // 6 clientes, 2 años (8 trimestres): cada uno compra un monto fijo por mes; el 6 solo en 2024.
  const lineas = ['id_cliente;mes;venta']
  const por = [600, 500, 400, 300, 200, 100]
  for (let a = 2024; a <= 2025; a++) for (let m = 1; m <= 12; m++) {
    por.forEach((v, k) => { if (k < 5 || a === 2024) lineas.push(`${9100001 + k};${a}-${String(m).padStart(2, '0')};${v}`) })
  }
  const r = leerTextoDeOtraCarga('todos', lineas.join('\n'), { tope: 2 })
  const o = r.opciones as { trimestres: { t: string; completo: boolean }[]; tope: number }
  assert.equal(o.trimestres.length, 8)
  assert.ok(o.trimestres.every(t => t.completo))
  assert.equal(o.tope, 100)                 // el tope va de 100 a 200.000
  const t = r.cierre.totales as { venta: number; compradores: number; p50: number | null }[]
  assert.equal(t[0].venta, 3 * 2100)
  assert.equal(t[0].compradores, 6)
  assert.equal(t[7].compradores, 5)
  assert.equal(r.cierre.clientes_total, 6)
  // Con 6 clientes y tope 100, todos entran; cada uno con su venta y sus meses por trimestre.
  assert.equal(r.filas.length, 6)
  assert.deepEqual(r.filas[0], [9100001, Array(8).fill(1800), Array(8).fill(3)])
  assert.deepEqual(r.filas[5][1], [300, 300, 300, 300, 0, 0, 0, 0])
  assert.ok(!JSON.stringify([r.filas, r.cierre]).includes('2024-01'))   // nada por mes de cada cliente
})

prueba('de todos los clientes se guardan solo los que estuvieron arriba en alguna ventana', () => {
  const lineas = ['cliente;fecha;importe']
  for (let k = 0; k < 300; k++) for (let m = 1; m <= 12; m++) lineas.push(`${1000 + k};03/${String(m).padStart(2, '0')}/2025;${k}`)
  const r = leerTextoDeOtraCarga('todos', lineas.join('\n'), { tope: 100 })
  assert.equal(r.filas.length, 100)
  assert.equal(r.filas[0][0], 1200)                           // los 100 que más compraron (1200 a 1299)
  assert.equal(r.contadores.en_el_resumen, 100)
})

prueba('las cédulas, Loyalty y marca propia', () => {
  const d = leerTextoDeOtraCarga('documentos', 'Nro Cliente;Cédula;País\n9100001;1.234.567-2;\n9100002;AB123456;AR\n9100003;;\n')
  assert.deepEqual(d.filas, [[9100001, '1.234.567-2'], [9100002, 'AB123456', 'AR']])
  assert.equal(d.contadores.sin_cedula, 1)
  const l = leerTextoDeOtraCarga('loyalty', 'id_cliente;mes;puntos_ganados;puntos_canjeados;canjes\n'
    + '9100001;2026-11;100;0;0\n9100001;2026-11;50;500;1\n9100002;2026-10;10;;\n')
  assert.deepEqual(l.filas, [[9100001, '2026-11', 150, 500, 1], [9100002, '2026-10', 10, 0, null]])
  const m = leerTextoDeOtraCarga('marca_propia', 'SKU;Marca propia;Marca\n000123;Sí;TIENDA\n555;no;\n9;quizás;X\n')
  assert.deepEqual(m.filas, [['000123', true, 'TIENDA'], ['555', false, null]])
  assert.equal(m.contadores.marca_propia_no_leida, 1)
})

prueba('la tienda: una fila sin categoría no se suma dos veces y una fila «Total» no se suma', () => {
  // Antes, la categoría vacía caía en la clave del total del mes: el total daba 2.000 cuando la venta es 1.500.
  const r = leerTextoDeOtraCarga('tienda', 'mes;categoria;venta\n2025-01;Almacen;1000\n2025-01;;500\n')
  const por = Object.fromEntries(r.filas.map(f => [`${f[0]}|${f[1]}|${f[2]}`, f[3]]))
  assert.equal(por['2025-01||'], 1500)
  assert.equal(por['2025-01|Sin categoría|'], 500)
  assert.equal(r.contadores.sin_categoria, 1)
  assert.ok(r.avisos.some(a => a.includes('Sin categoría')))
  // Una fila de totales (lo común en un Excel exportado) ya está en las demás: no se suma.
  const r2 = leerTextoDeOtraCarga('tienda', 'mes;categoria;sucursal;venta\n2025-01;Almacen;;1000\n2025-01;Bebidas;;500\n'
    + '2025-01;Total;;1500\n2025-01;Subtotal;;1500\n2025-01;Almacen;TOTAL GENERAL;1000\n')
  const por2 = Object.fromEntries(r2.filas.map(f => [`${f[0]}|${f[1]}|${f[2]}`, f[3]]))
  assert.equal(por2['2025-01||'], 1500)
  assert.equal(por2['2025-01|Total|'], undefined)
  assert.equal(r2.contadores.filas_de_total, 3)
  assert.ok(r2.avisos.some(a => a.includes('filas de totales')))
  assert.equal(esFilaDeTotal('Total general'), true)
  assert.equal(esFilaDeTotal('Totales'), true)
  assert.equal(esFilaDeTotal('Totalmente nuevo'), false)
})

prueba('la tienda: un archivo con el mes y el total, sin categoría (como el de Fidelidad del 28/12/2026)', () => {
  // La forma del archivo que mandaron («Mes» con el nombre del mes y el año, «Venta neta s/IVA»), con montos inventados.
  const csv = '﻿Mes,Venta neta s/IVA\r\nEnero - 2025,1000000\r\nFebrero - 2025,900000\r\nSeptiembre - 2026,1100000\r\n'
    + 'Diciembre - 2026,400000\r\n'
  const r = leerTextoDeOtraCarga('tienda', csv, { hoy: '2026-12' })
  assert.deepEqual(r.filas, [
    ['2025-01', '', '', 1000000, null, null, null, null],
    ['2025-02', '', '', 900000, null, null, null, null],
    ['2026-09', '', '', 1100000, null, null, null, null],
    ['2026-12', '', '', 400000, null, null, null, null],
  ])
  // Sin una categoría «Sin categoría» inventada, sin IVA (lo dice la columna) y con los meses que trae.
  assert.ok(!r.filas.some(f => f[1] === 'Sin categoría'))
  assert.equal(r.contadores.sin_categoria, undefined)
  assert.equal(r.opciones.con_iva, false)
  assert.deepEqual(r.opciones.meses, ['2025-01', '2025-02', '2026-09', '2026-12'])
  assert.ok(r.avisos.some(a => a.includes('total de cada mes, sin categoría')))
  // El mes que todavía no terminó se avisa (y el resto no).
  assert.ok(r.avisos.some(a => a.includes('todavía no terminó')))
  assert.ok(!leerTextoDeOtraCarga('tienda', csv, { hoy: '2027-01' }).avisos.some(a => a.includes('todavía no terminó')))
  // Con la categoría, todo como antes (y el total, una sola vez).
  const conCat = leerTextoDeOtraCarga('tienda', 'mes;categoria;venta\n2025-01;Almacen;1000\n', { hoy: '2026-12' })
  assert.deepEqual(conCat.filas.map(f => `${f[0]}|${f[1]}|${f[3]}`).sort(), ['2025-01|Almacen|1000', '2025-01||1000'])
  assert.ok(!conCat.avisos.some(a => a.includes('sin categoría')))
})

prueba('la tienda: el IVA sale del nombre de la columna de la venta', () => {
  // «Venta con IVA» sin marcar la casilla: es con IVA (antes quedaba sin IVA y el peso salía como cuenta exacta).
  const r = leerTextoDeOtraCarga('tienda', 'mes;categoria;Venta con IVA\n2025-01;Almacen;1000\n')
  assert.equal(r.opciones.con_iva, true)
  assert.ok(r.avisos.some(a => a.includes('con IVA')))
  // «Venta neta sin IVA» con la casilla marcada: sin IVA, y lo avisa.
  const r2 = leerTextoDeOtraCarga('tienda', 'mes;categoria;Venta neta sin IVA\n2025-01;Almacen;1000\n', { con_iva: true })
  assert.equal(r2.opciones.con_iva, false)
  assert.ok(r2.avisos.some(a => a.includes('dice sin IVA')))
  // Un nombre que no dice nada: la casilla.
  assert.equal(leerTextoDeOtraCarga('tienda', 'mes;categoria;venta\n2025-01;A;1\n', { con_iva: true }).opciones.con_iva, true)
})

function todosConAcumulador(texto: string, hoy: Date) {
  const t = new TablaOtraCarga('todos', new AcumuladorTodos({ tope: 100 }, hoy))
  t.agregarTexto(texto)
  return t.resultado()
}

prueba('todos los clientes: los trimestres incompletos de las puntas se sacan antes de quedarse con 12', () => {
  // 2023-01 a 2026-11: 15 trimestres completos y 2026-T4 a medias. Antes quedaban 2024-T1 … 2026-T4 (con el de hoy
  // a medias) y se perdía el año más viejo.
  const lineas = ['id_cliente;mes;venta']
  for (let a = 2023; a <= 2026; a++) for (let m = 1; m <= 12; m++) {
    if (a === 2026 && m === 12) continue
    for (let k = 0; k < 3; k++) lineas.push(`${9100001 + k};${a}-${String(m).padStart(2, '0')};${100 + k}`)
  }
  const r = todosConAcumulador(lineas.join('\n'), new Date(2026, 11, 22))
  const tr = (r.opciones as { trimestres: { t: string; completo: boolean }[] }).trimestres
  assert.equal(tr.length, 12)
  assert.equal(tr[0].t, '2023-T4')
  assert.equal(tr[11].t, '2026-T3')
  assert.ok(tr.every(t => t.completo))
  assert.ok(r.avisos.some(a => a.startsWith('2026-T4')))
  // El mes de hoy no cuenta como completo aunque tenga filas: un archivo hasta diciembre (con el 22/12 como hoy) deja
  // afuera 2026-T4.
  lineas.push('9100001;2026-12;5')
  const r2 = todosConAcumulador(lineas.join('\n'), new Date(2026, 11, 22))
  assert.equal((r2.opciones as { trimestres: { t: string }[] }).trimestres[11].t, '2026-T3')
})

prueba('todos los clientes: un trimestre que falta va igual, como incompleto', () => {
  // 2023 a 2025 sin ninguna fila de 2024-T2: antes los trimestres saltaban de 2024-T1 a 2024-T3 (los índices quedaban
  // corridos y una «ventana de 4» abarcaba 5 de calendario), sin ningún aviso.
  const lineas = ['id_cliente;mes;venta']
  for (let a = 2023; a <= 2025; a++) for (let m = 1; m <= 12; m++) {
    if (a === 2024 && m >= 4 && m <= 6) continue
    lineas.push(`9100001;${a}-${String(m).padStart(2, '0')};100`)
  }
  const r = todosConAcumulador(lineas.join('\n'), new Date(2026, 11, 22))
  const tr = (r.opciones as { trimestres: { t: string; completo: boolean }[] }).trimestres
  assert.deepEqual(tr.map(t => t.t).slice(4, 7), ['2024-T1', '2024-T2', '2024-T3'])
  assert.equal(tr[5].completo, false)
  assert.equal(tr.length, 12)
  assert.deepEqual((r.filas[0] as unknown[])[1], [300, 300, 300, 300, 300, 0, 300, 300, 300, 300, 300, 300])
  assert.ok(r.avisos.some(a => a.includes('2024-T2')))
})

prueba('sexo y edad: la casilla «es la lista entera» y las columnas que vinieron', () => {
  const r = leerTextoDeOtraCarga('persona', 'id_cliente;sexo\n9100001;F\n')
  assert.deepEqual(r.opciones, { reemplazar: false, columnas: ['id_cliente', 'sexo'] })
  const r2 = leerTextoDeOtraCarga('persona', 'id_cliente;fecha_nacimiento\n9100001;1980-01-01\n', { reemplazar: true })
  assert.deepEqual(r2.opciones, { reemplazar: true, columnas: ['id_cliente', 'nacimiento'] })
})

prueba('Loyalty dice qué meses trae (el servidor reemplaza solo esos)', () => {
  const l = leerTextoDeOtraCarga('loyalty', 'id_cliente;mes;puntos_ganados;puntos_canjeados\n9100001;2026-11;1;0\n9100002;2026-09;1;0\n')
  assert.deepEqual(l.opciones.meses, ['2026-09', '2026-11'])
})

prueba('lo que es solo información va aparte de los avisos, con miles y los meses en palabras', () => {
  // 2.240 clientes con cédula (antes «2240»); «Se actualizan los clientes…» no es una advertencia.
  const filas = Array.from({ length: 2240 }, (_, i) => `${9100000 + i};F;1980;1234567${i % 10}`).join('\n')
  const r = leerTextoDeOtraCarga('persona', `id_cliente;sexo;anio_nacimiento;cedula\n${filas}\n`)
  assert.ok(r.avisos.some(a => a.includes('la cédula de 2.240 clientes')), r.avisos.join(' | '))
  assert.ok(!r.avisos.some(a => a.startsWith('Se actualizan')))
  assert.deepEqual(r.notas, ['Se actualizan los clientes del archivo; los demás quedan como están.'])
  const l = leerTextoDeOtraCarga('loyalty', 'id_cliente;mes;puntos_ganados;puntos_canjeados\n9100001;2026-11;1;0\n9100002;2026-09;1;0\n')
  assert.equal(l.avisos.length, 0)
  assert.ok(l.notas![0].includes('septiembre 2026 a noviembre 2026'), l.notas![0])
})

prueba('un archivo equivocado dice qué columnas faltan (para decirlas con palabras en la pantalla)', () => {
  let faltan: string[] | undefined
  try {
    leerTextoDeOtraCarga('persona', 'producto;precio\nleche;10\n')
  } catch (e) {
    assert.ok(e instanceof OtraCargaInvalida)
    faltan = (e as OtraCargaInvalida).faltan
  }
  assert.deepEqual(faltan, ['id_cliente', 'sexo o fecha_nacimiento'])
})

console.log(`otras-cargas: ${pasaron} pruebas pasaron`)
