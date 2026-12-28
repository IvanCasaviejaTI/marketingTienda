// Pruebas de la marca de la persona en las placas de RRSS (lib/rrss/marca.ts) y de lo que cambia en la
// pantalla al cerrar el lote (lib/rrss/cierre.ts).
// npm run test:rrss
import { conElCierre } from './cierre'
import {
  conMarca, dijoRamiro, hayCambio, limpiar, loQueLeyoRamiro, marcadas, MAX_QUE_ESTABA_MAL, puedeMarcarAhora, queLeDeja,
  seMarca, tieneReglaDelLote, type Marca,
} from './marca'

let fallas = 0
function igual(nombre: string, obtenido: unknown, esperado: unknown) {
  const a = JSON.stringify(obtenido)
  const b = JSON.stringify(esperado)
  if (a === b) console.log(`  ok    ${nombre}`)
  else { fallas++; console.log(`  FALLA ${nombre} — obtenido ${a}, esperado ${b}`) }
}

const bien: Marca = { correcta: true, que_estaba_mal: '', cuando: '2026-12-22T13:00:00Z' }
const mal: Marca = { correcta: false, que_estaba_mal: '', cuando: '2026-12-22T13:00:00Z' }
const malConTexto: Marca = { ...mal, que_estaba_mal: 'El precio tachado no va' }

console.log('Lo que dijo Ramiro')
igual('sin diferencias es «bien»', dijoRamiro('ok'), 'bien')
igual('con diferencias es «mal»', dijoRamiro('diferencias'), 'mal')
igual('sin pareja es «mal»', dijoRamiro('sin_match'), 'mal')
igual('para revisar era una duda', dijoRamiro('avisos'), 'dudas')
igual('una que no se pudo leer no se marca', seMarca('error'), false)
igual('las demás sí', (['ok', 'avisos', 'diferencias', 'sin_match'] as const).map(seMarca), [true, true, true, true])

console.log('Qué le deja a Ramiro (lo mismo que marcas.ensena del servidor)')
igual('sin marcar, nada', queLeDeja('ok', null), 'nada')
igual('«Está bien» donde él dijo bien: coincide', queLeDeja('ok', bien), 'coincide')
igual('«Está mal» donde él dijo bien: aprende', queLeDeja('ok', mal), 'aprende')
igual('«Está bien» donde vio diferencias: aprende', queLeDeja('diferencias', bien), 'aprende')
igual('«Está mal» donde vio diferencias, sin decir qué: coincide', queLeDeja('diferencias', mal), 'coincide')
igual('…diciendo qué estaba mal: aprende', queLeDeja('diferencias', malConTexto), 'aprende')
igual('…con solo espacios no cuenta', queLeDeja('diferencias', { ...mal, que_estaba_mal: '   ' }), 'coincide')
igual('con avisos siempre aprende', [queLeDeja('avisos', bien), queLeDeja('avisos', mal)], ['aprende', 'aprende'])
igual('sin pareja y «Está bien»: aprende', queLeDeja('sin_match', bien), 'aprende')

console.log('Lo que leyó Ramiro, sin la regla del lote (lo mismo que marcas.lo_que_leyo del servidor)')
const leida = { grupo: 'producto', severidad: null }
const distinta = { grupo: 'producto', severidad: 'error' as const }
const duda = { grupo: 'producto', severidad: 'aviso' as const }
const faltan = { grupo: 'lote', severidad: 'error' as const }
const sobran = { grupo: 'lote', severidad: 'aviso' as const }
igual('leída bien, pero al producto le faltan adaptaciones: él dijo bien',
  loQueLeyoRamiro({ estado: 'diferencias', filas: [leida, faltan] }), 'ok')
igual('…o le sobran', loQueLeyoRamiro({ estado: 'avisos', filas: [leida, sobran] }), 'ok')
igual('lo que sí marcó cuenta', loQueLeyoRamiro({ estado: 'diferencias', filas: [distinta, faltan] }), 'diferencias')
igual('su duda también', loQueLeyoRamiro({ estado: 'diferencias', filas: [duda, faltan] }), 'avisos')
igual('sin pareja y error no dependen del lote',
  [loQueLeyoRamiro({ estado: 'sin_match', filas: [] }), loQueLeyoRamiro({ estado: 'error' })], ['sin_match', 'error'])
igual('«Está bien» en la de las adaptaciones coincide con él (antes decía que aprendía algo falso del lote)',
  queLeDeja(loQueLeyoRamiro({ estado: 'diferencias', filas: [leida, faltan] }), bien), 'coincide')
igual('se avisa que lo de las adaptaciones es del lote', [tieneReglaDelLote({ filas: [leida, faltan] }),
  tieneReglaDelLote({ filas: [leida] }), tieneReglaDelLote({})], [true, false, false])

console.log('Cuándo se puede marcar (con el lote terminado)')
const suya = { puede_marcar: true, estado: 'completada' }
igual('terminada y suya, recién abierta o recién cerrada', [puedeMarcarAhora(suya, null), puedeMarcarAhora(suya, 'listo')],
  [true, true])
igual('mientras valida o cierra, no', [puedeMarcarAhora(suya, 'validando'), puedeMarcarAhora(suya, 'cerrando')],
  [false, false])
igual('en pausa, no: falta cerrar y el estado puede cambiar', puedeMarcarAhora(suya, 'pausada'), false)
igual('abierta de «Las de hoy» sin cerrar, no', puedeMarcarAhora({ puede_marcar: true, estado: 'en_proceso' }, null), false)
igual('si no es suya, no', [puedeMarcarAhora({ puede_marcar: false, estado: 'completada' }, null),
  puedeMarcarAhora({ estado: 'completada' }, null)], [false, false])

console.log('Al cerrar el lote, la pantalla muestra cómo quedó cada placa')
const enVivo = {
  id: 9,
  estado: 'en_proceso',
  resumen: null as { total: number } | null,
  imagenes: [
    { id: 1, estado: 'ok', filas: [{ campo: 'precio', grupo: 'producto' }] },
    { id: 2, estado: 'diferencias', filas: [{ campo: 'precio', grupo: 'producto' }, { campo: 'adaptaciones', grupo: 'lote' }] },
    { id: 3, estado: 'error', filas: [] as { campo: string; grupo: string }[] },
  ],
}
const cerrada = conElCierre(enVivo, {
  resumen: { total: 3 },
  placas: [
    { id: 1, estado: 'diferencias', filas_del_lote: [{ campo: 'adaptaciones', grupo: 'lote' }] },
    { id: 2, estado: 'ok', filas_del_lote: [] },
  ],
})
igual('la que se veía «Bien» pasa a «Con diferencias», con la fila del lote',
  cerrada.imagenes[0], { id: 1, estado: 'diferencias', filas: [{ campo: 'precio', grupo: 'producto' }, { campo: 'adaptaciones', grupo: 'lote' }] })
igual('la del cierre anterior pierde el aviso que ya no le toca', cerrada.imagenes[1],
  { id: 2, estado: 'ok', filas: [{ campo: 'precio', grupo: 'producto' }] })
igual('la que no nombra el servidor no se toca', cerrada.imagenes[2] === enVivo.imagenes[2], true)
igual('queda terminada y con el resumen', [cerrada.estado, cerrada.resumen], ['completada', { total: 3 }])
const viejo = conElCierre(enVivo, { resumen: { total: 3 } })
igual('un servidor anterior (sin placas) deja las placas como estaban', viejo.imagenes, enVivo.imagenes)

// El logo que Ramiro no vio en una placa, cuando el resto de la campaña lo tiene (28/12/2026): al cerrar, la
// fila pasa a revisar y la placa deja de ser «Hay que corregirla». Se reemplaza en su lugar, sin duplicarla.
type FilaDePrueba = { campo: string; grupo: string; severidad?: string | null; nota?: string }
const sinLogo = {
  id: 10,
  estado: 'en_proceso',
  resumen: null as { total: number } | null,
  imagenes: [
    { id: 4, estado: 'diferencias', filas: [
      { campo: 'precio', grupo: 'producto', severidad: null },
      { campo: 'logo_campana', grupo: 'placa', severidad: 'error' },
      { campo: 'isotipo', grupo: 'placa', severidad: null },
    ] as FilaDePrueba[] },
  ],
}
const logoRevisado = { campo: 'logo_campana', grupo: 'placa', severidad: 'aviso', nota: 'está en 2 de 3 placas' }
const conLogo = conElCierre(sinLogo, {
  resumen: { total: 1 },
  placas: [{ id: 4, estado: 'avisos', filas_del_lote: [], filas_revisadas: [
    logoRevisado, { campo: 'isotipo', grupo: 'placa', severidad: null }] }],
})
igual('el logo que la campaña tiene pasa a revisar, en su lugar y una sola vez', conLogo.imagenes[0], {
  id: 4, estado: 'avisos', filas: [
    { campo: 'precio', grupo: 'producto', severidad: null }, logoRevisado,
    { campo: 'isotipo', grupo: 'placa', severidad: null },
  ],
})
const sinRevisadas = conElCierre(sinLogo, { resumen: { total: 1 }, placas: [{ id: 4, estado: 'diferencias', filas_del_lote: [] }] })
igual('sin filas revisadas (un servidor anterior) las filas de la placa quedan como estaban',
  sinRevisadas.imagenes[0].filas, sinLogo.imagenes[0].filas)

console.log('Cuándo se guarda')
igual('la primera marca, siempre', hayCambio(null, true, ''), true)
igual('la misma marca, no', hayCambio(bien, true, ''), false)
igual('con «Está bien» el texto no cuenta', hayCambio(bien, true, 'algo'), false)
igual('cambiar de marca, sí', hayCambio(bien, false, ''), true)
igual('otro qué estaba mal, sí', hayCambio(malConTexto, false, 'La fecha'), true)
igual('el mismo con otros espacios, no', hayCambio(malConTexto, false, '  El precio  tachado no va '), false)

console.log('El texto')
igual('sin espacios de más', limpiar('  la   fecha \n vencida '), 'la fecha vencida')
igual('hasta 300 letras', limpiar('x'.repeat(900)).length, MAX_QUE_ESTABA_MAL)

console.log('El estado de la pantalla')
const v = {
  id: 3,
  imagenes: [
    { id: 1, estado: 'ok' as const, marca: null as Marca | null },
    { id: 2, estado: 'diferencias' as const },
    { id: 3, estado: 'error' as const, marca: null as Marca | null },
    { id: -4, estado: 'ok' as const },   // falló en el navegador: no está en el servidor
  ],
}
const nueva = conMarca(v, 2, malConTexto)
igual('la marca va en su placa', nueva.imagenes[1], { id: 2, estado: 'diferencias', marca: malConTexto })
igual('las demás quedan igual', nueva.imagenes[0] === v.imagenes[0] && nueva.imagenes[2] === v.imagenes[2], true)
igual('no toca la de antes', 'marca' in v.imagenes[1], false)
igual('cuántas marcó, de las que se pueden', marcadas(nueva.imagenes), { hechas: 1, total: 2 })

if (fallas) {
  console.log(`\n${fallas} falla(s)`)
  process.exit(1)
}
console.log('\nTodo bien')
