// Pruebas del filtro general de Clientes VIP (etapa 3, Carolina y Emilia, 21/12/2026): npm run test:clientes-vip
// Todos los nombres y números son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  CANALES, EDADES, ESTADOS, QUINTILES, SEXOS, SIN_FILTRO, TIPOS, aParametros, anchos, avisosDelGrupo, canalDeLaFicha, claveDeSucursal,
  claveDelFiltro, corto, cortes, esAcaVa, esServidorViejo, esVacio, etiquetaEn, filtroDeValentina, filtroDelInforme,
  grupoBPorDefecto, hayGrupoB, ignoradosDelLink, indicadoresDeLaSerie, leerFiltro, mesDelLink, mesEn, nombreDeLaLista,
  nuevaBusqueda, quintilEn, quintilEnPalabras, resumenDeClientes, sobreCuantos, sobreDelGrupoB, sobreEn, sucursalYOtro,
  textoDelFiltro, textoDelFiltroEn, textoDelGrupo, type Filtro, type InfoDelFiltro, type Traducir,
} from './filtro'
import type { PerfilDelCliente } from './tipos'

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
  // Desde la etapa 6 el sexo y la edad son cortes del filtro: solo con sus valores cortos (f o 40 no son ninguno).
  assert.deepEqual(leerFiltro(url('canal=tienda&quintil=6&estado=feliz&tipo=bebidas&sexo=f&edad=40')), SIN_FILTRO)
  assert.deepEqual(ignoradosDelLink(url('sexo=f&edad=40')), ['sexo=f', 'edad=40'])
  assert.deepEqual(leerFiltro(url('quintil=7&quintil=Q&canal=')), SIN_FILTRO)
  assert.deepEqual(leerFiltro(url(`sucursal=${'x'.repeat(81)}`)), SIN_FILTRO)
  assert.ok(esVacio(leerFiltro(url(''))))
})

prueba('sexo y edad (etapa 6, #14): van al link, a la clave, a la API y a «Comparar» (vs_sexo, vs_edad)', () => {
  // Los mismos valores cortos del servidor (clientes_vip_persona.SEXO_SLUG y TRAMOS).
  assert.deepEqual(Object.keys(SEXOS), ['femenino', 'masculino', 'otro'])
  assert.deepEqual(Object.keys(EDADES), ['18_24', '25_34', '35_44', '45_54', '55_64', '65_74', '75_o_mas'])
  const a = leerFiltro(url('sexo=Femenino&edad=35_44'))
  assert.deepEqual(a, f({ sexo: 'femenino', edad: '35_44' }))
  assert.deepEqual(leerFiltro(url('edad=75%20o%20m%C3%A1s')), f({ edad: '75_o_mas' }))
  // La clave, en el orden del servidor (Filtro.clave: las dimensiones ordenadas).
  assert.equal(claveDelFiltro(f({ sexo: 'otro', canal: 'salon', edad: '18_24' })), 'canal=salon;edad=18_24;sexo=otro')
  assert.deepEqual(aParametros(a), { sexo: 'femenino', edad: '35_44' })
  assert.deepEqual(aParametros(f({ sexo: 'masculino' }), 'vs_'), { vs_sexo: 'masculino' })
  // El link va y vuelve, con el grupo B de «Comparar».
  const link = nuevaBusqueda('', { a, b: f({ sexo: 'masculino', edad: '35_44' }) })
  assert.equal(link, 'sexo=femenino&edad=35_44&vs=1&vs_sexo=masculino&vs_edad=35_44')
  assert.deepEqual(leerFiltro(url(link), 'vs_'), f({ sexo: 'masculino', edad: '35_44' }))
  assert.equal(hayGrupoB(url('vs_edad=18_24')), true)
  assert.equal(cortes(a), 2)
  // En palabras, como `texto` del servidor («Femenino · 35 a 44 años»).
  assert.equal(textoDelFiltro(f({ canal: 'ecommerce', sexo: 'femenino', edad: '35_44' })), 'Ecommerce · Femenino · 35 a 44 años')
  // Valentina no los recibe ni los deja: su filtro nunca los trae.
  assert.deepEqual(filtroDeValentina({ segmento: null, canal: 'salon' }), f({ canal: 'salon' }))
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

prueba('el grupo B por defecto es el canal contrario al de A, o todos (y sin filtro arriba, nada que comparar)', () => {
  assert.deepEqual(grupoBPorDefecto(f({ canal: 'ecommerce', quintil: 5 })), f({ canal: 'salon', quintil: 5 }))
  assert.deepEqual(grupoBPorDefecto(f({ canal: 'salon' })), f({ canal: 'ecommerce' }))
  // Sin canal, contra todos los VIP.
  assert.deepEqual(grupoBPorDefecto(f({ quintil: 5 })), SIN_FILTRO)
  // Sin filtro arriba, A ya son todos: B también (no se compara nada hasta elegir). Antes era Salón: «todos contra
  // Salón», con el aviso de que comparten los 451 de Salón, y el texto decía otra cosa.
  assert.deepEqual(grupoBPorDefecto(SIN_FILTRO), SIN_FILTRO)
  // En un mes sin el canal en el archivo, no se elige un canal por defecto (daba el «Acá va» en rojo sin que nadie
  // eligiera nada).
  assert.deepEqual(grupoBPorDefecto(f({ canal: 'ecommerce', quintil: 5 }), false), SIN_FILTRO)
})

prueba('la fila del grupo B no se queda «calculando» si la comparación falló', () => {
  const base = { nada: false, iguales: false, alDia: true, sobre: null, error: null }
  assert.equal(sobreDelGrupoB({ ...base, error: 'Esa sucursal no es la principal de ningún cliente VIP ese mes' }, 'NO'), 'NO')
  assert.equal(sobreDelGrupoB({ ...base, sobre: 'Sobre 451 de 600' }, 'NO'), 'Sobre 451 de 600')
  assert.equal(sobreDelGrupoB({ ...base, alDia: false }, 'NO'), null)          // mientras llega: calculando
  assert.equal(sobreDelGrupoB({ ...base, nada: true }, 'NO'), '')
})

prueba('un valor del link que no existe se dice (y el quintil 0 sí existe)', () => {
  assert.deepEqual(ignoradosDelLink(url('quintil=9&canal=telefono&estado=en_riesgo&mes=2026-11')),
                   ['canal=telefono', 'quintil=9'])
  assert.deepEqual(ignoradosDelLink(url('estado=Feliz&tipo=ropa')), ['estado=Feliz', 'tipo=ropa'])
  assert.deepEqual(ignoradosDelLink(url('vs_quintil=7'), 'vs_'), ['vs_quintil=7'])
  assert.deepEqual(ignoradosDelLink(url('canal=ecommerce&quintil=Q5&sucursal=Carrasco')), [])
  // El 0: los que no compraron en 12 meses (se elige en el filtro; si no, quedaban fuera de todo quintil).
  assert.deepEqual([...QUINTILES], [5, 4, 3, 2, 1, 0])
  assert.equal(leerFiltro(url('quintil=0')).quintil, 0)
  assert.equal(esVacio(leerFiltro(url('quintil=0'))), false)
  assert.equal(textoDelFiltro(f({ quintil: 0 })), 'Sin compras en 12 meses')
  assert.equal(quintilEnPalabras(0), 'Sin compras en 12 meses')
  assert.equal(claveDelFiltro(f({ quintil: 0 })), 'quintil=0')
})

prueba('las listas para Salesforce bajan con el filtro del informe que se ve y cada una con su nombre', () => {
  // El filtro del informe a la vista (el que mandó el servidor), no el de la URL (que puede ser otro mientras llega).
  assert.deepEqual(filtroDelInforme({ parametros: { canal: 'ecommerce', quintil: '5' } }), f({ canal: 'ecommerce', quintil: 5 }))
  assert.equal(filtroDelInforme({ parametros: {} }), null)
  assert.equal(filtroDelInforme(null), null)
  const nombres = [nombreDeLaLista('segmento', '2026-11', f({ canal: 'ecommerce', quintil: 5 })),
                   nombreDeLaLista('riesgo', '2026-11', f({ canal: 'ecommerce', quintil: 5 })),
                   nombreDeLaLista('dejaron:ROTISERÍA', '2026-11', f({ canal: 'ecommerce', quintil: 5 })),
                   nombreDeLaLista('riesgo', '2026-11', null)]
  assert.equal(nombres[0], 'vip_grupo_segmento_canal_ecommerce_quintil_5_2026-11.csv')
  assert.equal(nombres[2], 'vip_grupo_dejaron_rotiseria_canal_ecommerce_quintil_5_2026-11.csv')
  assert.equal(new Set(nombres).size, nombres.length)
  assert.ok(nombres.every((n) => n !== 'vip_grupo.csv' && /^[a-z0-9_.-]+$/.test(n)))
})

prueba('con filtro, el resumen de un desplegable dice los del grupo, no el total', () => {
  const info: InfoDelFiltro = { clave: 'canal=ecommerce;quintil=5', texto: 'Ecommerce · Q5', mes_del_perfil: '2026-11',
                                clientes: 31, de: 600, sobre: '' }
  assert.equal(resumenDeClientes(600, null, false), '600 clientes')
  assert.equal(resumenDeClientes(600, info, true), '31 de 600 clientes (el grupo)')
  assert.equal(resumenDeClientes(600, null, true), 'los del grupo')
})

prueba('un servidor de antes (sin la ruta) se reconoce', () => {
  assert.equal(esServidorViejo({ response: { status: 404, data: { detail: 'Not Found' } } }), true)
  assert.equal(esServidorViejo({ response: { status: 404, data: { detail: 'No hay datos de marzo 2024' } } }), false)
  assert.equal(esServidorViejo({ response: { status: 409, data: { detail: 'Not Found' } } }), false)
  assert.equal(esServidorViejo(null), false)
})

prueba('el canal de la ficha: «Acá va» sin el canal en el archivo y no «0% online»', () => {
  const p = (cambios: Partial<PerfilDelCliente>): PerfilDelCliente => ({
    mes: '2026-11', sucursal: 'Carrasco', canal: 'Ecommerce', online_pct: 80, estado: 'Estable', quintil: 5, tipo: 'Frescos',
    venta_12m: 100, hay_canal: true, ...cambios })
  assert.equal(canalDeLaFicha(p({}), 80), 'Ecommerce (80% online)')
  assert.equal(canalDeLaFicha(p({ canal: null, online_pct: null }), 0), 'Sin compras en 24 meses')
  assert.match(canalDeLaFicha(p({ canal: null, online_pct: null, hay_canal: false }), 0), /^Acá va: .*Fidelidad/)
  assert.equal(canalDeLaFicha(null, 12), '12% online')                       // un servidor de antes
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
  assert.match(String(es.filtro.acaVaSexoYEdad), /fecha de nacimiento.*Fidelidad con «Sexo y edad»/)
  assert.ok(!String(es.filtro.acaVaSexoYEdad).includes("#14"))   // sin números de tarjeta de la pizarra
})

prueba('en inglés y portugués, lo del servidor también va en el idioma de la pantalla', () => {
  type Nodo = { [k: string]: Nodo | string }
  const traductor = (idioma: string): Traducir => {
    const raiz = JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as Nodo
    return (clave, valores = {}) => {
      const x = clave.split('.').reduce<Nodo | string | undefined>((n, k) => (typeof n === 'object' ? n[k] : undefined), raiz)
      assert.equal(typeof x, 'string', `${idioma}: falta ${clave}`)
      return String(x).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(valores[k]))
    }
  }
  const [es, en, pt] = ['es', 'en', 'pt'].map(traductor)
  const g = f({ canal: 'ecommerce', quintil: 5, estado: 'en_riesgo', tipo: 'almacen_y_limpieza' })
  // En castellano, lo mismo que manda el servidor, salvo dos estados: «En riesgo» y «Perdido» se leen por lo que miden
  // («Caída fuerte», «3 meses sin comprar»), para no confundirlos con estar en alerta (30/12/2026).
  assert.equal(textoDelFiltroEn(es, g), textoDelFiltro(g).replace('En riesgo', 'Caída fuerte'))
  assert.equal(sobreEn(es, 'es', { clientes: 31, de: 600, mes_del_perfil: '2026-11' }, true), sobreCuantos(31, 600, '2026-11'))
  assert.equal(sobreEn(es, 'es', { clientes: 600, de: 600, mes_del_perfil: '2026-11' }, false), 'Sobre los 600 clientes VIP')
  // En inglés: nada en castellano.
  assert.equal(textoDelFiltroEn(en, g), 'Ecommerce · Q5 (top 20% spenders) · Sharp drop · Grocery and cleaning')
  assert.equal(sobreEn(en, 'en', { clientes: 31, de: 600, mes_del_perfil: '2026-11' }, true),
               'Based on 31 of 600 VIP customers (5,2%), as they were in November 2026')
  assert.equal(mesEn('2026-11', 'pt'), 'novembro de 2026')
  assert.equal(quintilEn(pt, 0), 'Sem compras em 12 meses')
  assert.equal(etiquetaEn(en, 'En riesgo'), 'Sharp drop')
  assert.equal(etiquetaEn(pt, 'Salón'), 'Loja física')
  assert.equal(etiquetaEn(en, 'Sin compras en 12 meses'), 'No purchases in 12 months')
  // Sin canal: desde el 28/12/2026 el servidor dice 24 meses (quien dejó de comprar sigue en la lista); la de 15 queda
  // para un resultado guardado de antes.
  assert.equal(etiquetaEn(en, 'Sin compras en 24 meses'), 'No purchases in 24 months')
  assert.equal(etiquetaEn(pt, 'Sin compras en 24 meses'), 'Sem compras em 24 meses')
  assert.equal(etiquetaEn(es, 'Sin compras en 24 meses'), 'Sin compras en 24 meses')
  assert.equal(etiquetaEn(en, 'Sin compras en 15 meses'), 'No purchases in 15 months')
  assert.equal(etiquetaEn(en, 'Punta Carretas'), 'Punta Carretas')        // una sucursal queda como viene
  const info: InfoDelFiltro = { clave: 'estado=perdido', parametros: { estado: 'perdido' }, texto: 'Perdido',
                                mes_del_perfil: '2026-06', clientes: 3, de: 600, sobre: '', aviso: 'Ojo…', mes_viejo: true }
  const avisoEn = avisosDelGrupo(en, 'en', info) ?? ''
  assert.match(avisoEn, /«3 months without buying»/)
  assert.match(avisoEn, /June 2026/)
  assert.ok(!/Ojo|clientes|compra/.test(avisoEn), avisoEn)
  assert.equal(avisosDelGrupo(en, 'en', { ...info, mes_viejo: undefined }), 'Ojo…')   // un servidor de antes
  assert.equal(textoDelGrupo(pt, info), '3 meses sem comprar')
  assert.equal(textoDelGrupo(en, { texto: 'Carrasco', parametros: { sucursal: 'carrasco' } }, ['Carrasco']), 'Carrasco')
  // Todos los valores de las listas cerradas están en los tres idiomas.
  for (const t of [es, en, pt]) {
    for (const c of Object.keys(CANALES)) t(`clientesVip.filtro.valor.canal.${c}`)
    for (const e of Object.keys(ESTADOS)) t(`clientesVip.filtro.valor.estado.${e}`)
    for (const k of Object.keys(TIPOS)) t(`clientesVip.filtro.valor.tipo.${k}`)
    for (const q of QUINTILES) quintilEn(t, q)
    for (const k of Object.keys(SEXOS)) t(`clientesVip.filtro.valor.sexo.${k}`)
    for (const k of Object.keys(EDADES)) t(`clientesVip.filtro.valor.edad.${k}`)
  }
  // El sexo y la edad, en el idioma de la pantalla (y en castellano, lo del servidor).
  const p = f({ sexo: 'femenino', edad: '75_o_mas' })
  assert.equal(textoDelFiltroEn(es, p), textoDelFiltro(p))
  assert.equal(textoDelFiltroEn(en, p), 'Female · 75 or older')
  assert.equal(textoDelFiltroEn(pt, p), 'Feminino · 75 anos ou mais')
  assert.equal(etiquetaEn(en, 'Sin dato'), 'No data')
  assert.equal(etiquetaEn(pt, '18 a 24'), '18 a 24 anos')
})

console.log(`filtro: ${pasaron} pruebas OK`)
