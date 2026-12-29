/**
 * ¿Puede ser un Excel lo que se está cargando en Cenefas? (lib/cenefas/archivoExcel.ts)
 *
 *     npm run test:cenefas
 *
 * H-203 (29/12/2026): un Excel vacío o un PDF renombrado pasaba sin aviso y al
 * generar salía «File is not a zip file».
 */
import { BYTES_A_MIRAR, pareceExcel } from './archivoExcel'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const bytes = (...b: number[]) => new Uint8Array(b)
const texto = (s: string) => new Uint8Array(Array.from(s).map((c) => c.charCodeAt(0)))

console.log('\nlo que se carga en Cenefas')
igual('un .xlsx (empieza como ZIP): pasa', pareceExcel(bytes(0x50, 0x4b, 0x03, 0x04, 0x14, 0x00)), true)
igual('justo los cuatro bytes de la firma: pasa', pareceExcel(bytes(0x50, 0x4b, 0x03, 0x04)), true)
igual('vacío: no', pareceExcel(bytes()), false)
igual('cortado antes de la firma: no', pareceExcel(bytes(0x50, 0x4b)), false)
igual('un PDF renombrado: no', pareceExcel(texto('%PDF-1.4')), false)
igual('un CSV renombrado: no', pareceExcel(texto('codigo;descripcion')), false)
igual('un .xls viejo (no es ZIP): no', pareceExcel(bytes(0xd0, 0xcf, 0x11, 0xe0)), false)
igual('se leen cuatro bytes', BYTES_A_MIRAR, 4)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\ntodo bien')
