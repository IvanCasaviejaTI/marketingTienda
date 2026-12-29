/**
 * Los archivos del pedido de una tarea (lib/calendario/adjuntos.ts).
 *
 *     npm run test:adjuntos
 */
import {
  ACEPTA_ADJUNTOS, MAX_ADJUNTOS, MAX_ADJUNTOS_POR_COMENTARIO, MAX_BYTES_ADJUNTO, claseDeArchivo, cuantosArchivos, esImagen,
  contenidoQueNoCoincide, nombreComoJpg, problemaConArchivo, seComprime, sumarArchivos,
} from './adjuntos'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const a = (name: string, size = 1000) => ({ name, size })

console.log('Qué es cada uno')
igual('Excel', claseDeArchivo('Listado ciberlunes.XLSX'), 'excel')
igual('Excel viejo', claseDeArchivo('viejo.xls'), 'excel')
igual('Word', claseDeArchivo('textos.docx'), 'word')
igual('imagen', claseDeArchivo('foto.JPEG'), 'imagen')
igual('sin extensión', claseDeArchivo('LEEME'), 'otro')
igual('el selector ofrece los mismos tipos que acepta el servidor', ACEPTA_ADJUNTOS,
  '.xlsx,.xls,.csv,.pdf,.docx,.doc,.jpg,.jpeg,.png,.webp,.gif,.zip')

console.log('Lo que no se puede')
igual('un Excel liviano pasa', problemaConArchivo('listado.xlsx', 140_000), null)
igual('justo el tope pasa', problemaConArchivo('ref.pdf', MAX_BYTES_ADJUNTO), null)
igual('un programa no', problemaConArchivo('programa.exe', 10)?.includes('no se puede adjuntar'), true)
igual('más pesado que el tope no, y dice qué hacer', problemaConArchivo('ref.pdf', MAX_BYTES_ADJUNTO + 1)?.includes('link en el detalle'), true)
igual('vacío no', problemaConArchivo('vacio.csv', 0)?.includes('vacío'), true)

console.log('Sumar archivos')
let r = sumarArchivos([a('uno.xlsx')], [a('dos.pdf'), a('programa.exe'), a('uno.xlsx')])
igual('suma los nuevos, saca los que no se pueden y no repite', r.lista.map(x => x.name), ['uno.xlsx', 'dos.pdf'])
igual('dice por qué quedó afuera', r.avisos.length, 1)
r = sumarArchivos([], Array.from({ length: MAX_ADJUNTOS + 2 }, (_, i) => a(`lista ${i}.csv`)))
igual('hasta el tope por tarea', r.lista.length, MAX_ADJUNTOS)
igual('y avisa cuántos quedaron afuera', r.avisos, [`Hasta ${MAX_ADJUNTOS} archivos por tarea: 2 quedaron afuera.`])
r = sumarArchivos([], [a('a.csv'), a('b.csv')], MAX_ADJUNTOS - 1)
igual('cuenta los que la tarea ya tiene', r.lista.map(x => x.name), ['a.csv'])
igual('uno afuera', r.avisos, [`Hasta ${MAX_ADJUNTOS} archivos por tarea: uno quedó afuera.`])
igual('mismo nombre con otro peso es otro archivo', sumarArchivos([a('x.csv', 1)], [a('x.csv', 2)]).lista.length, 2)
igual('1 archivo', cuantosArchivos(1), '1 archivo')
igual('3 archivos', cuantosArchivos(3), '3 archivos')

// Los comentarios de la tarjeta también llevan archivos (01/12/2026, Ivan:
// «acá tendrías que poner adjunto también»): el mismo sistema, su propio tope.
console.log('Archivos en un comentario')
r = sumarArchivos([], Array.from({ length: 7 }, (_, i) => a(`foto ${i}.jpg`)), 0, { tope: MAX_ADJUNTOS_POR_COMENTARIO, por: 'comentario' })
igual('hasta el tope por comentario', r.lista.length, MAX_ADJUNTOS_POR_COMENTARIO)
igual('y el aviso dice «por comentario»', r.avisos, [`Hasta ${MAX_ADJUNTOS_POR_COMENTARIO} archivos por comentario: 2 quedaron afuera.`])
igual('las fotos se comprimen', ['a.jpg', 'b.JPEG', 'c.png', 'd.webp'].map(seComprime), [true, true, true, true])
igual('el GIF, el PDF y el Excel no', ['a.gif', 'b.pdf', 'c.xlsx'].map(seComprime), [false, false, false])
igual('comprimida sale en JPG', nombreComoJpg('Foto del local.PNG'), 'Foto del local.jpg')
igual('sin extensión, igual', nombreComoJpg('captura'), 'captura.jpg')
igual('solo extensión', nombreComoJpg('.png'), '.png.jpg')
igual('es imagen por el tipo', esImagen('image/jpeg', 'x'), true)
igual('o por la extensión', esImagen(null, 'foto.webp'), true)
igual('un PDF no', esImagen('application/pdf', 'ref.pdf'), false)

// H-096: lo de adentro se mira al elegirlo, antes de crear la tarea.
console.log('Lo de adentro coincide con la extensión')
const bytes = (...x: number[]) => new Uint8Array(x)
const texto = (t: string) => new Uint8Array([...t].map(c => c.charCodeAt(0)))
const PNG = bytes(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0)
igual('un PNG de verdad', contenidoQueNoCoincide('logo.png', PNG), null)
igual('un SVG renombrado a .png, con las palabras del servidor', contenidoQueNoCoincide('logo.png', texto('<svg xmlns="http://www.w3.org/2000/svg">')),
  '«logo.png» dice ser una imagen PNG pero adentro es otra cosa (¿le cambiaron la extensión?). Guardalo de nuevo desde el programa con el que se hizo.')
igual('un JPG', contenidoQueNoCoincide('foto.JPG', bytes(0xff, 0xd8, 0xff, 0xe0)), null)
igual('un Excel nuevo es un ZIP', contenidoQueNoCoincide('lista.xlsx', bytes(0x50, 0x4b, 0x03, 0x04, 1)), null)
igual('un CSV renombrado a .xlsx no', contenidoQueNoCoincide('lista.xlsx', texto('sku;precio')) !== null, true)
igual('un CSV es texto', contenidoQueNoCoincide('lista.csv', texto('sku;precio\n1;2')), null)
igual('un Excel renombrado a .csv no', contenidoQueNoCoincide('lista.csv', bytes(0x50, 0x4b, 0x03, 0x04, 0, 0)) !== null, true)
igual('un PDF', contenidoQueNoCoincide('brief.pdf', texto('%PDF-1.7')), null)
igual('un WEBP', contenidoQueNoCoincide('a.webp', bytes(0x52, 0x49, 0x46, 0x46, 0, 0, 0, 0, 0x57, 0x45, 0x42, 0x50)), null)
igual('un GIF', contenidoQueNoCoincide('a.gif', texto('GIF89a')), null)
igual('una extensión que no va la dice problemaConArchivo, no esto', contenidoQueNoCoincide('x.exe', texto('MZ')), null)
igual('sin bytes no se afirma nada', contenidoQueNoCoincide('logo.png', new Uint8Array()), null)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
