/**
 * El nombre de cada archivo que sube la agencia (lib/calendario/nombres.ts,
 * 02/12/2026). Los casos viven en nombres-casos.json y los lee también
 * backend/tests/test_nombres_de_archivos.py: la pantalla y el servidor tienen
 * que dar lo mismo.
 *
 *     npm run test:calendario      (corre desde frontend/, que es de donde se lee el JSON)
 */
import { readFileSync } from 'fs'
import {
  LARGO_ZIP, claseParaNombre, extensionDe, extensionPorBytes, nombreConservado, nombreDeArchivo, nombreDeVistaPrevia,
  nombreDelZip, nombresDelEnvio, revisarEnvio, rotuloDeArchivo, sinCaracteresRaros, sinRepetir, skuValido,
  type ArchivoParaNombrar,
} from './nombres'
import type { Pieza } from './piezas'
import { jpegArmado, pngArmado, webpArmado } from './imagenes-de-prueba'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

type Casos = {
  piezas: Record<string, Pieza[]>
  caracteres: { texto: string; largo: number; esperado: string }[]
  sku: { texto: string | null; sku?: string | null; error?: string }[]
  extensiones: { nombre: string; ext: string; clase: string }[]
  repetidos: { nombres: string[]; ocupados: string[]; esperado: string[] }[]
  zips: { base: string; fecha: string; esperado: string }[]
  envios: {
    caso: string; piezas: string; base: string; pideSku: boolean; ocupados?: string[]; cubiertas?: string[]
    archivos: (Omit<ArchivoParaNombrar, 'medidas'> & { medidas?: [number, number] | null })[]
    esperado: { nombre: string; pieza: string | null; coincide: boolean | null; sku: string | null; faltaSku: boolean; skuMalo: string | null }[]
  }[]
}
const casos = JSON.parse(readFileSync('lib/calendario/nombres-casos.json', 'utf-8')) as Casos

console.log('Los caracteres (los mismos casos que el servidor)')
for (const c of casos.caracteres) igual(JSON.stringify(c.texto).slice(0, 40), sinCaracteresRaros(c.texto, c.largo), c.esperado)

console.log('\nEl SKU')
for (const c of casos.sku) {
  igual(JSON.stringify(c.texto), skuValido(c.texto), { sku: c.sku ?? null, error: c.error ?? null })
}

console.log('\nLa extensión y la clase')
for (const c of casos.extensiones) igual(c.nombre, [extensionDe(c.nombre), claseParaNombre(c.nombre)], [c.ext, c.clase])

console.log('\nSin repetir')
for (const c of casos.repetidos) igual(c.nombres.join(' | '), sinRepetir(c.nombres, c.ocupados), c.esperado)

console.log('\nEl nombre del ZIP')
for (const c of casos.zips) {
  const nombre = nombreDelZip(c.base, c.fecha)
  igual(c.esperado.slice(0, 50), nombre, c.esperado)
  igual('…hasta 120 letras', nombre.length <= LARGO_ZIP, true)
}

console.log('\nLos envíos enteros')
for (const c of casos.envios) {
  const archivos: ArchivoParaNombrar[] = c.archivos.map(a => ({
    ...a, medidas: a.medidas ? { ancho: a.medidas[0], alto: a.medidas[1] } : null,
  }))
  const salida = nombresDelEnvio(archivos, casos.piezas[c.piezas], c.base, c.pideSku, c.ocupados ?? [], c.cubiertas ?? [])
  igual(c.caso, salida.map(({ nombre, pieza, coincide, sku, faltaSku, skuMalo }) => ({ nombre, pieza, coincide, sku, faltaSku, skuMalo })),
    c.esperado)
}

console.log('\nLo que se ve mientras se escribe el SKU')
const producto: ArchivoParaNombrar = { origen: 'suelta', nombre: 'producto.png', medidas: { ancho: 600, alto: 600 }, ext: 'png' }
const mientras = (sku: string) => nombresDelEnvio([{ ...producto, sku }], [], 'Destacados', true)[0]
igual('sin escribir: falta, y el nombre sin SKU', [mientras('').nombre, mientras('').faltaSku], ['Destacados 600x600.png', true])
igual('a medio escribir (3 números): todavía no es un SKU', [mientras('580').nombre, mientras('580').skuMalo],
  ['Destacados 600x600.png', '«580» no es un SKU: son solo números (de 4 a 8)'])
igual('con 4 ya va en el nombre', mientras('5807').nombre, 'Destacados 600x600 SKU 5807.png')
igual('entero', [mientras('580735').nombre, mientras('580735').faltaSku], ['Destacados 600x600 SKU 580735.png', false])
igual('una letra en el medio: el porqué', mientras('58O735').skuMalo, '«58O735» no es un SKU: son solo números (de 4 a 8)')
igual('en una tarjeta que no pide el SKU, no falta', nombresDelEnvio([producto], [], 'Banners', false)[0].faltaSku, false)

console.log('\nLo que no deja mandar')
const mobile = casos.piezas.mobile
const dosDe640 = (pieza?: string): ArchivoParaNombrar[] => [
  { origen: 'suelta', nombre: 'a.jpg', medidas: { ancho: 640, alto: 260 }, ext: 'jpg', pieza },
  { origen: 'suelta', nombre: 'b.jpg', medidas: { ancho: 1920, alto: 416 }, ext: 'jpg' },
]
const sinElegir = revisarEnvio(dosDe640(), mobile, 'Banners', false)
igual('una de 640×260 con Header y Slider en mobile: hay que elegir', sinElegir.sinElegir, ['640x260'])
igual('…con sus dos piezas para «¿Qué pieza es?» (la de 1920×416 tiene una sola: no se pregunta)', sinElegir.candidatas,
  [['Header (mobile)', 'Slider fila (normal) (mobile)'], ['Header (web)']])
igual('…elegida, ya no', revisarEnvio(dosDe640('Slider fila (normal) (mobile)'), mobile, 'Banners', false).sinElegir, [])
igual('…una elección que no es de esas no cuenta', revisarEnvio(dosDe640('Header (web)'), mobile, 'Banners', false).sinElegir,
  ['640x260'])
// Dos variantes del header, las dos con «Header (mobile)»: ninguna pasa a ser
// el Slider, y lo que falta (la pantalla lo cuenta por la pieza de cada
// nombre, ver loQueFalta en FormularioEntrega.tsx) sigue teniendo el Slider.
const dosHeaders = revisarEnvio(['a.jpg', 'b.jpg'].map((nombre): ArchivoParaNombrar => ({
  origen: 'suelta', nombre, medidas: { ancho: 640, alto: 260 }, ext: 'jpg', pieza: 'Header (mobile)',
})), mobile, 'Banners', false)
igual('dos eligen Header mobile: las dos son el Header, no hay nada que elegir y el Slider sigue faltando', [
  dosHeaders.nombrados.map(n => n.pieza), dosHeaders.sinElegir,
  mobile.filter(p => !dosHeaders.nombrados.some(n => n.pieza === p.nombre)).map(p => p.nombre),
], [
  ['Header (mobile)', 'Header (mobile)'], [],
  ['Header (web)', 'Slider fila (normal) (web)', 'Slider fila (normal) (mobile)'],
])
const destacados = revisarEnvio([
  { ...producto, sku: '' }, { ...producto, nombre: 'b.png', sku: '58O735' }, { origen: 'zip', nombre: 'folleto.pdf', sku: '580735' },
  { origen: 'zip', nombre: 'fuentes/Gotham.otf' },
], [], 'Destacados', true)
igual('Destacados: cuántos sin SKU y cuántos mal escritos (las fuentes no cuentan)', [destacados.faltanSku, destacados.skuMalos], [1, 1])
igual('…sin pedir el SKU, nada', [revisarEnvio([producto], [], 'Banners', false).faltanSku], [0])

console.log('\nEn la tarjeta y al revisar')
igual('el rótulo: sin carpeta ni extensión', rotuloDeArchivo('Banners/Header (web) 1920x416.png', null), 'Header (web) 1920x416')
igual('…con el SKU si el nombre no lo trae', rotuloDeArchivo('Header (mobile) 640x260.jpg', '580735'),
  'Header (mobile) 640x260 · SKU 580735')
igual('…y sin repetirlo si ya lo trae', rotuloDeArchivo('Destacados 600x600 SKU 580735.png', '580735'), 'Destacados 600x600 SKU 580735')
igual('la vista previa, con el nombre del archivo', nombreDeVistaPrevia('Banners/Header (web) 1920x416.png', null),
  'Header (web) 1920x416 - vista previa.jpg')
igual('…y la página de un PDF', nombreDeVistaPrevia('folleto SKU 580735.pdf', 2), 'folleto SKU 580735 - pagina 2 - vista previa.jpg')

console.log('\nLo demás')
igual('el nombre con la medida real', nombreDeArchivo('Header (web)', 'png', { ancho: 3840, alto: 832 }), 'Header (web) 3840x832.png')
igual('un PDF sin SKU no se toca', nombreConservado('Folleto/tapa FINAL.PDF', null), 'Folleto/tapa FINAL.PDF')
igual('…con SKU, limpio y en minúscula la extensión', nombreConservado('Folleto/tapa FINAL.PDF', '580735'),
  'Folleto/tapa FINAL SKU 580735.pdf')
igual('…si ya lo traía, no lo repite', nombreConservado('tapa SKU 580735.pdf', '580735'), 'tapa SKU 580735.pdf')
igual('la extensión por los primeros bytes', [
  extensionPorBytes(jpegArmado(10, 10)), extensionPorBytes(pngArmado(10, 10)), extensionPorBytes(webpArmado(10, 10)),
  extensionPorBytes(new TextEncoder().encode('%PDF-1.7')),
], ['jpg', 'png', 'webp', null])
igual('todo queda en ASCII', ['Búsqueda/Categoría', 'a:b*c?d<e>f|g"h\\i', 'Ñandú 🎄 ½'].every(t => {
  const limpio = sinCaracteresRaros(t)
  return /^[\x20-\x7e]*$/.test(limpio) && !/[\\/:*?"<>|]/.test(limpio)
}), true)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
