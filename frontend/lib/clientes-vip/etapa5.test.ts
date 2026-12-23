// Pruebas de la etapa 5 de Clientes VIP en la pantalla (23/12/2026): npm run test:clientes-vip
// Lo puro de lib/clientes-vip/etapa5.ts (las claves de lo guardado, «menos de 10 clientes», la confianza, la matriz
// como lista, la cascada, cada día, el cierre del año y las líneas de la entrada) y lo que se lee de los archivos: las
// dos herramientas nuevas en la URL y en el menú, cada una pide solo lo suyo (y la entrada nada), los «Acá va» de cada
// cuadro y los textos en es, en y pt. Todos los números y nombres son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  EFECTOS_DEL_MARGEN, POCOS, TIPOS_DE_OFERTA, articulosDelMargen, cascada, claveE5, comoTomarElError, esChico, esGrupoChico,
  lineasDeEstadoE5, mandaEn, matrizALista, montoOChico, nivelDeConfianza, serieDelCierre, serieDiaria, tituloDelAcaVa,
  type DiasVip, type EscenariosVip, type EstadosVip, type OfertasVip,
} from './etapa5'
import { HERRAMIENTAS, PARTES, herramientaDeLaRuta, lineasDeEstado, rutaDe } from './herramientas'
import type { Traducir } from './filtro'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

type Nodo = { [k: string]: Nodo | string }
const leerJson = (idioma: string) => JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as Nodo
const buscar = (raiz: Nodo, clave: string) => clave.split('.').reduce<Nodo | string | undefined>((n, k) => (typeof n === 'object' ? n[k] : undefined), raiz)
const traductor = (idioma: string): Traducir => {
  const raiz = leerJson(idioma)
  return (clave, valores = {}) => {
    const x = buscar(raiz, clave)
    assert.equal(typeof x, 'string', `${idioma}: falta ${clave}`)
    return String(x).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(valores[k]))
  }
}
const [es, en, pt] = ['es', 'en', 'pt'].map(traductor)
const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
const numero = (n: number) => String(Math.round(n))

prueba('las dos herramientas nuevas tienen su ruta, su lugar en el menú (en el orden de la pregunta) y sus partes', () => {
  assert.deepEqual([...HERRAMIENTAS], ['resumen', 'analisis', 'dias', 'que-hacer', 'oportunidades', 'acciones', 'perfil', 'clientes', 'datos'])
  assert.equal(rutaDe('dias'), '/clientes-vip/dias')
  assert.equal(herramientaDeLaRuta('/clientes-vip/oportunidades?quintil=5#donde-crecer'), 'oportunidades')
  assert.deepEqual(PARTES.dias, ['dia-de-la-semana', 'dia-del-mes', 'canal', 'cada-dia'])
  assert.deepEqual(PARTES.oportunidades, ['que-ofrecer', 'donde-crecer', 'primera-compra'])
  assert.deepEqual(PARTES.perfil, ['perfil', 'como-se-mueven', 'microsegmentos'])
  // Cada parte existe con su id donde se dibuja, y tiene su nombre en los tres idiomas.
  const donde: Record<string, string> = {
    dias: leer('components/clientes-vip/DiasYCanal.tsx'),
    oportunidades: leer('components/clientes-vip/Oportunidades.tsx'),
    perfil: [leer('components/clientes-vip/Perfil.tsx'), leer('components/clientes-vip/EstadosMesAMes.tsx'), leer('app/(dashboard)/clientes-vip/perfil/page.tsx')].join('\n'),
  }
  for (const [h, texto] of Object.entries(donde)) {
    for (const p of PARTES[h as keyof typeof PARTES]!) {
      assert.ok(texto.includes(`id="${p}"`), `${h}: ${p}`)
      for (const t of [es, en, pt]) assert.ok(t(`clientesVip.herramientas.partes.${p}`).length > 3, p)
    }
  }
  // El menú del celular y la barra de la notebook salen de HERRAMIENTAS: con eso, las nuevas están en los dos.
  const marco = leer('components/clientes-vip/MarcoVip.tsx')
  assert.equal(marco.split('HERRAMIENTAS.map((h) =>').length - 1, 2)
})

prueba('con nueve pestañas, el grupo del filtro baja a la segunda fila (al lado ya no entraba a 1366)', () => {
  const marco = leer('components/clientes-vip/MarcoVip.tsx')
  const pestanas = marco.indexOf('HERRAMIENTAS.map((h) =>')
  const fila2 = marco.indexOf('{(partes || hay) && (')
  const chip = marco.indexOf('onClick={irAlFiltro}')
  assert.ok(pestanas > 0 && fila2 > pestanas && chip > fila2, 'el chip va en la segunda fila, después de las pestañas')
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
  assert.equal(l.dias, 'El día que más vende: Sábado (131)')
  assert.equal(l.oportunidades, '192 clientes con algo para ofrecerles')
  assert.ok(lineasDeEstadoE5(en, { dias, ofertas, oportunidades: null, numero }).oportunidades!.startsWith('192 customers'))
  assert.equal(lineasDeEstadoE5(pt, { dias: { semana: { disponible: false } } as unknown as DiasVip, ofertas: { grupo_chico: true, aviso: 'x', clientes: 5 }, oportunidades: null, numero }).oportunidades,
    'Grupo de menos de 10 clientes')
  // Y la entrada las pone en su tarjeta (lineasDeEstado las pasa tal cual).
  const todas = lineasDeEstado(es, 'es', { gestion: null, acciones: null, tablero: null, grupo: null, hayFiltro: false, etapa5: l })
  assert.equal(todas.dias, l.dias)
  assert.equal(todas.oportunidades, l.oportunidades)
  const entrada = leer('app/(dashboard)/clientes-vip/page.tsx')
  assert.ok(entrada.includes('useLineasE5()') && !entrada.includes('clientesVipApi') && !entrada.includes('usePedidoE5'))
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
  // Con filtro, el cierre del año se pide recién al abrir su ventana.
  const q = leer('app/(dashboard)/clientes-vip/que-hacer/page.tsx')
  assert.ok(q.includes('usePedidoEscenarios(null, !hay)') && q.includes('hay ? <LinkAlCierre />'))
  // /externos es solo para quien carga: sin el permiso, no se pide.
  assert.ok(leer('components/clientes-vip/CargasExternas.tsx').includes('usePedidoE5<ExternosVip>(carga ? k.externos : null'))
})

prueba('sin el dato, cada cuadro dice su «Acá va» (qué falta, quién lo pasa y cómo), con el botón para quien carga', () => {
  const d = leer('components/clientes-vip/DiasYCanal.tsx')
  for (const c of ['d.semana', 'd.dia_del_mes', 'd.diaria', 'cm', 'cs']) assert.ok(d.includes(`<AcaVaE5 a={${c}} modo="mes" />`), c)
  const o = leer('components/clientes-vip/Oportunidades.tsx')
  assert.ok(o.includes('<AcaVaE5 a={o.billetera} modo="billetera_cliente"'))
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

console.log(`etapa5: ${pasaron} pruebas OK`)
