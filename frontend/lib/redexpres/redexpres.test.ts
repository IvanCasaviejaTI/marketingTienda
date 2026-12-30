/**
 * El guardado de la planilla de Redexpres (lib/redexpres/ediciones.ts) y en
 * qué situación está el pedido del mes (lib/redexpres/estado.ts).
 *
 * Y que las cantidades sean enteros desde 0 (lib/redexpres/cantidades.ts),
 * y cuántas letras entran en las casillas de texto.
 *
 * Y el buscador de locales de la Planilla (lib/redexpres/buscar.ts).
 *
 * Y qué ve el local debajo de la casilla al guardar (lib/redexpres/guardado.ts).
 *
 * Y que los guardados de un mismo pedido salgan en fila (lib/redexpres/cola.ts).
 *
 *     npm run test:redexpres
 */
import { conEdicion, sinLoGuardado, type Ediciones } from './ediciones'
import { cuandoEsElMes, esMesPasado, estadoDelPedido, mesExiste, mesParaAbrir } from './estado'
import { contadorDeLargo, largoMaximo, limpiarCantidad, teclaEnCantidad } from './cantidades'
import { filtrarLocales, normalizarParaBuscar } from './buscar'
import { estadoDelGuardado } from './guardado'
import { claveDeGuardado, crearCola } from './cola'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

console.log('Escribir')
let e: Ediciones = {}
e = conEdicion(e, 'Pocitos', 'cenefas', '1')
e = conEdicion(e, 'Pocitos', 'cenefas', '12')
igual('"12" queda "12", no "1"', e, { Pocitos: { cenefas: '12' } })
const antes: Ediciones = { Centro: { afiches: '3' } }
const despues = conEdicion(antes, 'Centro', 'cenefas', '5')
igual('no cambia la original', antes, { Centro: { afiches: '3' } })
igual('suma la celda a la fila', despues, { Centro: { afiches: '3', cenefas: '5' } })
igual('un local con nombre raro no rompe nada', conEdicion({}, '__proto__', 'x', '1')['__proto__'], { x: '1' })

console.log('Después de guardar')
igual('lo que se mandó sale, y la fila vacía también', sinLoGuardado({ Pocitos: { cenefas: '12' } }, 'Pocitos', { cenefas: '12' }), {})
igual('lo que cambió mientras se guardaba queda pendiente',
  sinLoGuardado({ Pocitos: { cenefas: '123' } }, 'Pocitos', { cenefas: '12' }), { Pocitos: { cenefas: '123' } })
igual('una celda nueva escrita mientras se guardaba queda',
  sinLoGuardado({ Pocitos: { cenefas: '12', afiches: '4' } }, 'Pocitos', { cenefas: '12' }), { Pocitos: { afiches: '4' } })
igual('las otras filas no se tocan',
  sinLoGuardado({ Pocitos: { cenefas: '12' }, Centro: { afiches: '3' } }, 'Pocitos', { cenefas: '12' }), { Centro: { afiches: '3' } })
const igualito: Ediciones = { Centro: { afiches: '3' } }
igual('un local sin pendientes devuelve lo mismo', sinLoGuardado(igualito, 'Pocitos', { a: '1' }) === igualito, true)

console.log('Cantidades: enteros desde 0')
igual('"-5" da "5" y avisa el signo', limpiarCantidad('-5'), { valor: '5', aviso: 'signo' })
igual('"+3" da "3" y avisa el signo', limpiarCantidad('+3'), { valor: '3', aviso: 'signo' })
igual('"2.5" da "2" y avisa el decimal', limpiarCantidad('2.5'), { valor: '2', aviso: 'decimal' })
igual('"2,5" da "2" y avisa el decimal', limpiarCantidad('2,5'), { valor: '2', aviso: 'decimal' })
igual('"99" con tope 20 da "20" y avisa el tope', limpiarCantidad('99', 20), { valor: '20', aviso: 'maximo' })
igual('"20" con tope 20 queda igual', limpiarCantidad('20', 20), { valor: '20', aviso: null })
igual('"" queda "" sin aviso', limpiarCantidad(''), { valor: '', aviso: null })
igual('"-" solo queda "" y avisa el signo', limpiarCantidad('-'), { valor: '', aviso: 'signo' })
igual('"1e3" saca la "e"', limpiarCantidad('1e3'), { valor: '13', aviso: 'signo' })
igual('"-99.7" con tope 20 da "20" y avisa primero el signo', limpiarCantidad('-99.7', 20), { valor: '20', aviso: 'signo' })
igual('"12" sin tope queda igual', limpiarCantidad('12'), { valor: '12', aviso: null })

console.log('Cantidades tecleadas')
function teclear(teclas: string[]): string {
  let valor = '', cortado = false
  for (const k of teclas) {
    const r = teclaEnCantidad(cortado, k)
    cortado = r.cortado
    if (r.bloquear) continue
    if (k === 'Backspace') valor = valor.slice(0, -1)
    else if (k.length === 1) valor += k
  }
  return valor
}
igual('"2.5" tecleado da "2", no "25"', teclear(['2', '.', '5']), '2')
igual('"2,75" tecleado da "2"', teclear(['2', ',', '7', '5']), '2')
igual('"-5" tecleado da "5"', teclear(['-', '5']), '5')
igual('después del "." borrar deja escribir de nuevo', teclear(['2', '.', '5', 'Backspace', '3']), '3')
igual('el "." avisa', teclaEnCantidad(false, '.').avisar, true)
igual('Tab y flechas no se bloquean después del "."', teclaEnCantidad(true, 'Tab').bloquear, false)
igual('"3.", Ctrl+A y 8: el 8 vale', teclaEnCantidad(teclaEnCantidad(teclaEnCantidad(true, 'Control').cortado, 'a').cortado, '8').bloquear, false)
igual('"4.", flecha izquierda y 1: el 1 vale', teclaEnCantidad(teclaEnCantidad(true, 'ArrowLeft').cortado, '1').bloquear, false)
igual('"5.", Inicio y 1: el 1 vale', teclaEnCantidad(teclaEnCantidad(true, 'Home').cortado, '1').bloquear, false)
igual('después del "." un "-" sigue bloqueado y la racha sigue', teclaEnCantidad(true, '-'), { bloquear: true, avisar: true, cortado: true })

console.log('Estado del pedido')
const dic26 = { year: 2026, month: 12 }
const dic27 = { year: 2027, month: 12 }
igual('sin meses abiertos: sinMeses', estadoDelPedido([], null), 'sinMeses')
igual('sin meses aunque haya uno elegido: sinMeses', estadoDelPedido([], dic26), 'sinMeses')
igual('el mismo mes de otro año: mesNoAbierto', estadoDelPedido([dic26], dic27), 'mesNoAbierto')
igual('ninguno elegido con meses: mesNoAbierto', estadoDelPedido([dic26], null), 'mesNoAbierto')
igual('fila confirmada: confirmado', estadoDelPedido([dic26], dic26, { confirmado: true }), 'confirmado')
igual('fila sin confirmar: abierto', estadoDelPedido([dic26], dic26, { confirmado: false }), 'abierto')
igual('todavía sin fila: abierto', estadoDelPedido([dic26], dic26, undefined), 'abierto')
igual('mesExiste distingue el año', [mesExiste([dic26], dic26), mesExiste([dic26], dic27)], [true, false])

console.log('El mes que abre el link de un aviso')
const nov26 = { year: 2026, month: 11 }
igual('?mes=2026-11 abre noviembre', mesParaAbrir([nov26, dic26], '2026-11'), nov26)
igual('sin ?mes, el último abierto', mesParaAbrir([nov26, dic26], null), dic26)
igual('un mes que no está abierto: el último', mesParaAbrir([nov26, dic26], '2027-01'), dic26)
igual('algo que no es un mes: el último', mesParaAbrir([nov26, dic26], 'diciembre'), dic26)
igual('sin meses: ninguno', mesParaAbrir([], '2026-12'), null)
igual('noviembre ya pasó en diciembre', esMesPasado(nov26, dic26), true)
igual('el mes en curso no pasó', esMesPasado(dic26, dic26), false)
igual('enero del año que viene no pasó', esMesPasado({ year: 2027, month: 1 }, dic26), false)
igual('diciembre del año anterior sí', esMesPasado({ year: 2025, month: 12 }, { year: 2026, month: 1 }), true)

console.log('Qué mes se está mirando (H-191)')
const ene27 = { year: 2027, month: 1 }
igual('enero 2027 en diciembre 2026: el que viene', cuandoEsElMes(ene27, dic26), 'proximo')
igual('diciembre en diciembre: el actual', cuandoEsElMes(dic26, dic26), 'actual')
igual('noviembre en diciembre: ya pasó', cuandoEsElMes(nov26, dic26), 'pasado')
igual('diciembre del año que viene no es el actual', cuandoEsElMes(dic27, dic26), 'proximo')
igual('diciembre 2026 en enero 2027: ya pasó', cuandoEsElMes(dic26, ene27), 'pasado')

console.log('Buscar un local en la Planilla')
const filas = ['Nativo Florida', 'Costa Verde (600)', 'MAROÑAS (366)', 'ALTOSUR 4 (545)', 'ALTOSUR 1 (425)', 'Abast. San Ramón (393)']
  .map((local_nombre) => ({ local_nombre }))
const nombres = (q: string) => filtrarLocales(filas, q).map((f) => f.local_nombre)
igual('sin búsqueda, todos (y la misma lista)', filtrarLocales(filas, '') === filas, true)
igual('solo espacios es como no buscar', nombres('   ').length, filas.length)
igual('una parte del nombre', nombres('costa'), ['Costa Verde (600)'])
igual('sin importar mayúsculas', nombres('COSTA verde'), ['Costa Verde (600)'])
igual('las palabras en cualquier orden', nombres('verde costa'), ['Costa Verde (600)'])
igual('«maroñas» encuentra MAROÑAS', nombres('maroñas'), ['MAROÑAS (366)'])
igual('«maronas», sin la ñ, también', nombres('maronas'), ['MAROÑAS (366)'])
igual('«ramon» sin tilde encuentra San Ramón', nombres('ramon'), ['Abast. San Ramón (393)'])
igual('el número del local', nombres('545'), ['ALTOSUR 4 (545)'])
igual('«altosur» trae los dos, en el mismo orden', nombres('altosur'), ['ALTOSUR 4 (545)', 'ALTOSUR 1 (425)'])
igual('nada coincide: vacío', nombres('pocitos'), [])
igual('normalizar saca tildes y mayúsculas', normalizarParaBuscar('Ñandú ÁÉÍÓÚ'), 'nandu aeiou')

console.log('Lo que ve debajo de la casilla (H-057)')
const nada = { pendiente: false, guardando: false, fallo: false, guardoAlgo: false }
igual('todavía no escribió: nada', estadoDelGuardado(nada), null)
igual('escribió y espera: Guardando', estadoDelGuardado({ ...nada, pendiente: true }), 'guardando')
igual('va en camino: Guardando', estadoDelGuardado({ ...nada, guardando: true }), 'guardando')
igual('salió bien: Guardado', estadoDelGuardado({ ...nada, guardoAlgo: true }), 'guardado')
igual('falló con lo escrito pendiente: el error gana', estadoDelGuardado({ ...nada, pendiente: true, fallo: true, guardoAlgo: true }), 'error')
// Al escribir de nuevo el fallo se borra y queda pendiente.
igual('escribe después de un fallo: Guardando', estadoDelGuardado({ ...nada, pendiente: true, guardoAlgo: true }), 'guardando')

console.log('Cuántas letras entran en las casillas de texto (H-186)')
igual('Hojas Amarillas: 50 (la columna de la base)', largoMaximo('hojas_amarillas'), 50)
igual('otro texto de la planilla: 200', largoMaximo('comentario_extra'), 200)
igual('39 letras: sin contador', contadorDeLargo('a'.repeat(39), 50), null)
igual('40 letras: aparece el contador', contadorDeLargo('a'.repeat(40), 50), { texto: '40/50', alTope: false })
igual('49 letras: todavía no está al tope', contadorDeLargo('a'.repeat(49), 50), { texto: '49/50', alTope: false })
igual('50 letras: al tope, en ámbar', contadorDeLargo('a'.repeat(50), 50), { texto: '50/50', alTope: true })

// La cola es asíncrona: el resumen espera a que terminen sus pruebas.
const demora = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))

async function pruebasDeLaCola() {
  console.log('Los guardados de un pedido salen en fila (H-208/H-209)')
  igual('la clave es año-mes-local', claveDeGuardado(2027, 2, 'Pocitos'), '2027-2-Pocitos')

  {
    const cola = crearCola()
    const orden: string[] = []
    const a = cola.encolar('2027-2-Pocitos', async () => { await demora(40); orden.push('6'); return 6 })
    const b = cola.encolar('2027-2-Pocitos', async () => { orden.push('18'); return 18 })
    igual('cada tarea devuelve lo suyo', await Promise.all([a, b]), [6, 18])
    igual('misma clave: el 18 sale después del 6 aunque el 6 tarde', orden, ['6', '18'])
  }

  {
    const cola = crearCola()
    const orden: string[] = []
    const a = cola.encolar('2027-2-Pocitos', async () => { await demora(40); orden.push('Pocitos') })
    const b = cola.encolar('2027-2-Centro', async () => { orden.push('Centro') })
    await Promise.all([a, b])
    igual('claves distintas: no se esperan', orden, ['Centro', 'Pocitos'])
  }

  {
    const cola = crearCola()
    const orden: string[] = []
    const a = cola.encolar('k', async () => { await demora(10); throw new Error('sin red') })
    const b = cola.encolar('k', async () => { orden.push('siguiente'); return 'ok' })
    let fallo = ''
    try { await a } catch (err) { fallo = (err as Error).message }
    igual('el que falla devuelve su error', fallo, 'sin red')
    igual('un fallo no traba al siguiente', await b, 'ok')
    igual('el siguiente corrió', orden, ['siguiente'])
  }

  {
    const cola = crearCola()
    const orden: string[] = []
    cola.encolar('k', async () => { await demora(20); orden.push('1') })
    cola.encolar('k', async () => { await demora(10); throw new Error('x') }).catch(() => undefined)
    cola.encolar('k', async () => { orden.push('3') })
    await cola.esperar('k')
    orden.push('esperar')
    igual('esperar resuelve cuando terminó todo, aunque haya un error', orden, ['1', '3', 'esperar'])
    let vacia = false
    await cola.esperar('otra').then(() => { vacia = true })
    igual('esperar una clave sin nada resuelve enseguida', vacia, true)
  }
}

pruebasDeLaCola().then(() => {
  if (fallos) {
    console.log(`\n${fallos} prueba(s) fallaron`)
    process.exit(1)
  }
  console.log('\nTodo bien')
}, (err) => {
  console.log('FALLA las pruebas de la cola se cortaron:', err)
  process.exit(1)
})
