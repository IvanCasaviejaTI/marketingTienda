// Pruebas de cómo se leen los números, las fechas y el texto de un archivo de Clientes VIP venga
// como venga (Ivan, 15/12/2026: «lo ideal es que pueda venir alguien con el formato que quiera»):
// npm run test:clientes-vip. Con datos inventados.
import assert from 'node:assert/strict'
import {
  ColumnaDeNumeros, detectarSeparador, HayQueReleer, leerFecha, mesDe, numero, ordenDeLaFecha, pareceDeDatos, partirLinea,
  type Separador,
} from './formatos'
import { ArchivoInvalido, Resumidor } from './resumen'
import { codificacionDe, ES_XLSB, leerTexto, tipoDeArchivo } from './texto'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}
async function pruebaAsync(nombre: string, fn: () => Promise<void>) {
  await fn()
  pasaron++
  console.log('  ✓', nombre)
}

const HOY = new Date('2026-12-15T12:00:00Z')

prueba('números con coma o punto decimal, con separador de miles, con moneda y negativos de contabilidad', () => {
  assert.equal(numero('335.79'), 335.79)
  assert.equal(numero('107,38'), 107.38)
  assert.equal(numero('1.234,56'), 1234.56)
  assert.equal(numero('1,234.56'), 1234.56)
  assert.equal(numero('1.234.567'), 1234567)
  assert.equal(numero('1,234,567'), 1234567)
  assert.equal(numero('1.234.567,8'), 1234567.8)
  assert.equal(numero('$ 1 234,50'), 1234.5)
  assert.equal(numero('UYU 99'), 99)
  assert.equal(numero('-3,5'), -3.5)
  assert.equal(numero('(12,5)'), -12.5)
  assert.equal(numero('12,5-'), -12.5)
  assert.equal(numero(' 7 '), 7)
  // Con una o dos cifras (o más de tres) después de un solo separador, es el decimal.
  assert.equal(numero('1,5'), 1.5)
  assert.equal(numero('0,420'), 0.42)
  assert.equal(numero('1234,567'), 1234.567)
  // Suelto, sin su columna, lo ambiguo («1.234»: tres cifras) es de miles, como se escriben los montos
  // acá y en inglés. En el archivo lo decide toda la columna (ColumnaDeNumeros).
  assert.equal(numero('1,234'), 1234)
  assert.equal(numero('1.234'), 1234)
  for (const nada of ['', 'x', '-', 'n/a', undefined]) assert.equal(numero(nada), 0)
})

/** Lee una columna entera de números (como el Resumidor, fila por fila). */
function columna(valores: string[], forzado: Separador | null = null, archivo: { decimal: Separador | null } = { decimal: null },
                 campo: 'venta_neta_sin_iva' | 'unidades' = 'venta_neta_sin_iva') {
  const c = new ColumnaDeNumeros(campo, forzado, archivo)
  return { leidos: valores.map(v => c.leer(v)), c }
}

// Revisión del 15/12/2026: «15.000» daba 15, «1.235» daba 1,235 y «1.234.567» daba 1.234.567, todo en
// la misma columna (escalas mezcladas).
prueba('los números de una columna se leen todos igual: el separador lo decide la columna, no cada número', () => {
  // Montos enteros con separador de miles (acá y en inglés): sin nada que diga otra cosa, de miles.
  assert.deepEqual(columna(['15.000', '1.235', '1.234.567', '980']).leidos, [15000, 1235, 1234567, 980])
  assert.deepEqual(columna(['15,000', '1,235', '980']).leidos, [15000, 1235, 980])
  // Un número con los dos separadores dice cuál es el decimal (el de la derecha): «15,000» es quince.
  assert.deepEqual(columna(['1.234,56', '15,000', '1.235']).leidos, [1234.56, 15, 1235])
  // Uno o dos dígitos después (o un cero adelante) es decimal: «1.235» es uno coma doscientos treinta y cinco.
  assert.deepEqual(columna(['335.79', '1.235', '0.420']).leidos, [335.79, 1.235, 0.42])
  // En las unidades, lo que dijo otra columna del archivo sirve para sus ambiguos («2.500» kilos en un
  // archivo con «335.79»); un monto que sigue ambiguo es de miles aunque otra columna diga otra cosa.
  assert.deepEqual(columna(['1.235', '2.500'], null, { decimal: '.' }, 'unidades').leidos, [1.235, 2.5])
  assert.deepEqual(columna(['1.235', '15.000'], null, { decimal: '.' }).leidos, [1235, 15000])
  // Lo que eligió quien carga (o se supo en una lectura anterior) manda.
  assert.deepEqual(columna(['1.235', '15.000'], '.').leidos, [1.235, 15])
})

prueba('si la columna aclara después que un ambiguo se leyó mal, se lee de nuevo (nunca dos escalas)', () => {
  const c = new ColumnaDeNumeros('unidades', null, { decimal: null })
  assert.equal(c.leer('1.235'), 1235) // todavía nada lo aclara: de miles
  assert.throws(() => c.leer('0.5'), (e: unknown) => e instanceof HayQueReleer && e.ajustes.decimales?.unidades === '.')
  // Si lo que aclara coincide con lo leído, sigue sin volver a leer.
  const bien = new ColumnaDeNumeros('venta_neta_sin_iva', null, { decimal: null })
  assert.deepEqual(['1.235', '15.000', '1.234.567'].map(v => bien.leer(v)), [1235, 15000, 1234567])
})

prueba('lo ambiguo que nada aclaró se muestra (con cómo se leyó y por qué) y lo aclarado no', () => {
  assert.deepEqual(columna(['15.000', '1.235']).c.dudoso(),
    { campo: 'venta_neta_sin_iva', ejemplo: '15.000', decimal: false, cuantos: 2, por: 'costumbre' })
  assert.deepEqual(columna(['1.235'], null, { decimal: '.' }, 'unidades').c.dudoso()?.por, 'archivo')
  assert.deepEqual(columna(['1.235'], null, { decimal: '.' }).c.dudoso()?.por, 'costumbre')
  assert.deepEqual(columna(['1.235'], '.').c.dudoso(), { campo: 'venta_neta_sin_iva', ejemplo: '1.235', decimal: true, cuantos: 1, por: 'elegido' })
  assert.equal(columna(['1.235', '1.234.567']).c.dudoso(), null) // «1.234.567» lo aclaró
  assert.equal(columna(['335.79', '12']).c.dudoso(), null) // nada ambiguo
  // Una columna que mezcla formatos lo dice.
  assert.equal(columna(['1.234,56', '335.79']).c.mezcla, '335.79')
})

prueba('las fechas «11/02/2026» dicen si el día o el mes va primero', () => {
  assert.equal(ordenDeLaFecha('15/11/2026'), 'dia')
  assert.equal(ordenDeLaFecha('11/15/2026'), 'mes')
  assert.equal(ordenDeLaFecha('11/02/2026 10:30'), 'ambigua')
  assert.equal(ordenDeLaFecha('30/13/2026'), null) // ninguna parte puede ser el mes
  assert.equal(ordenDeLaFecha('2026-11-02'), null)
  assert.equal(leerFecha('11/02/2026'), 20260211)
  assert.equal(leerFecha('11/02/2026', true), 20261102)
  assert.equal(leerFecha('2026-11-02', true), 20261102) // al derecho no cambia
})

prueba('fechas al derecho, al revés, con dos cifras de año, con hora, con el mes en letras y la serie de Excel', () => {
  const nov8 = 20261108
  for (const f of ['2026-11-08', '2026-11-08 14:35:00', '2026-11-08T14:35:00Z', '2026/11/08', '2026.11.08',
    '08/11/2026', '8/11/2026', '8/11/26', '08/11/2026 14:35', '08-11-2026', '08.11.2026', '8-nov-2026', '8-Nov-26',
    '08 nov 2026', '8 de noviembre de 2026', 'Nov 8, 2026', '20261108', '46334', '46334.6041666667']) {
    assert.equal(leerFecha(f), nov8, f)
  }
  assert.equal(leerFecha('2026-03'), 20260300) // solo el mes: el día queda en 0
  assert.equal(leerFecha('3/9/2026'), 20260903) // el día va primero
  assert.equal(leerFecha('1-set-2026'), 20260901) // «setiembre»
  assert.equal(leerFecha(''), 0)
  assert.equal(leerFecha('  '), 0)
  assert.equal(leerFecha('mañana'), -1)
  assert.equal(leerFecha('8 de brumario'), -1)
  assert.equal(mesDe('2026-03-14'), '2026-03')
  assert.equal(mesDe('14/3/2026'), '2026-03')
  assert.equal(mesDe('46022'), '2025-12')
  assert.equal(mesDe('30/13/2019'), '2019-13') // el mes que no existe lo rechaza problemaDelMes
  assert.equal(mesDe('8/11/99'), '1999-11') // y este, por viejo
  assert.equal(mesDe('mañana'), null)
})

prueba('el separador sale de la línea: ; , tabulación o |, sin contar los que están entre comillas', () => {
  assert.equal(detectarSeparador('id_cliente;id_ticket;fecha'), ';')
  assert.equal(detectarSeparador('id_cliente,id_ticket,fecha'), ',')
  assert.equal(detectarSeparador('id_cliente\tid_ticket\tfecha'), '\t')
  assert.equal(detectarSeparador('id_cliente|id_ticket|fecha'), '|')
  assert.equal(detectarSeparador('"Venta; neta",Cliente,Fecha'), ',')
  assert.equal(detectarSeparador('Cliente;Fecha;Importe (sin IVA, en pesos)'), ';')
  assert.equal(detectarSeparador('una sola columna'), ';')
})

prueba('los campos entre comillas: el separador adentro no corta y "" es una comilla', () => {
  assert.deepEqual(partirLinea('a;b;c', ';'), ['a', 'b', 'c'])
  assert.deepEqual(partirLinea('a;;c;', ';'), ['a', '', 'c', ''])
  assert.deepEqual(partirLinea('1,"Pan, dulce","1.234,50"', ','), ['1', 'Pan, dulce', '1.234,50'])
  assert.deepEqual(partirLinea('"TV 32"" Samsung";"dice ""hola""";""', ';'), ['TV 32" Samsung', 'dice "hola"', ''])
  assert.deepEqual(partirLinea('1, "con espacio" ,3', ','), ['1', 'con espacio ', '3'])
  // Una comilla en el medio de un campo es una comilla más (un «TV 32"» sin comillas alrededor).
  assert.deepEqual(partirLinea('1;TV 32";3', ';'), ['1', 'TV 32"', '3'])
  // Abierta: el campo sigue en la línea siguiente.
  assert.equal(partirLinea('1;"Pan', ';'), null)
  assert.deepEqual(partirLinea('1;"Pan\ncon salto";3', ';'), ['1', 'Pan\ncon salto', '3'])
  assert.deepEqual(partirLinea('a\tb\t"c\td"', '\t'), ['a', 'b', 'c\td'])
})

prueba('una fila de datos no se confunde con los nombres de las columnas', () => {
  assert.equal(pareceDeDatos(['101', '08/11/2026', '1.234,50', 'Carrasco']), true)
  assert.equal(pareceDeDatos(['Cliente', 'Fecha', 'Importe']), false)
  assert.equal(pareceDeDatos(['', '', '']), false)
  // Una compra con muchos textos (sucursal, canal, producto, marca…) también es de datos.
  assert.equal(pareceDeDatos(['1001', 'T1', '46329', 'Carrasco', 'Salón', 'Almacén', '2', '1234.56', '200.5',
    'Almacén varios', 'Producto de Almacén', 'Marca X', 'No']), true)
  assert.equal(pareceDeDatos(['Generado: 15/12/2026', '', '']), false) // un título con una fecha no
})

const CABECERA = 'id_cliente;id_ticket;fecha;sucursal;canal;Categoría;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA\n'
const FILA = '1;1;2026-11-01;Carrasco;Salón;Almacén;1;10;1\n'

/** Un texto en Windows-1252 (como el «CSV (delimitado por comas)» de Excel): las tildes en un byte. */
function enWindows1252(texto: string): Uint8Array {
  return Uint8Array.from([...texto].map(ch => ch.charCodeAt(0)))
}
function enUtf16(texto: string): Uint8Array {
  const b = new Uint8Array(2 + texto.length * 2)
  b[0] = 0xff
  b[1] = 0xfe
  for (let k = 0; k < texto.length; k++) { b[2 + 2 * k] = texto.charCodeAt(k) & 0xff; b[3 + 2 * k] = texto.charCodeAt(k) >> 8 }
  return b
}

;(async () => {
  await pruebaAsync('el CSV que guarda Excel en Windows (Windows-1252) y el «Texto Unicode» (UTF-16) se leen con sus tildes', async () => {
    assert.equal(codificacionDe(new TextEncoder().encode('Categoría')), 'utf-8')
    assert.equal(codificacionDe(enWindows1252('Categoría')), 'windows-1252')
    assert.equal(codificacionDe(enUtf16('Categoría')), 'utf-16le')
    for (const bytes of [enWindows1252(CABECERA + FILA), enUtf16(CABECERA + FILA), new TextEncoder().encode('\uFEFF' + CABECERA + FILA)]) {
      const r = new Resumidor(HOY)
      // De a pedazos de 7 bytes: una tilde o una letra de UTF-16 puede quedar partida.
      const flujo = new ReadableStream<Uint8Array>({
        start(c) {
          for (let k = 0; k < bytes.length; k += 7) c.enqueue(bytes.slice(k, k + 7))
          c.close()
        },
      })
      await leerTexto(flujo, r)
      const res = r.terminar()
      assert.equal(res.venta, 10)
      assert.deepEqual(res.dimensiones.filter(d => d.dimension === 'categoria').map(d => d.valor), ['Almacén'])
      assert.deepEqual(res.dimensiones.filter(d => d.dimension === 'canal').map(d => d.valor), ['Tienda Inglesa'])
    }
  })

  await pruebaAsync('qué archivo es sale de sus primeros bytes, no solo del nombre', async () => {
    const zip = new Blob([new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0, 0, 0, 0])])
    assert.equal(await tipoDeArchivo(zip, 'compras.xlsx'), 'excel')
    assert.equal(await tipoDeArchivo(zip, 'compras.zip'), 'zip')
    assert.equal(await tipoDeArchivo(zip, 'compras.csv'), 'zip') // un zip con otro nombre
    assert.equal(await tipoDeArchivo(new Blob([CABECERA]), 'compras.txt'), 'texto')
    assert.equal(await tipoDeArchivo(new Blob([CABECERA]), 'compras'), 'texto')
    assert.equal(await tipoDeArchivo(new Blob([CABECERA]), 'compras.xls'), 'texto') // un «Excel» que es texto
    // Un «Excel» que es una página o el XML de Excel 2003 (tabla.ts).
    assert.equal(await tipoDeArchivo(new Blob(['\uFEFF\r\n<html><body><table><tr><td>id_cliente</td></tr></table>']), 'compras.xls'), 'tabla')
    assert.equal(await tipoDeArchivo(new Blob(['<?xml version="1.0"?>\n<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet">']), 'compras.xls'), 'tabla')
    assert.equal(await tipoDeArchivo(new Blob([enUtf16('<table><tr><td>id_cliente</td></tr></table>').buffer as ArrayBuffer]), 'compras.xls'), 'tabla')
    const viejo = new Blob([new Uint8Array([0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1])])
    await assert.rejects(tipoDeArchivo(viejo, 'compras.xls'), (e: unknown) => e instanceof ArchivoInvalido && /Excel viejo/.test((e as Error).message))
    await assert.rejects(tipoDeArchivo(new Blob(['%PDF-1.7']), 'compras.pdf'), ArchivoInvalido)
    await assert.rejects(tipoDeArchivo(zip, 'compras.ods'), (e: unknown) => /LibreOffice/.test((e as Error).message))
    // Un .xlsb con su nombre dice qué hacer (antes recibía el mensaje del zip).
    await assert.rejects(tipoDeArchivo(zip, 'compras.xlsb'), (e: unknown) => e instanceof ArchivoInvalido && (e as Error).message === ES_XLSB)
  })

  await pruebaAsync('un CSV en Windows-1252 con las tildes recién después del primer mega no queda con «�»', async () => {
    // Revisión del 15/12/2026: la codificación salía del primer mega y «Almacén» quedaba «Almac�n».
    let texto = 'id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_IVA;margen_neto_sin_IVA\n'
    for (let k = 0; k < 30_000; k++) texto += `1;${k};2026-11-01;Carrasco;Smart;Basico;1;10;1\n`
    const bytes = enWindows1252(`${texto}2;x;2026-11-01;Carrasco;Smart;Almacén;1;10;1\n`)
    assert.ok(bytes.length > 1 << 20)
    const flujo = () => new ReadableStream<Uint8Array>({ start(c) { for (let k = 0; k < bytes.length; k += 65536) c.enqueue(bytes.slice(k, k + 65536)); c.close() } })
    await assert.rejects(leerTexto(flujo(), new Resumidor(HOY)),
      (e: unknown) => e instanceof HayQueReleer && e.ajustes.codificacion?.[''] === 'windows-1252')
    const r = new Resumidor(HOY)
    await leerTexto(flujo(), r, () => {}, '', 'windows-1252')
    const res = r.terminar()
    assert.deepEqual(res.dimensiones.filter(d => d.dimension === 'categoria').map(d => d.valor), ['Basico', 'Almacén'])
  })

  console.log(`números, fechas y texto de Clientes VIP, vengan como vengan: ${pasaron} pruebas en verde`)
})().catch(e => { console.error(e); process.exit(1) })
