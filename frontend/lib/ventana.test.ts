// Pruebas del marco común de las ventanas (components/ui/Ventana.tsx, 22/12/2026): npm run test:ventana
// Qué hace Escape y el velo, a quién vuelve el foco, cuál de dos ventanas manda, cómo «atrás» las cierra, y que el
// marco use lo de siempre (useDialogo, la capa arriba de Valentina, la pantalla entera en el celular, sin desenfoque).
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  MARCA_DE_VENTANAS, accionDeLaTecla, accionDelVelo, alVolverAtras, conVentana, direccionParaVolver, enfocarSinMover,
  hayQueVolverAlCerrar, origenDelFoco, pilaDeVentanas, soloLaMarca, ventanasDelHistorial,
} from './ventana'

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

prueba('el foco vuelve sin mover la página (cerrar el chat de la oficina te tiraba abajo de todo)', () => {
  const pedidos: unknown[] = []
  const boton = { focus: (opciones?: { preventScroll?: boolean }) => { pedidos.push(opciones) } }
  assert.equal(enfocarSinMover(boton), true)
  assert.deepEqual(pedidos, [{ preventScroll: true }])
  // Si el botón ya no está (se fue de la lista), nada y sin romper.
  assert.equal(enfocarSinMover(null), false)
  assert.equal(enfocarSinMover(undefined), false)
  assert.equal(pedidos.length, 1)
})

prueba('en la oficina, cerrar una ventana no mueve la página y la salud va en un botón que abre la ventana común', () => {
  // Se leen los archivos: la página devuelve el foco siempre con enfocarSinMover (ningún focus() a secas), y el cuadro
  // de un precursor, con preventScroll.
  const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
  const pagina = leer('app/(dashboard)/escuadron/page.tsx')
  assert.ok(!/\.focus\(\)/.test(pagina), 'la oficina no usa focus() a secas')
  for (const boton of ['botones.current[antes]', 'botonDelArchivo.current', 'botonDeLaPizarra.current', 'botonDeProyectos.current', 'botonDeHablar.current']) {
    assert.ok(pagina.includes(`enfocarSinMover(${boton})`), boton)
  }
  const cuadro = leer('components/escuadron/CuadroDeHonor.tsx')
  assert.ok(cuadro.includes('antes?.focus?.({ preventScroll: true })'))
  // La salud: en la página, la línea (el botón); todo el panel, adentro de la Ventana común (hoja en el celular).
  const salud = leer('components/escuadron/SaludDeLaPlataforma.tsx')
  assert.ok(pagina.includes('<SaludDeLaPlataforma abierta={saludAbierta}'))
  assert.ok(salud.includes('data-salud-boton') && /\{abierta && \(\s*<Ventana\s+hoja\s+ancho="enorme"/.test(salud))
  assert.ok(readFileSync(join(process.cwd(), 'components/ui/Ventana.tsx'), 'utf8').includes("enorme: 'md:max-w-6xl'"))
  assert.ok(!/<section\s+id="salud"/.test(salud), 'el panel ya no es un recuadro de la página')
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
  for (const a of ['components/clientes-vip/RegistrarAccion.tsx', 'components/clientes-vip/FichaVip.tsx',
    'components/clientes-vip/MarcoVip.tsx']) {
    const texto = leer(a)
    assert.ok(texto.includes('<Ventana'), a)
    assert.ok(!texto.includes('fixed inset-0'), a)
  }
})

prueba('«atrás» cierra la ventana: abrirla suma un paso con su marca y lo de Next queda', () => {
  // Prueba del 22/12/2026: en Android el gesto de volver, con la hoja del filtro o la ficha abiertas, se iba de
  // Clientes VIP o a la herramienta anterior (solo «Comparar» estaba en el historial).
  const deNext = { __NA: true, __PRIVATE_NEXTJS_INTERNALS_TREE: { arbol: 1 } }
  const conFicha = conVentana(deNext, 'ficha')
  assert.equal(conFicha.__NA, true)
  assert.deepEqual(conFicha.__PRIVATE_NEXTJS_INTERNALS_TREE, { arbol: 1 })
  assert.deepEqual(ventanasDelHistorial(conFicha), ['ficha'])
  // Una arriba de otra (registrar desde la ficha): la de arriba, al final; la misma dos veces, una sola.
  const dos = conVentana(conFicha, 'registrar')
  assert.deepEqual(ventanasDelHistorial(dos), ['ficha', 'registrar'])
  assert.deepEqual(ventanasDelHistorial(conVentana(dos, 'ficha')), ['registrar', 'ficha'])
  // Sin estado o con uno raro, nada.
  assert.deepEqual(ventanasDelHistorial(null), [])
  assert.deepEqual(ventanasDelHistorial({ [MARCA_DE_VENTANAS]: 'ficha' }), [])
  assert.deepEqual(ventanasDelHistorial({ [MARCA_DE_VENTANAS]: ['ficha', 3] }), ['ficha'])
})

prueba('después de «atrás» se cierran las que ya no están en el paso; si están subiendo algo, se quedan y avisan', () => {
  // Se volvió al paso de antes de abrir la hoja del filtro: se cierra.
  assert.deepEqual(alVolverAtras(['filtro'], { __NA: true }, new Set()), { cerrar: ['filtro'], avisar: [] })
  // Con dos abiertas, «atrás» cierra solo la de arriba.
  const paso = conVentana(null, 'ficha')
  assert.deepEqual(alVolverAtras(['ficha', 'registrar'], paso, new Set()), { cerrar: ['registrar'], avisar: [] })
  // La carga mientras sube: no se cierra (se cortaría a mitad de camino), avisa que hay que esperar.
  assert.deepEqual(alVolverAtras(['cargar'], null, new Set(['cargar'])), { cerrar: [], avisar: ['cargar'] })
  // Sin ventanas abiertas, nada.
  assert.deepEqual(alVolverAtras([], null, new Set()), { cerrar: [], avisar: [] })
})

prueba('cerrar con la X, Escape o «Listo» vuelve el paso de la ventana solo si sigue arriba', () => {
  const paso = conVentana(conVentana(null, 'ficha'), 'registrar')
  assert.equal(hayQueVolverAlCerrar(paso, 'registrar'), true)
  assert.equal(hayQueVolverAlCerrar(paso, 'ficha'), false)
  // Ya se fue a otra herramienta (el paso es el de Next) o «atrás» la cerró mientras subía: no se vuelve nada.
  assert.equal(hayQueVolverAlCerrar({ __NA: true }, 'registrar'), false)
  assert.equal(hayQueVolverAlCerrar(null, 'ficha'), false)
})

prueba('cambiar el filtro con la hoja abierta: la marca queda y, al cerrarla, el filtro nuevo no se pierde', () => {
  // replaceState lleva solo la marca (sin lo de Next: así Next lee la dirección nueva); sin ventanas, null como antes.
  assert.deepEqual(soloLaMarca(conVentana({ __NA: true }, 'filtro')), { [MARCA_DE_VENTANAS]: ['filtro'] })
  assert.equal(soloLaMarca({ __NA: true }), null)
  assert.equal(soloLaMarca(null), null)
  // Al volver el paso de la hoja, la dirección de antes tenía el filtro viejo: se pone la de la hoja.
  assert.equal(direccionParaVolver('/clientes-vip/perfil?canal=ecommerce', '/clientes-vip/perfil'), '/clientes-vip/perfil?canal=ecommerce')
  // Igual: nada que hacer. Otra herramienta («atrás» salió de verdad): no se toca.
  assert.equal(direccionParaVolver('/clientes-vip/perfil?canal=ecommerce', '/clientes-vip/perfil?canal=ecommerce'), null)
  assert.equal(direccionParaVolver('/clientes-vip/perfil?canal=ecommerce', '/clientes-vip/analisis'), null)
})

prueba('las seis ventanas de Clientes VIP están en el historial (y «Comparar», en el link)', () => {
  const p = readFileSync(join(process.cwd(), 'components/clientes-vip/ProveedorVip.tsx'), 'utf8')
  const bloque = /useVentanasEnElHistorial\(\{[\s\S]*?abiertas: \{([\s\S]*?)\},/.exec(p)?.[1] ?? ''
  for (const n of ['ficha', 'registrar', 'cargar', 'excel', 'filtro', 'herramientas']) assert.ok(bloque.includes(`${n}:`), n)
  // En oscuro el velo oscurece de verdad (el gris de antes quedaba del color de las tarjetas de atrás).
  const v = readFileSync(join(process.cwd(), 'components/ui/Ventana.tsx'), 'utf8')
  assert.ok(v.includes('dark:bg-black/70'))
  assert.ok(v.includes('intentoDeCerrar'))
})

console.log(`ventana: ${pasaron} pruebas OK`)
