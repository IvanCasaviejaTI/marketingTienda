// Pruebas del aspecto de las herramientas de Clientes VIP (22/12/2026): npm run test:clientes-vip
// Cada herramienta tiene su familia (su color) y su ícono, definidos en un solo lugar; los tonos pasan 3:1 contra la
// tarjeta, la barra y con el mouse encima, en claro y en oscuro; no se parecen a los colores de estado ni entre sí; lo
// que no es lo elegido en un mini gráfico también pasa 3:1; la grilla y el menú se agrupan solos cuando hay muchas
// herramientas; el color nunca va solo ni en el texto, y el foco sigue en el azul de siempre.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  ENCIMA, ESTADOS_RESERVADOS, FONDO_DE_LA_BARRA, RESTO, SUPERFICIE, TONO, contraste, distancia, familiaDe, variablesDeTono,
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
const MODOS = ['claro', 'oscuro'] as const
/** Las familias con color (el gris de «datos» es lo de atrás). */
const CON_COLOR = ['entender', 'accionar', 'conocer'] as const

prueba('cada herramienta tiene su familia (salvo el Resumen, que es la entrada), y solo de las cuatro', () => {
  assert.deepEqual([...DE_LA_GRILLA], HERRAMIENTAS.filter((h) => h !== 'resumen'))
  assert.deepEqual(Object.keys(FAMILIA).sort(), [...DE_LA_GRILLA].sort())
  for (const h of DE_LA_GRILLA) assert.ok((FAMILIAS as readonly string[]).includes(FAMILIA[h]), h)
  // Hay un tono para cada familia y para la entrada; nada más.
  assert.deepEqual(Object.keys(TONO).sort(), [...FAMILIAS, 'resumen'].sort())
  assert.equal(familiaDe('resumen'), 'resumen')
  assert.equal(familiaDe('acciones'), 'accionar')
  // Las de hoy: Análisis, ¿Qué lo explica? (28/12/2026), El mes (29/12/2026), Días y canal y Selección (de dónde viene la
  // caída) entienden; Qué hacer, Oportunidades y Acciones accionan; Perfil, Clientes y Loyalty (cómo son los clientes)
  // conocen; Datos, los datos.
  assert.deepEqual(FAMILIA, {
    'analisis': 'entender', 'que-lo-explica': 'entender', 'el-mes': 'entender', 'dias': 'entender', 'que-hacer': 'accionar', 'oportunidades': 'accionar', 'acciones': 'accionar',
    'perfil': 'conocer', 'clientes': 'conocer', 'seleccion': 'entender', 'loyalty': 'conocer', 'datos': 'datos',
  })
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

prueba('los tonos pasan 3:1 contra la tarjeta, la barra y con el mouse encima, en claro y en oscuro', () => {
  for (const [f, t] of Object.entries(TONO)) {
    for (const fondo of [SUPERFICIE.claro, FONDO_DE_LA_BARRA.claro, ENCIMA.claro]) assert.ok(contraste(t.claro, fondo) >= 3, `${f} claro sobre ${fondo}: ${contraste(t.claro, fondo).toFixed(2)}`)
    for (const fondo of [SUPERFICIE.oscuro, FONDO_DE_LA_BARRA.oscuro, ENCIMA.oscuro]) assert.ok(contraste(t.oscuro, fondo) >= 3, `${f} oscuro sobre ${fondo}: ${contraste(t.oscuro, fondo).toFixed(2)}`)
  }
  // Los números de la propuesta, para que no se muevan sin querer.
  assert.equal(contraste(TONO.entender.claro, '#ffffff').toFixed(2), '4.42')
  assert.equal(contraste(TONO.accionar.claro, '#ffffff').toFixed(2), '6.85')
  assert.equal(contraste(TONO.conocer.oscuro, '#0f172a').toFixed(2), '4.45')
  assert.equal(contraste(TONO.accionar.oscuro, ENCIMA.oscuro).toFixed(2), '3.31')
  // La fórmula de WCAG: negro sobre blanco, 21.
  assert.equal(contraste('#000000', '#ffffff'), 21)
})

prueba('ningún tono de familia se parece a un color de estado (ámbar = esperando, verde = bien, rojo = error)', () => {
  // Lo que encontró la revisión: el naranja de «Conocer» era casi el ámbar de «1 aviso» y el teal de «Accionar», casi
  // el verde de «Sin avisos».
  assert.ok(distancia('#ea580c', '#d97706') < 7 && distancia('#ea580c', '#d97706', 'deutan') < 2)
  assert.ok(distancia('#0d9488', '#059669') < 5)
  for (const modo of MODOS) {
    const e = ESTADOS_RESERVADOS[modo]
    for (const f of CON_COLOR) {
      const c = TONO[f][modo]
      for (const estado of [e.esperando, e.bien]) {
        assert.ok(distancia(c, estado) >= 15, `${f} ${modo} ↔ ${estado}: ${distancia(c, estado).toFixed(1)}`)
        for (const v of ['protan', 'deutan'] as const) assert.ok(distancia(c, estado, v) >= 6, `${f} ${modo} ↔ ${estado} (${v})`)
      }
      // El rojo solo sale en los errores (nunca en las tarjetas): el magenta queda a 11,5 y lo cuidan el ícono y el nombre.
      assert.ok(distancia(c, e.error) >= 11, `${f} ${modo} ↔ ${e.error}: ${distancia(c, e.error).toFixed(1)}`)
    }
  }
})

prueba('las familias se distinguen entre sí, todas contra todas, como pide dataviz (--pairs all)', () => {
  for (const modo of MODOS) {
    for (let i = 0; i < CON_COLOR.length; i++) {
      for (let j = i + 1; j < CON_COLOR.length; j++) {
        const [a, b] = [TONO[CON_COLOR[i]][modo], TONO[CON_COLOR[j]][modo]]
        // Visión normal: 15 o más (el piso duro de dataviz).
        assert.ok(distancia(a, b) >= 15, `${CON_COLOR[i]}↔${CON_COLOR[j]} ${modo}: ${distancia(a, b).toFixed(1)}`)
        // Con daltonismo, 6 o más: entre 6 y 8 vale solo con el nombre y el ícono al lado (que van siempre).
        for (const v of ['protan', 'deutan'] as const) assert.ok(distancia(a, b, v) >= 6, `${CON_COLOR[i]}↔${CON_COLOR[j]} ${modo} (${v}): ${distancia(a, b, v).toFixed(1)}`)
      }
    }
  }
  // Los números del validador de dataviz, para que no se muevan sin querer.
  assert.equal(distancia(TONO.accionar.claro, TONO.conocer.claro).toFixed(1), '16.3')
  assert.equal(distancia(TONO.entender.oscuro, TONO.accionar.oscuro, 'deutan').toFixed(1), '6.5')
})

prueba('lo que no es lo elegido en un mini gráfico es un gris de 3:1 o más (WCAG 1.4.11), distinto del de Datos', () => {
  for (const fondo of [SUPERFICIE.claro, ENCIMA.claro]) assert.ok(contraste(RESTO.claro, fondo) >= 3, `resto claro sobre ${fondo}`)
  for (const fondo of [SUPERFICIE.oscuro, ENCIMA.oscuro]) assert.ok(contraste(RESTO.oscuro, fondo) >= 3, `resto oscuro sobre ${fondo}`)
  assert.equal(contraste(RESTO.claro, '#ffffff').toFixed(2), '3.24')
  assert.equal(contraste(RESTO.oscuro, '#0f172a').toFixed(2), '3.43')
  // Lo elegido se separa del resto por el color (gris contra un tono con color: el peor, el azul, a 14,5) y además por
  // el lugar: es la última columna o Q5, con su rótulo en negrita.
  for (const modo of MODOS) for (const f of CON_COLOR) assert.ok(distancia(TONO[f][modo], RESTO[modo]) >= 14, `${f} ${modo} ↔ resto: ${distancia(TONO[f][modo], RESTO[modo]).toFixed(1)}`)
  assert.notEqual(RESTO.claro, TONO.datos.claro)
  assert.notEqual(RESTO.oscuro, TONO.datos.oscuro)
})

prueba('las variables de cada herramienta son las de su familia (y el Resumen, en tinta)', () => {
  assert.deepEqual(variablesDeTono('perfil'), { '--vip-c': '#b0175f', '--vip-o': '#db4781', '--vip-rc': '#8190a6', '--vip-ro': '#5e6e84' })
  assert.equal(variablesDeTono('clientes')['--vip-c'], variablesDeTono('perfil')['--vip-c'])
  assert.equal(variablesDeTono('acciones')['--vip-c'], TONO.accionar.claro)
  assert.equal(variablesDeTono('resumen')['--vip-c'], '#0f172a')
  assert.equal(variablesDeTono('resumen')['--vip-o'], '#f1f5f9')
  // globals.css solo elige el valor del modo (nunca un color suelto).
  const css = leer('app/globals.css')
  assert.ok(css.includes('[data-vip-tono] { --vip-acento: var(--vip-c); --vip-resto: var(--vip-rc); }'))
  assert.ok(css.includes('.dark [data-vip-tono] { --vip-acento: var(--vip-o); --vip-resto: var(--vip-ro); }'))
})

prueba('los colores de las familias viven en un solo lugar: ni la grilla, ni la barra, ni el menú, ni Acciones los repiten', () => {
  const archivos = ['components/clientes-vip/GrillaDeHerramientas.tsx', 'components/clientes-vip/MiniGraficos.tsx',
    'components/clientes-vip/MarcoVip.tsx', 'components/clientes-vip/aspecto.tsx', 'components/clientes-vip/Acciones.tsx',
    'app/(dashboard)/clientes-vip/page.tsx', 'app/globals.css']
  // El azul de Entender es también el de «tocá acá / estás acá» (el foco, el chip del filtro): ese se repite a
  // propósito. Los demás, el gris de lo no elegido y los de antes (el teal y el naranja), solo en aspecto.ts.
  const tonos = [TONO.accionar.claro, TONO.accionar.oscuro, TONO.conocer.claro, TONO.conocer.oscuro, TONO.datos.claro,
    RESTO.claro, RESTO.oscuro, '#0d9488', '#ea580c']
  for (const a of archivos) {
    const texto = leer(a).toLowerCase()
    for (const c of tonos) assert.ok(!texto.includes(c), `${a}: ${c}`)
  }
  // La pastilla del estado de adentro de Acciones usa el mismo aspecto que la tarjeta (ícono y palabra) y el color de
  // Accionar con tono("acciones"): si cambia en TONO, cambia en los dos lados.
  const acciones = leer('components/clientes-vip/Acciones.tsx')
  assert.ok(acciones.includes('ESTADO_DE_ACCION[a.estado]') && acciones.includes('{...tono("acciones")}'))
  assert.ok(leer('components/clientes-vip/MiniGraficos.tsx').includes('ESTADO_DE_ACCION[p.estado].tramo'))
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
  // Y para qué sirve, también en el celular (sin «hidden»): «Qué hacer» y «Acciones» se distinguen sin abrirlas.
  assert.ok(grilla.includes('t(`clientesVip.herramientas.paraQue.${h}`)'))
  assert.ok(!/hidden[^"`]*sm:block/.test(grilla))
})

prueba('mientras llega el informe nuevo nada se apaga: el texto sigue en su contraste y lo viejo lo dice', () => {
  for (const a of ['components/clientes-vip/GrillaDeHerramientas.tsx', 'components/clientes-vip/MiniGraficos.tsx']) {
    assert.ok(!/opacity-\d/.test(leer(a)), a)
  }
  const mini = leer('components/clientes-vip/MiniGraficos.tsx')
  assert.ok(mini.includes('d.viejo') && mini.includes('clientesVip.herramientas.dato.actualizando'))
  // El dato nuevo va en 14 px (text-sm), no en 12 (text-xs: con la letra al 80%, 9,6 px).
  assert.ok(!mini.includes('text-xs'))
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
  const seis = ['analisis', 'que-hacer', 'acciones', 'perfil', 'clientes', 'datos'] as const
  assert.deepEqual(gruposDeLaGrilla(seis), [{ familia: null, herramientas: [...seis] }])
  assert.deepEqual(gruposDeLaGrilla(['analisis', 'perfil', 'datos']), [{ familia: null, herramientas: ['analisis', 'perfil', 'datos'] }])
  assert.equal(AGRUPAR_DESDE, 7)
  // Con las dos de la etapa 5 (Días y canal, Oportunidades), las dos de la 6 (Selección, Loyalty), ¿Qué lo explica? y El
  // mes son doce: la grilla va por familia.
  assert.deepEqual(gruposDeLaGrilla(DE_LA_GRILLA), [
    { familia: 'entender', herramientas: ['analisis', 'que-lo-explica', 'el-mes', 'dias', 'seleccion'] },
    { familia: 'accionar', herramientas: ['que-hacer', 'oportunidades', 'acciones'] },
    { familia: 'conocer', herramientas: ['perfil', 'clientes', 'loyalty'] },
    { familia: 'datos', herramientas: ['datos'] },
  ])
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
  // La grilla (hoy sin uso en la pantalla: la lista de herramientas es el submenú del menú lateral, 28/12/2026), con el
  // título de cada familia en los tres idiomas.
  assert.ok(leer('components/clientes-vip/GrillaDeHerramientas.tsx').includes('gruposDeLaGrilla(DE_LA_GRILLA)'))
  for (const idioma of ['es', 'en', 'pt']) {
    const j = JSON.parse(leer(`lib/locales/${idioma}.json`))
    for (const f of FAMILIAS) assert.ok(j.clientesVip.herramientas.familia[f]?.length > 2, `${idioma}: ${f}`)
  }
})

console.log(`aspecto: ${pasaron} pruebas OK`)
