// Pruebas del aspecto de las herramientas de Clientes VIP (22/12/2026): npm run test:clientes-vip
// Cada herramienta tiene su familia (su color) y su ícono, definidos en un solo lugar; los tonos pasan 3:1 contra la
// tarjeta y contra la barra, en claro y en oscuro; la grilla y el menú se agrupan solos cuando hay muchas herramientas;
// el color nunca va solo ni en el texto, y el foco sigue en el azul de siempre.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  FONDO_DE_LA_BARRA, PARTE_DEL_TENUE, SUPERFICIE, TONO, contraste, familiaDe, mezcla, variablesDeTono,
} from './aspecto'
import {
  AGRUPAR_DESDE, DE_LA_GRILLA, FAMILIA, FAMILIAS, HERRAMIENTAS, gruposDeLaGrilla, type Familia,
} from './herramientas'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}
const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')

prueba('cada herramienta tiene su familia (salvo el Resumen, que es la entrada), y solo de las cuatro', () => {
  assert.deepEqual([...DE_LA_GRILLA], HERRAMIENTAS.filter((h) => h !== 'resumen'))
  assert.deepEqual(Object.keys(FAMILIA).sort(), [...DE_LA_GRILLA].sort())
  for (const h of DE_LA_GRILLA) assert.ok((FAMILIAS as readonly string[]).includes(FAMILIA[h]), h)
  // Hay un tono para cada familia y para la entrada; nada más.
  assert.deepEqual(Object.keys(TONO).sort(), [...FAMILIAS, 'resumen'].sort())
  assert.equal(familiaDe('resumen'), 'resumen')
  assert.equal(familiaDe('acciones'), 'accionar')
  // Las de hoy: Análisis entiende; Qué hacer y Acciones accionan; Perfil y Clientes conocen; Datos, los datos.
  assert.deepEqual(FAMILIA, { 'analisis': 'entender', 'que-hacer': 'accionar', 'acciones': 'accionar', 'perfil': 'conocer', 'clientes': 'conocer', 'datos': 'datos' })
})

prueba('cada herramienta tiene su ícono, en un solo lugar (components/clientes-vip/aspecto.tsx)', () => {
  const a = leer('components/clientes-vip/aspecto.tsx')
  const bloque = /export const ICONO: Record<Herramienta, LucideIcon> = \{([\s\S]*?)\};/.exec(a)?.[1] ?? ''
  const pares = [...bloque.matchAll(/"([\w-]+)":\s*(\w+),/g)].map((m) => [m[1], m[2]])
  assert.deepEqual(pares.map(([h]) => h), [...HERRAMIENTAS])
  // Uno distinto para cada una, y todos de lucide-react (sin librerías nuevas).
  assert.equal(new Set(pares.map(([, i]) => i)).size, HERRAMIENTAS.length)
  const importados = /import \{([^}]*)\} from "lucide-react"/.exec(a)?.[1] ?? ''
  for (const [, i] of pares) assert.ok(importados.includes(i), i)
})

prueba('los tonos pasan 3:1 contra la tarjeta y contra la barra, en claro y en oscuro', () => {
  for (const [f, t] of Object.entries(TONO)) {
    for (const fondo of [SUPERFICIE.claro, FONDO_DE_LA_BARRA.claro]) assert.ok(contraste(t.claro, fondo) >= 3, `${f} claro sobre ${fondo}: ${contraste(t.claro, fondo).toFixed(2)}`)
    for (const fondo of [SUPERFICIE.oscuro, FONDO_DE_LA_BARRA.oscuro]) assert.ok(contraste(t.oscuro, fondo) >= 3, `${f} oscuro sobre ${fondo}: ${contraste(t.oscuro, fondo).toFixed(2)}`)
  }
  // Los números de la propuesta, para que no se muevan sin querer.
  assert.equal(contraste(TONO.entender.claro, '#ffffff').toFixed(2), '4.42')
  assert.equal(contraste(TONO.conocer.claro, '#f8fafc').toFixed(2), '3.40')
  assert.equal(contraste(TONO.accionar.oscuro, '#0f172a').toFixed(2), '4.77')
  // La fórmula de WCAG: negro sobre blanco, 21.
  assert.equal(contraste('#000000', '#ffffff'), 21)
})

prueba('el tenue es la mezcla al 35% del acento sobre la tarjeta (ya calculada: sin color-mix ni opacidad)', () => {
  assert.equal(PARTE_DEL_TENUE, 0.35)
  for (const [f, t] of Object.entries(TONO)) {
    assert.equal(t.tenueClaro, mezcla(t.claro, SUPERFICIE.claro, PARTE_DEL_TENUE), `${f} claro`)
    assert.equal(t.tenueOscuro, mezcla(t.oscuro, SUPERFICIE.oscuro, PARTE_DEL_TENUE), `${f} oscuro`)
  }
  assert.equal(mezcla('#2a78d6', '#ffffff', 0.35), '#b4d0f1')
})

prueba('las variables de cada herramienta son las de su familia (y el Resumen, en tinta)', () => {
  assert.deepEqual(variablesDeTono('perfil'), { '--vip-c': '#ea580c', '--vip-o': '#ea580c', '--vip-tc': '#f8c5aa', '--vip-to': '#5c2e20' })
  assert.equal(variablesDeTono('clientes')['--vip-c'], variablesDeTono('perfil')['--vip-c'])
  assert.equal(variablesDeTono('resumen')['--vip-c'], '#0f172a')
  assert.equal(variablesDeTono('resumen')['--vip-o'], '#f1f5f9')
  // globals.css solo elige el valor del modo (nunca un color suelto).
  const css = leer('app/globals.css')
  assert.ok(css.includes('[data-vip-tono] { --vip-acento: var(--vip-c); --vip-tenue: var(--vip-tc); }'))
  assert.ok(css.includes('.dark [data-vip-tono] { --vip-acento: var(--vip-o); --vip-tenue: var(--vip-to); }'))
})

prueba('los colores de las familias viven en un solo lugar: ni la grilla, ni la barra, ni el menú los repiten', () => {
  const archivos = ['components/clientes-vip/GrillaDeHerramientas.tsx', 'components/clientes-vip/MiniGraficos.tsx',
    'components/clientes-vip/MarcoVip.tsx', 'components/clientes-vip/aspecto.tsx', 'app/(dashboard)/clientes-vip/page.tsx', 'app/globals.css']
  // El azul de Entender es también el de «tocá acá / estás acá» (el foco, el chip del filtro) y el gris de Datos, el de
  // lo de atrás: esos se repiten a propósito. Los demás, y todos los tenues, solo en aspecto.ts.
  const tonos = [TONO.accionar.claro, TONO.accionar.oscuro, TONO.conocer.claro, TONO.conocer.oscuro,
    ...Object.values(TONO).flatMap((t) => [t.tenueClaro, t.tenueOscuro])]
  for (const a of archivos) {
    const texto = leer(a).toLowerCase()
    for (const c of tonos) assert.ok(!texto.includes(c), `${a}: ${c}`)
  }
  // La pastilla «Medida» de adentro de Acciones va en el teal de Accionar (el mismo de la tarjeta).
  assert.ok(leer('components/clientes-vip/Acciones.tsx').includes(`border-[${TONO.accionar.claro}]/40 bg-[${TONO.accionar.claro}]/10`))
})

prueba('el color nunca va en el texto ni solo: solo en íconos, rayas y marcas, siempre con el nombre escrito', () => {
  for (const a of ['components/clientes-vip/GrillaDeHerramientas.tsx', 'components/clientes-vip/MarcoVip.tsx', 'components/clientes-vip/Gestion.tsx']) {
    for (const linea of leer(a).split('\n').filter((l) => l.includes('text-[color:var(--vip-acento)]'))) {
      assert.ok(/Icono|ICONO_EN_SU_COLOR/.test(linea), `${a}: ${linea.trim()}`)
    }
  }
  const grilla = leer('components/clientes-vip/GrillaDeHerramientas.tsx')
  // El nombre de la herramienta, escrito en tinta al lado de su ícono (que va con aria-hidden).
  assert.ok(grilla.includes('t(`clientesVip.herramientas.nombre.${h}`)'))
  assert.ok(/<Icono size=\{18\} strokeWidth=\{1\.75\} aria-hidden/.test(grilla))
})

prueba('el foco es el azul de siempre y no hay movimiento de adorno (y con «reducir movimiento», quieto)', () => {
  const grilla = leer('components/clientes-vip/GrillaDeHerramientas.tsx')
  assert.ok(grilla.includes('focus-visible:ring-[#2a78d6]') && grilla.includes('dark:focus-visible:ring-[#5ea2ee]'))
  assert.ok(!/ring-\[color:var\(--vip/.test(grilla))
  assert.ok(grilla.includes('group-hover:translate-x-0.5') && grilla.includes('motion-reduce:group-hover:translate-x-0') && grilla.includes('motion-reduce:transition-none'))
  for (const a of ['components/clientes-vip/GrillaDeHerramientas.tsx', 'components/clientes-vip/MiniGraficos.tsx']) {
    const texto = leer(a)
    for (const prohibido of ['shadow', '-translate-y', 'scale-', 'rotate-', 'animate-', 'gradient', 'backdrop-blur']) assert.ok(!texto.includes(prohibido), `${a}: ${prohibido}`)
  }
  assert.ok(leer('components/clientes-vip/MarcoVip.tsx').includes('focus-visible:ring-[#2a78d6]'))
})

prueba('con pocas herramientas, un solo grupo sin título; con muchas, uno por familia en su orden', () => {
  assert.deepEqual(gruposDeLaGrilla(DE_LA_GRILLA), [{ familia: null, herramientas: [...DE_LA_GRILLA] }])
  assert.equal(AGRUPAR_DESDE, 7)
  // Nueve herramientas de prueba (como las que van a sumar las etapas 5 y 6), sin ninguna de «datos».
  const de: Record<string, Familia> = {
    margen: 'entender', escenarios: 'entender', oportunidades: 'accionar', estados: 'conocer', ofrecer: 'accionar',
    dias: 'entender', peso: 'entender', clientes: 'conocer', acciones: 'accionar',
  }
  const nueve = ['margen', 'oportunidades', 'estados', 'escenarios', 'ofrecer', 'dias', 'clientes', 'peso', 'acciones']
  const g = gruposDeLaGrilla(nueve, (h) => de[h])
  assert.deepEqual(g.map((x) => x.familia), ['entender', 'accionar', 'conocer'])
  assert.deepEqual(g[0].herramientas, ['margen', 'escenarios', 'dias', 'peso'])
  assert.deepEqual(g[1].herramientas, ['oportunidades', 'ofrecer', 'acciones'])
  assert.deepEqual(g[2].herramientas, ['estados', 'clientes'])
  assert.equal(g.flatMap((x) => x.herramientas).length, nueve.length)
  // La grilla y el menú del celular usan lo mismo, con el título de cada familia en los tres idiomas.
  assert.ok(leer('components/clientes-vip/GrillaDeHerramientas.tsx').includes('gruposDeLaGrilla(DE_LA_GRILLA)'))
  assert.ok(leer('components/clientes-vip/MarcoVip.tsx').includes('gruposDeLaGrilla(DE_LA_GRILLA)'))
  for (const idioma of ['es', 'en', 'pt']) {
    const j = JSON.parse(leer(`lib/locales/${idioma}.json`))
    for (const f of FAMILIAS) assert.ok(j.clientesVip.herramientas.familia[f]?.length > 2, `${idioma}: ${f}`)
  }
})

console.log(`aspecto: ${pasaron} pruebas OK`)
