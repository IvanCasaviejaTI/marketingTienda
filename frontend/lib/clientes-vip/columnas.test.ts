// Pruebas de qué columna es cada dato en un archivo de Clientes VIP con cualquier formato (Ivan,
// 15/12/2026: «lo ideal es que pueda venir alguien con el formato que quiera y subir el excel, el
// csv o lo que sea que tenga»): npm run test:clientes-vip. Con datos inventados.
import assert from 'node:assert/strict'
import {
  adivinarColumnas, claveDelMes, esColumnaDeIva, hayQuePreguntar, ivaDeLaVenta, mesesParaElegir, mesFijoDe, nombresRepetidos, paraRecordar, reconocer, type Campo,
  type Lectura, type Mapa,
} from './columnas'
import { ArchivoInvalido, HayQueElegirColumnas, Resumidor } from './resumen'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const HOY = new Date('2026-12-15T12:00:00Z')

/** Lee un texto entero y devuelve lo que pidió el lector, si pidió las columnas. */
function pedidoDe(texto: string, opciones = {}) {
  const r = new Resumidor(HOY, opciones)
  try {
    r.agregarTexto(texto)
    r.terminar()
  } catch (e) {
    if (e instanceof HayQueElegirColumnas) return e.pedido
    throw e
  }
  throw new Error('no pidió las columnas')
}

prueba('ningún nombre quedó en dos datos a la vez', () => {
  assert.deepEqual(nombresRepetidos(), [])
})

prueba('los nombres más comunes de cada dato, escritos de cualquier forma', () => {
  const casos: Record<string, string[]> = {
    id_cliente: ['id_cliente', 'Cliente', 'Nro cliente', 'Nro. de cliente', 'Número de cliente', 'N° cliente', 'Nº de Cliente',
      'Cod cliente', 'Código de cliente', 'Cod. Cliente', 'IdCliente', 'ID Socio', 'Nro. tarjeta', 'Tarjeta de cliente'],
    id_ticket: ['id_ticket', 'Ticket', 'Nro ticket', 'Nº Ticket', 'Comprobante', 'Nro. comprobante', 'Factura', 'Transacción'],
    fecha: ['Fecha', 'Día', 'Fecha de compra', 'Fecha de venta', 'Fecha Vta.', 'FECHA', 'Fecha (dd/mm/aaaa)'],
    venta_neta_sin_iva: ['venta_neta_sin_IVA', 'Venta neta s/IVA', 'Venta neta sin IVA', 'Importe sin IVA', 'Importe s/IVA ($U)',
      'Venta neta', 'Venta', 'Ventas', 'Importe', 'Monto', 'Total', 'Venta total'],
    margen_neto_sin_iva: ['Margen neto s/IVA', 'Margen neto', 'Margen', 'Ganancia', 'Utilidad'],
    unidades: ['Unidades', 'Cantidad', 'Cant.', 'Cant'],
    sucursal: ['Sucursal', 'Local', 'Tienda', 'Punto de venta', 'Pto. Vta.'],
    canal: ['Canal', 'Canal de venta'],
    categoria: ['Categoría', 'Sección', 'Rubro', 'Familia'],
    sku: ['SKU', 'Código de producto', 'Cod. artículo'],
    producto: ['Producto', 'Descripción', 'Artículo'],
    subcategoria: ['Subcategoría', 'SubCategoría', 'Subrubro', 'Subfamilia'],
    marca: ['Marca'],
    marca_propia: ['marca_propia', 'Marca propia', 'Es marca propia'],
  }
  for (const [campo, nombres] of Object.entries(casos)) {
    for (const n of nombres) assert.equal(reconocer(n)?.campo, campo, n)
  }
  // Lo que no es ningún dato (o es otro: el IVA solo, el precio unitario, un porcentaje).
  for (const n of ['IVA', 'Precio', 'Precio unitario', 'Margen %', 'Margen (%)', '% Margen', 'Nombre del cliente', 'Observaciones', '']) {
    assert.equal(reconocer(n), null, n)
  }
})

prueba('la venta y el margen: sin IVA antes que sin decir y nunca con IVA si hay uno sin; la más específica gana', () => {
  const venta = (nombres: string[]) => {
    const a = adivinarColumnas(nombres)
    return [a.mapa.venta_neta_sin_iva, a.dudas.venta_neta_sin_iva]
  }
  assert.deepEqual(venta(['Venta c/IVA', 'Venta s/IVA']), ['venta_sin_iva', undefined])
  assert.deepEqual(venta(['Venta s/IVA', 'Venta c/IVA']), ['venta_sin_iva', undefined])
  assert.deepEqual(venta(['Total con IVA', 'Importe neto de IVA']), ['importe_neto_de_iva', undefined])
  assert.deepEqual(venta(['Venta', 'Venta neta sin IVA']), ['venta_neta_sin_iva', undefined])
  assert.deepEqual(venta(['Monto', 'Venta neta']), ['venta_neta', undefined])
  // Sin decir nada del IVA: se usa, pero se pregunta (puede tenerlo).
  assert.deepEqual(venta(['Importe c/IVA', 'Importe']), ['importe', 'dudosa'])
  // Solo con IVA: se usa y se avisa.
  assert.deepEqual(venta(['Total IVA incluido']), ['total_iva_incluido', 'conIva'])
  const margen = adivinarColumnas(['Margen c/IVA', 'Margen %', 'Margen', 'Margen neto s/IVA']).mapa.margen_neto_sin_iva
  assert.equal(margen, 'margen_neto_sin_iva')
  assert.equal(adivinarColumnas(['Margen %', 'Ganancia']).mapa.margen_neto_sin_iva, 'ganancia')
})

prueba('el archivo de siempre se reconoce entero, sin preguntar', () => {
  for (const cabecera of [
    'id_cliente;id_ticket;fecha;sucursal;canal;SKU;producto;categoria;subcategoria;marca;marca_propia;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA',
    'id_cliente;id_ticket;Fecha;Sucursal;Canal;SKU;Producto;Categoría;Subcategoría;Unidades;Venta neta s/IVA;Margen neto s/IVA',
  ]) {
    const a = adivinarColumnas(cabecera.split(';'))
    assert.deepEqual(a.faltan, [])
    assert.deepEqual(a.dudas, {})
    assert.equal(hayQuePreguntar(a), false)
  }
  // Dos columnas que sirven igual para lo mismo: se pregunta.
  assert.deepEqual(adivinarColumnas(['id_cliente', 'Fecha', 'fecha', 'Venta neta s/IVA']).dudas, { fecha: 'empate' })
})

// Otro sistema: separado por comas, comillas, coma decimal, la fecha al revés y sin ticket.
const OTRO_SISTEMA = 'Nro. de cliente,Fecha de compra,Local,Canal de venta,Descripción,Rubro,Cantidad,"Importe s/IVA","Importe c/IVA",Ganancia\n'
  + '101,08/11/2026 10:15,Carrasco,Salón,"Pan, dulce ""casero""",Panadería,1,"1.234,50","1.506,09","300,00"\n'
  + '101,08/11/2026 10:20,Carrasco,Salón,Leche,Lácteos,2,"100,00","122,00","10,00"\n'
  + '101,08/11/2026 18:00,Carrasco,Ecommerce,Leche,Lácteos,1,"50,00","61,00","5,00"\n'
  + '101,9/11/26,Carrasco,Salón,Leche,Lácteos,1,"50,00","61,00","5,00"\n'
  + '102,2026-11-08,Pocitos,Salón,Queso,Lácteos,"0,5",200,244,50\n'

prueba('si falta una columna se pregunta antes de leer el resto, con la mejor suposición elegida y un ejemplo', () => {
  const p = pedidoDe(OTRO_SISTEMA)
  assert.equal(p.sinCabecera, false)
  assert.deepEqual(p.faltan, ['id_ticket'])
  assert.deepEqual(p.dudas, {})
  assert.deepEqual(p.sugerido, {
    id_cliente: 'nro_de_cliente', fecha: 'fecha_de_compra', sucursal: 'local', canal: 'canal_de_venta', producto: 'descripcion',
    categoria: 'rubro', unidades: 'cantidad', venta_neta_sin_iva: 'importe_sin_iva', margen_neto_sin_iva: 'ganancia',
  })
  assert.deepEqual(p.columnas[4], { nombre: 'Descripción', clave: 'descripcion', ejemplo: 'Pan, dulce "casero"' })
})

prueba('si falta el cliente, la fecha o la venta, se sigue buscando y se pregunta con la fila que más reconoce', () => {
  const p = pedidoDe('Compras de noviembre\nFecha;Total;Local;Nombre\n2026-11-03;100;Carrasco;Ana\n2026-11-04;70;Pocitos;Beto\n')
  assert.equal(p.sinCabecera, false)
  assert.deepEqual(p.columnas.map(c => c.nombre), ['Fecha', 'Total', 'Local', 'Nombre'])
  assert.deepEqual(p.sugerido, { fecha: 'fecha', venta_neta_sin_iva: 'total', sucursal: 'local' })
  assert.ok(p.faltan.includes('id_cliente'))
  assert.deepEqual(p.columnas.map(c => c.ejemplo), ['2026-11-03', '100', 'Carrasco', 'Ana'])
})

prueba('con el mapa elegido se lee; sin ticket, una compra es lo del mismo cliente, día, sucursal y canal', () => {
  const p = pedidoDe(OTRO_SISTEMA)
  const r = new Resumidor(HOY, { mapa: p.sugerido })
  r.agregarTexto(OTRO_SISTEMA)
  const res = r.terminar()
  assert.equal(res.filasArchivo, 5)
  assert.equal(res.descartadas, 0)
  assert.deepEqual(res.meses, ['2026-11'])
  const c101 = res.filas.find(f => f[0] === 101)!
  // venta 1.234,50 + 100 + 50 + 50 (sin IVA); margen; unidades; compras: el 8 en el salón (dos filas,
  // una compra), el 8 por e-commerce y el 9 en el salón; días: 2; e-commerce: 50.
  assert.deepEqual(c101.slice(0, 8), [101, '2026-11', 1435, 320, 5, 3, 2, 50])
  assert.equal(res.filas.find(f => f[0] === 102)![2], 200)
  const canal = Object.fromEntries(res.dimensiones.filter(d => d.dimension === 'canal').map(d => [d.valor, d.tickets]))
  assert.deepEqual(canal, { 'Tienda Inglesa': 3, 'E-commerce': 1 })
  assert.equal(res.lectura?.elegidas, true)
  assert.equal(res.lectura?.mapa.id_ticket, undefined)
})

prueba('«No la tengo»: sin canal, categoría, sucursal, margen ni unidades, con los valores de siempre', () => {
  const texto = 'Cliente;Día;Importe;Nombre\n5;2026-11-03;100;Ana\n5;2026-11-03;50;Ana\n6;2026-11-04;70;Beto\n'
  const p = pedidoDe(texto)
  assert.deepEqual(p.dudas, { id_cliente: 'dudosa', fecha: 'dudosa', venta_neta_sin_iva: 'dudosa' })
  const r = new Resumidor(HOY, { mapa: { id_cliente: 'cliente', fecha: 'dia', venta_neta_sin_iva: 'importe' } })
  r.agregarTexto(texto)
  const res = r.terminar()
  const valores = (dim: string) => res.dimensiones.filter(d => d.dimension === dim).map(d => [d.valor, d.venta, d.margen])
  assert.deepEqual(valores('canal'), [['Sin clasificar', 220, 0]])
  assert.deepEqual(valores('categoria'), [['Sin categoría', 220, 0]])
  assert.deepEqual(valores('sucursal'), [['Sin sucursal', 220, 0]])
  // [cliente, mes, venta, margen, unidades, compras, días]
  assert.deepEqual(res.filas.find(f => f[0] === 5)!.slice(0, 7), [5, '2026-11', 150, 0, 0, 1, 1])
})

prueba('el mapa elegido no puede dejar sin cliente, fecha o venta', () => {
  const r = new Resumidor(HOY, { mapa: { id_cliente: 'cliente', venta_neta_sin_iva: 'importe' } })
  assert.throws(() => r.agregarTexto('Cliente;Día;Importe\n5;2026-11-03;100\n'),
    (e: unknown) => e instanceof ArchivoInvalido && /fecha/.test((e as Error).message))
})

prueba('el mismo formato la próxima vez no pregunta: se acuerda del mapa por la firma de las columnas', () => {
  const texto = 'Cliente;Día;Importe;Nombre\n5;2026-11-03;100;Ana\n'
  const mapa: Mapa = { id_cliente: 'cliente', fecha: 'dia', venta_neta_sin_iva: 'importe' }
  const r = new Resumidor(HOY, { recordados: { 'cliente|dia|importe|nombre': mapa } })
  r.agregarTexto(texto)
  const res = r.terminar()
  assert.equal(res.venta, 100)
  assert.equal(res.lectura?.firma, 'cliente|dia|importe|nombre')
  // Con otras columnas, el recuerdo no se usa; uno roto (sin la fecha), tampoco: se pregunta.
  assert.ok(pedidoDe('Cliente;Día;Importe\n5;2026-11-03;100\n', { recordados: { 'cliente|dia|importe|nombre': mapa } }))
  assert.ok(pedidoDe(texto, { recordados: { 'cliente|dia|importe|nombre': { id_cliente: 'cliente', venta_neta_sin_iva: 'importe' } } }))
})

prueba('en un Excel con otra hoja de otro formato: la que se reconoce sola se lee y la otra, con el mapa elegido', () => {
  const r = new Resumidor(HOY, { mapa: { id_cliente: 'cliente', fecha: 'dia', venta_neta_sin_iva: 'importe' } })
  r.nuevoArchivo('Octubre')
  r.agregarFila(['id_cliente', 'id_ticket', 'Fecha', 'Sucursal', 'Canal', 'Categoría', 'Unidades', 'Venta neta s/IVA', 'Margen neto s/IVA'])
  r.agregarFila(['5', '1', '2026-10-03', 'A', 'Smart', 'X', '1', '100', '10'])
  r.continuarEn('Noviembre')
  r.agregarFila(['Cliente', 'Día', 'Importe'])
  r.agregarFila(['6', '2026-11-04', '70'])
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2026-10', '2026-11'])
  assert.equal(res.venta, 170)
  assert.equal(res.descartadas, 0)
})

prueba('separado por tabulación o por |, y con un título arriba de los nombres', () => {
  const cab = ['id_cliente', 'id_ticket', 'fecha', 'sucursal', 'canal', 'categoria', 'unidades', 'venta_neta_sin_IVA', 'margen_neto_sin_IVA']
  const fila = ['1', '1', '2026-11-01', 'A', 'Smart', 'X', '1', '10,4', '1']
  for (const sep of ['\t', '|', ',']) {
    const r = new Resumidor(HOY)
    r.agregarTexto(`Compras de noviembre\n\n${cab.join(sep)}\n${fila.map(x => (x.includes(sep) ? `"${x}"` : x)).join(sep)}\n`)
    const res = r.terminar()
    assert.equal(res.filasArchivo, 1, JSON.stringify(sep))
    assert.equal(res.filas[0][2], 10)
    assert.equal(res.filas[0][8], 10) // Smart
  }
})

prueba('un texto entre comillas con saltos de línea es una sola fila (y la numeración sigue la de Excel)', () => {
  const r = new Resumidor(HOY)
  const texto = 'id_cliente,id_ticket,fecha,sucursal,canal,categoria,unidades,venta_neta_sin_iva,margen_neto_sin_iva,producto\n'
    + '1,1,2026-11-01,A,Smart,X,1,10,1,"Pan\ncon salto"\n' // fila 2
    + '2,2,2026-11-01,A,Smart,X,1,20,1,Leche\n' // fila 3
    + '3,3,2026-11-01,A,Smart,X,1,"1,234.5",1,"Queso ""azul"", rallado"\n' // fila 4
    + '0,4,2026-11-01,A,Smart,X,1,20,1,Nada\n' // fila 5: cliente 0
  for (let k = 0; k < texto.length; k += 5) r.agregarTexto(texto.slice(k, k + 5))
  const res = r.terminar()
  assert.equal(res.filasArchivo, 4)
  assert.equal(res.clientes, 3)
  assert.equal(res.filas.find(f => f[0] === 3)![2], 1235)
  assert.deepEqual(res.primerasDescartadas, [{ fila: 5, archivo: '', motivo: 'clienteNoNumero', dato: '0' }])
})

prueba('una comilla suelta al principio de un texto no se come el resto del archivo', () => {
  const r = new Resumidor(HOY)
  let texto = 'id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_iva;margen_neto_sin_iva;producto\n'
    + '1;1;2026-11-01;A;Smart;X;1;10;1;"TV 32\n'
  for (let k = 0; k < 60; k++) texto += `${k + 2};${k + 2};2026-11-01;A;Smart;X;1;20;1;Leche\n`
  r.agregarTexto(texto + '99;99;2026-11-01;A;Smart;X;1;5;1;"sin cerrar')
  const res = r.terminar()
  assert.equal(res.filasArchivo, 62)
  assert.equal(res.venta, 10 + 60 * 20 + 5)
})

prueba('un archivo sin los nombres de las columnas: se eligen por su lugar', () => {
  const texto = '101;2026-11-08;100\n101;2026-11-08;50\n102;2026-11-09;70\n'
  const p = pedidoDe(texto)
  assert.equal(p.sinCabecera, true)
  assert.deepEqual(p.columnas, [
    { nombre: 'Columna 1', clave: '#1', ejemplo: '101' },
    { nombre: 'Columna 2', clave: '#2', ejemplo: '2026-11-08' },
    { nombre: 'Columna 3', clave: '#3', ejemplo: '100' },
  ])
  const r = new Resumidor(HOY, { mapa: { id_cliente: '#1', fecha: '#2', venta_neta_sin_iva: '#3' } })
  r.agregarTexto(texto)
  const res = r.terminar()
  assert.equal(res.filasArchivo, 3)
  assert.equal(res.venta, 220)
  assert.equal(res.clientes, 2)
  assert.equal(res.lectura?.sinCabecera, true)
  // Una columna que la primera fila no tiene (vacía al final) también se puede elegir por su lugar.
  const corta = new Resumidor(HOY, { mapa: { id_cliente: '#1', fecha: '#2', venta_neta_sin_iva: '#3', categoria: '#4' } })
  corta.agregarTexto('101;2026-11-08;100\n102;2026-11-08;50;Bebidas\n')
  const cats = corta.terminar().dimensiones.filter(d => d.dimension === 'categoria').map(d => [d.valor, d.venta])
  assert.deepEqual(cats, [['Sin categoría', 100], ['Bebidas', 50]])
})

prueba('dos CSV pegados uno abajo del otro: los nombres repetidos en el medio no son una compra', () => {
  const cab = 'id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA\n'
  const r = new Resumidor(HOY)
  r.agregarTexto(cab + '1;1;2026-10-01;A;Smart;X;1;10;1\n' + cab + '2;2;2026-11-01;A;Smart;X;1;20;1\n')
  const res = r.terminar()
  assert.equal(res.filasArchivo, 2)
  assert.equal(res.descartadas, 0)
  assert.equal(res.venta, 30)
})

prueba('el mapa sirve igual en un Excel y en cada CSV de un zip, aunque las columnas cambien de lugar', () => {
  const mapa: Partial<Record<Campo, string>> = { id_cliente: 'cliente', fecha: 'dia', venta_neta_sin_iva: 'importe' }
  const r = new Resumidor(HOY, { mapa })
  r.nuevoArchivo('enero.csv')
  r.agregarTexto('Cliente;Día;Importe\n5;2026-01-03;100\n')
  r.nuevoArchivo('febrero.csv')
  r.agregarTexto('Importe;Cliente;Día\n70;6;2026-02-03\n')
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2026-01', '2026-02'])
  assert.equal(res.venta, 170)
})

// --- Revisión del 15/12/2026 ---

prueba('«Neto» y «Subtotal» le ganan a «Total»; con una columna «IVA», «Total» es con IVA', () => {
  const venta = (nombres: string[]) => {
    const a = adivinarColumnas(['Cliente', 'Fecha', ...nombres])
    return [a.mapa.venta_neta_sin_iva, a.dudas.venta_neta_sin_iva]
  }
  assert.deepEqual(venta(['Neto', 'IVA', 'Total']), ['neto', undefined])
  assert.deepEqual(venta(['Total', 'Neto']), ['neto', undefined])
  assert.deepEqual(venta(['Subtotal', 'Total']), ['subtotal', undefined])
  assert.deepEqual(venta(['Subtotal', 'IVA']), ['subtotal', undefined])
  // Solo «Total» con el IVA al lado: es con IVA, se usa y se avisa.
  assert.deepEqual(venta(['Total', 'IVA']), ['total', 'conIva'])
  // La columna del IVA no es la venta.
  assert.equal(reconocer('Monto IVA'), null)
  assert.equal(esColumnaDeIva('IVA 22%'), true)
  assert.equal(esColumnaDeIva('Venta c/IVA'), false)
  // Y la pantalla dice de qué columna sale la venta y si es con o sin IVA.
  assert.equal(ivaDeLaVenta(['Neto', 'IVA', 'Total'], 0), 'sin')
  assert.equal(ivaDeLaVenta(['Neto', 'IVA', 'Total'], 2), 'con')
  assert.equal(ivaDeLaVenta(['Importe s/IVA'], 0), 'sin')
  assert.equal(ivaDeLaVenta(['Importe'], 0), 'noDice')
  const r = new Resumidor(HOY)
  r.agregarTexto('id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;margen;Neto;IVA;Total\n1;1;2026-11-01;A;Smart;X;1;1;100;22;122\n')
  const res = r.terminar()
  assert.equal(res.venta, 100)
  assert.deepEqual(res.lectura?.venta, { columna: 'Neto', iva: 'sin' })
})

prueba('lo que adivinaba mal sin preguntar: «Departamento», «Tarjeta», «Documento» y «Es …»', () => {
  // «Departamento» puede ser Montevideo o Canelones: se usa como categoría, pero se pregunta.
  assert.deepEqual(reconocer('Departamento'), { campo: 'categoria', orden: 6, dudosa: true, conIva: false })
  // «Tarjeta» sola es la de pago (VISA, OCA): no es el cliente. «Nro. tarjeta» puede serlo: se pregunta.
  assert.equal(reconocer('Tarjeta'), null)
  assert.equal(reconocer('Nro. tarjeta')?.dudosa, true)
  // «Documento» puede ser la cédula del cliente: no es el ticket.
  assert.equal(reconocer('Documento'), null)
  assert.equal(reconocer('Nro. documento')?.dudosa, true)
  // «es» no es de relleno: «Es socio» es un sí o no, no el número de socio.
  assert.equal(reconocer('Es socio'), null)
  assert.equal(reconocer('Socio')?.campo, 'id_cliente')
  const a = adivinarColumnas(['Tarjeta', 'Fecha', 'Importe neto', 'Departamento'])
  assert.deepEqual(a.faltan.includes('id_cliente'), true)
  assert.equal(a.dudas.categoria, 'dudosa')
})

prueba('lo elegido se recuerda solo si con eso entró alguna compra', () => {
  const lectura: Lectura = {
    archivo: '', columnas: [], mapa: { id_cliente: 'cliente', fecha: 'dia', venta_neta_sin_iva: 'importe' }, firma: 'cliente|dia|importe',
    elegidas: true, sinCabecera: false, venta: { columna: 'Importe', iva: 'noDice' },
  }
  assert.equal(paraRecordar(lectura, 0), null) // con ninguna compra, seguro está mal elegido
  assert.deepEqual(paraRecordar(lectura, 3), { firma: 'cliente|dia|importe', mapa: lectura.mapa })
  assert.equal(paraRecordar({ ...lectura, elegidas: false }, 3), null) // lo reconoció solo: no hace falta
  assert.equal(paraRecordar({ ...lectura, sinCabecera: true }, 3), null) // por lugar: no se reconoce la próxima
  assert.equal(paraRecordar(null, 3), null)
})

prueba('un archivo que identifica al cliente solo con «Cédula» o «CI»: es el número de cliente (dudoso), como antes', () => {
  // Antes de la etapa 6, «Cédula» y «CI» eran nombres dudosos del número de cliente. Desde la etapa 6 son la columna
  // opcional de la cédula: un archivo sin otra columna de cliente decía «falta id_cliente».
  for (const nombre of ['Cédula', 'CI']) {
    const a = adivinarColumnas([nombre, 'Fecha', 'Venta neta sin IVA', 'Sucursal', 'Canal', 'Categoría'])
    assert.ok(a.mapa.id_cliente, nombre)
    assert.equal(a.mapa.cedula, undefined, nombre)
    assert.equal(a.dudas.id_cliente, 'dudosa', nombre)
    assert.ok(!a.faltan.includes('id_cliente'), nombre)
  }
  // Con una columna de cliente, «Cédula» es la cédula (para Salesforce).
  const b = adivinarColumnas(['Nro Cliente', 'Cédula', 'Fecha', 'Venta neta sin IVA'])
  assert.ok(b.mapa.id_cliente && b.mapa.cedula && b.mapa.id_cliente !== b.mapa.cedula)
})

prueba('el costo de la línea, opcional y solo con nombres exactos (etapa 5)', () => {
  assert.equal(reconocer('Costo')?.campo, 'costo')
  assert.equal(reconocer('Costo neto s/IVA')?.campo, 'costo')
  assert.equal(reconocer('Costo de venta')?.campo, 'costo')
  assert.equal(reconocer('CMV')?.campo, 'costo')
  assert.equal(reconocer('Costo c/IVA'), null)         // con IVA: el margen saldría mal
  assert.equal(reconocer('Costo %'), null)
  assert.equal(reconocer('Costo unitario'), null)      // por unidad: no es el de la línea
  assert.equal(reconocer('Costo de envío'), null)
  // Sin dudas que pregunten: es opcional.
  const a = adivinarColumnas(['id cliente', 'fecha', 'venta', 'costo'])
  assert.equal(a.mapa.costo, 'costo')
  assert.equal(a.dudas.costo, undefined)
  // Revisión: el margen sigue faltando aunque esté el costo (se le pregunta a quien carga, como en la etapa 1): el
  // costo puede ser el de una unidad y el margen del mes es el del tablero.
  assert.ok(a.faltan.includes('margen_neto_sin_iva'))
  assert.equal(hayQuePreguntar(a), true)
  assert.ok(adivinarColumnas(['id cliente', 'fecha', 'venta']).faltan.includes('margen_neto_sin_iva'))
  assert.deepEqual(nombresRepetidos(), [])
})

prueba('un archivo de un solo mes, sin la fecha: el mes lo dice quien carga y no se guarda para el próximo', () => {
  assert.equal(mesFijoDe({ fecha: claveDelMes('2026-11') }), '2026-11')
  for (const mal of ['mes:2026-13', 'mes:', 'fecha', undefined]) assert.equal(mesFijoDe({ fecha: mal }), null)
  const meses = mesesParaElegir(new Date('2026-12-29T12:00:00Z'))
  assert.deepEqual([meses[0], meses[1], meses[11], meses[12]], ['2026-11', '2026-10', '2025-12', '2026-12'])
  assert.equal(mesesParaElegir(new Date('2027-01-05T12:00:00Z'))[0], '2026-12')
  // Sin la fecha se pregunta, con lo demás ya reconocido.
  const CSV = 'Nro cliente;Sucursal;Cantidad de compras;Venta neta sin IVA;Costo sin IVA\n7;Centro;4;1000;600\n8;Centro;2;500;400\n'
  const pedido = pedidoDe(CSV)
  assert.ok(pedido.faltan.includes('fecha') && pedido.faltan.includes('margen_neto_sin_iva'))
  assert.deepEqual([pedido.sugerido.compras, pedido.sugerido.costo], ['cantidad_de_compras', 'costo_sin_iva'])
  const r = new Resumidor(HOY, { mapa: { ...pedido.sugerido, fecha: claveDelMes('2026-11') } })
  r.agregarTexto(CSV)
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2026-11'])
  assert.deepEqual(res.filas.map(f => [f[0], f[2], f[3], f[5]]), [[7, 1000, 400, 4], [8, 500, 100, 2]])  // margen = venta − costo
  assert.deepEqual([res.dias.length, res.sinDia, res.margenDe], [0, 2, 'costo'])
  // Guardado, el archivo de diciembre entraría en noviembre sin preguntar.
  assert.equal(paraRecordar(res.lectura, res.filas.length), null)
  // Una columna «Mes» también sirve de fecha, pero se pregunta.
  assert.equal(adivinarColumnas(['cliente', 'mes', 'venta neta']).dudas.fecha, 'dudosa')
})

prueba('un mes a mano que todavía no llegó no entra', () => {
  const r = new Resumidor(HOY, { mapa: { id_cliente: 'cliente', venta_neta_sin_iva: 'venta', fecha: claveDelMes('2027-01') } })
  r.agregarTexto('cliente;venta\n7;1000\n')
  assert.equal(r.terminar().filas.length, 0)
})

prueba('cuántas compras hizo cada cliente, en un archivo ya sumado', () => {
  const leer = (texto: string, mapa: Mapa) => {
    const r = new Resumidor(HOY, { mapa: { fecha: claveDelMes('2026-11'), ...mapa } })
    r.agregarTexto(texto)
    return r.terminar()
  }
  const base: Mapa = { id_cliente: 'cliente', venta_neta_sin_iva: 'venta', sucursal: 'sucursal', compras: 'compras' }
  // Por sucursal: se suman.
  const a = leer('cliente;sucursal;compras;venta\n7;Centro;3;100\n7;Pocitos;2;50\n', base)
  assert.equal(a.filas[0][5], 5)
  const deA = (d: string, v: string) => a.dimensiones.find(x => x.dimension === d && x.valor === v)?.tickets
  assert.deepEqual([deA('sucursal', 'Centro'), deA('sucursal', 'Pocitos')], [3, 2])
  // Por categoría: una misma compra está en varias filas; va el número más alto y no la suma, vengan como vengan.
  const b = leer('cliente;sucursal;rubro;compras;venta\n7;Centro;Lácteos;3;100\n7;Centro;Carnes;4;200\n7;Centro;Bazar;1;50\n',
    { ...base, categoria: 'rubro' })
  assert.equal(b.filas[0][5], 4)
  const deB = (d: string, v: string) => b.dimensiones.find(x => x.dimension === d && x.valor === v)?.tickets
  assert.deepEqual([deB('sucursal', 'Centro'), deB('categoria', 'Lácteos'), deB('categoria', 'Carnes')], [4, 3, 4])
  // Una celda vacía cuenta una compra; con el número de ticket, la cantidad no se usa.
  assert.equal(leer('cliente;sucursal;compras;venta\n7;Centro;;100\n', base).filas[0][5], 1)
  assert.equal(leer('cliente;sucursal;ticket;compras;venta\n7;Centro;91;8;100\n7;Centro;92;8;50\n', { ...base, id_ticket: 'ticket' }).filas[0][5], 2)
})

prueba('«Tickets», en plural, puede ser cuántos hizo: se pregunta', () => {
  assert.equal(adivinarColumnas(['cliente', 'fecha', 'tickets', 'venta neta']).dudas.id_ticket, 'dudosa')
  assert.equal(adivinarColumnas(['cliente', 'fecha', 'ticket', 'venta neta']).dudas.id_ticket, undefined)
  assert.equal(reconocer('Cantidad de tickets')?.campo, 'compras')
  assert.equal(reconocer('Compras'), null)            // puede ser la plata
})

console.log(`columnas de Clientes VIP: ${pasaron} pruebas en verde`)
