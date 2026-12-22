// Pruebas del filtro general de Clientes VIP (etapa 3, Carolina y Emilia, 21/12/2026): npm run test:clientes-vip
// Todos los nombres y números son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  CANALES, ESTADOS, SIN_FILTRO, TIPOS, aParametros, anchos, claveDeSucursal, claveDelFiltro, corto, cortes, esAcaVa, esVacio,
  filtroDeValentina, grupoBPorDefecto, hayGrupoB, indicadoresDeLaSerie, leerFiltro, mesDelLink, nuevaBusqueda,
  quintilEnPalabras, sobreCuantos, sucursalYOtro, textoDelFiltro, type Filtro,
} from './filtro'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const url = (texto: string) => new URLSearchParams(texto)
const f = (cambios: Partial<Filtro>): Filtro => ({ ...SIN_FILTRO, ...cambios })

prueba('las listas cerradas son las del servidor (valores cortos y nombres)', () => {
  // backend/app/services/clientes_vip_filtro.py: CANALES, ESTADOS (SEGMENTOS) y TIPOS (reglas.TIPOS), con _slug.
  assert.deepEqual(Object.keys(CANALES), ['salon', 'ecommerce'])
  assert.deepEqual(Object.values(ESTADOS), ['Creciendo', 'Estable', 'Nuevo', 'Bajando', 'En riesgo', 'Perdido'])
  assert.deepEqual(Object.values(TIPOS), ['Frescos', 'Rotisería', 'Almacén y limpieza', 'Electro y no alimentos', 'Mixto', 'Sin compras'])
  for (const [k, n] of [...Object.entries(ESTADOS), ...Object.entries(TIPOS)]) assert.equal(corto(n), k)
})

prueba('leer el filtro del link: valores cortos, con mayúsculas o con tildes', () => {
  assert.deepEqual(leerFiltro(url('canal=ecommerce&quintil=5')), f({ canal: 'ecommerce', quintil: 5 }))
  assert.deepEqual(leerFiltro(url('estado=En%20riesgo&tipo=Almac%C3%A9n%20y%20limpieza&quintil=Q4')),
    f({ estado: 'en_riesgo', tipo: 'almacen_y_limpieza', quintil: 4 }))
  assert.deepEqual(leerFiltro(url('canal=Sal%C3%B3n')), f({ canal: 'salon' }))
  // La sucursal va como vino, con un solo espacio entre palabras.
  assert.deepEqual(leerFiltro(url('sucursal=%20Punta%20%20Carretas%20')), f({ sucursal: 'Punta Carretas' }))
})

prueba('lo que no existe se ignora (un link viejo o mal copiado no rompe la pantalla)', () => {
  assert.deepEqual(leerFiltro(url('canal=tienda&quintil=6&estado=feliz&tipo=bebidas&sexo=f&edad=40')), SIN_FILTRO)
  assert.deepEqual(leerFiltro(url('quintil=0&quintil=Q&canal=')), SIN_FILTRO)
  assert.deepEqual(leerFiltro(url(`sucursal=${'x'.repeat(81)}`)), SIN_FILTRO)
  assert.ok(esVacio(leerFiltro(url(''))))
})

prueba('el grupo B de «Comparar» va con vs_ y no se mezcla con el A', () => {
  const p = url('canal=ecommerce&vs_canal=salon&vs_quintil=5')
  assert.deepEqual(leerFiltro(p), f({ canal: 'ecommerce' }))
  assert.deepEqual(leerFiltro(p, 'vs_'), f({ canal: 'salon', quintil: 5 }))
  assert.equal(hayGrupoB(p), true)
  assert.equal(hayGrupoB(url('canal=ecommerce')), false)
  assert.equal(hayGrupoB(url('vs=1')), true)
})

prueba('la clave canónica es la del servidor: en orden de dimensión y la sucursal por su clave', () => {
  assert.equal(claveDelFiltro(SIN_FILTRO), '')
  assert.equal(claveDelFiltro(f({ quintil: 5, canal: 'ecommerce' })), 'canal=ecommerce;quintil=5')
  assert.equal(claveDelFiltro(f({ tipo: 'frescos', sucursal: 'Atlántico', estado: 'en_riesgo' })),
    'estado=en_riesgo;sucursal=atlantico;tipo=frescos')
  // «Atlántico», «ATLANTICO» y «Atlantico » son la misma sucursal (clave_de_nombre del servidor).
  assert.equal(claveDeSucursal('ATLANTICO '), claveDeSucursal('Atlántico'))
  assert.equal(claveDelFiltro(f({ sucursal: 'ATLANTICO' })), claveDelFiltro(f({ sucursal: 'Atlántico' })))
})

prueba('el link va y vuelve: mes, filtro y grupo B, siempre en el mismo orden', () => {
  const a = f({ quintil: 5, canal: 'ecommerce' })
  const b = f({ canal: 'salon' })
  const link = nuevaBusqueda('', { mes: '2026-11', a, b })
  assert.equal(link, 'mes=2026-11&canal=ecommerce&quintil=5&vs=1&vs_canal=salon')
  const p = url(link)
  assert.deepEqual(leerFiltro(p), a)
  assert.deepEqual(leerFiltro(p, 'vs_'), b)
  assert.equal(mesDelLink(p.get('mes')), '2026-11')
  // Cambiar solo el mes deja el filtro; sacar el B lo saca; lo que no es del filtro queda.
  assert.equal(nuevaBusqueda(`${link}&otro=1`, { mes: null }), 'canal=ecommerce&quintil=5&vs=1&vs_canal=salon&otro=1')
  assert.equal(nuevaBusqueda(link, { b: null }), 'mes=2026-11&canal=ecommerce&quintil=5')
  assert.equal(nuevaBusqueda(link, { a: SIN_FILTRO, b: null, mes: null }), '')
  // El B elegido «todos» queda como elegido (vs=1), no vuelve al de por defecto.
  assert.equal(nuevaBusqueda('', { b: SIN_FILTRO }), 'vs=1')
  // La sucursal con espacios y tildes va y vuelve.
  const conSucursal = nuevaBusqueda('', { a: f({ sucursal: 'Punta Carretas', tipo: 'rotiseria' }) })
  assert.deepEqual(leerFiltro(url(conSucursal)), f({ sucursal: 'Punta Carretas', tipo: 'rotiseria' }))
})

prueba('el mes del link: AAAA-MM o nada', () => {
  assert.equal(mesDelLink('2026-01'), '2026-01')
  for (const x of ['2026-13', '2026-1', 'enero', '', null]) assert.equal(mesDelLink(x), null)
})

prueba('los parámetros para la API: sin los vacíos y con el prefijo del grupo B', () => {
  assert.deepEqual(aParametros(SIN_FILTRO), {})
  assert.deepEqual(aParametros(f({ estado: 'perdido', quintil: 1 })), { estado: 'perdido', quintil: '1' })
  assert.deepEqual(aParametros(f({ canal: 'salon' }), 'vs_'), { vs_canal: 'salon' })
})

prueba('el filtro en palabras, como el del servidor', () => {
  assert.equal(textoDelFiltro(SIN_FILTRO), 'Todos los clientes VIP')
  assert.equal(textoDelFiltro(f({ tipo: 'frescos', sucursal: 'carrasco', estado: 'en_riesgo', quintil: 5, canal: 'ecommerce' }), ['Carrasco', 'Centro']),
    'Ecommerce · Q5 (el 20% que más gasta) · En riesgo · Carrasco · Frescos')
  assert.equal(textoDelFiltro(f({ quintil: 1 })), 'Q1 (el 20% que menos gasta)')
  assert.equal(quintilEnPalabras(3), 'Q3')
})

prueba('sobre cuántos clientes se calcula', () => {
  assert.equal(sobreCuantos(1234, 10000, '2026-11'), 'Sobre 1.234 de 10.000 clientes VIP (12,3%), como estaban en noviembre 2026')
  assert.equal(sobreCuantos(0, 10000, null), 'Sobre 0 de 10.000 clientes VIP (0,0%)')
  assert.equal(sobreCuantos(0, 0, null), 'Sobre 0 de 0 clientes VIP (0%)')
  assert.equal(sobreCuantos(0, 10000, null, false), 'Sobre los 10.000 clientes VIP')
})

prueba('el grupo B por defecto es el contrario del primer corte', () => {
  assert.deepEqual(grupoBPorDefecto(f({ canal: 'ecommerce', quintil: 5 })), f({ canal: 'salon', quintil: 5 }))
  assert.deepEqual(grupoBPorDefecto(f({ canal: 'salon' })), f({ canal: 'ecommerce' }))
  // Sin canal, contra todos los VIP; sin nada, Salón (contra todos).
  assert.deepEqual(grupoBPorDefecto(f({ quintil: 5 })), SIN_FILTRO)
  assert.deepEqual(grupoBPorDefecto(SIN_FILTRO), f({ canal: 'salon' }))
})

prueba('la sucursal junto con otro corte (la etapa 2 no se puede así)', () => {
  assert.equal(sucursalYOtro(f({ sucursal: 'Carrasco' })), false)
  assert.equal(sucursalYOtro(f({ sucursal: 'Carrasco', canal: 'ecommerce' })), true)
  assert.equal(sucursalYOtro(f({ canal: 'ecommerce', quintil: 5 })), false)
  assert.equal(cortes(f({ canal: 'ecommerce', quintil: 5, tipo: 'mixto' })), 3)
})

prueba('el filtro que deja Valentina (el de ahora y el de un servidor de antes)', () => {
  assert.deepEqual(filtroDeValentina({ segmento: 'En riesgo' }), f({ estado: 'en_riesgo' }))
  assert.deepEqual(filtroDeValentina({ segmento: 'En riesgo', canal: 'ecommerce', estado: 'en_riesgo', quintil: 5, tipo: 'frescos', sucursal: 'Carrasco' }),
    f({ canal: 'ecommerce', estado: 'en_riesgo', quintil: 5, tipo: 'frescos', sucursal: 'Carrasco' }))
  assert.deepEqual(filtroDeValentina({ segmento: null, canal: 'tienda', quintil: 9 }), SIN_FILTRO)
})

prueba('los indicadores del grupo salen de la serie del informe filtrado', () => {
  const [m] = indicadoresDeLaSerie([{ mes: '2026-11', venta: 1_000_000, margen: 200_000, clientes: 100, tickets: 400 }])
  assert.equal(m.ticket_promedio, 2_500)
  assert.equal(m.frecuencia, 4)
  const [vacio] = indicadoresDeLaSerie([{ mes: '2026-11', venta: 0, margen: 0, clientes: 0, tickets: 0 }])
  assert.equal(vacio.ticket_promedio, 0)
  assert.equal(vacio.frecuencia, 0)
})

prueba('las barras del Perfil: la más grande llena la fila', () => {
  assert.deepEqual(anchos([50, 100, 0]), [50, 100, 0])
  assert.deepEqual(anchos([0, 0]), [0, 0])
  assert.equal(esAcaVa({ aca_va: 'Acá va: falta el canal.' }), true)
  assert.equal(esAcaVa({ con_dato: 1, de: 1, sin_dato: { etiqueta: 'Sin dato', clientes: 0 }, valores: [] }), false)
})

prueba('los textos nuevos están en es, en y pt, con las mismas claves y sin promociones', () => {
  type Nodo = { [k: string]: Nodo | string }
  const leer = (idioma: string) =>
    JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as { clientesVip: Nodo }
  const claves = (n: Nodo, base = ''): string[] =>
    Object.entries(n).flatMap(([k, v]) => (typeof v === 'string' ? [`${base}${k}`] : claves(v, `${base}${k}.`)))
  const de = (idioma: string) => {
    const c = leer(idioma).clientesVip
    return { filtro: c.filtro as Nodo, comparar: c.comparar as Nodo, perfil: c.perfil as Nodo }
  }
  const es = de('es')
  for (const idioma of ['en', 'pt']) {
    const otro = de(idioma)
    for (const parte of ['filtro', 'comparar', 'perfil'] as const) {
      assert.deepEqual(claves(otro[parte]).sort(), claves(es[parte]).sort(), `${idioma}: ${parte}`)
    }
  }
  const todo = JSON.stringify(es).toLowerCase()
  assert.ok(!todo.includes('promo'), 'nada de promociones (Emilia, 21/12/2026)')
  // Los «Acá va» dicen qué falta y quién lo pasa.
  assert.match(String(es.filtro.acaVaSexoYEdad), /fecha de nacimiento.*Fidelidad \(tarjeta #14/)
})

console.log(`filtro: ${pasaron} pruebas OK`)
