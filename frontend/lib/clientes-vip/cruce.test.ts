// Pruebas de «¿Qué movió la compra de los VIP?» (30/12/2026, la etapa 2 del Ecosistema conectado): npm run test:clientes-vip
// Qué filas se ven, cómo se reparten, el chip de cada veredicto, los números con su signo, las frases de «de dónde sale»
// y los textos en los tres idiomas. Con un cruce de ejemplo armado acá (CRUCE): todas las ventas, acciones, campañas y
// productos son INVENTADOS.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  FRASES_A_LA_VISTA, LADOS, TIPOS_DE_FRASE, VEREDICTOS, conSigno, cuantasPorVeredicto, deDondeSale, enLista, etiquetaDeLaFrase,
  filasALaVista, frasesDelCruce, matizDelVeredicto, motivoSinCruce, notasDeLaFila, numeroDeLaFila, plataConSigno, porLado,
  subtituloDeLaFila, totalDelMes, type CruceVip, type FilaDelCruce, type FraseDelCruce,
} from './cruce'
import type { Traducir } from './filtro'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
type Nodo = Record<string, unknown>
const idioma = (i: string) => JSON.parse(leer(`lib/locales/${i}.json`)) as Nodo
/** Un t() como el de i18next, con {{x}}: la clave sin traducción vuelve tal cual. */
const tDe = (arbol: Nodo): Traducir => (clave, valores) => {
  let x: unknown = arbol
  for (const p of clave.split('.')) x = x && typeof x === 'object' ? (x as Nodo)[p] : undefined
  if (typeof x !== 'string') return clave
  return x.replace(/\{\{(\w+)\}\}/g, (todo, k: string) => (valores && k in valores ? String(valores[k]) : todo))
}
const t = tDe(idioma('es'))

function fila(id: string, x: Partial<FilaDelCruce> = {}): FilaDelCruce {
  return {
    id, fuente: 'calendario', lado: 'nuestras', titulo: id, tipo: 'ESPECIALES', eventos: 1, dias: 1, desde: '2031-03-04',
    hasta: '2031-03-04', secciones: ['Frescos'], categorias: ['FRESCOS'], descuento: null, comparacion: null, control: null,
    por: null, veredicto: 'sin_datos', antes_tambien: 0, comparte_con: 0, de_donde: null, ...x,
  }
}

const COMPARACION = {
  con: { n: 1, venta: 1300, venta_antes: 1000, crecimiento: 30 }, sin: { n: 4, venta: 1810, venta_antes: 1900, crecimiento: -4.7 },
  diferencia: 34.7, pesos: 347, umbral: 9.2, umbral_por: 'desvio' as const, veredicto: 'arriba' as const,
  contra: 'sin_accion' as const, secciones_con: ['Frescos'], secciones_contra: ['Almacén', 'Limpieza'],
}

/** Un marzo de ejemplo, como lo devolvería GET /ecosistema/cruce (inventado). */
const CRUCE: CruceVip = {
  mes: '2031-03', anterior: '2030-03', disponible: true, motivo: null, falta: null,
  fuentes: ['calendario', 'competencia', 'vip'], fuentes_con_error: [], aproximacion: 'x', regla: 'y',
  total: { n: 8, venta: 3416, venta_antes: 3305, crecimiento: 3.4 },
  acciones: [
    fila('calendario:a', { titulo: 'FyV 30%', eventos: 2, dias: 2, comparacion: COMPARACION, por: 'categorias', veredicto: 'arriba', antes_tambien: 1, comparte_con: 1 }),
    fila('vip:7', {
      fuente: 'vip', titulo: 'Vinos', secciones: ['Bebidas'], dias: 11, por: 'control', veredicto: 'arriba',
      control: { veredicto: 'arriba', mes: '2031-04', recibieron: 400, control: 100, sin_montos: false, chico: false, diferencia: 120.5, desde: 10, hasta: 231, total: 96400 },
    }),
    fila('competencia:limpieza', {
      fuente: 'competencia', lado: 'competencia', titulo: 'Limpieza', secciones: ['Limpieza'], eventos: 3, cadenas: ['Disco', 'Géant'],
      comparacion: { ...COMPARACION, diferencia: -31.5, pesos: -157, veredicto: 'abajo', contra: 'resto', secciones_con: ['Limpieza'] },
      por: 'categorias', veredicto: 'abajo',
    }),
    fila('vip:9', { fuente: 'vip', titulo: 'Para los de riesgo', secciones: [], categorias: [] }),
  ],
  sin_categoria: [fila('calendario:c', { titulo: 'Mailing general', secciones: [], categorias: [] })],
  fuera: { categorias: ['ENVIOS'], parte: 0.2, reclasificadas: ['SALUD'], parte_reclasificadas: 3 },
  productos: null,
}

prueba('las filas siguen a las fuentes a la vista y se reparten entre lo nuestro y la competencia', () => {
  assert.deepEqual(filasALaVista(CRUCE.acciones, new Set()).map((f) => f.id), ['calendario:a', 'vip:7', 'competencia:limpieza', 'vip:9'])
  assert.deepEqual(filasALaVista(CRUCE.acciones, new Set(['vip', 'competencia'])).map((f) => f.id), ['calendario:a'])
  assert.deepEqual(filasALaVista(undefined, new Set()), [])
  const l = porLado(CRUCE.acciones ?? [])
  assert.deepEqual(l.nuestras.map((f) => f.id), ['calendario:a', 'vip:7', 'vip:9'])
  assert.deepEqual(l.competencia.map((f) => f.id), ['competencia:limpieza'])
  assert.deepEqual(cuantasPorVeredicto(CRUCE.acciones ?? []), { arriba: 2, abajo: 1, parejo: 0, sin_datos: 1 })
})

prueba('el chip de cada veredicto: verde si compraron más, rojo si menos, gris si no se nota', () => {
  assert.equal(matizDelVeredicto('arriba'), 'verde')
  assert.equal(matizDelVeredicto('abajo'), 'rojo')
  assert.equal(matizDelVeredicto('parejo'), 'gris')
  assert.equal(matizDelVeredicto('sin_datos'), 'gris')
})

prueba('los números van con su signo, como se escriben en Uruguay', () => {
  assert.equal(conSigno(34.7), '+34,7')
  assert.equal(conSigno(-4.7), '−4,7')
  assert.equal(conSigno(0), '+0,0')
  assert.equal(conSigno(null), '—')
  assert.equal(plataConSigno(347), '+$ 347')
  assert.equal(plataConSigno(-1_250_000), '−$ 1,3 M')
  assert.equal(enLista(['Frescos'], 'y'), 'Frescos')
  assert.equal(enLista(['Frescos', 'Bebidas', 'Limpieza'], 'y'), 'Frescos, Bebidas y Limpieza')
})

prueba('de dónde sale cada número, en una línea', () => {
  const [fyv, vip, limpieza, sinMedir] = CRUCE.acciones ?? []
  assert.equal(deDondeSale(fyv, CRUCE, t, 'es'),
    'venta VIP de Frescos, +30,0 % contra marzo 2030; las secciones sin acciones nuestras, −4,7 %.')
  assert.equal(deDondeSale(limpieza, CRUCE, t, 'es'),
    'venta VIP de Limpieza, +30,0 % contra marzo 2030; el resto de las secciones, −4,7 %.')
  assert.match(deDondeSale(vip, CRUCE, t, 'es'), /^los 400 clientes que la recibieron contra los 100 de su grupo de control.*abril 2031/)
  assert.match(deDondeSale(sinMedir, CRUCE, t, 'es'), /^todavía no se midió contra su grupo de control/)
  // En inglés, con los meses en inglés.
  assert.match(deDondeSale(fyv, CRUCE, tDe(idioma('en')), 'en'), /^VIP sales of Frescos, \+30,0 % vs March 2030/)
})

prueba('el número grande de cada fila y sus notas', () => {
  const [fyv, vip, , sinMedir] = CRUCE.acciones ?? []
  assert.deepEqual(numeroDeLaFila(fyv, t), { grande: '+34,7 puntos', chico: '+$ 347 contra lo esperado' })
  assert.deepEqual(numeroDeLaFila(vip, t), { grande: '+$ 121 por cliente por mes', chico: 'entre $ 10 y $ 231' })
  assert.equal(numeroDeLaFila(sinMedir, t), null)
  // Un lado del control con menos de 10 clientes: sin montos.
  const chico = { ...vip, control: { ...vip.control!, sin_montos: true, diferencia: null } }
  assert.deepEqual(numeroDeLaFila(chico, t), { grande: 'La movió', chico: 'Un lado tiene menos de 10 clientes: sin montos.' })
  assert.deepEqual(notasDeLaFila(fyv, t), [
    'Comparte la sección con 1 acción más del mismo lado: el número es de las dos juntas.',
    'El mismo mes del año anterior también hubo 1 acción nuestra en esa sección.',
  ])
  // Pareja: dice cuál era la vara.
  const parejo = { ...fyv, comparte_con: 0, antes_tambien: 0, veredicto: 'parejo' as const, comparacion: { ...COMPARACION, veredicto: 'parejo' as const } }
  assert.deepEqual(notasDeLaFila(parejo, t), ['Para decir que la movió, la diferencia tiene que pasar los 9,2 puntos (lo que se separan solas las secciones de la comparación).'])
  assert.deepEqual(notasDeLaFila(vip, t), [])
  assert.equal(subtituloDeLaFila(fyv, t), 'ESPECIALES · 2 días en el mes · 2 veces')
  assert.equal(subtituloDeLaFila(vip, t), 'Acción a clientes VIP · 11 días en el mes')
  assert.equal(subtituloDeLaFila((CRUCE.acciones ?? [])[2], t), '3 campañas de 2 cadenas')
})

prueba('el total del mes y por qué no hay cruce', () => {
  assert.equal(totalDelMes(CRUCE, t, 'es'), 'Venta VIP de marzo 2031: +3,4 % contra marzo 2030.')
  const sin = { ...CRUCE, disponible: false, motivo: 'castellano del servidor', falta: { que: 'anterior' as const, mes: '2030-03' } }
  assert.equal(motivoSinCruce(sin, t, 'es'), 'No está cargada la venta VIP de marzo 2030: sin el mismo mes del año anterior no hay con qué comparar.')
  assert.equal(motivoSinCruce({ ...sin, falta: null }, t, 'es'), 'castellano del servidor')
})

prueba('los textos del cruce están en es, en y pt, y cada clave que se usa existe', () => {
  const [es, en, pt] = ['es', 'en', 'pt'].map((i) => ((idioma(i).clientesVip as Nodo).elMes as Nodo).cruce as Nodo)
  const claves = (n: Nodo, pre = ''): string[] => Object.entries(n).flatMap(([k, v]) => (
    v && typeof v === 'object' ? claves(v as Nodo, `${pre}${k}.`) : [`${pre}${k}`]))
  const k = claves(es).sort()
  assert.deepEqual(claves(en).sort(), k)
  assert.deepEqual(claves(pt).sort(), k)
  for (const l of LADOS) for (const v of VEREDICTOS) assert.ok(k.includes(`veredicto.${l}.${v}`), `${l}.${v}`)
  for (const l of LADOS) assert.ok(k.includes(`lado.${l}`) && k.includes(`vacio.${l}`) && k.includes(`contra.${l}`), l)
  for (const m of ['sin_listas', 'sin_cambios', 'sin_articulos', 'error']) assert.ok(k.includes(`productos.motivo.${m}`), m)
  // Las frases largas, traducidas (no copiadas).
  for (const x of ['aproximacion', 'regla', 'titulo']) assert.equal(new Set([es[x], en[x], pt[x]]).size, 3, x)
  // Cada clave fija que usan el componente y lo puro existe (las armadas con `${BASE}.` también).
  for (const archivo of ['components/clientes-vip/CruceVip.tsx', 'lib/clientes-vip/cruce.ts']) {
    const src = leer(archivo)
    for (const m of src.matchAll(/(?:\$\{BASE\}|\$\{base\}|clientesVip\.elMes\.cruce)\.([\w.]+)`/g)) {
      const clave = m[1].replace(/\.$/, '')
      assert.ok(k.some((x) => x === clave || x.startsWith(`${clave}.`)), `${archivo}: ${clave}`)
    }
  }
  // La aproximación, en una línea, como pide la tarjeta; y nada fijo en castellano en el componente.
  const el = leer('components/clientes-vip/CruceVip.tsx')
  assert.ok(el.includes('.aproximacion`'))
  for (const fijo of ['La movió', 'De dónde sale', 'Cómo se calcula', 'Sin número']) assert.ok(!el.includes(fijo), fijo)
})

prueba('El mes dibuja el cruce, y la API lo pide al servidor', () => {
  const el = leer('components/clientes-vip/ElMes.tsx')
  assert.ok(el.includes('<CruceVip mes={cual} ocultas={ocultas} t={t} idioma={idioma} />'))
  assert.ok(leer('lib/api.ts').includes('api.get<CruceVip>("/ecosistema/cruce", { params: { mes }'))
})

// ---------------------------------------------------------------------------
// La etapa 3 (#59): las frases en «¿Qué lo explica?» (inventadas)
// ---------------------------------------------------------------------------

function frase(tipo: FraseDelCruce['tipo'], x: Partial<FraseDelCruce> = {}): FraseDelCruce {
  return { tipo, texto: `Una frase ${tipo}`, de_donde: 'De algún lado', seccion: null, acciones: [], veredicto: null, ...x }
}

prueba('las frases son las del servidor; con uno de antes, el motivo si no hay cruce', () => {
  const frases = [frase('el_mes'), frase('seccion', { seccion: 'Frescos', veredicto: 'abajo' })]
  assert.deepEqual(frasesDelCruce({ ...CRUCE, frases }), frases)
  // Un servidor de antes (sin `frases`): con cruce, ninguna; sin cruce, el motivo que manda.
  assert.deepEqual(frasesDelCruce({ ...CRUCE, frases: undefined }), [])
  const sin = frasesDelCruce({ ...CRUCE, frases: undefined, disponible: false, motivo: 'Todavía no está cargada la venta VIP de marzo 2031.' })
  assert.deepEqual(sin.map((f) => [f.tipo, f.texto, f.veredicto]), [['sin_datos', 'Todavía no está cargada la venta VIP de marzo 2031.', null]])
  assert.deepEqual(frasesDelCruce(null), [])
  assert.ok(FRASES_A_LA_VISTA >= 3 && FRASES_A_LA_VISTA <= 6)
})

prueba('el chip de cada frase dice qué es y lleva el color de su veredicto', () => {
  assert.deepEqual(etiquetaDeLaFrase(frase('seccion', { seccion: 'Frescos', veredicto: 'abajo' })), { texto: 'Frescos', matiz: 'rojo' })
  assert.deepEqual(etiquetaDeLaFrase(frase('accion', { veredicto: 'arriba' })), { texto: 'Acción', matiz: 'verde' })
  assert.deepEqual(etiquetaDeLaFrase(frase('no_se_repitio', { veredicto: 'parejo' })), { texto: 'No se repitió', matiz: 'gris' })
  assert.deepEqual(etiquetaDeLaFrase(frase('el_mes')), { texto: 'El mes', matiz: 'gris' })
  // Cada tipo que manda el servidor tiene su nombre (no la clave).
  for (const tipo of TIPOS_DE_FRASE) assert.ok(!etiquetaDeLaFrase(frase(tipo)).texto.includes('_'), tipo)
})

prueba('«¿Qué lo explica?» muestra las acciones del mes, y no con el filtro', () => {
  const pagina = leer('app/(dashboard)/clientes-vip/que-lo-explica/page.tsx')
  assert.ok(pagina.includes('acciones={<AccionesDelMes mes={g.mes} filtro={filtro} />}'))
  assert.ok(leer('components/clientes-vip/Gestion.tsx').includes('{acciones}'))
  const el = leer('components/clientes-vip/AccionesDelMes.tsx')
  assert.ok(el.includes('usePedidoDelCruce(mes, t)') && el.includes('frasesDelCruce(d)'))
  assert.ok(el.includes('<NoSeFiltra') && el.includes('esVacio(filtro)'))
  assert.ok(el.includes('{f.de_donde}') && el.includes('{d.aproximacion}'))
})

console.log(`El cruce con lo que compraron los VIP: ${pasaron} pruebas en verde`)
