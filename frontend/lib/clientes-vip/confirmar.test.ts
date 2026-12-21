// Pruebas de lo que dice la pantalla antes de «Cargar» (Ivan, 15/12/2026: «es necesario que confirmes
// si se leyó todo, antes de darle a cargar»): npm run test:clientes-vip. Con datos inventados.
import assert from 'node:assert/strict'
import {
  avisoDeColumnasCorridas, confirmarLectura, deDondeLaVenta, enPalabras, fechasLeidas, laVentaDeCadaDia, leidoComo, todoBien,
} from './confirmar'
import { Resumidor, type FilaDia, type ParteLeida } from './resumen'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const parte = (p: Partial<ParteLeida>): ParteLeida => ({
  nombre: '', lineas: 0, compras: 0, descartadas: 0, motivos: {}, cabeceras: 0, arriba: 0, vacias: 0, sinLeer: null, cortada: false, ...p,
})

prueba('un CSV: «Se leyó todo el archivo» con todas sus líneas contadas', () => {
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  r.agregarTexto('Compras VIP\n\nid_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_iva;margen_neto_sin_iva\n'
    + '1;1;2026-11-01;A;Smart;X;1;100;10\n2;2;mañana;A;Smart;X;1;50;5\nTotal;;;;;;2;150;15\n')
  const res = r.terminar()
  res.origen = 'texto'
  assert.deepEqual(confirmarLectura(res), {
    completo: true, partes: [], total: null,
    titulo: 'Se leyó todo el archivo: 6 líneas — 1 con los nombres de las columnas, 1 arriba de los nombres (títulos o filtros), 1 de compras, 1 que no entra (abajo dice por qué), 1 de totales y 1 vacía.',
  })
})

prueba('los CSV de un zip, uno por uno, y el que no se leyó dice por qué', () => {
  const c = confirmarLectura({
    origen: 'zip', libro: null, partes: [
      parte({ nombre: 'enero.csv', lineas: 1001, cabeceras: 1, compras: 1000 }),
      parte({ nombre: 'leeme.txt', lineas: 3, sinLeer: 'sinCabecera' }),
    ],
  })
  assert.equal(c.completo, false)
  assert.equal(c.titulo, 'Se leyó 1 de los 2 archivos del zip.')
  assert.deepEqual(c.partes.map(p => p.texto), [
    '1.001 líneas — 1 con los nombres de las columnas y 1.000 de compras',
    'no se leyó: no tiene los nombres de las columnas de las compras (3 filas)',
  ])
  assert.equal(c.total, 'Total: 1.001 líneas leídas, 1.000 de compras.')
})

prueba('las hojas del libro: todas, las ocultas, un resumen, una que no aparece y una larga sin nombres', () => {
  const c = confirmarLectura({
    origen: 'excel',
    libro: [{ nombre: 'Datos', oculta: false }, { nombre: 'Viejo', oculta: true }, { nombre: 'Resumen', oculta: false },
      { nombre: 'Notas', oculta: false }, { nombre: 'Perdida', oculta: false }],
    partes: [
      parte({ nombre: 'Datos', lineas: 4, cabeceras: 1, compras: 3 }),
      parte({ nombre: 'Viejo', lineas: 2, compras: 2 }),
      parte({ nombre: 'Resumen', lineas: 3, sinLeer: 'sinCompras' }),
      parte({ nombre: 'Notas', lineas: 200, sinLeer: 'sinCabecera', cortada: true }),
    ],
  })
  assert.equal(c.titulo, 'Se leyeron 2 de las 5 hojas del libro.')
  assert.deepEqual(c.partes.map(p => [p.nombre, p.leida, p.texto]), [
    ['Datos', true, '4 filas — 1 con los nombres de las columnas y 3 de compras'],
    ['Viejo (oculta)', true, '2 filas — 2 de compras'],
    ['Resumen', false, 'no se leyó: ninguna de sus 3 filas tiene un número de cliente (¿es un resumen?)'],
    ['Notas', false, 'no se leyó: en sus primeras 200 filas no aparecen los nombres de las columnas de las compras'],
    ['Perdida', false, 'no se leyó (no apareció al leer el archivo)'],
  ])
  assert.equal(confirmarLectura({ origen: 'excel', libro: [{ nombre: 'Hoja1', oculta: false }], partes: [parte({ nombre: 'Hoja1', lineas: 2, cabeceras: 1, compras: 1 })] }).titulo,
    'Se leyó la única hoja del libro.')
})

prueba('los números en palabras, para que «1.235» no vuelva a ser ambiguo', () => {
  assert.equal(enPalabras(1235), 'mil doscientos treinta y cinco')
  assert.equal(enPalabras(15000), 'quince mil')
  assert.equal(enPalabras(21000), 'veintiún mil')
  assert.equal(enPalabras(101), 'ciento uno')
  assert.equal(enPalabras(100), 'cien')
  assert.equal(enPalabras(999999), 'novecientos noventa y nueve mil novecientos noventa y nueve')
  assert.equal(enPalabras(1_234_567), 'un millón doscientos treinta y cuatro mil quinientos sesenta y siete')
  assert.equal(enPalabras(1, '235'), 'uno coma doscientos treinta y cinco')
  assert.equal(enPalabras(1, '005'), 'uno coma cero cero cinco')
  assert.equal(enPalabras(15, '000'), 'quince')
  assert.equal(enPalabras(1, '500'), 'uno coma cinco')
})

prueba('cómo se leyó un número ambiguo y el botón para leerlo de la otra forma', () => {
  const miles = leidoComo({ campo: 'unidades', ejemplo: '1.235', decimal: false, cuantos: 1, por: 'costumbre' })
  assert.equal(miles.texto, 'En las unidades, leí «1.235» como mil doscientos treinta y cinco (así se escriben los miles acá y en inglés).')
  assert.equal(miles.cambiar, 'Es uno coma doscientos treinta y cinco')
  assert.equal(miles.decimal, '.') // para leerlo con decimales, el punto pasa a ser el decimal
  const coma = leidoComo({ campo: 'unidades', ejemplo: '15,000', decimal: true, cuantos: 3, por: 'archivo' })
  assert.equal(coma.texto, 'En las unidades, leí «15,000» como quince (como los demás números del archivo, y así los 3 números como ese).')
  assert.equal(coma.cambiar, 'Es quince mil')
  assert.equal(coma.decimal, '.') // para leerlo de miles, la coma deja de ser el decimal
})

prueba('las fechas al derecho o al revés: cómo se leyeron, qué meses quedan con cuántas filas y cómo cambiarlo', () => {
  const f = fechasLeidas({ orden: 'dia', por: 'costumbre', ejemplo: '03/11/2026' }, { '2026-11': 4, '2026-10': 2 })
  assert.equal(f.texto, 'Leí las fechas con el día primero (como se escriben acá): «03/11/2026» es el 3 de noviembre de 2026. Ninguna fecha del archivo lo aclara.')
  assert.equal(f.meses, 'Así se cargan noviembre 2026 (4 filas) y octubre 2026 (2 filas): si ya estaban, se reemplazan.')
  assert.equal(f.cambiar, 'No: el mes va primero («03/11/2026» es el 11 de marzo de 2026)')
  assert.equal(f.orden, 'mes')
  // Con el mes primero porque una fecha del archivo lo dice: no hay nada que elegir, pero se dice.
  const mes = fechasLeidas({ orden: 'mes', por: 'archivo', ejemplo: '11/03/2026', aclara: '11/15/2026' }, { '2026-11': 3 })
  assert.equal(mes.texto, 'Leí las fechas con el mes primero, porque «11/15/2026» solo puede ser así (al revés de como se escriben acá): «11/03/2026» es el 3 de noviembre de 2026.')
  assert.equal(mes.meses, 'Así se cargan noviembre 2026 (3 filas): si ya estaban, se reemplazan.')
  assert.equal(mes.cambiar, null)
})

prueba('de qué columna sale la venta y si es con o sin IVA', () => {
  assert.equal(deDondeLaVenta({ columna: 'Neto', iva: 'sin' }), 'La venta sale de la columna «Neto», sin IVA.')
  assert.match(deDondeLaVenta({ columna: 'Total', iva: 'con' })!, /«Total», que incluye IVA/)
  assert.match(deDondeLaVenta({ columna: 'Importe', iva: 'noDice' })!, /no dice si es con o sin IVA/)
  assert.equal(deDondeLaVenta(null), null)
})

prueba('muchas filas con más columnas que los nombres: un aviso bien visible; pocas, no', () => {
  const con = (n: number, filas: number) => avisoDeColumnasCorridas({ filasArchivo: filas, partes: [parte({ motivos: { columnasDeMas: n } })] })
  assert.equal(con(0, 100), null)
  assert.equal(con(2, 1000), null)
  assert.match(con(30, 1000)!, /^30 filas tienen más columnas que los nombres de arriba y no se van a cargar: casi siempre es una coma sin comillas/)
  assert.ok(con(6, 100)) // más de una de cada veinte
})

prueba('el recuadro va en verde solo si, además de leerse todo, no hay muchas filas que no entran', () => {
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  r.agregarTexto('id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_iva;margen_neto_sin_iva\n'
    + '1;1;2026-11-01;A;Smart;X;1;100;10\n2;2;2026-11-02;A;Smart;X;1;50;5\n')
  const res = r.terminar()
  res.origen = 'texto'
  assert.equal(todoBien(res), true)
  assert.ok(res.partes.length > 0)
  const conCorridas = { ...res, partes: res.partes.map(p => ({ ...p, motivos: { ...p.motivos, columnasDeMas: 30 } })) }
  assert.equal(confirmarLectura(conCorridas).completo, true) // el archivo se leyó entero…
  assert.equal(todoBien(conCorridas), false) // …pero no va en verde: abajo está el aviso rojo
})

prueba('antes de cargar dice si el archivo trae la venta de cada día (para medir los eventos del Calendario)', () => {
  assert.equal(laVentaDeCadaDia({ dias: [], sinDia: 40 }),
    'Las fechas no traen el día de cada compra (solo el mes): se carga el mes, pero el informe no va a poder medir los eventos del Calendario día por día.')
  const dia: FilaDia = ['2026-11-03', 100, 10, 1, 1]
  assert.equal(laVentaDeCadaDia({ dias: [dia], sinDia: 0 }), 'Trae la venta de cada día (1 día): con eso el informe mide los eventos del Calendario.')
  assert.match(laVentaDeCadaDia({ dias: [dia, dia], sinDia: 3 }), /\(2 días\).*3 filas no traen el día en la fecha: cuentan para el mes, no para los días\.$/)
})

console.log(`lo que se confirma antes de cargar: ${pasaron} pruebas en verde`)
