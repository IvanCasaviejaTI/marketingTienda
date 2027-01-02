/**
 * Pruebas de lib/precios/deLaBase.ts: Buscar precios con la base viva (Ivan, 31/12/2026).
 *
 *     npm run test:precios-base
 */
import { aplicarAlDia, contarOrigen, diasDesde, disponibilidad, frescuraDelPrecio, sinCambiosDesde, sinLoQueVuelve, type ConLaBase } from './deLaBase'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

// 31/12/2026 a las 11:00 de Montevideo (14:00 UTC).
const AHORA = new Date('2026-12-31T14:00:00Z')

console.log('Cuán fresco es el precio')
igual('visto hace 5 minutos: de ahora', frescuraDelPrecio('2026-12-31T13:55:00Z', AHORA), { tipo: 'ahora' })
igual('visto a las 8 de hoy: de hoy', frescuraDelPrecio('2026-12-31T11:00:00Z', AHORA), { tipo: 'hoy' })
igual('visto ayer', frescuraDelPrecio('2026-12-30T20:00:00Z', AHORA), { tipo: 'ayer' })
igual('el lunes: hace 3 días', frescuraDelPrecio('2026-12-28T12:00:00Z', AHORA), { tipo: 'dias', dias: 3 })
// 31/12 a la 1:00 UTC todavía es el 30 en Montevideo: el día es el de acá, nunca el UTC.
igual('a la 1 UTC del 31 es ayer en Montevideo', frescuraDelPrecio('2026-12-31T01:00:00Z', AHORA), { tipo: 'ayer' })
igual('sin fecha', frescuraDelPrecio(null, AHORA), { tipo: 'sin_dato' })
igual('fecha rota', frescuraDelPrecio('no es fecha', AHORA), { tipo: 'sin_dato' })
igual('días desde un día solo', diasDesde('2026-12-20', AHORA), 11)
igual('del futuro no cuenta', diasDesde('2027-01-05', AHORA), null)

console.log('Precio sin cambios desde')
igual('desde el 20/12', sinCambiosDesde('2026-12-20', AHORA), '20/12')
igual('cambió hoy: no se dice', sinCambiosDesde('2026-12-31', AHORA), null)
igual('sin dato: no se dice', sinCambiosDesde(null, AHORA), null)

console.log('Disponible')
igual('si', disponibilidad('si'), 'si')
igual('no', disponibilidad('no'), 'no')
igual('sin dato: nada', disponibilidad('sin dato'), null)
igual('nada: nada', disponibilidad(undefined), null)

console.log('La puesta al día directa')
type Fila = ConLaBase & { nombre: string; precio: number }
const conocidos: Fila[] = [
  { id_base: 'DIMM:u:1', nombre: 'Aceite DIMM', precio: 120, origen: 'base', precio_visto: '2026-12-28T12:00:00Z' },
  { id_base: 'ElDorado:7', nombre: 'Aceite El Dorado', precio: 110, origen: 'base' },
  { id_base: 'Ta-Ta:1', nombre: 'Aceite Ta-Ta', precio: 100, origen: 'base' },
]
const alDia = aplicarAlDia(conocidos, [{ id_base: 'DIMM:u:1', nombre: 'Aceite DIMM', precio: 118, origen: 'base', precio_visto: '2026-12-31T13:59:00Z' }], ['ElDorado:7'])
igual('el precio de ahora y sin el link muerto', alDia.map((f) => [f.id_base, f.precio]), [['DIMM:u:1', 118], ['Ta-Ta:1', 100]])
igual('no cambia la lista de antes', conocidos.length, 3)
igual('cuenta de la base y nuevos', contarOrigen([...conocidos, { origen: 'nuevo' }, {}]), { base: 3, nuevo: 1 })

console.log('Lo que completa Valentina en el chat')
const enPantalla: Fila[] = [
  { id_base: 'Tienda Mosca:8', nombre: 'Aceite Mosca', precio: 95, origen: 'base', precio_visto: '2026-12-28T12:00:00Z' },
  { id_base: 'Ta-Ta:1', nombre: 'Aceite Ta-Ta', precio: 100, origen: 'base' },
  { nombre: 'Sin id', precio: 50 },
]
const completado: Fila[] = [{ id_base: 'Tienda Mosca:8', nombre: 'Aceite Mosca', precio: 97, origen: 'base' }]
igual('lo guardado de Mosca se saca: vuelve con el precio de ahora', sinLoQueVuelve(enPantalla, completado).map((f) => f.nombre), ['Aceite Ta-Ta', 'Sin id'])
igual('sin id_base (base apagada) no se saca nada', sinLoQueVuelve(enPantalla, [{ nombre: 'Aceite Mosca', precio: 97 }]).length, 3)
igual('no cambia la lista de antes', enPantalla.length, 3)

if (fallos > 0) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\ndeLaBase: todo bien')
