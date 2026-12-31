/**
 * La ficha de cada archivo que sube la agencia (lib/calendario/ficha.ts,
 * 31/12/2026). Ivan: «tenemos que ver la información del archivo: si es JPG,
 * PNG, SVG, cuánto mide, cuánto pesa (…) muchas veces eso llega mal».
 *
 *     npm run test:calendario
 */
import {
  SIN_DATO, contraLoPedido, extensionQueNoCoincide, fichaDeArchivo, formatoDeTipo, pesoDelArchivo, piezaMasParecida,
  type ArchivoParaFicha,
} from './ficha'
import { datosDelOriginal } from './entregas'
import type { Pieza } from './piezas'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

// Un pedido de banners como los de verdad (piezas_del_pedido).
const PEDIDO: Pieza[] = [
  { nombre: 'Header (web)', ancho: 1920, alto: 416, proporcion: false },
  { nombre: 'Header (mobile)', ancho: 640, alto: 260, proporcion: false },
  { nombre: 'Checkout', ancho: 412, alto: 157, proporcion: false },
  { nombre: 'Redes 4:5', ancho: 4, alto: 5, proporcion: true },
]
const archivo = (cambios: Partial<ArchivoParaFicha> = {}): ArchivoParaFicha => ({
  original: 'Artboard 1.png', clase: 'imagen', ancho: 1920, alto: 416, pieza: 'Header (web)', coincide: true,
  peso: 1_258_291, tipo: 'image/png', ...cambios,
})

console.log('\nel formato del original')
igual('PNG', formatoDeTipo('image/png'), 'PNG')
igual('JPG (no «JPEG»)', formatoDeTipo('image/jpeg'), 'JPG')
igual('SVG', formatoDeTipo('image/svg+xml'), 'SVG')
igual('WebP', formatoDeTipo('image/webp'), 'WebP')
igual('PDF', formatoDeTipo('application/pdf'), 'PDF')
igual('un video de iPhone, MOV', formatoDeTipo('video/quicktime'), 'MOV')
igual('mayúsculas y espacios no importan', formatoDeTipo(' Image/PNG '), 'PNG')
igual('uno que no está en la lista: lo de después de la barra', formatoDeTipo('image/x-icon'), 'ICON')
igual('sin tipo (un archivo de antes): null', formatoDeTipo(null), null)
igual('vacío: null', formatoDeTipo(''), null)

console.log('\nsi el nombre dice otro formato que el real')
igual('un JPG que se llama .png: se avisa', extensionQueNoCoincide('check FINAL.png', 'image/jpeg'), '.png')
igual('.jpeg de un JPG: está bien', extensionQueNoCoincide('foto.jpeg', 'image/jpeg'), null)
igual('.JPG en mayúsculas: está bien', extensionQueNoCoincide('FOTO.JPG', 'image/jpeg'), null)
igual('.tif de un TIFF: está bien', extensionQueNoCoincide('scan.tif', 'image/tiff'), null)
igual('con su carpeta del ZIP', extensionQueNoCoincide('Banners/Artboard 1.webp', 'image/png'), '.webp')
igual('sin extensión: no se dice nada', extensionQueNoCoincide('Artboard 1', 'image/png'), null)
igual('sin tipo: no se dice nada', extensionQueNoCoincide('Artboard 1.png', null), null)
igual('un tipo desconocido: no se dice nada', extensionQueNoCoincide('icono.png', 'image/x-icon'), null)

console.log('\nlo que pesa el original')
igual('bytes', pesoDelArchivo(850), '850 B')
igual('KB, redondeado', pesoDelArchivo(48_213), '47 KB')
igual('MB con coma', pesoDelArchivo(1_258_291), '1,2 MB')
igual('MB redondo, sin «,0»', pesoDelArchivo(2 * 1024 * 1024), '2 MB')
igual('GB', pesoDelArchivo(1.5 * 1024 ** 3), '1,5 GB')
igual('0 bytes', pesoDelArchivo(0), '0 B')
igual('sin peso (un archivo de antes): «—»', pesoDelArchivo(null), SIN_DATO)
igual('un número raro: «—»', pesoDelArchivo(-1), SIN_DATO)

console.log('\ncontra lo pedido')
igual('mide exacto su pieza: coincide', contraLoPedido(archivo(), PEDIDO), {
  estado: 'bien', veredicto: 'Coincide', pedido: 'Pedido 1920×416', llego: 'Llegó 1920×416', nota: null,
})
igual('±2 px también es exacta', contraLoPedido(archivo({ ancho: 1921, alto: 417 }), PEDIDO)?.nota, null)
igual('el doble (@2x): coincide, y se dice que es más grande', contraLoPedido(archivo({ ancho: 3840, alto: 832 }), PEDIDO), {
  estado: 'bien', veredicto: 'Coincide', pedido: 'Pedido 1920×416', llego: 'Llegó 3840×832',
  nota: 'Más grande, con la misma proporción',
})
igual('una de redes: la proporción', contraLoPedido(archivo({ ancho: 1080, alto: 1350, pieza: 'Redes 4:5' }), PEDIDO), {
  estado: 'bien', veredicto: 'Coincide', pedido: 'Pedido 4:5 (proporción)', llego: 'Llegó 1080×1350', nota: null,
})
igual('casi el header (el ejemplo de Ivan): no coincide, contra la más parecida',
  contraLoPedido(archivo({ ancho: 1920, alto: 400, pieza: null, coincide: false }), PEDIDO), {
    estado: 'mal', veredicto: 'No coincide', pedido: 'Pedido 1920×416', llego: 'Llegó 1920×400',
    nota: 'No es de ninguna medida del pedido. La más parecida: Header (web)',
  })
igual('uno chico, la más parecida es el checkout',
  contraLoPedido(archivo({ ancho: 400, alto: 160, pieza: null, coincide: false }), PEDIDO)?.pedido, 'Pedido 412×157')
igual('el pedido cambió y ya no tiene su pieza: coincide, con su nombre',
  contraLoPedido(archivo({ pieza: 'Slider' }), PEDIDO), {
    estado: 'bien', veredicto: 'Coincide', pedido: null, llego: 'Llegó 1920×416', nota: 'Es «Slider»',
  })
igual('no coincide y el pedido ya no tiene piezas',
  contraLoPedido(archivo({ ancho: 300, alto: 300, pieza: null, coincide: false }), []), {
    estado: 'mal', veredicto: 'No coincide', pedido: null, llego: 'Llegó 300×300', nota: 'No es de ninguna medida del pedido',
  })
igual('una imagen que no se pudo medir, con un pedido con medidas', contraLoPedido(
  archivo({ ancho: null, alto: null, pieza: null, coincide: null }), PEDIDO), {
  estado: 'sin-medir', veredicto: 'No se pudo medir', pedido: null, llego: null, nota: 'No se puede comparar con lo pedido',
})
igual('sin medir y un pedido sin medidas: nada', contraLoPedido(archivo({ ancho: null, alto: null, coincide: null }), []), null)
igual('un pedido sin medidas en px (cenefas): nada que comparar',
  contraLoPedido(archivo({ pieza: null, coincide: null }), []), null)
igual('un PDF: nada que comparar', contraLoPedido(archivo({ clase: 'pdf', ancho: null, alto: null, coincide: null }), PEDIDO), null)
igual('un video: nada que comparar', contraLoPedido(archivo({ clase: 'video', ancho: null, alto: null }), PEDIDO), null)

console.log('\nla pieza más parecida')
igual('1920×400 → el header de web', piezaMasParecida(1920, 400, PEDIDO)?.nombre, 'Header (web)')
igual('650×250 → el de mobile', piezaMasParecida(650, 250, PEDIDO)?.nombre, 'Header (mobile)')
igual('1080×1340 (casi 4:5) → redes', piezaMasParecida(1080, 1340, PEDIDO)?.nombre, 'Redes 4:5')
igual('sin piezas: null', piezaMasParecida(100, 100, []), null)

console.log('\nla ficha entera')
igual('de un archivo de hoy', fichaDeArchivo(archivo(), PEDIDO), {
  formato: 'PNG', extensionDistinta: null, medida: '1920×416 px', peso: '1,2 MB',
  contra: { estado: 'bien', veredicto: 'Coincide', pedido: 'Pedido 1920×416', llego: 'Llegó 1920×416', nota: null },
})
igual('de un archivo de antes del 31/12: «—» en lo que no se sabe (la medida sí estaba)',
  fichaDeArchivo(archivo({ peso: null, tipo: null }), PEDIDO).formato + ' · ' + fichaDeArchivo(archivo({ peso: null, tipo: null }), PEDIDO).peso
  + ' · ' + fichaDeArchivo(archivo({ peso: null, tipo: null }), PEDIDO).medida, '— · — · 1920×416 px')
igual('un servidor de antes que no manda ni el peso ni el tipo', (() => {
  const { peso: _p, tipo: _t, ...sinFicha } = archivo()
  void _p; void _t
  const f = fichaDeArchivo(sinFicha, PEDIDO)
  return [f.formato, f.peso]
})(), [SIN_DATO, SIN_DATO])
igual('un PDF del ZIP', fichaDeArchivo(archivo({
  original: 'folleto.pdf', clase: 'pdf', ancho: null, alto: null, pieza: null, coincide: null, peso: 2_400_000, tipo: 'application/pdf',
}), PEDIDO), { formato: 'PDF', extensionDistinta: null, medida: SIN_DATO, peso: '2,3 MB', contra: null })
igual('un JPG que llegó como .png', fichaDeArchivo(archivo({ original: 'check FINAL.png', tipo: 'image/jpeg' }), PEDIDO).extensionDistinta, '.png')

console.log('\nlo que manda el navegador de cada suelta')
igual('el peso y el tipo del original', datosDelOriginal({ peso: 3100, tipo: 'image/svg+xml' }), { peso: 3100, tipo: 'image/svg+xml' })
igual('sin tipo (el navegador no lo sabe): no va', datosDelOriginal({ peso: 3100, tipo: '' }), { peso: 3100 })
igual('una imagen de un borrador de antes: nada', datosDelOriginal({}), {})
igual('un peso raro: no va', datosDelOriginal({ peso: -5, tipo: 'image/png' }), { tipo: 'image/png' })
igual('un tipo larguísimo se corta en 100', datosDelOriginal({ tipo: 'image/' + 'x'.repeat(200) }).tipo?.length, 100)

if (fallos > 0) {
  console.log(`\n${fallos} prueba(s) de la ficha fallaron`)
  process.exit(1)
}
console.log('\nla ficha: todo bien')
