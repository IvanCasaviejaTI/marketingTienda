// Pruebas del resumen de Clientes VIP: npm run test:clientes-vip
import assert from 'node:assert/strict'
import {
  ArchivoInvalido, diasDelMes, filasConCedula, FILAS_PARA_BUSCAR_CABECERA, HayQueElegirColumnas, HayQueReleer, mesDe, numero, problemaDelMes, Resumidor,
  type OpcionesDeLectura, type ParteLeida, type Resumen,
} from './resumen'

const CAB = '﻿id_cliente;id_ticket;fecha;sucursal;canal;SKU;producto;categoria;subcategoria;marca;marca_propia;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA\r\n'
const fila = (c: number, t: number, fecha: string, suc: string, canal: string, cat: string, mp: string, u: string, v: string, m: string) =>
  `${c};${t};${fecha};${suc};${canal};123;Algo;${cat};Sub;MARCA;${mp};${u};${v};${m}\r\n`

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

prueba('lee números con punto o coma y fechas de dos formas', () => {
  assert.equal(numero('107.38'), 107.38)
  assert.equal(numero('107,38'), 107.38)
  assert.equal(numero(''), 0)
  assert.equal(numero('x'), 0)
  assert.equal(mesDe('2026-03-14'), '2026-03')
  assert.equal(mesDe('14/3/2026'), '2026-03')
  assert.equal(mesDe('mañana'), null)
})

prueba('resume por cliente y mes, cuenta tickets y días, y arma los totales', () => {
  const r = new Resumidor()
  const texto =
    CAB +
    fila(179, 1, '2026-01-01', 'Carrasco', 'Tienda Inglesa', 'Almacén', 'Si', '1.0', '100.50', '25') +
    fila(179, 1, '2026-01-01', 'Carrasco', 'Tienda Inglesa', 'Bebidas', 'No', '2', '50', '10') +
    fila(179, 2, '2026-01-15', 'Punta Carretas', 'E-commerce', 'Almacén', '', '1', '300', '60') +
    fila(180, 3, '2026-01-20', 'Carrasco', 'Smart', 'Lácteos', 'No', '1', '40', '8') +
    fila(179, 4, '2026-02-02', 'Carrasco', 'Tienda Inglesa', 'Almacén', 'Si', '1', '80', '20') +
    'basura;sin;fecha\r\n'
  // Partido en pedazos raros, como llega del disco
  for (let i = 0; i < texto.length; i += 7) r.agregarTexto(texto.slice(i, i + 7))
  const res = r.terminar()
  assert.equal(res.filasArchivo, 6)
  assert.equal(res.descartadas, 1)
  // «basura» no es un número de cliente (casi siempre, la columna mal elegida: lo dice así).
  assert.deepEqual(res.primerasDescartadas, [{ fila: 7, archivo: '', motivo: 'clienteNoNumero', dato: 'basura' }])
  assert.deepEqual(res.meses, ['2026-01', '2026-02'])
  assert.equal(res.clientes, 2)
  assert.equal(res.venta, 571)

  const ene179 = res.filas.find(f => f[0] === 179 && f[1] === '2026-01')!
  // [cliente, mes, venta, margen, unidades, tickets, dias, ecommerce, smart, marca propia, sucursal, categorias]
  assert.deepEqual(ene179, [179, '2026-01', 451, 95, 4, 2, 2, 300, 0, 101, 'Punta Carretas', 'Almacén=401;Bebidas=50'])
  const ene180 = res.filas.find(f => f[0] === 180)!
  assert.equal(ene180[8], 40) // Smart

  const dim = (d: string, v: string, m = '2026-01') => res.dimensiones.find(x => x.mes === m && x.dimension === d && x.valor === v)!
  assert.deepEqual(
    { venta: dim('categoria', 'Almacén').venta, tickets: dim('categoria', 'Almacén').tickets, clientes: dim('categoria', 'Almacén').clientes },
    { venta: 401, tickets: 2, clientes: 1 },
  )
  assert.equal(dim('sucursal', 'Carrasco').clientes, 2)
  assert.equal(dim('sucursal', 'Carrasco').tickets, 2)
  assert.equal(dim('canal', 'E-commerce').venta, 300)
  assert.equal(dim('marca_propia', 'Marca propia').venta, 101)
  assert.equal(dim('marca_propia', 'Sin dato').venta, 300)
})

prueba('dos CSV en el mismo zip: cada uno con su cabecera', () => {
  const r = new Resumidor()
  r.agregarTexto(CAB + fila(1, 1, '2025-12-31', 'A', 'Tienda Inglesa', 'X', 'No', '1', '10', '1'))
  r.nuevoArchivo()
  r.agregarTexto(CAB + fila(1, 2, '2026-01-01', 'A', 'Tienda Inglesa', 'X', 'No', '1', '20', '2'))
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2025-12', '2026-01'])
  assert.equal(res.filasArchivo, 2)
})

// H-088 (26/11/2026): una fila con «30/13/2019» mostraba «enero 2019 a undefined 2019» y el servidor
// rebotaba el archivo entero («Mes inválido: '2019-13'») sin decir qué fila corregir.
const HOY = new Date(2026, 10, 26) // 26/11/2026

prueba('un mes que no existe, que todavía no llegó o de antes del 2000 no se carga (el servidor lo rechaza)', () => {
  assert.equal(problemaDelMes('2019-13', '2026-11'), 'mesInexistente')
  assert.equal(problemaDelMes('2026-00', '2026-11'), 'mesInexistente')
  assert.equal(problemaDelMes('2026-12', '2026-11'), 'fechaFutura')
  assert.equal(problemaDelMes('2062-01', '2026-11'), 'fechaFutura')
  assert.equal(problemaDelMes('1999-12', '2026-11'), 'fechaVieja')
  assert.equal(problemaDelMes('2026-11', '2026-11'), null) // el mes en curso sí
  assert.equal(problemaDelMes('2019-01', '2026-11'), null)
})

prueba('una fecha imposible no frena el archivo: dice en qué fila está y qué tiene', () => {
  const r = new Resumidor(HOY)
  r.agregarTexto(
    CAB + // fila 1
    fila(900001, 1, '15/01/2019', 'A', 'Tienda Inglesa', 'X', 'No', '1', '100', '10') +
    fila(900002, 2, '30/13/2019', 'A', 'Tienda Inglesa', 'X', 'No', '1', '50', '5') + // fila 3
    fila(900003, 3, '02/02/2062', 'A', 'Tienda Inglesa', 'X', 'No', '1', '70', '7') +
    fila(900001, 4, '2026-11-20', 'A', 'Tienda Inglesa', 'X', 'No', '1', '30', '3'),
  )
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2019-01', '2026-11'])
  assert.equal(res.venta, 130)
  assert.equal(res.descartadas, 2)
  assert.deepEqual(res.primerasDescartadas, [
    { fila: 3, archivo: '', motivo: 'mesInexistente', dato: '30/13/2019' },
    { fila: 4, archivo: '', motivo: 'fechaFutura', dato: '02/02/2062' },
  ])
})

prueba('la fila es la de Excel (cuenta la cabecera y las líneas vacías) y, en un zip, dice de qué archivo', () => {
  const r = new Resumidor(HOY)
  r.nuevoArchivo('enero.csv')
  r.agregarTexto(CAB + '\r\n' + fila(1, 1, 'mañana', 'A', 'Tienda Inglesa', 'X', 'No', '1', '10', '1') +
                 fila(1, 2, '2026-01-03', 'A', 'Tienda Inglesa', 'X', 'No', '1', '10', '1'))
  r.nuevoArchivo('febrero.csv')
  // La última línea sin salto al final también cuenta, y con el nombre de su archivo.
  r.agregarTexto(CAB + fila(1, 3, '2026-02-03', 'A', 'Tienda Inglesa', 'X', 'No', '1', '10', '1') +
                 fila(1, 4, '', 'A', 'Tienda Inglesa', 'X', 'No', '1', '10', '1').trimEnd())
  r.nuevoArchivo('marzo.csv')
  r.agregarTexto(CAB + `;5;2026-03-01;A;Tienda Inglesa;123;Algo;X;Sub;MARCA;No;1;10;1\n` +
                 fila(1, 6, '01/01/1900', 'A', 'Tienda Inglesa', 'X', 'No', '1', '10', '1'))
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2026-01', '2026-02'])
  assert.deepEqual(res.primerasDescartadas, [
    { fila: 3, archivo: 'enero.csv', motivo: 'fechaIlegible', dato: 'mañana' },
    { fila: 3, archivo: 'febrero.csv', motivo: 'sinFecha', dato: '' },
    { fila: 2, archivo: 'marzo.csv', motivo: 'sinCliente', dato: '' },
    { fila: 3, archivo: 'marzo.csv', motivo: 'fechaVieja', dato: '01/01/1900' },
  ])
})

prueba('de las filas que no entran muestra las primeras 5 y cuenta todas; si no entra ninguna, no hay meses', () => {
  const r = new Resumidor(HOY)
  let texto = CAB
  // «30/13»: ni el día ni el mes pueden ser 13 y 30 (con «01/13» el archivo diría que el mes va primero).
  for (let k = 0; k < 8; k++) texto += fila(1, k, `30/13/2026`, 'A', 'Tienda Inglesa', 'X', 'No', '1', '10', '1')
  r.agregarTexto(texto)
  const res = r.terminar()
  assert.equal(res.descartadas, 8)
  assert.deepEqual(res.primerasDescartadas.map(d => d.fila), [2, 3, 4, 5, 6])
  assert.deepEqual(res.meses, [])
  assert.equal(res.filas.length, 0)
})

prueba('un archivo sin las columnas no se rechaza: pide elegirlas (y uno vacío dice que no tiene filas)', () => {
  const r = new Resumidor()
  r.agregarTexto('a;b;c\nd;e;f\n')
  assert.throws(() => r.terminar(), (e: unknown) => e instanceof HayQueElegirColumnas && e.pedido.sinCabecera
    && e.pedido.columnas.map(c => c.nombre).join() === 'a,b,c' && e.pedido.columnas[0].ejemplo === 'd')
  // Con algunas columnas conocidas, se pregunta por las que faltan antes de leer el resto (con la
  // primera fila de ejemplo) y lo que se reconoció viene elegido.
  const otro = new Resumidor()
  assert.throws(() => otro.agregarTexto('Cliente;Fecha;Total\n12;2026-01-03;100\n13;2026-01-04;200\n'), (e: unknown) => {
    if (!(e instanceof HayQueElegirColumnas)) return false
    const p = e.pedido
    assert.deepEqual(p.sugerido, { id_cliente: 'cliente', fecha: 'fecha', venta_neta_sin_iva: 'total' })
    assert.deepEqual(p.faltan, ['id_ticket', 'sucursal', 'canal', 'categoria', 'unidades', 'margen_neto_sin_iva'])
    assert.deepEqual(p.dudas, { id_cliente: 'dudosa', venta_neta_sin_iva: 'dudosa' })
    assert.deepEqual(p.columnas.map(c => c.ejemplo), ['12', '2026-01-03', '100'])
    return true
  })
  assert.throws(() => new Resumidor().terminar(), (e: unknown) => e instanceof ArchivoInvalido && !(e instanceof HayQueElegirColumnas))
})

prueba('arma el detalle para Valentina: categoría por mes, subcategoría con sus meses, productos', () => {
  const r = new Resumidor()
  r.agregarTexto(
    CAB +
    fila(179, 1, '2026-01-01', 'Carrasco', 'Tienda Inglesa', 'Almacén', 'Si', '1', '100', '25') +
    fila(179, 1, '2026-01-01', 'Carrasco', 'Tienda Inglesa', 'Almacén', 'Si', '2', '50', '10') +
    fila(179, 2, '2026-01-15', 'Carrasco', 'Tienda Inglesa', 'Bebidas', 'No', '1', '30', '5') +
    fila(179, 3, '2026-03-02', 'Carrasco', 'Tienda Inglesa', 'Almacén', 'Si', '1', '40', '9'),
  )
  r.terminar()
  const cat = [...r.lineasDeDetalle('cliente_mes_categoria')]
  assert.equal(cat[0], 'id_cliente;mes;categoria;venta;unidades;tickets')
  // Almacén en enero: dos líneas del mismo ticket = un ticket
  assert.ok(cat.includes('179;2026-01;Almacén;150;3;1'), cat.join(' | '))
  assert.ok(cat.includes('179;2026-01;Bebidas;30;1;1'))
  assert.ok(cat.includes('179;2026-03;Almacén;40;1;1'))
  const sub = [...r.lineasDeDetalle('cliente_subcategoria')]
  assert.equal(sub[0], 'id_cliente;categoria;subcategoria;meses;venta;unidades')
  assert.ok(sub.includes('179;Almacén;Sub;2026-01|2026-03;190;4'), sub.join(' | '))
  const prod = [...r.lineasDeDetalle('producto_mes')]
  // Desde la etapa 5, con el margen al final (el archivo trae el margen de cada línea): 25 + 10 + 5.
  assert.equal(prod[0], 'sku;mes;venta;unidades;tickets;margen')
  assert.ok(prod.includes('123;2026-01;180;4;2;40'), prod.join(' | '))
  const catalogo = [...r.lineasDeDetalle('productos')]
  assert.equal(catalogo[1], '123;Algo;Almacén;Sub;MARCA;Marca propia')
  assert.equal(r.tieneDetalle('productos'), true)
})

prueba('la cédula (etapa 6): opcional, una por cliente, y va solo en la primera fila de cada cliente', () => {
  const r = new Resumidor()
  r.agregarTexto('id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA;Cédula\n' +
                 '1;1;2026-01-01;A;Tienda Inglesa;X;1;10;1;1.234.567-2\n1;2;2026-02-01;A;Tienda Inglesa;X;1;10;1;\n' +
                 '2;3;2026-01-05;A;Tienda Inglesa;X;1;5;1;\n')
  const res = r.terminar()
  assert.deepEqual(res.cedulas, [[1, '1.234.567-2']])
  const tandas = filasConCedula(res.filas, res.cedulas)
  assert.equal(tandas.filter(f => f.length === 13).length, 1)
  assert.equal(tandas.find(f => f[0] === 1 && f.length === 13)?.[12], '1.234.567-2')
  assert.ok(tandas.every(f => f.length === 12 || f[0] === 1))
})

prueba('sin las columnas opcionales, no hay detalle de subcategoría ni de productos (y no se rompe)', () => {
  const r = new Resumidor()
  r.agregarTexto('id_cliente;id_ticket;fecha;sucursal;canal;categoria;marca_propia;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA\n' +
                 '1;1;2026-01-01;A;Tienda Inglesa;X;No;1;10;1\n')
  r.terminar()
  assert.equal(r.tieneDetalle('cliente_subcategoria'), false)
  assert.equal(r.tieneDetalle('productos'), false)
  assert.equal([...r.lineasDeDetalle('cliente_mes_categoria')].length, 2)
})

// --- Revisión del 15/12/2026: nada se pierde ni cambia sin decirlo (datos inventados) ---

const HOY_DIC = new Date('2026-12-15T12:00:00Z')
const NOMBRES = 'id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_iva;margen_neto_sin_iva\n'

/** Lee un texto como lo hace lector.worker.ts: si hay que leerlo de nuevo, con lo que se supo. */
function leerTodo(texto: string, opciones: OpcionesDeLectura = {}): { res: Resumen; vueltas: number } {
  let ajustes: OpcionesDeLectura = { ...opciones }
  for (let vueltas = 1; ; vueltas++) {
    const r = new Resumidor(HOY_DIC, ajustes)
    try {
      r.agregarTexto(texto)
      return { res: r.terminar(), vueltas }
    } catch (e) {
      if (!(e instanceof HayQueReleer) || vueltas > 5) throw e
      ajustes = { ...ajustes, ...e.ajustes, decimales: { ...ajustes.decimales, ...e.ajustes.decimales } }
    }
  }
}

/** Cada fila de cada parte está en algún lado (nada desaparece). */
function cuadra(p: ParteLeida): boolean {
  return p.lineas === p.cabeceras + p.arriba + p.vacias + p.compras + p.descartadas
}

prueba('la cédula con puntos y dígito («1.234.567-8») es el número de cliente: solo los dígitos', () => {
  const { res } = leerTodo(NOMBRES + '1.234.567-8;T1;2026-11-03;A;Smart;X;1;100;10\n4321765-2;T2;2026-11-03;A;Smart;X;1;50;5\n')
  assert.equal(res.descartadas, 0)
  assert.deepEqual(res.filas.map(f => f[0]).sort(), [12345678, 43217652])
})

prueba('el pie con los totales, un título en el medio y una fila vacía dicen qué son (y se cuentan)', () => {
  const { res } = leerTodo(NOMBRES + '7;1;2026-11-03;A;Smart;X;1;100;10\nVentas del local B\n;;;;;;;;\n' +
    'Total;;;;;;1;100;10\n')
  assert.equal(res.venta, 100)
  assert.equal(res.filasArchivo, 4)
  assert.deepEqual(res.primerasDescartadas.map(d => [d.fila, d.motivo, d.dato]), [
    [3, 'titulo', 'Ventas del local B'], [4, 'filaVacia', ''], [5, 'filaDeTotales', 'Total']])
  assert.ok(res.partes.every(cuadra))
})

prueba('en un CSV, una fila con más columnas que los nombres (una coma sin comillas) no entra y lo dice', () => {
  const nombres = NOMBRES.replace(/;/g, ',')
  const { res } = leerTodo(nombres + '1,T1,2026-11-03,Carrasco,Smart,Almacén,1,100,10\n' +
    '2,T2,2026-11-03,Carrasco,Smart,Lácteos, quesos,1,250,25\n' + // «Lácteos, quesos» sin comillas: corre todo
    '3,T3,2026-11-03,Carrasco,Smart,Almacén,1,1234,56,10\n' + // coma decimal sin comillas
    '4,T4,2026-11-03,Carrasco,Smart,Almacén,1,80,8,\n') // una coma de más al final, vacía: entra
  assert.equal(res.venta, 180)
  assert.deepEqual(res.primerasDescartadas.map(d => [d.fila, d.motivo, d.dato]), [
    [3, 'columnasDeMas', '10:9'], [4, 'columnasDeMas', '10:9']])
  assert.equal(res.partes[0].motivos.columnasDeMas, 2)
})

prueba('un CSV de Mac (solo «\\r» al final de cada línea) se lee', () => {
  const { res } = leerTodo((NOMBRES + '1;T1;2026-11-03;A;Smart;X;1;100;10\n2;T2;2026-11-04;A;Smart;X;1;50;5\n').replace(/\n/g, '\r'))
  assert.equal(res.filasArchivo, 2)
  assert.equal(res.venta, 150)
  assert.equal(res.partes[0].lineas, 3)
})

prueba('con más de 30 líneas arriba de los nombres se los encuentra; si no aparecen, lo dice claro', () => {
  const arriba = Array.from({ length: 35 }, (_, k) => `Filtro ${k + 1}: valor ${k + 1}`).join('\n') + '\n'
  const { res } = leerTodo(arriba + NOMBRES + '1;T1;2026-11-03;A;Smart;X;1;100;10\n')
  assert.equal(res.venta, 100)
  assert.equal(res.partes[0].arriba, 35)
  assert.ok(res.partes.every(cuadra))
  // Muchas líneas de una sola columna: no tiene sentido preguntar con una «columna»; se dice qué hacer.
  const muchas = Array.from({ length: FILAS_PARA_BUSCAR_CABECERA + 10 }, (_, k) => `Filtro ${k}`).join('\n') + '\n'
  assert.throws(() => leerTodo(muchas + NOMBRES + '1;T1;2026-11-03;A;Smart;X;1;100;10\n'),
    (e: unknown) => e instanceof HayQueElegirColumnas && e.inutil && /No encontré los nombres de las columnas/.test((e as Error).message))
})

prueba('las compras se cuentan exactas aunque sus filas no vengan juntas (con ticket y sin ticket)', () => {
  // El cliente 5 compra dos veces el 3 (en A y en B) y una el 4; las filas vienen ordenadas por categoría.
  const filas = [
    '5;T1;2026-11-03;A;Smart;Almacén;1;10;1', '5;T2;2026-11-03;B;Smart;Almacén;1;20;2', '5;T3;2026-11-04;A;Smart;Almacén;1;30;3',
    '5;T1;2026-11-03;A;Smart;Bebidas;1;40;4', '5;T3;2026-11-04;A;Smart;Bebidas;1;50;5']
  for (const sinTicket of [false, true]) {
    const texto = sinTicket
      ? NOMBRES.replace('id_ticket;', '') + filas.map(f => f.replace(/;T\d/, '')).join('\n') + '\n'
      : NOMBRES + filas.join('\n') + '\n'
    const { res, vueltas } = leerTodo(texto, sinTicket ? { mapa: {
      id_cliente: 'id_cliente', fecha: 'fecha', sucursal: 'sucursal', canal: 'canal', categoria: 'categoria',
      unidades: 'unidades', venta_neta_sin_iva: 'venta_neta_sin_iva', margen_neto_sin_iva: 'margen_neto_sin_iva' } } : {})
    assert.equal(vueltas, 2, 'se lee de nuevo guardando cada compra')
    assert.equal(res.desordenado, true)
    const f = res.filas[0]
    assert.equal(f[5], 3, `compras ${sinTicket ? 'sin' : 'con'} ticket`)
    const dim = (d: string, v: string) => res.dimensiones.find(x => x.dimension === d && x.valor === v)!.tickets
    assert.equal(dim('categoria', 'Almacén'), 3)
    assert.equal(dim('categoria', 'Bebidas'), 2)
    assert.equal(dim('sucursal', 'A'), 2)
    assert.equal(dim('canal', 'Smart'), 3)
  }
  // Con las filas de cada compra juntas (lo de siempre) no se lee de nuevo ni se guarda nada.
  const juntas = leerTodo(NOMBRES + '5;T1;2026-11-03;A;Smart;Almacén;1;10;1\n5;T1;2026-11-03;A;Smart;Bebidas;1;40;4\n5;T2;2026-11-04;A;Smart;Almacén;1;30;3\n')
  assert.equal(juntas.vueltas, 1)
  assert.equal(juntas.res.desordenado, false)
  assert.equal(juntas.res.filas[0][5], 2)
})

prueba('las fechas con el mes primero («11/15/2026») se leen así en todo el archivo; mezcladas, se dice', () => {
  // La primera es ambigua (se lee con el día primero) y la segunda dice que el mes va primero: se lee de nuevo.
  const { res, vueltas } = leerTodo(NOMBRES + '1;T1;11/02/2026;A;Smart;X;1;100;10\n2;T2;11/15/2026;A;Smart;X;1;50;5\n')
  assert.equal(vueltas, 2)
  assert.deepEqual(res.meses, ['2026-11'])
  // Lo aclaró el archivo: no hay nada que preguntar, pero se dice (al revés de como se escriben acá).
  assert.deepEqual(res.fechas, { orden: 'mes', por: 'archivo', ejemplo: '11/02/2026', aclara: '11/15/2026' })
  assert.throws(() => leerTodo(NOMBRES + '1;T1;15/11/2026;A;Smart;X;1;100;10\n2;T2;11/15/2026;A;Smart;X;1;50;5\n'),
    (e: unknown) => e instanceof ArchivoInvalido && /«15\/11\/2026» tiene el día primero y «11\/15\/2026» el mes primero/.test((e as Error).message))
})

prueba('si ninguna fecha lo aclara, el día va primero, y se dice con los meses y filas que quedan', () => {
  const texto = NOMBRES + '1;T1;03/11/2026;A;Smart;X;1;100;10\n1;T2;04/11/2026;A;Smart;X;1;50;5\n2;T3;05/10/2026;A;Smart;X;1;70;7\n'
  const { res } = leerTodo(texto)
  assert.deepEqual(res.meses, ['2026-10', '2026-11'])
  assert.deepEqual(res.fechas, { orden: 'dia', por: 'costumbre', ejemplo: '03/11/2026' })
  assert.deepEqual(res.filasPorMes, { '2026-11': 2, '2026-10': 1 })
  // Quien carga dice que el mes va primero: marzo, abril y mayo.
  const otra = leerTodo(texto, { fechas: 'mes' }).res
  assert.deepEqual(otra.meses, ['2026-03', '2026-04', '2026-05'])
  assert.deepEqual(otra.fechas, { orden: 'mes', por: 'elegido', ejemplo: '03/11/2026' })
})

prueba('cada parte cuenta todas sus filas: los nombres, lo de arriba, las vacías, las compras y las que no entran', () => {
  const r = new Resumidor(HOY_DIC)
  r.nuevoArchivo('enero.csv')
  r.agregarTexto('Compras de enero\n\n' + NOMBRES + '1;T1;2026-01-03;A;Smart;X;1;100;10\n\n9;T2;sin fecha;A;Smart;X;1;5;1\n')
  r.nuevoArchivo('febrero.csv')
  r.agregarTexto(NOMBRES + '2;T3;2026-02-03;A;Smart;X;1;50;5\n' + NOMBRES + '3;T4;2026-02-04;A;Smart;X;1;20;2\n')
  const res = r.terminar()
  assert.deepEqual(res.partes, [
    { nombre: 'enero.csv', lineas: 6, compras: 1, descartadas: 1, motivos: { fechaIlegible: 1 }, cabeceras: 1, arriba: 1, vacias: 2, sinLeer: null, cortada: false },
    { nombre: 'febrero.csv', lineas: 4, compras: 2, descartadas: 0, motivos: {}, cabeceras: 2, arriba: 0, vacias: 0, sinLeer: null, cortada: false },
  ])
  assert.ok(res.partes.every(cuadra))
})

// --- La venta de cada día (21/12/2026: para medir los eventos del Calendario; datos inventados) ---

prueba('los días que tiene cada mes', () => {
  assert.equal(diasDelMes('2026-11'), 30)
  assert.equal(diasDelMes('2026-12'), 31)
  assert.equal(diasDelMes('2026-02'), 28)
  assert.equal(diasDelMes('2028-02'), 29)
})

prueba('suma la venta de cada día y de cada día y categoría, con las compras y los clientes distintos', () => {
  const texto = NOMBRES
    + '1;10;2026-11-03;A;Salón;FRUTAS Y VERDURAS;1;100;30\n'
    + '1;10;2026-11-03;A;Salón;ALMACEN;1;50;10\n'
    + '1;10;2026-11-03;A;Salón;FRUTAS Y VERDURAS;1;20;5\n'
    + '2;11;2026-11-03;B;Salón;ALMACEN;2;80;20\n'
    + '1;12;2026-11-03;A;Salón;ALMACEN;1;10;2\n'      // otra compra del mismo cliente el mismo día
    + '2;13;04/11/2026;B;Salón;FRUTAS Y VERDURAS;1;40;12\n'
    + '3;14;2026-11;C;Salón;ALMACEN;1;70;7\n'           // sin el día: cuenta para el mes, no para los días
    + '3;15;2026-12-01;C;Salón;ALMACEN;1;5;1\n'
  const { res } = leerTodo(texto)
  assert.deepEqual(res.dias, [
    ['2026-11-03', 260, 67, 3, 2],
    ['2026-11-04', 40, 12, 1, 1],
    ['2026-12-01', 5, 1, 1, 1],
  ])
  assert.deepEqual(res.diasCategoria, [
    ['2026-11-03', 'ALMACEN', 140, 32, 3],
    ['2026-11-03', 'FRUTAS Y VERDURAS', 120, 35, 1],
    ['2026-11-04', 'FRUTAS Y VERDURAS', 40, 12, 1],
    ['2026-12-01', 'ALMACEN', 5, 1, 1],
  ])
  assert.equal(res.sinDia, 1)
  // Los días suman la venta del mes menos lo que vino sin el día.
  const nov = res.filas.filter(f => f[1] === '2026-11').reduce((s, f) => s + f[2], 0)
  assert.equal(nov - 70, 260 + 40)
})

prueba('la venta de cada día sale igual con las filas de una compra desordenadas', () => {
  const texto = NOMBRES
    + '1;10;2026-11-03;A;Salón;ALMACEN;1;50;10\n'
    + '2;11;2026-11-03;B;Salón;ALMACEN;2;80;20\n'
    + '1;10;2026-11-03;A;Salón;FRUTAS Y VERDURAS;1;100;30\n'
  const { res, vueltas } = leerTodo(texto)
  assert.equal(vueltas, 2)
  assert.equal(res.desordenado, true)
  assert.deepEqual(res.dias, [['2026-11-03', 230, 60, 2, 2]])
  assert.deepEqual(res.diasCategoria, [
    ['2026-11-03', 'ALMACEN', 130, 30, 2],
    ['2026-11-03', 'FRUTAS Y VERDURAS', 100, 30, 1],
  ])
})

prueba('un día que el mes no tiene no es un día: cuenta para el mes', () => {
  const { res } = leerTodo(NOMBRES + '1;1;2026-02-30;A;Salón;ALMACEN;1;10;1\n' + '1;2;2026-02-27;A;Salón;ALMACEN;1;5;1\n')
  assert.deepEqual(res.dias, [['2026-02-27', 5, 1, 1, 1]])
  assert.equal(res.sinDia, 1)
})

// --- La etapa 5 (22/12/2026): la venta por día y canal y el margen por artículo (datos inventados) ---

prueba('la venta de cada día por canal, con las compras de cada canal', () => {
  const texto = NOMBRES
    + '1;10;2026-11-03;A;Salón;ALMACEN;1;50;10\n'
    + '1;10;2026-11-03;A;Salón;FRUTAS Y VERDURAS;1;100;30\n'   // la misma compra: una por canal
    + '2;11;2026-11-03;B;Ecommerce;ALMACEN;2;80;20\n'
    + '3;12;2026-11-03;C;Smart;ALMACEN;1;10;2\n'
    + '2;13;2026-11-04;B;Ecommerce;ALMACEN;1;40;12\n'
    + '3;14;2026-11;C;Salón;ALMACEN;1;70;7\n'                   // sin el día: no va a los días
  const { res } = leerTodo(texto)
  assert.deepEqual(res.diasCanal, [
    ['2026-11-03', 'E-commerce', 80, 20, 1],
    ['2026-11-03', 'Smart', 10, 2, 1],
    ['2026-11-03', 'Tienda Inglesa', 150, 40, 1],
    ['2026-11-04', 'E-commerce', 40, 12, 1],
  ])
  // Los canales de cada día suman el día.
  for (const d of res.dias) {
    const suma = res.diasCanal.filter(c => c[0] === d[0]).reduce((s, c) => s + c[2], 0)
    assert.equal(suma, d[1])
  }
})

prueba('la venta por día y canal sale igual con las filas desordenadas', () => {
  const texto = NOMBRES
    + '1;10;2026-11-03;A;Salón;ALMACEN;1;50;10\n'
    + '2;11;2026-11-03;B;Ecommerce;ALMACEN;2;80;20\n'
    + '1;10;2026-11-03;A;Salón;FRUTAS Y VERDURAS;1;100;30\n'
  const { res, vueltas } = leerTodo(texto)
  assert.equal(vueltas, 2)
  assert.deepEqual(res.diasCanal, [['2026-11-03', 'E-commerce', 80, 20, 1], ['2026-11-03', 'Tienda Inglesa', 150, 40, 1]])
})

prueba('sin el margen ni el costo, producto_mes va sin la columna del margen', () => {
  // Quien carga eligió «No la tengo» para el margen.
  const r = new Resumidor(HOY_DIC, { mapa: {
    id_cliente: 'id_cliente', id_ticket: 'id_ticket', fecha: 'fecha', sucursal: 'sucursal', canal: 'canal', sku: 'sku',
    categoria: 'categoria', unidades: 'unidades', venta_neta_sin_iva: 'venta_neta_sin_iva' } })
  r.agregarTexto('id_cliente;id_ticket;fecha;sucursal;canal;SKU;categoria;unidades;venta_neta_sin_IVA\n'
                 + '1;1;2026-11-03;A;Salón;77;ALMACEN;1;100\n')
  const res = r.terminar()
  assert.equal(res.margenPorArticulo, false)
  assert.deepEqual([...r.lineasDeDetalle('producto_mes')], ['sku;mes;venta;unidades;tickets', '77;2026-11;100;1;1'])
})

// Quien carga dijo «No la tengo» para el margen; el costo de la línea quedó elegido.
const CON_COSTO = {
  id_cliente: 'nro_cliente', id_ticket: 'ticket', fecha: 'fecha', sucursal: 'local', canal: 'canal', sku: 'sku',
  categoria: 'rubro', unidades: 'cantidad', venta_neta_sin_iva: 'venta_neta', costo: 'costo_neto_sin_iva' }
const CABECERA_COSTO = 'Nro. cliente;Ticket;Fecha;Local;Canal;SKU;Rubro;Cantidad;Venta neta;Costo neto s/IVA\n'

prueba('con el costo y sin el margen, el margen es la venta menos el costo', () => {
  // Sin el margen, se pregunta (como en la etapa 1), aunque esté el costo.
  assert.throws(() => { const x = new Resumidor(HOY_DIC); x.agregarTexto(CABECERA_COSTO + '1;1;2026-11-03;A;Salón;77;ALMACEN;2;100,50;60,25\n'); x.terminar() },
    (e: unknown) => e instanceof HayQueElegirColumnas)
  const r = new Resumidor(HOY_DIC, { mapa: CON_COSTO })
  r.agregarTexto(CABECERA_COSTO
                 + '1;1;2026-11-03;A;Salón;77;ALMACEN;2;100,50;60,25\n'
                 + '1;1;2026-11-03;A;Salón;78;ALMACEN;1;40;30\n')
  const res = r.terminar()
  assert.equal(res.lectura?.mapa.costo, 'costo_neto_sin_iva')
  assert.equal(res.margenPorArticulo, true)
  assert.equal(res.margenDe, 'costo')
  // [cliente, mes, venta, margen, ...]: (100,50 − 60,25) + (40 − 30) = 50,25.
  assert.equal(res.filas[0][3], 50)
  const prod = [...r.lineasDeDetalle('producto_mes')]
  assert.deepEqual(prod, ['sku;mes;venta;unidades;tickets;margen;margen_sabe', '77;2026-11;101;2;1;40;1', '78;2026-11;40;1;1;10;1'])
  assert.deepEqual(res.dias, [['2026-11-03', 141, 50, 1, 1]])
})

prueba('una celda de costo vacía no es costo 0: esa línea va sin margen y su artículo queda sin margen', () => {
  // Revisión: leer('') es 0 y la línea quedaba con margen = venta (100%), marcada como sabida.
  const r = new Resumidor(HOY_DIC, { mapa: CON_COSTO })
  r.agregarTexto(CABECERA_COSTO
                 + '1;1;2026-11-03;A;Salón;77;ALMACEN;1;100;60\n'
                 + '1;1;2026-11-03;A;Salón;78;ALMACEN;1;40;\n'
                 + '2;2;2026-11-04;A;Salón;78;ALMACEN;1;50;n/d\n')
  const res = r.terminar()
  assert.equal(res.lineasSinCosto, 2)
  assert.equal(res.filas.find(f => f[0] === 1)?.[3], 40)          // 100 − 60, y la de 40 sin costo en 0
  const prod = [...r.lineasDeDetalle('producto_mes')]
  assert.deepEqual(prod, ['sku;mes;venta;unidades;tickets;margen;margen_sabe', '77;2026-11;100;1;1;40;1', '78;2026-11;90;2;2;0;0'])
  const cat = res.dimensiones.find(d => d.dimension === 'categoria' && d.valor === 'ALMACEN')
  assert.equal(cat?.margen, 40)
})

prueba('un «Costo» que parece de una unidad no se usa: se lee de nuevo sin él', () => {
  // Revisión: si el archivo trae el costo de una unidad, el margen del mes salía mal sin ningún aviso.
  let texto = CABECERA_COSTO
  for (let k = 0; k < 60; k++) texto += `${k + 1};${k + 1};2026-11-03;A;Salón;${70 + (k % 5)};ALMACEN;3;300;70\n`
  const r = new Resumidor(HOY_DIC, { mapa: CON_COSTO })
  assert.throws(() => { r.agregarTexto(texto); r.terminar() },
    (e: unknown) => e instanceof HayQueReleer && (e as HayQueReleer).ajustes.costo === 'no')
  const otra = new Resumidor(HOY_DIC, { mapa: CON_COSTO, costo: 'no' })
  otra.agregarTexto(texto)
  const res = otra.terminar()
  assert.equal(res.margenPorArticulo, false)
  assert.equal(res.margenDe, null)
  assert.equal(res.costoNoUsado, 'por_unidad')
  assert.equal(res.filas[0][3], 0)
  assert.equal([...otra.lineasDeDetalle('producto_mes')][0], 'sku;mes;venta;unidades;tickets')
  // El costo de la línea (× las unidades pasa la venta) sí se usa.
  let linea = CABECERA_COSTO
  for (let k = 0; k < 60; k++) linea += `${k + 1};${k + 1};2026-11-03;A;Salón;77;ALMACEN;3;300;210\n`
  const bien = new Resumidor(HOY_DIC, { mapa: CON_COSTO })
  bien.agregarTexto(linea)
  assert.equal(bien.terminar().margenDe, 'costo')
})

console.log(`resumen de Clientes VIP: ${pasaron} pruebas en verde`)
