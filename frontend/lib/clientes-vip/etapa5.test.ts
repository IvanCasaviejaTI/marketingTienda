// Pruebas de la etapa 5 de Clientes VIP en la pantalla (23/12/2026): npm run test:clientes-vip
// Lo puro de lib/clientes-vip/etapa5.ts (las claves de lo guardado, «menos de 10 clientes», la confianza, la matriz
// como lista, la cascada, cada día, el cierre del año y las líneas de la entrada) y lo que se lee de los archivos: las
// dos herramientas nuevas en la URL y en el menú, cada una pide solo lo suyo (y la entrada nada), los «Acá va» de cada
// cuadro y los textos en es, en y pt. Todos los números y nombres son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  EFECTOS_DEL_MARGEN, MIRADAS_SIN_VERLO, POCOS, TIPOS_DE_OFERTA, articulosDelMargen, cascada, claveE5, columnasDeLaPrevia,
  comoTomarElError, diaCorto, esChico, esGrupoChico, estadoDeLaCarga, fechaConDia, lineasDeEstadoE5, mandaEn, matrizALista,
  montoOChico, nivelDeConfianza, ocultaEnCelular, pareceDeCostos, pasoDelTrabajo, plataEntera, serieDelCierre, serieDiaria, tituloDelAcaVa,
  yaPasaElTecho, type DiasVip, type EscenariosVip, type EstadosVip, type OfertasVip,
} from './etapa5'
import {
  DE_LA_GRILLA, FUERA_DE_LA_PANTALLA, HERRAMIENTAS, HERRAMIENTAS_DEL_MENU, PARTES, herramientaDeLaRuta, lineasDeEstado, rutaDe,
} from './herramientas'
import { fuenteDelMargen } from './gestion'
import type { Traducir } from './filtro'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

type Nodo = { [k: string]: Nodo | string }
const leerJson = (idioma: string) => JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as Nodo
const buscarExacta = (raiz: Nodo, clave: string) => clave.split('.').reduce<Nodo | string | undefined>((n, k) => (typeof n === 'object' ? n[k] : undefined), raiz)
/** Una clave o, si va con plural (_one y _other, como i18next), la de «other». */
const buscar = (raiz: Nodo, clave: string) => buscarExacta(raiz, clave) ?? (typeof buscarExacta(raiz, `${clave}_one`) === 'string' ? buscarExacta(raiz, `${clave}_other`) : undefined)
const traductor = (idioma: string): Traducir => {
  const raiz = leerJson(idioma)
  return (clave, valores = {}) => {
    const n = valores.count
    const x = typeof n === 'number' && typeof buscarExacta(raiz, `${clave}_one`) === 'string'
      ? buscarExacta(raiz, `${clave}_${n === 1 ? 'one' : 'other'}`) : buscar(raiz, clave)
    assert.equal(typeof x, 'string', `${idioma}: falta ${clave}`)
    return String(x).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(valores[k]))
  }
}
const [es, en, pt] = ['es', 'en', 'pt'].map(traductor)
const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
const numero = (n: number) => String(Math.round(n))

prueba('las dos herramientas nuevas tienen su ruta, su lugar en el menú (en el orden de la pregunta) y sus partes', () => {
  assert.deepEqual([...HERRAMIENTAS], ['resumen', 'analisis', 'que-lo-explica', 'el-mes', 'dias', 'que-hacer', 'oportunidades', 'acciones', 'perfil',
    'clientes', 'seleccion', 'loyalty', 'datos'])
  assert.equal(rutaDe('dias'), '/clientes-vip/dias')
  assert.equal(herramientaDeLaRuta('/clientes-vip/oportunidades?quintil=5#donde-crecer'), 'oportunidades')
  assert.deepEqual(PARTES.dias, ['dia-de-la-semana', 'dia-del-mes', 'canal', 'cada-dia'])
  assert.deepEqual(PARTES.oportunidades, ['que-ofrecer', 'donde-crecer', 'primera-compra'])
  assert.deepEqual(PARTES.perfil, ['perfil', 'como-se-mueven', 'microsegmentos'])
  // Cada parte existe con su id donde se dibuja, y tiene su nombre en los tres idiomas.
  const donde: Record<string, string> = {
    dias: leer('components/clientes-vip/DiasYCanal.tsx'),
    oportunidades: leer('components/clientes-vip/Oportunidades.tsx'),
  }
  for (const [h, texto] of Object.entries(donde)) {
    for (const p of PARTES[h as keyof typeof PARTES]!) {
      assert.ok(texto.includes(`id="${p}"`), `${h}: ${p}`)
      for (const t of [es, en, pt]) assert.ok(t(`clientesVip.herramientas.partes.${p}`).length > 3, p)
    }
  }
  // Desde el 28/12/2026 las herramientas están en el menú lateral (HERRAMIENTAS_DEL_MENU) y Oportunidades tiene su
  // página; Días y canal, «Cómo se mueven» y los microsegmentos siguen fuera de la pantalla (sus componentes quedan): la
  // ruta de Días y canal lleva a ¿Cómo nos fue?.
  const marco = leer('components/clientes-vip/MarcoVip.tsx')
  assert.ok(marco.includes('HERRAMIENTAS_DEL_MENU.map(') && !marco.includes('pestanasQueEntran('))
  assert.ok((HERRAMIENTAS_DEL_MENU as readonly string[]).includes('oportunidades') && !(HERRAMIENTAS_DEL_MENU as readonly string[]).includes('dias'))
  assert.equal(FUERA_DE_LA_PANTALLA.dias, 'analisis')
  assert.ok(leer('app/(dashboard)/clientes-vip/oportunidades/page.tsx').includes('<Oportunidades />'))
  assert.ok(leer('app/(dashboard)/clientes-vip/dias/page.tsx').includes('<HaciaLaPagina h="dias" />'))
  for (const h of HERRAMIENTAS_DEL_MENU) {
    const pagina = leer(`app/(dashboard)/clientes-vip/${h === 'resumen' ? '' : `${h}/`}page.tsx`)
    assert.ok(!pagina.includes('<DiasYCanal') && !pagina.includes('<EstadosMesAMes'), h)
  }
  assert.ok(DE_LA_GRILLA.includes('dias') && DE_LA_GRILLA.includes('oportunidades'))
})

prueba('las claves de lo guardado: cambian con el mes, el filtro, lo de más y la vuelta', () => {
  const a = claveE5('ofertas', { mes: '2026-10', filtro: 'quintil=5', version: '0.0' })
  assert.equal(a, claveE5('ofertas', { mes: '2026-10', filtro: 'quintil=5', version: '0.0' }))
  assert.notEqual(a, claveE5('ofertas', { mes: '2026-09', filtro: 'quintil=5', version: '0.0' }))
  assert.notEqual(a, claveE5('ofertas', { mes: '2026-10', filtro: '', version: '0.0' }))
  assert.notEqual(a, claveE5('ofertas', { mes: '2026-10', filtro: 'quintil=5', version: '1.0' }))
  assert.notEqual(a, claveE5('oportunidades', { mes: '2026-10', filtro: 'quintil=5', version: '0.0' }))
  assert.notEqual(claveE5('escenarios', { extra: 100, version: 0 }), claveE5('escenarios', { extra: '', version: 0 }))
})

prueba('menos de 10 clientes: sin monto (nunca 0 ni una raya), con y sin filtro', () => {
  assert.equal(montoOChico(12_345, { pocos_clientes: true }), null)
  assert.equal(montoOChico(null, { pocos_clientes: true }), null)
  assert.equal(montoOChico(0, {}), 0)
  assert.equal(montoOChico(500, null), 500)
  assert.equal(montoOChico(Number.NaN), null)
  assert.ok(esChico({ pocos_clientes: true }) && esChico({ grupo_chico: true }) && !esChico({}) && !esChico(null))
  assert.ok(esGrupoChico({ grupo_chico: true, aviso: 'x', clientes: 8 }) && !esGrupoChico({ clientes: 400 }))
  assert.equal(POCOS, 10)
  for (const t of [es, en, pt]) assert.ok(t('clientesVip.etapa5.menosDe10').includes('10'))
})

prueba('cómo se toma un pedido que falló: 503 espera (sin rojo, vuelve solo), 409 y 404 se explican, lo demás es error', () => {
  assert.deepEqual(comoTomarElError(503), { espera: true, explicacion: false })
  assert.deepEqual(comoTomarElError(409), { espera: false, explicacion: true })
  assert.deepEqual(comoTomarElError(404), { espera: false, explicacion: true })
  assert.deepEqual(comoTomarElError(500), { espera: false, explicacion: false })
  assert.deepEqual(comoTomarElError(null), { espera: false, explicacion: false })
})

prueba('el «Acá va» del servidor: el título sin el «Acá va:» del principio (la marca ya lo dice)', () => {
  assert.equal(tituloDelAcaVa('Acá va: cuánto gastan afuera.'), 'Cuánto gastan afuera.')
  assert.equal(tituloDelAcaVa('La venta de cada día.'), 'La venta de cada día.')
})

prueba('la confianza: Alta desde 40%, Media desde 20%, Baja abajo; sin medir no tiene nivel', () => {
  assert.equal(nivelDeConfianza(0.4), 'Alta')
  assert.equal(nivelDeConfianza(0.3999), 'Media')
  assert.equal(nivelDeConfianza(0.2), 'Media')
  assert.equal(nivelDeConfianza(0.19), 'Baja')
  assert.equal(nivelDeConfianza(null), null)
  assert.equal(nivelDeConfianza(undefined), null)
  for (const t of [es, en, pt]) for (const n of ['Alta', 'Media', 'Baja']) assert.ok(t(`clientesVip.ofertas.nivel.${n}`))
})

const ESTADOS: Pick<EstadosVip, 'filas' | 'columnas' | 'matriz'> = {
  filas: ['Creciendo', 'Estable', 'Nuevo', 'Bajando', 'En riesgo', 'Perdido', 'Entró a la lista'],
  columnas: ['Creciendo', 'Estable', 'Nuevo', 'Bajando', 'En riesgo', 'Perdido', 'Salió de la lista'],
  matriz: {
    clientes: [[60, 25, 0, 12, 3, 0, 0], [10, 70, 0, 15, 0, 0, 5], [0, 0, 0, 0, 0, 0, 0], [8, 20, 0, 50, 9, 2, 1],
               [1, 2, 0, 4, 9, 3, 0], [0, 0, 0, 0, 0, 30, 2], [5, 4, 11, 0, 0, 0, 0]],
    delta_venta: [[-1000, -2000, 0, -3000, null, 0, 0], [500, 800, 0, -900, 0, 0, -400], [0, 0, 0, 0, 0, 0, 0],
                  [null, 300, 0, -100, null, null, null], [null, null, 0, null, null, null, 0], [0, 0, 0, 0, 0, 0, null],
                  [null, null, 900, 0, 0, 0, 0]],
    en_el_mes: [], aviso: null,
  },
}

prueba('la matriz como lista (celular): «De Bajando pasaron a…», sin los ceros, y las celdas chicas sin Δ venta', () => {
  const l = matrizALista(ESTADOS, 3)
  assert.deepEqual(l.map((x) => x.destino), ['Creciendo', 'Estable', 'Bajando', 'En riesgo', 'Perdido', 'Salió de la lista'])
  const total = 8 + 20 + 50 + 9 + 2 + 1
  assert.equal(l.find((x) => x.destino === 'Bajando')!.parte, Math.round((1000 * 50) / total) / 10)
  const creciendo = l.find((x) => x.destino === 'Creciendo')!
  assert.ok(creciendo.chica && creciendo.deltaVenta === null)
  assert.equal(l.find((x) => x.destino === 'Estable')!.deltaVenta, 300)
  assert.deepEqual(matrizALista(ESTADOS, 2), [])
  // Con filtro no hay «Salió de la lista»: la última columna viene en 0 y no aparece.
  assert.ok(!matrizALista(ESTADOS, 6).some((x) => x.destino === 'Salió de la lista'))
})

prueba('la cascada del margen: del de antes al de ahora, sin los efectos en 0', () => {
  const c = cascada({ margen: 1_000, margen_antes: 1_200, efectos: [
    { efecto: 'precio', pesos: -300 }, { efecto: 'costo', pesos: 150 }, { efecto: 'volumen', pesos: 0 }, { efecto: 'mezcla', pesos: -50 }] })
  assert.deepEqual(c.map((e) => e.clave), ['antes', 'precio', 'costo', 'mezcla', 'ahora'])
  assert.equal(c[1].desde, 1_200)
  assert.equal(c[3].hasta, 1_000)
  assert.deepEqual(c.map((e) => e.tipo), ['base', 'resta', 'suma', 'resta', 'total'])
  for (const t of [es, en, pt]) for (const e of EFECTOS_DEL_MARGEN) { assert.ok(t(`clientesVip.margen.efecto.${e}`)); assert.ok(t(`clientesVip.margen.queEs.${e}`)) }
})

prueba('los artículos del margen y cada día se leen de sus columnas', () => {
  const a = articulosDelMargen(['sku', 'producto', 'categoria', 'efecto', 'precio_antes', 'precio', 'costo_antes', 'costo', 'unidades_antes', 'unidades'],
    [['X1', 'Arroz inventado', 'ALMACEN', -500, 70.5, 66, 50, 49, 100, 120]])
  assert.deepEqual(a[0], { sku: 'X1', producto: 'Arroz inventado', categoria: 'ALMACEN', efecto: -500, precioAntes: 70.5, precio: 66, costoAntes: 50, costo: 49 })
  const d = serieDiaria({ columnas: ['fecha', 'dia_semana', 'venta', 'compras', 'clientes', 'margen', 'base', 'contra_base_pct', 'eventos'],
    filas: [['2026-10-06', 1, 9000, 3, 3, 2000, 10_000, -10, ['Martes inventado']], ['2026-10-07', 2, 8000, 2, 2, 1500, null, null, []]], dias_sin_evento: 1 })
  assert.equal(d[0].dia, 6)
  assert.deepEqual(d[0].eventos, ['Martes inventado'])
  assert.equal(d[1].base, null)
  assert.deepEqual(serieDiaria(null), [])
})

prueba('el cierre del año: lo real, el enlace en el último mes y las dos bandas (la de con acciones, del rango del efecto)', () => {
  const e: Pick<EscenariosVip, 'meses' | 'acciones' | 'ultimo_mes'> = {
    ultimo_mes: '2026-10',
    meses: [
      { mes: '2026-09', real: 100, sin_acciones: 100, fuente: 'real' }, { mes: '2026-10', real: 110, sin_acciones: 110, fuente: 'real' },
      { mes: '2026-11', real: null, sin_acciones: 120, con_acciones: 125, fuente: 'x', distancia: 1, error_pct: 3, desde: 116, hasta: 124 },
      { mes: '2026-12', real: null, sin_acciones: 130, con_acciones: 135, fuente: 'x', distancia: 2, error_pct: 5, desde: 123, hasta: 137 },
    ],
    acciones: { medidas: 2, aviso: null, efecto_por_cliente_mes: 0.5, desde: 0.1, hasta: 0.9, clientes_por_mes: 10 },
  }
  const s = serieDelCierre(e)
  assert.deepEqual(s[0], { mes: '2026-09', real: 100, sin: null, con: null, banda: null, bandaCon: null })
  assert.deepEqual(s[1].banda, [110, 110])
  assert.equal(s[1].sin, 110)
  assert.deepEqual(s[2].banda, [116, 124])
  assert.deepEqual(s[2].bandaCon, [117, 133])
  // Sin acciones medidas: sin línea ni banda de «con acciones».
  const sin = serieDelCierre({ ...e, meses: e.meses.map((m) => ({ ...m, con_acciones: undefined })), acciones: { medidas: 0, aviso: 'x' } })
  assert.ok(sin.every((p) => p.con === null && p.bandaCon === null))
})

prueba('en qué meses manda una carga de costos', () => {
  assert.deepEqual(mandaEn({ id: 3, tipo: 'costos', meses: ['2026-09', '2026-10'], manda_en: null }, { '2026-09': 3, '2026-10': 5 }), ['2026-09'])
  assert.deepEqual(mandaEn({ id: 3, tipo: 'costos', meses: ['2026-09'], manda_en: ['2026-09'] }, {}), ['2026-09'])
  assert.deepEqual(mandaEn({ id: 4, tipo: 'billetera', meses: ['2026-10'], manda_en: null }, {}), [])
})

prueba('la entrada no pide nada: las líneas de las dos nuevas salen de lo guardado, y sin abrirlas van sin línea', () => {
  const nada = lineasDeEstadoE5(es, { dias: null, ofertas: null, oportunidades: null, numero })
  assert.deepEqual(nada, { dias: null, oportunidades: null })
  const fila = (dia: number, nombre: string, indice: number) => ({ dia, nombre, dias: 4, venta: 1, desde: null, hasta: null, indice, indice_desde: null, indice_hasta: null, compras: null, clientes: null, gasto_por_compra: null })
  const dias = { semana: { disponible: true, mes: { dias: 27, venta_por_dia: 1, filas: [fila(0, 'Lunes', 96), fila(5, 'Sábado', 131)] } } } as unknown as DiasVip
  const ofertas = { con_oferta: 192 } as unknown as OfertasVip
  const l = lineasDeEstadoE5(es, { dias, ofertas, oportunidades: null, numero })
  // En palabras, sin un número suelto (antes «Sábado (131)»).
  assert.equal(l.dias, 'El día que más vende: sábado, 31% arriba de un día promedio')
  assert.equal(l.oportunidades, '192 clientes con algo para ofrecerles')
  assert.ok(lineasDeEstadoE5(en, { dias, ofertas, oportunidades: null, numero }).oportunidades!.startsWith('192 customers'))
  assert.equal(lineasDeEstadoE5(pt, { dias: { semana: { disponible: false } } as unknown as DiasVip, ofertas: { grupo_chico: true, aviso: 'x', clientes: 5 }, oportunidades: null, numero }).oportunidades,
    'Grupo de menos de 10 clientes')
  // Y la entrada las pone en su tarjeta (lineasDeEstado las pasa tal cual).
  const todas = lineasDeEstado(es, 'es', { gestion: null, acciones: null, tablero: null, grupo: null, hayFiltro: false, etapa5: l })
  assert.equal(todas.dias, l.dias)
  assert.equal(todas.oportunidades, l.oportunidades)
  const grilla = leer('components/clientes-vip/GrillaDeHerramientas.tsx')
  assert.ok(grilla.includes('useLineasE5()') && !grilla.includes('clientesVipApi') && !grilla.includes('usePedidoE5'))
  assert.ok(!leer('app/(dashboard)/clientes-vip/page.tsx').includes('clientesVipApi'))
})

prueba('cada herramienta pide solo lo suyo al abrirse, una vez por clave, y el detalle recién cuando se toca', () => {
  const p = leer('components/clientes-vip/ProveedorVip.tsx')
  // Un pedido por clave: si ya está guardado o ya salió, no sale otra vez.
  assert.ok(p.includes('if (!clave || ultimo.current.e5.has(clave) || enCursoE5.has(clave)) return;'))
  const pedidos = (a: string) => [...leer(a).matchAll(/clientesVipApi\.(\w+)\(/g)].map((m) => m[1]).sort()
  assert.deepEqual(pedidos('components/clientes-vip/DiasYCanal.tsx'), ['dias'])
  assert.deepEqual(pedidos('components/clientes-vip/Oportunidades.tsx'), ['ofertas', 'ofertasLista', 'oportunidadCategoria', 'oportunidades'])
  assert.deepEqual(pedidos('components/clientes-vip/EstadosMesAMes.tsx'), ['estados'])
  assert.deepEqual(pedidos('components/clientes-vip/MargenPorArticulo.tsx'), ['margen'])
  assert.deepEqual(pedidos('components/clientes-vip/CierreDelAnio.tsx'), ['escenarios'])
  assert.deepEqual(pedidos('components/clientes-vip/CargasExternas.tsx'), ['anularExterno', 'externos'])
  // El detalle de una categoría, solo en su ventana; el CSV, solo al tocar el botón.
  const o = leer('components/clientes-vip/Oportunidades.tsx')
  assert.ok(o.indexOf('clientesVipApi.oportunidadCategoria(') > o.indexOf('export function VentanaDeLaCategoria'))
  assert.ok(o.indexOf('clientesVipApi.ofertasLista(') < o.indexOf('function QueOfrecer(') && o.includes('const bajar = async () =>'))
  // Qué hacer ya no pide /oportunidades: solo el link.
  const g = leer('components/clientes-vip/Gestion.tsx')
  assert.ok(!g.includes('clientesVipApi.oportunidades') && g.includes('<EnlaceVip a="oportunidades"'))
  // El cierre del año por escenarios salió de la pantalla (28/12/2026): ¿Qué podemos hacer? queda con el cierre de la
  // predicción, como el 22/12, y no pide /escenarios.
  const q = leer('app/(dashboard)/clientes-vip/que-hacer/page.tsx')
  assert.ok(q.includes('<QueHacemos ') && !q.includes('usePedidoEscenarios') && !q.includes('cierreDelServidor'))
  // /externos es solo para quien carga: sin el permiso, no se pide.
  assert.ok(leer('components/clientes-vip/CargasExternas.tsx').includes('usePedidoE5<ExternosVip>(carga ? k.externos : null'))
})

prueba('sin el dato, cada cuadro dice su «Acá va» (qué falta, quién lo pasa y cómo), con el botón para quien carga', () => {
  const d = leer('components/clientes-vip/DiasYCanal.tsx')
  for (const c of ['d.semana', 'd.dia_del_mes', 'd.diaria', 'cm', 'cs']) assert.ok(d.includes(`<AcaVaE5 a={${c}} modo="mes" />`), c)
  // El gasto estimado fuera de la tienda (la billetera) salió de Oportunidades: pedido de Fidelidad, 22/12/2026, punto 11.
  const o = leer('components/clientes-vip/Oportunidades.tsx')
  assert.ok(!o.includes('<AcaVaE5 a={o.billetera}') && !o.includes('<BilleteraCaja b={o.billetera} />'))
  const m = leer('components/clientes-vip/MargenPorArticulo.tsx')
  assert.ok(m.includes('<AcaVaE5 a={{ aca_va: c.aca_va') && m.includes('volverACargar'))
  const comun = leer('components/clientes-vip/Etapa5Comun.tsx')
  for (const k of ['etapa5.falta', 'etapa5.loPasa', 'etapa5.como']) assert.ok(comun.includes(`clientesVip.${k}`), k)
  assert.ok(comun.includes('if (!carga) return null;'), 'el botón de carga, solo con el permiso')
})

prueba('los textos de la etapa 5 están en es, en y pt (nada fijo en los componentes nuevos) y sin promociones', () => {
  const archivos = ['Etapa5Comun', 'DiasYCanal', 'Oportunidades', 'MargenPorArticulo', 'CierreDelAnio', 'EstadosMesAMes', 'CargasExternas',
    'CargarExterno', 'QueOfrecerle'].map((n) => `components/clientes-vip/${n}.tsx`)
  const raices = ['es', 'en', 'pt'].map(leerJson)
  for (const a of archivos) {
    for (const m of leer(a).matchAll(/"(clientesVip\.[\w.-]+)"/g)) {
      for (const r of raices) assert.equal(typeof buscar(r, m[1]), 'string', `${a}: falta ${m[1]}`)
    }
  }
  // Las familias que se arman con una variable.
  for (const t of [es, en, pt]) {
    for (const x of TIPOS_DE_OFERTA) t(`clientesVip.ofertas.tipo.${x}`)
    for (const x of ['costos', 'billetera_cliente', 'billetera_segmento']) { t(`clientesVip.externos.tipo.${x}`); t(`clientesVip.externos.columnas.${x}`) }
    for (const x of ['sinSku', 'skuRaro', 'mesIlegible', 'mesFuturo', 'costoNegativo', 'sinUnidades', 'sinCosto', 'clienteNoNumero', 'gastoNoNumero', 'dimensionRara', 'sinValor', 'filaVacia']) t(`clientesVip.externos.motivo.${x}`)
    for (const x of ['billetera', 'techo', 'compraDeMenos', 'puente', 'confianza', 'sinOferta', 'estados']) { t(`clientesVip.definiciones.${x}.nombre`); t(`clientesVip.definiciones.${x}.que`) }
    for (const x of ['mes', 'costos', 'billetera']) { t(`clientesVip.carga.que.${x}.nombre`); t(`clientesVip.carga.que.${x}.que`) }
    for (const x of ['archivo', 'costos', 'nada']) t(`clientesVip.margen.de.${x}`)
    for (const x of ['anio_anterior', 'mes_anterior']) t(`clientesVip.margen.${x}`)
  }
  // Ni una palabra de promociones en los textos nuevos, salvo para decir que no es una.
  const textos = (n: Nodo | string): string[] => (typeof n === 'string' ? [n] : Object.values(n).flatMap(textos))
  for (const r of raices) {
    for (const parte of ['etapa5', 'dias', 'margen', 'ofertas', 'oportunidades', 'cierre', 'estados', 'externos', 'ficha', 'definiciones']) {
      for (const x of textos(buscar(r, `clientesVip.${parte}`) as Nodo)) {
        assert.ok(!/promo/i.test(x) || /no es una promoción|not a promotion|não é uma promoção/i.test(x), x)
      }
    }
  }
  assert.ok(JSON.stringify(buscar(raices[0], 'clientesVip.ofertas')).includes('No es una promoción'))
})

prueba('después de una carga, lo de la etapa 5 espera al trabajo aparte y se vuelve a pedir solo cuando termina', () => {
  // La prueba de Fidelidad: después de cargar el costo, Análisis pedía /margen enseguida y quedaba con el bloque viejo.
  const corriendo = { estado: 'armandose', corrida: { estado: 'corriendo' } }
  const listo = { estado: 'al_dia', corrida: { estado: 'lista' } }
  assert.deepEqual(pasoDelTrabajo({ ...corriendo, vioCorriendo: false, miradas: 1, porUnaCarga: true }), { paso: 'seguir', corriendo: true })
  assert.equal(pasoDelTrabajo({ ...listo, vioCorriendo: true, miradas: 4, porUnaCarga: true }).paso, 'listo')
  // Recién pedido (todavía no se lo vio andar): se sigue mirando unas veces y después se vuelve a pedir igual.
  assert.equal(pasoDelTrabajo({ ...listo, vioCorriendo: false, miradas: 1, porUnaCarga: true }).paso, 'seguir')
  assert.equal(pasoDelTrabajo({ ...listo, vioCorriendo: false, miradas: MIRADAS_SIN_VERLO, porUnaCarga: true }).paso, 'listo')
  // Por un 409 que no se arregla solo (sin el detalle, fuera de los meses): si no hay nada armándose, no se pide sin fin.
  assert.equal(pasoDelTrabajo({ ...listo, vioCorriendo: false, miradas: 1, porUnaCarga: false }).paso, 'parar')
  assert.equal(pasoDelTrabajo({ estado: 'pendiente', corrida: null, vioCorriendo: false, miradas: 1, porUnaCarga: false }).paso, 'seguir')
  const p = leer('components/clientes-vip/ProveedorVip.tsx')
  // La vuelta de la etapa 5 lleva la del trabajo; el cierre, también la de las acciones.
  assert.ok(p.includes('const vueltaE5 = `${version}.${versionExterno}.${versionTrabajo}`;'))
  assert.ok(leer('components/clientes-vip/Etapa5Comun.tsx').includes('version: `${vueltaE5}.${versionAcciones}`'))
  // La carga del mes, la del costo y anular un costo miran el trabajo; un 409 «se está armando», también.
  assert.ok(p.includes('mirarDespuesDeUnaCarga();') && p.includes('if (!tipo || tipo.startsWith("costos")) mirarDespuesDeUnaCarga();'))
  assert.ok(p.includes('useEffect(() => { if (armandose) mirarElTrabajo(); }, [armandose, mirarElTrabajo]);'))
  assert.ok(leer('components/clientes-vip/CargasExternas.tsx').includes('despuesDeExterno(carga.tipo);'))
  assert.ok(leer('components/clientes-vip/MarcoVip.tsx').includes('<AvisoDelTrabajo />'))
  for (const t of [es, en, pt]) assert.ok(t('clientesVip.etapa5.armando').length > 20)
})

prueba('el «Acá va» del margen abre la carga que corresponde y el selector se ve igual', () => {
  const m = leer('components/clientes-vip/MargenPorArticulo.tsx')
  assert.ok(m.includes('modo={recargar.length ? "mes" : "costos"}'))
  // El selector va antes del «Acá va» (la otra comparación puede estar armada).
  const aca = m.indexOf('if (c && !c.disponible && c.aca_va) {')
  assert.ok(aca > 0 && m.indexOf('<SelectorContra', aca) < m.indexOf('<AcaVaE5', aca))
  // De dónde sale el margen, a la vista en la tarjeta (no solo en la ventana).
  assert.ok(m.includes('<FuenteDelMargen c={d.comparacion} />'))
  // En Datos los dos «Cargar archivo» abren la ventana con «¿Qué vas a cargar?» arriba (la del mes marcada); con
  // Clientes VIP vacío, directo al del mes.
  assert.ok(leer('components/clientes-vip/MarcoVip.tsx').includes('onClick={() => v.abrirCarga()}'))
  assert.ok(leer('components/clientes-vip/MarcoVip.tsx').includes('onClick={() => v.abrirCarga("mes")}'))
  // Una sola pregunta para las cargas de las dos etapas (el costo y el gasto total, con los de la etapa 6), y solo
  // mientras se elige el archivo: mientras sube el costo o el gasto total no se puede cambiar de carga.
  const c = leer('components/clientes-vip/CargarArchivo.tsx')
  assert.ok(c.includes('{enElegir && <div className="mb-5"><QueArchivoEs') && c.includes('"costos", "billetera", ...TIPOS_DE_ARCHIVO'))
  assert.ok(c.includes('<CargarExterno key={opcionDe(tipo)} modo={tipo} onOcupado={alOtraOcupada} onEnElegir={alOtraEnElegir}'))
  assert.ok(leer('components/clientes-vip/CargarExterno.tsx').includes('onEnElegir?.(paso.tipo === "elegir")'))
  assert.equal((c.match(/carga\.que\.titulo/g) ?? []).length, 2)    // el desplegable del celular y la de la notebook
})

prueba('los textos con número van con plural y las contracciones salen bien', () => {
  // «1 meses», «1 filas», «de el archivo», «de os custos» (la prueba y la revisión, 23/12/2026).
  assert.equal(es('clientesVip.cierre.realMas', { count: 1, real: '$ 1', n: 1 }), 'Lo vendido hasta hoy ($ 1) más 1 mes proyectado.')
  assert.equal(es('clientesVip.cierre.errorA', { count: 1, n: 1, pct: '3', probados: 9 }), 'a 1 mes ±3% (9 probados)')
  assert.equal(es('clientesVip.externos.noEntran', { count: 1, n: '1' }), '1 fila no entra:')
  assert.equal(en('clientesVip.externos.cargar', { count: 2, n: '2' }), 'Upload 2 rows')
  assert.equal(pt('clientesVip.ofertas.clientesN', { count: 1, n: '1' }), '1 cliente')
  for (const t of [es, en, pt]) {
    for (const k of ['cierre.realMas', 'cierre.errorA', 'cierre.errorASinMedir', 'externos.noEntran', 'externos.filas', 'externos.cargar',
      'externos.listoClientes', 'ofertas.clientesN', 'ofertas.sinMedirN', 'carga.lineasSinCosto', 'dias.delMes.sub', 'estados.pruebaSub']) {
      assert.notEqual(t(`clientesVip.${k}`, { count: 1, n: '1', meses: 1, real: '$ 1', pct: '1', probados: 1, periodos: 'x' }),
        t(`clientesVip.${k}`, { count: 2, n: '2', meses: 2, real: '$ 1', pct: '1', probados: 1, periodos: 'x' }).replace('2', '1'), k)
    }
  }
  const fuente = (t: Traducir, mes: string, comp: string) => t('clientesVip.margen.fuente', { mes: t(`clientesVip.margen.de.${mes}`), comparacion: t(`clientesVip.margen.de.${comp}`) })
  assert.equal(fuente(es, 'costos', 'archivo'), 'El margen del mes sale de los costos cargados; el de la comparación, del archivo del mes.')
  assert.ok(!/ de el | de os | de o /.test(fuente(pt, 'costos', 'archivo')) && fuente(pt, 'costos', 'archivo').includes('dos custos'))
  // Y cada vez que el código usa una de esas claves, le pasa el número (si no, i18next no elige el plural).
  const usos = ['CierreDelAnio', 'CargarExterno', 'CargasExternas', 'Oportunidades', 'DiasYCanal', 'EstadosMesAMes', 'CargarArchivo']
    .map((n) => leer(`components/clientes-vip/${n}.tsx`)).join('\n')
  for (const m of usos.matchAll(/t\("clientesVip\.(cierre\.realMas|cierre\.errorA|externos\.noEntran|externos\.filas|externos\.cargar|ofertas\.clientesN|ofertas\.sinMedirN|carga\.lineasSinCosto|dias\.delMes\.sub|estados\.pruebaSub)", \{([^}]*)\}/g)) {
    assert.ok(m[2].includes('count:'), `${m[1]} sin count`)
  }
})

prueba('lo que va en lugar de un monto dice por qué (menos de 10, sin dato o sin medir)', () => {
  const o = leer('components/clientes-vip/Oportunidades.tsx')
  // «Sin oferta» sin la prueba hacia atrás: «Sin medir»; la billetera sin coincidencias: «sin dato» y qué revisar.
  assert.ok(o.includes('const sinMedirTexto = o.sin_prueba || (o.sin_medir > 0 && o.sin_oferta === null) ? t("clientesVip.ofertas.sinMedir") : undefined;'))
  assert.ok(o.includes('<MontoOChico valor={o.sin_oferta} formato={plata} sinMonto={sinMedirTexto} />'))
  assert.ok(o.includes('sinMonto={pc.clientes_con_dato === 0 ? t("clientesVip.etapa5.sinDato") : undefined}'))
  assert.ok(o.includes('clientesVip.oportunidades.ningunoConDato'))
  // La pastilla dice qué mide: «La compraría igual: Baja».
  assert.equal(es('clientesVip.ofertas.nivelPill', { nivel: es('clientesVip.ofertas.nivel.Baja') }), 'La compraría igual: Baja')
  assert.ok(o.includes('t("clientesVip.ofertas.nivelPill", { nivel: t(`clientesVip.ofertas.nivel.${nivel}`) })'))
  // Cuenta clientes, y la nota lo dice bien.
  assert.ok(es('clientesVip.ofertas.tiposNota').startsWith('Cuenta clientes'))
})

prueba('Oportunidades no queda «todo pum para abajo»: las primeras y los puentes con «Ver las N»', () => {
  const o = leer('components/clientes-vip/Oportunidades.tsx')
  assert.ok(o.includes('export const PRIMERAS_A_LA_VISTA = 8') && o.includes('export const PUENTES_A_LA_VISTA = 3'))
  assert.ok(o.includes('o.primera_compra.slice(0, PRIMERAS_A_LA_VISTA)') && o.includes('conPuentes.slice(0, PUENTES_A_LA_VISTA)'))
  // Cada caja con su alto: la de las primeras ya no se estira hasta el de los puentes.
  assert.ok(o.includes('<div className="grid items-start gap-4 lg:grid-cols-2">'))
  // La ventana de una categoría: qué ofrecer adentro, lo que no tiene y solo sus reglas.
  for (const x of ['c.ofertas.subcategorias', 'c.no_tiene', 'clientesVip.oportunidades.queOfrecerAdentro']) assert.ok(o.includes(x), x)
})

prueba('las fechas dicen el día de la semana y la plata de una tabla va en la misma unidad', () => {
  assert.equal(fechaConDia('2026-11-05', 'es'), 'jueves, 5 de noviembre')
  assert.ok(diaCorto('2026-11-05', 'es').startsWith('jue') && diaCorto('2026-11-05', 'es').endsWith('05'))
  assert.equal(plataEntera(1_000_400), '$ 1.000.400')
  assert.equal(plataEntera(995_457), '$ 995.457')
  assert.equal(plataEntera(null), '—')
  const d = leer('components/clientes-vip/DiasYCanal.tsx')
  assert.ok(d.includes('labelFormatter={(f) => fechaConDia(String(f), idioma)}') && !/\{plata\(/.test(d))
})

prueba('las cargas externas: su estado, anular la que quedó a medias, en rojo, y las columnas de la vista previa', () => {
  assert.deepEqual(estadoDeLaCarga('lista'), { clave: 'lista', anulable: true })
  assert.deepEqual(estadoDeLaCarga('cargando'), { clave: 'cargando', anulable: true })
  assert.deepEqual(estadoDeLaCarga('reemplazada'), { clave: 'reemplazada', anulable: true })
  assert.deepEqual(estadoDeLaCarga('anulada'), { clave: 'anulada', anulable: false })
  for (const t of [es, en, pt]) for (const k of ['lista', 'reemplazada', 'anulada', 'cargando']) t(`clientesVip.externos.estado.${k}`)
  assert.equal(es('clientesVip.externos.estado.lista'), 'en uso')
  assert.deepEqual(columnasDeLaPrevia('costos'), ['sku', 'mes', 'costo_unitario'])
  assert.deepEqual(columnasDeLaPrevia('billetera_cliente'), ['id_cliente', 'gasto_mensual', 'mes'])
  assert.ok(pareceDeCostos(['SKU', 'Mes', 'Costo unitario']) && !pareceDeCostos(['Cliente', 'Fecha', 'Venta', 'SKU', 'Costo']))
  const ce = leer('components/clientes-vip/CargasExternas.tsx')
  assert.ok(ce.includes('{estado.anulable && (') && ce.includes('bg-red-700'))
  const cx = leer('components/clientes-vip/CargarExterno.tsx')
  assert.ok(cx.includes('clientesVip.externos.ningunoCoincide') && cx.includes('clientesVip.externos.cargandoQue') && cx.includes('clientesVip.externos.arrastrar'))
})

prueba('los campos nuevos usan .campo (16 px en el teléfono) y los selectores no son pestañas sin panel', () => {
  for (const n of ['CargarExterno', 'CargasExternas', 'CierreDelAnio', 'DiasYCanal', 'EstadosMesAMes']) {
    const a = leer(`components/clientes-vip/${n}.tsx`)
    // Cada campo, hasta su className (las funciones de adentro tienen «=>»: no se corta en el primer «>»).
    for (const m of a.matchAll(/<(input|select|textarea)\b/g)) {
      const resto = a.slice(m.index ?? 0, (m.index ?? 0) + 600)
      const etiqueta = resto.slice(0, resto.search(/className=/) + 40)
      if (etiqueta.includes('type="file"') || etiqueta.includes('type="radio"')) continue
      assert.ok(/className="campo\b/.test(etiqueta), `${n}: ${etiqueta.slice(0, 80)}`)
    }
    assert.ok(!a.includes('role="tablist"') && !a.includes('role="tab"'), n)
  }
  assert.ok(!leer('components/clientes-vip/MargenPorArticulo.tsx').includes('role="tablist"'))
  assert.ok(leer('components/clientes-vip/Etapa5Comun.tsx').includes('aria-pressed={valor === k}'))
})

prueba('la ficha: el techo debajo de lo que gasta se dice, la tira se lee en texto y no hay cajas adentro de cajas', () => {
  assert.ok(yaPasaElTecho(46_652, 20_400) && !yaPasaElTecho(10_000, 20_400) && !yaPasaElTecho(10_000, 0))
  const q = leer('components/clientes-vip/QueOfrecerle.tsx')
  assert.ok(q.includes('clientesVip.ficha.techoDebajo') && q.includes('clientesVip.ficha.regla'))
  // La tira de estados de 13 meses pasó al gráfico de lo que compró cada mes (30/12/2026, la ficha limpia): el estado de
  // la lista de cada mes va en su columna de «Ver los números» (se lee en texto, sin mouse).
  assert.ok(leer('components/clientes-vip/MesesDelCliente.tsx').includes('t(`${F}.columnas.estado`)') && !q.includes('TiraDeEstados'))
  assert.ok(!q.includes('rounded-xl border') && !q.includes('rounded-lg bg-slate-50') && !/text-\[1[01]px\]/.test(q))
  // Sin lo de Valentina, nada (antes una caja que solo decía que no estaba).
  assert.ok(!q.includes('clientesVip.ficha.sinValentina'))
  // Los «Acá va» de la etapa 5 son el de la etapa 1 (una sola marca).
  assert.ok(leer('components/clientes-vip/Etapa5Comun.tsx').includes('<AcaVa marca={t("clientesVip.etapa5.acaVa")}'))
})

prueba('lo que es «Estimación» lleva su regla (detrás de ⓘ desde el tablero del 28/12/2026: nada de párrafos largos a la vista)', () => {
  assert.ok(leer('components/clientes-vip/EstadosMesAMes.tsx').includes('estimacion regla={t("clientesVip.estados.enJuegoRegla")}'))
  // Con el código del servidor, para mostrarla en el idioma de la pantalla (pedido #43).
  assert.ok(leer('components/clientes-vip/Oportunidades.tsx').includes('{textoServidor(t, o.regla, o.regla_clave)}'))
  // La caja de la etapa 5 pasa su regla a lo que se abre con ⓘ (EncabezadoDeCaja), no al pie.
  const caja = leer('components/clientes-vip/Etapa5Comun.tsx')
  assert.ok(caja.includes('<EncabezadoDeCaja titulo={titulo} sub={explica}') && caja.includes('t("clientesVip.etapa5.comoSeCalcula")'))
  assert.ok(leer('components/clientes-vip/CierreDelAnio.tsx').includes('textoServidor(t, e.reglas.sin_acciones, e.reglas_clave?.sin_acciones)'))
  for (const t of [es, en, pt]) { assert.ok(t('clientesVip.estados.enJuegoRegla').length > 50); assert.ok(t('clientesVip.ficha.regla').length > 50) }
})

prueba('el margen del mes que sale del costo cargado se dice al lado del margen (Resumen y Análisis)', () => {
  // La prueba de Fidelidad: «Margen $ 0» arriba y «De $ 6,5 M a $ 6,2 M» abajo. Ahora el servidor usa el de los costos
  // y la pantalla dice de dónde sale.
  const base = { ahora: 1, antes: 1, variacion: null, pct: 20, pct_antes: 20 }
  assert.equal(fuenteDelMargen({ ...base, fuente: 'archivo', fuente_antes: 'archivo' }, '2026-11', '2025-11'), null)
  assert.equal(fuenteDelMargen({ ...base, fuente: 'costos', fuente_antes: 'archivo', cobertura_pct: 100 }, '2026-11', '2025-11'),
    'El margen de noviembre 2026 sale del costo por artículo cargado: el archivo no traía el margen.')
  assert.ok(fuenteDelMargen({ ...base, fuente: 'costos', fuente_antes: 'costos', cobertura_pct: 96.5 }, '2026-11', '2025-11')!
    .includes('noviembre 2026 y de noviembre 2025') )
  const g = leer('components/clientes-vip/Gestion.tsx')
  assert.ok(g.split('fuenteDelMargen(').length - 1 >= 2)
})

prueba('Oportunidades más corta en el celular: categorías, subcategorías y quintiles arrancan cerrados (pedido #44)', () => {
  // Pura: la fila que pasa el límite se esconde hasta 767 px mientras el bloque está cerrado; abierto, nunca.
  assert.equal(ocultaEnCelular(0, 5, false), '')
  assert.equal(ocultaEnCelular(4, 5, false), '')
  assert.equal(ocultaEnCelular(5, 5, false), 'max-md:hidden')
  assert.equal(ocultaEnCelular(11, 5, false), 'max-md:hidden')
  assert.equal(ocultaEnCelular(11, 5, true), '')
  assert.equal(ocultaEnCelular(0, 5, true), '')
  const o = leer('components/clientes-vip/Oportunidades.tsx')
  // Solo CSS: en notebook queda igual (sin matchMedia) y el botón no aparece.
  assert.ok(!o.includes('matchMedia'))
  assert.ok(o.includes('ocultaEnCelular(i, CATEGORIAS_EN_CELULAR, todasLasCategorias)'))
  assert.ok(o.includes('ocultaEnCelular(i, SUBCATEGORIAS_EN_CELULAR, todasLasSubcategorias)'))
  assert.ok(o.includes('function VerMasEnCelular(') && o.includes('min-h-[44px] text-sm md:hidden'))
  assert.ok(o.includes('aria-expanded={abierto}'))
  assert.ok(o.includes('`mt-3 overflow-x-auto lg:mt-0 ${verQuintiles ? "" : "max-md:hidden"}`'))
  for (const t of [es, en, pt]) {
    for (const k of ['verTodosPuentes', 'verTodasLasSubcategorias', 'verPorQuintil', 'verMenos']) assert.ok(t(`clientesVip.oportunidades.${k}`), k)
  }
  assert.equal(es('clientesVip.oportunidades.verTodasLasSubcategorias', { n: '15' }), 'Ver las 15 subcategorías')
  assert.equal(en('clientesVip.oportunidades.verTodasLasSubcategorias', { n: '15' }), 'See all 15 subcategories')
  assert.equal(pt('clientesVip.oportunidades.verPorQuintil'), 'Ver por quintil')
})

console.log(`etapa5: ${pasaron} pruebas OK`)
