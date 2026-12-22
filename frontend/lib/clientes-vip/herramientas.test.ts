// Pruebas de las herramientas de Clientes VIP (22/12/2026): npm run test:clientes-vip
// La herramienta en la URL, el filtro y el mes que viajan de una a otra, «Comparar» en la búsqueda, los links viejos
// con ancla, las líneas de estado de la entrada y lo guardado por clave. Todos los nombres y números son inventados.
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import {
  ANCLAS_VIEJAS, HERRAMIENTAS, MAX_GUARDADAS, RAIZ, USAN_LA_EXPLICACION, claveDeLaComparacion, claveDeLaLista,
  comparaAbierto, conComparar, deAnclaVieja, guardarRespuesta, herramientaDeLaRuta, lineasDeEstado, linkA, rutaDe,
  type LoQueYaLlego,
} from './herramientas'
import { SIN_FILTRO, leerFiltro, nuevaBusqueda, type Traducir } from './filtro'
import type { AccionesVip } from './acciones'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

type Nodo = { [k: string]: Nodo | string }
const leer = (idioma: string) => JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as Nodo
const traductor = (idioma: string): Traducir => {
  const raiz = leer(idioma)
  return (clave, valores = {}) => {
    const x = clave.split('.').reduce<Nodo | string | undefined>((n, k) => (typeof n === 'object' ? n[k] : undefined), raiz)
    assert.equal(typeof x, 'string', `${idioma}: falta ${clave}`)
    return String(x).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(valores[k]))
  }
}
const [es, en, pt] = ['es', 'en', 'pt'].map(traductor)
const llano = (x: string | null) => (x ?? '').replace(/ /g, ' ')

prueba('cada herramienta tiene su ruta, y cada ruta dice qué herramienta es', () => {
  assert.equal(rutaDe('resumen'), '/clientes-vip')
  assert.equal(rutaDe('que-hacer'), '/clientes-vip/que-hacer')
  for (const h of HERRAMIENTAS) assert.equal(herramientaDeLaRuta(rutaDe(h)), h)
  assert.equal(herramientaDeLaRuta('/clientes-vip/'), 'resumen')
  assert.equal(herramientaDeLaRuta('/clientes-vip/acciones?canal=ecommerce#x'), 'acciones')
  // Lo que no es una herramienta (ni «resumen» como sub-ruta, que es la entrada) no se confunde.
  assert.equal(herramientaDeLaRuta('/clientes-vip/resumen'), null)
  assert.equal(herramientaDeLaRuta('/clientes-vip/otra'), null)
  assert.equal(herramientaDeLaRuta('/clientes-vipx'), null)
  assert.equal(herramientaDeLaRuta('/calendario'), null)
  assert.equal(herramientaDeLaRuta(null), null)
})

prueba('cada herramienta tiene su página y su nombre en los tres idiomas (y el nombre entra en el celular)', () => {
  for (const h of HERRAMIENTAS) {
    const pagina = h === 'resumen' ? 'page.tsx' : `${h}/page.tsx`
    assert.ok(existsSync(join(process.cwd(), 'app/(dashboard)/clientes-vip', pagina)), pagina)
    for (const t of [es, en, pt]) {
      // La grilla del celular es de 4 columnas (unos 85 px): nada de nombres largos.
      assert.ok(t(`clientesVip.herramientas.nombre.${h}`).length <= 12, h)
      if (h !== 'resumen') assert.ok(t(`clientesVip.herramientas.paraQue.${h}`).length > 20, h)
    }
  }
  // Ninguna página de más (una sub-ruta sin herramienta quedaría fuera de la navegación).
  const carpetas = readdirSync(join(process.cwd(), 'app/(dashboard)/clientes-vip'), { withFileTypes: true })
    .filter((d) => d.isDirectory()).map((d) => d.name).sort()
  assert.deepEqual(carpetas, HERRAMIENTAS.filter((h) => h !== 'resumen').slice().sort())
  assert.equal(RAIZ, '/clientes-vip')
})

prueba('el link a otra herramienta lleva el mes, el filtro y el grupo B: el filtro es uno solo para todas', () => {
  const busqueda = 'mes=2026-10&canal=ecommerce&quintil=5&vs=1&vs_canal=salon'
  assert.equal(linkA('clientes', busqueda), `/clientes-vip/clientes?${busqueda}`)
  assert.equal(linkA('resumen', `?${busqueda}`), `/clientes-vip?${busqueda}`)
  // Al llegar, el filtro que se lee es el mismo (A y B).
  const llegada = new URLSearchParams(linkA('perfil', busqueda).split('?')[1])
  assert.deepEqual(leerFiltro(llegada), leerFiltro(new URLSearchParams(busqueda)))
  assert.deepEqual(leerFiltro(llegada, 'vs_'), { ...SIN_FILTRO, canal: 'salon' })
  // Sin filtro, sin «?».
  assert.equal(linkA('datos', ''), '/clientes-vip/datos')
  // Con la parte de adentro.
  assert.equal(linkA('analisis', 'canal=salon', 'que-lo-explica'), '/clientes-vip/analisis?canal=salon#que-lo-explica')
  // La ventana de Comparar no viaja de una herramienta a otra.
  assert.equal(linkA('acciones', 'canal=salon&comparar=1'), '/clientes-vip/acciones?canal=salon')
})

prueba('cambiar el filtro en una herramienta y pasar a otra: el filtro nuevo llega (y «comparar» se respeta)', () => {
  // Lo que hace el proveedor: cambiar el filtro es nuevaBusqueda sobre la búsqueda de ahora; cambiar de herramienta,
  // linkA con esa búsqueda.
  const enClientes = nuevaBusqueda('mes=2026-11&canal=ecommerce', { a: { ...SIN_FILTRO, canal: 'ecommerce', estado: 'en_riesgo' } })
  assert.equal(enClientes, 'mes=2026-11&canal=ecommerce&estado=en_riesgo')
  assert.equal(linkA('analisis', enClientes), '/clientes-vip/analisis?mes=2026-11&canal=ecommerce&estado=en_riesgo')
  // Cambiar el grupo B con la ventana abierta la deja abierta (comparar=1 no es del filtro: queda).
  const conB = nuevaBusqueda('canal=ecommerce&comparar=1', { b: { ...SIN_FILTRO, tipo: 'frescos' } })
  assert.ok(comparaAbierto(new URLSearchParams(conB)))
  assert.equal(new URLSearchParams(conB).get('vs_tipo'), 'frescos')
})

prueba('«Comparar» queda en la URL: se abre y se cierra sin tocar el mes, el filtro ni el grupo B', () => {
  const b = 'mes=2026-10&canal=ecommerce&vs=1&vs_canal=salon'
  const abierta = conComparar(b, true)
  assert.equal(abierta, `${b}&comparar=1`)
  assert.ok(comparaAbierto(new URLSearchParams(abierta)))
  assert.equal(conComparar(abierta, false), b)
  assert.equal(conComparar(`?${abierta}`, false), b)
  assert.ok(!comparaAbierto(new URLSearchParams(b)))
  // Abrirla dos veces no la duplica.
  assert.equal(conComparar(abierta, true), abierta)
  // Solo «1» abre (un link roto no abre la ventana).
  assert.ok(!comparaAbierto(new URLSearchParams('comparar=si')))
})

prueba('los links viejos con ancla llevan a la herramienta que corresponde, con su mes y su filtro', () => {
  const b = '?mes=2026-10&canal=ecommerce'
  assert.equal(deAnclaVieja('#acciones', b), '/clientes-vip/acciones?mes=2026-10&canal=ecommerce')
  assert.equal(deAnclaVieja('#que-hacemos', b), '/clientes-vip/que-hacer?mes=2026-10&canal=ecommerce')
  assert.equal(deAnclaVieja('#como-nos-fue', b), '/clientes-vip/analisis?mes=2026-10&canal=ecommerce#como-nos-fue')
  assert.equal(deAnclaVieja('#que-lo-explica', ''), '/clientes-vip/analisis#que-lo-explica')
  assert.equal(deAnclaVieja('#perfil', ''), '/clientes-vip/perfil')
  assert.equal(deAnclaVieja('#comparar', b), '/clientes-vip/perfil?mes=2026-10&canal=ecommerce&comparar=1')
  assert.equal(deAnclaVieja('#detalle-clientes', ''), '/clientes-vip/clientes')
  assert.equal(deAnclaVieja('#detalle-informe', ''), '/clientes-vip/analisis#detalle-informe')
  assert.equal(deAnclaVieja('#detalle-calidad', ''), '/clientes-vip/datos#calidad')
  assert.equal(deAnclaVieja('#detalle-microsegmentos', ''), '/clientes-vip/perfil#microsegmentos')
  // Las del Resumen, sin ancla o una que no existe: se queda en la entrada.
  assert.equal(deAnclaVieja('#resumen', b), null)
  assert.equal(deAnclaVieja('#filtro-general', b), null)
  assert.equal(deAnclaVieja('', b), null)
  assert.equal(deAnclaVieja('#cualquiera', b), null)
  // Cada ancla de la página de antes tiene destino (las 8 partes y los 7 desplegables del Detalle).
  const antes = ['resumen', 'como-nos-fue', 'que-lo-explica', 'que-hacemos', 'acciones', 'comparar', 'perfil', 'detalle',
    'detalle-sucursales', 'detalle-donde', 'detalle-indicadores', 'detalle-microsegmentos', 'detalle-clientes',
    'detalle-informe', 'detalle-definiciones', 'detalle-calidad', 'filtro-general']
  for (const a of antes) assert.ok(ANCLAS_VIEJAS[a], a)
})

prueba('ningún link de Clientes VIP apunta a un ancla que ya no está en la misma herramienta', () => {
  // Los href="#…" que quedan son de la misma herramienta: el filtro (en el marco, en todas) y el Perfil (en Perfil).
  const archivos = [
    ...['Acciones', 'CompararGrupos', 'Explicacion', 'FiltroGeneral', 'Gestion', 'ListaClientes', 'MarcoVip', 'Perfil', 'Piezas']
      .map((n) => `components/clientes-vip/${n}.tsx`),
    ...HERRAMIENTAS.map((h) => `app/(dashboard)/clientes-vip/${h === 'resumen' ? '' : `${h}/`}page.tsx`),
  ]
  const permitidos: Record<string, string[]> = {
    'components/clientes-vip/MarcoVip.tsx': ['filtro-general'],
    'app/(dashboard)/clientes-vip/perfil/page.tsx': ['perfil'],
  }
  for (const a of archivos) {
    const texto = readFileSync(join(process.cwd(), a), 'utf8')
    const anclas = [...texto.matchAll(/href="#([\w-]+)"/g)].map((m) => m[1])
    assert.deepEqual(anclas, permitidos[a] ?? [], a)
    // Tampoco se abre un desplegable del Detalle de otra herramienta.
    assert.ok(!/abrir\("detalle-clientes"/.test(texto), a)
  }
})

prueba('la etapa 2 se pide recién en las herramientas que la usan', () => {
  assert.deepEqual([...USAN_LA_EXPLICACION].sort(), ['analisis', 'datos', 'perfil', 'que-hacer'])
  assert.ok(!USAN_LA_EXPLICACION.has('resumen') && !USAN_LA_EXPLICACION.has('clientes') && !USAN_LA_EXPLICACION.has('acciones'))
})

const accion = (estado: 'esperando' | 'medida' | 'anulada', id: number) => ({ id, estado }) as unknown as AccionesVip['acciones'][number]
const base: LoQueYaLlego = {
  gestion: {
    mes: '2026-11', anterior: '2025-11', ultimo_mes: '2026-11', resumen: { venta: { ahora: 32_200_000, variacion: 8.6 } },
    grupos: [{ clientes: 400, falta: null }, { clientes: 0, falta: null }, { clientes: null, falta: 'falta Valentina' }, { clientes: 12, falta: null }],
    expuestos: new Array(25).fill(0), calidad: { avisos: [1] }, filtro: null,
  },
  acciones: { preparando: false, acciones: [accion('esperando', 1), accion('esperando', 2), accion('medida', 3), accion('anulada', 4)],
    rendimiento: { todas: null, por_tipo: {}, medidas: 1 }, regla: '', hay_para_medir: false },
  tablero: { clientes: 2_400, cargas: [1, 2, 3, 4, 5], ultimo_mes: '2026-11' },
  grupo: null,
  hayFiltro: false,
}

prueba('las líneas de estado de la entrada salen de lo que ya llegó', () => {
  const l = lineasDeEstado(es, 'es', base)
  assert.equal(llano(l['analisis']), 'Noviembre 2026: $ 32,2 M, 8,6% más que en noviembre 2025')
  assert.equal(l['que-hacer'], '2 grupos para accionar · 25 clientes con venta expuesta')
  assert.equal(l['acciones'], '2 esperando · 1 medida · 1 anulada')
  assert.equal(l['perfil'], 'Los 2.400 clientes VIP')
  assert.equal(l['clientes'], '2.400 clientes · los 10 con más venta expuesta')
  assert.equal(l['datos'], 'Datos hasta noviembre 2026 · 1 aviso · 5 cargas')
  // En inglés y en portugués, con sus palabras.
  assert.equal(lineasDeEstado(en, 'en', base)['acciones'], '2 waiting · 1 measured · 1 cancelled')
  assert.equal(lineasDeEstado(pt, 'pt', base)['datos'], 'Dados até novembro de 2026 · 1 aviso · 5 cargas')
})

prueba('sin lo que arma una línea, la tarjeta va sin línea (nada inventado); con filtro, los del grupo', () => {
  const nada = lineasDeEstado(es, 'es', { gestion: null, acciones: null, tablero: null, grupo: null, hayFiltro: false })
  assert.deepEqual(Object.values(nada), [null, null, null, null, null, null])
  // Con filtro pero sin el grupo todavía: no se dice el total de todos como si fuera del grupo.
  const esperando = lineasDeEstado(es, 'es', { ...base, hayFiltro: true, grupo: null })
  assert.equal(esperando['perfil'], null)
  assert.equal(esperando['clientes'], null)
  const grupo = { clave: 'canal=ecommerce', texto: 'Ecommerce', mes_del_perfil: '2026-11', clientes: 312, de: 2_400, sobre: '' }
  const conGrupo = lineasDeEstado(es, 'es', { ...base, hayFiltro: true, grupo })
  assert.equal(conGrupo['perfil'], 'Los 312 del grupo')
  assert.equal(conGrupo['clientes'], '312 clientes · los 10 con más venta expuesta')
  // La venta que baja, sin variación y las acciones de los otros estados.
  const g = base.gestion!
  assert.equal(llano(lineasDeEstado(es, 'es', { ...base, gestion: { ...g, resumen: { venta: { ahora: 900_000, variacion: -3.25 } } } })['analisis']),
    'Noviembre 2026: $ 900.000, 3,3% menos que en noviembre 2025')
  assert.equal(llano(lineasDeEstado(es, 'es', { ...base, gestion: { ...g, resumen: { venta: { ahora: 900_000, variacion: null } } } })['analisis']),
    'Noviembre 2026: $ 900.000')
  assert.equal(lineasDeEstado(es, 'es', { ...base, acciones: { ...base.acciones!, acciones: [] } })['acciones'], 'Ninguna registrada todavía')
  assert.equal(lineasDeEstado(es, 'es', { ...base, acciones: { ...base.acciones!, preparando: true } })['acciones'], 'Se está preparando')
  assert.equal(lineasDeEstado(es, 'es', { ...base, gestion: { ...g, calidad: { avisos: [] } } })['datos'], 'Datos hasta noviembre 2026 · sin avisos · 5 cargas')
})

prueba('lo guardado por clave: abrir dos veces lo mismo es un solo pedido, y se guardan hasta 20', () => {
  let m: ReadonlyMap<string, number> = new Map()
  for (let i = 0; i < MAX_GUARDADAS + 5; i++) m = guardarRespuesta(m, `k${i}`, i)
  assert.equal(m.size, MAX_GUARDADAS)
  assert.ok(!m.has('k0') && m.has(`k${MAX_GUARDADAS + 4}`))
  // Volver a guardar una la pasa a la más nueva (no se va primero).
  m = guardarRespuesta(m, 'k5', 55)
  m = guardarRespuesta(m, 'nueva', 1)
  assert.ok(m.has('k5') && !m.has('k6'))
  assert.equal(m.get('k5'), 55)
  // No cambia el mapa de antes (es estado de React).
  const antes = new Map([['a', 1]])
  guardarRespuesta(antes, 'b', 2)
  assert.deepEqual([...antes.keys()], ['a'])
  // Las claves: cambian con lo que cambia el pedido, no con otra cosa.
  const lista = { filtro: 'canal=ecommerce', buscar: '', orden: 'riesgo', mes: null, pagina: 1, version: 0 }
  assert.equal(claveDeLaLista(lista), claveDeLaLista({ ...lista }))
  assert.notEqual(claveDeLaLista(lista), claveDeLaLista({ ...lista, pagina: 2 }))
  assert.notEqual(claveDeLaLista(lista), claveDeLaLista({ ...lista, version: 1 }))
  assert.notEqual(claveDeLaLista(lista), claveDeLaLista({ ...lista, mes: '2026-10' }))
  assert.equal(claveDeLaComparacion(null, 'canal=ecommerce', 'canal=salon', 0), '|canal=ecommerce|canal=salon|0')
  assert.notEqual(claveDeLaComparacion('2026-10', 'a', 'b', 0), claveDeLaComparacion('2026-10', 'a', 'c', 0))
})

prueba('lo que cambia solo la búsqueda va por la historia del navegador (router.replace no la cambiaba tras abrir un link)', () => {
  // Prueba en la plataforma del 22/12/2026: abriendo /clientes-vip?canal=ecommerce, router.replace con otro filtro dejaba
  // la URL como estaba (y el filtro no cambiaba). window.history.replaceState/pushState sí (Next lo sincroniza).
  const p = readFileSync(join(process.cwd(), 'components/clientes-vip/ProveedorVip.tsx'), 'utf8')
  assert.ok(!p.includes('router.replace('))
  assert.ok(p.includes('window.history.replaceState(null, "", busqueda ?') && p.includes('window.history.pushState(null, "", `${pathname}?${conComparar('))
})

prueba('el layout envuelve todo en Suspense (useSearchParams) y la navegación marca la herramienta actual', () => {
  const layout = readFileSync(join(process.cwd(), 'app/(dashboard)/clientes-vip/layout.tsx'), 'utf8')
  assert.ok(/<Suspense[\s\S]*<ProveedorVip>[\s\S]*<MarcoVip>/.test(layout))
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  const enlace = readFileSync(join(process.cwd(), 'components/clientes-vip/EnlaceVip.tsx'), 'utf8')
  assert.ok(enlace.includes('aria-current={actual ? "page" : undefined}'))
  // En el celular, la grilla de 4 (las siete a la vista) y 44 px para tocar; nada de scroll de costado.
  assert.ok(marco.includes('grid grid-cols-4') && marco.includes('min-h-[44px]') && !marco.includes('overflow-x-auto'))
  // Sin desenfoque detrás de la barra (Lucía).
  assert.ok(!marco.includes('backdrop-blur'))
})

console.log(`herramientas: ${pasaron} pruebas OK`)
