/**
 * Pruebas de lib/precios/plegadas.ts (las listas arrancan cerradas,
 * 08/12/2026).
 *
 *     npm run test:precios
 */
import { abrir, alternar, estaAbierta, listaDelLink, pestanaDe } from './plegadas'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

console.log('Cada lista arranca cerrada y se abre al tocarla')
igual('al entrar, cerrada', estaAbierta({}, 3), false)
const unToque = alternar({}, 3, estaAbierta({}, 3))
igual('un toque la abre', estaAbierta(unToque, 3), true)
const dosToques = alternar(unToque, 3, estaAbierta(unToque, 3))
igual('otro toque la cierra', estaAbierta(dosToques, 3), false)
igual('las demás no se mueven', estaAbierta(unToque, 4), false)

console.log('El buscador abre las que tienen lo buscado, sin pisar lo que eligió la persona')
igual('la busca: abierta', estaAbierta({}, 3, true), true)
igual('la cerró a mano mientras buscaba: cerrada', estaAbierta(alternar({}, 3, true), 3, true), false)
igual('la abrió a mano y dejó de buscar: sigue abierta', estaAbierta({ 3: true }, 3, false), true)

console.log('El link abre las suyas')
igual('abre varias', abrir({ 3: false }, [3, 5]), { 3: true, 5: true })
const yaAbiertas = { 3: true }
igual('si ya estaban abiertas, no cambia nada (no vuelve a dibujar)', abrir(yaAbiertas, [3]) === yaAbiertas, true)
igual('la lista del link', listaDelLink('12'), 12)
igual('cualquier otra cosa no', [listaDelLink('12a'), listaDelLink(''), listaDelLink(null), listaDelLink('-1')], [null, null, null, null])

console.log('La pestaña de cada lista')
igual('mía', pestanaDe({ estado: 'activa', es_propia: true, tipo: 'monitoreo' }), 'mias')
igual('compartida', pestanaDe({ estado: 'activa', es_propia: false }), 'compartidas')
igual('relacionada (mía o compartida)', [pestanaDe({ estado: 'activa', es_propia: true, tipo: 'relacionada' }),
  pestanaDe({ estado: 'activa', es_propia: false, tipo: 'relacionada' })], ['relacionadas', 'relacionadas'])
igual('finalizada, de cualquier tipo', pestanaDe({ estado: 'finalizada', es_propia: true, tipo: 'relacionada' }), 'finalizadas')

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nplegadas: todo bien')
