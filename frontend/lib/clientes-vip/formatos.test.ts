// Pruebas de cómo se leen los números, las fechas y el texto de un archivo de Clientes VIP venga
// como venga (Ivan, 15/12/2026: «lo ideal es que pueda venir alguien con el formato que quiera»):
// npm run test:clientes-vip. Con datos inventados.
import assert from 'node:assert/strict'
import { detectarSeparador, leerFecha, mesDe, numero, pareceDeDatos, partirLinea } from './formatos'
import { ArchivoInvalido, Resumidor } from './resumen'
import { codificacionDe, leerTexto, tipoDeArchivo } from './texto'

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
  // Con un solo separador es el decimal, como se escribe acá (y como hasta hoy).
  assert.equal(numero('1,234'), 1.234)
  assert.equal(numero('1.234'), 1.234)
  for (const nada of ['', 'x', '-', 'n/a', undefined]) assert.equal(numero(nada), 0)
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
  })

  console.log(`números, fechas y texto de Clientes VIP, vengan como vengan: ${pasaron} pruebas en verde`)
})().catch(e => { console.error(e); process.exit(1) })
