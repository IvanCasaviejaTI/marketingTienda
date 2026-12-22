// Pruebas de la marca de la persona en las placas de RRSS (lib/rrss/marca.ts).
// npm run test:rrss
import { conMarca, dijoRamiro, hayCambio, limpiar, marcadas, MAX_QUE_ESTABA_MAL, queLeDeja, seMarca, type Marca } from './marca'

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
