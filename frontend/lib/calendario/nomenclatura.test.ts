/**
 * La nomenclatura de lo que entrega la agencia (lib/calendario/nomenclatura.ts,
 * 31/12/2026). Los casos viven en nomenclatura-casos.json y los lee también
 * backend/tests/test_nomenclatura.py: la pantalla y el servidor tienen que dar
 * lo mismo.
 *
 *     npm run test:calendario      (corre desde frontend/, que es de donde se lee el JSON)
 */
import { readFileSync } from 'fs'
import type { ArchivoParaNombrar } from './nombres'
import {
  leerNombre, nombreConNomenclatura, nombresConNomenclatura, opcionesDePieza, pesoLegible, problemaDeFormato, problemaDeMedida,
  problemaDePeso,
  revisarConNomenclatura, sinRepetirConNumero, slug, type ContextoDeNomenclatura, type NombreLeido,
  type NomenclaturaDeArchivo, type TablaDeNomenclatura,
} from './nomenclatura'
import { rotuloDeArchivo } from './nombres'
import type { Pieza } from './piezas'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

type Casos = {
  tabla: TablaDeNomenclatura
  pedidos: Record<string, Pieza[]>
  contextos: Record<string, ContextoDeNomenclatura>
  leer: { nombre: string; esperado: NombreLeido }[]
  slug: { texto: string; largo: number; esperado: string }[]
  nombres: { codigo: string; accion: string; mes: string; sku: string | null; detalle: string | null; ext: string | null; esperado: string }[]
  repetidos: { nombres: string[]; ocupados: string[]; esperado: string[] }[]
  medidas: { codigo: string; medidas: [number, number] | null; ext: string; coincide: boolean | null; problemas: string[] }[]
  pesoLegible: { bytes: number; esperado: string }[]
  pesos: { codigo: string; peso: number | null; esperado: string | null }[]
  envios: {
    caso: string; piezas: string; base: string; pideSku: boolean; contexto: string; ocupados?: string[]; cubiertas?: string[]
    archivos: (Omit<ArchivoParaNombrar, 'medidas'> & { medidas?: [number, number] | null })[]
    esperado: {
      nombre: string; pieza: string | null; coincide: boolean | null; sku: string | null; faltaSku: boolean
      codigo: string | null; faltaPieza: boolean; sugerida: string | null; nomenclatura: NomenclaturaDeArchivo | null
    }[]
  }[]
}
const casos = JSON.parse(readFileSync('lib/calendario/nomenclatura-casos.json', 'utf-8')) as Casos
const tabla = casos.tabla

console.log('Leer un nombre (los mismos casos que el servidor)')
for (const c of casos.leer) igual(c.nombre || '(vacío)', leerNombre(c.nombre, tabla), c.esperado)

console.log('La acción y el detalle, limpios')
for (const c of casos.slug) igual(JSON.stringify(c.texto), slug(c.texto, c.largo), c.esperado)

console.log('El nombre con la nomenclatura')
for (const c of casos.nombres) igual(c.esperado, nombreConNomenclatura(c.codigo, c.accion, c.mes, c.sku, c.detalle, c.ext), c.esperado)

console.log('Sin repetir: _2, _3…')
for (const c of casos.repetidos) igual(c.nombres.join(' | '), sinRepetirConNumero(c.nombres, c.ocupados), c.esperado)

console.log('La medida y el formato de cada pieza')
for (const c of casos.medidas) {
  const pieza = tabla.piezas.find(p => p.codigo === c.codigo)!
  const [coincide, problema] = problemaDeMedida(pieza, c.medidas ? { ancho: c.medidas[0], alto: c.medidas[1] } : null)
  igual(`${c.codigo} ${JSON.stringify(c.medidas)} ${c.ext}`, { coincide, problemas: [problema, problemaDeFormato(pieza, c.ext)].filter(Boolean) },
    { coincide: c.coincide, problemas: c.problemas })
}

console.log('El peso para leer y el aviso de peso (31/12/2026: avisa, nunca frena)')
for (const c of casos.pesoLegible) igual(String(c.bytes), pesoLegible(c.bytes), c.esperado)
for (const c of casos.pesos) {
  igual(`${c.codigo} ${c.peso}`, problemaDePeso(tabla.piezas.find(p => p.codigo === c.codigo)!, c.peso), c.esperado)
}

console.log('Un envío entero')
for (const c of casos.envios) {
  const archivos: ArchivoParaNombrar[] = c.archivos.map(a => ({
    ...a, medidas: a.medidas ? { ancho: a.medidas[0], alto: a.medidas[1] } : null,
  }))
  const salida = nombresConNomenclatura(archivos, casos.pedidos[c.piezas], c.base, c.pideSku, tabla, casos.contextos[c.contexto],
    c.ocupados ?? [], c.cubiertas ?? [])
  igual(c.caso, salida.map(s => ({
    nombre: s.nombre, pieza: s.pieza, coincide: s.coincide, sku: s.sku, faltaSku: s.faltaSku, codigo: s.codigo,
    faltaPieza: s.faltaPieza, sugerida: s.sugerida, nomenclatura: s.nomenclatura,
  })), c.esperado)
}

console.log('Lo que cuenta la pantalla para mandar')
const primero = casos.envios[0]
const revision = revisarConNomenclatura(
  primero.archivos.map(a => ({ ...a, medidas: a.medidas ? { ancho: a.medidas[0], alto: a.medidas[1] } : null })),
  casos.pedidos[primero.piezas], primero.base, primero.pideSku, tabla, casos.contextos[primero.contexto], primero.ocupados ?? [])
igual('uno no dice qué pieza es (no se manda) y otro tiene algo para mirar', [revision.faltanPieza, revision.conProblemas], [1, 1])

console.log('Lo que se puede elegir en «¿Qué pieza es?»')
const deBanners = opcionesDePieza(tabla, casos.contextos.banners, casos.pedidos.banners)
igual('en Banners, lo pedido primero, después lo demás del material y el KV',
  deBanners.map(o => `${o.grupo}: ${o.codigo}`),
  ['Lo que se pidió: BANNER-HEADER-WEB', 'Lo que se pidió: BANNER-HEADER-MOBILE', 'Lo que se pidió: BANNER-CHECKOUT',
    'Otras de Banners: BANNER-SLIDER-WEB', 'Otras de Banners: BANNER-SLIDER-MOBILE', 'Otras de Banners: BANNER-OTRO',
    'En cualquier tarjeta: KV'])
igual('en Destacados (sin piezas), el material y el KV',
  opcionesDePieza(tabla, casos.contextos.destacados, []).map(o => `${o.grupo}: ${o.codigo}`),
  ['Destacados: DESTACADO', 'En cualquier tarjeta: KV'])
igual('sin tipo, todas, por material', opcionesDePieza(tabla, casos.contextos.sinTipo, []).length, tabla.piezas.length)

console.log('El rótulo de un archivo con la nomenclatura no repite el SKU')
igual('con «_SKU580735»', rotuloDeArchivo('DESTACADO_Navidad_2026-12_SKU580735.png', '580735'), 'DESTACADO_Navidad_2026-12_SKU580735')
igual('…y otro SKU, sí', rotuloDeArchivo('DESTACADO_Navidad_2026-12_SKU5807351.png', '580735'),
  'DESTACADO_Navidad_2026-12_SKU5807351 · SKU 580735')

if (fallos > 0) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
