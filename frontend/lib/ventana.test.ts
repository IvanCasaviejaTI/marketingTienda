// Pruebas del marco común de las ventanas (components/ui/Ventana.tsx, 22/12/2026): npm run test:ventana
// Qué hace Escape y el velo, a quién vuelve el foco, cuál de dos ventanas manda, y que el marco use lo de siempre
// (useDialogo, la capa arriba de Valentina, la pantalla entera en el celular, sin desenfoque).
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { accionDeLaTecla, accionDelVelo, origenDelFoco, pilaDeVentanas } from './ventana'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

prueba('Escape cierra la ventana de arriba; si está trabajando, avisa que hay que esperar', () => {
  assert.equal(accionDeLaTecla('Escape', { arriba: true, bloqueada: false }), 'cerrar')
  assert.equal(accionDeLaTecla('Escape', { arriba: true, bloqueada: true }), 'esperar')
  // La de abajo no contesta (con dos abiertas, Escape cierra una sola).
  assert.equal(accionDeLaTecla('Escape', { arriba: false, bloqueada: false }), null)
  // Otras teclas, nada (Tab lo maneja useDialogo).
  assert.equal(accionDeLaTecla('Tab', { arriba: true, bloqueada: false }), null)
  assert.equal(accionDeLaTecla('Enter', { arriba: true, bloqueada: false }), null)
})

prueba('tocar afuera cierra, salvo mientras sube o baja algo', () => {
  assert.equal(accionDelVelo(false), 'cerrar')
  assert.equal(accionDelVelo(true), 'esperar')
})

prueba('el foco vuelve al botón que la abrió, también en Safari (que no enfoca el botón al tocarlo)', () => {
  const cuerpo = { n: 'body' }
  const boton = { n: 'Comparar con otro grupo' }
  const otro = { n: 'Copiar link' }
  // Con el foco en el botón (teclado, Chrome): ese.
  assert.equal(origenDelFoco(boton, cuerpo, otro, () => true), boton)
  // Safari: el foco quedó en el body; vuelve al último botón tocado, si sigue en la página.
  assert.equal(origenDelFoco(cuerpo, cuerpo, boton, () => true), boton)
  assert.equal(origenDelFoco(null, cuerpo, boton, () => true), boton)
  assert.equal(origenDelFoco(cuerpo, cuerpo, boton, () => false), null)
  // Llegó por un link (nadie tocó nada): no hay adónde volver.
  assert.equal(origenDelFoco(cuerpo, cuerpo, null, () => true), null)
})

prueba('con dos ventanas abiertas manda la de arriba, y al cerrarla vuelve a mandar la de abajo', () => {
  const p = pilaDeVentanas<string>()
  assert.equal(p.arriba('a'), false)
  p.abrir('a')
  assert.equal(p.arriba('a'), true)
  p.abrir('b')
  assert.equal(p.arriba('a'), false)
  assert.equal(p.arriba('b'), true)
  assert.equal(accionDeLaTecla('Escape', { arriba: p.arriba('a'), bloqueada: false }), null)
  p.cerrar('b')
  assert.equal(p.arriba('a'), true)
  assert.equal(p.cuantas(), 1)
  p.cerrar('b') // cerrar dos veces no rompe
  p.cerrar('a')
  assert.equal(p.cuantas(), 0)
})

prueba('el marco usa useDialogo, va arriba de Valentina, ocupa la pantalla en el celular y no desenfoca', () => {
  // Se leen los archivos (importarlos sacaría la prueba de Node): el marco y quiénes lo usan.
  const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
  const v = leer('components/ui/Ventana.tsx')
  assert.ok(v.includes('useDialogo(true, caja, inicial)'))
  assert.ok(v.includes('createPortal('))
  assert.ok(v.includes('fixed inset-0 ${CAPA_DE_UNA_VENTANA}'))
  assert.ok(v.includes('h-[100dvh]') && v.includes('safe-area-inset-bottom') && v.includes('md:rounded-lg'))
  assert.ok(!/backdrop-blur/.test(v))
  assert.ok(v.includes('aria-modal="true"') && v.includes('aria-labelledby'))
  const conversacion = leer('lib/chat/conversacion.ts')
  const capa = (nombre: string) => Number(new RegExp(`export const ${nombre} = 'z-\\[(\\d+)\\]'`).exec(conversacion)?.[1])
  assert.ok(capa('CAPA_DE_UNA_VENTANA') > capa('CAPA_DEL_AYUDANTE'))
  // Las ventanas de Clientes VIP van todas en el marco común (ninguna armada a mano).
  for (const a of ['components/clientes-vip/RegistrarAccion.tsx', 'components/clientes-vip/ListaClientes.tsx',
    'components/clientes-vip/MarcoVip.tsx']) {
    const texto = leer(a)
    assert.ok(texto.includes('<Ventana'), a)
    assert.ok(!texto.includes('fixed inset-0'), a)
  }
})

console.log(`ventana: ${pasaron} pruebas OK`)
